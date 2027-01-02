"""The "Monthly Challenge Begins!" announcement: a floating pixel-UI page.

Moved from ``monthly_challenge_window/monthly_challenge.py``, where the
announcement used to be a Qt dialog. Like the Item Wishlist pop-up, the
window has no frame and no background: only the page's stepped box shows,
middle-aligned on the screen. The player answers it — accepting or
rejecting this month's offer through the page's own confirmation pop-up —
and :func:`show_monthly_challenge_dialog` in the window module blocks on
that answer exactly as the old dialog did.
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
    DISCORD_URL,
    _should_use_gif,
    _sprite_payload,
)

SCREEN = "monthly_announcement"
PAGE = (
    addon_dir
    / "monthly_challenge"
    / "monthly_challenge_announcement"
    / "monthly_challenge_announcement.html"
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


def announcement_payload(challenge_pokemon, description):
    """Everything the announcement page shows, decided once up front.

    The offer has both buttons on: the player can accept or reject it. The
    confirmation pop-up texts are the ones the window's manual page uses.
    """
    species_name = challenge_pokemon.get("name", "Pokémon")
    shiny = bool(challenge_pokemon.get("shiny", False))
    show_sprites = _show_sprites_setting()

    return {
        "species": species_name,
        "shiny": shiny,
        "description": description or "",
        "sprites": show_sprites,
        "sprite": (
            _sprite_payload(challenge_pokemon)
            if show_sprites and challenge_pokemon
            else None
        ),
        "accept_enabled": True,
        "reject_enabled": True,
        "discord_url": DISCORD_URL,
        "confirm": {
            "accept": {
                "title": "Accept this month's challenge?",
                "text": f"{species_name} will be added to your collection.",
                "cancel": "Back",
                "ok": "Let's go!",
                "tone": "primary",
            },
            "reject": {
                "title": "Reject this month's challenge?",
                "text": (
                    f"{species_name} will be removed from your collection, "
                    "and all progress will be lost."
                ),
                "cancel": "Absolutely not!",
                "ok": "Yes",
                "tone": "danger",
            },
        },
    }


class MonthlyAnnouncementBridge(QObject):
    """Everything the page can do: report readiness and size, answer."""

    def __init__(self, window):
        super().__init__()
        self._w = window

    @pyqtSlot()
    def ready(self):
        self._w.page_ready()

    @pyqtSlot(int, int)
    def fit(self, width, height):
        self._w.fit(width, height)

    @pyqtSlot(str)
    def decide(self, choice):
        """One of "accept" or "reject", from the page's own confirmation."""
        self._w.decide(str(choice))


class MonthlyChallengeAnnouncement(QDialog):
    """The floating announcement: a pixel UI page and one answer.

    ``ask`` blocks like the old modal dialog and returns whether the offer
    was accepted. The page can only be answered, never dismissed: Escape is
    ignored, and its Accept and Reject buttons open the page's own
    confirmation pop-up, whose button closes both at once.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        set_window_icon(self)
        self.setWindowTitle("Monthly Challenge Begins!")
        # No frame and no background: only the page's stepped box shows,
        # middle-aligned on the screen, as the Item Wishlist pop-up does.
        self.setWindowFlags(
            self.windowFlags()
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.NoDropShadowWindowHint  # Or its corners look square.
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowModality(Qt.WindowModality.ApplicationModal)
        self._payload = None
        self._accepted = None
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

        from .announcement_bridge import MonthlyAnnouncementBridge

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
        # The theme goes into the profile, so that it runs before the page's
        # own scripts and paints its first frame in the right colors.
        profile.scripts().insert(script)
        self.bridge = MonthlyAnnouncementBridge(self)
        channel = QWebChannel()
        self._channel = channel
        register_screen_bridges(channel, SCREEN, {"announcement": self.bridge})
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

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            event.accept()  # The offer can only be answered, never dismissed.
        else:
            super().keyPressEvent(event)

    def ask(self, payload):
        """Show the offer and return whether it was accepted."""
        self._payload = payload
        self._accepted = None
        # The page says how large the window is. It is out of sight until then.
        self.setWindowOpacity(0)
        self._patience.start()
        self._show_announcement()
        self._view.setFocus()
        self.exec()
        self._patience.stop()
        self._payload = None
        return self._accepted is True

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
        self._show_announcement()

    @property
    def payload(self):
        """What the page was given — what the player sees, for tests."""
        return self._payload

    def decide(self, choice):
        """Take the page's confirmed decision; nothing else records one."""
        if choice == "accept":
            self._accepted = True
            self.accept()
        elif choice == "reject":
            self._accepted = False
            self.reject()

    def _show_announcement(self):
        if self._ready and self._payload is not None:
            # The stage is hidden before the content goes out, so that the
            # size the page reports is already the one without sprites.
            sprites = _show_sprites_setting()
            self._page.runJavaScript(
                "document.body.classList.toggle('ankimon-sprites-hidden', "
                f"{json.dumps(not sprites)}); "
                f"showAnnouncement({json.dumps(self._payload)});"
            )


def show_announcement_dialog(challenge_pokemon, description, parent_window=None):
    """Build the announcement's payload and open its floating page."""
    parent = parent_window if parent_window is not None else mw
    payload = announcement_payload(challenge_pokemon, description)
    window = MonthlyChallengeAnnouncement(parent)
    try:
        return window.ask(payload)
    finally:
        window.deleteLater()
