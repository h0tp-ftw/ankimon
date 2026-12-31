"""The window that asks players with an older Anki to update.

``functions/anki_update.py`` decides whether it opens, and gives out the reward. The page
beside this file shows a road that leads from the player's Anki to the newer one.

Like the Item Wishlist's pop-up it has no system frame, so only the stepped box shows. It
opens at most once while Anki runs, so nothing of it stays after it is closed.
"""

import json

from aqt import QDialog, QVBoxLayout, QWebEnginePage, QWebEngineView, gui_hooks, mw
from aqt.qt import Qt, QTimer, QUrl, QWebEngineProfile
from aqt.theme import theme_manager
from PyQt6.QtCore import QObject, pyqtSlot
from PyQt6.QtGui import QColor, QDesktopServices
from PyQt6.QtWebChannel import QWebChannel

from ...ankimon_items_web import web_theme
from ...ankimon_items_web.channel_policy import register_screen_bridges
from ...ankimon_profile_web.card_export import picture_file
from ...background_ops import call_when_anki_idle
from ...functions import anki_update
from ...functions.gui_functions import set_window_icon
from ...functions.sprite_settings import sprites_shown
from ...resources import addon_dir, user_path
from ...reviewer_notifications import reviewing
from ...services import services
from ...utils import is_alive, png_to_base64
from ..item_wishlist import wishlist_popup

SCREEN = "anki_update"
PAGE = addon_dir / "dialog_boxes" / "anki_update" / "anki_update.html"
_SIZE = (920, 640)


class AnkiUpdateBridge(QObject):
    """What the page may do. It never says which address or which Pokémon."""

    def __init__(self, window):
        super().__init__(window)
        self._window = window
        self._save = services.db.identity_token()
        self._pokemon = None

    @pyqtSlot()
    def drawn(self):
        self._window.open_when_idle()

    @pyqtSlot(str, result=str)
    def picture(self, url):
        """A sprite as a data URL, or "": the page can't read the pixels of a file."""
        path = picture_file(url, addon_dir, user_path)
        return png_to_base64(str(path)) if path and path.suffix == ".png" else ""

    @pyqtSlot(result="QVariant")
    def openDownload(self):
        if QDesktopServices.openUrl(QUrl(anki_update.DOWNLOAD_URL)):
            return {"ok": True}
        address = anki_update.DOWNLOAD_URL.removeprefix("https://")
        return {"ok": False, "message": f"Your browser didn’t open. Go to {address}"}

    @pyqtSlot(result="QVariant")
    def openReward(self):
        try:
            pokemon = anki_update.open_reward(expected_db_identity=self._save)
        except anki_update.RewardProblem as problem:
            # The player knows now that the save changed, and may try again.
            self._save = services.db.identity_token()
            return {"ok": False, "message": str(problem)}
        except Exception as error:
            services.logger.log("error", f"Could not open the reward: {error}")
            return {"ok": False, "message": "That didn’t work. Please try again."}
        self._pokemon = pokemon["individual_id"]
        return {"ok": True, "pokemon": anki_update.for_page(pokemon)}

    @pyqtSlot()
    def openPc(self):
        from ...singletons import get_items_window

        self._window.close()
        shell = get_items_window()
        shell.pending_pc_pokemon = self._pokemon
        shell.load_screen("pc")
        shell.show()
        shell.raise_()
        shell.activateWindow()

    @pyqtSlot()
    def later(self):
        anki_update.later()
        self._window.close()

    @pyqtSlot()
    def done(self):
        """The player has the download, so this is no "later"."""
        anki_update.pause()
        self._window.close()

    @pyqtSlot()
    def close(self):
        self._window.close()


class AnkiUpdateWindow(QDialog):
    def __init__(self, news):
        super().__init__(mw)
        set_window_icon(self)
        self.setWindowTitle("Update Anki")
        self.setWindowFlags(
            self.windowFlags()
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.NoDropShadowWindowHint  # Or its corners look square.
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        screen = self.screen()
        room = screen.availableGeometry() if screen is not None else None
        self.setFixedSize(
            *_SIZE
            if room is None
            else (min(_SIZE[0], room.width() - 40), min(_SIZE[1], room.height() - 40))
        )
        self._news = news
        # Qt deletes them in this order, and a page has to go before its profile.
        self.view = QWebEngineView(self)
        self.profile = QWebEngineProfile(self)
        self.view.setPage(QWebEnginePage(self.profile, self.view))
        self.view.page().setBackgroundColor(QColor(0, 0, 0, 0))
        self.view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.view)

        self.bridge = AnkiUpdateBridge(self)
        channel = QWebChannel(self.view)
        register_screen_bridges(channel, SCREEN, {"anki": self.bridge})
        self.view.page().setWebChannel(channel)
        self.view.loadFinished.connect(self._on_load_finished)
        # Without its page, nobody would see what locks Anki.
        self.view.page().renderProcessTerminated.connect(self._leave)

        self._gone = False
        gui_hooks.profile_will_close.append(self._leave)
        self.finished.connect(self._leave)
        # A page draws only in a window that is open. Until the picture is there, Qt has
        # the window open but doesn't show it.
        self.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        self.show()
        self.view.load(QUrl.fromLocalFile(PAGE.as_posix()))

    def _on_load_finished(self, ok):
        if not ok:
            self._leave()
            return
        setting = services.settings.get
        choice = setting("gui.web_theme", web_theme.MATCH_ANKI)
        news = {
            **self._news,
            "theme": web_theme.resolve_theme(choice, theme_manager.night_mode),
            "sprites": sprites_shown(services.settings),
        }
        self.view.page().runJavaScript(f"window.showAnkiUpdate({json.dumps(news)})")

    def open_when_idle(self):
        """The picture is there. Another pop-up can have opened in the meantime."""
        call_when_anki_idle(self._open, "Anki update window", on_cancel=self._leave)

    def _open(self):
        if self._gone:
            return
        if reviewing():
            self._leave()  # It can wait for the next start.
            return
        notice = wishlist_popup._popup
        if is_alive(notice) and notice.isVisible():
            notice.finished.connect(self.open_when_idle)
            return
        services._anki_update_shown = True
        self.hide()
        self.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, False)
        # Only now, or a page that never loads would lock Anki. Pop-ups wait for a modal
        # window, so there is one at a time.
        self.setWindowModality(Qt.WindowModality.ApplicationModal)
        self.show()
        self.raise_()
        self.activateWindow()
        self.view.setFocus()

    def _leave(self, *_result):
        if self._gone:
            return
        self._gone = True
        # Not at once: Anki can be looping over these hooks, and would skip the next one.
        hook = self._leave
        QTimer.singleShot(0, lambda: gui_hooks.profile_will_close.remove(hook))
        self.hide()
        self.deleteLater()
