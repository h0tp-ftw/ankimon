"""The trade window: one web page in the Ankimon pixel window.

Opened by the Pokémon PC's Trade button (``pc_bridge.py`` → ``PokemonTrade``).
Independent of the web shell — one ``QDialog``, one ``QWebEngineView``, one
``QWebChannel`` and one bridge, registered in ``channel_policy`` like the other
small windows (the Item Wishlist's pop-up, the Anki updater). Like them it has
no system frame: only the page's stepped box shows, and the page reports its
height so the window fits it. The trade's mechanism lives in ``trading.py``;
this file presents it and passes the page's calls on.

The page gets the palette that Settings → Color theme chooses: the theme
script runs before the first paint, and again whenever Anki's theme changes.
"""

import os
from functools import lru_cache, wraps
from pathlib import Path

from aqt import QDialog, QWebEnginePage, QWebEngineView, QVBoxLayout, gui_hooks, mw
from aqt.qt import QEvent, QPoint, QRect, QSize, Qt, QUrl, QWebEngineProfile, QWebEngineScript
from aqt.theme import theme_manager
from PyQt6.QtCore import QObject, pyqtSlot
from PyQt6.QtGui import QBitmap, QColor, QImage, QRegion
from PyQt6.QtWebChannel import QWebChannel

from ...ankimon_items_web import web_theme
from ...ankimon_items_web.channel_policy import register_screen_bridges
from ...functions.gui_functions import set_window_icon
from ...functions.sprite_functions import get_sprite_path
from ...resources import addon_dir
from ...services import services

SCREEN = "trading"
PAGE = addon_dir / "dialog_boxes" / "trading" / "trading.html"
# The page's box is 690 wide (trading.css) and fills the window.
_TRADE_WIDTH = 690
# The trade box floats over the PC window with this gap to its top and
# bottom edges, and follows the window's size and position live.
_EDGE_GAP = 24
# The trade box keeps this much of the screen to itself, so its whole
# frame stays visible however the PC window sits.
_SCREEN_MARGIN = 8


def pin_frame(window, top_left):
    """Land ``window``'s frame exactly on the global ``top_left``.

    A parented window's ``move()`` is relative to its parent, so a global
    position drifts by wherever the parent sits. Measure where the frame
    actually landed and shift the difference away — twice, for rounding.
    """
    for _ in range(2):
        here = window.mapToGlobal(QPoint(0, 0))
        delta = top_left - here
        if delta.isNull():
            return
        window.move(window.pos() + delta)


def trade_geometry(parent_rect, screen_rect, fit_height):
    """Where the trade box sits: centered over the PC window, wholly inside
    that window's padded room, and wholly on the screen — however the PC
    window sits on the screen.

    The box keeps the size its page needs, but never grows past the room the
    PC window and the screen give it; its contents scroll instead. Returns a
    QRect in the screen's coordinates.
    """
    avail_w = max(0, parent_rect.width() - 2 * _EDGE_GAP)
    avail_h = max(0, parent_rect.height() - 2 * _EDGE_GAP)
    width = max(320, min(_TRADE_WIDTH, avail_w, screen_rect.width() - 16))
    height = max(200, min(fit_height, avail_h, screen_rect.height() - 16))
    x = parent_rect.left() + (parent_rect.width() - width) // 2
    y = parent_rect.top() + (parent_rect.height() - height) // 2
    x = max(screen_rect.left() + _SCREEN_MARGIN,
            min(x, screen_rect.right() - width - _SCREEN_MARGIN))
    y = max(screen_rect.top() + _SCREEN_MARGIN,
            min(y, screen_rect.bottom() - height - _SCREEN_MARGIN))
    return QRect(x, y, width, height)


