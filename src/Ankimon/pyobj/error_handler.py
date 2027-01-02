"""
error_handler.py — the friendly "something went wrong" dialog.

Made headless-safe: the Qt/aqt imports are guarded so this module (imported by
~20 others across the core) loads under plain python3 with no GUI. The
*observable* part of an error — a log line plus a structured ``error`` event —
always happens; the rich Qt dialog is only built when a Qt runtime is present.
"""

from __future__ import annotations

import html
import os
import re
import json
import random
import time
import traceback
import requests
import platform
import sys
from pathlib import Path
from typing import Optional, Dict

# Qt is optional. In Anki these import fine and the rich dialog is shown; in the
# headless harness they fail and we fall back to log + structured event only.
try:
    from PyQt6.QtWidgets import (
        QApplication,
        QDialog,
        QVBoxLayout,
        QHBoxLayout,
        QLabel,
        QPushButton,
        QSizePolicy,
    )
    from PyQt6.QtGui import QPixmap, QImage
    from PyQt6.QtCore import Qt, QTimer
    from PyQt6 import sip

    _HAVE_QT = True
except Exception:  # pragma: no cover - exercised only headless
    _HAVE_QT = False

# Path configurations
addon_dir = Path(__file__).parents[1]
pyobj_path = addon_dir / "pyobj"
manifest_path = addon_dir / "manifest.json"

# The window is always dark, so a link must not take its color from Anki's theme.
LINK_COLOR = "#a6dcef"

# Dialog lifecycle state (GUI thread only). A modal exec() runs a nested Qt
# event loop, so without these guards timers/callbacks firing while the window
# is open can stack more "Ankimon Error" dialogs, including during shutdown.
_active_dialog: Optional["QDialog"] = None
_dialog_open: bool = False
_suppressed_count: int = 0
_profile_closing: bool = False
_profile_close_pending: Optional[object] = None
_profile_close_started_at: Optional[float] = None
_PROFILE_CLOSE_GRACE_SECONDS: float = 2.0
_quitting: bool = False
_hooked_app_id: Optional[int] = None


def _services():
    """Best-effort access to the shared service registry without importing aqt."""
    try:
        from ..services import services

        return services
    except Exception:
        return None


def _logger():
    """Best-effort access to the shared logger without importing aqt."""
    svc = _services()
    return svc.logger if svc is not None else None


def _is_deleted(obj) -> bool:
    """True when ``obj`` is a Qt wrapper whose C++ object has been destroyed."""
    return bool(_HAVE_QT and isinstance(obj, sip.wrapper) and sip.isdeleted(obj))


def _fit_dialog_height(dialog: "QDialog") -> None:
    """Resize ``dialog`` vertically to fit wrapped text without exceeding screen height."""
    primary = getattr(QApplication, "primaryScreen", None)
    screen = dialog.screen() or (primary() if callable(primary) else None)
    if screen is None:
        return
    # adjustSize() stops at two thirds of the screen, which can cut off the text.
    needed = dialog.heightForWidth(dialog.width())
    room = screen.availableGeometry().height() * 9 // 10
    dialog.resize(dialog.width(), min(needed, room))


def _dismiss_active_dialog() -> None:
    """Close the currently open error dialog if one is alive."""
    if _active_dialog is not None and not _is_deleted(_active_dialog):
        _active_dialog.reject()


def _on_app_about_to_quit() -> None:
    """Suppress new error dialogs and close any open one during application quit."""
    global _quitting, _profile_close_pending, _profile_close_started_at
    _quitting = True
    _profile_close_pending = None
    _profile_close_started_at = None
    _dismiss_active_dialog()


def _ensure_quit_hook(app) -> None:
    """Connect ``_on_app_about_to_quit`` to ``app.aboutToQuit`` once per app."""
    global _hooked_app_id
    if _hooked_app_id == id(app):
        return
    about_to_quit = getattr(app, "aboutToQuit", None)
    if about_to_quit is None or not callable(getattr(about_to_quit, "connect", None)):
        return
    svc = _services()
    prev = getattr(svc, "_error_handler_quit_cb", None) if svc is not None else None
    if prev is not None and callable(getattr(about_to_quit, "disconnect", None)):
        try:
            about_to_quit.disconnect(prev)
        except Exception:
            pass
    about_to_quit.connect(_on_app_about_to_quit)
    _hooked_app_id = id(app)
    if svc is not None:
        svc._error_handler_quit_cb = _on_app_about_to_quit


