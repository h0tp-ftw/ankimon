"""The Ankimon Error window: what it shows, how large it is, and when it opens."""

from concurrent.futures import Future
import importlib
from pathlib import Path
import subprocess
import sys
from types import ModuleType, SimpleNamespace

import pytest

QtCore = pytest.importorskip("PyQt6.QtCore")
QtGui = pytest.importorskip("PyQt6.QtGui")
QtWidgets = pytest.importorskip("PyQt6.QtWidgets")

from PyQt6 import sip  # noqa: E402

from test_table_text_colors import _colors  # noqa: E402

COMPARE = "'<' not supported between instances of 'str' and 'int' <b>&amp;</b>"
OFFLINE = (
    "HTTPSConnectionPool(host='raw.githubusercontent.com', port=443): Max retries "
    "exceeded with url: /h0tp-ftw/ankimon/refs/heads/main/assets/HelpInfos/HelpInfos"
    ".html (Caused by NameResolutionError(\"HTTPSConnection(host='raw.githubuser"
    "content.com', port=443): Failed to resolve 'raw.githubusercontent.com'\"))"
)
LOCKED = (
    "[WinError 32] The process cannot access the file because it is being used by "
    r"another process: 'C:\\Users\\player\\AppData\\Roaming\\Anki2\\addons21\\1908235"
    r"722\\user_files\\ankimon.db'"
)
PICTURE = {"path": "https://example.com/a.png", "credit": "Artist", "url": "https://x"}


class _Main(QtWidgets.QWidget):
    """Stands in for Anki's main window. Keeps background tasks until a test runs them."""

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.tasks = []
        self.taskman = SimpleNamespace(
            run_in_background=lambda task, done: self.tasks.append((task, done))
        )

    def run_tasks(self):
        for task, done in self.tasks:
            future = Future()
            try:
                future.set_result(task())
            except Exception as e:
                future.set_exception(e)
            done(future)


@pytest.fixture
def window(monkeypatch, qapp):
    """Open the error window and call ``check(dialog)`` instead of waiting for OK."""
    monkeypatch.delitem(sys.modules, "Ankimon.pyobj.error_handler", raising=False)
    handler = importlib.import_module("Ankimon.pyobj.error_handler")
    icons = ModuleType("Ankimon.functions.gui_functions")
    icons.set_window_icon = lambda dialog: None
    monkeypatch.setitem(sys.modules, icons.__name__, icons)
    monkeypatch.setattr(handler, "load_error_images", lambda path: PICTURE)

    def download(*args, **kwargs):
        window.downloads += 1
        if window.picture is None:
            raise OSError("no connection")
        return SimpleNamespace(content=window.picture, raise_for_status=lambda: None)

    monkeypatch.setattr(handler, "requests", SimpleNamespace(get=download))

    def show(check, exception="boom", message="Something failed:", mw="anki"):
        host = _Main(qapp) if mw == "anki" else mw
        aqt = ModuleType("aqt")
        aqt.mw = host
        monkeypatch.setitem(sys.modules, "aqt", aqt)
        opened = []

        def open_window(dialog):
            opened.append(dialog)
            dialog.show()
            qapp.processEvents()
            check(dialog)
            dialog.close()

        monkeypatch.setattr(QtWidgets.QDialog, "exec", open_window)
        handler.show_warning_with_traceback(
            exception=ValueError(exception), message=message
        )
        assert len(opened) == 1, "the window did not open"
        return host

    window = SimpleNamespace(show=show, downloads=0, picture=None)
    return window


def _shown(dialog):
    document = QtGui.QTextDocument()
    document.setHtml(dialog.findChild(QtWidgets.QLabel).text())
    return document.toPlainText().replace("\u200b", "")


def _picture_label(dialog):
    return dialog.layout().itemAt(1).layout().itemAt(0).widget()


def test_the_window_shows_the_text_as_python_wrote_it(window, qapp):
    def check(dialog):
        assert f"At <enemy>: {COMPARE}" in _shown(dialog)
        assert _shown(dialog).count(COMPARE) == 2
        copy = dialog.findChild(QtWidgets.QPushButton, "copy")
        copy.click()
        assert copy.text() == "Debug info copied!"
        assert f"At <enemy>: {COMPARE} {COMPARE}\n" in qapp.clipboard().text()

    window.show(check, COMPARE, f"At <enemy>: {COMPARE}")


