"""Unified shell window — Items (Mart + Bag), Ankidex, Profile, Team, Pokémon PC,
Settings, Mobile, Backup Manager, and Update Manager all live in one QDialog.

The same QWebEngineView swaps between screens by changing its URL. No
window close/open flicker; the dropdown switcher in either screen calls back
through QWebChannel to swap content in place.
"""

import json
import random
import math
import os
import time
import traceback
import threading
import base64
import hashlib
from pathlib import Path
from copy import copy
import requests
from aqt import QDialog, QVBoxLayout, QWebEngineView, QWebEnginePage, gui_hooks, mw
from aqt.qt import Qt, QUrl, QFrame, QWebEngineProfile, QWebEngineScript
from aqt.theme import theme_manager

try:
    from aqt.operations import QueryOp
except ImportError:

    class QueryOp:
        def __init__(self, parent=None, op=None, success=None):
            self.parent = parent
            self.op = op
            self.success = success

        def without_collection(self):
            return self

        def run_in_background(self):
            if self.op:
                result = self.op(None)
                if self.success:
                    self.success(result)
            return self


from PyQt6.QtCore import (
    QByteArray,
    QEvent,
    QObject,
    QTimer,
    QVariant,
    pyqtSignal,
    pyqtSlot,
)
from PyQt6.QtGui import QColor, QDesktopServices, QIcon
from PyQt6.QtWebChannel import QWebChannel
from PyQt6.QtWidgets import QStackedWidget
import csv
from ..utils import get_item_sprite_path, give_item, is_alive
from ..pyobj.settings import (
    DEFAULT_CONFIG,
    GIF_TOGGLE_AUTO_SYNC_KEYS,
    HUD_TOGGLE_AUTO_SYNC_KEYS,
)

try:
    from ..utils import is_dev_mode
except ImportError:  # dev helper not landed yet (thread-reload-and-misc-utils unit)

    def is_dev_mode():
        return False


from ..resources import (
    csv_file_descriptions,
    icon_path,
)


class SafeWebEnginePage(QWebEnginePage):
    def __init__(self, profile, screen_name, logger, parent=None):
        """Initialize a web engine page with a screen identifier and optional logger."""
        super().__init__(profile, parent)
        self.screen_name = screen_name
        self.logger = logger

    def javaScriptConsoleMessage(self, level, message, line, source):
        """
        Forward JavaScript console messages to the configured logger with a severity level and screen identifier.

        Parameters:
            level: JavaScript console message severity.
            message: Text emitted by JavaScript.
            line: Source line associated with the message.
            source: Source location associated with the message.
        """
        try:
            if self.logger:
                if (
                    level
                    == QWebEnginePage.JavaScriptConsoleMessageLevel.InfoMessageLevel
                ):
                    self.logger.log("info", f"[JS:{self.screen_name}] {message}")
                elif (
                    level
                    == QWebEnginePage.JavaScriptConsoleMessageLevel.WarningMessageLevel
                ):
                    self.logger.log("warning", f"[JS:{self.screen_name}] {message}")
                else:
                    self.logger.log("error", f"[JS:{self.screen_name}] {message}")
        except Exception:
            pass


from ..functions.pokedex_functions import (
    find_details_move,
    _ITEM_EVO_TRIGGERS,
    _load_pokedex_cache,
    check_evolution_by_item,
    evolution_gender_allows,
    evolution_item_matches,
    evolution_target,
    evolution_time_allows,
    load_items_cost_index,
    normalize_item_identifier,
    return_id_for_item_name,
)
from ..business import calculate_cp_from_dict
from ..functions.hp_recovery import heal_item_summary
from ..functions.status_cures import cures_status, item_key, status_cure_summary
from ..functions.item_usage import (
    ONE_TIME_ITEMS,
    is_unavailable_berry_or_gem,
    is_unavailable_consumable,
)
from ..ankimon_profile_web.gift_bridge import GiftBridge
from ..ankimon_profile_web.profile_data import ProfileData
from .. import older_anki, update_notice
from ..services import services
from ..study_day import study_day_key
from ..reviewer_notifications import first_times
from ..events import events
from . import web_theme
from .channel_policy import register_screen_bridges
from .title_bar import paint_title_bar

# NOTE: functions/mobile_sync.py is a later (mobile) unit and is intentionally
# NOT a module-load dependency of the web-shell host. The MobileBridge slots
# lazy-import it in-method and degrade to a benign/neutral payload when it is
# absent, so the host, shop, settings, profile and team screens all work with
# mobile not yet installed.


def _local_pokemon_name(pokedex_id, english_fallback):
    """Localized species name for the current language, English fallback."""
    try:
        lang = int(services.settings.get("misc.language", 9))
        if lang != 9 and pokedex_id:
            from ..functions.pokedex_functions import get_pokemon_diff_lang_name

            loc = get_pokemon_diff_lang_name(int(pokedex_id), lang)
            if loc and loc != "No Translation in this language":
                return loc
    except Exception:
        pass
    return english_fallback


SCREEN_ITEMS = "items"
SCREEN_ANKIDEX = "ankidex"
SCREEN_SETTINGS = "settings"
SCREEN_PROFILE = "profile"
SCREEN_TEAM = "team"
SCREEN_PC = "pc"
SCREEN_MOBILE = "mobile"
SCREEN_HISTORY = "history"
SCREEN_BACKUP = "backup_manager"
SCREEN_UPDATE = "update_manager"

SPRITE_VISIBILITY_SCREENS = (
    SCREEN_ITEMS,
    SCREEN_ANKIDEX,
    SCREEN_SETTINGS,
    SCREEN_PROFILE,
    SCREEN_TEAM,
    SCREEN_PC,
    SCREEN_MOBILE,
    SCREEN_HISTORY,
    SCREEN_BACKUP,
    SCREEN_UPDATE,
)


def _holder_name(data):
    """The name a player knows one of their Pokémon by."""
    from ..functions.pokedex_functions import resolve_display_name

    name = data.get("name") or "Unknown"
    try:
        return resolve_display_name(
            int(data["id"]),
            name,
            (data.get("nickname") or "").strip(),
            int(services.settings.get("misc.language", 9)),
        )
    except (AttributeError, KeyError, TypeError, ValueError):
        return name


class NavBridge(QObject):
    """Cross-screen navigation — exposed in all shell pages."""

    def __init__(self, window):
        super().__init__()
        self._w = window

    @pyqtSlot(result=int)
    def getPendingReviewsCount(self) -> int:
        try:
            db = services.db
            return db.get_pending_mobile_count() if db is not None else 0
        except Exception:
            return 0

    @pyqtSlot(result=str)
    def getWaitingUpdates(self) -> str:
        return update_notice.sentence()

    @pyqtSlot()
    def openItems(self):
        self._w.load_screen(SCREEN_ITEMS)

    @pyqtSlot()
    def openAnkidex(self):
        self._w.load_screen(SCREEN_ANKIDEX)

    @pyqtSlot()
    def openSettings(self):
        self._w.load_screen(SCREEN_SETTINGS)

    @pyqtSlot()
    def openProfile(self):
        self._w.load_screen(SCREEN_PROFILE)

    @pyqtSlot()
    def openTeam(self):
        self._w.load_screen(SCREEN_TEAM)

    @pyqtSlot()
    def openPc(self):
        self._w.load_screen(SCREEN_PC)

    @pyqtSlot()
    def openMobile(self):
        self._w.load_screen(SCREEN_MOBILE)

    @pyqtSlot()
    def openHistory(self):
        self._w.load_screen(SCREEN_HISTORY)

    @pyqtSlot()
    def openBackupManager(self):
        self._w.load_screen(SCREEN_BACKUP)

    @pyqtSlot()
    def openUpdateManager(self):
        self._w.load_screen(SCREEN_UPDATE)

    @pyqtSlot()
    def closeWindow(self):
        self._w.close()


class TrainerBridge(QObject):
    """Profile-screen data + sprite-picker actions (delegates to ProfileData)."""

    def __init__(self, window):
        super().__init__()
        self._w = window

    @pyqtSlot(result="QVariant")
    def getProfile(self):
        return self._w.get_profile_payload()

    @pyqtSlot(result="QVariant")
    def getSprites(self):
        return self._w.profile_data.get_sprite_data()

    @pyqtSlot(str, result="QVariant")
    def setSprite(self, name):
        return self._w.profile_data.handle_set_sprite(name)

    @pyqtSlot(str, result="QVariant")
    def setName(self, name):
        return self._w.profile_data.handle_set_name(name)

    @pyqtSlot(result="QVariant")
    def getCardImages(self):
        """The pictures on the trainer card, which the page draws for export."""
        from ..ankimon_profile_web.card_export import card_images
        from ..resources import user_path

        data = self._w.profile_data.get_profile_data()
        return card_images(data, self._w.addon_dir, user_path)

    @pyqtSlot(str, result="QVariant")
    def exportCard(self, data_url):
        """Copy and save the finished card. Showing off earns a badge."""
        from ..ankimon_profile_web.card_export import export_card
        from ..functions.badges_functions import SHOW_OFF_BADGE, earn_badge

        name = self._w.profile_data.get_profile_data()["name"]
        result = export_card(data_url, name)
        try:
            if result["ok"] and earn_badge(SHOW_OFF_BADGE):
                result["new_badge"] = self._w.profile_data.badge_name(SHOW_OFF_BADGE)
                self._w.refresh_live_screen()
        except Exception as e:
            # The picture is done, so a problem with the badge must not hide that.
            print(f"[Ankimon] profile: the show-off badge was not awarded: {e}")
        return result


class TeamBridge(QObject):
    """Team-builder screen actions (delegates to ProfileData)."""

    def __init__(self, window):
        super().__init__()
        self._w = window

    @pyqtSlot(result="QVariant")
    def getTeam(self):
        return self._w.profile_data.get_team_data()

    @pyqtSlot(result="QVariant")
    def getRoster(self):
        return self._w.profile_data.get_roster_data()

    @pyqtSlot(str)
    def saveSpriteMode(self, mode):
        services.settings.set("ankidex.spriteMode", mode)
        if mode == "animated":
            self._w.profile_data.request_spinda_animations()

    @pyqtSlot(int)
    def saveCycleCount(self, count):
        services.settings.set("controls.team_cycle_count", count)

    @pyqtSlot(str)
    def saveXpShareMode(self, mode):
        if mode in ("classic", "oras"):
            services.settings.set("trainer.xp_share_mode", mode)

    @pyqtSlot(str, result=int)
    def getCp(self, individual_id):
        return self._w.profile_data._calc_cp(individual_id)

    @pyqtSlot(str, result="QVariant")
    def getMemberStats(self, individual_id):
        # {cp, types} for a Pokémon just added to a slot (roster stubs omit both).
        return self._w.profile_data.get_member_stats(individual_id)

    # JSON string in (PyQt QVariant-list unwrap is unreliable on first call).
    @pyqtSlot(str, str, str, str, result="QVariant")
    def saveTeam(self, team_json, xp_share_id, companion_id, loaded_json):
        try:
            team_ids = json.loads(team_json) if team_json else []
            if not isinstance(team_ids, list):
                raise ValueError("team payload must be a list")
            loaded_ids = json.loads(loaded_json)  # None if the page has no team
        except (TypeError, ValueError) as e:
            return {"ok": False, "message": f"Invalid team payload: {e}"}
        return self._w.profile_data.handle_save_team(
            team_ids, xp_share_id or None, companion_id or None, loaded_ids
        )


class DexBridge(QObject):
    """The one thing the Ankidex may change: the badges for its rare sightings."""

    @pyqtSlot(str, result=int)
    def recordSighting(self, kind):
        """Award the badges of a sighting and return how many are new."""
        from ..functions.badges_functions import SIGHTING_BADGES, earn_badge

        return sum(earn_badge(badge) for badge in SIGHTING_BADGES.get(kind, ()))


class SettingsBridge(QObject):
    """Settings-screen actions — only meaningful when Settings is loaded."""

    def __init__(self, window):
        super().__init__()
        self._w = window

    @pyqtSlot(result="QVariant")
    def getSettings(self):
        return self._w.get_settings_data()

    # Accept a JSON-encoded string rather than a QVariant dict — PyQt's
    # QVariant → dict auto-unwrap can fail on the first invocation
    # (depending on Qt/PyQt versions), making the first save click error
    # out while later clicks succeed. Round-tripping through JSON removes
    # that ambiguity entirely.
    @pyqtSlot(str, result="QVariant")
    def saveSettings(self, payload_json):
        try:
            payload = json.loads(payload_json) if payload_json else {}
        except (TypeError, ValueError) as e:
            return {"ok": False, "message": f"Invalid payload JSON: {e}"}

        explicit_overrides = None
        if isinstance(payload, dict) and isinstance(payload.get("values"), dict):
            explicit_overrides = set(payload.get("explicit_hud_overrides") or ())
            explicit_overrides.update(payload.get("explicit_gif_overrides") or ())
            payload = payload["values"]
        return self._w.handle_save_settings(payload, explicit_overrides)

    @pyqtSlot(str, bool)
    def queueShellToast(self, message, is_error=False):
        """Carry a Settings save toast onto the next shell screen when leaving."""
        self._w.queue_shell_toast(message, is_error)

    @pyqtSlot(result=bool)
    def earnTourBadge(self):
        """Award the hidden arrow-key badge. True only when it is new."""
        from ..functions.badges_functions import SETTINGS_TOUR_BADGE, earn_badge

        return earn_badge(SETTINGS_TOUR_BADGE)

    @pyqtSlot(str, result=bool)
    def openExternalLink(self, url):
        """Open a validated https link in the user's default browser.

        QWebEngine pages must not navigate away from the settings screen for
        outbound links, so the page routes them through here instead.
        """
        target = QUrl(url)
        if (
            not target.isValid()
            or target.scheme().lower() != "https"
            or not target.host()
            or target.userName()
            or target.password()
        ):
            return False
        return bool(QDesktopServices.openUrl(target))

    @pyqtSlot(str, result="QVariant")
    def searchPokemon(self, query):
        """Return up to 20 Pokédex entries whose name contains `query`."""
        return self._w.handle_pokemon_search(query)

    @pyqtSlot(result="QVariant")
    def getCaughtPokemon(self):
        """Return list of [{id, name, sprite_url}] for all caught/collected Pokémon."""
        return self._w.handle_get_caught_pokemon()

    # The Item Wishlist's picker, like the catch wishlist's: everything it
    # holds by default, then what the player searches for.
    @pyqtSlot(result="QVariant")
    def getWishlistItems(self):
        """Return [{id, name, image_url}] for every item the wishlist takes."""
        return self._w.handle_wishlist_items()

    @pyqtSlot(str, result="QVariant")
    def searchWishlistItems(self, query):
        """Return up to 20 wishlist items whose name or identifier has `query`."""
        return self._w.handle_wishlist_item_search(query)


def _answer_later(view, callback, work):
    """Run ``work`` once the page has its answer, and pass the result to ``callback``.

    For anything that asks a question: its window is a web page, too, and Qt loads
    none while another page waits for the end of a call.
    """

    def run():
        try:
            result = work()
        except Exception as error:
            result = {"ok": False, "message": str(error)}
        if is_alive(view):
            view.page().runJavaScript(
                f"if (window.{callback}) window.{callback}({json.dumps(result)});"
            )

    QTimer.singleShot(0, run)


class ItemsBridge(QObject):
    """Items-screen actions — only meaningful when Items is loaded."""

    pokemonChoicesChanged = pyqtSignal()

    def __init__(self, window):
        super().__init__()
        self._w = window
        self._sent_choices = False

    def invalidate_choices(self):
        if self._sent_choices:
            self._sent_choices = False
            self.pokemonChoicesChanged.emit()

    @pyqtSlot(str, bool, result="QVariant")
    def buy(self, item_name, is_tm):
        result = self._w.handle_buy(item_name, bool(is_tm))
        self._w.push_screen_data()
        return result

    @pyqtSlot(str, int, result="QVariant")
    def sell(self, item_name, count):
        from ..functions.item_selling import sell

        result = sell(item_name, count)
        self._w.push_screen_data()
        return result

    @pyqtSlot(result="QVariant")
    def reroll(self):
        result = self._w.handle_reroll()
        self._w.push_screen_data()
        return result

    @pyqtSlot(bool, result="QVariant")
    def setSkipRerollConfirm(self, skip):
        return self._w.handle_set_skip_reroll_confirm(bool(skip))

    @pyqtSlot(result=bool)
    def isFirstCatchOdds(self):
        """True once on each computer, to explain the outline of the bars."""
        return first_times("catch-odds", 1)

    @pyqtSlot(str, result="QVariant")
    def useItem(self, item_name):
        return self._use(item_name, lambda: self._w.handle_use(item_name))

    def _use(self, item_name, use):
        from ..functions import encounter_data, rotom

        def work():
            result = use()
            self._w.push_screen_data()
            return result

        if item_name.lower() not in encounter_data.FOSSIL_HALVES | {rotom.CATALOG}:
            return work()
        _answer_later(self._w.webview_items, "itemUsed", work)
        return {"asking": True}

    @pyqtSlot(str, result="QVariant")
    def toggleWishlist(self, item_name):
        """Put the item on the Item Wishlist, or take it off."""
        result = self._w.handle_toggle_wishlist(item_name)
        self._w.push_screen_data()
        return result

    @pyqtSlot(str, int, result="QVariant")
    def setWishlistGoal(self, item_name, goal):
        """How many of a wished item the player wants. 0 is no goal."""
        result = self._w.handle_wishlist_goal(item_name, goal)
        self._w.push_screen_data()
        return result

    # In-shell Pokémon picker — replaces the legacy QInputDialog flow for
    # evolution items + held items. JS calls getPokemonChoices() to populate
    # the modal, then useItemOnPokemon() with the chosen individual_id.
    @pyqtSlot(str, result="QVariant")
    def getPokemonChoices(self, item_name=None):
        self._w._pokemon_choices_cache = None
        self._sent_choices = True
        return self._w.get_pokemon_choices(item_name)

    @pyqtSlot(str, str, result="QVariant")
    def useItemOnPokemon(self, item_name, individual_id):
        return self._use(
            item_name,
            lambda: self._w.handle_use_with_target(item_name, individual_id),
        )

    @pyqtSlot(str, str, result="QVariant")
    def unequipItem(self, individual_id, item_name):
        result = self._w.handle_unequip_item(individual_id, item_name)
        self._w.push_screen_data()
        return result

    # Back-compat: items.shop.js previously called bridge.openAnkidex; keep
    # it as a passthrough so older cached pages still work.
    @pyqtSlot()
    def openAnkidex(self):
        self._w.load_screen(SCREEN_ANKIDEX)


