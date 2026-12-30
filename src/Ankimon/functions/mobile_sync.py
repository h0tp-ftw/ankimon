from __future__ import annotations
import random
import math
import uuid
import copy
import json
import os
import sqlite3
import time
from datetime import datetime
import threading
from contextlib import contextmanager
from typing import NamedTuple

from ..study_day import study_day_key, study_day_start
from .gift_lock import why_locked

_mobile_sync_lock = threading.Lock()


class MobileSyncBusy(RuntimeError):
    """The GUI must yield so an existing mobile operation can finish."""


@contextmanager
def mobile_sync_guard(*, wait=True):
    """Serialize mobile work without making the GUI wait for a worker.

    Bulk replay can pause until the user resumes it. Waiting for its lock on
    the GUI thread prevents that resume event from ever being delivered.
    Workers may wait normally; GUI callers must retry or display a busy result.
    """
    on_gui_thread = threading.current_thread() is threading.main_thread()
    if not _mobile_sync_lock.acquire(blocking=wait and not on_gui_thread):
        raise MobileSyncBusy(
            "Mobile battles are already running. Resume or stop the current "
            "replay, then try again."
        )
    try:
        yield
    finally:
        _mobile_sync_lock.release()


_desktop_session_revlog_ids: set[int] = set()
_desktop_session_card_ids: set[int] = set()
MOBILE_QUEUE_CAP = 10_000
# Some battles never end, such as Splash against Harden. Without a limit, one of
# them would hold back every review behind it.
AUTO_RESOLVE_TURN_LIMIT = 100


def _mobile_battle_language() -> str:
    """Short language code (jp / sp / es_latam / en / ...) for the mobile battle
    narration. Mirrors move_names._current_lang_code; never raises."""
    try:
        from ..move_names import _current_lang_code

        return _current_lang_code()
    except Exception:
        return "en"


def record_desktop_review(revlog_id: int, card_id: int = None) -> None:
    """Record a revlog.id that Ankimon handled on desktop this inter-sync interval.

    The durable record (NOT a watermark advance) keeps a mid-session restart from
    re-exposing this id as a mobile review, while an OLDER not-yet-synced mobile
    review with a lower revlog id stays detectable (advancing the watermark here
    would permanently skip that older review).

    The durable write is INLINE on purpose. Under the default single-file DB config
    (rollback journal + ``synchronous=FULL``) the INSERT+commit fsyncs, but that
    costs ~0.6 ms/answer — below per-card perceptibility, and the review-loop lag
    this repo chased (#589) was a GIL-yield issue, not this. It must NOT be deferred
    to a background daemon thread: daemon threads are killed at interpreter exit, so
    a close right after the last answer would lose those close-adjacent ids —
    exactly the ``> watermark`` reviews that would then be re-queued as phantom
    mobile battles on reopen (the very double-processing this record prevents)."""
    if revlog_id:
        _desktop_session_revlog_ids.add(revlog_id)
        try:
            from ..services import services

            db = services.db
            # Also while mobile reviews are off here. They can be switched on
            # later, or be on at a paired computer that gets this save.
            if db is not None:
                db.record_desktop_processed_review(revlog_id, card_id)
        except Exception:
            pass
    # A phone may review the very same card. Only use the coarse fallback
    # when Anki couldn't tell us the desktop review's exact ID.
    elif card_id is not None:
        _desktop_session_card_ids.add(card_id)


def get_desktop_session_revlog_ids(col=None) -> frozenset[int]:
    ids = set(_desktop_session_revlog_ids)
    # Merge the durably-recorded desktop-processed ids so a restart that cleared
    # the in-memory set can't re-expose those reviews as mobile battles.
    try:
        from ..services import services

        db = services.db
        if db is not None:
            ids |= db.get_desktop_processed_revlog_ids()
    except Exception:
        pass
    if col and _desktop_session_card_ids:
        try:
            placeholders = ",".join("?" for _ in _desktop_session_card_ids)
            rows = col.db.list(
                f"SELECT id FROM revlog WHERE cid IN ({placeholders})",
                *list(_desktop_session_card_ids),
            )
            for r_id in rows:
                ids.add(r_id)
        except Exception:
            pass
    return frozenset(ids)


def clear_desktop_session() -> None:
    _desktop_session_revlog_ids.clear()
    _desktop_session_card_ids.clear()


class TempTracker:
    def __init__(self, total_reviews: int):
        self.total_reviews = total_reviews
        self.pokemon_encounter = 0
        self.cards_battle_round = 0

    def get_total_reviews(self) -> int:
        return self.total_reviews


def _get_team_max_level(team_clones: list, db, settings_obj, main_pokemon) -> int:
    """Get the maximum level of any companion in the team, including inactive ones.

    This ensures that activating or deactivating a companion does not shift the
    encounter generation level (and thus the seed/pool of valid wild species).
    """
    levels = []
    for c in team_clones:
        lvl = getattr(c, "level", None)
        if lvl is not None and isinstance(lvl, (int, float)):
            levels.append(int(lvl))

    inactive = (
        settings_obj.get("mobile.inactive_companions", []) if settings_obj else []
    )
    if inactive and db is not None:
        # Fast path: fetch every inactive companion in a single query. If the
        # batched read fails for any reason, fall through to per-id accessor reads
        # below so a partial failure never drops every level.
        use_fallback = False
        try:
            placeholders = ",".join("?" for _ in inactive)
            cursor = db.execute(
                f"SELECT data FROM captured_pokemon WHERE individual_id IN ({placeholders})",
                inactive,
            )
            for row in cursor.fetchall():
                data = db._deobfuscate(row["data"])
                if data:
                    lvl = data.get("level")
                    if lvl is not None:
                        levels.append(int(lvl))
        except Exception:
            use_fallback = True

        if use_fallback or not levels:
            for ind_id in inactive:
                try:
                    pdata = db.get_pokemon(ind_id)
                    if pdata:
                        lvl = pdata.get("level")
                        if lvl is not None:
                            levels.append(int(lvl))
                except Exception:
                    pass

    if levels:
        return max(levels)

    if main_pokemon:
        lvl = getattr(main_pokemon, "level", 5)
        if isinstance(lvl, (int, float)):
            return int(lvl)

    return 5


def _parse_cards_per_round(settings_obj) -> tuple[int, int]:
    """Reads settings_obj.get('battle.cards_per_round', 2) and returns (cards_per_round, cpr_split)."""
    cards_per_round = 2
    if settings_obj:
        try:
            cpr = settings_obj.get("battle.cards_per_round", 2)
            if isinstance(cpr, int):
                cards_per_round = cpr
            elif isinstance(cpr, str):
                if "-" in cpr:
                    parts = cpr.split("-")
                    cards_per_round = int(sum(map(int, parts)) / len(parts))
                else:
                    try:
                        cards_per_round = int(cpr)
                    except ValueError:
                        cards_per_round = 2
        except Exception:
            cards_per_round = 2
    # Clamp to >= 1. The int-branch guard that both settings UIs apply
    # (settings_window.py / settings_schema._coerce_cards_per_round: `1 if
    # value == 0 else value`) only covers the plain-int case, so a range string
    # whose average truncates to 0 (e.g. "0-0" / "0-1") would otherwise leak a
    # cards_per_round of 0 here and later ZeroDivide (encounter_idx math,
    # avg_reviews_per_encounter, seed_idx) at the mobile-sync entry point.
    if not isinstance(cards_per_round, int) or cards_per_round < 1:
        cards_per_round = 1
    cpr_split = cards_per_round
    return cards_per_round, cpr_split


# Anki revlog review kind. 0 is learning, which covers a new card's first
# answer and every learning step. Relearning is 2 and is not included.
_REVLOG_LEARNING = 0
_MULTIPLIER_POINTS = {1: 0, 2: 5, 3: 10, 4: 20}


def _ignore_learning_cards(settings_obj) -> bool:
    if settings_obj is None:
        return False
    try:
        return bool(settings_obj.get("battle.ignore_learning_cards", False))
    except Exception:
        return False


def _mobile_review_grade(review):
    return {1: "again", 2: "hard", 3: "good", 4: "easy"}.get(
        ease_for_multiplier(review, False)
    )


def ease_for_multiplier(review, ignore_learning: bool) -> int:
    """Ease that feeds the battle-damage multiplier.

    The stored ease is left as the button the user pressed. When Ignore
    Learning Cards is on, a learning revlog row (type 0) contributes Good
    (ease 3) instead.
    """
    ease = 3
    review_type = None
    if isinstance(review, dict):
        raw_ease = review.get("ease")
        if raw_ease:
            ease = raw_ease
        review_type = review.get("review_type")
        if review_type is None:
            review_type = review.get("type")
    try:
        ease = int(ease)
    except (TypeError, ValueError):
        ease = 3
    if ignore_learning:
        try:
            if int(review_type) == _REVLOG_LEARNING:
                return 3
        except (TypeError, ValueError):
            pass
    return ease


def _mobile_turn_moves(companion, enemy, state, mutator_full_reset, multiplier):
    from ..move_names import normalize_move_id
    from ..poke_engine_hooks import locked_in_moves, pending_two_turn_moves
    from .pokedex_functions import _load_moves_cache
    from .ramping_moves import break_hit_streak

    def pick_move(pokemon, forced):
        if forced:
            return forced
        attacks = getattr(pokemon, "attacks", None)
        if isinstance(attacks, (list, tuple)) and attacks:
            move = random.choice(attacks)
            # There is no adjacent ally in a singles battle. Keep the
            # no-effect turn and random draw without the engine error dialog.
            if (
                _load_moves_cache().get(normalize_move_id(move), {}).get("target")
                != "adjacentAlly"
            ):
                return move
        return "splash"

    user_forced, enemy_forced = pending_two_turn_moves(
        state, companion, mutator_full_reset
    )
    if state is not None and multiplier >= 1:
        # Desktop's wild Pokémon sits out a correct answer, which ends its Rollout.
        # Mobile's attacks every turn, so end the chain here and let it pick afresh.
        break_hit_streak(state.opponent)
    user_locked, enemy_locked = locked_in_moves(
        state, companion, enemy, mutator_full_reset
    )
    return (
        pick_move(companion, user_forced or user_locked),
        pick_move(enemy, enemy_forced or enemy_locked),
    )


def multiplier_from_reviews(reviews, settings_obj) -> float:
    """Same points scale as the desktop tracker (Again 0, Hard 5, Good 10, Easy 20)."""
    ignore = _ignore_learning_cards(settings_obj)
    total_points = sum(
        _MULTIPLIER_POINTS.get(ease_for_multiplier(review, ignore), 10)
        for review in reviews
    )
    max_points = 10.0 * len(reviews)
    return total_points / max_points if max_points > 0 else 1.0


def _xp_share_split(
    earned_xp: int, earner_id, settings_obj, db=None
) -> tuple[int, dict]:
    """Split one companion's battle XP under XP Share.

    Mirrors desktop's ``trainer_functions.xp_share_gain_exp`` — two modes,
    picked by ``trainer.xp_share_mode`` (default "classic"):

    * "classic": one chosen holder (``trainer.xp_share``) splits ``earned_xp``
      50/50 with the earner — both are reduced.
    * "oras": the earner keeps its FULL xp, and EVERY other Pokémon on the
      active team also earns that same full amount — no holder to choose.

    Returns ``(xp_kept_by_earner, {target_id: xp_for_target, ...})``. The
    targets dict is empty when there's nothing to share (XP-Share unset,
    no positive XP, or — classic only — the holder is the earner itself, no
    longer exists or is a locked gift).
    """
    if earned_xp <= 0:
        return earned_xp, {}

    mode = (
        settings_obj.get("trainer.xp_share_mode", "classic")
        if settings_obj
        else "classic"
    )

    if mode == "oras":
        if db is None:
            return earned_xp, {}
        try:
            team_rows = db.get_team() or []
        except Exception:
            team_rows = []
        targets = {}
        for row in team_rows:
            ind_id = row.get("individual_id")
            if not ind_id or str(ind_id) == str(earner_id):
                continue
            targets[ind_id] = earned_xp
        return earned_xp, targets

    # --- classic mode ---
    xp_share_id = settings_obj.get("trainer.xp_share") if settings_obj else None
    if not xp_share_id or str(xp_share_id) == str(earner_id):
        return earned_xp, {}
    if db is not None:
        holder = db.get_pokemon(xp_share_id)
        if holder is None or why_locked(holder, db):
            return earned_xp, {}  # It is gone, or the player can't use it yet.
    share_half = int(earned_xp * 0.5)
    return earned_xp - share_half, {xp_share_id: share_half}


def _trainer_xp_for_tier(tier, settings) -> int:
    """Trainer XP for a defeated tier.

    A Pokémon can hold several tiers (a Paradox Legendary is "Paradox,
    Legendary"); it pays the rarest tier's reward, exactly like the
    single-tier values did before overlap existed.
    """
    from ..pyobj.trainer_card import POKEMON_TIERS
    from ..utils import split_tiers

    xp = max(
        (POKEMON_TIERS.get(name.lower(), 10) for name in split_tiers(tier)),
        default=10,
    )
    return (
        int(xp * 0.5)
        if settings and settings.get("controls.allow_to_choose_moves")
        else int(xp)
    )


class MobileReviewDay(NamedTuple):
    start: datetime
    desktop_reviews: int


def capture_mobile_review_day(db, tracker, day_cutoff=None) -> MobileReviewDay:
    """Capture the study day and desktop-only review count before dispatch."""
    day_start = study_day_start(day_cutoff)
    initial_reviews = (
        tracker.get_total_reviews(day_start)
        if tracker and threading.current_thread() is threading.main_thread()
        else 0
    )
    try:
        if db and initial_reviews:
            cutoff_ms = int(day_start.timestamp() * 1000)

            # Subtract all mobile reviews done today (both resolved and unresolved)
            # to get today's desktop-only baseline.
            cursor = db.execute(
                "SELECT COUNT(*) FROM pending_mobile_battles WHERE revlog_id >= ?",
                (cutoff_ms,),
            )
            row = cursor.fetchone()
            mobile_reviews_today = row[0] if row else 0

            initial_reviews = max(0, initial_reviews - mobile_reviews_today)
    except Exception:
        pass
    return MobileReviewDay(day_start, initial_reviews)