def _clear_profile_closing() -> None:
    """Clear profile-close suppression."""
    global _profile_closing, _profile_close_pending, _profile_close_started_at
    _profile_closing = False
    _profile_close_pending = None
    _profile_close_started_at = None


def _finish_profile_close_pending(token: object) -> None:
    """Mark the synchronous ``profile_will_close`` phase complete."""
    global _profile_close_pending
    if _profile_close_pending is token:
        _profile_close_pending = None


def _profile_close_abandoned(mw) -> bool:
    """True when the profile stayed open and usable after ``profile_will_close``."""
    if _profile_close_pending is not None or _quitting:
        return False
    if (
        _profile_close_started_at is not None
        and time.monotonic() - _profile_close_started_at < _PROFILE_CLOSE_GRACE_SECONDS
    ):
        return False
    closing_down = getattr(QApplication, "closingDown", None)
    if callable(closing_down) and closing_down():
        return False
    if mw is None or _is_deleted(mw) or getattr(mw, "col", None) is None:
        return False
    is_visible = getattr(mw, "isVisible", None)
    if callable(is_visible) and not is_visible():
        return False
    is_enabled = getattr(mw, "isEnabled", None)
    if callable(is_enabled) and not is_enabled():
        return False
    active_modal = getattr(QApplication, "activeModalWidget", None)
    if callable(active_modal) and active_modal() is not None:
        return False
    return True


def on_profile_will_close() -> None:
    """Dismiss any open error dialog and suppress new ones while closing a profile."""
    global _profile_closing, _profile_close_pending, _profile_close_started_at
    _profile_closing = True
    token = object()
    _profile_close_pending = token
    _profile_close_started_at = time.monotonic()
    _dismiss_active_dialog()
    if _HAVE_QT and isinstance(QApplication.instance(), QApplication):
        QTimer.singleShot(0, lambda t=token: _finish_profile_close_pending(t))


def on_profile_did_open() -> None:
    """Re-enable error dialogs after a profile opens (e.g. after switching profiles)."""
    global _profile_closing, _profile_close_pending, _profile_close_started_at
    _profile_closing = False
    _profile_close_pending = None
    _profile_close_started_at = None


def _record_suppressed_error() -> None:
    """Count a re-entrant error and show the total on the open dialog."""
    global _suppressed_count
    _suppressed_count += 1
    if _active_dialog is None or _is_deleted(_active_dialog):
        return
    notice = _active_dialog.findChild(QLabel, "suppressed_errors")
    if notice is None or _is_deleted(notice):
        return
    noun = "error" if _suppressed_count == 1 else "errors"
    notice.setText(
        f"{_suppressed_count} more {noun} occurred while this window was open "
        "(see the Ankimon log)."
    )
    notice.setVisible(True)
    layout = _active_dialog.layout()
    if layout is not None:
        layout.activate()
    _fit_dialog_height(_active_dialog)


def get_environment_info() -> str:
    """Collect add-on, Anki, Python, and OS version information."""
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        addon_ver = manifest.get("version", "unknown")
    except Exception:
        addon_ver = "unknown"

    try:
        from anki.buildinfo import version as anki_version
    except Exception:
        anki_version = "headless"

    py_ver = sys.version.split()[0]
    os_info = platform.platform()
    return f"Ankimon v{addon_ver} | Anki {anki_version} | Python {py_ver} | {os_info}"