def _mobile_review_day():
    from ..functions.mobile_sync import capture_mobile_review_day

    return capture_mobile_review_day(services.db, services.tracker)


def _unused_grades(counts):
    from ..functions.mobile_sync import unused_grades

    try:
        return unused_grades(mw.col, counts)
    except Exception:
        # Show every grade if Anki's review log can't be read.
        return []


class MobileBridge(QObject):
    """Mobile reviews screen — data and actions."""

    def __init__(self, window):
        super().__init__()
        self._w = window
        # The request id of the replay commit in flight, if any.
        self._committing_replay = None
        self._current_pending_outcome = None

    def _push_to_mobile_view(self, function_name, *args):
        """Call ``window.<function_name>(*args)`` in the mobile page, if open."""
        view = getattr(self._w, "webview_mobile", None)
        if not is_alive(self._w) or not is_alive(view):
            return
        call = ", ".join(json.dumps(arg) for arg in args)
        view.page().runJavaScript(
            f"if (window.{function_name}) {{ window.{function_name}({call}); }}"
        )

    @pyqtSlot(result="QVariant")
    def getMobileStatus(self) -> dict:
        """
        Returns all data needed to render State 1 or State 2.
        Called by mobile.js on page load and after actions.
        """
        request = self._estimate_request = object()
        try:
            db = services.db
            # Language code (jp / sp / es_latam / en / ...) so the mobile battle
            # narration can localize itself; mirrors move_names._current_lang_code.
            try:
                from ..move_names import _current_lang_code

                mobile_language = _current_lang_code()
            except Exception:
                mobile_language = "en"
            # 1. Count and ease breakdown in one GROUP BY query (lightweight)
            rows = db.execute(
                """SELECT ease, COUNT(*) as cnt FROM pending_mobile_battles
                   WHERE resolved = 0 GROUP BY ease"""
            ).fetchall()
            pending_count = sum(r[1] for r in rows)

            # Read settings for cards_per_round
            from ..functions import mobile_sync, mobile_undo
            from ..functions.rare_entrances import menu_found

            # The page ends a replay that was left open on another save.
            handoff = {
                "entrances": menu_found(services.settings),
                "undo": mobile_undo.latest(db),
                "save": str(hash(db.identity_token())),
            }
            try:
                permission = mobile_sync.mobile_permission(db)
                handoff["paired"] = permission.scan is not None
            except Exception as error:
                handoff["hold"] = str(error)
                sync = getattr(services, "_save_sync", None)
                handoff["compare"] = bool(
                    sync and sync.mobile_compare == sync.scan_number
                )

            settings_obj = services.settings
            cards_per_round, _ = mobile_sync._parse_cards_per_round(settings_obj)

            # Read cached resolved count to compute total battle count quickly.
            # Wrapped individually so an older/unmigrated DB lacking the metadata
            # table degrades to resolved_battles=0 instead of failing the whole
            # status load.
            resolved_battles = 0
            try:
                cursor = db.execute(
                    "SELECT value FROM metadata WHERE key = 'mobile_resolved_encounters_count'"
                )
                row = cursor.fetchone()
                resolved_battles = int(row[0]) if row else 0
            except Exception:
                pass
            battle_count = resolved_battles + math.ceil(pending_count / cards_per_round)

            if pending_count == 0:
                return {
                    **handoff,
                    "pending_count": 0,
                    "cap": 10000,
                    "battle_count": 0,
                    "language": mobile_language,
                }

            # Populate ease breakdown from rows count
            ease_breakdown = {"1": 0, "2": 0, "3": 0, "4": 0}
            for row in rows:
                ease_breakdown[str(row[0])] = row[1]

            settings_obj = services.settings
            main_pokemon = services.main_pokemon
            trainer_card = services.trainer_card
            ankimon_tracker_obj = services.tracker

            # Auto-Resolve All has its own choices. It can't ask the player, so
            # Manual catches what was never caught, like "Catch new".
            from ..functions.encounter_functions import auto_catch_uses_collection

            auto_battle = mobile_sync.mobile_auto_battle(settings_obj)
            caught = mobile_sync.mobile_rare_catches(settings_obj)
            rare_kinds = [k.title() for k in mobile_sync.RARE_KINDS if k in caught]
            catch_new_scope = (
                "collection"
                if auto_battle == 3 and auto_catch_uses_collection(settings_obj)
                else "history"
            )

            # Main Pokémon info for preview
            main_pokemon_name = None
            main_pokemon_level = None
            sprite_mode = "static"
            if settings_obj is not None:
                sprite_mode = settings_obj.get(
                    "ankidex.spriteMode",
                    settings_obj.get(
                        "pokedex_v2.spriteMode",
                        "animated"
                        if settings_obj.get("gui.gif_in_collection", True)
                        else "static",
                    ),
                )

            main_pokemon_sprite = None
            if main_pokemon is not None:
                main_pokemon_name = main_pokemon.name
                main_pokemon_level = main_pokemon.level

                from ..functions.sprite_functions import get_relative_sprite_path

                # Mobile sprites always followed the GIF path; they obey the
                # master GIF setting, not the AnkiDex per-screen mode (which
                # AnkiDex stores passively on every exit).
                main_sprite_format = (
                    "gif"
                    if settings_obj is None
                    or settings_obj.get("gui.gif_in_collection", True)
                    else "png"
                )
                main_pokemon_sprite = get_relative_sprite_path(
                    main_pokemon.id,
                    bool(main_pokemon.shiny),
                    (main_pokemon.gender or "N"),
                    main_pokemon.name,
                    main_sprite_format,
                    main_pokemon,
                    wait=True,
                )
            # Trigger async estimates calculation if there are pending reviews
            estimates_loading = False
            estimates = {
                "xp": 0,
                "encounters": 0,
                "catches": 0,
                "caught_list": [],
                "is_truncated": False,
                "total_reviews": 0,
                "simulated_reviews": 0,
                "cash": 0,
            }
            if pending_count > 0 and "hold" not in handoff:
                estimates_loading = True
                review_day = _mobile_review_day()

                def run_sim(col):
                    # Read the queue once, under the same lock as a replay.
                    try:
                        result = mobile_sync.simulate_pending_mobile_battles(
                            None,
                            main_pokemon,
                            settings_obj,
                            trainer_card,
                            ankimon_tracker_obj,
                            ankimon_db=db,
                            review_day=review_day,
                        )
                    except (ValueError, RuntimeError) as error:
                        return {"error": str(error)}
                    return {
                        "xp": result["xp"],
                        "encounters": result["encounters"],
                        "catches": result["catches_count"],
                        "caught_list": result["caught"],
                        "is_truncated": result["is_truncated"],
                        "total_reviews": result["total_reviews"],
                        "simulated_reviews": result["simulated_reviews"],
                        "cash": result["cash"],
                    }

                def on_sim_success(result):
                    # Anki Sync, an Undo or another action may have replaced the queue.
                    if self._estimate_request is request:
                        self._push_to_mobile_view("updateMobileEstimates", result)

                from aqt.operations import QueryOp

                QueryOp(
                    parent=self._w, op=run_sim, success=on_sim_success
                ).without_collection().run_in_background()

            return {
                **handoff,
                "pending_count": pending_count,
                "pending_count_at_start": pending_count,
                "cards_per_round": cards_per_round,
                "battle_count": battle_count,
                "cap": 10000,
                "ease_breakdown": ease_breakdown,
                "unused_grades": _unused_grades(ease_breakdown),
                "estimates": estimates,
                "estimates_loading": estimates_loading,
                "auto_battle": auto_battle or 3,
                "catch_new_scope": catch_new_scope,
                "catch_rare": bool(rare_kinds),
                "rare_kinds": rare_kinds,
                "main_pokemon_name": main_pokemon_name,
                "main_pokemon_level": main_pokemon_level,
                "main_pokemon_sprite": main_pokemon_sprite,
                "sprite_mode": sprite_mode,
                "team_status": self.getTeamStatus(),
                "language": mobile_language,
            }
        except Exception as e:
            import traceback

            logger = services.logger
            if logger:
                logger.log(
                    "error", f"getMobileStatus failed: {e}\n{traceback.format_exc()}"
                )
            return {
                "error": str(e),
                "pending_count": 0,
                "pending_count_at_start": 0,
                "cap": 10000,
                "language": "en",
            }

    @pyqtSlot(result="QVariant")
    def getMobileHistory(self) -> list:
        """Retrieves mobile battle history."""
        try:
            return services.db.get_mobile_history(limit=500)
        except Exception as e:
            return []

    @pyqtSlot(result="QVariant")
    def clearMobileHistory(self) -> bool:
        """Clears mobile battle history."""
        try:
            from ..functions.mobile_sync import mobile_permission

            mobile_permission(services.db)
            return services.db.clear_mobile_history()
        except Exception as e:
            return False

    @pyqtSlot()
    def compareMobileSaves(self):
        sync = getattr(services, "_save_sync", None)
        if sync and sync.mobile_compare == sync.scan_number:
            sync.scan(manual=True)

    @pyqtSlot(result="QVariant")
    def dismissAll(self) -> dict:
        """
        Mark ALL pending battles as resolved without running any battle logic.
        This is the escape hatch for users who don't want to replay.
        """
        try:
            from ..functions.mobile_sync import dismiss_mobile_reviews
            from ..menu_buttons import update_mobile_badge

            count_before = dismiss_mobile_reviews(services.db)
            self._current_pending_outcome = None
            update_mobile_badge(0)
            return {"dismissed": count_before, "success": True}
        except Exception as e:
            return {"success": False, "error": str(e)}

    @pyqtSlot(str)
    def undoMobileAction(self, action_id: str) -> None:
        _answer_later(
            self._w.webview_mobile, "mobileUndone", lambda: self._undo(action_id)
        )

    def _undo(self, action_id: str) -> dict:
        """Confirm outside the transaction and recheck the exact game afterwards."""
        from ..functions import mobile_undo, mobile_sync

        try:
            db = services.db
            permission = mobile_sync.mobile_permission(db)
            action = mobile_undo.latest(db)
            if not action or action["id"] != action_id:
                raise ValueError("The last action changed. Refresh and try again.")
            count = action["reviews"]
            reviews = f"{count} review" + ("" if count == 1 else "s")
            text = f"Return {reviews} to the pending list?"
            if action["kind"] != "dismiss":
                text += " This removes the rewards, catches and battle history from this action."
            text += "\n\nYour Anki reviews and scheduling stay unchanged."
            if permission.scan is not None:
                text += " Sync this change before playing on the other computer."
            if services.ui.choose_sync("Undo last mobile action?", text, ["Undo"]) != 0:
                return {"cancelled": True}
            if services.db is not db or permission != mobile_sync.mobile_permission(db):
                raise ValueError("The game changed. Refresh and try again.")
            restored = mobile_undo.undo(db, action_id)
            self._current_pending_outcome = None
            return {"success": True, "restored": restored}
        except Exception as error:
            return {"success": False, "error": str(error)}

    def _run_resolve_all(self, limit=None):
        # Lazy import: mobile_sync is a later unit; callers translate its
        # absence into a benign error payload instead of crashing the shell.
        from ..functions.mobile_sync import resolve_all

        review_day = _mobile_review_day()
        return resolve_all(
            db=services.db,
            settings_obj=services.settings,
            tracker=services.tracker,
            trainer_card=services.trainer_card,
            main_pokemon=services.main_pokemon,
            logger=services.logger,
            review_day=review_day,
            limit=limit,
        )

    @pyqtSlot(result="QVariant")
    def resolveAll(self) -> dict:
        """Resolve pending reviews using current state, which may have changed since the preview."""
        try:
            return self._run_resolve_all()
        except Exception as e:
            import traceback

            logger = services.logger
            if logger:
                logger.log("error", f"resolveAll failed: {e}\n{traceback.format_exc()}")
            return {"success": False, "error": str(e)}

    @pyqtSlot(int, result="QVariant")
    def resolveChunk(self, limit: int) -> dict:
        """
        Resolves a chunk of pending battles up to the specified limit.
        """
        try:
            res = self._run_resolve_all(limit=limit)
            if isinstance(res, dict) and res.get("success"):
                res["done"] = services.db.get_pending_mobile_count() == 0
            return res
        except Exception as e:
            return {"success": False, "error": str(e)}

    @pyqtSlot()
    def startBulkResolve(self):
        """Starts bulk auto-resolve in a background thread."""
        if not getattr(self, "_bulk_progress", {}).get("done", True):
            return
        try:
            from ..functions.mobile_sync import mobile_permission, resolve_all

            db = services.db
            expected = mobile_permission(db)
            total = db.get_pending_mobile_count()
        except Exception as error:
            self._bulk_progress = {"done": True, "error": str(error)}
            return
        self._bulk_progress = {
            "processed": 0,
            "total": total,
            "resolved": 0,
            "catches": 0,
            "cash_gained": 0,
            "trainer_xp_gained": 0,
            "xp_gained": 0,
            "caught_list": [],
            "unfinished_reviews": 0,
            "done": False,
            "error": None,
        }
        self._bulk_paused = False
        self._bulk_stopped = False
        self._bulk_refreshed = False
        self._bulk_last_yield = 0.0  # GIL-yield throttle clock (Bug 2)

        review_day = _mobile_review_day()

        def bg_resolve():
            try:

                def progress_cb(status, total=None):
                    if isinstance(status, dict):
                        self._bulk_progress.update(status)
                    else:
                        self._bulk_progress["processed"] = status
                        if total is not None:
                            self._bulk_progress["total"] = total

                    import time

                    # GIL yield / rate limit (Bug 2). The per-review battle
                    # simulation is CPU-bound pure Python that holds the GIL; on a
                    # plain worker thread it starves the Qt GUI thread, so the
                    # progress bar froze then jumped and Pause/Stop registered late.
                    # Sleeping briefly hands the GIL to the GUI thread so it can
                    # repaint and process clicks. Time-gated (~3ms handed over per
                    # ~20ms of work => ~13% slower, smooth UI) rather than per call,
                    # so throughput barely drops. Only the background bulk-resolve
                    # passes a progress_callback, so the synchronous post-sync
                    # auto-resolve path is unaffected.
                    now = time.monotonic()
                    if now - getattr(self, "_bulk_last_yield", 0.0) >= 0.02:
                        time.sleep(0.003)
                        self._bulk_last_yield = time.monotonic()

                    while getattr(self, "_bulk_paused", False) and not getattr(
                        self, "_bulk_stopped", False
                    ):
                        time.sleep(0.1)

                    if getattr(self, "_bulk_stopped", False):
                        return False
                    return True

                if services.db is not db:
                    raise ValueError("The game changed. Refresh and try again.")
                res = resolve_all(
                    db=db,
                    expected=expected,
                    settings_obj=services.settings,
                    tracker=services.tracker,
                    trainer_card=services.trainer_card,
                    main_pokemon=services.main_pokemon,
                    logger=services.logger,
                    review_day=review_day,
                    limit=None,
                    progress_callback=progress_cb,
                )
                if res:
                    if not res.get("success", True):
                        raise Exception(
                            res.get("error", "Unknown error in background resolve")
                        )
                    self._bulk_progress["processed"] = res.get("reviews_processed", 0)
                    self._bulk_progress["resolved"] = res.get("resolved", 0)
                    self._bulk_progress["catches"] = res.get("catches", 0)
                    self._bulk_progress["cash_gained"] = res.get("cash_gained", 0)
                    self._bulk_progress["trainer_xp_gained"] = res.get(
                        "trainer_xp_gained", 0
                    )
                    self._bulk_progress["xp_gained"] = res.get("xp_gained", 0)
                    self._bulk_progress["unfinished_reviews"] = res.get(
                        "unfinished_reviews", 0
                    )
                    if res.get("caught_list"):
                        self._bulk_progress["caught_list"] = res.get("caught_list")

            except Exception as e:
                import traceback

                logger = services.logger
                if logger:
                    logger.log(
                        "error", f"bg_resolve failed: {e}\n{traceback.format_exc()}"
                    )
                self._bulk_progress["error"] = str(e)
            finally:
                self._bulk_progress["done"] = True

        thread = threading.Thread(target=bg_resolve, daemon=True)
        thread.start()

    @pyqtSlot()
    def pauseBulkResolve(self):
        self._bulk_paused = True

    @pyqtSlot()
    def resumeBulkResolve(self):
        self._bulk_paused = False

    @pyqtSlot()
    def stopBulkResolve(self):
        self._bulk_stopped = True

    @pyqtSlot(result="QVariant")
    def getBulkResolveProgress(self) -> dict:
        progress = getattr(
            self, "_bulk_progress", {"done": True, "processed": 0, "total": 0}
        ).copy()
        progress["paused"] = getattr(self, "_bulk_paused", False)
        # If it just finished, perform safe main-thread refreshes!
        if progress.get("done") and not getattr(self, "_bulk_refreshed", False):
            self._bulk_refreshed = True
            try:
                # Refresh trainer card
                if services.trainer_card:
                    services.trainer_card.refresh()
                # Refresh active companion
                if services.main_pokemon:
                    from ..functions.update_main_pokemon import update_main_pokemon

                    update_main_pokemon(services.main_pokemon)
                # Update mobile badge safely on main thread
                try:
                    remaining = services.db.get_pending_mobile_count()
                    from ..menu_buttons import update_mobile_badge

                    update_mobile_badge(remaining)
                except Exception:
                    pass
                # Live-refresh whatever screen is showing (self._w IS the shell
                # window) and emit the seam signal for any cross-cutting
                # listeners — replaces exp's singletons.notify_stats_changed().
                self._w.refresh_live_screen()
                events.emit("stats_changed")
            except Exception as e:
                import traceback

                logger = services.logger
                if logger:
                    logger.log(
                        "error",
                        f"Error refreshing singletons after bulk resolve: {e}\n{traceback.format_exc()}",
                    )
        return progress

    @pyqtSlot(str, result="QVariant")
    def resolveNext(self, companion_id: str = "") -> dict:
        if self._committing_replay is not None:
            # A new preview would replace the outcome being saved. Retry later.
            return {"busy": True}
        try:
            # Lazy import: mobile_sync is a later unit — benign error if absent.
            from ..functions.mobile_sync import resolve_next

            db = services.db
            settings_obj = services.settings
            tracker = services.tracker
            trainer_card = services.trainer_card
            main_pokemon = services.main_pokemon
            review_day = _mobile_review_day()

            # Test seam: under the suite aqt.operations is stubbed with a no-op
            # MagicMock, so QueryOp never delivers a result. Resolve synchronously
            # there and return the outcome inline; production dispatches off-thread
            # and pushes the result to the view via JS.
            if "PYTEST_CURRENT_TEST" in os.environ:
                res = resolve_next(
                    companion_id=companion_id,
                    db=db,
                    settings_obj=settings_obj,
                    tracker=tracker,
                    trainer_card=trainer_card,
                    main_pokemon=main_pokemon,
                    logger=services.logger,
                    review_day=review_day,
                )
                if isinstance(res, dict) and "current_pending_outcome" in res:
                    outcome = res["current_pending_outcome"]
                    if outcome:
                        outcome.update(
                            {
                                "main_pokemon": main_pokemon,
                                "trainer_card": trainer_card,
                                "settings_obj": settings_obj,
                            }
                        )
                    self._current_pending_outcome = outcome
                    return res["result"]
                return res
            else:
                from aqt.operations import QueryOp

                def run_sim(col):
                    try:
                        return resolve_next(
                            companion_id=companion_id,
                            db=db,
                            settings_obj=settings_obj,
                            tracker=tracker,
                            trainer_card=trainer_card,
                            main_pokemon=main_pokemon,
                            logger=services.logger,
                            review_day=review_day,
                        )
                    except (ValueError, RuntimeError) as error:
                        return {"error": str(error)}

                def on_sim_success(sim_res):
                    if (
                        isinstance(sim_res, dict)
                        and "current_pending_outcome" in sim_res
                    ):
                        outcome = sim_res["current_pending_outcome"]
                        if outcome:
                            outcome.update(
                                {
                                    "main_pokemon": main_pokemon,
                                    "trainer_card": trainer_card,
                                    "settings_obj": settings_obj,
                                }
                            )
                        self._current_pending_outcome = outcome
                        result_data = sim_res["result"]
                    else:
                        result_data = sim_res

                    self._push_to_mobile_view("onResolveNextReady", result_data)

                QueryOp(
                    parent=self._w, op=run_sim, success=on_sim_success
                ).without_collection().run_in_background()

                return {"loading": True}
        except Exception as e:
            import traceback

            logger = services.logger
            if logger:
                logger.log(
                    "error", f"resolveNext failed: {e}\n{traceback.format_exc()}"
                )
            return {"success": False, "error": str(e)}

    @pyqtSlot(str, str, result="QVariant")
    def commitReplayOutcome(self, choice: str, request_id: str = "") -> dict:
        """Save the previewed battle; the result follows by ``onReplayCommitted``.

        Returns ``{"loading": true}`` once the save is queued. The result is then
        pushed to ``window.onReplayCommitted(request_id, result)`` after the
        worker commits, possibly before this slot's own reply reaches the page.
        Any other reply is final and nothing is pushed.
        """
        if self._committing_replay is not None:
            return {
                "success": False,
                "busy": True,
                "error": "This battle is already being saved.",
            }
        try:
            # Lazy import: mobile_sync is a later unit — benign error if absent.
            from ..functions.mobile_sync import commit_replay_outcome

            db = services.db
            if db is None:
                return {"success": False, "error": "Database service is uninitialized."}
            outcome_data = self._current_pending_outcome
            self._committing_replay = request_id

            def finished(result):
                self._committing_replay = None
                # Committed, or never committable: either way this outcome is
                # done. A newer preview stored meanwhile stays.
                if (
                    result.get("success") or result.get("stale")
                ) and self._current_pending_outcome is outcome_data:
                    self._current_pending_outcome = None
                self._push_to_mobile_view("onReplayCommitted", request_id, result)

            res = commit_replay_outcome(
                choice=choice,
                outcome_data=outcome_data,
                db=db,
                settings_obj=services.settings,
                trainer_card=services.trainer_card,
                main_pokemon=services.main_pokemon,
                achievements_dict=services.achievements,
                logger=services.logger,
                on_complete=finished,
            )
            if not res.get("loading"):
                # Refused before any work was queued: this reply is the result.
                self._committing_replay = None
                if res.get("stale") and self._current_pending_outcome is outcome_data:
                    self._current_pending_outcome = None
            return res
        except Exception as e:
            self._committing_replay = None
            import traceback

            logger = services.logger
            if logger:
                logger.log(
                    "error",
                    f"commitReplayOutcome failed: {e}\n{traceback.format_exc()}",
                )
            return {"success": False, "error": str(e)}

    @pyqtSlot(str, result="QVariant")
    def toggleMobileCompanion(self, individual_id: str) -> dict:
        """Toggle a team member in/out of mobile.inactive_companions. Returns updated inactive list."""
        try:
            from ..functions.mobile_sync import mobile_permission

            mobile_permission(services.db)
            settings_obj = services.settings
            inactive = settings_obj.get("mobile.inactive_companions", [])
            if not isinstance(inactive, list):
                inactive = []
            inactive = [str(x) for x in inactive]
            if individual_id in inactive:
                inactive.remove(individual_id)
            else:
                inactive.append(individual_id)
            settings_obj.set("mobile.inactive_companions", inactive)
            return {"inactive": inactive, "success": True}
        except Exception as e:
            return {"success": False, "error": str(e)}

    @pyqtSlot(int, result="QVariant")
    def setAutoBattle(self, mode: int) -> dict:
        """Save how Auto-Resolve All battles. Desktop battles keep their setting."""
        if mode not in (1, 2, 3):
            return {"success": False, "error": "Unknown Auto-Battle choice."}
        return self._save_mobile_setting("mobile.automatic_battle", mode)

    @pyqtSlot(bool, result="QVariant")
    def setCatchRare(self, on: bool) -> dict:
        """Save whether Auto-Resolve All always catches rare Pokémon."""
        return self._save_mobile_setting("mobile.auto_catch_rare", on)

    # --- Entrances of rare Pokémon in a replay, and their hidden menu ---

    @pyqtSlot(str, result="QVariant")
    def entrancePlayed(self, kind: str) -> dict:
        """Count an entrance. The page then shows what the player has found."""
        from ..functions.badges_functions import DIANCIE_BADGE, check_for_badge
        from ..functions.rare_entrances import DIANCIE, entrance_played

        return {
            "menu": entrance_played(services.settings),
            "diancie": kind == DIANCIE
            and not check_for_badge(services.achievements or {}, DIANCIE_BADGE),
        }

    @pyqtSlot(result="QVariant")
    def getEntrances(self) -> dict:
        from ..functions.badges_functions import DIANCIE_BADGE, check_for_badge
        from ..functions.rare_entrances import effect_choices, entrance_choices

        return {
            "choices": entrance_choices(services.trainer_card, services.settings),
            "effects": effect_choices(services.settings),
            "found": check_for_badge(services.achievements or {}, DIANCIE_BADGE),
        }

    @pyqtSlot(str, bool)
    def setEntrance(self, kind: str, on: bool):
        from ..functions.rare_entrances import set_entrance

        set_entrance(services.settings, kind, on)

    @pyqtSlot(str, bool)
    def setEntranceEffect(self, effect: str, on: bool):
        from ..functions.rare_entrances import set_effect

        set_effect(services.settings, effect, on)

    @pyqtSlot(result=bool)
    def findDiancie(self) -> bool:
        """Award the hidden Diancie badge. True only when it is new."""
        from ..functions.badges_functions import DIANCIE_BADGE, earn_badge

        return earn_badge(DIANCIE_BADGE)

    @pyqtSlot()
    def openDiscord(self):
        from ..functions.url_functions import join_discord_url

        join_discord_url()

    def _save_mobile_setting(self, key, value) -> dict:
        try:
            from ..functions.mobile_sync import mobile_permission

            mobile_permission(services.db)
            services.settings.set(key, value)
            return {"success": True}
        except Exception as error:
            return {"success": False, "error": str(error)}

    @pyqtSlot(result="QVariant")
    def getTeamStatus(self) -> dict:
        """Returns the current team with inactive flags for rendering the mobile team grid."""
        try:
            db = services.db
            team_rows = db.get_team()
            settings_obj = services.settings
            inactive = (
                set(settings_obj.get("mobile.inactive_companions", []))
                if settings_obj
                else set()
            )
            sprite_format = (
                "gif"
                if not settings_obj or settings_obj.get("gui.gif_in_collection", True)
                else "png"
            )
            from ..functions.sprite_functions import get_relative_sprite_path

            team_list = []
            for t in team_rows:
                ind_id = t.get("individual_id")
                if ind_id:
                    data = db.get_pokemon(ind_id)
                    if data:
                        from ..pyobj.pokemon_obj import PokemonObject

                        pkmn = PokemonObject(**data)
                        name = pkmn.display_name
                        level = data.get("level", 5)
                        shiny = bool(data.get("shiny", False))
                        gender = data.get("gender") or "N"
                        pkmn_id = data.get("id")
                        pkmn_type = data.get("type", ["Normal"])
                        if isinstance(pkmn_type, str):
                            pkmn_type = [pkmn_type]

                        sprite_path = get_relative_sprite_path(
                            pkmn_id,
                            shiny,
                            gender,
                            pkmn.name,
                            sprite_format,
                            pkmn,
                            wait=True,
                        )
                        is_inactive = ind_id in inactive

                        team_list.append(
                            {
                                "individual_id": ind_id,
                                "name": name,
                                "level": level,
                                "sprite_path": sprite_path,
                                "shiny": shiny,
                                "gift": bool(pkmn.gift_id),
                                "type": pkmn_type,
                                "inactive": is_inactive,
                            }
                        )

            return {"team": team_list, "inactive": list(inactive)}
        except Exception as e:
            return {"team": [], "inactive": [], "error": str(e)}

    @pyqtSlot(result="QVariant")
    def triggerAnkiSync(self) -> dict:
        """
        Triggers Anki's built-in synchronization on the main window.
        """
        try:
            from aqt import mw

            if hasattr(mw, "onSync"):
                from aqt.qt import QTimer

                QTimer.singleShot(0, mw.onSync)
                return {"success": True}
            else:
                return {"success": False, "error": "mw.onSync not available"}
        except Exception as e:
            return {"success": False, "error": str(e)}