def _generate_encounter(
    level: int,
    tracker,
    collected_ids=None,
    settings_obj=None,
    pokedex_cache=None,
    trainer_card=None,
    main_pokemon=None,
) -> dict | None:
    """Generates a random wild Pokémon encounter."""
    from .encounter_functions import generate_random_pokemon
    from .. import utils

    # Pass the trainer/main levels explicitly so the tier roll matches desktop
    # play without touching encounter_functions' module globals (a worker thread
    # swapping those under the GUI thread would race desktop encounters).
    trainer_level = getattr(trainer_card, "level", None)
    main_level = getattr(main_pokemon, "level", None)

    if collected_ids is None:
        try:
            collected_ids = set(utils.load_collected_pokemon_ids())
        except Exception:
            collected_ids = set()

    orig_load_ids = utils.load_collected_pokemon_ids
    utils.load_collected_pokemon_ids = lambda: collected_ids
    try:
        res = generate_random_pokemon(
            level,
            tracker,
            collected_ids=collected_ids,
            trainer_level=trainer_level,
            main_level=main_level,
        )
        (
            pkmn_name,
            pkmn_id,
            pkmn_lvl,
            ability,
            pkmn_type,
            base_stats,
            enemy_attacks,
            base_exp,
            growth_rate,
            ev,
            iv,
            gender,
            battle_status,
            battle_stats,
            pkmn_tier,
            ev_yield,
            pkmn_shiny,
            nature,
        ) = res
    except Exception:
        pkmn_name = "Pikachu"
        pkmn_id = 25
        pkmn_lvl = level
        ability = "Run Away"
        pkmn_type = ["Electric"]
        base_stats = {"hp": 35, "atk": 55, "def": 40, "spa": 50, "spd": 50, "spe": 90}
        enemy_attacks = ["Thunderbolt"]
        base_exp = 112
        growth_rate = "Medium"
        ev = {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0}
        iv = {"hp": 15, "atk": 15, "def": 15, "spa": 15, "spd": 15, "spe": 15}
        gender = "M"
        battle_status = "Fighting"
        battle_stats = {}
        pkmn_tier = "Normal"
        ev_yield = {"speed": 2}
        pkmn_shiny = False
        nature = "serious"
    finally:
        utils.load_collected_pokemon_ids = orig_load_ids

    return {
        "name": pkmn_name,
        "id": pkmn_id,
        "level": pkmn_lvl,
        "ability": ability,
        "type": pkmn_type,
        "base_stats": base_stats,
        "attacks": enemy_attacks,
        "base_experience": base_exp,
        "growth_rate": growth_rate,
        "ev": ev,
        "iv": iv,
        "gender": gender,
        "battle_status": battle_status,
        "battle_stats": battle_stats,
        "tier": pkmn_tier,
        "ev_yield": ev_yield,
        "shiny": pkmn_shiny,
        "nature": nature,
    }


def _normalize_ev_yield(raw: dict) -> dict:
    """Renames EV keys and returns the normalized dict."""
    if not raw:
        return {}
    mapping = {
        "attack": "atk",
        "defense": "def",
        "special-attack": "spa",
        "special-defense": "spd",
        "speed": "spe",
    }
    return {mapping.get(k.lower(), k.lower()): v for k, v in raw.items()}


def _heal_to_full(p) -> None:
    """Restore a companion clone to full HP and clear its battle bonuses.

    Run after every resolved encounter so each encounter begins with the
    companion at full health — exactly the way manual replay behaves (it reloads
    the team fresh on every call). Without this heal, damage carries across
    encounters, so battle length (and therefore the encounter count and the seed
    of every subsequent encounter) starts to depend on how many companions are
    active and on the odd/even fainting-revival cycle, and the preview /
    auto-resolve / manual-replay sequences drift apart.
    """
    if p is None:
        return
    max_hp_val = getattr(p, "max_hp", 100)
    if isinstance(max_hp_val, (int, float)):
        p.hp = max_hp_val
        if hasattr(p, "current_hp"):
            p.current_hp = max_hp_val
    try:
        p.reset_bonuses()
    except Exception:
        pass


def detect_mobile_reviews(
    col, watermark_ms: int, desktop_revlog_ids: frozenset[int]
) -> list[dict]:
    """
    Returns revlog rows that are:
    - Newer than watermark_ms
    - type IN (0, 1, 2, 3) — learn, review, relearn, cram (matches desktop Ankimon behavior)
    - NOT in desktop_revlog_ids (i.e., NOT already handled by Ankimon on desktop)
    """
    rows = col.db.all(
        """
        SELECT id, cid, ease, time, type
        FROM revlog
        WHERE id > ?
          AND type IN (0, 1, 2, 3)
        ORDER BY id ASC
        """,
        watermark_ms,
    )
    return [
        {"id": r[0], "cid": r[1], "ease": r[2], "time": r[3], "type": r[4]}
        for r in rows
        if r[0] not in desktop_revlog_ids
    ]


# Residual known edge (deliberately NOT auto-recovered): a mobile review can sync
# in with a revlog id OLDER than the desktop's latest review, so it lands at or
# below the monotonic watermark and the ``id > watermark`` detector above never
# sees it. Registering the post-sync hook (setup_ankimon_sync_hooks) makes the
# watermark advance AFTER a sync rather than speculatively, which shrinks this
# window; the remainder is benign (a few reviews just don't become battles).
# It is NOT closed by scanning below the watermark, because that window also
# contains ordinary desktop reviews Ankimon already battled and there is no
# durable record that reliably distinguishes them (desktop_processed_reviews is
# pruned as the watermark advances) — such a scan would re-queue already-credited
# desktop reviews as phantom mobile battles (double XP). A safe recovery would
# require a durable, age-pruned processed-review ledger; left as future work.


def process_mobile_reviews_after_sync(col, ankimon_db, settings_obj, logger) -> int:
    """
    Full post-sync pipeline:
    1. Read watermark from DB
    2. Diff revlog against session set
    3. Apply system cap (MOBILE_QUEUE_CAP)
    4. Queue new mobile battles (INSERT OR IGNORE)
    5. Advance watermark to max(revlog.id) right now
    6. Clear session set
    Returns count of newly queued battles.
    """
    if not settings_obj.get("mobile.enabled", True):
        return 0

    try:
        from ..save_import import rebase_after_import

        rebase_after_import(ankimon_db, col)
        watermark = ankimon_db.get_mobile_watermark()
        desktop_ids = get_desktop_session_revlog_ids()

        all_mobile = detect_mobile_reviews(col, watermark, desktop_ids)

        # Apply cap — take the MOST RECENT N (highest revlog IDs). The dropped
        # oldest reviews are permanently discarded (the watermark advances past
        # them below), so this must NOT be silent: surface a user-visible
        # warning, not just an info log line.
        if len(all_mobile) > MOBILE_QUEUE_CAP:
            discarded = len(all_mobile) - MOBILE_QUEUE_CAP
            msg = (
                f"Mobile sync: {len(all_mobile)} new reviews exceed the "
                f"{MOBILE_QUEUE_CAP} system cap — the {discarded} oldest were "
                f"discarded and will not become mobile battles."
            )
            try:
                logger.log_and_showinfo("warning", msg)
            except Exception:
                logger.log("warning", msg)
            all_mobile = all_mobile[-MOBILE_QUEUE_CAP:]  # list is ASC, so take tail
        else:
            logger.log("info", f"Mobile sync: {len(all_mobile)} reviews found.")

        newly_queued = ankimon_db.queue_mobile_battles(all_mobile)

        # Advance watermark to max revlog.id in the collection right now
        new_watermark = col.db.scalar("SELECT MAX(id) FROM revlog") or watermark
        ankimon_db.set_mobile_watermark(new_watermark)

        # Clear session set — next inter-sync interval starts fresh
        clear_desktop_session()

        return newly_queued

    except Exception as e:
        logger.log("error", f"Mobile sync error: {e}")
        return 0


def unused_grades(col, counts, *, days=30) -> list:
    """Hard (2) and Easy (4), if the player leaves them out.

    Some players only press Again and Good. A grade counts as unused if none
    wait in the queue (``counts``) and Anki's log has none in the last ``days``.
    With no recent reviews there is nothing to judge by, so none is unused.
    """
    absent = [ease for ease in (2, 4) if not counts.get(str(ease))]
    if not absent:
        return []
    since = int((time.time() - days * 86400) * 1000)
    recent = set(
        col.db.list("SELECT DISTINCT ease FROM revlog WHERE id > ? AND ease > 0", since)
    )
    return [ease for ease in absent if recent and ease not in recent]


RARE_KINDS = ("legendary", "mythical", "ultra", "mega", "gmax", "paradox", "regional")


def mobile_auto_battle(settings_obj) -> int:
    """How Auto-Resolve All treats a wild Pokémon, as in ``battle.automatic_battle``.

    The Mobile & Web Reviews page keeps its own choice, so changing it there
    never changes desktop battles. Until then it follows the battle setting.
    """
    if not settings_obj:
        return 3
    own = settings_obj.get("mobile.automatic_battle")
    if type(own) is int and own in (1, 2, 3):
        return own
    try:
        return int(settings_obj.get("battle.automatic_battle", 3))
    except (TypeError, ValueError):
        return 3


def mobile_rare_catches(settings_obj) -> set:
    """The rare kinds that Auto-Resolve All always catches.

    The page has one switch. On means the kinds picked in Settings, or all of
    them if none is picked there.
    """
    if not settings_obj:
        return set(RARE_KINDS)
    picked = {
        kind
        for kind in RARE_KINDS
        if settings_obj.get(f"battle.auto_catch_{kind}", True)
    }
    own = settings_obj.get("mobile.auto_catch_rare")
    if own is False:
        return set()
    return picked or (set(RARE_KINDS) if own is True else picked)


def load_active_team_clones(ankimon_db, settings_obj, main_pokemon_fallback) -> list:
    """
    Load the current team from DB, filter out inactive companions, and return
    a list of deep-cloned PokemonObject instances healed to full HP.

    Returns a non-empty list. Falls back to [clone(main_pokemon_fallback)] if:
    - The team table is empty
    - None of the team members can be hydrated into PokemonObjects
    - All team members are in the inactive list
    """
    from ..pyobj.pokemon_obj import PokemonObject

    clones = []
    if ankimon_db is not None:
        try:
            team_rows = ankimon_db.get_team()
            inactive = (
                set(settings_obj.get("mobile.inactive_companions", []))
                if settings_obj
                else set()
            )
            active_ids = [
                t.get("individual_id")
                for t in team_rows
                if t.get("individual_id") and t.get("individual_id") not in inactive
            ]
            if active_ids:
                # Active teams are small (a handful at most), so load each member
                # via the DB accessor rather than hand-rolling batched SQL —
                # get_pokemon performs the same deobfuscation internally.
                for ind_id in active_ids:
                    data = ankimon_db.get_pokemon(ind_id)
                    if not data:
                        continue
                    try:
                        clones.append(PokemonObject(**data))
                    except Exception as e:
                        try:
                            from ..services import services

                            if services.logger:
                                services.logger.log(
                                    "warning",
                                    f"load_active_team_clones: skipping {ind_id}: {e}",
                                )
                        except Exception:
                            pass
        except Exception:
            pass

    def make_safe_clone(p):
        p_clone = copy.copy(p)
        if hasattr(p, "base_stats") and isinstance(p.base_stats, dict):
            p_clone.base_stats = copy.deepcopy(p.base_stats)
        if hasattr(p, "ev") and isinstance(p.ev, dict):
            p_clone.ev = copy.deepcopy(p.ev)
        if hasattr(p, "iv") and isinstance(p.iv, dict):
            p_clone.iv = copy.deepcopy(p.iv)
        if hasattr(p, "attacks") and isinstance(p.attacks, list):
            p_clone.attacks = copy.deepcopy(p.attacks)
        if hasattr(p, "stat_stages") and isinstance(p.stat_stages, dict):
            p_clone.stat_stages = copy.deepcopy(p.stat_stages)
        if hasattr(p, "volatile_status") and isinstance(p.volatile_status, (set, list)):
            p_clone.volatile_status = set(p.volatile_status)
        return p_clone

    def heal_clone(p):
        p_clone = make_safe_clone(p)

        max_hp_val = getattr(p_clone, "max_hp", 100)
        if isinstance(max_hp_val, (int, float)):
            p_clone.hp = max_hp_val
            if hasattr(p_clone, "current_hp"):
                p_clone.current_hp = max_hp_val
            if hasattr(p_clone, "reset_bonuses"):
                try:
                    p_clone.reset_bonuses()
                except Exception:
                    pass
        return p_clone

    if not clones and main_pokemon_fallback is not None:
        fb = main_pokemon_fallback
        fb_copy = make_safe_clone(fb)
        clones = [fb_copy]

    return [heal_clone(c) for c in clones]


def _companion_details(companion):
    """Snapshot the selected battler for replay, rewards and history."""
    return {
        "companion_id": companion.individual_id,
        "companion_name": companion.display_name,
        "companion_level": companion.level,
        "companion_shiny": bool(companion.shiny),
        "companion_gift": bool(companion.gift_id),
    }


def select_best_companion(team_clones: list, enemy_pokemon) -> object:
    """
    Pick the team member with the highest estimated damage output against this enemy.

    Per move: Base Power * Stat (Atk or Sp.Atk by category) * type effectiveness vs
    the enemy * STAB. EDO (Estimated Damage Output) is the average of those move
    scores. The final score is EDO * Speed -- HP is intentionally excluded so a
    low-HP-but-strong companion isn't passed over. Ties break on Speed, then level.
    Fainted members are skipped; if the whole team has fainted they are revived first.
    """
    from ..business import _load_type_chart
    from .pokedex_functions import _load_moves_cache

    if not team_clones:
        return None

    try:
        moves_data = _load_moves_cache() or {}
    except Exception:
        moves_data = {}

    def get_real_move_effectiveness(move: dict, defender_types: list[str]) -> float:
        move_type = move.get("type", "Normal")
        chart = _load_type_chart()
        if not chart:
            from ..business import type_compatibility_multiplier

            return type_compatibility_multiplier([move_type], defender_types)
        if not move_type or not defender_types:
            return 1.0
        mult = 1.0
        atk_row = chart.get(move_type.capitalize())
        if not atk_row:
            return 1.0
        # Showdown's per-type override lets Nihil Light hit Fairy and
        # Thousand Arrows hit Flying. The other defending type still counts.
        override = move.get("ignoreImmunity")
        bypass_immunity = isinstance(override, dict) and override.get(move_type)
        for dfn in defender_types:
            val = atk_row.get(dfn.capitalize())
            if val == 0 and bypass_immunity:
                continue
            if val is not None:
                mult *= float(val)
        return mult

    def get_hp_safe(c):
        val = getattr(c, "hp", 100)
        return float(val) if isinstance(val, (int, float)) else 100.0

    def get_max_hp_safe(c):
        val = getattr(c, "max_hp", None) or getattr(c, "hp", 100)
        return float(val) if isinstance(val, (int, float)) else 100.0

    # Revive all if the whole team has fainted
    all_fainted = all(get_hp_safe(c) <= 0 for c in team_clones)
    if all_fainted:
        for c in team_clones:
            max_hp = get_max_hp_safe(c)
            c.hp = max_hp
            if hasattr(c, "current_hp"):
                c.current_hp = max_hp
            if hasattr(c, "reset_bonuses"):
                try:
                    c.reset_bonuses()
                except Exception:
                    pass

    enemy_type = getattr(enemy_pokemon, "type", ["Normal"])

    best_clone = None
    best_score = -1.0

    for c in team_clones:
        hp = get_hp_safe(c)
        if hp <= 0:
            continue  # Skip fainted

        stats = getattr(c, "stats", {}) or {}
        atk = float(stats.get("atk", 10) or 10)
        spa = float(stats.get("spa", 10) or 10)
        spe = float(stats.get("spe", 10) or 10)

        c_type = getattr(c, "type", ["Normal"])

        # Retrieve moves
        moves = getattr(c, "attacks", None)
        if not moves and hasattr(c, "to_dict"):
            try:
                moves = c.to_dict().get("attacks", [])
            except Exception:
                moves = []
        if not moves:
            moves = getattr(c, "moves", [])
        if not moves:
            moves = ["Tackle"]

        move_scores = []
        for move_name in moves:
            if not move_name or not isinstance(move_name, str):
                continue

            # Retrieve move details from cache
            move = moves_data.get(move_name.lower())
            if not move:
                move = moves_data.get(move_name.replace(" ", "").lower())
            if not move:
                move = moves_data.get(move_name.replace("-", "").lower())
            if not move:
                move = moves_data.get("tackle") or {}

            bp = float(move.get("basePower", 0) or 0)
            category = move.get("category", "Physical")
            move_type = move.get("type", "Normal")

            if category == "Status" or bp == 0:
                move_scores.append(0.0)
                continue

            stat_val = spa if category == "Special" else atk

            # Move type compatibility against the enemy (multiplied for dual types, real multipliers)
            move_type_mult = get_real_move_effectiveness(move, enemy_type)

            # STAB (1.5x if move matches companion's type)
            stab = 1.5 if move_type in c_type else 1.0

            move_scores.append(bp * stat_val * move_type_mult * stab)

        # Average EDO culmination across all active moves
        if move_scores:
            culminated_edo = sum(move_scores) / len(move_scores)
        else:
            culminated_edo = max(atk, spa) * 40.0

        # Final score is EDO (tie breaks on Speed, then level)
        score = culminated_edo

        if score > best_score:
            best_score = score
            best_clone = c
        elif score == best_score and best_clone is not None:
            # Tie breaker: prefer higher speed, then higher level
            c_spe = float(stats.get("spe", 10) or 10)
            bc_stats = getattr(best_clone, "stats", {}) or {}
            bc_spe = float(bc_stats.get("spe", 10) or 10)
            if c_spe > bc_spe:
                best_clone = c
            elif c_spe == bc_spe:
                if getattr(c, "level", 0) > getattr(best_clone, "level", 0):
                    best_clone = c

    if best_clone is None:
        best_clone = team_clones[0]

    return best_clone