def set_image_from_url(label: "QLabel", url: str, width: int = 140) -> None:
    """Load an image from URL in the background and display it in a QLabel."""

    def download():
        response = requests.get(url, timeout=5)
        response.raise_for_status()
        return response.content

    def show(future):
        if sip.isdeleted(label):  # The window was closed before the image arrived.
            return
        try:
            image = QImage()
            image.loadFromData(future.result())
            pixmap = QPixmap.fromImage(image)
            if not pixmap.isNull():
                pixmap = pixmap.scaledToWidth(
                    width, Qt.TransformationMode.SmoothTransformation
                )
                label.setPixmap(pixmap)
                label.setAlignment(
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop
                )
            else:
                label.setText("Image failed to load")
        except Exception:
            label.setText("Image failed to load")

    # As wide as the image from the start, so that the window keeps its width.
    label.setFixedWidth(width)
    label.setWordWrap(True)
    try:
        from ..background_ops import run_in_background

        run_in_background(download, show)
    except Exception:
        # Early in start-up Anki may have no task manager. Open without the image.
        label.setText("Image failed to load")


def scrub_traceback(tb_text: str) -> str:
    """Sanitize traceback text by removing user paths."""
    username = os.path.expanduser("~").split(os.sep)[-1]
    patterns = [
        rf"/home/{username}",
        rf"/Users/{username}",
        rf"[A-Z]:/Users/{username}",
        rf"[A-Z]:\\Users\\{username}",
        rf"/usr/home/{username}",
        rf"/export/home/{username}",
    ]
    for pattern in patterns:
        tb_text = re.sub(pattern, "/home/USER", tb_text, flags=re.IGNORECASE)
    return tb_text


def load_error_images(json_path: Path) -> Dict[str, str]:
    """Load and select random error image metadata."""
    default_image = {"path": "", "credit": "", "url": ""}
    try:
        with open(json_path, "r", encoding="utf-8") as f:
            error_images = json.load(f)
        return random.choice(error_images)
    except Exception as e:
        logger = _logger()
        if logger is not None:
            logger.log("error", f"Failed to load error images: {str(e)}")
        return default_image


def _display_text(text: str) -> str:
    """Prepare plain text for the window: shorten, allow wrapping, escape."""
    shown = "\n".join(text[:500].split("\n")[:12])
    if shown != text:
        shown += "…"
    # A line can break at a zero-width space: after the separators in a path, and
    # inside a very long word, which Qt does not wrap.
    shown = re.sub(r"(?<=\w)([\\/=(]+)", "\\1\u200b", shown)
    shown = re.sub(r"([^\s\u200b]{40})", "\\1\u200b", shown)
    return html.escape(shown)


def create_error_label(message: str, exception: Exception) -> "QLabel":
    """Create error label with just the message and exception (no environment info)."""
    label = QLabel(
        f"<span style='font-size:32px; color:#ffcc00; vertical-align:middle;'>&#9888;</span> "
        f"<span style='font-size:15px; font-weight:600; vertical-align:middle;'>{_display_text(message)}</span><br>"
        f"<pre style='font-size:12px; margin-top:6px; color:#a0a0a0; white-space:pre-wrap;'>"
        f"{_display_text(str(exception))}"
        "</pre>"
    )
    label.setTextFormat(Qt.TextFormat.RichText)
    label.setWordWrap(True)
    label.setMinimumWidth(420)
    return label


def create_credit_label(chosen_image: Dict[str, str]) -> "Optional[QLabel]":
    """Create image credit label with optional link."""
    if not chosen_image.get("credit") or not chosen_image.get("url"):
        return None

    label = QLabel(
        f'<a href="{chosen_image["url"]}" style="color:{LINK_COLOR}">{chosen_image["credit"]}</a>'
    )
    label.setTextFormat(Qt.TextFormat.RichText)
    label.setOpenExternalLinks(True)
    label.setAlignment(Qt.AlignmentFlag.AlignRight)
    label.setStyleSheet("font-size:10px; color:#aaa;")
    label.setWordWrap(True)
    label.setFixedWidth(140)
    label.setSizePolicy(
        QSizePolicy.Policy.Preferred, QSizePolicy.Policy.MinimumExpanding
    )
    return label


