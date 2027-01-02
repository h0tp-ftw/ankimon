import os
import threading
import time
import zipfile
import zlib
import hashlib  # Point 4: Add import for hashlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ..resources import user_path_sprites
from ..services import services
from ..gui_entities import AgreementDialog
from .downloads import Cancelled, DiskError, DownloadError, download_file
from .sprite_updater import mark_sprites_unverified
from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtWidgets import (
    QApplication,
    QDialog,
    QVBoxLayout,
    QProgressBar,
    QLabel,
    QPushButton,
    QMessageBox,
)
from ..functions.gui_functions import set_window_icon

# Creating thousands of small files is slow, above all with a virus scanner.
EXTRACT_THREADS = 4


class DownloadThread(QThread):
    """
    A QThread subclass for downloading, verifying, and extracting ZIP files in the background.
    This class handles mirrors, SHA256 integrity checks, download cancellation,
    and provides detailed progress updates through Qt signals. It uses Path objects for
    robust file system operations. downloads.py does the transfer and its retries.

    Signals:
        progress_signal(int): Emitted during download/extraction with progress percentage (0-100).
        status_signal(str): Emitted with status updates throughout the process.
        download_finished_signal(bool, str): Emitted upon completion (success, message).
    """

    # Define custom signals for progress and completion
    progress_signal = pyqtSignal(int)
    status_signal = pyqtSignal(str)
    download_finished_signal = pyqtSignal(bool, str)  # success, message

    def __init__(self, urls: list[str], dest_dir_path: Path, force_download=False):
        super().__init__()
        self.urls = urls
        self.force_download = force_download
        self.dest_dir_path = dest_dir_path
        self._is_cancelled = False
        self._temp_zip_path = self.dest_dir_path / "sprites_temp.zip"
        self._final_zip_path = self.dest_dir_path / "sprites.zip"
        self._flag_file_path = self.dest_dir_path / "download_complete.flag"
        self._shown = None

    def cancel(self):
        self._is_cancelled = True

    def _cleanup_temp_files(self):
        """Removes temporary and partial download files."""
        for path in [self._temp_zip_path, self._final_zip_path]:
            if path.exists():
                try:
                    os.remove(path)
                    self.status_signal.emit(f"Cleaned up partial file: {path.name}")
                except OSError as e:
                    self.status_signal.emit(f"Error cleaning up {path.name}: {e}")

    # Point 2: Add method _calculate_file_hash(self, file_path: Path) -> str:
    def _calculate_file_hash(self, file_path: Path) -> str:
        """Calculates the SHA256 hash of a file, reading in chunks."""
        hasher = hashlib.sha256()
        try:
            with open(file_path, "rb") as f:
                while chunk := f.read(1024 * 1024):  # Read file in 1MB chunks
                    hasher.update(chunk)
            return (
                hasher.hexdigest().lower()
            )  # Return in lowercase for case-insensitive comparison
        except IOError as e:
            self.status_signal.emit(f"Error calculating hash for {file_path.name}: {e}")
            return ""

    def run(self):
        self.status_signal.emit("Initializing download...")
        self.progress_signal.emit(0)

        # Point 9: Verify destination directory exists/is writable
        if not self.dest_dir_path.exists():
            try:
                self.dest_dir_path.mkdir(parents=True, exist_ok=True)
                self.status_signal.emit(f"Created directory: {self.dest_dir_path}")
            except OSError as e:
                self.status_signal.emit(
                    f"Error creating directory {self.dest_dir_path}: {e}"
                )
                self.download_finished_signal.emit(
                    False, f"Failed to create directory: {e}"
                )
                return

        if not os.access(self.dest_dir_path, os.W_OK):
            self.status_signal.emit(
                f"Destination directory not writable: {self.dest_dir_path}"
            )
            self.download_finished_signal.emit(
                False, "Destination directory not writable."
            )
            return

        # Point 3: Check for existing partial downloads and clean them up
        self._cleanup_temp_files()

        # Point 10: Check if already completed
        if self._flag_file_path.exists() and not self.force_download:
            self.status_signal.emit("Sprites already downloaded and verified.")
            self.download_finished_signal.emit(True, "Sprites already downloaded.")
            return

        try:
            downloaded = self._download()
        except Cancelled:
            self._cleanup_temp_files()
            self.download_finished_signal.emit(False, "Download cancelled.")
            return
        except DiskError as e:
            self._cleanup_temp_files()
            self.download_finished_signal.emit(
                False, f"Could not save the sprites: {e}"
            )
            return

        if not downloaded:
            self.status_signal.emit(
                f"Failed to download after trying all {len(self.urls)} mirrors."
            )
            self._cleanup_temp_files()
            self.download_finished_signal.emit(False, "Failed to download sprites.")
            return

        # Point 5: Keep all existing ZIP validation as secondary check
        self.status_signal.emit("Verifying ZIP file integrity...")
        try:
            if not zipfile.is_zipfile(self._temp_zip_path):
                raise zipfile.BadZipFile("File is not a valid ZIP archive.")
            with zipfile.ZipFile(
                self._temp_zip_path, "r"
            ) as _:  # Try to open to ensure it's readable
                pass
            self.status_signal.emit("ZIP file integrity verified.")
            # Point 3 (from original request): Only rename to sprites.zip after validation
            os.rename(self._temp_zip_path, self._final_zip_path)
            self.status_signal.emit(
                f"Renamed {self._temp_zip_path.name} to {self._final_zip_path.name}."
            )
        except (zipfile.BadZipFile, IOError) as e:
            self.status_signal.emit(f"ZIP file verification failed: {e}")
            self._cleanup_temp_files()
            self.download_finished_signal.emit(
                False, "ZIP file format verification failed."
            )
            return

        self.status_signal.emit("Extracting files...")
        try:
            self._extract()
        except Cancelled:
            self.status_signal.emit("Extraction cancelled.")
            self._cleanup_temp_files()
            self.download_finished_signal.emit(False, "Extraction cancelled.")
            return
        except (zipfile.BadZipFile, zlib.error, IOError) as e:
            self.status_signal.emit(f"Error during extraction: {e}")
            self._cleanup_temp_files()
            self.download_finished_signal.emit(False, "Error during file extraction.")
            return

        # Final Cleanup: Remove the ZIP file after extraction and verification
        self.status_signal.emit(
            f"Removing temporary ZIP file: {self._final_zip_path.name}"
        )
        try:
            os.remove(self._final_zip_path)
        except OSError as e:
            self.status_signal.emit(f"Error removing {self._final_zip_path.name}: {e}")
            # Non-critical, download considered successful if extraction is done.

        # Point 10: Add completion state file
        try:
            self._flag_file_path.touch()
            self.status_signal.emit(
                "Download verification complete. Sprites installed."
            )
        except OSError as e:
            self.status_signal.emit(f"Error creating completion flag file: {e}")
            # Non-critical, but report issue.

        # A moving ZIP URL cannot be tied safely to a Git commit SHA. Clear the
        # cache and let the differential updater establish verified state later.
        try:
            manifest_path = self.dest_dir_path.parent / "sprites_local_manifest.json"
            if manifest_path.exists():
                manifest_path.unlink()
        except OSError:
            pass
        mark_sprites_unverified(self.dest_dir_path)

        self.download_finished_signal.emit(
            True, "Sprites download and extraction complete!"
        )

    def _show(self, percent: int, message: str):
        """Only what changed: thousands of signals would keep the window busy."""
        if (percent, message) != self._shown:
            self._shown = (percent, message)
            self.progress_signal.emit(percent)
            self.status_signal.emit(message)

    def _download(self) -> bool:
        """Get the ZIP from the first mirror that works."""

        moved = [0, 0.0]  # the bytes at the last change, and when that was

        def progress(received, size):
            now = time.monotonic()
            if received != moved[0] or not moved[1]:
                moved[:] = received, now
            megabytes = f"{received // 1_000_000}"
            if size:
                megabytes += f" of {size // 1_000_000}"
            self._show(
                received * 100 // size if size else 0,
                f"Downloading sprites: {megabytes} MB"
                + (" (waiting for the network)" if now - moved[1] >= 5 else ""),
            )

        for index, url in enumerate(self.urls):
            self.status_signal.emit(
                f"Trying download mirror {index + 1}/{len(self.urls)}: {url}"
            )
            try:
                expected = download_file(
                    url, self._temp_zip_path, progress, lambda: self._is_cancelled
                )
            except DownloadError as e:
                self.status_signal.emit(f"Mirror {index + 1} failed: {e}")
                continue
            if expected:
                self.status_signal.emit("Verifying file integrity with SHA256...")
                if self._calculate_file_hash(self._temp_zip_path) != expected:
                    self.status_signal.emit(f"Checksum mismatch on mirror {index + 1}.")
                    continue
            return True
        return False

    def _extract(self):
        """Unpack the ZIP on several threads. Files that exist are left alone."""
        failed = threading.Event()
        with zipfile.ZipFile(self._final_zip_path, "r") as archive:
            names = archive.namelist()

            def extract(name):
                if self._is_cancelled:
                    raise Cancelled
                if failed.is_set():
                    return
                target = self.dest_dir_path / name
                if target.exists():
                    return
                try:
                    archive.extract(name, self.dest_dir_path)
                except OSError as e:
                    failed.set()
                    self.status_signal.emit(f"Error extracting {name}: {e}")
                    try:
                        if target.is_file():
                            target.unlink()
                    except OSError:
                        pass
                    raise

            # One file of each folder goes first. Two threads that create the same
            # folder can fail in older versions of Python.
            folders = {}
            for name in names:
                folders.setdefault(name.rpartition("/")[0], name)
            for name in folders.values():
                extract(name)

            with ThreadPoolExecutor(EXTRACT_THREADS) as pool:
                for done, _ in enumerate(pool.map(extract, names), 1):
                    percent = done * 100 // len(names)
                    self._show(percent, f"Extracting sprites: {percent}%")