def _encounter_count(db, cards_per_round, resolved_count=None):
    """Previews and cancelled runs must never initialize the counter."""
    if db is not None:
        row = db.execute(
            "SELECT value FROM metadata WHERE key = 'mobile_resolved_encounters_count'"
        ).fetchone()
        if row is not None:
            return int(row[0])
        if resolved_count is None:
            resolved_count = db.execute(
                "SELECT COUNT(*) FROM pending_mobile_battles WHERE resolved = 1"
            ).fetchone()[0]
    return resolved_count // cards_per_round


def _save_encounter_count(conn, count):
    conn.execute(
        "INSERT OR REPLACE INTO metadata (key, value) VALUES ('mobile_resolved_encounters_count', ?)",
        (str(count),),
    )


PENDING_MOBILE_ENCOUNTER_KEY = "pending_mobile_encounter"
_PENDING_ENCOUNTER_BASE_STATS = ("hp", "atk", "def", "spa", "spd", "spe")
_PENDING_ENCOUNTER_OPTIONAL_FIELDS = ("mega", "special_form")


def _is_plain_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _review_seed_id(review) -> int | None:
    if not isinstance(review, dict):
        return None
    val = review.get("revlog_id") or review.get("id")
    return int(val) if _is_plain_int(val) else None


def _valid_base_experience(value, level: int) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
        return False
    try:
        return math.isfinite(value * level)
    except OverflowError:
        return False


def _serialize_rng_state(state) -> list | None:
    if not isinstance(state, (tuple, list)) or len(state) != 3:
        return None
    version, mt_state, gauss_next = state
    if not _is_plain_int(version) or version != 3:
        return None
    if not isinstance(mt_state, (tuple, list)) or len(mt_state) != 625:
        return None
    if not all(_is_plain_int(x) for x in mt_state):
        return None
    if gauss_next is not None and (
        isinstance(gauss_next, bool)
        or not isinstance(gauss_next, (int, float))
        or not math.isfinite(gauss_next)
    ):
        return None
    return [
        int(version),
        [int(x) for x in mt_state],
        None if gauss_next is None else float(gauss_next),
    ]


def _deserialize_rng_state(raw):
    serialized = _serialize_rng_state(raw)
    if serialized is None:
        return None
    mt_state = serialized[1]
    if not (0 <= mt_state[-1] <= 624):
        return None
    if not all(0 <= x <= 0xFFFFFFFF for x in mt_state[:-1]):
        return None
    return (serialized[0], tuple(mt_state), serialized[2])


def _serialize_pending_encounter(
    enemy, *, first_review_id: int | None = None, rng_state=None
) -> dict:
    """Build a plain JSON-serialisable snapshot of an unfinished wild encounter."""
    max_hp = getattr(enemy, "max_hp", None)
    hp = getattr(enemy, "hp", None)
    if hp is None:
        hp = getattr(enemy, "current_hp", None)
    if isinstance(hp, bool) or not isinstance(hp, (int, float)):
        hp = (
            max_hp
            if not isinstance(max_hp, bool) and isinstance(max_hp, (int, float))
            else 1
        )
    hp_int = int(hp)
    if not isinstance(max_hp, bool) and isinstance(max_hp, (int, float)):
        max_hp_int = max(1, int(max_hp))
        hp_int = max(1, min(hp_int, max_hp_int))
    else:
        max_hp_int = max(1, hp_int)
        hp_int = max(1, hp_int)

    def _plain_dict(val):
        return {str(k): v for k, v in val.items()} if isinstance(val, dict) else {}

    def _plain_list(val):
        return list(val) if isinstance(val, (list, tuple, set)) else []

    snapshot = {
        "name": str(getattr(enemy, "name", "")),
        "id": int(getattr(enemy, "id", 0)),
        "level": int(getattr(enemy, "level", 1)),
        "ability": getattr(enemy, "ability", None),
        "type": _plain_list(getattr(enemy, "type", [])),
        "base_stats": _plain_dict(getattr(enemy, "base_stats", {})),
        "attacks": _plain_list(getattr(enemy, "attacks", [])),
        "base_experience": getattr(enemy, "base_experience", 0),
        "growth_rate": getattr(enemy, "growth_rate", "medium-fast"),
        "ev": _plain_dict(getattr(enemy, "ev", {})),
        "iv": _plain_dict(getattr(enemy, "iv", {})),
        "gender": getattr(enemy, "gender", "N"),
        "nature": getattr(enemy, "nature", "serious"),
        "battle_status": getattr(enemy, "battle_status", "Fighting"),
        "tier": getattr(enemy, "tier", "Normal"),
        "ev_yield": _plain_dict(getattr(enemy, "ev_yield", {})),
        "shiny": bool(getattr(enemy, "shiny", False)),
        "individual_id": str(getattr(enemy, "individual_id", "") or uuid.uuid4()),
        "current_hp": hp_int,
        "remaining_hp": hp_int,
        "max_hp": max_hp_int,
    }
    for field in _PENDING_ENCOUNTER_OPTIONAL_FIELDS:
        if hasattr(enemy, field):
            val = getattr(enemy, field)
            if val is not None:
                snapshot[field] = val
    if _is_plain_int(first_review_id):
        snapshot["first_review_id"] = int(first_review_id)
    if rng_state is not None:
        serialized_rng = _serialize_rng_state(rng_state)
        if serialized_rng is not None:
            snapshot["rng_state"] = serialized_rng
    json.dumps(snapshot, allow_nan=False)
    return snapshot


def _load_pending_encounter(
    db, *, first_review_id: int | None = None, logger=None
) -> dict | None:
    """Load and validate a saved unfinished mobile encounter without deleting it."""
    if db is None:
        return None
    try:
        data = db.get_user_data(PENDING_MOBILE_ENCOUNTER_KEY, None)
    except Exception as error:
        if logger:
            logger.log("warning", f"Could not load unfinished mobile battle: {error}")
        return None
    if not isinstance(data, dict):
        return None
    saved_review_id = data.get("first_review_id")
    if saved_review_id is not None and not _is_plain_int(saved_review_id):
        return None
    if saved_review_id != first_review_id:
        return None
    name = data.get("name")
    pkmn_id = data.get("id")
    level = data.get("level")
    if not isinstance(name, str) or not name:
        return None
    if not _is_plain_int(pkmn_id) or pkmn_id <= 0:
        return None
    if not _is_plain_int(level) or level < 1:
        return None
    base_stats = data.get("base_stats")
    if not isinstance(base_stats, dict) or not all(
        _is_plain_int(base_stats.get(s)) and base_stats[s] > 0
        for s in _PENDING_ENCOUNTER_BASE_STATS
    ):
        return None
    for spread in ("ev", "iv"):
        values = data.get(spread)
        if values is None:
            continue
        if not isinstance(values, dict) or not all(
            _is_plain_int(v) and v >= 0
            for s, v in values.items()
            if s in _PENDING_ENCOUNTER_BASE_STATS
        ):
            return None
    ability = data.get("ability")
    if ability is not None and not isinstance(ability, str):
        return None
    current_hp = data.get("current_hp")
    if not _is_plain_int(current_hp) or current_hp <= 0:
        return None
    max_hp = data.get("max_hp")
    if max_hp is not None and (not _is_plain_int(max_hp) or max_hp < 1):
        return None
    base_experience = data.get("base_experience", 0)
    if not _valid_base_experience(base_experience, level):
        return None
    ev_yield = data.get("ev_yield", {})
    if not isinstance(ev_yield, dict) or not all(
        _is_plain_int(v) and v >= 0 for v in ev_yield.values()
    ):
        return None
    for str_field in (
        "gender",
        "nature",
        "growth_rate",
        "tier",
        "battle_status",
        "individual_id",
    ):
        val = data.get(str_field)
        if val is not None and not isinstance(val, str):
            return None
    if "shiny" in data and not isinstance(data.get("shiny"), bool):
        return None
    try:
        from ..poke_engine_hooks import is_engine_move, is_engine_type
    except Exception:
        return None
    types = data.get("type")
    if not isinstance(types, list) or not types:
        return None
    if not all(isinstance(t, str) and is_engine_type(t) for t in types):
        return None
    attacks = data.get("attacks")
    if not isinstance(attacks, list) or not attacks:
        return None
    if not all(isinstance(m, str) and is_engine_move(m) for m in attacks):
        return None
    validated = dict(data)
    validated["base_stats"] = dict(base_stats)
    validated["type"] = list(types)
    validated["attacks"] = list(attacks)
    validated["base_experience"] = base_experience
    validated["ev_yield"] = dict(ev_yield)
    validated["ev"] = (
        dict(data["ev"])
        if isinstance(data.get("ev"), dict)
        else {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0}
    )
    validated["iv"] = (
        dict(data["iv"])
        if isinstance(data.get("iv"), dict)
        else {"hp": 15, "atk": 15, "def": 15, "spa": 15, "spd": 15, "spe": 15}
    )
    if "rng_state" in data and data.get("rng_state") is not None:
        rng_state = _deserialize_rng_state(data.get("rng_state"))
        if rng_state is None:
            return None
        validated["rng_state"] = rng_state
    else:
        validated.pop("rng_state", None)
    return validated


def _restore_pending_enemy(saved: dict):
    """Hydrate a validated pending encounter dict into a PokemonObject with saved HP."""
    from ..pyobj.pokemon_obj import PokemonObject

    enemy = PokemonObject(
        type=saved["type"],
        name=saved["name"],
        id=saved["id"],
        shiny=bool(saved.get("shiny", False)),
        level=saved["level"],
        ability=saved.get("ability"),
        gender=saved.get("gender") or "N",
        growth_rate=saved.get("growth_rate") or "medium-fast",
        captured_date=None,
        tier=saved.get("tier") or "Normal",
        individual_id=saved.get("individual_id") or str(uuid.uuid4()),
        base_stats=saved["base_stats"],
        attacks=saved["attacks"],
        base_experience=saved.get("base_experience", 0),
        ev=saved["ev"],
        iv=saved["iv"],
        battle_status=saved.get("battle_status") or "Fighting",
        ev_yield=saved["ev_yield"],
        nature=saved.get("nature") or "serious",
    )
    for field in _PENDING_ENCOUNTER_OPTIONAL_FIELDS:
        if field in saved:
            setattr(enemy, field, saved[field])
    max_hp_val = getattr(enemy, "max_hp", saved.get("max_hp", saved["current_hp"]))
    if (
        isinstance(max_hp_val, bool)
        or not isinstance(max_hp_val, (int, float))
        or max_hp_val < 1
    ):
        max_hp_val = max(1, int(saved.get("max_hp", saved["current_hp"])))
    # Unfinished reviews remain pending in the queue and replay deterministically
    # from turn 1 (#1451), so restore the locked wild Pokémon at starting max_hp
    # (never pre-subtracting remaining_hp, which would re-apply prior damage on
    # repeated preview()/resolve_all() calls).
    start_hp = max(1, int(max_hp_val))
    enemy.hp = start_hp
    if hasattr(enemy, "current_hp"):
        enemy.current_hp = start_hp
    return enemy


def _save_pending_encounter(
    db,
    enemy,
    *,
    first_review_id: int | None = None,
    rng_state=None,
    conn=None,
    logger=None,
) -> bool:
    """Persist an unfinished mobile battle without ever crashing the battle."""
    if db is None or enemy is None:
        return False
    try:
        snapshot = _serialize_pending_encounter(
            enemy, first_review_id=first_review_id, rng_state=rng_state
        )
        if conn is not None:
            conn.execute("SAVEPOINT pending_mobile_encounter_sp")
            try:
                db._write_user_data(
                    conn.cursor(), PENDING_MOBILE_ENCOUNTER_KEY, snapshot
                )
            except Exception:
                try:
                    conn.execute("ROLLBACK TO SAVEPOINT pending_mobile_encounter_sp")
                    conn.execute("RELEASE SAVEPOINT pending_mobile_encounter_sp")
                except Exception:
                    pass
                raise
            conn.execute("RELEASE SAVEPOINT pending_mobile_encounter_sp")
        else:
            with db._get_connection() as owned_conn:
                with owned_conn.cursor() as cursor:
                    db._write_user_data(cursor, PENDING_MOBILE_ENCOUNTER_KEY, snapshot)
        return True
    except Exception as error:
        if logger:
            logger.log("warning", f"Could not save unfinished mobile battle: {error}")
        return False


def _clear_pending_encounter(conn) -> None:
    """Delete any saved unfinished mobile encounter inside the caller's transaction."""
    conn.execute(
        "DELETE FROM user_data WHERE key = ?",
        (PENDING_MOBILE_ENCOUNTER_KEY,),
    )


def _seed_encounter(first_review):
    """Seed from the review that starts the encounter.

    It stays the first one waiting until the battle is saved, so the same wild
    Pokémon is still there after a pause, however many reviews arrive meanwhile.
    """
    random.seed(first_review.get("revlog_id") or first_review.get("id") or 42)


def _simulate_turn(companion, enemy, engine_state, reset, reviews, settings, tracker):
    """Use one engine path for previews and claims. A failed turn earns nothing."""
    from ..poke_engine_hooks import simulate_battle_with_poke_engine
    from .condition_evolutions import tracked_move

    multiplier = multiplier_from_reviews(reviews, settings)
    attack, counter = _mobile_turn_moves(
        companion, enemy, engine_state, reset, multiplier
    )
    has_tracker = tracker and hasattr(tracker, "multiplier")
    if has_tracker:
        original = tracker.multiplier
        tracker.multiplier = multiplier
    try:
        # Tracking changes the engine's outcome list, even for estimates.
        result = simulate_battle_with_poke_engine(
            companion,
            enemy,
            attack,
            counter,
            reset,
            engine_state,
            _mobile_review_grade(reviews[-1]),
            track_move=tracked_move(companion.id),
        )
        return result[1], result[4], result[0], attack, counter
    except Exception as exc:
        raise RuntimeError(
            "Mobile battle failed. The reviews are still pending."
        ) from exc
    finally:
        if has_tracker:
            tracker.multiplier = original


