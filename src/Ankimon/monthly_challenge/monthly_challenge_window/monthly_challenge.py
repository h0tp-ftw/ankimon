"""The Monthly Challenge: its windows and mechanism, moved from pyobj/pokemon_trade.py.

Every window the player sees is a pixel UI page. The manual window — the one
the Profile menu opens — is ``monthly_challenge.html`` beside this file, and
the "Monthly Challenge Begins!" announcement and the accepted/rejected
notices live in ``../monthly_challenge_announcement/``.
``check_and_award_monthly_pokemon`` is the one entry point both the Profile
menu and the automatic check call; the flow, the shiny rule and the session
guards are exactly as they were.
"""

import json
import os
from datetime import datetime

import requests
from aqt import mw, utils
from PyQt6.QtCore import Qt, QTimer, QUrl
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import QDialog, QVBoxLayout

from ...ankimon_items_web import web_theme
from ...ankimon_items_web.channel_policy import register_screen_bridges
from ...ankimon_items_web.title_bar import paint_title_bar
from ...background_ops import call_when_anki_idle, run_in_background
from ...events import events
from ...functions.gui_functions import set_window_icon
from ...functions.pokedex_functions import maybe_grant_shiny_charm
from ...pyobj.error_handler import show_warning_with_traceback
from ...pyobj.pokemon_trade import _should_use_gif
from ...resources import addon_dir
from ...services import services

SCREEN = "monthly_challenge"
PAGE = addon_dir / "monthly_challenge" / "monthly_challenge_window" / "monthly_challenge.html"

DISCORD_URL = "https://discord.gg/hcq53X5mcu"

MONTH_NAMES = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]


# --- Module-level functions for Monthly Challenges ---


def create_monthly_challenge_pokemon(pokemon_data, make_shiny=False):
    """Creates a Pokémon dictionary from monthly challenge data."""
    from ...pyobj.database_manager import AnkimonDB

    base_stats = pokemon_data.get("stats")
    if not isinstance(base_stats, dict):
        base_stats = {}
    ev = pokemon_data.get("ev")
    if not isinstance(ev, dict):
        ev = {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0}
    iv = pokemon_data.get("iv")
    if not isinstance(iv, dict):
        iv = {"hp": 15, "atk": 15, "def": 15, "spa": 15, "spd": 15, "spe": 15}
    level = max(1, int(pokemon_data.get("level", 1)))
    # The same formula the database clamps saved HP against, so a fresh
    # award's "full" HP can never disagree with its stored max.
    hp = (
        AnkimonDB._pokemon_max_hp(
            {
                "id": pokemon_data.get("id"),
                "name": pokemon_data.get("name"),
                "level": level,
                "base_stats": {"hp": base_stats.get("hp", 1)},
                "ev": ev,
                "iv": iv,
            }
        )
        or 1
    )
    return {
        "name": pokemon_data["name"],
        "nickname": pokemon_data.get("nickname", ""),
        "id": pokemon_data["id"],
        "level": level,
        "ability": pokemon_data.get("ability", "No Ability"),
        "type": pokemon_data.get("type", ["Normal"]),
        "stats": base_stats,
        "base_stats": base_stats,
        "ev": ev,
        "iv": iv,
        "attacks": pokemon_data.get("attacks", ["Tackle"]),
        "growth_rate": pokemon_data.get("growth_rate", "medium"),
        "base_experience": pokemon_data.get("base_experience", 64),
        "gender": pokemon_data.get("gender", "N"),
        "shiny": pokemon_data.get("shiny", False) or make_shiny,
        "xp": pokemon_data.get("xp", 0),
        "current_hp": hp,
        "friendship": pokemon_data.get("friendship", 0),
        "pokemon_defeated": pokemon_data.get("pokemon_defeated", 0),
        "everstone": pokemon_data.get("everstone", False),
        "mega": pokemon_data.get("mega", False),
        "special_form": pokemon_data.get("special_form", None),
        "tier": pokemon_data.get("tier", "Normal"),
        "captured_date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "individual_id": pokemon_data["individual_id"],
        "is_favorite": pokemon_data.get("is_favorite", False),
        "held_item": pokemon_data.get("held_item", None),
    }


def _refresh_collection(refresh_callback=None, parent_window=None):
    """Refresh presentation independently of the already committed award."""
    try:
        if refresh_callback:
            refresh_callback()
    except Exception as e:
        show_warning_with_traceback(
            parent=parent_window,
            exception=e,
            message="Error refreshing Pokemon collection",
        )
    _refresh_shell()


