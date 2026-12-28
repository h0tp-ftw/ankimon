"""The Rare Encounter Alert pop-up: a small window with one pixel-UI page.

``rare_encounter_alerts.html``, beside this file, shows the wild Pokémon that
just appeared, a sentence and one Close button. Python sends the content with
:func:`show_rare_encounter_alert`, and the page answers through
:class:`RareEncounterAlertBridge`. The window loads its page once and stays
hidden between uses, so a second alert is immediate.

It follows the web shell's look: the theme chosen in Settings, and a sprite
that respects "Show sprites across Ankimon". The window has no system frame or
background, so only the page's stepped box shows. The presenter
(``gui_presenter.QtPresenter``) reaches this module by a lazy import; headless
runs keep the recording presenter in ``ui_port`` and never come here.
"""

import json
from pathlib import Path

from aqt import QDialog, QVBoxLayout, QWebEnginePage, QWebEngineView, gui_hooks, mw
from aqt.qt import Qt, QUrl, QWebEngineProfile
from aqt.theme import theme_manager
from PyQt6.QtCore import QObject, pyqtSlot
from PyQt6.QtGui import QColor
from PyQt6.QtWebChannel import QWebChannel

from ...ankimon_items_web import web_theme
from ...ankimon_items_web.channel_policy import register_screen_bridges
from ...functions.gui_functions import set_window_icon
from ...functions.sprite_functions import get_sprite_path
from ...resources import addon_dir
from ...services import services
from ...utils import is_alive

SCREEN = "rare_encounter_alerts"
PAGE = addon_dir / "dialog_boxes" / "rare_encounter_alerts" / "rare_encounter_alerts.html"
# The page's box is 440 wide (rare_encounter_alerts.css) and fills the window.
_POPUP_WIDTH = 440
_POPUP_TITLE = "Rare encounter!"
_THEME_HANDLER_RECORD = "_rare_encounter_alert_theme_handler"
_PROFILE_HANDLER_RECORD = "_rare_encounter_alert_profile_handler"

_popup = None


def _file_url(path) -> str:
    try:
        return Path(path).resolve().as_uri()
    except (OSError, ValueError):
        return ""


def _sprite_url(pokemon_id, shiny, gender, pokemon_name, individual) -> str:
    """The wild Pokémon's front sprite, wherever the sprites live."""
    try:
        path = get_sprite_path(
            "front",
            "png",
            int(pokemon_id),
            bool(shiny),
            "F" if gender == "F" else "M" if gender == "M" else "N",
            pokemon_name,
            individual,
        )
        return _file_url(path)
    except Exception:
        return ""


class RareEncounterAlertBridge(QObject):
    """What the pop-up page may do: close itself."""

    def __init__(self, popup):
        super().__init__()
        self._popup = popup

    @pyqtSlot()
    def close(self):
        self._popup.close()