@pytest.mark.parametrize(
    "text",
    [OFFLINE, LOCKED, "x" * 9000, "many words " * 900, "a line\n" * 300],
    ids=["offline", "locked file", "one word", "many words", "many lines"],
)
def test_the_window_fits_on_a_laptop_screen(window, qapp, text):
    def check(dialog):
        label = dialog.findChild(QtWidgets.QLabel)
        size = dialog.size()
        assert size.width() <= 800 and size.height() <= 700, size
        assert label.width() >= label.minimumSizeHint().width(), "cut off at the side"
        assert label.height() >= label.heightForWidth(label.width()), "cut off below"

        dialog.findChild(QtWidgets.QPushButton, "copy").click()
        qapp.processEvents()
        assert dialog.size() == size, "the window must not move under the pointer"
        assert text in qapp.clipboard().text(), "the copied text must stay complete"

    window.show(check, text, f"An error occurred: {text}")


def test_the_links_can_be_read_in_both_themes(window):
    def check(dialog):
        colors = {}
        for label in dialog.findChildren(QtWidgets.QLabel):
            if "<a " in label.text():
                colors |= _colors(label.text(), "#23272e")
        for link in ("Report on Discord", "Report on GitHub", "Artist"):
            assert (colors[link] or 0) >= 4.5, (link, colors[link])

    window.show(check)


def test_the_window_opens_before_its_picture_is_downloaded(window):
    picture = QtCore.QBuffer()
    image = QtGui.QImage(280, 200, QtGui.QImage.Format.Format_RGB32)
    image.save(picture, "PNG")
    window.picture = bytes(picture.data())

    def check(dialog):
        mw = dialog.parent()
        label = _picture_label(dialog)
        width = dialog.width()
        assert window.downloads == 0 and label.pixmap().isNull()
        mw.run_tasks()
        assert window.downloads == 1 and label.pixmap().width() == 140
        QtWidgets.QApplication.processEvents()
        assert dialog.width() == width, "the picture must not widen the window"

        window.picture = None  # The connection fails.
        mw.run_tasks()
        assert label.text() == "Image failed to load"

    mw = window.show(check)
    # The picture may also arrive when the window is already gone.
    sip.delete(mw.findChild(QtWidgets.QDialog))
    mw.run_tasks()


def test_the_window_opens_while_anki_is_still_starting(window, qapp):
    def check(dialog):
        assert "boom" in _shown(dialog)
        assert _picture_label(dialog).text() == "Image failed to load"

    window.show(check, mw=None)
    window.show(check, mw=QtWidgets.QWidget())  # A main window without taskman.
    assert window.downloads == 0


def _fresh_handler(monkeypatch, qapp):
    """Import a clean ``error_handler`` with stubbed ``aqt`` and no network."""
    monkeypatch.delitem(sys.modules, "Ankimon.pyobj.error_handler", raising=False)
    handler = importlib.import_module("Ankimon.pyobj.error_handler")
    icons = ModuleType("Ankimon.functions.gui_functions")
    icons.set_window_icon = lambda dialog: None
    monkeypatch.setitem(sys.modules, icons.__name__, icons)
    monkeypatch.setattr(handler, "load_error_images", lambda path: PICTURE)
    monkeypatch.setattr(
        handler,
        "requests",
        SimpleNamespace(get=lambda *a, **k: (_ for _ in ()).throw(OSError("offline"))),
    )
    host = _Main(qapp)
    aqt = ModuleType("aqt")
    aqt.mw = host
    monkeypatch.setitem(sys.modules, "aqt", aqt)
    return handler, host


def test_reentrant_errors_do_not_stack_dialogs(monkeypatch, qapp):
    from Ankimon.events import events

    handler, _host = _fresh_handler(monkeypatch, qapp)
    opened = []
    seen = []

    def open_window(dialog):
        opened.append(dialog)
        dialog.show()
        qapp.processEvents()
        if len(opened) == 1:
            for idx in range(12):
                handler.show_warning_with_traceback(
                    exception=RuntimeError(f"nested-{idx}"),
                    message=f"Nested failure {idx}",
                )
            qapp.processEvents()
            notice = dialog.findChild(QtWidgets.QLabel, "suppressed_errors")
            assert notice is not None and not notice.isHidden()
            assert (
                notice.text()
                == "12 more errors occurred while this window was open (see the Ankimon log)."
            )
            size = dialog.size()
            assert size.width() <= 800 and size.height() <= 700, size
        dialog.close()

    monkeypatch.setattr(QtWidgets.QDialog, "exec", open_window)
    events.enable(sink=seen.append)
    try:
        handler.show_warning_with_traceback(
            exception=ValueError("first"), message="First failure"
        )
        assert len(opened) == 1, "re-entrant errors stacked extra dialogs"
        assert sum(ev.get("type") == "error" for ev in seen) == 13

        # Once the first dialog closes, a later error opens normally.
        handler.show_warning_with_traceback(
            exception=ValueError("after"), message="Later failure"
        )
        assert len(opened) == 2
        assert sum(ev.get("type") == "error" for ev in seen) == 14
    finally:
        events.disable()