def _refresh_shell():
    """Bring an open Ankimon screen, such as the Pokémon PC, up to date."""
    try:
        from ...singletons import notify_stats_changed

        notify_stats_changed()
    except Exception:
        pass


def add_pokemon_to_collection(
    new_pokemon,
    refresh_callback=None,
    parent_window=None,
    *,
    refresh=True,
    accept_monthly_challenge=False,
    db_manager=None,
):
    """Return whether persistence succeeded; presentation cannot undo a save.

    Monthly awards save the Pokemon and accepted decision in one transaction.
    The failure dialog can run an event loop, so callers must recheck their
    session before doing any further database work.
    """
    try:
        db = db_manager if db_manager is not None else services.db
        if not db.save_pokemon(
            new_pokemon, accept_monthly_challenge=accept_monthly_challenge
        ):
            return False
    except Exception as e:
        show_warning_with_traceback(
            parent=parent_window,
            exception=e,
            message="Error adding Pokemon to collection",
        )
        return False

    # add shiny charm if trade completed pokedex.
    maybe_grant_shiny_charm(db)

    if refresh:
        _refresh_collection(refresh_callback, parent_window)
    return True


def show_monthly_challenge_dialog(challenge_pokemon, description, parent_window=None):
    """
    Display the floating "Monthly Challenge Begins!" announcement, asking the
    user to accept or reject this month's Pokémon.

    Moved to the pixel UI: the window is a frameless, translucent page (like
    the Item Wishlist pop-up) in
    monthly_challenge/monthly_challenge_announcement/, middle-aligned on the
    screen, with the same stage, seasons and sprite wiring as the manual
    window's page. Its Accept and Reject buttons open the page's own
    confirmation pop-ups — the same texts as the manual window's — whose
    button closes the pop-up and the announcement at once.

    This is the primary user interface for the monthly challenge feature and
    is called when a new monthly challenge Pokémon is available to claim.

    Side Effects:
        - Displays a modal page with the Pokémon's sprite stage (honoring
          "Show sprites across Ankimon" and the GIF setting), the challenge
          description, a Discord link and "Accept Pokémon" / "Reject" buttons
        - Sprites are conditionally displayed based on user settings
        - The window is modal and blocks interaction with parent windows
        - No application state or database is modified by this function

    Notes:
        - The page can only be answered, never dismissed: Escape is ignored
          and the old close button is gone with the frame; a decision made
          through the confirmations returns True (accept) or False (reject)
        - Returns True when accepted, False when rejected or dismissed
    """
    parent = parent_window if parent_window is not None else mw
    from ..monthly_challenge_announcement.monthly_challenge_announcement import (
        MonthlyChallengeAnnouncement,
        announcement_payload,
    )

    payload = announcement_payload(challenge_pokemon, description)
    window = MonthlyChallengeAnnouncement(parent)
    try:
        return window.ask(payload)
    finally:
        window.deleteLater()


def show_monthly_acceptance_dialog(parent_window=None, challenge_pokemon=None):
    """
    Display the floating "Monthly Challenge Accepted!" notice, congratulating
    the user on the claimed Pokémon.

    Pixel UI: a frameless, translucent page (like the announcement) with the
    Pokémon on its stage and a "Let's go!" button. Blocks until dismissed.
    """
    parent = parent_window if parent_window is not None else mw
    from ..monthly_challenge_announcement.monthly_challenge_notice import (
        MonthlyChallengeNotice,
    )

    window = MonthlyChallengeNotice(parent)
    try:
        return window.show_notice(
            MonthlyChallengeNotice.acceptance_payload(challenge_pokemon)
        )
    finally:
        window.deleteLater()


def show_monthly_rejection_dialog(parent_window=None, challenge_pokemon=None):
    """
    Display the floating "Monthly Challenge Rejected!" notice, telling the
    user how to reclaim this month's Pokémon later.

    Pixel UI: a frameless, translucent page (like the announcement) with the
    Pokémon on its stage and an "Alright!" button. Blocks until dismissed.
    """
    parent = parent_window if parent_window is not None else mw
    from ..monthly_challenge_announcement.monthly_challenge_notice import (
        MonthlyChallengeNotice,
    )

    window = MonthlyChallengeNotice(parent)
    try:
        return window.show_notice(
            MonthlyChallengeNotice.rejection_payload(challenge_pokemon)
        )
    finally:
        window.deleteLater()


# --- Manual Monthly Challenge window (Profile menu) ------------------------
# Distinct from show_monthly_challenge_dialog (the pop-up window): the
# manual window is the explicit "check my monthly challenge" surface opened by
# Ankimon > Profile > Monthly Challenge. It is a pixel UI page:
# monthly_challenge.html shows it, MonthlyChallengeBridge answers it, and the
# Accept/Reject confirmations are pop-ups of that page, not windows of their own.


