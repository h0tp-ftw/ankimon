"""The Ankimon Error window: what it shows, how large it is, and when it opens."""

from concurrent.futures import Future
import importlib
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