class RareEncounterAlertPopup(QDialog):
    """A small window that holds the pop-up page."""

    def __init__(self):
        super().__init__(mw)
        set_window_icon(self)
        self.setWindowTitle("Ankimon")
        self.setWindowFlags(
            self.windowFlags()
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.NoDropShadowWindowHint  # Or its corners look square.
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        # Leave room on a narrow screen.
        screen = self.screen()
        available = screen.availableGeometry() if screen is not None else None
        width = _POPUP_WIDTH if available is None else max(360, min(_POPUP_WIDTH, available.width() - 40))
        self.setFixedSize(width, 220)
        self.profile = QWebEngineProfile()
        self.view = QWebEngineView()
        self.view.setPage(QWebEnginePage(self.profile, self.view))
        # The corners of the box stay see-through.
        self.view.page().setBackgroundColor(QColor(0, 0, 0, 0))
        self.view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.view)

        self.bridge = RareEncounterAlertBridge(self)
        channel = QWebChannel(self.view)
        register_screen_bridges(channel, SCREEN, {"popup": self.bridge})
        self.view.page().setWebChannel(channel)

        self._ready = False  # The page has loaded and can take content.
        self._payload = None
        # Bumped when a profile closes. Page-load and JavaScript callbacks
        # left over from that profile must not open its alert again.
        self._session = 0
        self.view.loadFinished.connect(self._on_load_finished)
        # A closed pop-up hands the keyboard back to a review in progress.
        self.finished.connect(self._return_to_reviewer)
        self._subscribe(gui_hooks.theme_did_change, self._on_theme_change, _THEME_HANDLER_RECORD)
        self._subscribe(
            gui_hooks.profile_will_close, self._on_profile_close, _PROFILE_HANDLER_RECORD
        )
        # The page of a hidden window is 0 pixels wide and reports a height that is
        # far too tall. Until it has loaded, the window is laid out but not drawn.
        self.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        self.show()
        self.view.load(QUrl.fromLocalFile(PAGE.as_posix()))

    def _subscribe(self, hook, handler, record):
        # The record lives on the services registry, which survives an add-on
        # reload, so a rebuilt pop-up replaces the previous window's handler.
        previous = getattr(services, record, None)
        if previous is not None:
            try:
                hook.remove(previous)
            except (ValueError, AttributeError):
                pass
        hook.append(handler)
        setattr(services, record, handler)

    def _current_theme(self):
        settings = services.settings
        choice = (
            settings.get("gui.web_theme", web_theme.MATCH_ANKI)
            if settings is not None
            else web_theme.MATCH_ANKI
        )
        return web_theme.resolve_theme(choice, theme_manager.night_mode)

    def _on_theme_change(self):
        # The page takes its theme with the content, so send the content again.
        if self._payload is not None and self.isVisible():
            self.show_content(self._payload)

    def _on_profile_close(self):
        """The profile is closing: hide, and revoke anything still pending.

        A page-load or JavaScript callback that lands after this must not
        reopen an alert of a profile that is gone.
        """
        self.hide()
        self._payload = None
        self._session += 1

    def show_content(self, payload):
        """Put ``payload`` in the pop-up, then open it once that is painted.

        True means the pop-up has taken the alert: it opens as soon as the
        page has the content — right away, or on its first load. The caller
        then only records the message; nothing falls back to a second dialog.
        """
        self._payload = payload
        if not self._ready:
            return True
        session = self._session
        script = (
            "window.showRareEncounterAlert(%s), "
            "Math.ceil(document.getElementById('rare-encounter-alert').getBoundingClientRect().height)"
        ) % json.dumps({**payload, "theme": self._current_theme()})
        # The page reports the pop-up's height as the script's value, so the
        # window opens at the right size and never shows an empty box first.
        self.view.page().runJavaScript(
            script, lambda height: self._open(height, session)
        )
        return True

    def _open(self, height, session):
        if session != self._session:
            return  # A profile closed since this alert was handed over.
        if isinstance(height, (int, float)):
            self.setFixedHeight(int(height))
        if self._payload is not None:
            self.show()
            self.raise_()
            self.activateWindow()

    def _on_load_finished(self, ok):
        self.hide()
        self.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, False)
        if not ok:
            return
        self._ready = True
        if self._payload is not None:
            self.show_content(self._payload)

    def _return_to_reviewer(self):
        if getattr(mw, "state", None) == "review":
            mw.activateWindow()
            mw.reviewer.web.setFocus()


def show_rare_encounter_alert(
    display_name,
    *,
    shiny=False,
    groups=(),
    pokemon_id=0,
    pokemon_name=None,
    gender="N",
    individual=None,
):
    """Open the pop-up about the wild Pokémon that just appeared.

    ``display_name`` is the localized species name the sentence names, and
    ``groups`` the alert group keys it matches, in the order the page names
    them. The page builds the sentences from those, so a shiny name can take
    its gold there. Returns True once the pop-up has taken the alert; it
    raises when the window cannot be built, and the caller then falls back to
    its own notice.
    """
    global _popup
    if not is_alive(_popup):
        _popup = RareEncounterAlertPopup()
    settings = services.settings
    return bool(
        _popup.show_content(
            {
                "title": _POPUP_TITLE,
                "name": display_name,
                "shiny": bool(shiny),
                "new_encounter": "new" in groups,
                "groups": [str(group) for group in groups],
                "image_url": _sprite_url(
                    pokemon_id, shiny, gender, pokemon_name, individual
                ),
                "sprites": (
                    bool(settings.get("gui.show_sprites_across_ankimon", True))
                    if settings is not None
                    else True
                ),
            }
        )
    )
