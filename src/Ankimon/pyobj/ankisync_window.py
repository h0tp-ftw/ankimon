"""The AnkiSync window: a pixel UI page that shows one step and returns one answer.

``AnkiSyncWindow.ask`` blocks like any modal dialog. The page never decides
anything: it gets a plain payload, and closing it always means Cancel.
"""

import json

from aqt import QDialog, QVBoxLayout, QWebEngineView
from aqt.qt import QApplication, QColor, Qt, QTimer, QUrl
from aqt.qt import QWebEngineProfile, QWebEngineScript
from aqt.theme import theme_manager
from PyQt6.QtCore import QObject, pyqtSlot
from PyQt6.QtWebChannel import QWebChannel

from .. import older_anki
from ..ankimon_items_web import web_theme
from ..ankimon_items_web.channel_policy import register_screen_bridges
from ..ankimon_items_web.shop_obj import SafeWebEnginePage
from ..ankimon_items_web.title_bar import paint_title_bar
from ..functions.gui_functions import set_window_icon
from ..resources import addon_dir
from ..services import services
from ..sync_code import check_pairing_code
from ..ui_port import BACK

SCREEN = "ankisync"
PAGE = addon_dir / "ankisync_web" / "ankisync.html"


class SyncBridge(QObject):
    """Everything the page can do: answer the step that is open."""

    def __init__(self, window):
        super().__init__(window)
        self._w = window

    @pyqtSlot()
    def ready(self):
        self._w.page_ready()

    @pyqtSlot(int, int)
    def fit(self, width, height):
        self._w.fit(width, height)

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
    def back(self):
        self._w.go_back()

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
        self._flip = None
        self._answer = None
        self._ready = False
        self._placed = False

        self._theme = theme = web_theme.resolve_theme(
            services.settings.get("gui.web_theme", web_theme.MATCH_ANKI),
            theme_manager.night_mode,
        )
        background = web_theme.WINDOW_BACKGROUND[theme]
        self.setStyleSheet(f"QDialog {{ background-color: {background}; }}")

        # Qt deletes children in the order they were added, and a page must go
        # before its profile. The private profile keeps other add-ons out.
        view = QWebEngineView(self)
        view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        profile = QWebEngineProfile(self)
        self._page = SafeWebEnginePage(profile, SCREEN, services.logger, view)
        self._page.setBackgroundColor(QColor(background))
        script = QWebEngineScript()
        script.setName("ankimon-theme")
        script.setSourceCode(web_theme.theme_script(theme))
        script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
        script.setWorldId(QWebEngineScript.ScriptWorldId.ApplicationWorld)
        self._page.scripts().insert(script)
        older_anki.fix_pages(self._page)
        channel = QWebChannel(self._page)
        register_screen_bridges(channel, SCREEN, {"sync": SyncBridge(self)})
        self._page.setWebChannel(channel)
        view.setPage(self._page)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(view)
        self._view = view

        # Without its page, nobody would see what locks Anki.
        view.loadFinished.connect(lambda ok: ok or self.reject())
        self._page.renderProcessTerminated.connect(lambda *_: self.reject())
        self._patience = QTimer(self)
        self._patience.setSingleShot(True)
        self._patience.setInterval(2000)
        self._patience.timeout.connect(lambda: self.setWindowOpacity(1))
        view.setUrl(QUrl.fromLocalFile(PAGE.as_posix()))

    def ask(self, step, flip=None):
        """Show ``step`` and return the chosen index, the typed code, BACK or None.

        ``flip`` changes the option that is a switch, and returns what to show from
        then on. The window stays open.
        """
        self.step, self._flip = step, flip
        self._answer = None
        self.setWindowTitle(step["window"])
        # The page says how large the window is. It is out of sight until then.
        self.setWindowOpacity(0)
        self._patience.start()
        self._show_step()
        self._view.setFocus()
        self.exec()
        self._patience.stop()
        self.step, self._flip = {}, None
        return self._answer

    def showEvent(self, event):
        super().showEvent(event)
        # Every step shows the window again, which can bring a plain bar back.
        paint_title_bar(self, self._theme)

    def fit(self, width, height):
        """Take the size of the page, around the same middle, and come into sight."""
        if not self.step:
            return
        room = self.screen().availableGeometry()
        frame, over = self.frameGeometry(), self.parentWidget()
        middle = frame.center()
        if not self._placed and over is not None and over.isVisible():
            middle = over.window().frameGeometry().center()
        self._placed = True
        side = max(0, frame.width() - self.width())
        bar = max(0, frame.height() - self.height())
        width = min(width, room.width() - side - 16)
        height = min(height, room.height() - bar - 16)
        self.setFixedSize(width, height)
        x = middle.x() - (width + side) // 2
        y = middle.y() - (height + bar) // 2
        self.move(
            max(room.left(), min(x, room.right() - width - side)),
            max(room.top(), min(y, room.bottom() - height - bar)),
        )
        self._patience.stop()
        self.setWindowOpacity(1)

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
        if not 0 <= index < len(self.step.get("options", ())):
            return
        if index == self.step.get("toggle") and self._flip is not None:
            self.step.update(self._flip())
            self._show_step()
            return
        self._finish(index)

    def go_back(self):
        if self.step.get("back"):
            self._finish(BACK)

    def answer_code(self, text):
        if self.step.get("step") == "join" and check_pairing_code(text)["ok"]:
            self._finish(text)

    def _finish(self, answer):
        self._answer = answer
        self.accept()