def replay_in_progress(db) -> bool:
    """Whether reviews are waiting that belong to a replay the player paused."""
    return (
        db.execute(
            "SELECT 1 FROM pending_mobile_battles WHERE resolved = 0 AND id <= "
            "(SELECT CAST(value AS INTEGER) FROM metadata WHERE key = 'mobile_replay_end')"
            " LIMIT 1"
        ).fetchone()
        is not None
    )


def _remember_replay(db):
    """Save which reviews this replay covers, for ``replay_in_progress``.

    Queue ids only grow, so this never needs clearing once they are resolved, and
    Undo brings a paused replay back with its reviews. That includes a battle that
    ran out of reviews: the page tells the player to come back with more (#1443).
    """
    end = db.execute(
        "SELECT MAX(id) FROM pending_mobile_battles WHERE resolved = 0"
    ).fetchone()[0]
    saved = db.execute(
        "SELECT value FROM metadata WHERE key = 'mobile_replay_end'"
    ).fetchone()
    if end is None or (saved and saved[0] == str(end)):
        return
    with db._get_connection() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO metadata (key, value) VALUES ('mobile_replay_end', ?)",
            (str(end),),
        )


def _release_replay(conn, first_id):
    """Auto-Resolve All took over the battle that starts at review ``first_id``.

    A sync may finish it now. The reviews before it stay part of the replay, so
    Undo still brings the replay back with them.
    """
    conn.execute(
        "UPDATE metadata SET value = ? "
        "WHERE key = 'mobile_replay_end' AND CAST(value AS INTEGER) >= ?",
        (str(first_id - 1), first_id),
    )


class StaleMobileReplay(ValueError):
    """The replay's save or queued reviews changed since it was simulated."""


class MobilePermission(NamedTuple):
    save: tuple
    scan: object
    action: object
    battle: object


def mobile_permission(db):
    """Bind a mobile action to this game and the latest checked media."""
    from ..services import services
    from ..save_sync import pairing_path
    from .encounter_persistence import encounter_revision

    battle = encounter_revision()
    if battle is None:
        raise ValueError("Finish the desktop battle action before resolving reviews.")
    sync = getattr(services, "_save_sync", None)
    scan = sync.mobile_permission(db) if sync else None
    if not sync and services.db is db and os.path.lexists(pairing_path(db.db_path)):
        raise ValueError("Restart Anki and wait for AnkiSync to check this game.")
    return MobilePermission(
        db.identity_token(), scan, getattr(db, "_mobile_action", None), battle
    )


@contextmanager
def _mobile_transaction(db, *, kind=None, expected=None):
    """One transaction for a mobile operation's queue, rewards and move uses.

    Every reward helper writes through a savepoint inside it, per-battle
    mirror-DB resolutions wait until it commits, and evolution prompts and
    tooltips stay suppressed meanwhile. A failure anywhere rolls all of it back,
    so a retry can never award a battle twice. Callers hold the mobile lock.
    """
    from .. import utils

    permission = mobile_permission(db) if kind else None
    if expected is not None and permission != expected:
        raise StaleMobileReplay("The game changed. Refresh and try again.")
    conn = db._get_connection()
    conn._disable_commit = True
    conn._moves_before_rewards = {}
    # sync_resolutions_to_other_db commits on a separate connection, so firing
    # it inside this transaction would leave the mirror DB resolved=1 even if
    # this transaction later rolls back.
    db.begin_deferred_mirror_sync()
    was_bulk = getattr(utils, "in_bulk_resolve", False)
    utils.in_bulk_resolve = True
    try:
        with conn:
            if kind:
                from .mobile_undo import record

                with record(conn, kind) as capture:
                    yield conn, capture
                if permission != mobile_permission(db):
                    raise StaleMobileReplay(
                        "The game changed or synced during this action. Refresh and retry."
                    )
            else:
                yield conn
        if kind:
            # Undo can restore the exact queue IDs of a previous preview.
            # An old window must never be able to spend them again.
            db._mobile_action = object()
        db.flush_deferred_mirror_sync()
    finally:
        conn._disable_commit = False
        conn._moves_before_rewards = None
        # Drop mirror resolutions that were not flushed (rolled back).
        db.discard_deferred_mirror_sync()
        # Left set, it would silently suppress level-up tooltips, evolution
        # prompts and learn-move dialogs in normal desktop play.
        utils.in_bulk_resolve = was_bulk


def _balances(db):
    if db is None:
        return {}
    # Another worker may have committed since the last GUI refresh.
    return dict(db.execute("SELECT key, value FROM config WHERE key LIKE 'trainer.%'"))


class _CashTerms(NamedTuple):
    day: str
    interval: int
    amount: int
    carry: int
    paid: int

    def reward(self, reviews):
        payments = (self.carry + reviews) // self.interval
        return max(0, min(payments * self.amount, 400 - self.paid))


def _cash_terms(db, settings, main, today):
    data = _balances(db)
    last = "trainer.last_mobile_cash_reward_date"
    earned = "trainer.mobile_cash_earned_today"
    carry = "trainer.mobile_reviews_resolved_since_payout"
    interval = max(1, int(settings.get("trainer.cash_reward_interval", 5)))
    amount = int(settings.get("trainer.cash_reward_amount", 10))
    if getattr(main, "held_item", None) in ("amulet-coin", "luck-incense"):
        amount *= 2
    paid = int(data.get(earned, settings.get(earned, 0)))
    if data.get(last, settings.get(last, "")) != today:
        paid = 0
    return _CashTerms(
        today, interval, amount, int(data.get(carry, settings.get(carry, 0))), paid
    )


def refresh_trainer(db, settings, card, keys):
    """Refresh the caches without issuing a second, delayed database write."""
    data = _balances(db)
    config = getattr(settings, "config", None)
    for key in keys:
        value = data.get(key)
        if value is not None and key != "trainer.last_mobile_cash_reward_date":
            value = int(value)
        if isinstance(config, dict):
            if value is None:
                config.pop(key, None)
            else:
                config[key] = value
        elif settings is not None:
            if value is None:
                value = "" if key == "trainer.last_mobile_cash_reward_date" else 0
            settings.set(key, value)
        if card and key in (
            "trainer.level",
            "trainer.xp",
            "trainer.total_xp",
            "trainer.cash",
        ):
            setattr(card, key.split(".")[1], settings.get(key, 0))


def _pay_trainer(db, settings, card, terms, reviews, xp, after_commit):
    """Commit trainer progression and its undo with the queue and Pokémon."""
    cash = terms.reward(reviews)
    data = _balances(db)
    updates = {
        "trainer.last_mobile_cash_reward_date": terms.day,
        "trainer.mobile_cash_earned_today": terms.paid + cash,
        "trainer.mobile_reviews_resolved_since_payout": (terms.carry + reviews)
        % terms.interval,
    }
    if cash:
        updates["trainer.cash"] = (
            int(data.get("trainer.cash", settings.get("trainer.cash", 0))) + cash
        )
    if card and xp:
        from ..pyobj.trainer_card import xp_for_level

        level = max(0, int(data.get("trainer.level", settings.get("trainer.level", 0))))
        current = int(data.get("trainer.xp", settings.get("trainer.xp", 0))) + int(xp)
        total = int(
            data.get("trainer.total_xp", settings.get("trainer.total_xp", 0))
        ) + int(xp)
        while current >= xp_for_level(level):
            current -= xp_for_level(level)
            level += 1
        updates.update(
            {"trainer.level": level, "trainer.xp": current, "trainer.total_xp": total}
        )

    identity = db.identity_token()
    db._get_connection().executemany(
        "INSERT OR REPLACE INTO config (key,value) VALUES (?,?)",
        [(key, str(value)) for key, value in updates.items()],
    )

    def publish():
        from ..services import services

        if identity != db.identity_token() or services.db is not db:
            return
        old = getattr(card, "level", None)
        refresh_trainer(db, settings, card, updates)
        if old is not None and card.level > old:
            card.on_level_up()

    if after_commit is None:
        publish()
    else:
        after_commit.append(publish)


def dismiss_mobile_reviews(db):
    with mobile_sync_guard(), _mobile_transaction(db, kind="dismiss") as (conn, _):
        count = conn.execute(
            "UPDATE pending_mobile_battles SET resolved=1, resolved_at=? WHERE resolved=0",
            (int(time.time() * 1000),),
        ).rowcount
        _clear_pending_encounter(conn)
    return count


def _run_after_commit(callbacks, logger=None):
    """Publish committed mobile rewards to the live game, on the GUI thread.

    A callback can return an automatic moveset change to tell the player about:
    the Pokémon's id and name, and its moves before and after.
    """
    if not callbacks:
        return
    pending = list(callbacks)
    callbacks.clear()

    def publish():
        from .trainer_functions import learned_moves_message, show_learned_moves

        changes = {}
        for callback in pending:
            try:
                change = callback()
            except Exception as error:
                if logger:
                    logger.log("warning", f"Could not refresh a mobile reward: {error}")
                continue
            if isinstance(change, tuple):
                # A later reward of the same batch has the same moves before it.
                changes[change[0]] = change[1:]
        # One tooltip for the whole batch, or each would cover the last.
        show_learned_moves(*(learned_moves_message(*c) for c in changes.values()))

    # Qt can be unavailable on a worker during startup or shutdown.
    if threading.current_thread() is threading.main_thread():
        publish()
        return
    from ..services import services

    try:
        run_on_main = getattr(services.ui, "run_on_main", None)
        if not callable(run_on_main):
            from aqt import mw

            run_on_main = mw.taskman.run_on_main
        run_on_main(publish)
    except Exception as error:
        if logger:
            logger.log(
                "warning", f"Could not publish committed mobile rewards: {error}"
            )


def _publish_mobile_queue(db, logger=None, *, collection_changed=False):
    """Refresh the pending-battle badge and every screen showing stats."""
    from .mobile_moves import schedule_mobile_moves
    from ..services import services

    if services.db is not db:
        return
    if collection_changed:
        from .badges_functions import populate_achievements_from_badges

        if services.achievements is not None:
            populate_achievements_from_badges(services.achievements)
        db._clear_reviewer_ownership_cache()
        try:
            from ..reviewer_ui import _collected_pokemon_ids

            if isinstance(_collected_pokemon_ids, set):
                ids = db.get_all_pokemon_ids()
                _collected_pokemon_ids.clear()
                _collected_pokemon_ids.update(ids)
        except ImportError:
            pass

    schedule_mobile_moves(db)
    try:
        from ..menu_buttons import update_mobile_badge

        update_mobile_badge(db.get_pending_mobile_count())
    except Exception:
        pass
    try:
        from ..events import events

        events.emit("stats_changed")
        from ..singletons import notify_stats_changed

        notify_stats_changed()
    except Exception:
        pass


def _count_move_use(move_uses, companion, battle_info):
    """Count a landed evolution-move use (see condition_evolutions) per companion."""
    from .condition_evolutions import counts_as_use

    if counts_as_use(companion.id, battle_info) is None:
        return False
    entry = move_uses.setdefault(companion.individual_id, [companion.id, 0])
    entry[1] += 1
    return True


def _count_hp_lost(move_uses, companion, battle_info, lost):
    """Add a turn's lost HP; count one use when it reaches what evolution needs.

    Returns the HP lost so far, to pass back on the battle's next turn.
    """
    from .condition_evolutions import add_hp_lost, hp_loss_needed

    needed = hp_loss_needed(companion.id)
    if not needed:
        return 0
    total = add_hp_lost(lost, companion.hp, battle_info)
    if lost < needed <= total:
        entry = move_uses.setdefault(companion.individual_id, [companion.id, 0])
        entry[1] += 1
    return total


def _commit_move_uses(db, move_uses, after_commit):
    """Add counted uses inside the caller's transaction; refresh after commit."""
    from functools import partial

    from .condition_evolutions import add_move_uses, refresh_live_move_uses

    identity = db.identity_token()
    for individual_id, (species_id, uses) in move_uses.items():
        if add_move_uses(db, individual_id, species_id, uses) is None:
            continue
        refresh = partial(refresh_live_move_uses, db, identity, individual_id)
        if after_commit is None:
            refresh()
        else:
            after_commit.append(refresh)


def run_mobile_battles(
    reviews: list[dict] = None,
    *,
    commit: bool,
    db,
    settings_obj,
    tracker,
    trainer_card,
    main_pokemon=None,
    companion_override_id=None,
    logger=None,
    day_cutoff=None,
    limit=None,
    mode="all",
    progress_callback=None,
    review_day=None,
    expected=None,
) -> dict:
    with mobile_sync_guard():
        permission = mobile_permission(db) if mode == "next" else None
        options = dict(
            reviews=reviews,
            commit=commit,
            db=db,
            settings_obj=settings_obj,
            tracker=tracker,
            trainer_card=trainer_card,
            main_pokemon=main_pokemon,
            companion_override_id=companion_override_id,
            logger=logger,
            day_cutoff=day_cutoff,
            limit=limit,
            mode=mode,
            progress_callback=progress_callback,
            review_day=review_day,
        )
        state = random.getstate()
        try:
            if not commit or mode == "next":
                result = _run_mobile_battles_impl(**options)
                if "current_pending_outcome" in result:
                    outcome = result["current_pending_outcome"]
                    outcome["permission"] = permission
                    # Only a sync that resolves battles by itself needs to know.
                    # A paired save never does.
                    if (
                        permission.scan is None
                        and settings_obj
                        and settings_obj.get("mobile.resolution_mode") == "auto"
                    ):
                        try:
                            _remember_replay(db)
                        except sqlite3.Error as error:
                            if logger:
                                logger.log(
                                    "warning", f"Could not remember the replay: {error}"
                                )
                return result
            after_commit = []
            with _mobile_transaction(db, kind="bulk", expected=expected):
                result = _run_mobile_battles_impl(after_commit=after_commit, **options)
        finally:
            random.setstate(state)
        _run_after_commit(after_commit, logger)
        return result