def _show_sprites_setting():
    """Whether "Show sprites across Ankimon" is on (default on)."""
    try:
        settings_obj = services.settings
        if settings_obj is not None:
            return settings_obj.get("gui.show_sprites_across_ankimon", True)
    except Exception:
        pass
    return True


def _page_url(path):
    """The address of a picture for the page, which is two folders deeper."""
    from pathlib import Path

    text = Path(path).as_posix()
    sprites = text.find("user_files/sprites/")
    if sprites >= 0:
        return f"../../{text[sprites:]}"
    addon = text.find("addon_sprites/")
    if addon >= 0:
        return f"../../{text[addon:]}"
    return text


def _sprite_payload(pokemon):
    """The page's picture of one Pokémon, or None when it has none to show.

    ``gui.gif_in_collection`` picks the animated or the still sprite, exactly
    as the Pokémon PC does; "Show sprites across Ankimon" is checked by the
    caller, and the page then hides the stage instead.
    """
    from ...ankimon_pc_web.pc_bridge import visible_part
    # Fetched here, so that tests that patch sprite_functions reach it.
    from ...functions.sprite_functions import get_sprite_path

    try:
        path = get_sprite_path(
            side="front",
            sprite_type="gif" if _should_use_gif() else "png",
            id=pokemon.get("id", 25),
            shiny=pokemon.get("shiny", False),
            gender=pokemon.get("gender", "N"),
            pokemon_name=pokemon.get("name", "Pikachu"),
            individual=pokemon,
            wait=True,
        )
        if not os.path.exists(path):
            return None
        art = visible_part(str(path))
        types = pokemon.get("type") or ["Normal"]
        first = types[0] if isinstance(types, (list, tuple)) and types else "Normal"
        return {
            "url": _page_url(path),
            "art": art,
            "type": str(first),
        }
    except Exception:
        return None


def _open_pokemon_pc(individual_id, parent=None):
    """Open the Pokémon PC with one Pokémon's details panel showing."""
    from ...singletons import get_items_window

    window = get_items_window()
    window.pending_pc_pokemon = str(individual_id)
    if window.isMinimized():
        window.showNormal()
    if window.current_screen != "pc":
        window.load_screen("pc")
    window.show()
    window.raise_()
    window.activateWindow()