def build_dialog_ui(
    dialog: "QDialog", message: str, exception: Exception, chosen_image: Dict[str, str]
) -> None:
    """Construct dialog UI layout without environment info display."""
    main_layout = QHBoxLayout(dialog)
    main_layout.setContentsMargins(24, 18, 24, 18)
    main_layout.setSpacing(18)

    # Left panel (error information)
    left_layout = QVBoxLayout()
    left_layout.setSpacing(10)
    left_layout.addWidget(create_error_label(message, exception))

    # Friendly message
    friendly_label = QLabel("<i>But no worries, just stay cool!</i> 😎")
    friendly_label.setStyleSheet("color: #a6dcef; font-size: 13px; margin-bottom: 2px;")
    friendly_label.setAlignment(Qt.AlignmentFlag.AlignLeft)
    friendly_label.setWordWrap(True)
    left_layout.addWidget(friendly_label)

    from ..functions.url_functions import BUG_REPORT_URL

    links = (
        f'<a href="https://discord.gg/rGNywfX436" style="color:{LINK_COLOR}"><b>Report on Discord</b></a> | '
        f'<a href="{BUG_REPORT_URL}" style="color:{LINK_COLOR}">Report on GitHub</a>'
    )
    links_label = QLabel(links)
    links_label.setTextFormat(Qt.TextFormat.RichText)
    links_label.setOpenExternalLinks(True)
    links_label.setAlignment(Qt.AlignmentFlag.AlignLeft)
    links_label.setStyleSheet("margin-bottom: 4px; font-size: 12px;")
    left_layout.addWidget(links_label)

    suppressed_label = QLabel()
    suppressed_label.setObjectName("suppressed_errors")
    suppressed_label.setStyleSheet("color: #a0a0a0; font-size: 11px;")
    suppressed_label.setWordWrap(True)
    suppressed_label.setVisible(False)
    left_layout.addWidget(suppressed_label)

    # Action buttons
    button_layout = QHBoxLayout()
    for btn in [("Copy Debug Info", "copy"), ("OK", "ok")]:
        button = QPushButton(btn[0])
        button.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)
        button.setObjectName(btn[1])
        button_layout.addWidget(button)
    left_layout.addLayout(button_layout)

    # Right panel (image and credit)
    right_layout = QVBoxLayout()
    right_layout.setSpacing(6)

    # Image display
    image_label = QLabel()
    if chosen_image["path"].startswith("http"):
        set_image_from_url(image_label, chosen_image["path"], width=140)
    elif chosen_image["path"]:
        local_path = addon_dir / chosen_image["path"]
        if local_path.exists():
            pixmap = QPixmap(str(local_path))
            if not pixmap.isNull():
                pixmap = pixmap.scaledToWidth(
                    140, Qt.TransformationMode.SmoothTransformation
                )
                image_label.setPixmap(pixmap)
                image_label.setAlignment(
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop
                )
            else:
                image_label.setText("Image failed to load")
    right_layout.addWidget(image_label, alignment=Qt.AlignmentFlag.AlignRight)

    # Credit display
    if credit_label := create_credit_label(chosen_image):
        right_layout.addWidget(credit_label, alignment=Qt.AlignmentFlag.AlignRight)

    right_layout.addStretch()

    # Combine layouts
    main_layout.addLayout(left_layout)
    main_layout.addLayout(right_layout)
    dialog.setLayout(main_layout)


def setup_dialog_style(dialog: "QDialog") -> None:
    """Apply consistent visual styling to the dialog."""
    dialog.setStyleSheet("""
        QDialog {
            background: #23272e;
            border-radius: 10px;
        }
        QLabel {
            color: #f3f3f3;
        }
        QPushButton {
            font-size: 13px;
            min-width: 100px;
            min-height: 28px;
            border-radius: 5px;
            padding: 5px 12px;
            background: #363b45;
            color: #fff;
            border: 1.2px solid #4b5162;
        }
        QPushButton:focus, QPushButton:hover {
            background: #434a5b;
            border: 1.2px solid #43d675;
            color: #43d675;
        }
        QPushButton:pressed {
            background: #23272e;
            color: #43d675;
        }
    """)


