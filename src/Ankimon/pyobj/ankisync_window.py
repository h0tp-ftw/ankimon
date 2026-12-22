"""The AnkiSync pop-up: a pixel UI page that shows one step and returns one answer.

``AnkiSyncWindow.ask`` blocks like any modal dialog. The page never decides
anything: it gets a plain payload, and closing it always means Cancel.
"""

import json

from aqt import QDialog, QVBoxLayout, QWebEngineView
from aqt.qt import QApplication, QColor, QUrl, QWebEngineProfile, QWebEngineScript
from aqt.theme import theme_manager
from PyQt6.QtCore import QObject, pyqtSlot
from PyQt6.QtWebChannel import QWebChannel

from ..ankimon_items_web import web_theme
from ..ankimon_items_web.shop_obj import SafeWebEnginePage
from ..ankimon_items_web.title_bar import paint_title_bar
from ..functions.gui_functions import set_window_icon
from ..resources import addon_dir
from ..services import services
from ..sync_code import check_pairing_code

PAGE = addon_dir / "ankisync_web" / "ankisync.html"
SIZE = (840, 590)
COMPACT = (560, 300)  # A question without the picture of the two computers


class SyncBridge(QObject):
    """Everything the page can do: answer the step that is open."""

    def __init__(self, window):
        super().__init__(window)
        self._w = window

    @pyqtSlot()
    def ready(self):
        self._w.page_ready()

    @pyqtSlot(int)
    def answer(self, index):
        self._w.answer(index)

    @pyqtSlot(str)
    def answerCode(self, text):
        self._w.answer_code(text)

    @pyqtSlot()
    def cancel(self):
        self._w.reject()

    @pyqtSlot()
    def copyCode(self):
        words = self._w.step.get("words")
        if words:
            QApplication.clipboard().setText(" ".join(words))

    @pyqtSlot(str, result="QVariant")
    def checkCode(self, text):
        return check_pairing_code(text)


class AnkiSyncWindow(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        set_window_icon(self)
        self.step = {}
        self._answer = None
        self._ready = False
        self._size = None

        self._theme = theme = web_theme.resolve_theme(
            services.settings.get("gui.web_theme", web_theme.MATCH_ANKI),
            theme_manager.night_mode,
        )
        background = web_theme.WINDOW_BACKGROUND[theme]
        self.setStyleSheet(f"QDialog {{ background-color: {background}; }}")

        # Qt deletes children in the order they were added, and a page must go
        # before its profile. The private profile keeps other add-ons out.
        view = QWebEngineView(self)
        profile = QWebEngineProfile(self)
        self._page = SafeWebEnginePage(profile, "ankisync", services.logger, view)
        self._page.setBackgroundColor(QColor(background))
        script = QWebEngineScript()
        script.setName("ankimon-theme")
        script.setSourceCode(web_theme.theme_script(theme))
        script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
        script.setWorldId(QWebEngineScript.ScriptWorldId.ApplicationWorld)
        self._page.scripts().insert(script)
        channel = QWebChannel(self._page)
        channel.registerObject("sync", SyncBridge(self))
        self._page.setWebChannel(channel)
        view.setPage(self._page)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(view)
        self._view = view
        view.setUrl(QUrl.fromLocalFile(PAGE.as_posix()))

    def ask(self, step):
        """Show ``step`` and return the chosen index, the typed code or None."""
        self.step = step
        self._answer = None
        compact = step.get("compact", False)
        self.setWindowTitle("Ankimon" if compact else "AnkiSync")
        self._fit(COMPACT if compact else SIZE)
        self._show_step()
        self._view.setFocus()
        self.exec()
        self.step = {}
        return self._answer

    def showEvent(self, event):
        super().showEvent(event)
        # Every step shows the window again, which can bring a plain bar back.
        paint_title_bar(self, self._theme)

    def _fit(self, size):
        """Resize for another kind of step, but keep a size that the player set."""
        if size == self._size:
            return
        self._size = size
        width, height = size
        available = self.screen().availableGeometry()
        self.setMinimumSize(360, min(height, 360))
        self.resize(
            min(width, available.width() - 32), min(height, available.height() - 48)
        )

    def page_ready(self):
        self._ready = True
        self._show_step()

    def _show_step(self):
        if self._ready and self.step:
            sprites = services.settings.get("gui.show_sprites_across_ankimon", True)
            self._page.runJavaScript(
                "document.body.classList.toggle('ankimon-sprites-hidden', "
                f"{json.dumps(not sprites)}); showStep({json.dumps(self.step)});"
            )

    def answer(self, index):
        if 0 <= index < len(self.step.get("options", ())):
            self._finish(index)

    def answer_code(self, text):
        if self.step.get("step") == "join" and check_pairing_code(text)["ok"]:
            self._finish(text)

    def _finish(self, answer):
        self._answer = answer
        self.accept()