def _monthly_challenge_payload(challenge_pokemon, description, owned_pokemon):
    """Everything the page shows, decided once before the window opens."""
    now = datetime.now()
    current_month_str = f"{MONTH_NAMES[now.month - 1]} {now.year}"
    species_name = challenge_pokemon.get("name", "Pokémon")
    shown = owned_pokemon if owned_pokemon is not None else challenge_pokemon
    show_sprites = _show_sprites_setting()

    owned_details = None
    if owned_pokemon is not None:
        owned_details = {
            "name": owned_pokemon.get("name", species_name),
            "shiny": bool(owned_pokemon.get("shiny", False)),
            "level": owned_pokemon.get("level", 1),
            "defeated": owned_pokemon.get("pokemon_defeated", 5),
        }

    return {
        "month": current_month_str,
        "species": species_name,
        # The name in the title and the sprite follow the Pokémon that is
        # shown: the owned one when there is one, the challenge's otherwise.
        "shiny": bool(shown.get("shiny", False)),
        "description": description or "",
        "owned": owned_pokemon is not None,
        "owned_details": owned_details,
        # Button semantics (manual path only): Accept is enabled iff the
        # challenge has not yet been accepted, Reject iff it is owned.
        "accept_enabled": owned_pokemon is None,
        "reject_enabled": owned_pokemon is not None,
        "sprites": show_sprites,
        "sprite": _sprite_payload(shown) if show_sprites and shown else None,
        # The owned Pokémon's id, for the page's "visit your star" link.
        "star": (owned_pokemon or {}).get("individual_id"),
        "discord_url": DISCORD_URL,
        # The confirmations are pop-ups of the page. Their sentences live here,
        # with the rest of what the window says.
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


class MonthlyChallengeWindow(QDialog):
    """The manual Monthly Challenge window: a pixel UI page and one decision.

    ``ask`` blocks like any modal dialog and returns "accept", "reject" or
    None (closed). The page never decides anything: it gets a plain payload,
    its confirmations answer back through the bridge, and closing it always
    means no decision.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        set_window_icon(self)
        self.setWindowTitle("Monthly Challenge")
        self._payload = None
        self._decision = None
        self._ready = False
        self._placed = False

        from aqt.theme import theme_manager

        self._theme = theme = web_theme.resolve_theme(
            services.settings.get("gui.web_theme", web_theme.MATCH_ANKI),
            theme_manager.night_mode,
        )
        background = web_theme.WINDOW_BACKGROUND[theme]
        self.setStyleSheet(f"QDialog {{ background-color: {background}; }}")

        # Imported here, so that loading this module does not load Qt's web
        # engine with it. They come from aqt, as the web shell does: the real
        # classes in Anki, and the harness's empty-page stubs in tests — never
        # a direct PyQt6 import, which fails after the first QCoreApplication.
        # Qt deletes children in the order they were added, and a page must go
        # before its profile. The private profile keeps other add-ons out.
        from aqt import QWebEngineView
        from aqt.qt import QWebEngineProfile, QWebEngineScript

        from ... import older_anki
        from ...ankimon_items_web.shop_obj import SafeWebEnginePage
        from .monthly_challenge_bridge import MonthlyChallengeBridge
        from PyQt6.QtWebChannel import QWebChannel

        self.bridge = MonthlyChallengeBridge(self)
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
        # The theme goes into the profile, so that it runs before the page's
        # own scripts and paints its first frame in the right colors.
        profile.scripts().insert(script)
        older_anki.fix_pages(profile)
        # No parent: the page it would hang off can be a harness stub, which
        # is no QObject. The window holds the channel, and drops it with it.
        channel = QWebChannel()
        self._channel = channel
        register_screen_bridges(channel, SCREEN, {"monthly": self.bridge})
        self._page.setWebChannel(channel)
        view.setPage(self._page)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(view)
        self._view = view

        # Given before exec(), as the other add-on windows do, so that nothing
        # under this one can be touched while it is open.
        self.setWindowModality(Qt.WindowModality.ApplicationModal)

        # Without its page, nobody would see what locks Anki.
        view.loadFinished.connect(lambda ok: ok or self.reject())
        terminated = getattr(self._page, "renderProcessTerminated", None)
        if hasattr(terminated, "connect"):  # The harness's empty-page stub has none.
            terminated.connect(lambda *_: self.reject())
        self._patience = QTimer(self)
        self._patience.setSingleShot(True)
        self._patience.setInterval(2000)
        self._patience.timeout.connect(lambda: self.setWindowOpacity(1))
        view.setUrl(QUrl.fromLocalFile(PAGE.as_posix()))

    def ask(self, payload):
        """Show the challenge and return "accept", "reject" or None (closed)."""
        self._payload = payload
        self._decision = None
        # The page says how large the window is. It is out of sight until then.
        self.setWindowOpacity(0)
        self._patience.start()
        self._show_challenge()
        self._view.setFocus()
        self.exec()
        self._patience.stop()
        self._payload = None
        return self._decision

    def showEvent(self, event):
        super().showEvent(event)
        # Every show can make a new native window, which has a plain bar again.
        paint_title_bar(self, self._theme)

    def fit(self, width, height):
        """Take the size of the page, around the same middle, and come into sight."""
        if self._payload is None:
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
        self._show_challenge()

    @property
    def payload(self):
        """What the page was given — what the player sees, for tests and logs."""
        return self._payload

    def _show_challenge(self):
        if self._ready and self._payload is not None:
            # The stage is hidden before the content goes out, so that the
            # size the page reports is already the one without sprites.
            sprites = _show_sprites_setting()
            self._page.runJavaScript(
                "document.body.classList.toggle('ankimon-sprites-hidden', "
                f"{json.dumps(not sprites)}); showChallenge({json.dumps(self._payload)});"
            )

    def open_star(self, individual_id):
        """The page's star link: close without a decision, then open the PC."""
        self._star = str(individual_id)
        self.reject()

    def take_star(self):
        """The Pokémon whose slot the player asked to see, if they asked."""
        star = getattr(self, "_star", None)
        self._star = None
        return star

    def decide(self, choice):
        """Take the page's confirmed decision; nothing else records one."""
        payload = self._payload or {}
        allowed = {
            "accept": payload.get("accept_enabled"),
            "reject": payload.get("reject_enabled"),
        }
        if choice in allowed and allowed[choice]:
            self._decision = choice
            self.accept()

    def close_window(self):
        """The page's Close button: leave without a decision."""
        self.reject()


def _monthly_challenge_info_window(
    challenge_pokemon, description, owned_pokemon=None, parent_window=None
):
    """Manual Monthly Challenge window (Ankimon > Profile > Monthly Challenge).

    Returns "accept", "reject", or None (Close / cancelled). The auto-pop-up
    (show_monthly_challenge_dialog) is a separate surface and is untouched.

    Button semantics (manual path only):
        - Accept is enabled iff the challenge has not yet been accepted, and
          raises its own accept confirmation when pressed.
        - Reject is enabled iff the challenge Mon is already owned, and raises
          its own reject confirmation when pressed.
        - Close is always enabled and returns None (no decision recorded).
    The confirmations are pop-ups of the page itself (single source of truth),
    so the call sites in check_and_award_monthly_pokemon do not re-run them.
    """
    parent = parent_window if parent_window is not None else mw
    payload = _monthly_challenge_payload(
        challenge_pokemon, description, owned_pokemon
    )
    window = MonthlyChallengeWindow(parent)
    try:
        decision = window.ask(payload)
    finally:
        star = window.take_star()
        window.deleteLater()
    if star:
        _open_pokemon_pc(star, parent)
    return decision


def check_and_award_monthly_pokemon(logger, defer=True, *, reclaim=False):
    """
    Check for and award the current month's challenge Pokémon to the user.

    ``reclaim=True`` is the explicit Profile menu action: it may offer a
    previously rejected reward, or show progress for an owned reward. It never
    clears a rejection before a replacement decision is successfully saved.
    One request per active session stays pending through all modal dialogs.


    This function handles the complete monthly challenge workflow including:
    1. Verifying the user has rated the addon (required for eligibility)
    2. Fetching the current month's challenge data from a remote JSON source
    3. Checking if the Pokémon has already been claimed or rejected
    4. Handling edge cases where database tracking values are out of sync
    5. Determining shiny eligibility based on previous challenge performance
    6. Restoring an accepted Pokémon that has gone missing, or presenting the
       challenge dialog when the user has not decided yet
    7. Recording the user's decision (accept/reject) in the database
    8. Adding the Pokémon to the user's collection if accepted

    Side Effects:
        - Reads/writes user_data in the database:
            - 'rate_this': Read to check eligibility
            - 'monthly_challenge_id': Read/write to track current challenge
            - 'monthly_challenge': Read/write (0=unclaimed, 1=accepted, 2=rejected)
        - Fetches data from a remote GitHub URL (monthly_challenges.json)
        - May add a new Pokémon to the user's collection via add_pokemon_to_collection()
        - May display modal dialogs (show_monthly_challenge_dialog,
          show_monthly_acceptance_dialog, show_monthly_rejection_dialog)
        - Logs all major events and errors via the provided logger

    Notes:
        - Threading: with defer=True only the HTTP request, JSON parsing and
          validation run on the background thread. Every database read and
          write, the dialogs and the award run in the GUI-thread callback.
          The database identity and the open Anki collection are captured
          before dispatch and checked when the result arrives and again after
          the decision dialog closes; if the database was switched or the
          profile closed in between, the result is dropped.
        - Accepted (1) with the Pokémon missing re-awards it without asking
          again. A failed re-award keeps the status at 1, so the next check
          retries the restore instead of prompting.
        - Shiny eligibility: If a previous challenge Pokémon exists and has
          defeated at least the threshold number of Pokémon, the current
          challenge Pokémon will be shiny
        - Edge case handling: If the Pokémon exists in the collection but the
          database tracking values are missing (last_challenge_id is None) or
          stale (monthly_challenge == 0), the function reconciles the state
          by setting monthly_challenge_id to the current ID and
          monthly_challenge to 1 (accepted)
        - The function returns early without errors if the monthly challenges
          JSON cannot be fetched (handles offline scenarios gracefully)
        - All exceptions are caught, logged, and swallowed to prevent
          interrupting the user's Anki session
    """

    generation = getattr(services, "_background_generation", 0)

    def _fetch_monthly_data(current_month_str):
        """Fetch and validate this month's challenge. Returns dict or None.

        Runs on the background thread, so it must not touch the database: the
        active save can be switched while the request is in flight.
        """
        try:
            monthly_data_url = "https://raw.githubusercontent.com/h0tp-ftw/ankimon/refs/heads/main/assets/challenges/monthly_challenges.json"

            try:
                response = requests.get(monthly_data_url, timeout=2)
                response.raise_for_status()
                monthly_challenges = response.json()
            except requests.exceptions.RequestException as e:
                logger.log(
                    "error",
                    f"Could not fetch monthly challenges; likely no internet connection. Details: {e}",
                )
                return None

            if not isinstance(monthly_challenges, list):
                logger.log("warning", "Monthly challenge data is not a list.")
                return None

            current_challenge = next(
                (
                    c
                    for c in monthly_challenges
                    if isinstance(c, dict) and c.get("month") == current_month_str
                ),
                None,
            )

            if not current_challenge:
                logger.log(
                    "info", f"No monthly challenge found for {current_month_str}."
                )
                return None

            challenge_pokemon_data = current_challenge.get("pokemon")
            if not isinstance(challenge_pokemon_data, dict):
                logger.log(
                    "warning",
                    f"Monthly challenge for {current_month_str} is missing 'pokemon' data.",
                )
                return None

            raw_pokemon_id = challenge_pokemon_data.get("id")
            if isinstance(raw_pokemon_id, bool):
                raw_pokemon_id = None
            try:
                pokemon_id = int(raw_pokemon_id)
            except (TypeError, ValueError):
                pokemon_id = 0
            if pokemon_id <= 0:
                logger.log(
                    "warning",
                    f"Monthly challenge for {current_month_str} has an invalid Pokémon id.",
                )
                return None

            pokemon_name = challenge_pokemon_data.get("name")
            if not isinstance(pokemon_name, str) or not pokemon_name.strip():
                logger.log(
                    "warning",
                    f"Monthly challenge for {current_month_str} has an invalid Pokémon name.",
                )
                return None

            challenge_pokemon_data = dict(challenge_pokemon_data)
            challenge_pokemon_data["id"] = pokemon_id

            challenge_individual_id = challenge_pokemon_data.get("individual_id")
            if not challenge_individual_id:
                logger.log(
                    "warning",
                    f"Monthly challenge for {current_month_str} is missing 'individual_id' in 'pokemon' data.",
                )
                return None

            return {
                "current_challenge": current_challenge,
                "challenge_pokemon_data": challenge_pokemon_data,
            }

        except Exception as e:
            logger.log(
                "error",
                f"An unexpected error occurred while fetching monthly data: {e}",
            )
            return None

    def _session_unchanged(db, db_token, col):
        """Return True while the database and Anki profile are the ones seen at dispatch."""
        try:
            return (
                services.db is db
                and mw.col is col
                and db.identity_token() == db_token
                and generation == getattr(services, "_background_generation", 0)
            )
        except Exception:
            return False

    def _process_on_main_thread(
        result_data, db, db_token, col, current_month_str, reclaim
    ):
        """Apply the fetched challenge to the database on the main thread."""
        if not _session_unchanged(db, db_token, col):
            logger.log(
                "info",
                "Discarded the monthly challenge result: the Ankimon database or Anki profile changed while it was being fetched.",
            )
            return

        if result_data is None:
            if reclaim:
                services.ui.notify(
                    "warning",
                    "No monthly challenge could be loaded. Please try again later.",
                )
            return

        current_challenge = result_data["current_challenge"]
        challenge_pokemon_data = result_data["challenge_pokemon_data"]
        challenge_individual_id = challenge_pokemon_data["individual_id"]

        last_challenge_id = db.get_user_data("monthly_challenge_id")
        monthly_status = db.get_user_data("monthly_challenge", 0)
        try:
            monthly_status = int(monthly_status)
        except (TypeError, ValueError):
            monthly_status = 0

        # Edge case: Pokémon exists in collection but database tracking values are missing or stale
        pokemon_in_collection = db.get_pokemon(challenge_individual_id) is not None

        if reclaim and pokemon_in_collection:
            owned = db.get_pokemon(challenge_individual_id)
            choice = _monthly_challenge_info_window(
                challenge_pokemon_data,
                current_challenge.get("description", ""),
                owned_pokemon=owned,
                parent_window=mw,
            )
            if not _session_unchanged(db, db_token, col):
                logger.log(
                    "warning",
                    "Discarded the manual monthly challenge decision: the Ankimon database or Anki profile changed while the window was open.",
                )
                return
            if choice is None:
                logger.log(
                    "info",
                    "User closed the manual monthly challenge window without deciding.",
                )
                return
            if choice == "reject":
                if not _session_unchanged(db, db_token, col):
                    return
                live_main = services.main_pokemon
                if live_main is not None and str(
                    getattr(live_main, "individual_id", None)
                ) == str(challenge_individual_id):
                    services.ui.notify(
                        "warning",
                        "Choose another main Pokémon before rejecting this Pokémon.",
                    )
                    return
                try:
                    rejected = db.reject_monthly_challenge(challenge_individual_id)
                except ValueError as exc:
                    services.ui.notify("warning", str(exc))
                    return
                if not rejected:
                    logger.log(
                        "info",
                        "Discarded a stale manual monthly challenge rejection: "
                        "the Pokémon was no longer in the collection.",
                    )
                    return
                settings_obj = services.settings
                if settings_obj is not None and str(
                    settings_obj.get("trainer.xp_share")
                ) == str(challenge_individual_id):
                    settings_obj.set("trainer.xp_share", None)
                events.emit(
                    "monthly_challenge",
                    decision="rejected",
                    individual_id=challenge_individual_id,
                )
                _refresh_shell()
                logger.log(
                    "info",
                    f"User rejected the owned monthly challenge Pokémon {challenge_pokemon_data.get('name')} and it was removed from the collection.",
                )
                return
            return

        # RECONCILE FIRST: If Pokémon exists in collection, sync tracking before any reset
        if pokemon_in_collection:
            needs_reconciliation = (
                last_challenge_id is None
                or str(last_challenge_id) != str(challenge_individual_id)
                or monthly_status == 0
            )
            if needs_reconciliation:
                db.set_monthly_challenge_state(challenge_individual_id, 1)
                logger.log(
                    "info",
                    f"Reconciled monthly challenge tracking: Pokémon {challenge_pokemon_data.get('name')} exists in collection, set monthly_challenge_id={challenge_individual_id}, monthly_challenge=1",
                )
                return

        if last_challenge_id is None or str(last_challenge_id) != str(
            challenge_individual_id
        ):
            db.set_monthly_challenge_state(challenge_individual_id, 0)
            monthly_status = 0

        if monthly_status == 2 and not reclaim:
            logger.log(
                "info", f"Monthly challenge for {current_month_str} was rejected."
            )
            return

        if monthly_status == 1 and pokemon_in_collection:
            logger.log(
                "info",
                f"User already has the Pokémon for {current_month_str} (ID: {challenge_individual_id}).",
            )
            return

        logger.log(
            "info",
            f"Awarding Pokémon for {current_month_str}: {challenge_pokemon_data.get('name')}",
        )
        make_shiny = False
        prev_id = current_challenge.get("previous_challenge_individual_id")
        threshold = current_challenge.get("defeat_threshold")

        if prev_id and threshold:
            logger.log(
                "info",
                f"Checking for shiny eligibility: prev_id={prev_id}, threshold={threshold}",
            )
            previous_challenge_pokemon = db.get_pokemon(prev_id)
            if previous_challenge_pokemon:
                try:
                    meets_threshold = int(
                        previous_challenge_pokemon.get("pokemon_defeated", 0)
                    ) >= int(threshold)
                except (ValueError, TypeError):
                    meets_threshold = False
                if meets_threshold:
                    logger.log(
                        "info",
                        f"Shiny criteria met for {challenge_pokemon_data.get('name')}.",
                    )
                    make_shiny = True

        new_pokemon = create_monthly_challenge_pokemon(
            challenge_pokemon_data, make_shiny=make_shiny
        )
        shiny_text = " (Shiny)" if new_pokemon["shiny"] else ""

        def award(show_congrats=True):
            # No refresh or informational dialog until both the Pokemon and
            # its accepted decision are committed. A failed save may show an
            # error dialog, but never triggers a "rollback" into another save.
            success = add_pokemon_to_collection(
                new_pokemon,
                parent_window=mw,
                refresh=False,
                accept_monthly_challenge=True,
                db_manager=db,
            )
            if not _session_unchanged(db, db_token, col):
                return
            if not success:
                logger.log(
                    "error",
                    f"Failed to award {new_pokemon['name']}; keeping the previous challenge decision for a retry.",
                )
                return
            events.emit(
                "monthly_challenge",
                decision="accepted",
                individual_id=challenge_individual_id,
                restored=monthly_status == 1,
            )
            logger.log(
                "info", f"Successfully awarded {new_pokemon['name']}{shiny_text}."
            )
            _refresh_collection(parent_window=mw)
            if show_congrats and _session_unchanged(db, db_token, col):
                show_monthly_acceptance_dialog(
                    parent_window=mw, challenge_pokemon=new_pokemon
                )

        if monthly_status == 1:
            award()
            return

        if reclaim:
            choice = _monthly_challenge_info_window(
                new_pokemon,
                current_challenge.get("description", ""),
                owned_pokemon=None,
                parent_window=mw,
            )
            if not _session_unchanged(db, db_token, col):
                logger.log(
                    "warning",
                    "Discarded the manual monthly challenge decision: the Ankimon database or Anki profile changed while the window was open.",
                )
                return
            if choice is None:
                logger.log(
                    "info",
                    "User closed the manual monthly challenge window without deciding.",
                )
                return
            if choice == "accept":
                if not _session_unchanged(db, db_token, col):
                    return
                if db.get_pokemon(challenge_individual_id) is not None:
                    logger.log(
                        "info",
                        "Discarded a stale manual monthly challenge decision: the collection changed while the dialog was open.",
                    )
                    return
                award(show_congrats=False)
            return

        # Other UI (or sync) may change the decision/collection while exec()
        # runs. Keep the exact offered state so a stale prompt cannot overwrite
        # another decision or replace an owned Pokemon's progress.
        offered_state = (
            db.get_user_data("monthly_challenge_id"),
            db.get_user_data("monthly_challenge", 0),
        )
        description = current_challenge.get("description", "")
        accepted = show_monthly_challenge_dialog(
            new_pokemon, description, parent_window=mw
        )
        if not _session_unchanged(db, db_token, col):
            logger.log(
                "warning",
                "Discarded the monthly challenge decision: the Ankimon database or Anki profile changed while the dialog was open.",
            )
            return
        if db.get_user_data("rate_this") not in (True, "true"):
            logger.log(
                "info",
                "Discarded the monthly challenge decision: rating eligibility changed while the dialog was open.",
            )
            return
        current_state = (
            db.get_user_data("monthly_challenge_id"),
            db.get_user_data("monthly_challenge", 0),
        )
        if (
            current_state != offered_state
            or db.get_pokemon(challenge_individual_id) is not None
        ):
            logger.log(
                "info",
                "Discarded a stale monthly challenge decision: the decision or collection changed while the dialog was open.",
            )
            return

        if accepted:
            award()
        else:
            db.set_monthly_challenge_state(challenge_individual_id, 2)
            events.emit(
                "monthly_challenge",
                decision="rejected",
                individual_id=challenge_individual_id,
            )
            show_monthly_rejection_dialog(
                parent_window=mw, challenge_pokemon=new_pokemon
            )
            logger.log("info", f"User rejected {new_pokemon['name']}{shiny_text}.")

    try:
        db = services.db
        if db.get_user_data("rate_this") not in (True, "true"):
            logger.log(
                "info", "Monthly Pokemon check skipped: user has not rated the addon."
            )
            if reclaim:
                services.ui.notify(
                    "info",
                    "Please rate the addon before claiming a monthly challenge Pokémon.",
                )
            return
        # Captured on the main thread before the worker starts, so the
        # callback can tell whether the database was switched or the profile
        # closed under it. Every Anki profile shares the Ankimon DB, so the
        # collection object is what marks a profile session.
        db_token = db.identity_token()
        col = mw.col
        if col is None:
            return
    except Exception as e:
        logger.log(
            "error",
            f"An unexpected error occurred while starting the monthly check: {e}",
        )
        return

    pending = getattr(services, "_monthly_challenge_request", None)
    if (
        pending is not None
        and pending["db"] is db
        and pending["token"] == db_token
        and pending["col"] is col
    ):
        # A menu click during the fetch upgrades the automatic check. Once
        # processing starts, nested requests share its existing dialog.
        if pending["fetching"] and reclaim:
            pending["reclaim"] = True
        return
    # Registry storage survives module reloads. Identity-based cleanup keeps
    # an old completion from releasing a newer session's pending request.
    request = {
        "db": db,
        "token": db_token,
        "col": col,
        "reclaim": reclaim,
        "fetching": True,
    }
    services._monthly_challenge_request = request

    def release():
        if getattr(services, "_monthly_challenge_request", None) is request:
            services._monthly_challenge_request = None

    def _complete(result_data):
        try:
            request["fetching"] = False
            _process_on_main_thread(
                result_data, db, db_token, col, current_month_str, request["reclaim"]
            )
        except Exception as e:
            logger.log("error", f"Error completing monthly check: {e}")
        finally:
            release()

    try:
        logger.log("info", "Checking for monthly challenge Pokemon award.")
        now = datetime.now()
        current_month_str = f"{MONTH_NAMES[now.month - 1]} {now.year}"
        if defer:

            def on_done(future):
                try:
                    result_data = future.result()
                except Exception as e:
                    release()
                    logger.log("error", f"Error completing monthly check: {e}")
                    return
                if not _session_unchanged(db, db_token, col):
                    release()
                    return
                if request["reclaim"]:
                    _complete(result_data)
                else:
                    call_when_anki_idle(
                        lambda: _complete(result_data),
                        reason="monthly challenge notification",
                        on_cancel=release,
                    )

            run_in_background(
                lambda: _fetch_monthly_data(current_month_str),
                on_done,
                taskman=mw.taskman,
            )
        else:
            _complete(_fetch_monthly_data(current_month_str))
    except Exception as e:
        release()
        logger.log("error", f"Error starting monthly check: {e}")
