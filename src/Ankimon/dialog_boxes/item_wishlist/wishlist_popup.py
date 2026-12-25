"""The Item Wishlist pop-up: a small window with one pixel-UI page.

``wishlist_popup.html``, beside this file, shows the wished items, a sentence
and up to two buttons. Python sends the content with
:func:`show_wishlist_popup`, and the page answers through
:class:`WishlistPopupBridge`. The window loads its page once and stays hidden
between uses, so a second pop-up is immediate.

It follows the web shell's look: the theme chosen in Settings, and sprites that
respect "Show sprites across Ankimon". The window has no system frame or
background, so only the page's stepped box shows.
"""

import json

from aqt import QDialog, QVBoxLayout, QWebEnginePage, QWebEngineView, gui_hooks, mw
from aqt.qt import Qt, QUrl, QWebEngineProfile
from aqt.theme import theme_manager
from PyQt6.QtCore import QObject, pyqtSlot
from PyQt6.QtGui import QColor
from PyQt6.QtWebChannel import QWebChannel

from ...ankimon_items_web import web_theme
from ...ankimon_items_web.channel_policy import register_screen_bridges
from ...functions.gui_functions import set_window_icon
from ...functions.item_wishlist import (
    POPUP_TITLE,
    describe,
    mark_shop_asked_today,
    mark_shop_checked_today,
)
from ...resources import addon_dir
from ...reviewer_notifications import reviewing
from ...services import services
from ...utils import is_alive

SCREEN = "wishlist_popup"
PAGE = addon_dir / "dialog_boxes" / "item_wishlist" / "wishlist_popup.html"
# The page's box is 440 wide (wishlist_popup.css) and fills the window.
_POPUP_WIDTH = 440
_THEME_HANDLER_RECORD = "_wishlist_popup_theme_handler"
_PROFILE_HANDLER_RECORD = "_wishlist_popup_profile_handler"

_popup = None


def open_item_shop():
    """Open the Ankimon window on the Item Shop, as the Ankimon menu does."""
    from ...singletons import get_items_window

    window = get_items_window()
    window.pending_view = "in_shop"
    if window.isMinimized():
        window.showNormal()
    if window.current_screen != "items":
        window.load_screen("items")
    elif "items" in window.ready_screens and window.isVisible():
        # Already open on Items: show the shop's column again.
        window.push_screen_data()
    window.show()
    window.raise_()
    window.activateWindow()


class WishlistPopupBridge(QObject):
    """What the pop-up page may do: close itself, or open the Item Shop."""

    def __init__(self, popup):
        super().__init__()
        self._popup = popup

    @pyqtSlot()
    def close(self):
        self._popup.close()

    @pyqtSlot()
    def openShop(self):
        # Going to the shop settles today's notice: write the day marker so it
        # does not show again today, even after a restart.
        mark_shop_checked_today()
        self._popup.close()
        open_item_shop()


class WishlistPopup(QDialog):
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

        self.bridge = WishlistPopupBridge(self)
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

        Until the page has loaded, the content only waits here, and False
        comes back: the notice is not out yet, and the caller may ask again.
        True means the page has the content and will open the window.
        """
        self._payload = payload
        if not self._ready:
            return False
        session = self._session
        script = (
            "window.showWishlistPopup(%s), "
            "Math.ceil(document.getElementById('wishlist-popup').getBoundingClientRect().height)"
        ) % json.dumps({**payload, "theme": self._current_theme()})
        # The page reports the pop-up's height as the script's value, so the
        # window opens at the right size and never shows an empty box first.
        self.view.page().runJavaScript(
            script, lambda height: self._open(height, session)
        )
        return True

    def _open(self, height, session):
        if session != self._session:
            return  # A profile closed since this notice was handed over.
        if isinstance(height, (int, float)):
            self.setFixedHeight(int(height))
        if self._payload is not None and self._payload["shop_button"]:
            if reviewing():
                return  # A review began meanwhile. Its end checks the shop again.
            mark_shop_asked_today()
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


def show_wishlist_popup(message, *, detail="", items=(), shop_button=False):
    """Open the pop-up with ``message`` about the ``items`` (identifiers).

    ``shop_button`` adds a button that opens the Item Shop. A pop-up with that
    button is news that can wait: it does not open over a card. Returns True once
    the notice went to the page; False leaves it pending on the window.
    """
    global _popup
    if not is_alive(_popup):
        _popup = WishlistPopup()
    settings = services.settings
    return bool(
        _popup.show_content(
            {
                "title": POPUP_TITLE,
                "message": message,
                "detail": detail,
                "items": [describe(item) for item in items],
                "shop_button": bool(shop_button),
                "sprites": (
                    bool(settings.get("gui.show_sprites_across_ankimon", True))
                    if settings is not None
                    else True
                ),
            }
        )
    )
