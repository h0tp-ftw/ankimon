"""The "Monthly Challenge Accepted!" and "...Rejected!" notices.

Two small floating pixel-UI pages — the same family as the announcement:
no frame, no background, only the page's stepped box, middle-aligned on the
screen. One shows the claimed Pokémon on its stage with a "Let's go!"
button; the other explains how to reclaim the offer later, with an
"Alright!" button. ``show_monthly_acceptance_dialog`` and
``show_monthly_rejection_dialog`` in the window module block on them
exactly as the old dialogs did.
"""

import json

from aqt import QDialog, QVBoxLayout, QWebEnginePage, QWebEngineView, mw
from aqt.qt import Qt, QUrl, QWebEngineProfile, QWebEngineScript, QTimer
from aqt.theme import theme_manager
from PyQt6.QtCore import QObject, pyqtSlot
from PyQt6.QtGui import QColor
from PyQt6.QtWebChannel import QWebChannel

from ...ankimon_items_web import web_theme
from ...ankimon_items_web.channel_policy import register_screen_bridges
from ...functions.gui_functions import set_window_icon
from ...resources import addon_dir
from ...services import services
from ..monthly_challenge_window.monthly_challenge import (
    _should_use_gif,
    _sprite_payload,
)

SCREEN = "monthly_notice"
PAGE = (
    addon_dir
    / "monthly_challenge"
    / "monthly_challenge_announcement"
    / "monthly_challenge_notice.html"
)


def _show_sprites_setting():
    """Whether "Show sprites across Ankimon" is on (default on)."""
    try:
        settings_obj = services.settings
        if settings_obj is not None:
            return settings_obj.get("gui.show_sprites_across_ankimon", True)
    except Exception:
        pass
    return True


class MonthlyNoticeBridge(QObject):
    """Everything the notice page can do: report readiness and size, close."""

    def __init__(self, window):
        super().__init__()
        self._w = window

    @pyqtSlot()
    def ready(self):
        self._w.page_ready()

    @pyqtSlot(int, int)
    def fit(self, width, height):
        self._w.fit(width, height)

    @pyqtSlot()
    def close(self):
        """The page's one button: dismiss the notice."""
        self._w.close_notice()


class MonthlyChallengeNotice(QDialog):
    """A floating notice: a pixel UI page and one dismiss button.

    ``show_notice`` blocks like the old modal dialog and returns once the
    player has dismissed the page.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        set_window_icon(self)
        self._payload = None
        self._ready = False

        self._theme = theme = web_theme.resolve_theme(
            services.settings.get("gui.web_theme", web_theme.MATCH_ANKI),
            theme_manager.night_mode,
        )

        # Imported here, so that loading this module does not load Qt's web
        # engine with it. They come from aqt, as the web shell does: the real
        # classes in Anki, and the harness's empty-page stubs in tests — never
        # a direct PyQt6 import, which fails after the first QCoreApplication.
        # Qt deletes children in the order they were added, and a page must go
        # before its profile. The private profile keeps other add-ons out.
        from aqt.qt import QWebEngineProfile, QWebEngineScript
        from PyQt6.QtWebChannel import QWebChannel

        from .notice_bridge import MonthlyNoticeBridge

        view = QWebEngineView(self)
        view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        profile = QWebEngineProfile(self)
        self._page = page = QWebEnginePage(profile, view)
        # The corners of the box stay see-through.
        page.setBackgroundColor(QColor(0, 0, 0, 0))
        script = QWebEngineScript()
        script.setName("ankimon-theme")
        script.setSourceCode(web_theme.theme_script(theme))
        script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
        script.setWorldId(QWebEngineScript.ScriptWorldId.ApplicationWorld)
        profile.scripts().insert(script)
        self.bridge = MonthlyNoticeBridge(self)
        channel = QWebChannel()
        self._channel = channel
        register_screen_bridges(channel, SCREEN, {"notice": self.bridge})
        page.setWebChannel(channel)
        view.setPage(page)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(view)
        self._view = view

        self._patience = QTimer(self)
        self._patience.setSingleShot(True)
        self._patience.setInterval(2000)
        self._patience.timeout.connect(lambda: self.setWindowOpacity(1))
        view.setUrl(QUrl.fromLocalFile(PAGE.as_posix()))

    @staticmethod
    def acceptance_payload(challenge_pokemon):
        """What the accepted page shows for the claimed Pokémon."""
        pokemon = challenge_pokemon or {}
        return {
            "kind": "accepted",
            "name": pokemon.get("name", "Pokémon"),
            "shiny": bool(pokemon.get("shiny", False)),
            "level": pokemon.get("level", 1),
            "sprites": _show_sprites_setting(),
            "sprite": (
                _sprite_payload(pokemon)
                if _show_sprites_setting() and pokemon
                else None
            ),
        }

    @staticmethod
    def rejection_payload(challenge_pokemon):
        """What the rejected page shows for the declined Pokémon."""
        pokemon = challenge_pokemon or {}
        return {
            "kind": "rejected",
            "name": pokemon.get("name", "Pokémon"),
            "shiny": bool(pokemon.get("shiny", False)),
            "sprites": _show_sprites_setting(),
            "sprite": (
                _sprite_payload(pokemon)
                if _show_sprites_setting() and pokemon
                else None
            ),
        }

    def show_notice(self, payload):
        """Show the notice and return once the player has dismissed it."""
        self._payload = payload
        self.setWindowOpacity(0)
        self._patience.start()
        self._show_notice()
        self._view.setFocus()
        self.exec()
        self._patience.stop()
        self._payload = None

    def showEvent(self, event):
        super().showEvent(event)

    def fit(self, width, height):
        """Take the size of the page, middle-aligned on the screen, and show."""
        if self._payload is None:
            return
        room = self.screen().availableGeometry()
        width = min(width, room.width() - 16)
        height = min(height, room.height() - 16)
        self.setFixedSize(width, height)
        self.move(
            room.center().x() - width // 2,
            room.center().y() - height // 2,
        )
        self._patience.stop()
        self.setWindowOpacity(1)

    def page_ready(self):
        self._ready = True
        self._show_notice()

    def close_notice(self):
        """The page's one button: dismiss the notice."""
        self.accept()

    def _show_notice(self):
        if self._ready and self._payload is not None:
            sprites = _show_sprites_setting()
            self._page.runJavaScript(
                "document.body.classList.toggle('ankimon-sprites-hidden', "
                f"{json.dumps(not sprites)}); "
                f"showNotice({json.dumps(self._payload)});"
            )