class DownloadDialog(QDialog):
    def __init__(self, parent=None, force_download=False):
        super().__init__(parent)
        set_window_icon(self)

        self.force_download = force_download
        self.setWindowTitle("Ankimon Sprites Download")
        self.setGeometry(300, 300, 400, 200)

        self.urls = [
            "https://huggingface.co/datasets/h0tp/ankimon-sprites/resolve/main/sprites.zip",
            "https://github.com/h0tp-ftw/ankimon-sprites/releases/download/latest/sprites.zip",
        ]
        self.dest_dir_path = Path(user_path_sprites)
        self._flag_file_path = self.dest_dir_path / "download_complete.flag"
        self.download_succeeded = False

        self.init_ui()
        self._check_initial_state()

    def init_ui(self):
        layout = QVBoxLayout()

        self.progress_bar = QProgressBar(self)
        self.progress_bar.setRange(0, 100)
        layout.addWidget(self.progress_bar)

        self.status_label = QLabel("Ready to download sprites.", self)
        layout.addWidget(self.status_label)

        self.start_button = QPushButton("Start Download", self)
        self.start_button.clicked.connect(self.start_download)
        layout.addWidget(self.start_button)

        # Point 4: Add cancel button to DownloadDialog
        self.cancel_button = QPushButton("Cancel Download", self)
        self.cancel_button.clicked.connect(self.cancel_download)
        self.cancel_button.setEnabled(False)  # Disabled until download starts
        layout.addWidget(self.cancel_button)

        self.setLayout(layout)

    def _check_initial_state(self):
        """Checks if sprites are already downloaded and updates UI."""
        if self._flag_file_path.exists():
            if self.force_download:
                self.status_label.setText("Forcing download despite existing flag.")
                return  # Do not disable button, allow download to start

            self.status_label.setText("Sprites already downloaded and verified.")
            self.start_button.setEnabled(False)
            self.cancel_button.setEnabled(False)
            self.progress_bar.setValue(100)

    def start_download(self):
        # Point 9: Verify destination directory exists/is writable before starting
        if not self.dest_dir_path.exists():
            try:
                self.dest_dir_path.mkdir(parents=True, exist_ok=True)
            except OSError as e:
                QMessageBox.critical(
                    self,
                    "Download Error",
                    f"Failed to create directory {self.dest_dir_path}: {e}",
                )
                self.status_label.setText("Error: Destination directory not writable.")
                return

        if not os.access(self.dest_dir_path, os.W_OK):
            QMessageBox.critical(
                self,
                "Download Error",
                f"Destination directory is not writable: {self.dest_dir_path}",
            )
            self.status_label.setText("Error: Destination directory not writable.")
            return

        # Point 10: Check if download is already complete
        if self._flag_file_path.exists() and not self.force_download:
            QMessageBox.information(
                self,
                "Download Complete",
                "Ankimon sprites are already downloaded and verified.",
            )
            self.status_label.setText("Sprites already downloaded and verified.")
            self.start_button.setEnabled(False)
            self.cancel_button.setEnabled(False)
            self.progress_bar.setValue(100)
            return

        # Start the download thread
        self.download_thread = DownloadThread(
            self.urls, self.dest_dir_path, force_download=self.force_download
        )
        self.download_thread.progress_signal.connect(self.update_progress)
        self.download_thread.status_signal.connect(self.update_status)
        self.download_thread.download_finished_signal.connect(self.on_download_finished)
        self.download_thread.start()

        self.status_label.setText("Download starting...")
        self.start_button.setEnabled(False)
        self.cancel_button.setEnabled(True)
        self.progress_bar.setValue(0)

    def cancel_download(self):
        if hasattr(self, "download_thread") and self.download_thread.isRunning():
            self.download_thread.cancel()
            self.status_label.setText("Cancellation requested...")
            self.cancel_button.setEnabled(False)  # Disable cancel button immediately

    def update_progress(self, value):
        self.progress_bar.setValue(value)

    def update_status(self, status):
        self.status_label.setText(status)

    def on_download_finished(self, success: bool, message: str):
        self.download_succeeded = bool(success)
        # A cancelled or failed extraction may still have installed some files.
        from ..functions.sprite_functions import _clear_sprite_cache
        from ..utils import clear_utils_caches

        _clear_sprite_cache()
        clear_utils_caches()
        self.status_label.setText(message)
        self.cancel_button.setEnabled(False)
        if success:
            self.start_button.setText("Download Complete!")
            self.start_button.setEnabled(False)
            self.progress_bar.setValue(100)
            QMessageBox.information(self, "Download Complete", message)
            # The shop has its whole stock now.
            from ..functions.item_wishlist import on_sprites_installed

            on_sprites_installed()
        else:
            self.start_button.setText("Retry Download")
            self.start_button.setEnabled(True)
            QMessageBox.warning(self, "Download Failed", message)
            self.progress_bar.setValue(0)  # Reset progress on failure