class BackupBridge(QObject):
    """Backup-manager actions exposed to the Web UI."""

    def __init__(self, window):
        super().__init__()
        self._w = window
        self._operation = None
        self._action_active = False
        self._action_state_lock = threading.Lock()
        self._status_active = False

    def _manager(self):
        manager = getattr(self._w, "backup_manager", None)
        if manager is None:
            raise RuntimeError("Backup manager is not available.")
        return manager

    def _context_token(self):
        from ..services import services

        manager = self._manager()
        profile_manager = getattr(mw, "pm", None)
        settings = getattr(services, "settings", None)
        db = getattr(services, "db", None)
        confirmed = manager.capture_context()
        context = {
            "generation": confirmed.identity,
            "database_object": id(confirmed.db),
            "profile_epoch": confirmed.profile_epoch,
            "profile": str(getattr(profile_manager, "name", "") or ""),
            "profile_folder": str(manager._active_profile_folder() or ""),
            "database": str(getattr(db, "db_path", "") or ""),
            "account": str(settings.get("leaderboard.username", "") or "")
            if settings is not None
            else "",
            "trainer_id": str(settings.get("trainer.id", "") or "")
            if settings is not None
            else "",
            "trainer_name": str(settings.get("trainer.name", "") or "")
            if settings is not None
            else "",
        }
        payload = json.dumps(context, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def _context_matches(self, expected):
        try:
            return bool(expected) and expected == self._context_token()
        except RuntimeError:
            return False

    def _begin_action(self):
        from ..save_import import SaveOperationBusyError, reserve_save_operation

        with self._action_state_lock:
            if self._action_active:
                return False
            try:
                self._operation = reserve_save_operation()
            except SaveOperationBusyError:
                return False
            self._action_active = True
            return True

    def _end_action(self, operation):
        with self._action_state_lock:
            # A delayed completion must never release a newer request.
            if self._operation is operation:
                self._action_active = False
                self._operation = None
            operation.release()

    def _deliver_action_result(self, callback_name, result, finished):
        with finished["lock"]:
            if finished["delivered"]:
                return
            finished["delivered"] = True
        self._end_action(finished["operation"])
        try:
            self._w.webview_backup.page().runJavaScript(
                f"if (window.{callback_name}) window.{callback_name}({json.dumps(result)});"
            )
        except Exception as error:
            manager = getattr(self._w, "backup_manager", None)
            if manager is not None:
                manager.logger.log(
                    "error",
                    f"Could not deliver Backup Manager action result: {error}",
                )

    def _permitted_backup_paths(self, manager):
        """Return the set of resolved paths the manager currently lists as
        restorable backups. Used to confine WebChannel-supplied paths to
        entries the UI has actually shown the user."""
        entries = manager.get_backups(include_inactive=False) or []
        permitted = set()
        for entry in entries:
            # Entries may be dicts (with a "path" key) or plain path strings.
            if isinstance(entry, dict):
                raw = entry.get("path") or entry.get("backup_path")
            else:
                raw = entry
            if not raw:
                continue
            try:
                resolved = manager._resolve_backup_path(raw)
            except Exception:
                # If the manager can't resolve it, it isn't a valid backup.
                continue
            if resolved is not None:
                permitted.add(str(resolved))
        return permitted

    def _validate_backup_path(self, backup_path):
        """Raise ValueError unless backup_path resolves to a listed backup."""
        if not backup_path:
            raise ValueError("No backup path supplied.")
        manager = self._manager()
        permitted = self._permitted_backup_paths(manager)
        try:
            resolved = manager._resolve_backup_path(backup_path)
        except Exception as error:
            raise ValueError(f"Unresolvable backup path: {error}") from error
        if resolved is None or str(resolved) not in permitted:
            raise ValueError("Backup path is not one of the listed backups.")
        return resolved

    @staticmethod
    def _lead_sprite(save):
        """Return the web path to the sprite of a save's lead Pokémon, or None."""
        from ..functions.pokedex_functions import search_pokedex
        from ..functions.sprite_functions import get_relative_sprite_path

        name = save.get("main_pokemon_name")
        if not isinstance(name, str) or name in ("", "N/A"):
            return None
        # Summaries made before this was saved have only the name.
        pokemon_id = (
            save.get("main_pokemon_id")
            or search_pokedex(name, "actual_id")
            or search_pokedex(name, "num")
        )
        if not pokemon_id:
            return None
        return get_relative_sprite_path(
            pokemon_id,
            save.get("main_pokemon_shiny"),
            save.get("main_pokemon_gender"),
            name,
        )

    @pyqtSlot(str, result="QVariant")
    def getBackups(self, request_id):
        """Read backup/status files off-thread; correlate the reply with its page."""
        if self._status_active:
            return {"request_id": request_id, "retry": True}
        try:
            manager = self._manager()
            manager.refresh_profile_path()
            context = manager.capture_context()
            token = self._context_token()
            worker_manager = copy(manager)
            worker_manager.backups_path = context.backups_path
            # How many automatic backups stay. Developer mode keeps older ones
            # too, for this many days.
            developer = manager.settings_obj.get("misc.developer_mode")
            retention = {
                "count": manager.MAX_BACKUPS,
                "days": manager.MAX_BACKUP_AGE_DAYS if developer else None,
            }
        except Exception as error:
            return {"request_id": request_id, "error": str(error)}
        self._status_active = True

        def read_status(_col):
            pending = None
            if context is not None:
                from ..save_import import pending_import_status

                target = context.target
                try:
                    pending_status = pending_import_status(target)
                except Exception as status_error:
                    manager.logger.log(
                        "error",
                        f"Could not determine pending save import status: {status_error}",
                    )
                    pending_status = {
                        "state": "unknown",
                        "error": str(status_error),
                    }
                status = pending_status["state"]
                if status != "none":
                    info = pending_status.get("info", {})
                    # The page words each state for the player.
                    pending = {
                        "state": status,
                        "target": target.name,
                        "token": info.get("token"),
                        "warning": info.get("warning", ""),
                        "error": pending_status.get("error", ""),
                    }
            backups = worker_manager.get_backups(
                include_inactive=False,
                active_filename=context.source_filename,
            )
            current = None
            if context.target.exists():
                current = worker_manager._get_db_file_stats(context.target)
            for save in (*backups, *([current] if current else [])):
                save["sprite"] = self._lead_sprite(save)
            return {
                "backups": backups,
                "current": current,
                "retention": retention,
                "path": str(context.backups_path),
                "context": token,
                "pending": pending,
            }

        def deliver(result):
            from ..save_import import save_operation_busy

            self._status_active = False
            try:
                context.validate()
                if not self._context_matches(token):
                    raise RuntimeError("The active save changed during refresh.")
            except Exception:
                result = {"stale": True}
            with self._action_state_lock:
                result["busy"] = self._action_active or save_operation_busy()
            result["request_id"] = request_id
            try:
                self._w.webview_backup.page().runJavaScript(
                    "if (window.onBackupsLoaded) window.onBackupsLoaded("
                    + json.dumps(result)
                    + ");"
                )
            except Exception as error:
                manager.logger.log("error", f"Could not deliver backup status: {error}")

        def failed(error):
            deliver({"error": str(error)})

        try:
            from aqt.operations import QueryOp

            QueryOp(parent=self._w, op=read_status, success=deliver).failure(
                failed,
            ).without_collection().run_in_background()
        except Exception as error:
            self._status_active = False
            return {"request_id": request_id, "error": str(error)}
        return {"pending": True, "request_id": request_id}

    @pyqtSlot(str, result="QVariant")
    def createBackup(self, expected_context):
        """Kick off backup creation off the GUI thread.

        Returns immediately with {"pending": True}; the result is pushed to
        the webview via window.onBackupCreated(...) once the background
        task finishes.
        """
        manager = getattr(self._w, "backup_manager", None)
        if manager is None:
            return {"ok": False, "error": "Backup manager is not available."}
        if not self._context_matches(expected_context):
            return {
                "ok": False,
                "error": "The confirmed account or Anki profile changed. Reopen Backup Manager and confirm again.",
            }
        try:
            context = manager.capture_context()
        except Exception as error:
            return {"ok": False, "error": str(error)}
        if not self._begin_action():
            return {
                "ok": False,
                "error": "Another save operation is already in progress. Please wait.",
            }
        operation = self._operation
        context_changed = [False]

        def run_backup(_col):
            def validate_context():
                try:
                    context.validate()
                except RuntimeError:
                    context_changed[0] = True
                    raise RuntimeError(
                        "The confirmed account or Anki profile changed before the "
                        "backup could be published."
                    )

            try:
                operation.validate()
                validate_context()
                return manager.create_backup(
                    manual=True,
                    show_notifications=False,
                    before_publish=validate_context,
                    context=context,
                )
            finally:
                self._end_action(operation)

        finished = {
            "lock": threading.Lock(),
            "delivered": False,
            "operation": operation,
        }

        def finish_without_push():
            with finished["lock"]:
                if finished["delivered"]:
                    return
                finished["delivered"] = True
            self._end_action(operation)

        def on_success(ok, notify=True):
            result = {"ok": bool(ok)}
            if not ok:
                result["error"] = (
                    "The confirmed account or Anki profile changed before the "
                    "backup could be published. No backup was created."
                    if context_changed[0]
                    else getattr(manager, "last_error", None)
                    or "Could not create backup."
                )
                tb = getattr(manager, "last_traceback", None)
                if tb:
                    result["traceback"] = tb
            if notify:
                self._deliver_action_result("onBackupCreated", result, finished)
            else:
                finish_without_push()
            return result

        def on_error(exception, notify=True):
            result = {
                "ok": False,
                "error": (
                    "The confirmed account or Anki profile changed before the "
                    "backup could be published. No backup was created."
                    if context_changed[0]
                    else "Could not create backup."
                ),
                "traceback": "".join(
                    traceback.format_exception(
                        type(exception),
                        exception,
                        exception.__traceback__,
                    )
                ),
            }
            if notify:
                self._deliver_action_result("onBackupCreated", result, finished)
            else:
                finish_without_push()
            return result

        try:
            from aqt.operations import QueryOp
        except ImportError:
            # aqt.operations unavailable (very old Anki / test harness):
            # fall back to synchronous behaviour rather than dropping the call.
            try:
                return on_success(run_backup(None), notify=False)
            except Exception as error:
                return on_error(error, notify=False)

        try:
            op = QueryOp(parent=mw, op=run_backup, success=on_success)
            if hasattr(op, "failure"):
                op.failure(on_error).without_collection().run_in_background()
            else:
                op.without_collection().run_in_background()
        except Exception as error:
            on_error(error)
            return {"ok": False, "error": str(error)}

        return {"pending": True}

    @pyqtSlot(str, str, result="QVariant")
    def restoreBackup(self, backup_path, expected_context):
        """Kick off restore off the GUI thread.

        Returns {"pending": True} immediately, or {"ok": False, ...} if the
        path is rejected up front. On success the webview receives
        window.onBackupRestored({"ok": True, "pending_restart": <bool>}).
        """
        try:
            if not self._context_matches(expected_context):
                raise ValueError(
                    "The confirmed account or Anki profile changed. Reopen Backup Manager and confirm again."
                )
            resolved = self._validate_backup_path(backup_path)
            context = self._manager().capture_context()
            source_file = (
                self._manager()._resolve_backup_path(resolved, context.source_filename)
                / context.source_filename
            ).resolve()
        except (ValueError, RuntimeError) as error:
            return {"ok": False, "error": str(error)}

        manager = self._manager()
        if not self._begin_action():
            return {
                "ok": False,
                "error": "Another save operation is already in progress. Please wait.",
            }
        operation = self._operation

        def deliver_result(result):
            self._deliver_action_result("onBackupRestored", result, finished)

        finished = {
            "lock": threading.Lock(),
            "delivered": False,
            "operation": operation,
        }

        def launch_restore(confirm_unverified=False):
            def prepare_restore(_col):
                restored = manager.restore_backup(
                    str(resolved),
                    interactive=False,
                    confirm_unverified=confirm_unverified,
                    context=context,
                    source_file=source_file,
                    operation=operation,
                )

                if isinstance(restored, dict) and restored.get("status") == "staged":
                    warnings = []
                    if restored.get("warning"):
                        warnings.append(restored["warning"])
                    if confirm_unverified:
                        warnings.append(
                            "The current save was reported as damaged. It will be "
                            "kept as-is in recovery before the selected backup is installed."
                        )
                    pending_token = restored.get("pending_token")
                    if not isinstance(pending_token, str) or not pending_token:
                        manager.logger.log(
                            "error",
                            "Backup restore completed without returning its staged token.",
                        )
                    elif warnings:
                        try:
                            from ..save_import import set_pending_import_warning

                            if not set_pending_import_warning(
                                Path(restored["pending_target"]),
                                "\n\n".join(warnings),
                                expected_token=pending_token,
                            ):
                                manager.logger.log(
                                    "warning",
                                    "The staged restore changed before its warning could be saved.",
                                )
                        except Exception as error:
                            manager.logger.log(
                                "error",
                                f"Could not persist the prepared restore warning: {error}",
                            )
                    if warnings:
                        restored["warning"] = "\n\n".join(warnings)
                    if isinstance(pending_token, str) and pending_token:
                        restored["pending_token"] = pending_token
                        restored["pending_target"] = str(context.target)
                return restored

            def run_restore(_col):
                needs_confirmation = False
                try:
                    operation.validate()
                    restored = prepare_restore(_col)
                    needs_confirmation = (
                        isinstance(restored, dict)
                        and restored.get("status") == "confirmation_required"
                    )
                    return restored
                finally:
                    # Keep ownership through the GUI confirmation and retry,
                    # but terminal workers release even if their view is gone.
                    if not needs_confirmation:
                        self._end_action(operation)

            def on_success(restored):
                if not isinstance(restored, dict):
                    result = {
                        "ok": False,
                        "error": "Backup restore returned an invalid result.",
                    }
                elif restored.get("status") == "confirmation_required":
                    if not is_alive(self._w) or not self._context_matches(
                        expected_context
                    ):
                        deliver_result(
                            {
                                "ok": False,
                                "error": (
                                    "The confirmed account or Anki profile changed before "
                                    "damaged-save confirmation. Nothing was prepared."
                                ),
                            }
                        )
                        return
                    try:
                        from aqt.utils import askUser

                        confirmed = askUser(restored["message"], defaultno=True)
                    except Exception as error:
                        deliver_result(
                            {
                                "ok": False,
                                "error": f"Could not confirm backup restore: {error}",
                            }
                        )
                        return
                    if not confirmed:
                        deliver_result(
                            {
                                "ok": False,
                                "cancelled": True,
                                "error": "Backup restoration cancelled.",
                            }
                        )
                        return
                    if not self._context_matches(expected_context):
                        deliver_result(
                            {
                                "ok": False,
                                "error": (
                                    "The confirmed account or Anki profile changed during "
                                    "damaged-save confirmation. Nothing was prepared."
                                ),
                            }
                        )
                        return
                    launch_restore(confirm_unverified=True)
                    return
                elif restored.get("status") == "staged":
                    result = {
                        "ok": True,
                        "pending_restart": True,
                    }
                    result.update(
                        {
                            "pending_token": restored.get("pending_token"),
                            "pending_target": Path(restored["pending_target"]).name,
                            "warning": restored.get("warning", ""),
                        }
                    )
                else:
                    result = {
                        "ok": False,
                        "error": restored.get("error", "Backup restore failed."),
                    }
                deliver_result(result)

            def on_error(exception):
                deliver_result(
                    {
                        "ok": False,
                        "error": str(exception),
                        "traceback": "".join(
                            traceback.format_exception(
                                type(exception),
                                exception,
                                exception.__traceback__,
                            )
                        ),
                    }
                )

            if QueryOp is None:
                try:
                    on_success(run_restore(None))
                except Exception as error:
                    on_error(error)
                return

            try:
                op = QueryOp(parent=mw, op=run_restore, success=on_success)
                if hasattr(op, "failure"):
                    op.failure(on_error).without_collection().run_in_background()
                else:
                    op.without_collection().run_in_background()
            except Exception as error:
                on_error(error)

        try:
            from aqt.operations import QueryOp
        except ImportError:
            QueryOp = None

        try:
            launch_restore()
        except Exception as error:
            self._end_action(operation)
            return {"ok": False, "error": str(error)}

        return {"pending": True}

    def _refuse_while_busy(self):
        """The reply to send while another save operation runs, or None."""
        from ..save_import import save_operation_busy

        if not (self._action_active or save_operation_busy()):
            return None
        return {
            "ok": False,
            "error": "Another save operation is already in progress. Please wait.",
        }

    @pyqtSlot(result="QVariant")
    def closeAnki(self):
        """Close Anki, so that a prepared restore installs when it next starts.

        A failure arrives through ``window.onAnkiCloseFailed``.
        """
        refusal = self._refuse_while_busy()
        if refusal is not None:
            return refusal

        def close():
            from ..utils import close_anki

            try:
                close_anki(raise_on_error=True)
            except Exception as error:
                if is_alive(self._w):
                    self._w.webview_backup.page().runJavaScript(
                        "if (window.onAnkiCloseFailed) "
                        f"window.onAnkiCloseFailed({json.dumps(str(error))});"
                    )

        # Answer first: closing can destroy the page that waits for this reply.
        QTimer.singleShot(0, close)
        return {"ok": True}

    @pyqtSlot(result="QVariant")
    def cancelRestore(self):
        """Cancel a prepared save, as Cancel Pending Save Import in the menu does.

        The outcome arrives through ``window.showBackupNotice``.
        """
        from ..pyobj.save_transfer import cancel_pending_save_import_async

        refusal = self._refuse_while_busy()
        if refusal is not None:
            return refusal
        try:
            context = self._manager().capture_context(require_backup_path=False)
            cancel_pending_save_import_async(context, notify=self._w.show_backup_notice)
        except Exception as error:
            return {"ok": False, "error": str(error)}
        return {"ok": True}

    @pyqtSlot(str, result="QVariant")
    def deleteBackup(self, backup_path):
        if not self._begin_action():
            return {
                "ok": False,
                "error": "Another save operation is already in progress. Please wait.",
            }
        operation = self._operation
        try:
            resolved = self._validate_backup_path(backup_path)
        except Exception as error:
            self._end_action(operation)
            return {"ok": False, "error": str(error)}
        try:
            return self._w.backup_manager.delete_backup(
                str(resolved),
                interactive=False,
            )
        except Exception as error:
            return {
                "ok": False,
                "error": str(error),
                "traceback": traceback.format_exc(),
            }
        finally:
            self._end_action(operation)

    @pyqtSlot(result="QVariant")
    def openBackupFolder(self):
        if not self._begin_action():
            return {
                "ok": False,
                "error": "Another save operation is already in progress. Please wait.",
            }
        operation = self._operation
        try:
            manager = self._w.backup_manager
            manager.refresh_profile_path()
            path = manager.backups_path
            if not path:
                return {"ok": False, "error": "Backup path is not initialized."}
            if not path.exists():
                return {"ok": False, "error": f"Backup path does not exist: {path}"}
            if hasattr(os, "startfile"):
                os.startfile(str(path))
                return {"ok": True}
            opened = bool(QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))))
            return {
                "ok": opened,
                "error": None if opened else "Qt could not open the backup path.",
            }
        except Exception as error:
            return {
                "ok": False,
                "error": str(error),
                "traceback": traceback.format_exc(),
            }
        finally:
            self._end_action(operation)


