import os
import hashlib
import time
import json
import requests
from pathlib import Path, PurePosixPath
from typing import Optional, Tuple

from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QProgressBar,
    QLabel,
    QPushButton,
    QMessageBox,
    QHBoxLayout,
    QCheckBox,
)

from ..resources import user_path_sprites


_EXCLUDED_ROOTS = {".github"}
_EXCLUDED_NAMES = {
    "LICENSE",
    "download_complete.flag",
    ".mariomon_sprites_complete",
    "sprites.zip",
    "sprites_temp.zip",
}


def _is_managed_sprite_path(path: str) -> bool:
    """Return whether a repository path belongs to the distributed sprite set."""
    normalized = path.replace("\\", "/")
    parts = PurePosixPath(normalized).parts
    if (
        not normalized
        or normalized.startswith("/")
        or not parts
        or any(part in {"", ".", ".."} or ":" in part for part in parts)
    ):
        return False
    if parts[0] in _EXCLUDED_ROOTS:
        return False
    name = parts[-1]
    return name not in _EXCLUDED_NAMES and not name.lower().endswith(".md")


def _write_update_state(state_path: Path, commit_sha: str) -> None:
    """Persist updater state atomically so partial writes are never accepted."""
    temporary_path = state_path.with_name(f"{state_path.name}.tmp")
    temporary_path.write_text(
        json.dumps(
            {
                "commit_sha": commit_sha,
                "updated_at": time.time(),
                "snooze_until": 0,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    temporary_path.replace(state_path)


def _git_blob_sha1(data: bytes) -> str:
    """Return the Git blob SHA-1 hex digest for raw file bytes."""
    hasher = hashlib.sha1()
    hasher.update(f"blob {len(data)}\0".encode("utf-8"))
    hasher.update(data)
    return hasher.hexdigest()


def _fetch_remote_files(
    commit_sha: str,
    repo: str = "h0tp-ftw/ankimon-sprites",
    session=None,
) -> dict[str, str]:
    tree_url = f"https://api.github.com/repos/{repo}/git/trees/{commit_sha}?recursive=1"
    getter = session.get if session is not None else requests.get
    response = getter(tree_url, timeout=15)
    response.raise_for_status()
    tree_data = response.json()
    if not isinstance(tree_data, dict):
        raise ValueError("Invalid GitHub tree response.")
    if tree_data.get("truncated"):
        raise ValueError("GitHub Git Tree response was truncated.")
    remote_tree = tree_data.get("tree")
    if not isinstance(remote_tree, list):
        raise ValueError("Invalid GitHub tree response.")

    remote_files = {}
    for item in remote_tree:
        if not isinstance(item, dict) or item.get("type") != "blob":
            continue
        path = item.get("path")
        sha = item.get("sha")
        if (
            isinstance(path, str)
            and isinstance(sha, str)
            and _is_managed_sprite_path(path)
        ):
            remote_files[path] = sha
    return remote_files


class SpriteUpdateDiffThread(QThread):
    """
    Background thread to download only added and modified sprites from raw.githubusercontent.com,
    and remove any deleted files.
    """

    progress_signal = pyqtSignal(int)
    status_signal = pyqtSignal(str)
    finished_signal = pyqtSignal(bool, str)

    def __init__(self, added, modified, deleted, remote_sha, dest_dir: Path):
        super().__init__()
        self.added = added
        self.modified = modified
        self.deleted = deleted
        self.remote_sha = remote_sha
        self.dest_dir = dest_dir
        self._is_cancelled = False

    def cancel(self):
        self._is_cancelled = True

    def run(self):
        total_files = len(self.added) + len(self.modified)
        total_operations = total_files + len(self.deleted)
        completed_operations = 0

        # Ensure destination directory exists
        self.dest_dir.mkdir(parents=True, exist_ok=True)

        # 1. Download added & modified files
        with requests.Session() as session:
            for i, path in enumerate(self.added + self.modified):
                if self._is_cancelled:
                    self.finished_signal.emit(False, "Update cancelled.")
                    return

                if not _is_managed_sprite_path(path):
                    self.finished_signal.emit(
                        False, f"Unsafe sprite path rejected: {path}"
                    )
                    return

                self.status_signal.emit(f"Downloading ({i + 1}/{total_files}): {path}")
                self.progress_signal.emit(
                    int((completed_operations / total_operations) * 95)
                )
                url = f"https://raw.githubusercontent.com/h0tp-ftw/ankimon-sprites/{self.remote_sha}/{path}"

                success = False
                for attempt in range(3):
                    if self._is_cancelled:
                        self.finished_signal.emit(False, "Update cancelled.")
                        return
                    try:
                        response = session.get(url, timeout=15)
                        response.raise_for_status()
                        dest_file = self.dest_dir / path
                        dest_file.parent.mkdir(parents=True, exist_ok=True)
                        dest_file.write_bytes(response.content)
                        success = True
                        break
                    except Exception:
                        time.sleep(1)
                if not success:
                    self.finished_signal.emit(
                        False, f"Failed to download sprite: {path}"
                    )
                    return

                completed_operations += 1
                self.progress_signal.emit(
                    int((completed_operations / total_operations) * 95)
                )

        # 2. Clean up files confirmed obsolete by the previous remote revision.
        for path in self.deleted:
            if self._is_cancelled:
                self.finished_signal.emit(False, "Update cancelled.")
                return
            if not _is_managed_sprite_path(path):
                self.finished_signal.emit(False, f"Unsafe sprite path rejected: {path}")
                return
            file_path = self.dest_dir / path
            if file_path.exists():
                try:
                    file_path.unlink()
                except OSError as exc:
                    self.finished_signal.emit(
                        False, f"Failed to remove obsolete sprite {path}: {exc}"
                    )
                    return
            completed_operations += 1
            self.progress_signal.emit(
                int((completed_operations / total_operations) * 95)
            )

        # 3. Record success only after every file operation completed.
        if self._is_cancelled:
            self.finished_signal.emit(False, "Update cancelled.")
            return
        self.status_signal.emit("Saving sprite update state...")
        try:
            _write_update_state(
                self.dest_dir.parent / "sprites_update_state.json", self.remote_sha
            )
        except OSError as exc:
            self.finished_signal.emit(
                False, f"Failed to save sprite update state: {exc}"
            )
            return
        self.progress_signal.emit(100)
        self.finished_signal.emit(True, f"Successfully updated {total_files} sprites.")


class SpriteUpdateDialog(QDialog):
    """
    QDialog shown to the user displaying sprite diff analysis progress,
    update confirmation, and download progress. Used only when performing the actual updates.
    """

    def __init__(
        self, parent=None, silent_on_up_to_date=False, precalculated_result=None
    ):
        super().__init__(parent)
        self.dest_dir = Path(user_path_sprites)
        self.silent_on_up_to_date = silent_on_up_to_date
        self.precalculated_result = precalculated_result
        self.setWindowTitle("Ankimon Sprites Update")
        self.resize(450, 220)

        # Ensure it modals and raises on top of parent Anki window
        self.setWindowModality(Qt.WindowModality.WindowModal)

        self.init_ui()

        if self.precalculated_result:
            self.on_diff_finished(self.precalculated_result)

    def init_ui(self):
        layout = QVBoxLayout()

        self.status_label = QLabel("Ready to update...", self)
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)

        self.progress_bar = QProgressBar(self)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        layout.addWidget(self.progress_bar)

        self.snooze_checkbox = QCheckBox("Snooze this update for 7 days", self)
        self.snooze_checkbox.setVisible(False)
        layout.addWidget(self.snooze_checkbox)

        button_layout = QHBoxLayout()
        self.confirm_button = QPushButton("Yes, Update", self)
        self.confirm_button.setVisible(False)
        self.confirm_button.clicked.connect(self.start_download)
        button_layout.addWidget(self.confirm_button)

        self.cancel_button = QPushButton("Cancel", self)
        self.cancel_button.clicked.connect(self.reject)
        button_layout.addWidget(self.cancel_button)

        layout.addLayout(button_layout)
        self.setLayout(layout)

    def on_diff_finished(self, result):
        status = result.get("status")
        if status == "up_to_date":
            started_mariomon = _maybe_repair_mariomon_sprites_after_update(
                self.dest_dir
            )
            if self.silent_on_up_to_date:
                self.accept()
            else:
                self.status_label.setText(
                    "Base sprites are up to date; installing missing Mariomon sprites in the background."
                    if started_mariomon
                    else "Sprites are already up to date!"
                )
                self.cancel_button.setText("Close")
                self.progress_bar.setValue(100)
        elif status == "error":
            if not self.silent_on_up_to_date:
                QMessageBox.warning(
                    self,
                    "Update Error",
                    f"Failed to check for sprite updates:\n{result.get('error')}",
                )
            self.reject()
        elif status == "update_available":
            added = result.get("added", [])
            modified = result.get("modified", [])
            deleted = result.get("deleted", [])
            self.remote_sha = result.get("remote_sha")

            total_changes = len(added) + len(modified)
            if total_changes == 0 and len(deleted) == 0:
                self.save_state_only(self.remote_sha)
                self.accept()
                return

            self.added = added
            self.modified = modified
            self.deleted = deleted

            msg = "A sprites update is available!\n\n"
            msg += f"  • New sprites: {len(added)}\n"
            msg += f"  • Modified sprites: {len(modified)}\n"
            if deleted:
                msg += f"  • Obsolete to remove: {len(deleted)}\n"
            msg += "\nWould you like to download the update now?"

            self.status_label.setText(msg)
            self.confirm_button.setVisible(True)
            self.cancel_button.setText("Later")
            self.snooze_checkbox.setVisible(True)
            self.adjustSize()

            # Ensure it is displayed on top
            self.raise_()
            self.activateWindow()

    def reject(self):
        # Handle 7-day snooze if user opted in and dismissed the update
        if (
            hasattr(self, "snooze_checkbox")
            and self.snooze_checkbox.isVisible()
            and self.snooze_checkbox.isChecked()
        ):
            try:
                state_path = self.dest_dir.parent / "sprites_update_state.json"
                state_data = {}
                if state_path.exists():
                    try:
                        state_data = json.loads(state_path.read_text(encoding="utf-8"))
                    except Exception:
                        pass
                state_data["snooze_until"] = time.time() + 7 * 24 * 60 * 60
                state_path.write_text(
                    json.dumps(state_data, indent=2), encoding="utf-8"
                )
            except Exception:
                pass
        super().reject()

    def save_state_only(self, sha):
        try:
            state_path = self.dest_dir.parent / "sprites_update_state.json"
            state_path.write_text(
                json.dumps(
                    {"commit_sha": sha, "updated_at": time.time(), "snooze_until": 0},
                    indent=2,
                ),
                encoding="utf-8",
            )
        except Exception:
            pass

    def start_download(self):
        self.confirm_button.setVisible(False)
        self.cancel_button.setVisible(False)
        self.snooze_checkbox.setVisible(False)

        self.cancel_button.setText("Cancel Download")
        self.cancel_button.clicked.disconnect()
        self.cancel_button.clicked.connect(self.cancel_download)
        self.cancel_button.setVisible(True)

        self.update_thread = SpriteUpdateDiffThread(
            self.added, self.modified, self.deleted, self.remote_sha, self.dest_dir
        )
        self.update_thread.progress_signal.connect(self.progress_bar.setValue)
        self.update_thread.status_signal.connect(self.status_label.setText)
        self.update_thread.finished_signal.connect(self.on_download_finished)

        self.update_thread.start()

    def cancel_download(self):
        if hasattr(self, "update_thread") and self.update_thread.isRunning():
            self.update_thread.cancel()
            self.status_label.setText("Cancelling download...")

    def on_download_finished(self, success, message):
        # Refresh hits and misses even when an update only partially completed.
        from ..functions.sprite_functions import _clear_sprite_cache
        from ..utils import clear_utils_caches

        _clear_sprite_cache()
        clear_utils_caches()
        if success:
            try:
                manifest_path = self.dest_dir.parent / "sprites_local_manifest.json"
                if manifest_path.exists():
                    manifest_path.unlink()
            except Exception:
                pass
            _maybe_repair_mariomon_sprites_after_update(self.dest_dir)
            QMessageBox.information(self, "Update Complete", message)
            self.accept()
        else:
            QMessageBox.warning(self, "Update Failed", message)
            self.reject()


def get_local_sprites_manifest(dest_dir: Path) -> dict:
    """Retrieves local sprite files mapping to their Git blob SHAs, leveraging a size/mtime cache file."""
    manifest_path = dest_dir.parent / "sprites_local_manifest.json"
    cached_files = {}
    if manifest_path.exists():
        try:
            cached_files = json.loads(manifest_path.read_text(encoding="utf-8")).get(
                "files", {}
            )
        except Exception:
            pass

    local_files = {}
    changed = False

    if dest_dir.exists():
        for root, dirs, files in os.walk(dest_dir):
            for f in files:
                full_path = Path(root) / f
                rel_path = str(full_path.relative_to(dest_dir)).replace("\\", "/")
                if not _is_managed_sprite_path(rel_path):
                    continue

                try:
                    stat_info = full_path.stat()
                    mtime = stat_info.st_mtime
                    size = stat_info.st_size

                    # Leverage cache if size and mtime match
                    cache_entry = cached_files.get(rel_path)
                    if (
                        cache_entry
                        and cache_entry.get("mtime") == mtime
                        and cache_entry.get("size") == size
                    ):
                        local_files[rel_path] = cache_entry["sha"]
                    else:
                        hasher = hashlib.sha1()
                        hasher.update(f"blob {size}\0".encode("utf-8"))
                        with open(full_path, "rb") as fh:
                            while chunk := fh.read(1024 * 1024):
                                hasher.update(chunk)
                        sha = hasher.hexdigest()
                        local_files[rel_path] = sha
                        cached_files[rel_path] = {
                            "mtime": mtime,
                            "size": size,
                            "sha": sha,
                        }
                        changed = True
                except Exception:
                    pass

        # Cleanup removed files from cache
        to_remove = [p for p in cached_files if p not in local_files]
        if to_remove:
            for p in to_remove:
                del cached_files[p]
            changed = True

        if changed:
            try:
                manifest_path.write_text(
                    json.dumps({"files": cached_files}, indent=2), encoding="utf-8"
                )
            except Exception:
                pass

    return local_files


def calculate_sprite_diff(
    dest_dir: Path,
    silent: bool = False,
    ignore_snooze: bool = False,
    progress_callback=None,
) -> dict:
    """Calculates local file Git SHA-1 hashes and diffs them against the remote repository tree."""

    def report_progress(percent, message):
        if progress_callback:
            progress_callback(percent, message)

    def is_rate_limited(error):
        response = getattr(error, "response", None)
        if response is None:
            return False
        status = getattr(response, "status_code", None)
        headers = getattr(response, "headers", {})
        body = ""
        try:
            body = response.text.lower()
        except Exception:
            pass
        return (
            status == 429
            or (
                status == 403
                and headers.get("X-RateLimit-Remaining") == "0"
            )
            or "rate limit" in body
            or "secondary rate" in body
        )

    try:
        # Read local state first to check for active snooze.
        local_sha = None
        snooze_until = None
        state_path = dest_dir.parent / "sprites_update_state.json"
        if state_path.exists():
            try:
                state_data = json.loads(state_path.read_text(encoding="utf-8"))
                if isinstance(state_data, dict):
                    local_sha = state_data.get("commit_sha")
                    snooze_until = state_data.get("snooze_until")
            except (OSError, ValueError):
                pass

        # Check if update prompts are currently snoozed and exit early without network requests
        if (
            not ignore_snooze
            and silent
            and isinstance(snooze_until, (int, float))
            and time.time() < snooze_until
        ):
            report_progress(100, "Sprite update check is snoozed.")
            return {"status": "snoozed", "remote_sha": local_sha}

        # 1. Fetch latest remote commit SHA
        report_progress(5, "Checking the latest sprite revision...")
        res = requests.get(
            "https://api.github.com/repos/h0tp-ftw/ankimon-sprites/commits/main",
            timeout=10,
        )
        res.raise_for_status()
        commit_data = res.json()
        remote_sha = commit_data.get("sha") if isinstance(commit_data, dict) else None
        if not isinstance(remote_sha, str) or not remote_sha:
            report_progress(100, "Sprite revision check failed.")
            return {
                "status": "error",
                "error": "Invalid API response for latest commit.",
            }
        report_progress(20, "Latest sprite revision found.")

        # If SHA matches and sprites exist, we are up to date.
        # Bypass this shortcut on manual checks (where ignore_snooze=True) to allow verification/repair.
        if not ignore_snooze and local_sha == remote_sha:
            report_progress(100, "Sprites are already up to date.")
            return {"status": "up_to_date", "remote_sha": remote_sha}

        # 2. Fetch the current managed sprite set.
        report_progress(30, "Fetching the remote sprite manifest...")
        remote_files = _fetch_remote_files(remote_sha)

        # Fetch local file SHA mappings using cache.
        report_progress(65, "Comparing installed sprites...")
        local_files = get_local_sprites_manifest(dest_dir)

        added = sorted(path for path in remote_files if path not in local_files)
        modified = sorted(
            path
            for path, remote_file_sha in remote_files.items()
            if path in local_files and local_files[path] != remote_file_sha
        )

        # Delete only files proven to belong to the previously installed revision.
        # Unknown local files are user data and must not be inferred as obsolete.
        previous_remote_files = {}
        if isinstance(local_sha, str) and local_sha:
            if local_sha == remote_sha:
                previous_remote_files = remote_files
            else:
                try:
                    report_progress(85, "Checking for obsolete sprites...")
                    previous_remote_files = _fetch_remote_files(local_sha)
                except Exception:
                    previous_remote_files = {}
        deleted = sorted(
            path
            for path in previous_remote_files
            if path not in remote_files and path in local_files
        )

        if not added and not modified and not deleted:
            report_progress(100, "Sprites are already up to date.")
            return {"status": "up_to_date", "remote_sha": remote_sha}

        report_progress(100, "Sprite update check complete.")
        return {
            "status": "update_available",
            "added": added,
            "modified": modified,
            "deleted": deleted,
            "remote_sha": remote_sha,
        }
    except Exception as e:
        report_progress(100, "Sprite update check failed.")
        return {
            "status": "error",
            "error": str(e),
            "rate_limited": is_rate_limited(e),
        }


def trigger_sprites_update_check(parent=None, silent=False):
    """Check sprites without occupying Anki's collection queue."""
    from ..background_ops import call_when_anki_idle, run_query
    from ..services import services
    from aqt import mw

    dest_dir = Path(user_path_sprites)

    profile_col = getattr(mw, "col", None)
    generation = getattr(services, "_background_generation", 0)

    def bg_check():
        print("Sprite update check: starting background check...")
        return calculate_sprite_diff(dest_dir, silent=silent, ignore_snooze=not silent)

    def display(result):
        status = result.get("status")
        print(f"Sprite update check: finished with status {status}")
        if status == "update_available":
            dialog = SpriteUpdateDialog(
                parent=parent or mw,
                silent_on_up_to_date=False,
                precalculated_result=result,
            )
            dialog.exec()
        elif status == "up_to_date":
            started_mariomon = _maybe_repair_mariomon_sprites_after_update(dest_dir)
            if not silent:
                msg = (
                    "Base sprites are already up to date; installing missing Mariomon sprites in the background."
                    if started_mariomon
                    else "Sprites are already up to date!"
                )
                QMessageBox.information(
                    parent or mw,
                    "Ankimon Sprites Update",
                    msg,
                )
        elif status == "error":
            print(f"Sprite update check error: {result.get('error')}")
            if not silent:
                QMessageBox.warning(
                    parent or mw,
                    "Update Error",
                    f"Failed to check for sprite updates:\n{result.get('error')}",
                )

    def on_done(result):
        if (
            profile_col is None
            or mw.col is not profile_col
            or generation != getattr(services, "_background_generation", 0)
        ):
            return
        if silent:
            call_when_anki_idle(
                lambda: display(result), reason="sprite update notification"
            )
        else:
            display(result)

    run_query(
        bg_check,
        on_done,
        lambda error: on_done({"status": "error", "error": str(error)}),
    )


_MARIOMON_UPSTREAM_REPO = "h0tp-ftw/ankimon-sprites"
_MARIOMON_PR_REPO = "NamelessGO/ankimon-sprites"
_MARIOMON_PR_COMMIT_SHA = "c8edc95ecbaed0c1e010e6f368082b36c53b0448"
_MARIOMON_PR_RAW_BASE = (
    f"https://raw.githubusercontent.com/{_MARIOMON_PR_REPO}/{_MARIOMON_PR_COMMIT_SHA}"
)
_mariomon_download_active = False


def _mariomon_sprite_paths() -> list[str]:
    """Return the exact 1,140 relative paths bundled by ankimon-sprites#5."""
    paths: list[str] = []
    for pid in range(20001, 20163):
        paths.extend(
            (
                f"front_default/{pid}.png",
                f"front_default/shiny/{pid}.png",
                f"back_default/{pid}.png",
                f"back_default/shiny/{pid}.png",
                f"front_default_gif/{pid}.gif",
                f"front_default_gif/shiny/{pid}.gif",
                f"sounds/{pid}.ogg",
            )
        )
    paths.extend(
        (
            "front_default/female/20099.png",
            "front_default/shiny/female/20099.png",
            "back_default/female/20099.png",
            "back_default/shiny/female/20099.png",
            "badges/201.png",
            "badges/202.png",
        )
    )
    return paths


def _resolve_mariomon_release(session) -> Tuple[str, str, dict[str, str]]:
    """Resolve a commit-pinned Mariomon asset manifest and raw base URL.

    Never falls back to mutable branch heads: both the URL base and the
    expected per-file Git blob SHA-1s come from the resolved commit tree.
    """
    required_paths = _mariomon_sprite_paths()

    try:
        commit_resp = session.get(
            f"https://api.github.com/repos/{_MARIOMON_UPSTREAM_REPO}/commits/main",
            timeout=10,
        )
        commit_resp.raise_for_status()
        commit_data = commit_resp.json()
        upstream_sha = (
            commit_data.get("sha") if isinstance(commit_data, dict) else None
        )
        if isinstance(upstream_sha, str) and upstream_sha:
            upstream_tree = _fetch_remote_files(
                upstream_sha, repo=_MARIOMON_UPSTREAM_REPO, session=session
            )
            if all(rel in upstream_tree for rel in required_paths):
                return (
                    f"https://raw.githubusercontent.com/{_MARIOMON_UPSTREAM_REPO}/{upstream_sha}",
                    upstream_sha,
                    {rel: upstream_tree[rel] for rel in required_paths},
                )
    except Exception:
        pass

    pr_tree = _fetch_remote_files(
        _MARIOMON_PR_COMMIT_SHA, repo=_MARIOMON_PR_REPO, session=session
    )
    missing_in_tree = [rel for rel in required_paths if rel not in pr_tree]
    if missing_in_tree:
        raise ValueError(
            f"Pinned Mariomon sprite tree is incomplete ({len(missing_in_tree)} missing)."
        )
    return (
        _MARIOMON_PR_RAW_BASE,
        _MARIOMON_PR_COMMIT_SHA,
        {rel: pr_tree[rel] for rel in required_paths},
    )


_MARIOMON_COMPLETE_MARKER = ".mariomon_sprites_complete"


def _invalidate_sprite_caches() -> None:
    """Clear sprite path caches and utils caches after asset changes."""
    try:
        from ..functions.sprite_functions import _clear_sprite_cache

        _clear_sprite_cache()
    except Exception:
        pass
    try:
        from ..utils import clear_utils_caches

        clear_utils_caches()
    except Exception:
        pass


def has_mariomon_sprites(dest_dir: Optional[Path] = None) -> bool:
    """Return True when Mariomon sprites are completely installed in ``dest_dir``."""
    target_dir = Path(dest_dir) if dest_dir is not None else Path(user_path_sprites)
    return all(
        (target_dir / rel).is_file() and (target_dir / rel).stat().st_size > 0
        for rel in _mariomon_sprite_paths()
    )


def download_mariomon_sprites(dest_dir: Optional[Path] = None) -> Tuple[int, int]:
    """Download and SHA-verify Mariomon sprites/badges/cries into ``dest_dir``.

    Returns ``(downloaded_count, failed_count)``. Existing local files are
    skipped only when their Git blob SHA-1 matches the resolved pinned commit.
    """
    from concurrent.futures import ThreadPoolExecutor, as_completed
    import threading

    target_dir = Path(dest_dir) if dest_dir is not None else Path(user_path_sprites)
    target_dir.mkdir(parents=True, exist_ok=True)
    required_paths = _mariomon_sprite_paths()

    with requests.Session() as probe_session:
        base_url, commit_sha, expected_shas = _resolve_mariomon_release(probe_session)

    missing: list[str] = []
    for rel in required_paths:
        local_file = target_dir / rel
        if not local_file.is_file():
            missing.append(rel)
            continue
        try:
            if _git_blob_sha1(local_file.read_bytes()) != expected_shas[rel]:
                missing.append(rel)
        except OSError:
            missing.append(rel)

    marker_path = target_dir / _MARIOMON_COMPLETE_MARKER
    if not missing:
        tmp_marker = marker_path.with_name(f"{marker_path.name}.tmp")
        tmp_marker.write_text(
            json.dumps({"commit_sha": commit_sha, "files": len(required_paths)}, indent=2)
            + "\n",
            encoding="utf-8",
        )
        tmp_marker.replace(marker_path)
        return 0, 0

    tls = threading.local()
    sessions_lock = threading.Lock()
    created_sessions = []

    def _get_session() -> requests.Session:
        sess = getattr(tls, "session", None)
        if sess is None:
            sess = requests.Session()
            tls.session = sess
            with sessions_lock:
                created_sessions.append(sess)
        return sess

    def _fetch_one(rel: str) -> bool:
        dest_file = target_dir / rel
        dest_file.parent.mkdir(parents=True, exist_ok=True)
        url = f"{base_url}/{rel}"
        expected_sha = expected_shas[rel]
        sess = _get_session()
        for attempt in range(3):
            tmp = dest_file.with_name(f"{dest_file.name}.tmp")
            try:
                resp = sess.get(url, timeout=15)
                resp.raise_for_status()
                content = resp.content
                if not content or _git_blob_sha1(content) != expected_sha:
                    raise ValueError(f"Checksum mismatch for {rel}")
                tmp.write_bytes(content)
                tmp.replace(dest_file)
                return True
            except Exception:
                try:
                    if tmp.exists():
                        tmp.unlink()
                except OSError:
                    pass
                if attempt < 2:
                    time.sleep(0.5)
        return False

    downloaded = 0
    failed = 0
    try:
        with ThreadPoolExecutor(max_workers=10) as pool:
            futures = [pool.submit(_fetch_one, rel) for rel in missing]
            for fut in as_completed(futures):
                if fut.result():
                    downloaded += 1
                else:
                    failed += 1
    finally:
        for sess in created_sessions:
            try:
                sess.close()
            except Exception:
                pass

    if downloaded > 0:
        try:
            manifest_path = target_dir.parent / "sprites_local_manifest.json"
            if manifest_path.exists():
                manifest_path.unlink()
        except Exception:
            pass
        try:
            if dest_dir is None or target_dir.resolve() == Path(user_path_sprites).resolve():
                _invalidate_sprite_caches()
        except Exception:
            pass

    if failed == 0:
        tmp_marker = marker_path.with_name(f"{marker_path.name}.tmp")
        tmp_marker.write_text(
            json.dumps({"commit_sha": commit_sha, "files": len(required_paths)}, indent=2)
            + "\n",
            encoding="utf-8",
        )
        tmp_marker.replace(marker_path)
    return downloaded, failed


def _maybe_repair_mariomon_sprites_after_update(
    dest_dir: Optional[Path] = None,
    on_complete=None,
) -> bool:
    """Install/repair companion Mariomon sprites during sprite updates if enabled."""
    try:
        from ..services import services

        settings = getattr(services, "settings", None)
        if settings is None or not settings.get("misc.mariomon", False):
            return False
    except Exception:
        return False
    if has_mariomon_sprites(dest_dir):
        return False
    return start_mariomon_sprite_download(on_complete=on_complete)


def start_mariomon_sprite_download(on_complete=None) -> bool:
    """Kick off a background Mariomon sprite download in real Anki sessions."""
    global _mariomon_download_active
    import sys

    if _mariomon_download_active or os.environ.get("ANKIMON_SKIP_MARIOMON_DOWNLOAD"):
        return False

    buildinfo = sys.modules.get("anki.buildinfo")
    if getattr(buildinfo, "version", "") == "0.0.0-headless":
        return False

    try:
        from aqt import mw
    except Exception:
        return False

    if mw is None or type(mw).__module__.startswith("unittest.mock"):
        return False

    from ..background_ops import run_query
    from ..services import services

    _mariomon_download_active = True

    def _done(result):
        global _mariomon_download_active
        _mariomon_download_active = False
        _invalidate_sprite_caches()
        downloaded, failed = result
        if failed == 0:
            msg = f"Mariomon sprites installed ({downloaded} files)."
            color = "#2ECC71"
        else:
            msg = f"Downloaded {downloaded} Mariomon sprites ({failed} failed)."
            color = "#F5B041"
        if getattr(services, "logger", None) is not None:
            services.logger.log("info" if failed == 0 else "warning", msg)
        try:
            from ..functions.drawing_utils import tooltipWithColour

            tooltipWithColour(msg, color)
        except Exception:
            pass
        if on_complete is not None:
            try:
                on_complete(downloaded, failed)
            except Exception:
                pass

    def _fail(exc):
        global _mariomon_download_active
        _mariomon_download_active = False
        _invalidate_sprite_caches()
        msg = f"Failed to download Mariomon sprites: {exc}"
        if getattr(services, "logger", None) is not None:
            services.logger.log("warning", msg)

    run_query(download_mariomon_sprites, _done, _fail)
    return True