def test_profile_close_dismisses_and_blocks_until_reopen(monkeypatch, qapp):
    from Ankimon.events import events

    handler, _host = _fresh_handler(monkeypatch, qapp)
    opened = []
    seen = []

    def fake_exec(dialog):
        opened.append(dialog)
        dialog.show()
        dialog.close()

    monkeypatch.setattr(QtWidgets.QDialog, "exec", fake_exec)
    events.enable(sink=seen.append)
    try:
        handler.on_profile_will_close()
        handler.show_warning_with_traceback(
            exception=ValueError("closing"), message="During close"
        )
        assert opened == []
        assert any(ev.get("message") == "During close" for ev in seen)

        handler.on_profile_did_open()
        handler.show_warning_with_traceback(
            exception=ValueError("reopened"), message="After reopen"
        )
        assert len(opened) == 1
    finally:
        events.disable()

    # With a real QDialog.exec() running, profile close must dismiss it cleanly.
    monkeypatch.undo()
    handler, _host = _fresh_handler(monkeypatch, qapp)
    results = []
    real_exec = QtWidgets.QDialog.exec

    def tracked_exec(dialog):
        QtCore.QTimer.singleShot(0, handler.on_profile_will_close)
        res = real_exec(dialog)
        results.append(res)
        return res

    monkeypatch.setattr(QtWidgets.QDialog, "exec", tracked_exec)
    handler.show_warning_with_traceback(
        exception=ValueError("open"), message="Open during close"
    )
    assert results == [QtWidgets.QDialog.DialogCode.Rejected]
    assert handler._active_dialog is None
    assert handler._dialog_open is False


def test_cancelled_profile_close_restores_error_dialogs(monkeypatch, qapp):
    from Ankimon.events import events

    handler, host = _fresh_handler(monkeypatch, qapp)
    host.col = object()
    host.show()
    qapp.processEvents()
    opened = []
    seen = []

    def fake_exec(dialog):
        opened.append(dialog)
        dialog.show()
        dialog.close()

    monkeypatch.setattr(QtWidgets.QDialog, "exec", fake_exec)
    clock = [100.0]
    monkeypatch.setattr(handler, "time", SimpleNamespace(monotonic=lambda: clock[0]))
    events.enable(sink=seen.append)
    prompt = None
    try:
        # Inside profile_will_close (before the event loop yields), still suppressed.
        handler.on_profile_will_close()
        handler.show_warning_with_traceback(
            exception=ValueError("sync-close"), message="During close hook"
        )
        assert opened == []

        # After the event loop turns, still suppressed during the grace period
        # even while mw is visible/enabled with an open collection and no modal
        # (e.g. while Anki waits asynchronously for an editor save).
        qapp.processEvents()
        handler.show_warning_with_traceback(
            exception=ValueError("async-save"), message="During async editor save"
        )
        assert opened == []
        assert handler._profile_closing is True

        # While Anki's Discard / Keep editing modal is open, still suppressed
        # even after the grace period elapses.
        prompt = QtWidgets.QMessageBox(host)
        prompt.setWindowModality(QtCore.Qt.WindowModality.WindowModal)
        prompt.open()
        qapp.processEvents()
        clock[0] += handler._PROFILE_CLOSE_GRACE_SECONDS + 0.1
        handler.show_warning_with_traceback(
            exception=ValueError("prompt-open"), message="During discard prompt"
        )
        assert opened == []

        # Cancelling close with Keep editing closes the prompt and leaves mw active.
        prompt.close()
        prompt = None
        qapp.processEvents()
        handler.show_warning_with_traceback(
            exception=ValueError("after-cancel"), message="After keep editing"
        )
        assert len(opened) == 1
        assert handler._profile_closing is False

        # A real close disables mw (before_sync), hides mw, or clears mw.col,
        # and stays suppressed even after the grace period expires.
        handler.on_profile_will_close()
        host.setEnabled(False)
        qapp.processEvents()
        clock[0] += handler._PROFILE_CLOSE_GRACE_SECONDS + 0.1
        handler.show_warning_with_traceback(
            exception=ValueError("real-close-disabled"), message="Disabled during close"
        )
        assert len(opened) == 1

        host.setEnabled(True)
        host.col = None
        handler.show_warning_with_traceback(
            exception=ValueError("real-close-no-col"), message="Collection unloaded"
        )
        assert len(opened) == 1

        host.col = object()
        host.hide()
        handler.show_warning_with_traceback(
            exception=ValueError("real-close-hidden"), message="Window hidden"
        )
        assert len(opened) == 1

        assert sum(ev.get("type") == "error" for ev in seen) == 7
    finally:
        if prompt is not None:
            prompt.close()
        host.close()
        events.disable()