@lru_cache(maxsize=4096)
def visible_part(path):
    """``[left, top, width, height, picture width, picture height]`` of what isn't empty.

    Sprites have an empty edge. The page centers the Pokémon, and not its
    picture, so it stands on the stage's ground. (The Pokémon PC computes the
    same thing in ``pc_bridge.py``; this window keeps its own copy so the two
    stay independent.)
    """
    image = QImage(path)
    if image.isNull():
        return None
    part = QRegion(QBitmap.fromImage(image.createAlphaMask())).boundingRect()
    if part.isEmpty():
        return None
    size = image.width(), image.height()
    return [part.x(), part.y(), part.width(), part.height(), *size]


def _should_use_gif() -> bool:
    try:
        if services.settings:
            return services.settings.get("gui.gif_in_collection", True)
    except Exception:
        pass
    return True


def _should_show_sprites() -> bool:
    try:
        if services.settings is not None:
            return services.settings.get("gui.show_sprites_across_ankimon", True)
    except Exception:
        pass
    return True


def _sprite_url(path):
    """A page-relative URL for a sprite file."""
    path = Path(path)
    text = path.as_posix()
    sprites = text.find("user_files/sprites/")
    if sprites >= 0:
        return f"../../{text[sprites:]}"
    try:
        return f"../../{path.relative_to(addon_dir).as_posix()}"
    except ValueError:
        return path.as_uri()


class TradePage(QWebEnginePage):
    """A page that logs its console messages with the addon logger."""

    def __init__(self, profile, logger, parent=None):
        super().__init__(profile, parent)
        self._logger = logger

    def javaScriptConsoleMessage(self, level, message, line, source):
        try:
            if not self._logger:
                return
            if level == QWebEnginePage.JavaScriptConsoleMessageLevel.WarningMessageLevel:
                self._logger.log("warning", f"[JS:trade] {message}")
            elif level == QWebEnginePage.JavaScriptConsoleMessageLevel.ErrorMessageLevel:
                self._logger.log("error", f"[JS:trade] {message}")
            else:
                self._logger.log("info", f"[JS:trade] {message}")
        except Exception:
            pass


def _answer(method):
    """Run a bridge call; a raised error is reported, never thrown at the page."""

    @wraps(method)
    def wrapper(self, *args):
        try:
            return method(self, *args)
        except Exception as error:
            services.ui.report_error(error, "The trade window hit an error.")
            return {"ok": False, "message": "The trade window hit an error."}

    return wrapper


