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
from aqt.qt import Qt, QUrl, QWebEngineProfile, QWebEngineScript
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
# The page's box is 460 wide (trading.css) and fills the window.
_TRADE_WIDTH = 460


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
            self._w.setFixedHeight(max(200, int(height)))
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
    """The trade, shown as a stepped pixel box in its own small window.

    Like the Item Wishlist's pop-up it has no system frame, so only the box
    shows. The page reports its height (``fit``), and the window follows.
    """

    def __init__(self, trade, parent_window=None):
        parent = parent_window if parent_window is not None else mw
        super().__init__(parent)
        set_window_icon(self)
        self._trade = trade
        self.setWindowTitle(f"Trade Pokémon: {trade.display_name}")
        self.setWindowFlags(
            self.windowFlags()
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.NoDropShadowWindowHint  # Or its corners look square.
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowModality(Qt.WindowModality.ApplicationModal)
        self.setFixedSize(_TRADE_WIDTH, 320)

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

    def done(self, result):
        # The theme hook keeps the window alive while it is open.
        try:
            gui_hooks.theme_did_change.remove(self.apply_theme)
        except ValueError:
            pass
        super().done(result)