def test_shutdown_and_deleted_parent_skip_dialog(monkeypatch, qapp):
    from Ankimon.events import events

    handler, host = _fresh_handler(monkeypatch, qapp)
    opened = []
    seen = []

    def fake_exec(dialog):
        opened.append(dialog)
        dialog.show()
        dialog.close()

    monkeypatch.setattr(QtWidgets.QDialog, "exec", fake_exec)
    events.enable(sink=seen.append)
    try:
        # closingDown() == True skips the dialog while still emitting the event.
        monkeypatch.setattr(QtWidgets.QApplication, "closingDown", staticmethod(lambda: True))
        handler.show_warning_with_traceback(
            exception=ValueError("closing-down"), message="Closing down"
        )
        assert opened == []
        monkeypatch.setattr(QtWidgets.QApplication, "closingDown", staticmethod(lambda: False))

        # Deleted custom parent falls back to the alive main window.
        dead_parent = QtWidgets.QWidget()
        sip.delete(dead_parent)
        handler.show_warning_with_traceback(
            parent=dead_parent, exception=ValueError("dead-parent"), message="Dead parent"
        )
        assert len(opened) == 1
        assert opened[0].parent() is host

        # Deleted main window skips the dialog without raising RuntimeError.
        sip.delete(host)
        handler.show_warning_with_traceback(
            exception=ValueError("dead-mw"), message="Dead mw"
        )
        assert len(opened) == 1

        # aboutToQuit handler suppresses any further dialogs.
        handler2, _host2 = _fresh_handler(monkeypatch, qapp)
        handler2._on_app_about_to_quit()
        handler2.show_warning_with_traceback(
            exception=ValueError("after-quit"), message="After quit"
        )
        assert len(opened) == 1
        assert sum(ev.get("type") == "error" for ev in seen) == 4
    finally:
        events.disable()


def test_real_nested_exec_and_app_quit_subprocess():
    src = str(Path(__file__).resolve().parent.parent / "src")
    script = f"""
import os, sys, types
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, {src!r})

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication, QDialog, QWidget

for pkg in ("Ankimon", "Ankimon.pyobj", "Ankimon.functions"):
    m = types.ModuleType(pkg)
    m.__path__ = [{src!r} + "/Ankimon" + pkg[len("Ankimon"):].replace(".", "/")]
    m.__package__ = pkg
    sys.modules[pkg] = m

app = QApplication([])
mw = QWidget()
mw.app = app
mw.show()

aqt = types.ModuleType("aqt")
aqt.mw = mw
sys.modules["aqt"] = aqt

icons = types.ModuleType("Ankimon.functions.gui_functions")
icons.set_window_icon = lambda dialog: None
sys.modules["Ankimon.functions.gui_functions"] = icons

from Ankimon.events import events
from Ankimon.pyobj import error_handler

error_handler.load_error_images = lambda path: {{"path": "", "credit": "", "url": ""}}
seen = []
events.enable(sink=seen.append)

orig_exec = QDialog.exec
exec_calls = []

def counting_exec(self):
    exec_calls.append(self)
    return orig_exec(self)

QDialog.exec = counting_exec

def fire_nested():
    for i in range(12):
        error_handler.show_warning_with_traceback(
            exception=RuntimeError(f"nested-{{i}}"),
            message=f"Nested {{i}}",
        )
    QTimer.singleShot(10, app.quit)

def start():
    QTimer.singleShot(10, fire_nested)
    error_handler.show_warning_with_traceback(
        exception=ValueError("initial"),
        message="Initial",
    )
    # After app.quit() has fired, further errors must not open a dialog.
    error_handler.show_warning_with_traceback(
        exception=ValueError("after-quit"),
        message="After quit",
    )

QTimer.singleShot(0, start)
app.exec()

assert len(exec_calls) == 1, f"expected 1 dialog exec, got {{len(exec_calls)}}"
assert sum(ev.get("type") == "error" for ev in seen) == 14, len(seen)
print("OK")
"""
    proc = subprocess.run(
        [sys.executable, "-c", script], capture_output=True, text=True, timeout=60
    )
    assert proc.returncode == 0, f"stdout={proc.stdout}\nstderr={proc.stderr}"
    assert "OK" in proc.stdout