def _run_mobile_battles_impl(
    reviews: list[dict] = None,
    *,
    commit: bool,
    db,
    settings_obj,
    tracker,
    trainer_card,
    main_pokemon=None,
    companion_override_id=None,
    logger=None,
    day_cutoff=None,
    limit=None,
    mode="all",
    progress_callback=None,
    after_commit=None,
    review_day=None,
) -> dict:
    """
    Unified engine for:
    - Dry-run simulation of pending mobile battles (commit=False, mode="all")
    - Real auto-resolve of pending mobile battles (commit=True, mode="all")
    - Turn-by-turn manual battle simulation (commit=True/False, mode="next")

    With ``after_commit`` (a list), a committing bulk run leaves its live-game
    refreshes there for the caller to run once its transaction commits.
    """
    day_start, initial_reviews = review_day or capture_mobile_review_day(
        db, tracker, day_cutoff
    )

    # Use the same ordered snapshot for the queue and deterministic seeds.
    all_reviews = []
    if db is not None:
        columns = (
            "id",
            "revlog_id",
            "card_id",
            "ease",
            "review_time",
            "review_type",
            "queued_at",
            "resolved",
        )
        all_reviews = [
            dict(zip(columns, row))
            for row in db.execute(
                """SELECT id, revlog_id, card_id, ease, review_time, review_type, queued_at, resolved
               FROM pending_mobile_battles ORDER BY id"""
            ).fetchall()
        ]
    if not all_reviews and reviews is not None:
        all_reviews = list(reviews)
    pending = [r for r in all_reviews if not r.get("resolved")]
    resolved_count = len(all_reviews) - len(pending)
    cards_per_round, _ = _parse_cards_per_round(settings_obj)

    if mode == "next":
        all_unresolved = pending
        if not all_unresolved:
            return {"done": True}

        # We will simulate turn-by-turn until enemy or companion faints
        from ..utils import load_collected_pokemon_ids

        collected_ids = set(load_collected_pokemon_ids())
        team_clones = load_active_team_clones(db, settings_obj, main_pokemon)
        stable_max_level = _get_team_max_level(
            team_clones, db, settings_obj, main_pokemon
        )

        # Calculate active_max_level (max level of active team clones only)
        active_levels = []
        for c in team_clones:
            lvl = getattr(c, "level", None)
            if lvl is not None and isinstance(lvl, (int, float)):
                active_levels.append(int(lvl))
        if active_levels:
            active_max_level = max(active_levels)
        elif main_pokemon:
            active_max_level = int(getattr(main_pokemon, "level", 5))
        else:
            active_max_level = 5

        from ..pyobj.pokemon_obj import PokemonObject
        from ..business import calc_experience

        first_review = all_unresolved[0]
        first_review_key = _review_seed_id(first_review)
        encounter_idx = _encounter_count(db, cards_per_round, resolved_count)
        _seed_encounter(first_review)
        temp_tracker = TempTracker(
            initial_reviews + (encounter_idx + 1) * cards_per_round
        )

        current_enemy_pokemon = None
        turn_one_rng_state = None
        saved_encounter = _load_pending_encounter(
            db, first_review_id=first_review_key, logger=logger
        )
        if saved_encounter is not None:
            try:
                current_enemy_pokemon = _restore_pending_enemy(saved_encounter)
                turn_one_rng_state = saved_encounter.get("rng_state")
            except Exception as error:
                if logger:
                    logger.log(
                        "warning",
                        f"Could not restore unfinished mobile battle: {error}",
                    )
                current_enemy_pokemon = None
                turn_one_rng_state = None

        if current_enemy_pokemon is None:
            enc_data = _generate_encounter(
                stable_max_level,
                temp_tracker,
                collected_ids,
                settings_obj,
                None,
                trainer_card,
                main_pokemon,
            )
            adjusted_level = max(
                1, active_max_level + (enc_data["level"] - stable_max_level)
            )
            current_enemy_pokemon = PokemonObject(
                type=enc_data["type"],
                name=enc_data["name"],
                id=enc_data["id"],
                shiny=enc_data["shiny"],
                level=adjusted_level,
                ability=enc_data["ability"],
                gender=enc_data["gender"],
                growth_rate=enc_data["growth_rate"],
                captured_date=None,
                tier=enc_data["tier"],
                individual_id=str(uuid.uuid4()),
                base_stats=enc_data["base_stats"],
                attacks=enc_data["attacks"],
                base_experience=enc_data["base_experience"],
                ev=enc_data["ev"],
                iv=enc_data["iv"],
                battle_status=enc_data["battle_status"],
                ev_yield=enc_data["ev_yield"],
                nature=enc_data["nature"],
            )
            turn_one_rng_state = random.getstate()

        selected_override = None
        if companion_override_id:
            for tc in team_clones:
                if getattr(tc, "individual_id", None) == companion_override_id:
                    if getattr(tc, "hp", 0) <= 0:
                        max_hp_val = getattr(tc, "max_hp", 100)
                        tc.hp = max_hp_val
                        if hasattr(tc, "current_hp"):
                            tc.current_hp = max_hp_val
                    selected_override = tc
                    break
            if selected_override is None:
                try:
                    data = db.get_pokemon(companion_override_id)
                    if data and not why_locked(data, db):
                        from ..pyobj.pokemon_obj import PokemonObject

                        pkmn = PokemonObject(**data)
                        max_hp_val = getattr(pkmn, "max_hp", 100)
                        if isinstance(max_hp_val, (int, float)):
                            pkmn.hp = max_hp_val
                            if hasattr(pkmn, "current_hp"):
                                pkmn.current_hp = max_hp_val
                        if hasattr(pkmn, "reset_bonuses"):
                            try:
                                pkmn.reset_bonuses()
                            except Exception:
                                pass
                        selected_override = pkmn
                except Exception:
                    pass
        if selected_override is not None:
            main_pokemon_clone = selected_override
        else:
            main_pokemon_clone = select_best_companion(
                team_clones, current_enemy_pokemon
            )

        if main_pokemon_clone is None:
            return {
                "success": False,
                "error": "No active companion or main Pokémon available to battle.",
            }

        mutator_full_reset = 1
        engine_state = None

        reviews_list = []
        turns_log = []
        move_uses = {}
        hp_lost = 0
        accumulated_evs = {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0}

        # Read multiplier/boosts settings
        xp_multiplier = 1.0
        choose_moves_penalty = 1.0
        if settings_obj:
            xp_multiplier = settings_obj.get("battle.xp_multiplier", 1.0)
            if settings_obj.get("controls.allow_to_choose_moves", False):
                choose_moves_penalty = 0.5
        lucky_egg_boost = 1.0
        if (
            main_pokemon_clone
            and getattr(main_pokemon_clone, "held_item", None) == "lucky-egg"
        ):
            lucky_egg_boost = 1.5

        if turn_one_rng_state is not None:
            random.setstate(turn_one_rng_state)
        else:
            turn_one_rng_state = random.getstate()

        chunk_idx = 0
        while chunk_idx < len(all_unresolved):
            chunk = all_unresolved[chunk_idx : chunk_idx + cards_per_round]
            reviews_list.extend(chunk)
            chunk_idx += cards_per_round

            companion_max_hp = getattr(main_pokemon_clone, "max_hp", 100)
            enemy_max_hp = getattr(current_enemy_pokemon, "max_hp", 100)

            engine_state, mutator_full_reset, battle_info, user_attack, enemy_attack = (
                _simulate_turn(
                    main_pokemon_clone,
                    current_enemy_pokemon,
                    engine_state,
                    mutator_full_reset,
                    chunk,
                    settings_obj,
                    tracker,
                )
            )
            _count_move_use(move_uses, main_pokemon_clone, battle_info)
            hp_lost = _count_hp_lost(
                move_uses, main_pokemon_clone, battle_info, hp_lost
            )

            comp_hp_val = getattr(main_pokemon_clone, "hp", 0)
            enemy_hp_val = getattr(current_enemy_pokemon, "hp", 0)
            comp_hp_after = max(0, comp_hp_val)
            enemy_hp_after = max(0, enemy_hp_val)

            from ..move_names import format_move_name

            turns_log.append(
                {
                    "user_attack": format_move_name(user_attack),
                    "enemy_attack": format_move_name(enemy_attack),
                    "comp_hp": comp_hp_after,
                    "enemy_hp": enemy_hp_after,
                }
            )

            if comp_hp_after <= 0 or enemy_hp_after <= 0:
                break

        # The reviews ran out first. They all stay in the queue, and the wild
        # Pokémon and its remaining HP are saved so the next sync resumes it.
        unfinished = comp_hp_after > 0 and enemy_hp_after > 0
        if unfinished:
            _save_pending_encounter(
                db,
                current_enemy_pokemon,
                first_review_id=first_review_key,
                rng_state=turn_one_rng_state,
                logger=logger,
            )

        # Calculate rewards
        battle_xp = 0
        total_trainer_xp = 0
        gained_cash = 0
        if enemy_hp_after <= 0:
            exp = calc_experience(
                current_enemy_pokemon.base_experience, current_enemy_pokemon.level
            )
            try:
                exp = max(
                    1,
                    math.ceil(
                        exp * choose_moves_penalty * lucky_egg_boost * xp_multiplier
                    ),
                )
            except TypeError:
                exp = 100
            battle_xp = exp

            total_trainer_xp = _trainer_xp_for_tier(
                current_enemy_pokemon.tier, settings_obj
            )

            if current_enemy_pokemon.ev_yield:
                for sk, v in _normalize_ev_yield(
                    current_enemy_pokemon.ev_yield
                ).items():
                    if sk in accumulated_evs:
                        accumulated_evs[sk] += v

            gained_cash = 0

        from .rare_entrances import entrance_effects, entrance_for
        from .sprite_functions import get_relative_sprite_path

        # Mobile replays obey the master GIF setting, not the AnkiDex
        # per-screen mode that AnkiDex stores passively on every exit.
        sprite_format = (
            "gif"
            if not settings_obj or settings_obj.get("gui.gif_in_collection", True)
            else "png"
        )

        companion_details = _companion_details(main_pokemon_clone)
        last_result_data = {
            "done": False,
            "enemy_name": current_enemy_pokemon.display_name,
            "enemy_id": current_enemy_pokemon.id,
            "enemy_level": current_enemy_pokemon.level,
            "enemy_shiny": current_enemy_pokemon.shiny,
            "enemy_tier": current_enemy_pokemon.tier,
            "enemy_entrance": entrance_for(
                current_enemy_pokemon, trainer_card, settings_obj
            ),
            "entrance_effects": entrance_effects(settings_obj),
            "enemy_sprite": get_relative_sprite_path(
                current_enemy_pokemon.id,
                current_enemy_pokemon.shiny,
                getattr(current_enemy_pokemon, "gender", "N") or "N",
                current_enemy_pokemon.name,
                sprite_format,
                current_enemy_pokemon,
            ),
            "ease": first_review.get("ease", 3),
            **companion_details,
            "companion_sprite": get_relative_sprite_path(
                main_pokemon_clone.id,
                main_pokemon_clone.shiny,
                (getattr(main_pokemon_clone, "gender", "N") or "N"),
                main_pokemon_clone.name,
                sprite_format,
                main_pokemon_clone,
            ),
            "companion_max_hp": companion_max_hp,
            "enemy_max_hp": enemy_max_hp,
            "xp_gained": battle_xp,
            "turns": turns_log,
            "unfinished": unfinished,
            "language": _mobile_battle_language(),
        }

        # Return state to commit later
        current_pending_outcome = {
            "enemy_pokemon": current_enemy_pokemon,
            "battle_xp": battle_xp,
            "total_xp": battle_xp,
            "accumulated_evs": accumulated_evs,
            "total_trainer_xp": total_trainer_xp,
            **companion_details,
            "review_ids": [r["id"] for r in reviews_list],
            "companion_fainted": comp_hp_after <= 0 and enemy_hp_after > 0,
            "unfinished": unfinished,
            "gained_cash": gained_cash,
            # Landed uses of a move-use evolution's move ({individual_id:
            # [species, uses]}), and the save they were simulated against.
            "move_uses": move_uses,
            "db_identity": db.identity_token(),
        }

        pending_total_at_start = len(all_unresolved)
        remaining_reviews = pending_total_at_start - (
            0 if unfinished else len(reviews_list)
        )
        last_result_data.update(
            {
                "remaining": remaining_reviews,
                "cash_gained": gained_cash,
                "trainer_xp_gained": total_trainer_xp,
            }
        )

        last_result_data["battle_number"] = encounter_idx
        last_result_data["total_battles"] = math.ceil(
            len(all_reviews) / cards_per_round
        )

        return {
            "result": last_result_data,
            "current_pending_outcome": current_pending_outcome,
        }

    reviews_list = list(reviews) if reviews is not None else pending[:limit]
    if not reviews_list:
        if commit:
            return {
                "success": True,
                "resolved": 0,
                "message": "No pending battles.",
                "done": True,
            }
        else:
            return {
                "xp": 0,
                "encounters": 0,
                "caught": [],
                "defeated": [],
                "catches_count": 0,
                "is_truncated": False,
                "simulated_reviews": 0,
                "total_reviews": 0,
                "cash": 0,
            }

    encounter_idx = _encounter_count(db, cards_per_round, resolved_count)
    _seed_encounter(reviews_list[0])

    auto_battle_setting = mobile_auto_battle(settings_obj)
    rare_catches = mobile_rare_catches(settings_obj)

    wishlist = []
    auto_catch_starter = True
    xp_multiplier = 1.0
    choose_moves_penalty = 1.0

    if settings_obj:
        wishlist = settings_obj.get("battle.auto_catch_wishlist", [])
        auto_catch_starter = settings_obj.get("battle.auto_catch_starter", True)
        xp_multiplier = settings_obj.get("battle.xp_multiplier", 1.0)
        if settings_obj.get("controls.allow_to_choose_moves", False):
            choose_moves_penalty = 0.5

    lucky_egg_boost = 1.0
    if main_pokemon and getattr(main_pokemon, "held_item", None) == "lucky-egg":
        lucky_egg_boost = 1.5

    from ..services import services
    from ..utils import load_collected_pokemon_ids
    from .encounter_functions import (
        auto_catch_uses_collection,
        is_on_catch_wishlist,
        save_caught_pokemon,
    )
    from .encounter_data import MEGA, GMAX, REGIONAL_FORM_REGION
    from ..business import calc_experience, calculate_cp_from_dict
    from ..pyobj.pokemon_obj import PokemonObject

    # Encounter unlocks always use permanent history. Snapshot the PC only
    # once per Living Dex batch, including previews where catches aren't saved.
    collected_ids = set(load_collected_pokemon_ids())
    auto_catch_ids = collected_ids
    if auto_battle_setting == 3 and auto_catch_uses_collection(settings_obj):
        collection_db = db if db is not None else services.db
        if collection_db is not None:
            auto_catch_ids = collection_db.get_all_pokemon_ids()

    temp_tracker = TempTracker(initial_reviews + resolved_count)
    team_clones = load_active_team_clones(db, settings_obj, main_pokemon)
    main_pokemon_clone = team_clones[0] if team_clones else None
    if not main_pokemon_clone:
        if commit:
            return {
                "success": False,
                "error": "No active companion or main Pokémon available to battle.",
            }
        else:
            return {
                "xp": 0,
                "encounters": 0,
                "caught": [],
                "defeated": [],
                "catches_count": 0,
                "is_truncated": False,
                "simulated_reviews": 0,
                "total_reviews": 0,
                "cash": 0,
            }
    stable_max_level = _get_team_max_level(team_clones, db, settings_obj, main_pokemon)

    # Calculate active_max_level (max level of active team clones only)
    active_levels = []
    for c in team_clones:
        lvl = getattr(c, "level", None)
        if lvl is not None and isinstance(lvl, (int, float)):
            active_levels.append(int(lvl))
    if active_levels:
        active_max_level = max(active_levels)
    elif main_pokemon:
        active_max_level = int(getattr(main_pokemon, "level", 5))
    else:
        active_max_level = 5

    total_xp = 0
    caught_count = 0
    caught_pokemon_list = []

    achievements = copy.copy(services.achievements) if commit else None
    current_turn_reviews = []
    total_reviews_processed = 0
    current_battle_cash = 0
    # Dry runs must not reset daily payouts or touch the live settings.
    terms = _cash_terms(
        db, settings_obj or {}, main_pokemon, day_start.date().isoformat()
    )
    gained_cash = 0

    from .. import utils

    orig_load_ids = utils.load_collected_pokemon_ids
    utils.load_collected_pokemon_ids = lambda: collected_ids

    current_enemy_pokemon = None
    current_enemy_first_review_id = None
    turn_one_rng_state = None
    pending_encounter_cleared = False
    mutator_full_reset = 1
    engine_state = None

    history_entries_to_add = []

    def remember(outcome, xp=0):
        nonlocal current_battle_cash
        enemy = current_enemy_pokemon
        defeated = outcome == "defeated"
        history_entries_to_add.append(
            {
                "timestamp": int(time.time() * 1000),
                "enemy_id": enemy.id,
                "enemy_name": enemy.display_name,
                "enemy_level": enemy.level,
                "enemy_shiny": enemy.shiny,
                **_companion_details(main_pokemon_clone),
                "ev_yield": dict(enemy.ev_yield or {}) if defeated else {},
                "outcome": outcome,
                "xp_gained": xp,
                "trainer_xp_gained": _trainer_xp_for_tier(enemy.tier, settings_obj)
                if defeated
                else 0,
                "cash_gained": current_battle_cash,
            }
        )
        current_battle_cash = 0

    move_uses = {}
    uses_before_battle = {}
    hp_lost = 0
    encounters_fought = 0
    reviews_spent_for_resolved = 0
    resolved_encounters = 0
    current_encounter_reviews = 0
    battle_turns = 0
    unfinished_reviews = 0
    stopped = False

    caught_pokemon = []
    defeated_pokemon = []
    if not commit:
        reviews_to_process = reviews_list[:100]
        extra_reviews = reviews_list[100:]
    else:
        reviews_to_process = reviews_list
        extra_reviews = []

    # GIL yield for background preview sims (Bug 4). The mobile tab's estimates
    # (getMobileStatus.run_sim -> simulate_pending_mobile_battles) and the manual
    # replay "next" preview both run this CPU-bound loop on a QueryOp background
    # thread with NO progress_callback; the pure-Python engine work holds the GIL
    # and starves the Qt GUI, making the tab and replay transitions feel sluggish.
    # Hand the GIL to the GUI periodically. Gated so it only fires on a real
    # background thread (never the synchronous post-sync auto-resolve, which runs
    # on the GUI thread) and only when nobody else is already throttling via a
    # progress_callback (the bulk-resolve worker does its own yield). is_main_thread
    # returns True headless, so the Tier-1 harness / tests are unaffected.
    from ..utils import is_main_thread

    _yield_bg = (progress_callback is None) and (not is_main_thread())
    _last_yield = time.monotonic()

    try:
        for review in reviews_to_process:
            if _yield_bg:
                _now = time.monotonic()
                if _now - _last_yield >= 0.02:
                    time.sleep(0.003)
                    _last_yield = time.monotonic()
            if progress_callback:
                try:
                    cb_res = progress_callback(
                        {
                            "processed": total_reviews_processed,
                            "total": len(reviews_to_process),
                            "resolved": resolved_encounters,
                            "catches": caught_count,
                            "xp_gained": total_xp,
                        }
                    )
                    if cb_res is False:
                        stopped = True
                        break
                except TypeError:
                    try:
                        cb_res = progress_callback(
                            total_reviews_processed, len(reviews_to_process)
                        )
                        if cb_res is False:
                            stopped = True
                            break
                    except Exception:
                        pass
                except Exception:
                    pass
            current_turn_reviews.append(review)
            temp_tracker.total_reviews += 1
            total_reviews_processed += 1
            if len(
                current_turn_reviews
            ) >= cards_per_round or total_reviews_processed == len(reviews_to_process):
                # A Stop between cards leaves the entire unplayed turn pending.
                if commit:
                    cash = terms.reward(total_reviews_processed)
                    current_battle_cash += cash - gained_cash
                    gained_cash = cash
                current_encounter_reviews += len(current_turn_reviews)

                if current_enemy_pokemon is None:
                    encounters_fought += 1
                    current_encounter_reviews = len(current_turn_reviews)
                    uses_before_battle = {k: list(v) for k, v in move_uses.items()}

                    current_enemy_first_review_id = _review_seed_id(
                        current_turn_reviews[0]
                    )
                    _seed_encounter(current_turn_reviews[0])
                    encounter_idx += 1
                    turn_one_rng_state = None

                    saved_encounter = (
                        None
                        if pending_encounter_cleared
                        else _load_pending_encounter(
                            db,
                            first_review_id=current_enemy_first_review_id,
                            logger=logger,
                        )
                    )
                    if saved_encounter is not None:
                        try:
                            current_enemy_pokemon = _restore_pending_enemy(
                                saved_encounter
                            )
                            turn_one_rng_state = saved_encounter.get("rng_state")
                        except Exception as error:
                            if logger:
                                logger.log(
                                    "warning",
                                    f"Could not restore unfinished mobile battle: {error}",
                                )
                            current_enemy_pokemon = None
                            turn_one_rng_state = None

                    if current_enemy_pokemon is None:
                        enc_data = _generate_encounter(
                            stable_max_level,
                            temp_tracker,
                            collected_ids,
                            settings_obj,
                            None,
                            trainer_card,
                            main_pokemon,
                        )
                        adjusted_level = max(
                            1,
                            active_max_level + (enc_data["level"] - stable_max_level),
                        )
                        current_enemy_pokemon = PokemonObject(
                            type=enc_data["type"],
                            name=enc_data["name"],
                            id=enc_data["id"],
                            shiny=enc_data["shiny"],
                            level=adjusted_level,
                            ability=enc_data["ability"],
                            gender=enc_data["gender"],
                            growth_rate=enc_data["growth_rate"],
                            captured_date=None,
                            tier=enc_data["tier"],
                            individual_id=str(uuid.uuid4()),
                            base_stats=enc_data["base_stats"],
                            attacks=enc_data["attacks"],
                            base_experience=enc_data["base_experience"],
                            ev=enc_data["ev"],
                            iv=enc_data["iv"],
                            battle_status=enc_data["battle_status"],
                            ev_yield=enc_data["ev_yield"],
                            nature=enc_data["nature"],
                        )
                        turn_one_rng_state = random.getstate()
                    if turn_one_rng_state is not None:
                        random.setstate(turn_one_rng_state)
                    else:
                        turn_one_rng_state = random.getstate()
                    main_pokemon_clone = select_best_companion(
                        team_clones, current_enemy_pokemon
                    )
                    mutator_full_reset = 1
                    engine_state = None
                    hp_lost = 0
                    battle_turns = 0

                battle_turns += 1
                engine_state, mutator_full_reset, battle_info, _, _ = _simulate_turn(
                    main_pokemon_clone,
                    current_enemy_pokemon,
                    engine_state,
                    mutator_full_reset,
                    current_turn_reviews,
                    settings_obj,
                    tracker,
                )
                current_turn_reviews = []
                if commit:
                    _count_move_use(move_uses, main_pokemon_clone, battle_info)
                    hp_lost = _count_hp_lost(
                        move_uses, main_pokemon_clone, battle_info, hp_lost
                    )

                enemy_hp = getattr(current_enemy_pokemon, "hp", 100)
                companion_hp = getattr(main_pokemon_clone, "hp", 100)

                if isinstance(enemy_hp, (int, float)) and enemy_hp <= 0:
                    is_mega = current_enemy_pokemon.id in MEGA
                    is_gmax = current_enemy_pokemon.id in GMAX
                    is_regional = current_enemy_pokemon.id in REGIONAL_FORM_REGION
                    from ..utils import has_tier

                    should_catch_always = (
                        (
                            has_tier(current_enemy_pokemon.tier, "Legendary")
                            and "legendary" in rare_catches
                        )
                        or (
                            has_tier(current_enemy_pokemon.tier, "Mythical")
                            and "mythical" in rare_catches
                        )
                        or (
                            has_tier(current_enemy_pokemon.tier, "Ultra")
                            and "ultra" in rare_catches
                        )
                        or (
                            has_tier(current_enemy_pokemon.tier, "Starter")
                            and auto_catch_starter
                        )
                        or (is_mega and "mega" in rare_catches)
                        or (is_gmax and "gmax" in rare_catches)
                        or (
                            has_tier(current_enemy_pokemon.tier, "Paradox")
                            and "paradox" in rare_catches
                        )
                        or (is_regional and "regional" in rare_catches)
                        or is_on_catch_wishlist(current_enemy_pokemon.id, wishlist)
                    )

                    caught = False
                    if auto_battle_setting == 1:
                        caught = True
                    elif auto_battle_setting == 2:
                        caught = current_enemy_pokemon.shiny or should_catch_always
                    elif auto_battle_setting in (0, 3):
                        # Manual mode falls back to catch-if-new for Resolve All.
                        caught = (
                            current_enemy_pokemon.id not in auto_catch_ids
                            or current_enemy_pokemon.shiny
                            or should_catch_always
                        )

                    if caught:
                        collected_ids.add(current_enemy_pokemon.id)
                        if auto_catch_ids is not collected_ids:
                            auto_catch_ids.add(current_enemy_pokemon.id)

                    enemy_dict = current_enemy_pokemon.to_dict()
                    enemy_dict.update(
                        {
                            "ev": {
                                "hp": 0,
                                "atk": 0,
                                "def": 0,
                                "spa": 0,
                                "spd": 0,
                                "spe": 0,
                            },
                        }
                    )
                    cp_val = calculate_cp_from_dict(enemy_dict)

                    pkmn_info = {
                        "name": str(current_enemy_pokemon.display_name),
                        "id": int(current_enemy_pokemon.id),
                        "level": int(current_enemy_pokemon.level),
                        "shiny": bool(current_enemy_pokemon.shiny),
                        "tier": str(current_enemy_pokemon.tier),
                        "xp": 0,
                        "cp": cp_val,
                    }

                    if caught:
                        if commit:
                            capture_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                            current_enemy_pokemon.captured_date = capture_time
                            save_caught_pokemon(
                                current_enemy_pokemon,
                                nickname=None,
                                achievements=achievements,
                            )
                            caught_pokemon_list.append(pkmn_info)
                            caught_count += (
                                1  # else resolveAll/the UI report "0 caught"
                            )
                        else:
                            caught_pokemon.append(pkmn_info)
                    else:
                        exp = calc_experience(
                            current_enemy_pokemon.base_experience,
                            current_enemy_pokemon.level,
                        )
                        try:
                            exp = max(
                                1,
                                math.ceil(
                                    exp
                                    * choose_moves_penalty
                                    * lucky_egg_boost
                                    * xp_multiplier
                                ),
                            )
                        except TypeError:
                            exp = 100
                        pkmn_info["xp"] = exp
                        total_xp += exp
                        if not commit:
                            defeated_pokemon.append(pkmn_info)

                    if commit:
                        remember("caught" if caught else "defeated", pkmn_info["xp"])

                    reviews_spent_for_resolved += current_encounter_reviews
                    resolved_encounters += 1
                    current_enemy_pokemon = None
                    pending_encounter_cleared = True
                    for c in team_clones:
                        _heal_to_full(c)

                elif (
                    fainted := isinstance(companion_hp, (int, float))
                    and companion_hp <= 0
                ) or battle_turns >= AUTO_RESOLVE_TURN_LIMIT:
                    if commit:
                        remember("lost" if fainted else "escaped")

                    reviews_spent_for_resolved += current_encounter_reviews
                    resolved_encounters += 1
                    current_enemy_pokemon = None
                    pending_encounter_cleared = True
                    for c in team_clones:
                        _heal_to_full(c)

        total_reviews_processed -= len(current_turn_reviews)
        if current_enemy_pokemon is not None:
            # The reviews ran out, or the player pressed Stop, before anyone
            # fainted. As in a replay, nothing of this battle is saved and its
            # reviews stay in the queue until there are enough to finish it.
            unfinished_reviews = current_encounter_reviews
            total_reviews_processed -= unfinished_reviews
            encounters_fought -= 1
            encounter_idx -= 1
            move_uses = uses_before_battle
            if commit:
                gained_cash = terms.reward(total_reviews_processed)
    finally:
        utils.load_collected_pokemon_ids = orig_load_ids

    if commit:
        if history_entries_to_add and not db.add_mobile_history_entries_batch(
            history_entries_to_add
        ):
            raise RuntimeError("Could not save mobile battle history.")

        companion_xp = {}
        companion_evs = {}
        companion_battle_count = {}
        last_defeated = {}
        for entry in history_entries_to_add:
            cid = entry.get("companion_id")
            if not cid:
                continue
            xp_g = entry.get("xp_gained", 0)
            companion_xp[cid] = companion_xp.get(cid, 0) + xp_g

            if entry.get("outcome") == "defeated":
                last_defeated[cid] = entry.get("enemy_id")
            if entry.get("outcome") in ("defeated", "caught"):
                companion_battle_count[cid] = companion_battle_count.get(cid, 0) + 1

            if cid not in companion_evs:
                companion_evs[cid] = {
                    "hp": 0,
                    "atk": 0,
                    "def": 0,
                    "spa": 0,
                    "spd": 0,
                    "spe": 0,
                }
            ev_yield = entry.get("ev_yield", {})
            for sk, v in _normalize_ev_yield(ev_yield).items():
                if sk in companion_evs[cid]:
                    companion_evs[cid][sk] += v

        # XP-Share (desktop parity): mirror encounter_functions.kill_pokemon —
        # the battling companion keeps half of its battle XP and the configured
        # trainer.xp_share target receives the other half. Without this the
        # winning companion took 100% and the share target got nothing on every
        # mobile-resolved battle. The share is applied through the same mobile
        # attribution path used for teammates (below), so bulk-resolve UI
        # suppression / thread serialisation still hold — the mobile path does
        # not open the evolution window for companions, so we intentionally do
        # not route through the desktop evo-triggering xp_share_gain_exp here.
        xp_share_pending = {}  # target_id -> accumulated xp across all companions
        for cid, earned_xp in companion_xp.items():
            evs_gained = companion_evs.get(
                cid, {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0}
            )
            battles_fought = companion_battle_count.get(cid, 0)
            grant_xp, share_targets = _xp_share_split(
                earned_xp, cid, settings_obj, db=db
            )
            for target_id, amount in share_targets.items():
                xp_share_pending[target_id] = (
                    xp_share_pending.get(target_id, 0) + amount
                )
            if grant_xp > 0 or any(evs_gained.values()) or battles_fought > 0:
                # The live main Pokémon too: its record is rewarded inside this
                # run's transaction, and the live object only changes after the
                # commit (after_commit). Mutating it first would survive a
                # rollback and be saved, and awarded again, by the retry.
                _attribute_xp_and_evs_to_companion(
                    cid,
                    grant_xp,
                    evs_gained,
                    settings_obj,
                    battles_fought=battles_fought,
                    db=db,
                    logger=logger,
                    after_commit=after_commit,
                    defeated_id=last_defeated.get(cid),
                )

        # Grant the accumulated XP-Share amount to each target Pokémon.
        for target_id, pending_amount in xp_share_pending.items():
            if pending_amount > 0:
                _attribute_xp_and_evs_to_companion(
                    str(target_id),
                    pending_amount,
                    {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
                    settings_obj,
                    battles_fought=0,
                    db=db,
                    logger=logger,
                    xp_share=True,
                    after_commit=after_commit,
                )

        _commit_move_uses(db, move_uses, after_commit)

        total_trainer_xp = sum(
            entry["trainer_xp_gained"] for entry in history_entries_to_add
        )
        if total_reviews_processed and settings_obj:
            _pay_trainer(
                db,
                settings_obj,
                trainer_card,
                terms,
                total_reviews_processed,
                total_trainer_xp,
                after_commit,
            )

        # Mark resolved
        res_ids = [r["id"] for r in reviews_list[:total_reviews_processed]]
        for rid in res_ids:
            db.mark_mobile_battle_resolved(rid)
        if unfinished_reviews and not stopped:
            _release_replay(
                db._get_connection(), reviews_list[total_reviews_processed]["id"]
            )

        if encounters_fought:
            _save_encounter_count(db._get_connection(), encounter_idx)

        if current_enemy_pokemon is not None:
            _save_pending_encounter(
                db,
                current_enemy_pokemon,
                first_review_id=current_enemy_first_review_id,
                rng_state=turn_one_rng_state,
                conn=db._get_connection(),
                logger=logger,
            )
        elif resolved_encounters:
            _clear_pending_encounter(db._get_connection())

        if after_commit is None:
            _publish_mobile_queue(db, logger, collection_changed=bool(caught_count))
        else:
            after_commit.append(
                lambda: _publish_mobile_queue(
                    db, logger, collection_changed=bool(caught_count)
                )
            )
        return {
            "success": True,
            "resolved": encounters_fought,
            "xp_gained": total_xp,
            "catches": caught_count,
            "cash_gained": gained_cash,
            "trainer_xp_gained": total_trainer_xp,
            "caught_list": caught_pokemon_list,
            "reviews_processed": total_reviews_processed,
            "unfinished_reviews": unfinished_reviews,
        }
    else:
        # Estimate extrapolation
        avg_reviews_per_encounter = cards_per_round
        if resolved_encounters > 0:
            avg_reviews_per_encounter = reviews_spent_for_resolved / resolved_encounters

        extra_caught_count = 0
        if extra_reviews:
            extra_reviews_count = len(extra_reviews)
            extra_encounters = int(extra_reviews_count / avg_reviews_per_encounter)

            if extra_encounters > 0:
                encounters_count = resolved_encounters + extra_encounters

                # Estimate defeated and caught ratio from simulated pool
                defeated_ratio = 0.8
                caught_ratio = 0.2
                total_encs = len(caught_pokemon) + len(defeated_pokemon)
                if total_encs > 0:
                    defeated_ratio = len(defeated_pokemon) / total_encs
                    caught_ratio = len(caught_pokemon) / total_encs

                extra_defeated = extra_encounters * defeated_ratio
                extra_caught_count = int(extra_encounters * caught_ratio)

                est_exp = calc_experience(130, active_max_level)
                try:
                    est_exp = max(
                        1,
                        math.ceil(
                            est_exp
                            * choose_moves_penalty
                            * lucky_egg_boost
                            * xp_multiplier
                        ),
                    )
                except TypeError:
                    est_exp = 100
                total_xp += int(extra_defeated * est_exp)
            else:
                encounters_count = resolved_encounters
        else:
            encounters_count = resolved_encounters

        # Show the same carried reviews, held item and daily cap as payment. A
        # battle that won't finish pays nothing yet.
        total_reviews_count = len(reviews_list)
        if not extra_reviews:
            total_reviews_count -= unfinished_reviews
        cash_gained = terms.reward(total_reviews_count)

        return {
            "xp": total_xp,
            "encounters": encounters_count,
            "caught": caught_pokemon,
            "defeated": defeated_pokemon,
            "catches_count": len(caught_pokemon) + extra_caught_count,
            "is_truncated": len(extra_reviews)
            > 0,  # True if >100 reviews, extrapolated
            "simulated_reviews": len(reviews_to_process),
            "total_reviews": len(reviews_list),
            "cash": cash_gained,
        }


def estimate_pending_battles(
    pending_reviews: list[dict],
    main_pokemon,
    settings_obj,
    trainer_card,
    ankimon_tracker_obj,
    ankimon_db=None,
    day_cutoff=None,
    review_day=None,
) -> dict:
    return run_mobile_battles(
        reviews=pending_reviews,
        commit=False,
        db=ankimon_db,
        settings_obj=settings_obj,
        tracker=ankimon_tracker_obj,
        trainer_card=trainer_card,
        main_pokemon=main_pokemon,
        day_cutoff=day_cutoff,
        review_day=review_day,
    )


# Alias for backwards compatibility
simulate_pending_mobile_battles = estimate_pending_battles


def resolve_all(
    db,
    settings_obj,
    tracker,
    trainer_card,
    main_pokemon,
    logger=None,
    day_cutoff=None,
    limit=None,
    progress_callback=None,
    review_day=None,
    expected=None,
) -> dict:
    return run_mobile_battles(
        commit=True,
        mode="all",
        limit=limit,
        db=db,
        settings_obj=settings_obj,
        tracker=tracker,
        trainer_card=trainer_card,
        main_pokemon=main_pokemon,
        logger=logger,
        day_cutoff=day_cutoff,
        progress_callback=progress_callback,
        review_day=review_day,
        expected=expected,
    )


def resolve_next(
    companion_id: str,
    db,
    settings_obj,
    tracker,
    trainer_card,
    main_pokemon,
    logger=None,
    day_cutoff=None,
    review_day=None,
) -> dict:
    return run_mobile_battles(
        commit=False,
        mode="next",
        companion_override_id=companion_id,
        limit=None,
        db=db,
        settings_obj=settings_obj,
        tracker=tracker,
        trainer_card=trainer_card,
        main_pokemon=main_pokemon,
        logger=logger,
        day_cutoff=day_cutoff,
        review_day=review_day,
    )


def commit_replay_outcome(
    choice: str,
    outcome_data: dict,
    db,
    settings_obj,
    trainer_card,
    main_pokemon,
    achievements_dict=None,
    logger=None,
    *,
    on_complete=None,
) -> dict:
    """Commit a previewed replay battle (``resolve_next``) exactly once.

    The battle's rewards, its move-use progress, its history entry and marking
    its reviews resolved commit together in one transaction, or not at all. A
    preview whose reviews were already resolved (committed twice, or resolved
    by a bulk run since) or that belongs to another save is refused as stale.
    One whose reviews ran out before anyone fainted has no outcome to save.

    Without ``on_complete`` this runs here and returns the result. With it, the
    database work runs on a background worker, ``on_complete(result)`` gets the
    result on the GUI thread, and this returns ``{"loading": True}``.
    """
    try:
        if not outcome_data:
            return {"success": False, "error": "No pending battle to resolve."}
        if choice not in ("catch", "defeat"):
            return {"success": False, "error": "Choose catch or defeat."}
        if outcome_data.get("unfinished"):
            return {
                "success": False,
                "error": "This battle isn't over yet. Its reviews are still waiting.",
            }
        if choice == "catch" and outcome_data.get("companion_fainted"):
            return {
                "success": False,
                "error": "This battle was lost. Continue to the next one.",
            }

        enemy_pokemon = outcome_data["enemy_pokemon"]
        battle_xp = outcome_data["battle_xp"]
        total_xp = outcome_data["total_xp"]
        accumulated_evs = outcome_data["accumulated_evs"]
        total_trainer_xp = outcome_data["total_trainer_xp"]

        now_ms = int(time.time() * 1000)
        review_ids = list(outcome_data.get("review_ids", []))
        db_identity = outcome_data.get("db_identity") or db.identity_token()

        # Capture the player's study day before queuing any database work.
        today_str = study_day_key()
        gained_cash = 0

        # Calculate CP for the return value
        from ..business import calculate_cp_from_dict

        enemy_dict = enemy_pokemon.to_dict()
        enemy_dict.update(
            {
                "ev": {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
            }
        )
        cp_val = calculate_cp_from_dict(enemy_dict)

        companion_id = outcome_data.get("companion_id", "")
        if not companion_id and main_pokemon:
            companion_id = getattr(main_pokemon, "individual_id", "")
        move_uses = outcome_data.get("move_uses") or {}
        after_commit = []
        trainer_refresh = []
        placeholders = ",".join("?" for _ in review_ids)

        def read_pending():
            """Everything read before the transaction begins.

            Reading inside it would hold a shared lock that a desktop write
            would have to wait out while this commit waits on that write.
            """
            if db.identity_token() != db_identity:
                raise StaleMobileReplay(
                    "This mobile replay belongs to a previous save."
                )
            try:
                current = mobile_permission(db)
            except (RuntimeError, ValueError) as error:
                raise StaleMobileReplay(str(error)) from error
            if (
                "permission" in outcome_data or current.scan is not None
            ) and outcome_data.get("permission") != current:
                raise StaleMobileReplay(
                    "The game changed after this preview. Replay the battle again."
                )
            revlog_ids = []
            if review_ids:
                rows = db.execute(
                    "SELECT revlog_id FROM pending_mobile_battles "
                    f"WHERE resolved = 0 AND id IN ({placeholders})",
                    list(review_ids),
                ).fetchall()
                if len(rows) != len(review_ids):
                    raise StaleMobileReplay("This mobile battle is no longer pending.")
                revlog_ids = [row[0] for row in rows if row[0]]
            # XP-Share (desktop parity): the manual replay-resolve path must
            # split the battling companion's XP with the configured
            # trainer.xp_share target too, exactly like the bulk-resolve commit
            # block and desktop encounter_functions.kill_pokemon.
            share = (
                _xp_share_split(total_xp, companion_id, settings_obj, db=db)
                if choice == "defeat" and companion_id
                else (total_xp, {})
            )
            return revlog_ids, share

        def apply_replay(conn, share, capture):
            nonlocal battle_xp, gained_cash
            grant_xp, share_targets = share
            # 1. Catch logic
            if choice == "catch":
                from .encounter_functions import save_caught_pokemon

                capture_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                enemy_pokemon.captured_date = capture_time
                save_caught_pokemon(
                    enemy_pokemon,
                    nickname=None,
                    achievements=copy.copy(achievements_dict),
                )
                battle_xp = 0

            # 2. Defeat logic. The XP-Share rewards are this transaction's
            # first write, as a desktop reward made meanwhile expects.
            elif choice == "defeat" and companion_id:
                rewards = dict(db=db, logger=logger, after_commit=after_commit)
                if review_ids:
                    # Only a queued replay has reviews to restore.
                    rewards["before_write"] = capture
                for target_id, amount in share_targets.items():
                    if amount > 0:
                        _attribute_xp_and_evs_to_companion(
                            str(target_id),
                            amount,
                            {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
                            settings_obj,
                            battles_fought=0,
                            xp_share=True,
                            **rewards,
                        )
                if grant_xp > 0 or any(accumulated_evs.values()):
                    _attribute_xp_and_evs_to_companion(
                        companion_id,
                        grant_xp,
                        accumulated_evs,
                        settings_obj,
                        defeated_id=enemy_pokemon.id,
                        **rewards,
                    )

            # Losses and zero-XP battles still have a queue and history.
            capture()
            if (
                "permission" in outcome_data
                and not conn.execute(
                    "SELECT 1 FROM captured_pokemon WHERE individual_id=?",
                    (companion_id,),
                ).fetchone()
            ):
                raise StaleMobileReplay(
                    "The companion is no longer available. Replay the battle again."
                )
            if review_ids and settings_obj:
                terms = _cash_terms(db, settings_obj, main_pokemon, today_str)
                gained_cash = terms.reward(len(review_ids))
                _pay_trainer(
                    db,
                    settings_obj,
                    trainer_card,
                    terms,
                    len(review_ids),
                    total_trainer_xp if choice == "defeat" else 0,
                    trainer_refresh,
                )

            # 3. Move-use progress, won, caught or lost alike.
            _commit_move_uses(db, move_uses, after_commit)

            # 4. Mark resolved, exactly the reviews this preview fought.
            if review_ids:
                cards_per_round, _ = _parse_cards_per_round(settings_obj)
                count = _encounter_count(conn, cards_per_round)
                update = conn.execute(
                    "UPDATE pending_mobile_battles SET resolved=1, resolved_at=? "
                    f"WHERE resolved = 0 AND id IN ({placeholders})",
                    [now_ms] + list(review_ids),
                )
                if update.rowcount != len(review_ids):
                    raise StaleMobileReplay("This mobile battle is no longer pending.")

                _save_encounter_count(conn, count + 1)
                _clear_pending_encounter(conn)

            # 5. Save to mobile history
            comp_name = outcome_data.get("companion_name")
            comp_level = outcome_data.get("companion_level")
            comp_shiny = outcome_data.get("companion_shiny", False)
            comp_gift = outcome_data.get("companion_gift", False)
            if not comp_name:
                comp_name = "Companion"
                comp_level = 5
                if choice == "defeat" and main_pokemon:
                    comp_name = getattr(main_pokemon, "display_name", "Companion")
                    comp_level = getattr(main_pokemon, "level", 5)
                    comp_shiny = getattr(main_pokemon, "shiny", False)
                    comp_gift = getattr(main_pokemon, "gift_id", None)

            outcome_val = "caught" if choice == "catch" else "defeated"
            if outcome_data.get("companion_fainted", False):
                outcome_val = "lost"

            if not db.add_mobile_history_entry(
                {
                    "timestamp": now_ms,
                    "enemy_id": enemy_pokemon.id,
                    "enemy_name": enemy_pokemon.display_name,
                    "enemy_level": enemy_pokemon.level,
                    "enemy_shiny": enemy_pokemon.shiny,
                    "companion_name": comp_name,
                    "companion_shiny": bool(comp_shiny),
                    "companion_gift": bool(comp_gift),
                    "companion_level": comp_level,
                    "outcome": outcome_val,
                    "xp_gained": battle_xp if outcome_val == "defeated" else 0,
                    "trainer_xp_gained": total_trainer_xp
                    if outcome_val == "defeated"
                    else 0,
                    "cash_gained": gained_cash,
                }
            ):
                raise RuntimeError("Could not save mobile battle history.")

        def do_db_work():
            # A bulk run can start before the GUI callback arrives. Calculate
            # and record both payouts under the same lock as their history.
            with mobile_sync_guard():
                revlog_ids, share = read_pending()
                with _mobile_transaction(
                    db, kind=choice, expected=outcome_data.get("permission")
                ) as (conn, capture):
                    apply_replay(conn, share, capture)
                if revlog_ids:
                    db.sync_resolutions_to_other_db(revlog_ids, now_ms)
                return db.get_pending_mobile_count(), db._mobile_action

        def on_db_work_done(committed):
            """Publish a committed replay on the GUI thread; always a result."""
            remaining, action = committed
            result = {
                "success": True,
                "outcome": "caught" if choice == "catch" else "defeated",
                "xp_gained": battle_xp,
                "cp": cp_val,
                "remaining": remaining,
                "cash_gained": gained_cash,
            }
            if db.identity_token() != db_identity:
                # Committed to the save that was open; the one open now (and
                # its settings) is untouched.
                return result
            # A later action may have hit the cap or undone this payout. Read
            # the current balances even if the replay itself is now stale.
            _run_after_commit(trainer_refresh, logger)
            if db._mobile_action is not action:
                return result
            try:
                _run_after_commit(after_commit, logger)
                _publish_mobile_queue(db, logger, collection_changed=choice == "catch")
            except Exception as e:
                # The battle is committed; a refresh failure must not make it
                # look unprocessed to the replay.
                if logger:
                    logger.log(
                        "error", f"on_db_work_done in commit_replay_outcome failed: {e}"
                    )
            return result

        def failed(error):
            return {
                "success": False,
                "error": str(error),
                "stale": isinstance(error, StaleMobileReplay),
            }

        if on_complete is None:
            return on_db_work_done(do_db_work())

        from ..background_ops import run_query

        def deliver(remaining):
            try:
                result = on_db_work_done(remaining)
            except Exception as error:
                result = failed(error)
            on_complete(result)

        run_query(do_db_work, deliver, lambda error: on_complete(failed(error)))
        return {"loading": True}
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
            "stale": isinstance(e, StaleMobileReplay),
        }


def refresh_companion(main, record, *, heal=False, active_logger=None):
    from .burmy import refresh_cloak

    main.xp = record.get("xp", 0)
    main.level = record["level"]
    main.ev = record.get("ev", {}).copy()
    main.friendship = record.get("friendship", 0)
    refresh_cloak(main, record)
    main.pokemon_defeated = record.get("pokemon_defeated", 0)
    if isinstance(record.get("attacks"), list):
        main.attacks = list(record["attacks"])
    main.evo_condition = record.get("evo_condition", 0)
    main.invalidate_cp_cache()
    if heal and record.get("current_hp") is not None:
        # The reward's level-up heal must reach the live Pokemon and any
        # ongoing battle, or the next turn writes the old HP back.
        main.update_stats(current_hp=record["current_hp"])
        try:
            from ..battle_loop import _state
            from ..poke_engine_hooks import (
                sync_active_pokemon_hp,
                sync_active_pokemon_stats,
            )

            # The new level's stats too, as the desktop level-up does.
            sync_active_pokemon_stats(_state.new_state, main)
            sync_active_pokemon_hp(_state.new_state, main)
        except Exception as error:
            if active_logger:
                active_logger.log(
                    "warning", f"Could not refresh levelled-up battle HP: {error}"
                )
    else:
        main.update_stats()


def _attribute_xp_and_evs_to_companion(
    companion_id: str,
    xp_gained: int,
    ev_yield_gained: dict,
    settings_obj,
    battles_fought=1,
    db=None,
    logger=None,
    *,
    xp_share=False,
    after_commit=None,
    before_write=None,
    defeated_id=None,
) -> None:
    """Atomically reward the current recipient, then publish UI/live updates.

    Inside a caller's transaction pass ``after_commit`` (a list): the live
    Pokémon is then refreshed from the committed record by a callback the
    caller runs once its transaction commits, never before.
    """
    if not companion_id or (
        xp_gained <= 0 and not any(ev_yield_gained.values()) and battles_fought <= 0
    ):
        return
    from ..services import services
    from .. import utils
    from .auto_move_replacement import auto_move_replacement_enabled, saved_moves
    from .burmy import mark_cloak_as_caught, show_cloak_in_pc
    from .drawing_utils import show_message
    from .pokedex_functions import saved_pokemon_name

    if db is None:
        db = services.db
    identity = db.identity_token()
    main = services.main_pokemon
    in_bulk = getattr(utils, "in_bulk_resolve", False)
    active_logger = logger or services.logger
    with db.pokemon_reward_transaction(
        companion_id, expected_db_identity=identity
    ) as pokemon:
        if before_write:
            before_write()
        if pokemon is None:
            return
        old_id = pokemon.get("id")
        moves_before = saved_moves(pokemon)
        batch = db._get_connection()._moves_before_rewards
        if batch is not None:
            # One batch can reward a Pokémon twice. Its message and Take back are
            # about the whole batch, not about a set it only had for a moment.
            moves_before = batch.setdefault(companion_id, moves_before)
        messages, learned, pending = _calculate_mobile_reward(
            pokemon,
            xp_gained,
            ev_yield_gained,
            settings_obj,
            battles_fought,
            xp_share=xp_share,
            defeated_id=defeated_id,
            moves_before=moves_before,
        )
        if pending:
            db.queue_mobile_moves(pokemon, pending)

    has_new_cloak = pokemon.get("id") != old_id
    if has_new_cloak and after_commit is not None:
        # Part of the caller's transaction, so that Undo knows of it.
        mark_cloak_as_caught(db, pokemon["id"])

    def still_active():
        return (
            services.db is db
            and db.identity_token() == identity
            and main is not None
            and services.main_pokemon is main
            and getattr(main, "individual_id", None) == companion_id
        )

    def refresh_committed_reward():
        if has_new_cloak and after_commit is None and db.identity_token() == identity:
            mark_cloak_as_caught(db, pokemon["id"])
        if still_active():
            committed = db.get_pokemon(companion_id)
            if committed is not None:
                refresh_companion(
                    main, committed, heal=heal_pending, active_logger=active_logger
                )
        if has_new_cloak:
            show_cloak_in_pc()

    def replaced_moves():
        """Nobody was asked about an automatic choice, so say what it was."""
        if learned and services.db is db and db.identity_token() == identity:
            name = saved_pokemon_name(pokemon)
            return companion_id, name, moves_before, pokemon["attacks"]

    for kind, message in messages:
        if kind != "level" and active_logger:
            active_logger.log(kind, message)

    auto_moves = auto_move_replacement_enabled(settings_obj)
    heal_pending = any(kind == "level" for kind, _ in messages)
    if after_commit is not None:
        if (
            heal_pending
            and not xp_share
            and still_active()
            and services.achievements is not None
        ):
            # Persist the badge in the same transaction as the level-up.
            db.save_badge("5", {"achieved": True})

            def award_level_badge():
                if still_active() and db.get_badge("5"):
                    services.achievements["5"] = True

            after_commit.append(award_level_badge)

        # _publish_mobile_queue schedules a single move picker pass for the
        # entire replay or Resolve All batch, after all recipients are saved.
        after_commit.append(refresh_committed_reward)
        if auto_moves:
            after_commit.append(replaced_moves)
        return

    def notify_level_up():
        if not still_active() or in_bulk:
            return
        for kind, message in messages:
            if kind == "level":
                if active_logger:
                    active_logger.game_log(f"Level Up: {message}")
                show_message(message, "#6A4DAC")
                if (
                    settings_obj
                    and settings_obj.get("gui.pop_up_dialog_message_on_defeat") is True
                    and active_logger
                ):
                    active_logger.log_and_showinfo("info", message)
        for move in () if auto_moves else learned:
            show_message(f"{saved_pokemon_name(pokemon)} learned {move}!", "#6A4DAC")

    # Standalone rewards have no batch callback. Publish their UI and live
    # state on the main thread too, with each step isolated from UI failures.
    callbacks = []
    if still_active() or has_new_cloak:
        callbacks.extend([refresh_committed_reward, notify_level_up])
    if auto_moves:
        callbacks.append(replaced_moves)
    if pending and not in_bulk:
        from .mobile_moves import offer_mobile_moves

        callbacks.append(lambda: offer_mobile_moves(db, identity))
    _run_after_commit(callbacks, active_logger)


def _calculate_mobile_reward(
    pkmndata,
    xp_gained,
    ev_yield_gained,
    settings_obj,
    battles_fought,
    *,
    xp_share,
    defeated_id=None,
    moves_before=None,
):
    """Mutate a locked current record; return notifications and deferred choices.

    ``defeated_id`` is the last Pokémon it defeated, which decides Burmy's cloak.
    ``moves_before`` are the moves from before an earlier reward in the same
    transaction. No UI or live singleton mutations may happen until the database
    write succeeds.
    """
    from .. import utils
    from .burmy import change_cloak
    from .pokedex_functions import saved_pokemon_name
    from .pokemon_functions import (
        find_experience_for_level,
        get_levelup_move_for_pokemon,
    )
    from .auto_move_replacement import (
        MAX_MOVES,
        auto_move_replacement_enabled,
        saved_moves,
    )
    from .move_locks import change_moves
    from .trainer_functions import auto_learn_moves
    from ..business import update_saved_cp
    from ..pyobj.pokemon_obj import PokemonObject

    raw_current_hp = pkmndata.get("current_hp")
    if raw_current_hp is None:
        raw_current_hp = pkmndata.get("hp")
    saved_current_hp = None
    if raw_current_hp is not None and not isinstance(raw_current_hp, bool):
        try:
            saved_current_hp = max(0, int(raw_current_hp))
        except (TypeError, ValueError, OverflowError):
            saved_current_hp = None

    pkmndata.pop("hp", None)

    growth_rate = pkmndata.get("growth_rate", "medium-fast")
    level = int(pkmndata.get("level", 1))
    xp = int(pkmndata.get("xp", 0))
    remove_cap = settings_obj.get("misc.remove_level_cap") if settings_obj else False

    experience_req = int(find_experience_for_level(growth_rate, level, remove_cap))
    if remove_cap:
        xp += xp_gained
        level_cap = None
    elif level < 100:
        xp += xp_gained
        level_cap = 100
    else:
        # At (or, with the cap switched back on, above) the cap: nothing to add.
        level_cap = 100

    messages, learned, pending = [], [], []
    offered = []

    levels_gained = 0
    # level-ups
    while int(find_experience_for_level(growth_rate, level, remove_cap)) < xp and (
        level_cap is None or level < level_cap
    ):
        if levels_gained >= 10:
            messages.append(
                (
                    "error",
                    f"Mobile sync level-up loop exceeded safety cap of 10 for {pkmndata.get('name')}",
                )
            )
            next_level_cost = int(
                find_experience_for_level(growth_rate, level, remove_cap)
            )
            xp = max(0, next_level_cost - 1)
            break
        levels_gained += 1
        level += 1
        msg = f"Your {saved_pokemon_name(pkmndata)} is now level {level} !"

        messages.append(("level", msg))

        xp = int(max(0, xp - int(experience_req)))
        experience_req = int(find_experience_for_level(growth_rate, level, remove_cap))

        # Compare all moves earned by a multi-level reward together.
        name_lower = pkmndata.get("name", "").lower()
        offered.extend(get_levelup_move_for_pokemon(name_lower, level) or ())

    pkmndata["level"] = level
    pkmndata["xp"] = xp

    # EV Updates
    if "ev" not in pkmndata or not isinstance(pkmndata["ev"], dict):
        pkmndata["ev"] = {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0}
    else:
        pkmndata["ev"] = _normalize_ev_yield(pkmndata["ev"])

    # IV Updates/Defaults
    def normalize_iv(value):
        try:
            return max(0, min(31, int(value)))
        except (TypeError, ValueError):
            return 15

    if "iv" not in pkmndata or not isinstance(pkmndata["iv"], dict):
        pkmndata["iv"] = {
            "hp": 15,
            "atk": 15,
            "def": 15,
            "spa": 15,
            "spd": 15,
            "spe": 15,
        }
    else:
        # Ensure all keys exist and are valid integers between 0 and 31
        pkmndata["iv"] = {
            k: normalize_iv(pkmndata["iv"].get(k, 15))
            for k in ("hp", "atk", "def", "spa", "spd", "spe")
        }

    normalized_yield = {
        "hp": ev_yield_gained.get("hp", 0),
        "attack": ev_yield_gained.get("attack", 0) + ev_yield_gained.get("atk", 0),
        "defense": ev_yield_gained.get("defense", 0) + ev_yield_gained.get("def", 0),
        "special-attack": ev_yield_gained.get("special-attack", 0)
        + ev_yield_gained.get("spa", 0),
        "special-defense": ev_yield_gained.get("special-defense", 0)
        + ev_yield_gained.get("spd", 0),
        "speed": ev_yield_gained.get("speed", 0) + ev_yield_gained.get("spe", 0),
    }

    held_item = pkmndata.get("held_item", None)
    if held_item == "macho-brace":
        for stat in normalized_yield:
            normalized_yield[stat] *= 2
    else:
        power_item_mapping = {
            "power-weight": "hp",
            "power-bracer": "attack",
            "power-belt": "defense",
            "power-lens": "special-attack",
            "power-band": "special-defense",
            "power-anklet": "speed",
        }
        if held_item in power_item_mapping:
            stat_to_boost = power_item_mapping[held_item]
            normalized_yield[stat_to_boost] += 8

    ev_yield = utils.limit_ev_yield(pkmndata["ev"], normalized_yield)
    pkmndata["ev"]["hp"] += ev_yield["hp"]
    pkmndata["ev"]["atk"] += ev_yield["attack"]
    pkmndata["ev"]["def"] += ev_yield["defense"]
    pkmndata["ev"]["spa"] += ev_yield["special-attack"]
    pkmndata["ev"]["spd"] += ev_yield["special-defense"]
    pkmndata["ev"]["spe"] += ev_yield["speed"]

    # Recompute stats
    base_stats = pkmndata.get("base_stats")
    from .pokedex_functions import is_valid_base_stats

    if not is_valid_base_stats(base_stats):
        # Fall back to stats key if it contains original stats (before scaling/growth)
        base_stats = base_stats or pkmndata.get("stats")

        # Fall back to pokedex search
        if not is_valid_base_stats(base_stats):
            from .pokedex_functions import search_pokedex

            base_stats = search_pokedex(pkmndata.get("name", ""), "baseStats") or {}

        if is_valid_base_stats(base_stats):
            pkmndata["base_stats"] = base_stats
        else:
            messages.append(
                (
                    "warning",
                    f"Could not resolve base_stats for {pkmndata.get('name')!r} "
                    f"({pkmndata.get('individual_id')}); stats left unscaled.",
                )
            )

    if is_valid_base_stats(base_stats):
        pkmndata["stats"] = {
            k: PokemonObject.calc_stat(
                k,
                int(val),
                level,
                pkmndata["iv"][k],
                pkmndata["ev"][k],
                pkmndata.get("nature", "serious"),
                # Species-aware so the hp entry is a true max HP (Shedinja: 1).
                pokemon_id=pkmndata.get("id"),
                pokemon_name=pkmndata.get("name"),
            )
            for k, val in base_stats.items()
            if k in ("hp", "atk", "def", "spa", "spd", "spe")
        }
        max_hp = int(pkmndata["stats"].get("hp", 15))
        # Levelling up fully heals the Pokemon to its new max HP, as on desktop.
        if saved_current_hp is None or levels_gained > 0:
            pkmndata["current_hp"] = max_hp
            if (
                levels_gained > 0
                and str(pkmndata.get("battle_status") or "").strip().lower()
                == "fainted"
            ):
                pkmndata["battle_status"] = "fighting"
        else:
            pkmndata["current_hp"] = min(saved_current_hp, max_hp)
    elif saved_current_hp is not None:
        # Unscaled stats give no maximum to clamp against. Keep the HP the
        # record arrived with, which the dropped legacy key may have held.
        pkmndata["current_hp"] = saved_current_hp

    # The level, EVs, IVs and base stats are final from here on.
    update_saved_cp(pkmndata)

    friendship = int(pkmndata.get("friendship", 0))
    friendship_gain = random.randint(1, 2) if xp_share else random.randint(5, 9)
    if pkmndata.get("held_item") == "soothe-bell":
        friendship_gain = int(friendship_gain * 1.5)
    friendship += friendship_gain
    # Keep lifetime friendship uncapped, matching desktop and XP Share rewards.
    pkmndata["friendship"] = friendship

    pkmndata["pokemon_defeated"] = (
        int(pkmndata.get("pokemon_defeated", 0)) + battles_fought
    )

    change_cloak(pkmndata, defeated_id)

    if offered:
        attacks = saved_moves(pkmndata)
        if attacks is None:
            messages.append(
                ("warning", "Skipping move learning for an unreadable moveset.")
            )
            # Mobile offers can wait until the moves are readable again.
            return messages, learned, list(dict.fromkeys(offered))
        chosen = None
        automatic = auto_move_replacement_enabled(settings_obj)
        if automatic:
            chosen = auto_learn_moves(pkmndata, attacks, offered)
        if chosen is not None:
            learned = [move for move in chosen if move not in attacks]
            attacks = chosen
        else:
            for move in offered:
                if move in attacks or move in pending:
                    continue
                if len(attacks) < MAX_MOVES:
                    attacks.append(move)
                    learned.append(move)
                else:
                    pending.append(move)
        change_moves(pkmndata, attacks, automatic=automatic, before=moves_before)

    return messages, learned, pending