def show_warning_with_traceback(
    parent=None,
    exception: Optional[Exception] = None,
    message: str = "An error occurred during execution.",
) -> None:
    """Report an error: always log + emit an ``error`` event; show the rich Qt
    dialog only when a Qt runtime is available.

    ``parent`` defaults to None; under Anki the dialog parents itself to ``mw``.
    Headless, there is no dialog — the structured event is the record.
    """
    if not exception:
        raise ValueError("An exception must be provided.")

    # Generate and sanitize traceback
    tb_text = scrub_traceback(traceback.format_exc())
    env_info = get_environment_info()

    # Observable record (works everywhere).
    logger = _logger()
    if logger is not None:
        logger.log("error", f"{message}: {exception}\n{env_info}\n{tb_text}")
    try:
        from ..events import events

        events.emit(
            "error", message=message, exception=str(exception), traceback=tb_text
        )
    except Exception:
        pass

    # No GUI → done.
    if not _HAVE_QT:
        return

    # Same hard Qt violation as the thread check below, for the other reason a
    # QWidget can be unbuildable: PyQt6 being IMPORTABLE (_HAVE_QT above) is not
    # the same as an application existing. Without a QApplication, constructing
    # the dialog aborts the process at the C++ level. This function is the funnel
    # every `except Exception` in the add-on reaches, so on a dev box running the
    # Tier-1 harness that turned any recoverable error into a force-close —
    # exactly inverting this module's purpose, which is to make errors
    # observable. Headless we stop after the log + error event above.
    # isinstance, not `is None`: QApplication.instance() is inherited from
    # QCoreApplication and returns whatever application exists, so a console-only
    # QCoreApplication reads as non-None and the QDialog below aborts anyway.
    app = QApplication.instance()
    if not isinstance(app, QApplication):
        return

    # Constructing a QWidget/QDialog off the Qt GUI thread is a hard Qt violation
    # that aborts the process at the C++ level (a "force-close", not a catchable
    # Python error). Background workers — notably mobile bulk auto-resolve
    # (ShopObj.startBulkResolve's bg_resolve thread) — funnel simulation
    # exceptions here, so when we are not on the GUI thread we stop after the
    # log + error-event above (the durable record) rather than building a dialog.
    try:
        from ..utils import is_main_thread

        if not is_main_thread():
            return
    except Exception:
        pass

    _ensure_quit_hook(app)

    try:
        from aqt import mw as _mw
    except Exception:
        _mw = None

    if _profile_closing and _profile_close_abandoned(_mw):
        _clear_profile_closing()

    closing_down = getattr(QApplication, "closingDown", None)
    if _quitting or _profile_closing or (callable(closing_down) and closing_down()):
        return

    global _active_dialog, _dialog_open, _suppressed_count
    if _dialog_open:
        _record_suppressed_error()
        return

    if parent is None:
        if _mw is not None and _is_deleted(_mw):
            return
        parent = _mw
    elif _is_deleted(parent):
        if _mw is not None and not _is_deleted(_mw):
            parent = _mw
        elif _mw is not None:
            return
        else:
            parent = None

    _dialog_open = True
    _suppressed_count = 0
    try:
        # Load error images
        error_json_path = pyobj_path / "error_images.json"
        chosen_image = load_error_images(error_json_path)

        # Create and configure dialog
        from ..functions.gui_functions import set_window_icon

        dialog = QDialog(parent)
        set_window_icon(dialog)
        dialog.setWindowTitle("Ankimon Error")
        dialog.setModal(True)

        # Build UI components (without env_info parameter)
        build_dialog_ui(dialog, message, exception, chosen_image)
        setup_dialog_style(dialog)

        # Configure button actions
        copy_button = dialog.findChild(QPushButton, "copy")
        ok_button = dialog.findChild(QPushButton, "ok")

        def copy_debug_info():
            # Wrap in triple backticks for markdown code block formatting
            full_debug = (
                f"```python\n{env_info}\n\n{message} {exception!s}\n\n{tb_text}\n```"
            )
            if _mw is not None and not _is_deleted(_mw):
                _mw.app.clipboard().setText(full_debug)

            # The button says it, because a low screen may have no room for another line.
            copy_button.setText("Debug info copied!")

        copy_button.clicked.connect(copy_debug_info)
        ok_button.clicked.connect(dialog.accept)

        # Finalize and show dialog
        _active_dialog = dialog
        dialog.adjustSize()
        _fit_dialog_height(dialog)
        if _quitting or _profile_closing:
            return
        dialog.exec()
    finally:
        _active_dialog = None
        _dialog_open = False
        _suppressed_count = 0