def show_agreement_and_download_dialog(force_download=False):
    # Constructing a QWidget before a QApplication exists aborts the PROCESS
    # (Qt calls abort(); "QWidget: Must construct a QApplication before a
    # QWidget"), which no try/except can catch — so this has to be checked, not
    # caught. It is reachable from contexts that have no Qt app: the headless
    # agent harness imports these modules directly, and PyQt6 being importable
    # is not the same as a running application. Degrade to "no download
    # offered" instead of killing the interpreter.
    # isinstance, not `is None`: QApplication.instance() is inherited from
    # QCoreApplication and returns whatever application exists, so a console-only
    # QCoreApplication reads as non-None and the dialog below would still abort.
    if not isinstance(QApplication.instance(), QApplication):
        try:
            logger = services.logger
            if logger is not None:
                logger.log(
                    "warning",
                    "Sprite download skipped: no QApplication (headless run).",
                )
        except Exception:
            pass
        return

    # Show the agreement dialog
    dialog = AgreementDialog()
    if dialog.exec() == QDialog.DialogCode.Accepted:
        download_dialog = DownloadDialog(force_download=force_download)
        # Point 1: Memory leak fix - Ensure dialog is deleted when closed.
        download_dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        # Ensure the dialog is modal and blocks execution until download is complete or cancelled.
        download_dialog.exec()  # Show the dialog modally
        return bool(download_dialog.download_succeeded)
    return False