class TradingBridge(QObject):
    """What the trade page can ask for and do."""

    def __init__(self, trade, window):
        super().__init__()
        self._trade = trade
        self._w = window

    # Lists come in as JSON: PyQt can fail to unpack a QVariant on the first call.
    @pyqtSlot(result="QVariant")
    @_answer
    def getTrade(self):
        trade = self._trade
        sprite, art = self._sprite_of(
            id=trade.id,
            shiny=trade.shiny,
            gender=trade.gender,
            name=trade.name,
            individual=trade,
        )
        pending = trade.pending_trade()
        return {
            "ok": True,
            "name": trade.own_name(),
            "shiny": bool(trade.shiny),
            "level": trade.level,
            "code": trade.trade_code(False),
            "sprite": sprite,
            "art": art,
            "ground": self._ground_type(trade.id),
            "show_sprites": _should_show_sprites(),
            "locked": bool(trade.unlock_level),
            "warning_hidden": self._warning_hidden(),
            "pending": (
                {
                    "partner_name": pending.get("partner_name"),
                    "partner_password": pending.get("partner_password") or "",
                }
                if pending
                else None
            ),
        }

    @pyqtSlot(bool, result="QVariant")
    @_answer
    def getTradeCode(self, legacy):
        return {"ok": True, "code": self._trade.trade_code(legacy)}

    @pyqtSlot(str, result="QVariant")
    @_answer
    def previewTheirCode(self, code):
        answer = self._trade.preview_other(code)
        if answer.get("ok"):
            sprite, art = self._sprite_of(
                id=answer["id"],
                shiny=answer["shiny"],
                gender=answer["gender"],
                name=answer["name"],
                individual={
                    "iv": answer["iv"],
                    "gender": answer["gender"],
                    "nature": answer["nature"],
                },
            )
            answer["sprite"] = sprite
            answer["art"] = art
        return answer

    @pyqtSlot(str, bool, result="QVariant")
    @_answer
    def generatePasswords(self, their_code, legacy):
        return self._trade.generate_passwords(their_code, legacy)

    @pyqtSlot(str, result="QVariant")
    @_answer
    def performTrade(self, their_password):
        return self._trade.perform_trade(their_password)

    @pyqtSlot(result="QVariant")
    @_answer
    def doTrade(self):
        return self._trade.do_trade()

    @pyqtSlot(str, result="QVariant")
    @_answer
    def saveTrade(self, partner_password):
        return self._trade.save_trade(partner_password)

    @pyqtSlot(result="QVariant")
    @_answer
    def resumeTrade(self):
        return self._trade.resume_trade()

    @pyqtSlot(result="QVariant")
    @_answer
    def forgetTrade(self):
        services.db.delete_pending_trade(self._trade.individual_id)
        return {"ok": True}

    @pyqtSlot(result="QVariant")
    @_answer
    def openWishlist(self):
        """Open Settings on the Item Wishlist, ready to add an item.

        The trade window closes; a generated exchange stays saved and waits
        for the player to come back to the Trade button.
        """
        from ...singletons import get_items_window

        window = get_items_window()
        window.open_setting("gui.item_wishlist", wishlist_add=True)
        self._w.close()
        return {"ok": True}

    def _warning_hidden(self):
        """Whether the heads-up panel starts closed. A missing one is created, open."""
        try:
            value = services.db.get_user_data("hide_trade_warning")
            if value is None:
                services.db.set_user_data("hide_trade_warning", 0)
                return False
            return value in (1, True, "1", "true")
        except Exception:
            return False

    @pyqtSlot(bool, result="QVariant")
    @_answer
    def setWarningHidden(self, hidden):
        services.db.set_user_data("hide_trade_warning", 1 if hidden else 0)
        return {"ok": True}

    @pyqtSlot(str, result="QVariant")
    @_answer
    def copyToClipboard(self, text):
        mw.app.clipboard().setText(text)
        return {"ok": True}

    @pyqtSlot(result="QVariant")
    def closeWindow(self):
        self._w.close()
        return {"ok": True}

    @pyqtSlot(int, result="QVariant")
    def fit(self, height):
        """The page reports the height of its box, so the window fits it."""
        if isinstance(height, (int, float)) and height > 0:
            self._w.fit(int(height))
        return {"ok": True}

    def _sprite_of(self, id, shiny, gender, name, individual):
        """The page's URL for a sprite, and what part of the picture is drawn."""
        if not _should_show_sprites():
            return None, None
        try:
            path = get_sprite_path(
                side="front",
                sprite_type="gif" if _should_use_gif() else "png",
                id=id,
                shiny=shiny,
                gender=gender,
                pokemon_name=name,
                individual=individual,
                wait=True,
            )
        except Exception:
            return None, None
        if not os.path.exists(path):
            return None, None
        return _sprite_url(path), visible_part(path)

    def _ground_type(self, pokemon_id):
        """The species' first type names the ground under the sprite."""
        try:
            details = self._trade.find_pokemon_by_id(pokemon_id)
            if details and details.get("types"):
                return details["types"][0]
        except Exception:
            pass
        return None