# Qt on Windows, and KDE's Qt plugin on Linux, reset the title bar on these.
TITLE_BAR_RESETS = {
    QEvent.Type.ApplicationPaletteChange.value,  # Anki changed its theme
    210,  # QEvent::ThemeChange, which PyQt6 does not name: Windows changed its own
}


class AnkimonItemsWeb(QDialog):
    def __init__(
        self,
        addon_dir,
        shop_manager,
        item_window,
        ankimon_tracker,
        trainer_card=None,
        settings_obj=None,
        logger=None,
        backup_manager=None,
    ):
        """
        Initialize the persistent web-based Ankimon interface and its data bridges.

        Parameters:
            addon_dir: Directory containing the add-on resources.
            shop_manager: Manager for shop inventory and player currency.
            item_window: Legacy item-window integration used for item actions.
            ankimon_tracker: Tracker providing Ankimon gameplay state.
            trainer_card: Optional trainer-card data source.
            settings_obj: Optional settings manager.
            logger: Optional logger for JavaScript console messages.
        """
        super().__init__()
        self.addon_dir = addon_dir
        self.shop_manager = shop_manager
        self.item_window = item_window
        self.ankimon_tracker = ankimon_tracker
        self.backup_manager = backup_manager

        # Instantiate isolated, private browser profile to prevent Anki
        # and other addons from injecting conflicting scripts/stylesheets
        self.profile = QWebEngineProfile()
        older_anki.fix_pages(self.profile)

        # Profile + Team are folded into this shell so all five screens share
        # one window and one dropdown. Their data lives in ProfileData.
        self.profile_data = ProfileData(addon_dir, trainer_card, settings_obj, logger)
        self._pending_profile_action = None
        from ..ankimon_pc_web.pc_bridge import PcBridge, visible_part
        from ..ankimon_pc_web.pc_data import PcData

        self.pc_data = PcData(self._lookup_description, visible_part)
        # The Pokémon that the PC opens at its next push, such as one from a trade.
        self.pending_pc_pokemon = None
        # The setting that Settings puts the cursor on at its next push.
        self._pending_setting = None
        # Live updates: map of screen -> bound method that pushes fresh data to
        # that screen. Only screens listed here react to gameplay events. To add
        # a new live screen (e.g. a Stats screen), add an entry here, a matching
        # _push_*_live method, and a window.liveRefreshX receiver in its JS.
        # See ankimon_items_web/LIVE_UPDATES.md.
        self._live_refreshers = {
            SCREEN_PROFILE: self._push_profile_live,
            SCREEN_PC: self._push_pc_live,
            SCREEN_MOBILE: self._push_mobile_live,
            SCREEN_HISTORY: self._push_history_live,
        }
        self._live_refresh_pending = False
        self.current_screen = None
        self.setWindowTitle("Ankimon")
        self.setWindowIcon(QIcon(str(icon_path)))

        # Disabled WA_TranslucentBackground to prevent heavy window-level repaint
        # flickering under Windows DWM when QWebEngineView re-composes or updates.
        # self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowFlags(
            self.windowFlags()
            | Qt.WindowType.WindowMaximizeButtonHint
            | Qt.WindowType.WindowMinimizeButtonHint
        )
        self.resize(1180, 720)

        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.setLayout(layout)

        self.setObjectName("ankimonShell")
        frame = QFrame()
        frame.setObjectName("ankimonShellFrame")
        frame.setContentsMargins(0, 0, 0, 0)
        frame.setFrameStyle(QFrame.Shape.NoFrame)
        frame.setLayout(QVBoxLayout())
        frame.layout().setContentsMargins(0, 0, 0, 0)
        layout.addWidget(frame)

        self.stack = QStackedWidget()
        self.stack.setObjectName("ankimonShellStack")
        frame.layout().addWidget(self.stack)

        self.webview_items = QWebEngineView()
        self.webview_items.setPage(
            SafeWebEnginePage(self.profile, SCREEN_ITEMS, logger, self.webview_items)
        )

        self.webview_ankidex = QWebEngineView()
        self.webview_ankidex.setPage(
            SafeWebEnginePage(
                self.profile, SCREEN_ANKIDEX, logger, self.webview_ankidex
            )
        )

        self.webview_settings = QWebEngineView()
        self.webview_settings.setPage(
            SafeWebEnginePage(
                self.profile, SCREEN_SETTINGS, logger, self.webview_settings
            )
        )

        self.webview_profile = QWebEngineView()
        self.webview_profile.setPage(
            SafeWebEnginePage(
                self.profile, SCREEN_PROFILE, logger, self.webview_profile
            )
        )

        self.webview_team = QWebEngineView()
        self.webview_team.setPage(
            SafeWebEnginePage(self.profile, SCREEN_TEAM, logger, self.webview_team)
        )

        self.webview_pc = QWebEngineView()
        self.webview_pc.setPage(
            SafeWebEnginePage(self.profile, SCREEN_PC, logger, self.webview_pc)
        )

        self.webview_mobile = QWebEngineView()
        self.webview_mobile.setPage(
            SafeWebEnginePage(self.profile, SCREEN_MOBILE, logger, self.webview_mobile)
        )

        self.webview_history = QWebEngineView()
        self.webview_history.setPage(
            SafeWebEnginePage(
                self.profile, SCREEN_HISTORY, logger, self.webview_history
            )
        )

        self.webview_backup = QWebEngineView()
        self.webview_backup.setPage(
            SafeWebEnginePage(self.profile, SCREEN_BACKUP, logger, self.webview_backup)
        )
        self.webview_update = QWebEngineView()
        self.webview_update.setPage(
            SafeWebEnginePage(self.profile, SCREEN_UPDATE, logger, self.webview_update)
        )
        self._views = {
            SCREEN_ITEMS: self.webview_items,
            SCREEN_ANKIDEX: self.webview_ankidex,
            SCREEN_SETTINGS: self.webview_settings,
            SCREEN_PROFILE: self.webview_profile,
            SCREEN_TEAM: self.webview_team,
            SCREEN_PC: self.webview_pc,
            SCREEN_MOBILE: self.webview_mobile,
            SCREEN_HISTORY: self.webview_history,
            SCREEN_BACKUP: self.webview_backup,
            SCREEN_UPDATE: self.webview_update,
        }

        self.bridge = ItemsBridge(self)
        self.nav = NavBridge(self)
        self.dex_bridge = DexBridge(self)
        self.settings_bridge = SettingsBridge(self)
        self.trainer_bridge = TrainerBridge(self)
        self.gift_bridge = GiftBridge(self)
        self.team_bridge = TeamBridge(self)
        self.pc_bridge = PcBridge(self)
        self._mobile_bridge = MobileBridge(self)
        self.backup_bridge = BackupBridge(self)
        from ..pyobj.update_manager_web import UpdateManagerBridge

        self.update_bridge = UpdateManagerBridge(self, logger)

        bridges_by_name = {
            "bridge": self.bridge,
            "nav": self.nav,
            "dex": self.dex_bridge,
            "settings": self.settings_bridge,
            "trainer": self.trainer_bridge,
            "gift": self.gift_bridge,
            "team": self.team_bridge,
            "pc": self.pc_bridge,
            "mobile": self._mobile_bridge,
            "backup": self.backup_bridge,
            "update": self.update_bridge,
        }

        # Each page gets a separate channel containing only its native bridge
        # and navigation. This limits what a compromised page can invoke.
        for screen, view in self._views.items():
            view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
            self.stack.addWidget(view)

            channel = QWebChannel(view)
            register_screen_bridges(channel, screen, bridges_by_name)
            view.page().setWebChannel(channel)

            view.loadFinished.connect(
                lambda ok, s=screen: self._on_screen_load_finished(ok, s)
            )

        self.loaded_screens = set()
        # Screens whose first load has actually *finished* (loaded_screens
        # only records that a load was kicked off). Used to decide whether a
        # forced view can be pushed immediately or must wait for loadFinished.
        self.ready_screens = set()
        # One-shot Items View filter ('in_shop' | 'owned') requested by a menu
        # entry (Mart vs Item Bag). Consumed by the next inventory push, then
        # cleared so later pushes (buy/use/reroll) don't reset the user's view.
        self.pending_view = None
        self._pending_backup_notice = None
        self._pending_shell_toast = None
        self._save_adjustment_for_seq = None
        # The first show() is fed by the open path; later re-shows refresh data.
        self._shown_once = False

        self._theme = None
        self._subscribe_to_anki_theme()
        self.apply_theme()

        # Boot with Items by default; menu entries can call load_screen()
        # before show() to pick a different initial screen.
        self.load_screen(SCREEN_ITEMS)
        self._restore_geometry()

    # ------------------------------------------------------------------
    # Theme
    # ------------------------------------------------------------------
    def _subscribe_to_anki_theme(self):
        # The handler is recorded on the services registry so that a rebuilt
        # window replaces the previous window's handler (see reviewer_obj.py).
        record = "_web_shell_theme_handler"
        previous = getattr(services, record, None)
        if previous is not None:
            try:
                gui_hooks.theme_did_change.remove(previous)
            except (ValueError, AttributeError):
                pass
        gui_hooks.theme_did_change.append(self.apply_theme)
        setattr(services, record, self.apply_theme)

    def apply_theme(self):
        """Show every screen in the theme chosen in Settings."""
        settings_obj = (
            self.shop_manager.settings_obj if self.shop_manager is not None else None
        )
        choice = (
            settings_obj.get("gui.web_theme", web_theme.MATCH_ANKI)
            if settings_obj is not None
            else web_theme.MATCH_ANKI
        )
        theme = web_theme.resolve_theme(choice, theme_manager.night_mode)
        if theme == self._theme:
            return
        self._theme = theme

        # Paint the shell from the first frame. The web views set their own page
        # background, but the surrounding QDialog/QFrame/QStackedWidget would
        # otherwise briefly show the system palette while a screen loads. Select
        # them by name: message boxes and tooltips opened from here are QDialogs
        # and QFrames too, and they keep Anki's text color.
        background = web_theme.WINDOW_BACKGROUND[theme]
        self.setStyleSheet(
            "#ankimonShell, #ankimonShellFrame, #ankimonShellStack "
            f"{{ background-color: {background}; }}"
        )
        source = web_theme.theme_script(theme)
        self._run_on_page_creation("ankimon-theme", source)
        for screen, view in self._views.items():
            view.page().setBackgroundColor(QColor(background))
            if screen in self.loaded_screens:
                view.page().runJavaScript(source)
        self._paint_title_bar()

    def _paint_title_bar(self):
        # Without a native window, winId() would create one too early.
        if self.testAttribute(Qt.WidgetAttribute.WA_WState_Created):
            paint_title_bar(self, self._theme)

    def event(self, event):
        handled = super().event(event)
        kind = event.type()
        if getattr(kind, "value", kind) in TITLE_BAR_RESETS:
            self._paint_title_bar()
            # The reset on KDE waits in Qt's queue and can arrive after our color.
            QTimer.singleShot(100, self._paint_title_bar)
        return handled

    def _run_on_page_creation(self, name, source):
        """Run ``source`` in pages loaded from now on, before they paint."""
        scripts = self.profile.scripts()
        for script in scripts.find(name):
            scripts.remove(script)
        script = QWebEngineScript()
        script.setName(name)
        script.setSourceCode(source)
        script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
        script.setWorldId(QWebEngineScript.ScriptWorldId.ApplicationWorld)
        scripts.insert(script)

    # ------------------------------------------------------------------
    # Screen switching
    # ------------------------------------------------------------------
    def open_setting(self, key):
        """Open Settings with the cursor on one setting."""
        self._pending_setting = key
        self.load_screen(SCREEN_SETTINGS)

    def load_screen(self, screen):
        def do_load():
            if self.current_screen == SCREEN_BACKUP and screen != SCREEN_BACKUP:
                self._retire_backup_confirmation()
            if self.current_screen == SCREEN_PROFILE and screen != SCREEN_PROFILE:
                self._close_profile_pop_ups()
            self.current_screen = screen
            if screen == SCREEN_ITEMS:
                target_view = self.webview_items
                path = self.addon_dir / "ankimon_items_web" / "shop.html"
            elif screen == SCREEN_ANKIDEX:
                target_view = self.webview_ankidex
                path = self.addon_dir / "ankidex" / "ankidex.html"
            elif screen == SCREEN_SETTINGS:
                target_view = self.webview_settings
                path = self.addon_dir / "ankimon_items_web" / "settings.html"
            elif screen == SCREEN_PROFILE:
                target_view = self.webview_profile
                path = self.addon_dir / "ankimon_profile_web" / "profile.html"
            elif screen == SCREEN_TEAM:
                target_view = self.webview_team
                path = self.addon_dir / "ankimon_profile_web" / "team.html"
            elif screen == SCREEN_PC:
                target_view = self.webview_pc
                path = self.addon_dir / "ankimon_pc_web" / "pc.html"
            elif screen == SCREEN_MOBILE:
                target_view = self.webview_mobile
                path = self.addon_dir / "ankimon_mobile_web" / "mobile.html"
            elif screen == SCREEN_HISTORY:
                target_view = self.webview_history
                path = self.addon_dir / "ankimon_mobile_web" / "history.html"
            elif screen == SCREEN_BACKUP:
                target_view = self.webview_backup
                path = (
                    self.addon_dir
                    / "ankimon_manager_web"
                    / "backup_manager"
                    / "backup_manager.html"
                )
            elif screen == SCREEN_UPDATE:
                target_view = self.webview_update
                path = (
                    self.addon_dir
                    / "ankimon_manager_web"
                    / "update_manager"
                    / "update_manager.html"
                )
            else:
                return

            self.stack.setCurrentWidget(target_view)

            if screen not in self.loaded_screens:
                self.loaded_screens.add(screen)
                target_view.setUrl(QUrl.fromLocalFile(path.as_posix()))
            elif screen == SCREEN_UPDATE:
                target_view.page().runJavaScript(
                    "if (window.refreshUpdateManager) window.refreshUpdateManager();"
                )
            else:
                self.push_screen_data()
            self._push_shell_toast()

        # Save Ankidex prefs before navigating away
        if self.current_screen == SCREEN_ANKIDEX and screen != SCREEN_ANKIDEX:
            self._save_ankidex_prefs(callback=do_load)
        else:
            do_load()

    def _on_screen_load_finished(self, ok, screen):
        if not ok:
            return
        self.ready_screens.add(screen)
        settings_obj = (
            self.shop_manager.settings_obj if self.shop_manager is not None else None
        )
        if settings_obj is not None and screen in SPRITE_VISIBILITY_SCREENS:
            self._apply_sprite_visibility(
                settings_obj.get("gui.show_sprites_across_ankimon", True),
                screens=(screen,),
            )
        if self.current_screen == screen:
            self.push_screen_data()
            if screen == SCREEN_BACKUP:
                self._push_backup_notice()
            self._push_shell_toast()

    def queue_shell_toast(self, message, is_error=False):
        if not message:
            return
        self._pending_shell_toast = (str(message), bool(is_error))

    def _push_shell_toast(self):
        pending = getattr(self, "_pending_shell_toast", None)
        if pending is None:
            return
        screen = getattr(self, "current_screen", None)
        if screen not in getattr(self, "ready_screens", set()):
            return
        self._pending_shell_toast = None
        message, is_error = pending
        self.show_shell_toast(message, is_error)

    def show_shell_toast(self, message, is_error=False):
        if not message:
            return
        msg = str(message)
        err = bool(is_error)
        screen = getattr(self, "current_screen", None)
        if screen is None or screen == SCREEN_SETTINGS:
            webview = getattr(self, "webview_settings", None)
            if not is_alive(webview):
                return
            webview.page().runJavaScript(
                "if (window.showSettingsToast) "
                f"window.showSettingsToast({json.dumps(msg)}, {json.dumps(err)});"
            )
            return
        if screen not in getattr(self, "ready_screens", set()):
            self._pending_shell_toast = (msg, err)
            return
        self._display_shell_toast(screen, msg, err)

    def _display_shell_toast(self, screen, message, is_error):
        view = getattr(self, "_views", {}).get(screen)
        if not is_alive(view):
            return
        script = f"""
            (() => {{
                const message = {json.dumps(message)};
                const isError = {json.dumps(bool(is_error))};
                if (!message || !document.body) return;
                let toast = document.getElementById('ankimon-shell-toast');
                if (!toast) {{
                    toast = document.createElement('div');
                    toast.id = 'ankimon-shell-toast';
                    toast.className = 'px-notch';
                    toast.setAttribute('role', 'status');
                    toast.style.cssText = [
                        'box-sizing: border-box',
                        'position: fixed',
                        'top: 10px',
                        'left: 50%',
                        'transform: translateX(-50%) translateY(20px)',
                        'z-index: 1000',
                        'max-width: 90vw',
                        'width: max-content',
                        'padding: 12px 22px',
                        'font-size: 0.88rem',
                        'font-weight: 600',
                        'letter-spacing: 0.3px',
                        'white-space: pre-line',
                        'pointer-events: none',
                        'opacity: 0',
                        'transition: opacity 0.25s ease, transform 0.25s ease',
                        '--step: 4px',
                        '--plate: var(--bg-card)',
                        'color: var(--text-bright)',
                        'background: var(--box)',
                    ].join(';');
                    document.body.appendChild(toast);
                }}
                toast.textContent = message;
                toast.style.setProperty(
                    '--line',
                    isError
                        ? 'var(--accent-red, var(--danger))'
                        : 'var(--accent-green, var(--hp))'
                );
                toast.style.opacity = '1';
                toast.style.transform = 'translateX(-50%) translateY(0)';
                clearTimeout(toast._timer);
                toast._timer = setTimeout(() => {{
                    toast.style.opacity = '0';
                    toast.style.transform = 'translateX(-50%) translateY(20px)';
                }}, 2800);
            }})();
        """
        view.page().runJavaScript(script)

    def show_backup_notice(self, message, is_error=False):
        self._pending_backup_notice = (str(message), bool(is_error))
        if self.current_screen == SCREEN_BACKUP and SCREEN_BACKUP in self.ready_screens:
            self._push_backup_notice()

    def _push_backup_notice(self):
        if self._pending_backup_notice is None:
            return
        message, is_error = self._pending_backup_notice
        self._pending_backup_notice = None
        self.webview_backup.page().runJavaScript(
            "if (window.showBackupNotice) "
            f"window.showBackupNotice({json.dumps(message)}, "
            f"{'true' if is_error else 'false'});"
        )

    def _apply_sprite_visibility(self, show_sprites, screens=None):
        """Hide raster sprite content without collapsing the surrounding UI.

        The setting applies only to the intended non-battle shell screens.
        ``visibility`` preserves every image element's allocated size; removing
        raster CSS backgrounds leaves their sized containers intact.
        """
        requested_screens = screens or SPRITE_VISIBILITY_SCREENS
        targets = tuple(
            screen
            for screen in requested_screens
            if screen in SPRITE_VISIBILITY_SCREENS
        )
        enabled = "true" if show_sprites else "false"
        script = f"""
            (() => {{
                const show = {enabled};
                document.body.classList.toggle('ankimon-sprites-hidden', !show);
                let style = document.getElementById('ankimon-sprite-visibility');
                if (!style) {{
                    style = document.createElement('style');
                    style.id = 'ankimon-sprite-visibility';
                    document.head.appendChild(style);
                }}
                document.querySelectorAll('*').forEach((element) => {{
                    const background = getComputedStyle(element).backgroundImage;
                    if (background.includes('.png') || background.includes('.gif')) {{
                        element.classList.add('ankimon-raster-background');
                    }}
                }});
                style.textContent = show ? '' : `
                    img[src*=".png"], img[src*=".gif"] {{ visibility: hidden !important; }}
                    [style*=".png"], [style*=".gif"] {{ background-image: none !important; }}
                    .ankimon-raster-background {{ background-image: none !important; }}
                    .update-manager-logo {{ display: none !important; }}
                    .pokeball-icon {{ visibility: hidden !important; }}
                `;
            }})()
        """
        for screen in targets:
            view = self._views.get(screen)
            if view is not None:
                view.page().runJavaScript(script)

    def push_screen_data(self):
        # A screen can only receive data once its first load has finished.
        # Pushing earlier is a no-op in JS and would wrongly consume one-shot
        # state like pending_view — the loadFinished handler re-pushes once
        # ready, so just skip here.
        if self.current_screen not in self.ready_screens:
            return
        # The persistent-singleton window can be reopened / switched back to after
        # the captured-Pokémon DB changed externally (a catch during reviews, a
        # release from the PC box). Drop the picker's roster cache on every screen
        # (re)entry so the next getPokemonChoices() rebuilds from fresh DB state.
        self._invalidate_pokemon_cache()
        if self.current_screen == SCREEN_ITEMS:
            data = self.get_inventory_data()
            # Apply a menu-requested View filter exactly once, atomically with
            # the render so it survives the async page load. Cleared after use
            # so subsequent pushes don't clobber the user's own filter choice.
            if self.pending_view is not None:
                data["initial_view"] = self.pending_view
                self.pending_view = None
            js = f"if (window.initializeItems) window.initializeItems({json.dumps(data)});"
            self.webview_items.page().runJavaScript(js)
        elif self.current_screen == SCREEN_ANKIDEX:
            data = self._get_ankidex_data()
            js = f"if (window.initializeAnkidex) window.initializeAnkidex({json.dumps(data)});"
            self.webview_ankidex.page().runJavaScript(js)
        elif self.current_screen == SCREEN_SETTINGS:
            data = {**self.get_settings_data(), "show": self._pending_setting}
            self._pending_setting = None
            js = f"if (window.initializeSettings) window.initializeSettings({json.dumps(data)});"
            self.webview_settings.page().runJavaScript(js)
        elif self.current_screen == SCREEN_PROFILE:
            data = self.get_profile_payload()
            js = f"if (window.initializeProfile) window.initializeProfile({json.dumps(data)});"
            self.webview_profile.page().runJavaScript(js)
        elif self.current_screen == SCREEN_TEAM:
            data = self.profile_data.get_team_data()
            js = (
                f"if (window.initializeTeam) window.initializeTeam({json.dumps(data)});"
            )
            self.webview_team.page().runJavaScript(js)
        elif self.current_screen == SCREEN_PC:
            # The page asks for the box and the Pokémon that it shows.
            self.pc_data.forget()
            data = {"show": self.pending_pc_pokemon}
            self.pending_pc_pokemon = None
            js = f"if (window.initializePc) window.initializePc({json.dumps(data)});"
            self.webview_pc.page().runJavaScript(js)
        elif self.current_screen == SCREEN_MOBILE:
            data = self._mobile_bridge.getMobileStatus()
            js = f"if (window.initializeMobile) window.initializeMobile({json.dumps(data)});"
            self.webview_mobile.page().runJavaScript(js)
        elif self.current_screen == SCREEN_BACKUP:
            self.webview_backup.page().runJavaScript(
                "if (window.refreshBackups) window.refreshBackups();"
            )
            self._push_backup_notice()
        elif self.current_screen == SCREEN_HISTORY:
            db = services.db
            data = db.get_mobile_history() if db is not None else []
            js = f"if (window.initializeHistory) window.initializeHistory({json.dumps(data)});"
            self.webview_history.page().runJavaScript(js)

    def get_profile_payload(self):
        """Profile data and what the menu asked for: card, sprite, gift or badges."""
        data = self.profile_data.get_profile_data()
        data["action"] = self._consume_profile_action()
        return data

    def _consume_profile_action(self):
        action = self._pending_profile_action
        self._pending_profile_action = None
        return action

    # ------------------------------------------------------------------
    # Live updates — keep the open screen current after a gameplay event
    # (catch, XP, cash, ...). Full pattern + how to add a new live screen:
    # ankimon_items_web/LIVE_UPDATES.md
    # ------------------------------------------------------------------
    def refresh_live_screen(self):
        """Refresh whichever screen is currently showing after a gameplay event,
        **iff** it supports live updates.

        Gameplay reaches this through ``singletons.notify_stats_changed()``, and
        ``getBulkResolveProgress`` calls it after a bulk mobile auto-resolve.

        Cheap and safe to call from anywhere on the GUI thread: a no-op unless
        the window is visible, the current screen is fully loaded, and that
        screen has a registered refresher. Several calls in the same event-loop
        turn coalesce into a single refresh (so e.g. a defeat that grants XP and
        a cash reward only triggers one re-render)."""
        # A gameplay event may have added/removed/evolved a captured Pokémon, so
        # the "Give Item"/"Evolve" picker's roster cache is now stale. Drop it up
        # front — before the visibility/screen early-returns — so the cache is
        # correct even when the event fires while the window is on a non-live
        # screen (e.g. Items) or hidden.
        self._invalidate_pokemon_cache()
        if not self.isVisible():
            return
        if self.current_screen not in self.ready_screens:
            return
        if self.current_screen not in self._live_refreshers:
            return
        if self._live_refresh_pending:
            return
        self._live_refresh_pending = True
        # Defer to the next event-loop turn: coalesces bursts and lets the
        # triggering gameplay logic finish (DB writes are already committed).
        QTimer.singleShot(0, self._run_live_refresh)

    def refresh_balls(self):
        """Keep the odds, the Throw button and the cash right while the Bag is open in a review.

        Runs after every card. It sends only these, the quantities and the Item Wishlist, which
        an item leaves at its goal: all the data would read each Pokémon in the collection."""
        if (
            self.current_screen != SCREEN_ITEMS
            or not self.isVisible()
            or SCREEN_ITEMS not in self.ready_screens
        ):
            return
        from ..functions.item_wishlist import goals

        owned = {row["item_name"]: row["quantity"] for row in services.db.get_all_items()}
        rest = {
            "throw": self.item_window.throw_state(),
            "cash": int(services.settings.get("trainer.cash") or 0),
            "item_wishlist": self._wishlist_setting_ids(),
            "wishlist_goals": goals(),
        }
        self.webview_items.page().runJavaScript(
            f"if (window.refreshBalls) window.refreshBalls({json.dumps(owned)}, {json.dumps(rest)});"
        )

    def show_waiting_updates(self):
        """Mark the updates in update_notice on every page, as each stays loaded."""
        script = (
            "if (window.updateNavSwitcherUpdates) "
            f"window.updateNavSwitcherUpdates({json.dumps(update_notice.sentence())});"
        )
        for index in range(self.stack.count()):
            self.stack.widget(index).page().runJavaScript(script)
        self.update_bridge.show_waiting_updates()

    def _run_live_refresh(self):
        self._live_refresh_pending = False
        # Re-check — state may have changed before this deferred call ran.
        # isVisible() raises RuntimeError if the dialog's C++ object was deleted
        # (window closed) between scheduling this timer and it firing.
        try:
            if not self.isVisible() or self.current_screen not in self.ready_screens:
                return
        except RuntimeError:
            return

        # Update the navigation switcher notification dot in the active web view
        active_view = self.stack.currentWidget()
        if active_view:
            try:
                db = services.db
                count = db.get_pending_mobile_count() if db is not None else 0
                active_view.page().runJavaScript(
                    f"if (window.updateNavSwitcherUnresolvedCount) window.updateNavSwitcherUnresolvedCount({count});"
                )
            except Exception:
                pass

        refresher = self._live_refreshers.get(self.current_screen)
        if refresher is None:
            return
        try:
            refresher()
        except Exception as e:
            logger = services.logger
            if logger:
                logger.log(
                    "error",
                    f"[Ankimon] live refresh failed ({self.current_screen}): {e}",
                )

    def show_painted_sprites(self):
        """Have the Team and PC pages load animations that were just painted."""
        if SCREEN_TEAM in self.ready_screens:
            self.webview_team.page().runJavaScript(
                "if (window.refreshTeamSprites) window.refreshTeamSprites();"
            )
        if SCREEN_PC in self.ready_screens:
            self.webview_pc.page().runJavaScript(
                "if (window.refreshPcSprites) window.refreshPcSprites();"
            )

    def _push_profile_live(self):
        """Push a full Profile refresh (cash, caught, Pokédex, shinies, highest,
        XP bar, team levels, recently caught). New catches animate into Recently
        Caught; the JS diffs the list so stat-only changes don't re-render it."""
        data = self.profile_data.get_profile_data()
        js = (
            "if (window.liveRefreshProfile) "
            f"window.liveRefreshProfile({json.dumps(data)});"
        )
        self.webview_profile.page().runJavaScript(js)

    def _push_pc_live(self):
        """Have the PC ask again for what it shows, such as after a catch."""
        self.pc_data.recheck()
        if self.pending_pc_pokemon is not None:
            # Only this. A refresh right after it would open the old box again.
            self.push_screen_data()
            return
        self.webview_pc.page().runJavaScript(
            "if (window.liveRefreshPc) window.liveRefreshPc();"
        )

    def _push_mobile_live(self):
        """Push a full Mobile reviews refresh when stats or pending reviews change."""
        data = self._mobile_bridge.getMobileStatus()
        js = (
            "if (window.liveRefreshMobile) "
            f"window.liveRefreshMobile({json.dumps(data)});"
        )
        self.webview_mobile.page().runJavaScript(js)

    def _push_history_live(self):
        """Push a history refresh when a mobile review outcome is committed."""
        db = services.db
        history_data = db.get_mobile_history() if db is not None else []
        js = (
            "if (window.liveRefreshHistory) "
            f"window.liveRefreshHistory({json.dumps(history_data)});"
        )
        self.webview_history.page().runJavaScript(js)

    def _get_ankidex_data(self):
        # Reuse the existing Ankidex singleton's data getter — keeps the
        # dex query logic in one place.
        from ..singletons import get_ankidex_window

        ankidex = get_ankidex_window()
        return ankidex.get_ankidex_data()

    def _save_ankidex_prefs(self, callback=None):
        def on_state_ready(state):
            if state and isinstance(state, dict):
                for key, val in state.items():
                    services.settings.set(f"ankidex.{key}", val)
            if callback:
                callback()

        self.webview_ankidex.page().runJavaScript(
            "if (window.getAnkidexState) window.getAnkidexState();",
            on_state_ready,
        )

    def show(self):
        if self.isMinimized():
            self.showNormal()
        else:
            super().show()
        self.raise_()
        self.activateWindow()

    def _restore_geometry(self):
        try:
            geo = mw.pm.profile.get("ankimon.items_web_window.geometry")
            if geo:
                self.restoreGeometry(QByteArray(base64.b64decode(geo)))
        except Exception:
            pass

    def _save_geometry(self):
        try:
            if not self.isMinimized():
                mw.pm.profile["ankimon.items_web_window.geometry"] = base64.b64encode(
                    bytes(self.saveGeometry())
                ).decode()
        except Exception:
            pass

    def _retire_backup_confirmation(self):
        self.webview_backup.page().runJavaScript(
            "if (window.retireBackupConfirmation) window.retireBackupConfirmation();"
        )

    def _close_profile_pop_ups(self):
        """Close the sprite chooser and the gift. That stays while the server answers."""
        # The first getProfile() may still be waiting for the page to load.
        if self._pending_profile_action in ("sprite", "gift"):
            self._pending_profile_action = None
        # Running JS on an unused page starts a Chromium renderer.
        if SCREEN_PROFILE not in self.loaded_screens:
            return
        view = getattr(self, "webview_profile", None)
        page = view.page() if view is not None else None
        if page is not None:
            page.runJavaScript(
                "window.closeChooser && window.closeChooser();"
                "window.closeGift && window.closeGift();"
            )

    def closeEvent(self, event):
        self.update_bridge.forget_prompt()  # Before the close can be put off
        if self.update_bridge.defer_close_for_sprite_update():
            event.ignore()
            return
        self._retire_backup_confirmation()
        self._close_profile_pop_ups()
        if self.current_screen == SCREEN_ANKIDEX:
            self._save_ankidex_prefs()
        self._save_geometry()
        super().closeEvent(event)

    def hideEvent(self, event):
        if not event.spontaneous():  # Minimized is still open.
            self.update_bridge.forget_prompt()
        self._retire_backup_confirmation()
        if not event.spontaneous():
            self._close_profile_pop_ups()
        self._save_geometry()
        super().hideEvent(event)

    def showEvent(self, event):
        # The window outlives a profile or save switch, which can change the theme.
        self.apply_theme()
        # Reopening makes a new native window, even when the theme is the same.
        self._paint_title_bar()
        # The first show is fed by the open path (which pushes once the page
        # is ready), so skip the redundant push here — that double render
        # during load is what caused the flash. On later re-shows, refresh in
        # case buy/use changed data while the window was hidden.
        if self._shown_once:
            if self.current_screen == SCREEN_UPDATE:
                self.webview_update.page().runJavaScript(
                    "if (window.refreshUpdateManager) window.refreshUpdateManager();"
                )
            else:
                self.push_screen_data()
            self._push_shell_toast()
        else:
            self._shown_once = True
        super().showEvent(event)

    # Back-compat alias for the bridge methods that still call update_ui_data.
    def update_ui_data(self):
        self.push_screen_data()

    def handle_pokemon_search(self, query: str):
        """Search the Pokédex by name substring. Returns {results: [{id, name}]}."""
        from ..functions.pokedex_functions import _load_pokedex_cache, format_lore_name
        from ..functions import encounter_data

        query = (query or "").strip().lower()
        if len(query) < 2:
            return {"results": []}
        pokedex = _load_pokedex_cache()
        results = []
        for internal_name, data in pokedex.items():
            # Exclude alternate sub-forms of plate/drive/memory switching species to avoid redundancy
            if internal_name.startswith("arceus") and internal_name != "arceus":
                continue
            if internal_name.startswith("silvally") and internal_name != "silvally":
                continue
            if internal_name.startswith("genesect") and internal_name != "genesect":
                continue

            name = data.get("name", internal_name)
            pretty_name = format_lore_name(name)
            if query in name.lower() or query in pretty_name.lower():
                pid = data.get("actual_id") or data.get("species_id")
                if pid and int(pid) > 0:
                    pid_val = int(pid)
                    if pid_val not in encounter_data.UNAVAILABLE:
                        results.append(
                            {
                                "id": pid_val,
                                "name": _local_pokemon_name(pid_val, pretty_name),
                            }
                        )
            if len(results) >= 20:
                break
        results.sort(key=lambda r: r["name"].lower())
        return {"results": results}

    def handle_get_caught_pokemon(self):
        """Get the list of caught/collected Pokémon for the quick-add panel."""
        from ..utils import load_collected_pokemon_ids
        from ..functions.pokedex_functions import (
            _load_pokedex_cache,
            search_pokedex_by_id,
            get_pretty_name_for_id,
        )

        caught_ids = load_collected_pokemon_ids()
        results = []
        pokedex = _load_pokedex_cache()

        for pid in sorted(list(caught_ids)):
            internal_name = search_pokedex_by_id(pid)
            if internal_name and internal_name != "Pokémon not found":
                pretty_name = get_pretty_name_for_id(pid)
                results.append(
                    {
                        "id": int(pid),
                        "name": _local_pokemon_name(int(pid), pretty_name),
                    }
                )
        # Sort by name alphabetically
        results.sort(key=lambda r: r["name"].lower())
        return {"results": results}

    def handle_wishlist_items(self):
        """Every item the Item Wishlist can hold, for its picker's first view.

        The whole pool, not just the bag: bundled sprites, the downloaded
        ones, the shop's stock and its TMs, in the pool's order.
        """
        from ..functions.item_wishlist import describe, item_pool

        return {"results": [describe(item) for item in item_pool()]}

    def handle_wishlist_item_search(self, query):
        """Wishlist items whose name or identifier contains `query`, by name.

        Names come from cached tables, so only the 20 shown items look for
        their picture on disk.
        """
        from ..functions.item_wishlist import describe, display_name, item_pool

        query = (query or "").strip().lower()
        if len(query) < 2:
            return {"results": []}
        named = sorted(
            ((display_name(item), item) for item in item_pool()),
            key=lambda pair: pair[0].lower(),
        )
        return {
            "results": [
                describe(item)
                for name, item in named
                if query in item or query in name.lower()
            ][:20]
        }

    def get_inventory_data(self):
        sm = self.shop_manager
        if sm is None:
            # Reload-safe: shop_manager can be unset during early boot / a
            # profile swap. Serve an empty-but-valid payload (same keys the
            # normal return builds) so shop.js still renders.
            return {
                "cash": 0,
                "reroll_cost": 0,
                "skip_reroll_confirm": False,
                "items": [],
                "item_wishlist": [],
                "wishlist_goals": {},
            }

        # Use one day for the entire inventory, even across a rollover.
        today = study_day_key()
        raw_items = sm.get_daily_items(today) or []
        raw_tms = sm.get_daily_tms(today) or []
        sm.todays_daily_items = raw_items
        sm.todays_daily_tms = raw_tms

        left = sm.stock_left(today)
        shop_index = {}
        for entry in [*({"name": name} for name in left), *raw_items]:
            # Stock cached before the restriction can still contain gems.
            if is_unavailable_berry_or_gem(entry["name"]):
                continue
            shop_index[entry["name"]] = {
                "price": int(self._lookup_price(entry["name"]) or 0),
                "is_tm": False,
                "item_type": entry.get("item_type"),
            }
        for entry in raw_tms:
            shop_index[entry["name"]] = {
                "price": int(sm.tm_price or 0),
                "is_tm": True,
                "item_type": entry.get("item_type") or "TM",
            }

        # Player's bag (every owned item)
        owned_rows = []
        try:
            owned_rows = services.db.get_all_items() or []
        except Exception:
            owned_rows = []

        # Find all equipped items from Pokemon
        equipped_by_map = {}
        try:
            all_pokemons = services.db.get_all_pokemon() or []
            for pkm in all_pokemons:
                held = pkm.get("held_item")
                if held:
                    if held not in equipped_by_map:
                        equipped_by_map[held] = []
                    equipped_by_map[held].append(
                        {
                            "name": _holder_name(pkm),
                            "individual_id": pkm.get("individual_id"),
                            "shiny": bool(pkm.get("shiny")),
                            "gift": bool(pkm.get("gift_id")),
                        }
                    )
        except Exception as e:
            logger = services.logger
            if logger:
                logger.log(
                    "error",
                    f"[Ankimon] get_all_pokemon failed in _get_mart_and_bag_data: {e}",
                )

        owned_index = {}
        for row in owned_rows:
            name = row.get("item_name") or row.get("name")
            qty = int(row.get("quantity") or 0)
            if not name or qty <= 0:
                continue
            owned_index[name] = {
                "quantity": qty,
                "category_id": row.get("category_id"),
            }

        all_names = sorted(
            set(shop_index.keys())
            | set(owned_index.keys())
            | set(equipped_by_map.keys())
        )

        items = []
        for name in all_names:
            shop_entry = shop_index.get(name)
            owned_entry = owned_index.get(name)
            is_tm = bool(
                (shop_entry or {}).get("is_tm")
                or (owned_entry or {}).get("category_id") == 37
            )
            items.append(
                self._serialize_item(
                    name=name,
                    is_tm=is_tm,
                    in_shop=bool(shop_entry),
                    shop_price=(shop_entry or {}).get("price"),
                    item_type=(shop_entry or {}).get("item_type"),
                    owned_quantity=(owned_entry or {}).get("quantity", 0),
                    equipped_instances=equipped_by_map.get(name, []),
                )
            )
            if name in left:
                items[-1]["left"] = left[name]

        # The Item Wishlist: what is on it, and which of these items it takes.
        from ..functions.item_selling import sell_price
        from ..functions.item_wishlist import goals, item_pool as _wishlist_pool

        saved_wishlist = self._wishlist_setting_ids()
        wishlist_pool = set(_wishlist_pool())
        for entry in items:
            entry["sell_price"] = sell_price(entry["name"])
            entry["wishable"] = (
                entry["name"] in wishlist_pool or entry["name"] in saved_wishlist
            )
            # The player can only have one of the others.
            entry["takes_goal"] = (
                not entry["is_tm"] and entry["name"].lower() not in ONE_TIME_ITEMS
            )

        return {
            "cash": int(sm.get_callback("trainer.cash") or 0),
            "reroll_cost": int(sm.daily_items_reroll_cost or 0),
            "skip_reroll_confirm": self._get_skip_reroll_today(today),
            "items": items,
            "throw": self.item_window.throw_state() if self.item_window else None,
            "every_day": list(left),
            "item_wishlist": saved_wishlist,
            "wishlist_goals": goals(),
            # pokemon_choices intentionally NOT included — for players with
            # 10k+ captures the payload is multiple MB. JS lazy-fetches via
            # bridge.getPokemonChoices() on first picker open + caches.
        }

    def _get_skip_reroll_today(self, today=None):
        # Stored as {"date": "YYYY-MM-DD", "skip": bool}. Treated as False
        # whenever the date doesn't match today, which gives the "reset every
        # day" behavior without needing a separate cleanup pass.
        try:
            data = services.db.get_user_data("shop_skip_reroll_confirm")
        except Exception:
            return False
        if not isinstance(data, dict):
            return False
        if data.get("date") != (today or study_day_key()):
            return False
        return bool(data.get("skip"))

    def handle_set_skip_reroll_confirm(self, skip):
        try:
            services.db.set_user_data(
                "shop_skip_reroll_confirm",
                {"date": study_day_key(), "skip": bool(skip)},
            )
        except Exception as e:
            return {"ok": False, "message": str(e)}
        return {"ok": True}

    def _serialize_item(
        self,
        name,
        is_tm,
        in_shop,
        shop_price,
        item_type,
        owned_quantity,
        equipped_instances=None,
    ):
        from ..localized_text import (
            current_lang_code as _lang_code,
            item_name as _item_name,
            item_description as _item_desc,
            move_description as _move_desc,
            type_name as _type_name,
        )
        from ..move_names import format_move_name

        if is_tm:
            ui_name = format_move_name(name)
        else:
            ui_name = _item_name(name, name.replace("-", " ").title())
        entry = {
            "name": name,
            "ui_name": ui_name,
            "is_tm": is_tm,
            "in_shop": in_shop,
            "price": int(shop_price) if shop_price is not None else None,
            "owned_quantity": int(owned_quantity or 0),
            "item_type": item_type,
            "category": self._categorize(name, is_tm),
            "equipped_instances": equipped_instances or [],
        }

        if is_tm:
            move = find_details_move(name) or {}
            move_type = move.get("type") or "Normal"
            entry["image_url"] = QUrl.fromLocalFile(
                str(get_item_sprite_path(f"Bag_TM_{move_type.lower()}_SV_Sprite"))
            ).toString()
            short_desc = _move_desc(name, move.get("shortDesc") or "")
            entry["description"] = short_desc or f"Teaches a Pokémon {ui_name}."
            entry["move_type"] = move_type
            entry["move_type_label"] = _type_name(move_type, move_type)
            entry["move_power"] = self._coerce_int(move.get("basePower"))
            accuracy = move.get("accuracy")
            entry["move_accuracy"] = (
                "—" if accuracy is True else self._coerce_int(accuracy)
            )
            entry["move_pp"] = self._coerce_int(move.get("pp"))
            entry["move_damage_class"] = (move.get("category") or "").title() or None
        else:
            entry["image_url"] = QUrl.fromLocalFile(
                str(get_item_sprite_path(name))
            ).toString()
            if is_unavailable_consumable(name):
                entry["use_disabled"] = True
                entry["unavailable_label"] = services.translator.translate(
                    "battle_item_unavailable"
                )
                entry["description"] = services.translator.translate(
                    "item_effect_unavailable"
                )
                return entry
            entry["description"] = _item_desc(
                name,
                self._lookup_description(name.lower()) or f"A useful item: {ui_name}",
            )
            # The flavor text quotes the classic flat amount; healing items
            # scale with max HP here. The summary is in English, so other
            # languages keep the flavor text too.
            heal_summary = heal_item_summary(name.lower())
            cure_summary = status_cure_summary(name)  # In every language
            if cure_summary:
                entry["description"] = cure_summary
            elif heal_summary and _lang_code() == "en":
                entry["description"] = heal_summary
            elif heal_summary:
                entry["description"] = f"{entry['description']} {heal_summary}".strip()

        return entry

    def _categorize(self, name, is_tm):
        """Bucket items into the same groups the legacy bag exposed."""
        from ..functions import encounter_data, rotom

        if is_tm:
            return "tm"
        # Only fold the lookup. The serialized name identifies the SQLite row.
        name = name.lower()
        bag = self.item_window
        if bag is not None:
            if item_key(name) in getattr(bag, "hp_heal_items", {}) or cures_status(
                name
            ):
                return "heal"
            if name in encounter_data.FOSSIL_HALVES or name in getattr(bag, "fossil_pokemon", {}):
                return "fossil"
            if name == rotom.CATALOG:
                return "form"
            # The same order as dispatch_use.
            if name in getattr(bag, "escape_items", {}):
                return "escape"
            if name in getattr(bag, "poke_balls", {}):
                return "pokeball"
            if name in getattr(bag, "evolution_items", set()):
                return "evolution"
            if name in getattr(bag, "ev_items", set()):
                return "ev"
        return "other"

    @staticmethod
    def _items_csv_row(name):
        """The items.csv row for an item, or None.

        Item names come from sprite filenames, two of which are capitalized
        (Black-Augurite, Peat-Block), so the lookup folds the name exactly as
        utils.get_item_price does. A raw match here would sell them for 0.
        """
        folded = normalize_item_identifier(name)
        return load_items_cost_index().get(folded) if folded else None

    def _lookup_price(self, name):
        row = self._items_csv_row(name)
        return (self._coerce_int(row.get("cost")) or 0) if row else 0

    def _lookup_description(self, name):
        row = self._items_csv_row(name)
        if not row:
            return None
        try:
            settings = self.shop_manager.settings_obj
            lang = (
                int(settings.get("misc.language") or 9) if settings is not None else 9
            )
        except (TypeError, ValueError, AttributeError):
            lang = 9
        if lang == 14:  # es_latam → fall back to es per legacy behaviour
            lang = 7
        return self._descriptions.get((self._coerce_int(row.get("id")), lang))

    @property
    def _descriptions(self):
        """{(item_id, language_id): flavor_text} — item_flavor_text.csv loaded once."""
        cached = getattr(self, "_descriptions_cache", None)
        if cached is not None:
            return cached
        index = {}
        try:
            with open(csv_file_descriptions, mode="r", encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    try:
                        key = (int(row["item_id"]), int(row["language_id"]))
                    except (KeyError, ValueError):
                        continue
                    # Rows go from the oldest game to the newest. Keep the newest
                    # text: the oldest writes names in capitals, such as POKéMON.
                    index[key] = row.get("flavor_text")
        except OSError:
            pass
        self._descriptions_cache = index
        return index

    @staticmethod
    def _coerce_int(value):
        try:
            if value in (None, "", "—"):
                return None
            if isinstance(value, bool):
                return None
            return int(value)
        except (TypeError, ValueError):
            return None

    # ------------------------------------------------------------------
    # Actions (JS → Python)
    # ------------------------------------------------------------------
    def handle_buy(self, item_name, is_tm):
        item = self._find_serialized(item_name)
        if not item or not item.get("in_shop"):
            return {"ok": False, "message": "Item is not in today's stock."}

        ui_name = item["ui_name"]
        price = int(item.get("price") or 0)
        cash = int(self.shop_manager.get_callback("trainer.cash") or 0)

        if (is_tm or item_name.lower() in ONE_TIME_ITEMS) and item.get(
            "owned_quantity", 0
        ) > 0:
            return {"ok": False, "message": f"{ui_name} is already owned."}
        if item.get("left") == 0:
            return {"ok": False, "message": f"{ui_name} is sold out until tomorrow."}
        if cash < price:
            return {"ok": False, "message": "Not enough money."}

        from ..functions.item_wishlist import goals, is_wished

        goal = goals().get(item_name)
        try:
            if "left" in item:
                self.shop_manager.count_purchase(item_name)
            self.shop_manager.set_callback("trainer.cash", int(cash - price))
            give_item(item_name, item.get("item_type") if is_tm else None)
        except Exception as e:
            self.shop_manager.set_callback("trainer.cash", cash)
            return {"ok": False, "message": f"Purchase failed: {e}"}

        message = f"Bought {ui_name} for {price:,}¥"
        if goal and is_wished(item_name):
            message += f", you have {item.get('owned_quantity', 0) + 1} now out of {goal}"
        elif goal:
            message += ", you have reached your goal"
        return {"ok": True, "message": message}

    def handle_reroll(self):
        sm = self.shop_manager
        cost = int(sm.daily_items_reroll_cost or 0)
        cash = int(sm.get_callback("trainer.cash") or 0)
        if cash < cost:
            return {"ok": False, "message": "Not enough money to reroll."}

        # Compute new stock + write to DB first; only deduct cash once the
        # write succeeds. Otherwise a DB failure could swallow the reroll
        # cost with nothing to show for it.
        random.seed()
        new_items = sm.pick_items(random)
        # Clamp the sample size — random.sample raises if asked for more entries
        # than the pool contains, which would crash the bridge call.
        tm_pool = sm.get_tm_pool()
        num_tms = min(sm.number_of_daily_items, len(tm_pool))
        new_tms = random.sample(tm_pool, num_tms)

        today = study_day_key()
        try:
            services.db.set_user_data(
                "todays_shop",
                {
                    "items": new_items,
                    "technical_machines": new_tms,
                    "date": today,
                    # Or a reroll would refill what is sold out.
                    "bought": sm.bought_today(today),
                },
            )
            sm.todays_daily_items = new_items
            sm.todays_daily_tms = new_tms
            sm.set_callback("trainer.cash", int(cash - cost))
        except Exception as e:
            return {"ok": False, "message": f"Reroll failed: {e}"}

        return {"ok": True, "message": f"Rerolled stock for {cost:,}¥"}

    def _wishlist_setting_ids(self):
        """The Item Wishlist's identifiers, from the shell's settings service."""
        from ..functions.item_wishlist import SETTING_KEY

        settings_obj = (
            self.shop_manager.settings_obj if self.shop_manager is not None else None
        )
        if settings_obj is None:
            return []
        saved = settings_obj.get(SETTING_KEY, [])
        if not isinstance(saved, list):
            return []
        return [item for item in saved if isinstance(item, str)]

    def handle_toggle_wishlist(self, item_name):
        """Put ``item_name`` on the Item Wishlist, or take it off.

        The Items screen and the wishlist name an item alike, capitals
        included ("Black-Augurite"). An item the wishlist cannot hold is
        refused. Returns ``{"ok": True, "on": <membership after the toggle>}``
        so the page can paint the button's next state.
        """
        from ..functions.item_wishlist import SETTING_KEY, clean_wishlist, forget_old_goals

        settings_obj = (
            self.shop_manager.settings_obj if self.shop_manager is not None else None
        )
        if settings_obj is None:
            return {"ok": False, "message": "Settings service is uninitialized."}
        name = str(item_name or "")
        if not name:
            return {"ok": False, "message": "No item selected."}
        saved = self._wishlist_setting_ids()
        on = name in saved
        updated = clean_wishlist(
            [item for item in saved if item != name] + ([name] if not on else []),
            saved=saved,
        )
        if updated != saved:
            settings_obj.set(SETTING_KEY, updated)
            forget_old_goals()
        return {"ok": True, "on": name in updated}

    def handle_wishlist_goal(self, item_name, goal):
        """Save how many of a wished item the player wants. 0 is no goal."""
        from ..functions.item_wishlist import MAX_GOAL, is_wished, owned_count, set_goal

        if not is_wished(item_name):
            return {"ok": False, "message": "Add it to your wishlist first."}
        goal = max(0, min(int(goal), MAX_GOAL))
        owned = owned_count(item_name)
        if goal and goal <= owned:
            return {"ok": False, "message": f"You already have {owned}. Pick a higher goal."}
        set_goal(item_name, goal)
        return {"ok": True}

    def handle_use(self, item_name):
        item = self._find_serialized(item_name)
        if not item:
            return {"ok": False, "message": "Item not found in your bag."}
        if (item.get("owned_quantity") or 0) <= 0:
            return {"ok": False, "message": "You don't own that item."}
        if item_name.lower() == "shiny-charm":
            return {
                "ok": False,
                "message": "The Shiny Charm works automatically in your bag.",
            }
        if self.item_window is None:
            return {"ok": False, "message": "Item bag service unavailable."}
        item_type = item.get("item_type") or ("TM" if item.get("is_tm") else None)
        result = self.item_window.dispatch_use(item_name, item_type)
        # Fossils, balls and healing main can change team data (new entry / hp).
        if item.get("category") in ("fossil", "heal", "pokeball"):
            self._invalidate_pokemon_cache()
        return result

    def _invalidate_pokemon_cache(self):
        self._pokemon_choices_cache = None
        self.bridge.invalidate_choices()
        # The Team screen's roster picker keeps its own snapshot (ProfileData.
        # _roster_cache); a catch / release / evolution that stales the Items
        # picker stales that one too, so drop both on the same events.
        pd = getattr(self, "profile_data", None)
        if pd is not None:
            pd._roster_cache = None

    def get_pokemon_choices(self, item_name=None):
        """Return the player's Pokémon team for the in-shell picker.

        Enhancements:
        - Calculates CP for each Pokémon.
        - Provides base species ID ('b') for sprite fallbacks.
        - Keeps localized species ('n'), custom nickname ('nk'), and optional
          internal species search alias ('a') separate.
        - Checks evolution eligibility ('e') if an evolution item is used.
        - Sorts by eligibility (top), then active status, then level, then name.
        - Utilizes an instance cache for base results to maintain O(1) speed
          for repeated opens with non-evolution items.
        """
        # Determine if we need specific eligibility data
        is_evo_item = is_form_item = False
        if item_name:
            # We assume non-TM here; if it was a TM, useItemOnPokemon wouldn't be called.
            category = self._categorize(item_name, False)
            is_evo_item = category == "evolution"
            is_form_item = category == "form"
        is_picky = is_evo_item or is_form_item

        cached = getattr(self, "_pokemon_choices_cache", None)
        # If not an evolution item, we can safely return the base cache (if it exists).
        # This keeps the "Give Item" picker snappy even with 10k+ Pokémon.
        if not is_picky and cached is not None:
            return cached

        try:
            pokemons = services.db.get_all_pokemon() or []
        except Exception as e:
            logger = services.logger
            if logger:
                logger.log(
                    "error",
                    f"[Ankimon] get_pokemon_choices: get_all_pokemon failed: {e}",
                )
            return {"choices": []}

        # Active Pokémon's individual_id (so we can flag it in the UI).
        main_individual_id = None
        bag = self.item_window
        if bag is not None and getattr(bag, "main_pokemon", None):
            main_individual_id = getattr(bag.main_pokemon, "individual_id", None)

        pokedex_data = _load_pokedex_cache()
        from ..functions import rotom
        from ..functions.pokedex_functions import (
            add_form_to_name,
            get_pretty_name_for_name,
            resolve_display_name,
            search_pokedex_by_id,
        )

        lang = 9
        if services.settings:
            try:
                lang = int(services.settings.get("misc.language", 9))
            except (TypeError, ValueError):
                lang = 9

        choices = []
        for data in pokemons:
            try:
                if not isinstance(data, dict):
                    continue
                individual_id = data.get("individual_id")
                pokedex_id = data.get("id")
                name = data.get("name")
                if not individual_id or not name:
                    continue

                nickname = (data.get("nickname") or "").strip()
                held_item = data.get("held_item") or ""
                level = data.get("level")
                shiny = bool(data.get("shiny"))
                is_main = bool(
                    main_individual_id and individual_id == main_individual_id
                )

                # Resolve internal name using the optimized pokedex index
                internal_name = search_pokedex_by_id(pokedex_id)
                p_details = pokedex_data.get(internal_name)

                # Sprite fallback: get base species_id
                base_id = pokedex_id
                if p_details:
                    base_id = p_details.get("species_id") or pokedex_id

                # Keep species searchable even when a Pokémon is nicknamed.
                # The shared resolver also ignores autogenerated English
                # nicknames, so they cannot replace a localized species name.
                try:
                    species_name = resolve_display_name(int(pokedex_id), name, "", lang)
                    display_name = resolve_display_name(
                        int(pokedex_id), name, nickname, lang
                    )
                except (TypeError, ValueError):
                    species_name = name
                    display_name = nickname or name

                entry = {
                    "id": individual_id,
                    "p": pokedex_id or 0,
                    "b": base_id or 0,
                    "n": add_form_to_name(species_name, pokedex_id),
                    "l": int(level) if level is not None else None,
                    "cp": calculate_cp_from_dict(data),
                }
                if shiny:
                    entry["s"] = 1
                if data.get("gift_id"):
                    entry["g"] = 1
                if is_main:
                    entry["m"] = 1
                if held_item:
                    entry["h"] = held_item
                if display_name not in (species_name, entry["n"]):
                    entry["nk"] = display_name
                # Keep both internal and formatted English names searchable
                # without displaying autogenerated nicknames as custom names.
                # A single alias string preserves the compact picker payload.
                aliases = []
                seen_names = {species_name.casefold()}
                for alias in (name, get_pretty_name_for_name(name)):
                    if alias.casefold() not in seen_names:
                        aliases.append(alias)
                        seen_names.add(alias.casefold())
                if aliases:
                    entry["a"] = " ".join(aliases)

                if is_form_item and pokedex_id in rotom.DEVICES:
                    entry["e"] = 1

                # Evolution eligibility (Optimized inline to avoid file I/O)
                if is_evo_item and item_name and p_details:
                    # Gender gate, through the SAME helper check_evolution_by_item
                    # uses: Gallade needs a male Kirlia, Froslass a female
                    # Snorunt. Without it this picker flags a Pokemon that
                    # Check_Evo_Item then refuses — and shop.js filters the list
                    # to e === 1, so the player is offered the one candidate the
                    # actual use will turn down. Sharing the helper is what keeps
                    # the two verdicts from drifting; the CSV lookup behind it is
                    # lru_cached, so the picker stays free of per-row file I/O.
                    pokemon_gender = data.get("gender")
                    evo_list = p_details.get("evos")
                    if evo_list:
                        for target_evo_name in evo_list:
                            target_data = evolution_target(pokedex_data, target_evo_name)

                            if target_data and target_data.get("evoType") in (
                                "useItem",
                                "trade",
                            ):
                                if not evolution_gender_allows(
                                    target_data, pokemon_gender, _ITEM_EVO_TRIGGERS
                                ):
                                    continue

                                if not evolution_time_allows(target_data):
                                    continue

                                # "trade" belongs here alongside "useItem": Ankimon has no
                                # trading, so the trade-with-held-item species (Rhydon ->
                                # Rhyperior via Protector, Onix -> Steelix via Metal Coat,
                                # Seadra -> Kingdra via Dragon Scale, ...) are evolved by
                                # applying the item directly. Omitting it hid every one of
                                # them from this picker, which shop.js filters to e === 1.
                                #
                                if evolution_item_matches(target_data, item_name):
                                    # Region ranks targets in check_evolution_by_item.
                                    # It never disqualifies the source Pokémon, even
                                    # for a target tagged Hisui like Kleavor (#1005).
                                    entry["e"] = 1
                                    break

                choices.append(entry)
            except Exception as e:
                logger = services.logger
                if logger:
                    logger.log(
                        "error",
                        f"[Ankimon] get_pokemon_choices: skipping malformed record: {e}",
                    )
                continue

        # Eligible first, then active first, then level (high → low), then alphabetical.
        choices.sort(
            key=lambda c: (
                not c.get("e"),
                not c.get("m"),
                -(c.get("l") or 0),
                (c.get("nk") or c.get("n") or "").lower(),
            )
        )
        result = {"choices": choices}
        # Update the base cache if this was a non-evolution run.
        if not is_picky:
            self._pokemon_choices_cache = result
        return result

    def handle_use_with_target(self, item_name, individual_id):
        """Apply an item to a specific Pokémon (chosen via the in-shell
        picker). Bypasses dispatch_use's QInputDialog branches by calling
        the underlying item_window helpers directly with the id."""
        item = self._find_serialized(item_name)
        if not item:
            return {"ok": False, "message": "Item not found in your bag."}
        if (item.get("owned_quantity") or 0) <= 0:
            return {"ok": False, "message": "You don't own that item."}
        if item.get("use_disabled"):
            return {"ok": False, "message": "This item isn't usable yet."}
        if item_name.lower() == "shiny-charm":
            return {
                "ok": False,
                "message": "The Shiny Charm works automatically in your bag.",
            }
        if self.item_window is None:
            return {"ok": False, "message": "Item bag service unavailable."}
        if not individual_id:
            return {"ok": False, "message": "No Pokémon selected."}

        bag = self.item_window
        # Either branch below mutates the team (held-item or evolution),
        # so invalidate up front regardless of which path runs.
        self._invalidate_pokemon_cache()
        try:
            if item.get("category") == "form":
                return bag.change_rotom(individual_id)
            if item.get("category") == "evolution":
                # Check_Evo_Item needs the pre-evo's pokedex id to match
                # against the evolution table. Pull it from the proven
                # get_pokemon() API.
                pokemon_data = None
                try:
                    pokemon_data = services.db.get_pokemon(individual_id)
                except Exception as e:
                    logger = services.logger
                    if logger:
                        logger.log(
                            "error",
                            f"[Ankimon] get_pokemon({individual_id}) failed: {e}",
                        )
                pokedex_id = (pokemon_data or {}).get("id")
                if not pokedex_id:
                    return {"ok": False, "message": "Could not look up that Pokémon."}
                # Hand the record over rather than let Check_Evo_Item re-read it
                # for the gender gate: one query, and the id and the gender are
                # guaranteed to come from the same snapshot.
                bag.Check_Evo_Item(
                    individual_id, pokedex_id, item_name, pokemon_data=pokemon_data
                )
                return {"ok": True, "message": ""}

            # Held items (and anything else routed through the give-item
            # flow) — the legacy method already surfaces success/error via
            # log_and_showinfo, so we just return an empty message.
            bag._give_held_item_by_id(individual_id, item_name)
            return {"ok": True, "message": ""}
        except Exception as e:
            return {"ok": False, "message": f"Use failed: {e}"}

    def handle_unequip_item(self, individual_id, item_name):
        """Unequip a held item from a specific Pokémon and return it to the bag."""
        if not individual_id:
            return {"ok": False, "message": "No Pokémon selected."}

        self._invalidate_pokemon_cache()
        try:
            from ..pyobj.pokemon_obj import PokemonObject

            pokemon_data = services.db.get_pokemon(individual_id)
            if not pokemon_data:
                return {"ok": False, "message": "Could not find that Pokémon."}

            pokemon_obj = PokemonObject.from_dict(pokemon_data)
            if pokemon_obj.held_item != item_name:
                return {
                    "ok": False,
                    "message": "That Pokémon is not holding this item.",
                }

            pokemon_obj.remove_held_item()

            # Refresh open legacy item bag if it exists
            if self.item_window is not None:
                self.item_window.renewWidgets()

            return {
                "ok": True,
                "message": f"Unequipped {item_name.replace('-', ' ').title()} from {_holder_name(pokemon_data)}.",
            }
        except Exception as e:
            return {"ok": False, "message": f"Unequip failed: {e}"}

    def _find_serialized(self, item_name):
        data = self.get_inventory_data()
        for entry in data["items"]:
            if entry["name"] == item_name:
                return entry
        return None

    # ------------------------------------------------------------------
    # Settings screen
    # ------------------------------------------------------------------
    def get_settings_data(self):
        """Build the schema + current values payload for the Settings screen."""
        from . import settings_schema

        settings_obj = (
            self.shop_manager.settings_obj if self.shop_manager is not None else None
        )
        if settings_obj is None:
            # Reload-safe: shop_manager / settings can be unset during early boot
            # or a profile swap. Serve an empty-but-valid payload so settings.js
            # still renders instead of crashing the Settings screen.
            return {"groups": [], "dev_mode": False}
        # Refresh config from disk so external edits are picked up.
        try:
            config = settings_obj.load_config()
        except Exception:
            config = settings_obj.config

        name_map = self._load_lang_json("setting_name.json")
        desc_map = self._load_lang_json("setting_description.json")
        # Reverse the friendly_name → key map so we can resolve friendly names
        # from the schema back to their config keys.
        key_by_friendly = {v: k for k, v in name_map.items()}

        groups = []
        for group_def in settings_schema.GROUPS:
            settings = self._serialize_settings_list(
                group_def.get("settings", []),
                key_by_friendly,
                name_map,
                desc_map,
                config,
            )
            group = {
                "label": group_def["label"],
                "settings": settings,
                "subgroups": [],
            }
            for sub in group_def.get("subgroups", []):
                sub_settings = self._serialize_settings_list(
                    sub.get("settings", []),
                    key_by_friendly,
                    name_map,
                    desc_map,
                    config,
                )
                group["subgroups"].append(
                    {
                        "label": sub["label"],
                        "settings": sub_settings,
                    }
                )
            groups.append(group)
        return {"groups": groups, "dev_mode": bool(is_dev_mode())}

    @staticmethod
    def _serialize_chip_group(chip_def, config, desc_map):
        chips = []
        for key, chip_label in chip_def["keys"]:
            val = config.get(key, DEFAULT_CONFIG[key])
            chips.append(
                {
                    "key": key,
                    "label": chip_label,
                    "description": desc_map.get(key, ""),
                    "value": bool(val),
                }
            )
        entry = {
            "key": "__chips__" + chip_def["label"].lower().replace(" ", "_"),
            "label": chip_def["label"],
            "description": chip_def.get("description", ""),
            "type": "chips",
            "chips": chips,
        }
        if chip_def.get("note"):
            entry["note"] = chip_def["note"]
        return entry

    def _serialize_settings_list(
        self, friendly_names, key_by_friendly, name_map, desc_map, config
    ):
        out = []
        for friendly in friendly_names:
            if isinstance(friendly, dict) and "heading" in friendly:
                out.append({"heading": friendly["heading"]})
            elif isinstance(friendly, dict) and "chip_group" in friendly:
                out.append(
                    self._serialize_chip_group(friendly["chip_group"], config, desc_map)
                )
            elif isinstance(friendly, dict) and "key_row" in friendly:
                out.append(
                    {
                        "key": "__keys__",
                        "label": friendly["label"],
                        "description": friendly["description"],
                        "type": "keys",
                        "chips": self._serialize_settings_list(
                            friendly["key_row"],
                            key_by_friendly,
                            name_map,
                            desc_map,
                            config,
                        ),
                    }
                )
            elif isinstance(friendly, dict):
                key = friendly["key"]
                if key not in config:
                    continue
                entry = {
                    "key": key,
                    "label": friendly.get("label", ""),
                    "description": friendly.get("description", ""),
                    "value": config.get(key),
                    "type": friendly.get("type", "text"),
                }
                if "options" in friendly:
                    entry["options"] = friendly["options"]
                out.append(entry)
            else:
                key = key_by_friendly.get(friendly)
                if not key or key not in config:
                    continue
                out.append(
                    self._serialize_setting(
                        key,
                        friendly,
                        name_map,
                        desc_map,
                        config.get(key),
                    )
                )
        return out

    @staticmethod
    def _serialize_setting(key, friendly, name_map, desc_map, value):
        from . import settings_schema

        entry = {
            "key": key,
            "label": friendly,
            "description": desc_map.get(key, ""),
            "value": value,
        }

        if key == "battle.auto_catch_wishlist":
            entry["type"] = "wishlist"
            from ..functions.pokedex_functions import get_pretty_name_for_id

            # QWebChannel stringifies maps with integer keys when Settings
            # refreshes after a save. Use the same keys as the initial JSON.
            names_dict = {}
            if isinstance(value, list):
                for pid in value:
                    try:
                        pid_int = int(pid)
                        names_dict[str(pid_int)] = get_pretty_name_for_id(pid_int)
                    except Exception:
                        names_dict[str(pid)] = f"#{pid}"
            entry["names"] = names_dict
            return entry

        if key == "gui.item_wishlist":
            from ..functions.item_wishlist import describe

            entry["type"] = "wishlist"
            # Only the wished items travel with the settings. The picker asks
            # the bridge for the bag and for search results. Value and tiles
            # are built from the same validated identifiers, so a corrupt
            # saved value (say a bare string) reads as an empty wishlist
            # instead of stranding the renderer on a non-list.
            identifiers = (
                [item for item in value if isinstance(item, str) and item]
                if isinstance(value, (list, tuple))
                else []
            )
            entry["value"] = identifiers
            entry["items"] = [describe(item) for item in identifiers]
            return entry

        if key == "leaderboard.api_key":
            entry.update(settings_schema.serialize_secret_setting(value))
            return entry

        if key == "audio.volume":
            # The web slider uses percentages. The native input takes 0–1.
            entry["type"] = "range"
            entry["description"] = "Adjust the volume of Ankimon sounds."
        elif key in settings_schema.SELECT_OPTIONS:
            entry["type"] = "select"
            entry["options"] = settings_schema.SELECT_OPTIONS[key]
        elif key in settings_schema.WEB_NUMBER_CHOICES:
            description, choices = settings_schema.WEB_NUMBER_CHOICES[key]
            entry["type"] = "select"
            entry["description"] = description
            entry["options"] = [
                {"value": code, "label": label} for code, label in choices.items()
            ]
        elif isinstance(value, bool):
            entry["type"] = "boolean"
        elif isinstance(value, int):
            entry["type"] = "int"
        elif isinstance(value, float):
            entry["type"] = "float"
        else:
            entry["type"] = "text"
        return entry

    def _load_lang_json(self, filename):
        import json as _json

        cache_attr = f"_lang_{filename.replace('.', '_')}_cache"
        cached = getattr(self, cache_attr, None)
        if cached is not None:
            return cached
        path = self.addon_dir / "lang" / filename
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = _json.load(f)
        except (OSError, _json.JSONDecodeError):
            data = {}
        setattr(self, cache_attr, data)
        return data

    def handle_save_settings(self, payload, explicit_overrides=None):
        """Apply the JS-side payload, run legacy bounds checks, persist."""
        from . import settings_schema

        if not isinstance(payload, dict):
            return {"ok": False, "message": "Invalid payload."}

        if explicit_overrides is None:
            # Backward compatibility for callers that still send the legacy flat
            # payload: a HUD key present there represents an explicit edit.
            explicit_overrides = {
                key
                for key in payload
                if key in HUD_TOGGLE_AUTO_SYNC_KEYS or key in GIF_TOGGLE_AUTO_SYNC_KEYS
            }
        elif isinstance(explicit_overrides, (list, tuple, set)):
            explicit_overrides = {
                str(key)
                for key in explicit_overrides
                if str(key) in HUD_TOGGLE_AUTO_SYNC_KEYS
                or str(key) in GIF_TOGGLE_AUTO_SYNC_KEYS
            }
        else:
            explicit_overrides = set()
        settings_obj = (
            self.shop_manager.settings_obj if self.shop_manager is not None else None
        )
        if settings_obj is None:
            return {"ok": False, "message": "Settings service is uninitialized."}

        # Load the CURRENT live config as our baseline
        live_config = settings_obj.load_config()
        # Create a detached working copy for all validation/coercion
        working_config = dict(live_config)
        original_config = dict(live_config)

        # Coerce incoming values back to the type of the existing config
        # entry so e.g. an int field doesn't silently become a string.
        try:
            for raw_key, raw_val in payload.items():
                key = str(raw_key)
                if key not in working_config:
                    continue
                if (
                    key == "leaderboard.api_key"
                    and settings_schema.is_unchanged_secret_placeholder(raw_val)
                ):
                    continue
                if (
                    key in ("leaderboard.username", "leaderboard.api_key")
                    and isinstance(raw_val, str)
                ):
                    raw_val = raw_val.strip()
                # A saved volume of 1 or UTC offset of 0 can come back as
                # an int. Keep fractional edits like 45% and UTC+5.5.
                default = DEFAULT_CONFIG.get(key)
                expected = (
                    default if isinstance(default, float) else working_config[key]
                )
                working_config[key] = self._coerce_incoming(key, expected, raw_val)
        except ValueError as e:
            return {"ok": False, "message": f"Validation error: {e}"}

        working_config, adjustments = settings_schema.validate_and_clamp(
            working_config, original_config
        )

        try:
            changed = False
            save_order = []
            main_keys = (
                "gui.show_sprites_across_ankimon",
                "gui.gif_in_collection",
            )
            for main_key in main_keys:
                if original_config.get(main_key) != working_config.get(main_key):
                    save_order.append(main_key)
            for key, val in working_config.items():
                if key in main_keys:
                    continue
                if original_config.get(key) != val:
                    save_order.append(key)

            # Only write to the live settings object after all validation has passed
            if save_order:
                for key in save_order:
                    settings_obj.set(key, working_config[key], explicit_overrides)
                changed = True

            if changed:
                # Persist the live settings object, not the original payload dict.
                # The live object may have been updated by auto-sync logic in
                # Settings.set() for dependent HUD toggles.
                persisted = settings_obj.save_config(
                    settings_obj.config, explicit_overrides
                )
                # Reload the final config state from the live object
                final_config = dict(settings_obj.config)
                if not persisted:
                    # The edit lives in memory only. Report it, so the page
                    # keeps it dirty for a retry instead of declaring it saved.
                    return {
                        "ok": False,
                        "message": (
                            "Save failed: the settings did not reach the disk."
                        ),
                    }
                from ..functions.item_wishlist import forget_old_goals

                forget_old_goals()
            else:
                final_config = original_config
        except Exception as e:
            # Restore the original live config state on failure to prevent
            # partial application from leaking into subsequent operations.
            try:
                # If the write loop partially applied some keys before failing,
                # restore the original_config into the live settings object.
                for key, val in original_config.items():
                    if settings_obj.config.get(key) != val:
                        settings_obj.config[key] = val
            except Exception:
                # If restoration itself fails, we're in a degraded state;
                # still return the error to the caller.
                pass
            return {"ok": False, "message": f"Save failed: {e}"}

        leaderboard_keys = {
            "misc.leaderboard",
            "leaderboard.username",
            "leaderboard.api_key",
        }
        leaderboard_touched = any(str(k) in leaderboard_keys for k in payload)
        leaderboard_toast = None
        if leaderboard_touched:
            join_seq = getattr(self, "_leaderboard_join_seq", 0) + 1
            self._leaderboard_join_seq = join_seq
            self._save_adjustment_for_seq = None
            if final_config.get("misc.leaderboard"):
                username = str(final_config.get("leaderboard.username", "") or "").strip()
                api_key = str(final_config.get("leaderboard.api_key", "") or "").strip()
                if not username or not api_key:
                    msg, is_error = self._leaderboard_join_message(
                        "credentials_missing"
                    )
                    leaderboard_toast = {"message": msg, "is_error": is_error}
                else:
                    if services.trainer_card is not None:
                        if adjustments:
                            self._save_adjustment_for_seq = (
                                join_seq,
                                "Saved (with adjustments).\n" + "\n".join(adjustments),
                                time.monotonic() + 2.8,
                            )
                        services.trainer_card.sync_leaderboard(
                            force=True,
                            on_result=lambda outcome, seq=join_seq: (
                                self._notify_leaderboard_join_from_thread(outcome, seq)
                            ),
                        )

        self.apply_theme()
        # Apply sprite visibility to web views and then refresh hotkeys.
        self._apply_sprite_visibility(
            final_config.get("gui.show_sprites_across_ankimon", True)
        )
        self._refresh_reviewer_hotkeys(final_config)

        # Refresh already-open native windows that depend on sprite visibility.
        self._refresh_native_windows()

        # Emit a shared settings-change notification for diagnostics only.
        try:
            events.emit("settings_changed", config=final_config)
        except Exception as e:
            logger = services.logger
            if logger:
                logger.log("error", f"Failed to emit settings_changed event: {e}")

        response = {"ok": True, "message": "Settings saved."}
        if adjustments:
            response["message"] = "Saved (with adjustments)."
            response["adjustments"] = adjustments
        if leaderboard_toast is not None:
            response["leaderboard_toast"] = leaderboard_toast
        return response

    @staticmethod
    def _leaderboard_join_message(outcome):
        if outcome == "ok":
            return "Connected to the Ankimon leaderboard.", False
        if outcome == "credentials_missing":
            return "Add your username and API key to join the leaderboard.", True
        if outcome == "network":
            return "Leaderboard sync failed: could not reach the server.", True
        if isinstance(outcome, str) and outcome.startswith("http:"):
            status = outcome.split(":", 1)[1]
            if status in ("401", "403"):
                return "The leaderboard didn't accept your username and API key.", True
            return f"Leaderboard sync failed (server responded {status}).", True
        return "Leaderboard sync failed.", True

    def _notify_leaderboard_join(self, outcome, seq=None):
        if seq is not None and seq != getattr(self, "_leaderboard_join_seq", 0):
            return
        message, is_error = self._leaderboard_join_message(outcome)
        screen = getattr(self, "current_screen", None)
        pending_adj = getattr(self, "_save_adjustment_for_seq", None)
        if pending_adj is not None and seq is not None and pending_adj[0] == seq:
            self._save_adjustment_for_seq = None
            _adj_seq, adj_text, expires_at = pending_adj
            if (
                screen is not None
                and screen != SCREEN_SETTINGS
                and time.monotonic() <= expires_at
            ):
                message = f"{adj_text}\n{message}"
        self.show_shell_toast(message, is_error)

    def _notify_leaderboard_join_from_thread(self, outcome, seq=None):
        services.ui.run_on_main(
            lambda: self._notify_leaderboard_join(outcome, seq)
        )

    def _on_settings_changed(self, data):
        """React to a settings_changed event from any source (web settings
        or legacy SettingsWindow) by applying sprite visibility to web views
        and refreshing native views that depend on the sprite setting."""
        config = data.get("config") if isinstance(data, dict) else None
        if config is None:
            # If no config payload was provided, reload from disk.
            settings_obj = (
                self.shop_manager.settings_obj
                if self.shop_manager is not None
                else None
            )
            if settings_obj is not None:
                try:
                    config = settings_obj.load_config()
                except Exception:
                    pass
        if config is not None:
            self._apply_sprite_visibility(
                config.get("gui.show_sprites_across_ankimon", True)
            )

    def _refresh_native_windows(self):
        from ..utils import is_alive
        from .. import singletons

        try:
            if is_alive(services.reviewer):
                services.reviewer.refresh_hud()
        except Exception:
            pass

        try:
            if services.trainer_card is not None:
                services.trainer_card.refresh()
        except Exception:
            pass

        try:
            achievement_win = singletons._WINDOW_CACHE.get("achievement_bag")
            if is_alive(achievement_win):
                achievement_win.renewWidgets()
        except Exception:
            pass

    def _coerce_incoming(self, key, existing, incoming):
        """Match the new value's type to the existing config entry so a
        text-input UI doesn't accidentally rewrite an int field as a str.
        Raises ValueError for non-coercible numeric input — caller surfaces
        the failure rather than silently writing garbage to config."""
        if key == "gui.item_wishlist":
            # Item identifiers, not numbers.
            from ..functions.item_wishlist import clean_wishlist

            return clean_wishlist(incoming, existing)
        if isinstance(existing, list):
            if isinstance(incoming, list):
                # Accept only integer IDs; silently drop anything non-numeric.
                return [int(x) for x in incoming if str(x).lstrip("-").isdigit()]
            return existing  # reject non-list payloads silently
        if isinstance(existing, bool):
            return bool(incoming)
        if isinstance(existing, int) and not isinstance(existing, bool):
            try:
                return int(incoming)
            except (TypeError, ValueError):
                # Range strings (e.g. "1-3" for cards_per_round) pass through;
                # validate_and_clamp's _coerce_cards_per_round normalizes them.
                if isinstance(incoming, str) and "-" in incoming:
                    return incoming
                raise ValueError(f"Expected integer, got {incoming!r}")
        if isinstance(existing, float):
            try:
                return float(incoming)
            except (TypeError, ValueError):
                raise ValueError(f"Expected float, got {incoming!r}")
        if existing is None:
            # active_region accepts None or a string region name
            return incoming if incoming not in ("", None, "None") else None
        return incoming if incoming is None else str(incoming)

    @staticmethod
    def _refresh_reviewer_hotkeys(config):
        try:
            from ..reviewer_ui import setup_reviewer_ui

            setup_reviewer_ui(
                config.get("controls.catch_key", "6"),
                config.get("controls.defeat_key", "5"),
                config.get("controls.pokemon_buttons", "on"),
                config.get("controls.team_cycle_key", "9"),
            )
        except Exception:
            # Best-effort — settings still saved even if the hook fails.
            pass


# _attribute_xp_and_evs_to_companion has been moved to functions.mobile_sync