class TradeWindow(QDialog):
    """The trade, shown as a stepped pixel box over the PC window.

    Like the Item Wishlist's pop-up it has no system frame, so only the box
    shows. It floats centered over the PC window — vertically and
    horizontally, with a gap to its top and bottom edges — and follows that
    window's size and position live. The page reports its height (``fit``),
    and the box never grows past the room the PC window gives it.
    """

    def __init__(self, trade, parent_window=None):
        parent = parent_window if parent_window is not None else mw
        super().__init__(parent)
        set_window_icon(self)
        self._trade = trade
        self._fit_height = 320
        self.setWindowTitle(f"Trade Pokémon: {trade.display_name}")
        self.setWindowFlags(
            self.windowFlags()
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.NoDropShadowWindowHint  # Or its corners look square.
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowModality(Qt.WindowModality.ApplicationModal)
        parent.installEventFilter(self)
        self.apply_geometry()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.profile = QWebEngineProfile(self)
        self._view = QWebEngineView(self)
        self._view.setPage(TradePage(self.profile, services.logger, self._view))
        # The corners of the box stay see-through.
        self._view.page().setBackgroundColor(QColor(0, 0, 0, 0))
        self._view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        layout.addWidget(self._view)

        self._bridge = TradingBridge(trade, self)
        self._channel = QWebChannel(self._view)
        register_screen_bridges(self._channel, SCREEN, {"trade": self._bridge})
        self._view.page().setWebChannel(self._channel)

        self._loaded = False
        self._view.loadFinished.connect(self._on_load_finished)
        self.apply_theme()
        gui_hooks.theme_did_change.append(self.apply_theme)

        self._view.setUrl(QUrl.fromLocalFile(PAGE.as_posix()))

    def apply_theme(self, *_args):
        """Show the page in the theme chosen under Settings → Color theme."""
        choice = web_theme.MATCH_ANKI
        try:
            settings_obj = services.settings
            if settings_obj is not None:
                choice = settings_obj.get("gui.web_theme", web_theme.MATCH_ANKI)
        except Exception:
            pass
        theme = web_theme.resolve_theme(choice, theme_manager.night_mode)
        # The window is translucent: only the page's box paints, in both themes.
        self._view.page().setBackgroundColor(QColor(0, 0, 0, 0))
        # The page loads once, but the theme may change before it does: keep
        # the script that runs at document creation carrying the current
        # palette, and move an already-loaded page over right away.
        scripts = self._view.page().scripts()
        for existing in scripts.find("trading-theme"):
            scripts.remove(existing)
        script = QWebEngineScript()
        script.setName("trading-theme")
        script.setSourceCode(web_theme.theme_script(theme))
        script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
        script.setWorldId(QWebEngineScript.ScriptWorldId.ApplicationWorld)
        scripts.insert(script)
        if self._loaded:
            self._view.page().runJavaScript(web_theme.theme_script(theme))

    def _on_load_finished(self, _ok):
        self._loaded = True

    def eventFilter(self, watched, event):
        """The PC window's size and position move the trade box with them."""
        if watched is self.parent() and event.type() in (
            QEvent.Type.Resize,
            QEvent.Type.Move,
        ):
            QTimer.singleShot(0, self.apply_geometry)
        return False

    def apply_geometry(self):
        """Center the trade box over the PC window, wholly on screen, with
        its contents scrolling inside when there is no room for them."""
        parent = self.parent()
        if parent is None:
            return
        if parent.isMinimized():
            return
        corner = parent.mapToGlobal(QPoint(0, 0))
        parent_rect = QRect(corner, QSize(parent.width(), parent.height()))
        geo = trade_geometry(parent_rect, self.screen().availableGeometry(),
                             self._fit_height)
        self.setFixedSize(geo.width(), geo.height())
        # move() is relative to the parent, not the screen: map the computed
        # global position into parent coordinates, then pin the frame exactly
        # where it belongs.
        self.move(parent.mapFromGlobal(geo.topLeft()))
        pin_frame(self, geo.topLeft())

    def fit(self, height):
        """The page reports the height of its box, so the window fits it."""
        self._fit_height = int(height)
        self.apply_geometry()

    def done(self, result):
        # The theme hook keeps the window alive while it is open.
        try:
            gui_hooks.theme_did_change.remove(self.apply_theme)
        except ValueError:
            pass
        parent = self.parent()
        if parent is not None:
            parent.removeEventFilter(self)
        super().done(result)
