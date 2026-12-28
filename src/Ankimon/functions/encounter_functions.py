from __future__ import annotations

import json
import math
import os
import random
import sqlite3
import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Literal, Optional, Union

from ..services import services
from ..reviewer_notifications import (
    reviewer_popups_muted,
    reviewer_tooltip as tooltip,
    show_battle_info,
)
from ..events import events
from ..functions.pokemon_functions import (
    find_experience_for_level,
    get_levelup_move_for_pokemon,
    pick_random_gender,
    shiny_chance,
)
from ..functions.pokedex_functions import (
    check_evolution_for_pokemon,
    get_all_pokemon_moves,
    get_base_experience,
    get_effort_values,
    get_growth_rate,
    get_pokemon_diff_lang_name,
    get_pretty_name_for_name,
    return_name_for_id,
    safe_int,
    search_pokedex,
    search_pokedex_by_id,
    is_pokedex_complete,
    maybe_grant_shiny_charm,
)
from ..functions.friendship_evolution import (
    check_friendship_evolution_for_pokemon,
    is_evening,
)
from ..pyobj.error_handler import show_warning_with_traceback
from ..functions.auto_move_replacement import (
    auto_move_replacement_enabled,
    saved_moves,
)
from ..functions.trainer_functions import (
    fit_new_moves,
    learned_moves_message,
    xp_share_gain_exp,
)
from ..functions.badges_functions import check_for_badge, receive_badge
from ..functions.drawing_utils import show_message
from ..utils import (
    get_ev_spread,
    get_tier_by_id,
    has_tier,
    limit_ev_yield,
    load_collected_pokemon_ids,
    play_effect_sound,
    scale_ev_spread_to_level,
)
from ..business import calc_experience, calculate_cp_from_dict
from ..const import gen_ids
from .hp_recovery import keep_rest_clock
from .encounter_persistence import (
    ENCOUNTER_KEY,
    encounter_to_dict,
    mark_encounter_active,
    save_current_encounter,
)
from .spinda import SPINDA_ID
from .spinda_sprites import schedule_cleanup
from . import burmy, encounter_data

if TYPE_CHECKING:
    # Type-hint-only imports (several pull in Qt). `from __future__ import
    # annotations` keeps the signatures below as strings so these never run.
    from ..pyobj.ankimon_tracker import AnkimonTracker
    from ..pyobj.pokemon_obj import PokemonObject
    from ..pyobj.reviewer_obj import Reviewer_Manager
    from ..pyobj.test_window import TestWindow
    from ..pyobj.trainer_card import TrainerCard
    from ..pyobj.InfoLogger import ShowInfoLogger
    from ..pyobj.evolution_window import EvoWindow
    from ..pyobj.translator import Translator

# Shared singletons used as bare module globals below. They are bound to the live
# registry objects by core.bind_runtime_globals() after composition, exactly as
# the old `from ..singletons import ...` did (a snapshot of stable objects).
# Function parameters of the same name shadow these where the faint/defeat
# helpers operate on the Pokemon passed in.
main_pokemon = None
ankimon_tracker_obj = None
trainer_card = None
settings_obj = None
translator = None
ankimon_db = None

# The Rare Encounter Alert groups a wild Pokémon can belong to, in the order
# Settings lists them. Each entry pairs its switch with the encounter tier it
# looks for (the stored tier name) and the words Settings calls it by. Regional
# forms, uncollected forms and wishlist entries are not tiers;
# rare_encounter_reasons() checks them below.
_ENCOUNTER_ALERT_TIERS = (
    ("gui.encounter_alert_legendary", "Legendary", "Legendary"),
    ("gui.encounter_alert_mythical", "Mythical", "Mythical"),
    ("gui.encounter_alert_ultra", "Ultra", "Ultra Beast"),
    ("gui.encounter_alert_paradox", "Paradox", "Paradox"),
    ("gui.encounter_alert_mega", "Mega", "Mega"),
    ("gui.encounter_alert_gmax", "Gmax", "Gigantamax"),
)

# The order the pop-up names the groups in: a new encounter leads, the
# always-catch wishlist follows, then the tiers, with the forms that only
# modify another name — and event starters, which are not a switch — at the
# end.
_ENCOUNTER_ALERT_POPUP_ORDER = (
    ("New Encounter", "new"),
    ("Wishlist", "wishlist"),
    ("Mythical", "mythical"),
    ("Legendary", "legendary"),
    ("Paradox", "paradox"),
    ("Ultra Beast", "ultra"),
    ("Regional Form", "regional"),
    ("Mega", "mega"),
    ("Gigantamax", "gmax"),
    ("Starter", "starter"),
)


def _popup_groups(reasons: list[str]) -> list[str]:
    """The alert group keys a pop-up names, in the pop-up's own order."""
    return [key for label, key in _ENCOUNTER_ALERT_POPUP_ORDER if label in reasons]


def _alert_enabled(key: str) -> bool:
    """Read a Rare Encounter Alert switch, falling back to its schema default
    where no settings are bound (early boot, bare module tests)."""
    if settings_obj is None:
        from ..pyobj.settings import DEFAULT_CONFIG

        return bool(DEFAULT_CONFIG.get(key, False))
    return bool(settings_obj.get(key, False))


def rare_encounter_reasons(pokemon) -> list[str]:
    """Which alert groups a wild Pokémon belongs to, in Settings' order.

    Each group only counts while its switch in Settings → HUD & reviewer →
    Messages → Rare encounter customisation is on.
    """
    reasons = []
    for key, tier, label in _ENCOUNTER_ALERT_TIERS:
        if _alert_enabled(key) and has_tier(pokemon.tier, tier):
            reasons.append(label)
    # Starter encounters come from events, never from the wild rolls, and
    # have always alerted; they stay outside the switches.
    if has_tier(pokemon.tier, "Starter"):
        reasons.append("Starter")
    if _alert_enabled("gui.encounter_alert_regional") and _is_regional_form(pokemon):
        reasons.append("Regional Form")
    if _alert_enabled("gui.encounter_alert_new") and not _is_collected(pokemon):
        reasons.append("New Encounter")
    if _alert_enabled("gui.encounter_alert_wishlist") and _is_on_wishlist(pokemon):
        reasons.append("Wishlist")
    return reasons


def is_rare_encounter(pokemon) -> bool:
    """Whether a wild Pokémon deserves a fuss: shiny, or in an alerted group."""
    return bool(pokemon.shiny) or bool(rare_encounter_reasons(pokemon))


def _is_regional_form(pokemon) -> bool:
    """Whether this exact form is a regional form of its species."""
    pokemon_id = getattr(pokemon, "id", None)
    try:
        return (
            pokemon_id is not None
            and int(pokemon_id) in encounter_data.REGIONAL_FORM_REGION
        )
    except (TypeError, ValueError):
        return False


def _is_collected(pokemon) -> bool:
    """Whether the player has this exact form, by their What Counts as
    Collected? choice — the same check a faint-time auto-catch makes."""
    pokemon_id = getattr(pokemon, "id", None)
    if pokemon_id is None:
        return True  # an unknown form cannot claim to be new
    try:
        if auto_catch_uses_collection(settings_obj) and services.db is not None:
            return bool(services.db.owns_pokemon_id(pokemon_id))
        return pokemon_id in load_collected_pokemon_ids()
    except Exception:
        return True


def _is_on_wishlist(pokemon) -> bool:
    """Whether this Pokémon is on the Always Catch Wishlist."""
    pokemon_id = getattr(pokemon, "id", None)
    if pokemon_id is None:
        return False
    wishlist = settings_obj.get("battle.auto_catch_wishlist", []) if settings_obj else []
    return is_on_catch_wishlist(pokemon_id, wishlist)


def _tell(message):
    """Show a tooltip, unless the player turned pop-ups off. Onigiri puts its own
    function in place of ``tooltip`` in this module, and that one doesn't ask."""
    if not reviewer_popups_muted():
        tooltip(message)


def _disp_name(pokemon) -> str:
    """Localized display name for a PokemonObject, with an English fallback."""
    return getattr(pokemon, "display_name", None) or get_pretty_name_for_name(
        getattr(pokemon, "name", "")
    )


def _lang_id() -> int:
    try:
        return int(services.settings.get("misc.language", 9))
    except Exception:
        return 9


def _evo_display_name(evo_id, fallback: str) -> str:
    """Localized name for an evolution target id; ``fallback`` if unavailable."""
    try:
        name = get_pokemon_diff_lang_name(int(evo_id), _lang_id())
        if name and name != "No Translation in this language":
            return name
    except Exception:
        pass
    return fallback


_regional_lookup_built = False


def _build_regional_lookup() -> None:
    """Populates encounter_data.REGIONAL_FORM_LOOKUP from pokedex.json.

    Maps species_id -> {region -> [actual_id, ...]} for all encounterable
    regional forms. Called lazily on first use via
    :func:`_get_regional_form_lookup` (import-time file IO is not allowed on
    main). Silently no-ops if pokedex.json is unavailable (e.g. first-run
    before data files exist).
    """
    try:
        from ..functions.pokedex_functions import _load_pokedex_cache

        pokedex = _load_pokedex_cache()
        aid_to_sid: dict[int, int] = {
            v["actual_id"]: v["species_id"]
            for v in pokedex.values()
            if "actual_id" in v and "species_id" in v
        }
        for region, aids in encounter_data.REGIONAL_FORMS.items():
            for aid in aids:
                sid = aid_to_sid.get(aid)
                if sid is None:
                    continue
                region_map = encounter_data.REGIONAL_FORM_LOOKUP.setdefault(sid, {})
                region_map.setdefault(region, []).append(aid)
    except Exception as e:
        print(f"[Ankimon] Warning: Could not build regional form lookup: {e}")


def _get_regional_form_lookup():
    """Return encounter_data.REGIONAL_FORM_LOOKUP, building it on first use.

    Lazy re-expression of exp's module-level ``_build_regional_lookup()`` call:
    the first encounter that needs regional-form data triggers the (one-off)
    pokedex.json read; importing this module stays IO-free.
    """
    global _regional_lookup_built
    if not _regional_lookup_built:
        _build_regional_lookup()
        _regional_lookup_built = True
    return encounter_data.REGIONAL_FORM_LOOKUP


def _in_bulk_resolve() -> bool:
    """True while the mobile-sync bulk resolver is replaying reviews.

    ``utils.in_bulk_resolve`` is set by the mobile-review sync leaf (F29),
    which has not landed on main yet — ``getattr`` keeps this a safe ``False``
    until it does. While bulk-resolving, per-battle tooltips/dialogs are
    suppressed so replaying a large backlog cannot spam the UI.
    """
    from .. import utils

    return bool(getattr(utils, "in_bulk_resolve", False))


_percentages_cache = {
    "percentages": None,
    "total_reviews": None,
    "trainer_level": None,
    "main_pokemon_level": None,
    "daily_average": None,
}

# ==============================================================================
# ENCOUNTER OVERHAUL CONFIGURATION (DEVELOPER TOGGLES & BALANCING COEFFICIENTS)
# ==============================================================================
USE_OVERHAUL_ENCOUNTER_SYSTEM = False

# EP Mastery Index Components Weights
EP_WEIGHT_TRAINER_LEVEL = 0.25  # T_norm weight
EP_WEIGHT_DEX_COMPLETION = 0.25  # D_norm weight
EP_WEIGHT_SESSION_PROGRESS = 0.25  # S_norm weight
EP_WEIGHT_CORE_TEAM_POWER = 0.25  # C_norm weight

# Scale limits for EP components
TRAINER_LEVEL_CAP = 50.0
CORE_TEAM_POWER_CAP = 16000.0

# Master Rarity Parameters: (Beginner Base Rate, Master Max Rate)
OVERHAUL_TIER_PARAMS = {
    "Normal": (96.78, 82.70),
    "Baby": (2.30, 3.0),
    "Ultra": (0.35, 4.50),
    "Paradox": (0.20, 2.00),
    "Gmax": (0.15, 2.50),
    "Starter": (0.10, 1.80),
    "Mega": (0.05, 1.50),
    "Legendary": (0.05, 1.50),
    "Mythical": (0.02, 0.50),
}

# Main Pokémon level thresholds for unlocking tiers
OVERHAUL_LEVEL_THRESHOLDS = {
    "Ultra": 30,
    "Legendary": 50,
    "Paradox": 55,
    "Mega": 60,
    "Gmax": 65,
    "Mythical": 75,
    "Starter": 80,
}

# Dry spell thresholds for independent pity (Pi reviews)
OVERHAUL_PITY_THRESHOLDS = {
    "Ultra": 100,
    "Gmax": 150,
    "Starter": 175,
    "Paradox": 180,
    "Mega": 200,
    "Legendary": 200,
    "Mythical": 400,
}

# Pity divisor/scaling factor (the quadratic denominator)
OVERHAUL_PITY_DIVISOR = 50.0
# ==============================================================================

# AUTO-BATTLE OVERRIDE SYSTEM
# Override state for auto-battle: None, "catch", or "defeat"
_auto_battle_override: Optional[Literal["catch", "defeat"]] = None


def get_auto_battle_setting(settings_source=None) -> int:
    """Read ``battle.automatic_battle`` clamped to the valid [0, 3] range.

    Centralizes the parse-with-fallback logic that used to be copy-pasted
    across ``handle_enemy_faint`` and the reviewer-button shortcut functions
    (with drifting exception handling between the copies). Falls back to 0
    (manual mode) on any missing/non-numeric/out-of-range value.
    """
    source = settings_source if settings_source is not None else settings_obj
    try:
        value = int(source.get("battle.automatic_battle"))
        if not (0 <= value <= 3):
            return 0
        return value
    except (ValueError, TypeError):
        return 0


def auto_catch_uses_collection(settings_source) -> bool:
    """Use current ownership unless the player chose permanent Ankidex history."""
    return (
        settings_source is None
        or settings_source.get("battle.auto_catch_scope") != "history"
    )


def toggle_auto_battle_override(
    action: Literal["catch", "defeat"],
) -> Optional[Literal["catch", "defeat"]]:
    """
    Toggle the auto-battle override for the current encounter.

    Args:
        action: "catch" or "defeat"

    Returns:
        Current override state as a string: None, "catch", or "defeat"
    """
    global _auto_battle_override

    # If the same action is already set, clear it (toggle off)
    if _auto_battle_override == action:
        _auto_battle_override = None
        _tell("Override removed: Auto-battle behavior restored")
    else:
        # Set the new override
        _auto_battle_override = action
        action_display = "Catch" if action == "catch" else "Defeat"
        _tell(f"Override set: Will {action_display} when fainted!")

    return _auto_battle_override


def get_auto_battle_override() -> Optional[Literal["catch", "defeat"]]:
    """Get the current override state."""
    return _auto_battle_override


def clear_auto_battle_override() -> None:
    """Clear the override state (called when a new encounter starts)."""
    global _auto_battle_override
    _auto_battle_override = None


def calculate_mastery_index_ep(total_reviews, daily_average, trainer_level):
    """
    Calculate the Encounter Potential (EP) Mastery Index (0.0 to 100.0).
    EP = 0.25 * T_norm + 0.25 * D_norm + 0.25 * S_norm + 0.25 * C_norm
    """
    # 1. T_norm (Trainer Level)
    level_val = trainer_level if trainer_level is not None else 1
    t_norm = min((level_val / TRAINER_LEVEL_CAP) * 100.0, 100.0)

    # 2. D_norm (Pokedex Completion)
    d_norm = 0.0
    try:
        from ..functions.pokedex_functions import _load_pokedex_cache

        pokedex_data = _load_pokedex_cache()
        db = services.db
        if pokedex_data and db is not None:
            caught_ids = db.get_all_pokemon_ids()
            caught_species = set()
            for pid in caught_ids:
                if pid >= 10000:
                    name = search_pokedex_by_id(pid)
                    if name and name != "Pokémon not found":
                        base_id = safe_int(search_pokedex(name, "species_id"))
                        if base_id:
                            caught_species.add(base_id)
                else:
                    caught_species.add(pid)

            unique_species_in_game = {
                safe_int(v.get("species_id"))
                for v in pokedex_data.values()
                if v.get("species_id")
            }
            unique_species_in_game.discard(0)
            total_species_count = (
                len(unique_species_in_game) if unique_species_in_game else 1
            )
            d_norm = (
                len(caught_species & unique_species_in_game) / total_species_count
            ) * 100.0
    except Exception as e:
        print(f"[Ankimon] Warning: Error calculating Dex Completion for EP: {e}")

    # 3. S_norm (Session Progress)
    daily_goal = daily_average if daily_average and daily_average > 0 else 100.0
    s_norm = min((total_reviews / daily_goal) * 100.0, 100.0)

    # 4. C_norm (Core Team Power)
    c_norm = 0.0
    try:
        db = services.db
        if db is not None:
            all_pkmn = db.get_all_pokemon()
            if all_pkmn:
                cps = []
                for p in all_pkmn:
                    try:
                        cp = calculate_cp_from_dict(p)
                        cps.append(cp)
                    except Exception:
                        pass
                cps.sort(reverse=True)
                top_6 = cps[:6]
                avg_top_6_cp = sum(top_6) / len(top_6) if top_6 else 0.0
                c_norm = min((avg_top_6_cp / CORE_TEAM_POWER_CAP) * 100.0, 100.0)
    except Exception as e:
        print(f"[Ankimon] Warning: Error calculating Core Team Power for EP: {e}")

    ep = (
        (EP_WEIGHT_TRAINER_LEVEL * t_norm)
        + (EP_WEIGHT_DEX_COMPLETION * d_norm)
        + (EP_WEIGHT_SESSION_PROGRESS * s_norm)
        + (EP_WEIGHT_CORE_TEAM_POWER * c_norm)
    )
    return max(0.0, min(ep, 100.0))


def load_pity_trackers(db=None) -> dict:
    """Load the per-tier dry-spell counters persisted via the user_data table.

    ``db`` defaults to :data:`services.db`. The encounter-rate simulator (F23)
    injects an explicit provider so it can read the live pity counters
    read-only without mutating the global service registry.
    """
    default_pity = {
        "Ultra": 0,
        "Gmax": 0,
        "Starter": 0,
        "Paradox": 0,
        "Mega": 0,
        "Legendary": 0,
        "Mythical": 0,
    }
    try:
        if db is None:
            db = services.db
        if db is not None:
            stored = db.get_user_data("ankimon_pity_trackers")
            if isinstance(stored, dict):
                for k in default_pity:
                    if k in stored:
                        default_pity[k] = int(stored[k])
    except Exception as e:
        print(f"[Ankimon] Warning: Error loading pity trackers: {e}")
    return default_pity


def save_pity_trackers(trackers: dict):
    """Persist the per-tier dry-spell counters via the user_data table."""
    try:
        db = services.db
        if db is not None:
            db.set_user_data("ankimon_pity_trackers", trackers)
    except Exception as e:
        print(f"[Ankimon] Warning: Error saving pity trackers: {e}")


def _modify_percentages_overhaul(
    total_reviews, daily_average, trainer_level, *, main_level=None, ep=None, db=None
):
    """
    Overhaul calculation for encounter percentages based on the Mastery Index (EP),
    Exponential Rarity Scaling, and Independent Pity systems.

    The ``main_level``/``ep``/``db`` arguments are simulation-injection hooks used
    by the encounter-rate simulator (F23). They all default to the live behaviour
    so ordinary callers are unaffected:

    * ``ep`` — a pre-computed Mastery Index (0-100). When ``None`` it is derived
      from live pokedex/team state via :func:`calculate_mastery_index_ep`.
    * ``main_level`` — main-Pokémon level for the tier gates. When ``None`` the
      live ``main_pokemon`` global is used.
    * ``db`` — read-only provider for the pity lookup; defaults to services.db.
    """
    if ep is None:
        ep = calculate_mastery_index_ep(total_reviews, daily_average, trainer_level)

    # Generate base weights
    weights = {}
    for tier, (base, max_val) in OVERHAUL_TIER_PARAMS.items():
        weights[tier] = base * ((max_val / base) ** (ep / 100.0))

    # Apply level thresholds
    if main_level is not None:
        level_val = main_level
    else:
        level_val = (
            main_pokemon.level
            if main_pokemon
            and hasattr(main_pokemon, "level")
            and main_pokemon.level is not None
            else 1
        )
    for tier, limit in OVERHAUL_LEVEL_THRESHOLDS.items():
        if level_val < limit:
            weights[tier] = 0.0

    # Apply pity multipliers (read-only; simulation never persists trackers)
    pity_trackers = load_pity_trackers(db=db)
    for tier in OVERHAUL_PITY_THRESHOLDS:
        p_i = pity_trackers.get(tier, 0)
        t_i = OVERHAUL_PITY_THRESHOLDS[tier]
        multiplier = 1.0 + (max(0, (p_i - t_i) / OVERHAUL_PITY_DIVISOR)) ** 2
        weights[tier] = weights[tier] * multiplier

    total_sum = sum(weights.values())
    percentages = {}
    for tier in weights:
        percentages[tier] = (
            (weights[tier] / total_sum) * 100.0 if total_sum > 0.0 else 0.0
        )

    return percentages


def modify_percentages(total_reviews, daily_average, trainer_level, *, main_level=None):
    """
    Modify Pokémon encounter percentages based on total reviews, trainer level, and main Pokémon level.

    Thin dispatcher: routes to the overhaul or legacy calculation based on the
    active system flag. The simulator (F23) calls the ``_modify_percentages_*``
    helpers directly with injected state, so it never has to flip this module's
    ``USE_OVERHAUL_ENCOUNTER_SYSTEM`` global. ``main_level`` is forwarded to the
    helpers' injection hook; ``None`` keeps the live ``main_pokemon`` global.
    """
    if USE_OVERHAUL_ENCOUNTER_SYSTEM:
        return _modify_percentages_overhaul(
            total_reviews, daily_average, trainer_level, main_level=main_level
        )
    return _modify_percentages_legacy(
        total_reviews, daily_average, trainer_level, main_level=main_level
    )


def _modify_percentages_legacy(
    total_reviews, daily_average, trainer_level, *, main_level=None
):
    """
    Legacy calculation for encounter percentages (review-ratio buckets +
    trainer-level boost + main-Pokémon-level tier gates).

    ``main_level`` is a simulation-injection hook (F23); when ``None`` the live
    ``main_pokemon`` global is used and the single-slot performance cache is
    active. When a level is injected the cache is bypassed entirely so the
    simulator can never read or poison the live gameplay cache.
    """
    # None-safe: the module global is bound by core.bind_runtime_globals()
    # after composition; fall back to level 1 while unbound (mirrors the
    # guard in _modify_percentages_overhaul).
    if main_level is not None:
        main_pokemon_level = main_level
    else:
        main_pokemon_level = main_pokemon.level if main_pokemon is not None else 1

    # The simulator injects state; its inputs are not part of the cache key, so
    # skip the cache read/write while simulating to keep the live cache honest.
    simulating = main_level is not None

    # Performance Guard: Skip recalculation if inputs haven't changed
    if (
        not simulating
        and _percentages_cache["percentages"] is not None
        and _percentages_cache["total_reviews"] == total_reviews
        and _percentages_cache["trainer_level"] == trainer_level
        and _percentages_cache["main_pokemon_level"] == main_pokemon_level
        and _percentages_cache["daily_average"] == daily_average
    ):
        return _percentages_cache["percentages"]

    # Start with the base percentages — the 9-tier overhaul adds Starter,
    # Mega, Gmax and Paradox alongside the legacy five tiers.
    percentages = {
        "Baby": 2,
        "Legendary": 0.5,
        "Mythical": 0.2,
        "Normal": 94.0,
        "Starter": 0.5,
        "Ultra": 1.5,
        "Mega": 0.5,
        "Gmax": 0.5,
        "Paradox": 0.3,
    }

    # Adjust percentages based on total reviews relative to the daily average
    review_ratio = total_reviews / daily_average if daily_average > 0 else 0

    # Adjust for review progress
    if review_ratio < 0.4:
        percentages["Normal"] += (
            percentages.pop("Baby", 0)
            + percentages.pop("Legendary", 0)
            + percentages.pop("Mythical", 0)
            + percentages.pop("Ultra", 0)
            + percentages.pop("Mega", 0)
            + percentages.pop("Gmax", 0)
            + percentages.pop("Starter", 0)
            + percentages.pop("Paradox", 0)
        )
    elif review_ratio < 0.6:
        percentages["Baby"] += 1.5
        percentages["Normal"] -= 1.5
    elif review_ratio < 0.8:
        percentages["Ultra"] += 1.5
        percentages["Normal"] -= 1.5
    else:
        percentages["Legendary"] += 0.5
        percentages["Ultra"] += 1.5
        percentages["Mega"] += 0.5
        percentages["Gmax"] += 0.5
        percentages["Starter"] += 0.5
        percentages["Mythical"] += 0.2
        percentages["Paradox"] += 0.3
        percentages["Normal"] -= 4.0

    # Restrict access to certain tiers based on main Pokémon level
    if main_pokemon_level:
        # Define level thresholds for each tier
        level_thresholds = {
            "Ultra": 30,
            "Legendary": 50,
            "Paradox": 55,
            "Mega": 60,
            "Gmax": 65,
            "Mythical": 75,
            "Starter": 80,
        }

        # Trainer-level boost. Guarded per tier so the tiers popped into
        # "Normal" by the low-review branch above cannot raise KeyError
        # (upstream exp fix 78033e50).
        if trainer_level:
            if trainer_level > 10:
                added = 0
                for tier, boost in [
                    ("Legendary", 0.5),
                    ("Ultra", 1.5),
                    ("Mega", 0.5),
                    ("Gmax", 0.5),
                    ("Starter", 0.5),
                    ("Mythical", 0.2),
                    ("Paradox", 0.3),
                ]:
                    if tier in percentages:
                        percentages[tier] += boost
                        added += boost
                percentages["Normal"] -= added

        for tier in [
            "Starter",
            "Ultra",
            "Legendary",
            "Paradox",
            "Mythical",
            "Mega",
            "Gmax",
        ]:
            if tier in percentages and main_pokemon_level < level_thresholds.get(
                tier, float("inf")
            ):
                percentages[tier] = 0

    # Force starter probability to 0 and normalize
    percentages["Starter"] = 0  # Comment to activate starters
    total = sum(percentages.values())
    for tier in percentages:
        percentages[tier] = (percentages[tier] / total) * 100 if total > 0 else 0

    # Cache and return (skip while simulating so the live cache stays clean)
    if not simulating:
        _percentages_cache["percentages"] = percentages
        _percentages_cache["total_reviews"] = total_reviews
        _percentages_cache["trainer_level"] = trainer_level
        _percentages_cache["main_pokemon_level"] = main_pokemon_level
        _percentages_cache["daily_average"] = daily_average

    return percentages


def clear_encounter_cache():
    """Clear cache when needed"""
    global _percentages_cache
    _percentages_cache = {
        "percentages": None,
        "total_reviews": None,
        "trainer_level": None,
        "main_pokemon_level": None,
        "daily_average": None,
    }


_EXTRA_BASE_FORM_IDS = {10314: (10025,)}


def _player_owns_base_form(actual_id: int, collected_ids: set) -> bool:
    """Return whether the caught-history snapshot includes this form's base."""
    name = search_pokedex_by_id(actual_id)
    if not name or name == "Pokémon not found":
        return True  # can't determine — allow through
    species_id = safe_int(search_pokedex(name, "species_id"))
    if not species_id:
        return True
    owned_ids = {species_id}
    owned_ids.update(_EXTRA_BASE_FORM_IDS.get(actual_id, ()))
    base_name = search_pokedex_by_id(species_id)
    if base_name and base_name != "Pokémon not found":
        base_actual_id = safe_int(search_pokedex(base_name, "actual_id"))
        if base_actual_id:
            owned_ids.add(base_actual_id)
    return bool(owned_ids.intersection(collected_ids))


def _meets_prerequisites(pokemon_id: int, collected_ids: set) -> bool:
    """Check prerequisites against the caller's caught-history snapshot.

    Prerequisite chains are defined in encounter_data.PREREQUISITES.
    Handles forms by checking the species_id prerequisites.
    """
    check_id = pokemon_id
    if pokemon_id not in encounter_data.PREREQUISITES:
        if pokemon_id >= 10000:
            name = search_pokedex_by_id(pokemon_id)
            species_id = safe_int(search_pokedex(name, "species_id"))
            if species_id:
                check_id = species_id

    required = encounter_data.PREREQUISITES.get(check_id)
    if not required:
        return True

    if isinstance(required, tuple) and len(required) == 2 and required[0] == "OR":
        # Any of these must be present
        return any(rid in collected_ids for rid in required[1])

    # All must be present (default behavior for sets)
    return required.issubset(collected_ids)


def get_tier(total_reviews, trainer_level=1, event_modifier=None, *, main_level=None):
    """_summary_
    Randomly picks the tier for a new enemy Pokemon to be generated from, based on weighted probabilities based on number of reviews and trainer level.

    Args:
        total_reviews (int): Number of reviews done in that Anki session.
        trainer_level (int, optional): Trainer XP level. Defaults to 1.
        event_modifier (?, optional): Unused argument. Defaults to None.
        main_level (int, optional): Main-Pokémon level for the tier gates. ``None``
            uses the live ``main_pokemon`` global (desktop play).

    Returns:
        choice[0]: The first choice of TIER picked randomly (by a random.choices function)
    """
    daily_average = int(settings_obj.get("battle.daily_average"))
    percentages = modify_percentages(
        total_reviews, daily_average, trainer_level, main_level=main_level
    )

    tiers = list(percentages.keys())
    probabilities = list(percentages.values())

    choice = random.choices(tiers, probabilities, k=1)
    return choice[0]


def check_min_generate_level(name):
    """Return the wild encounter minimum from evolution and rarity limits.

    Non-level evolutions deliberately require wild level 100. This encounter
    balance rule preserves the value of evolving with items, friendship,
    trades, or moves; it is independent of the player's evolution requirements.
    Do not inherit a lower minimum from a pre-evolution. Any species/form
    exception is a separate balance change.
    """
    evoType = search_pokedex(name.lower(), "evoType")
    evoLevel = search_pokedex(name.lower(), "evoLevel")
    if evoLevel:
        min_level = safe_int(evoLevel)
    elif evoType != []:
        min_level = 100
    else:
        min_level = 1

    # Ensure special forms (Mega/Gmax) and Legendaries inherit correct level caps.
    # We check both species_id and actual_id against the rarity lists.
    species_id = safe_int(search_pokedex(name.lower(), "species_id"))
    actual_id = safe_int(search_pokedex(name.lower(), "actual_id"))

    is_mythical = (species_id in encounter_data.MYTHICAL) or (
        actual_id in encounter_data.MYTHICAL
    )
    is_legendary = (species_id in encounter_data.LEGENDARY) or (
        actual_id in encounter_data.LEGENDARY
    )
    is_ultra = (species_id in encounter_data.ULTRA) or (
        actual_id in encounter_data.ULTRA
    )
    is_starter = (species_id in encounter_data.STARTERS) or (
        actual_id in encounter_data.STARTERS
    )
    is_mega = (species_id in encounter_data.MEGA) or (actual_id in encounter_data.MEGA)
    is_gmax = (species_id in encounter_data.GMAX) or (actual_id in encounter_data.GMAX)
    is_paradox = (species_id in encounter_data.PARADOX) or (
        actual_id in encounter_data.PARADOX
    )

    if is_mythical:
        min_level = max(min_level, 75)
    elif is_gmax:
        min_level = max(min_level, 65)
    elif is_mega:
        min_level = max(min_level, 60)
    elif is_legendary:
        min_level = max(min_level, 50)
    elif is_paradox:
        min_level = max(min_level, 55)
    elif is_ultra:
        min_level = max(min_level, 30)
    elif is_starter:
        min_level = max(min_level, 30)

    return min_level


def check_id_ok(id_num: Union[int, list[int]]):
    if isinstance(id_num, list):
        if len(id_num) > 0:
            id_num = id_num[0]
        else:
            return False

    if not isinstance(id_num, int):
        return False

    # Mega/Gmax forms have actual_ids >= 10000, which fall outside
    # the normal gen ranges. Resolve to base species for generation check.
    if id_num >= 10000:
        name = search_pokedex_by_id(id_num)
        if not name or name == "Pokémon not found":
            return True  # fallback

        species_id = safe_int(search_pokedex(name, "species_id"))
        gen_config = [settings_obj.get(f"misc.gen{i}") for i in range(1, 10)]

        # Check base species generation
        base_gen = 0
        for gen, max_id in gen_ids.items():
            if species_id <= max_id:
                base_gen = int(gen.split("_")[1])
                break
        if base_gen == 0:
            return True  # fallback
        if not gen_config[base_gen - 1]:
            return False  # base gen disabled

        # For regional forms, also require the form's intro gen to be enabled
        if id_num in encounter_data.REGIONAL_FORM_REGION:
            forme = search_pokedex(name, "forme") or ""
            intro_gen = None
            for f_name, g in encounter_data.REGIONAL_FORME_GEN.items():
                if f_name in forme:
                    intro_gen = g
                    break

            if intro_gen and not gen_config[intro_gen - 1]:
                return False  # regional form's intro gen disabled

        return True

    generation = 0
    for gen, max_id in gen_ids.items():
        if id_num <= max_id:
            generation = int(gen.split("_")[1])

            gen_config = [settings_obj.get(f"misc.gen{i}") for i in range(1, 10)]
            return gen_config[generation - 1]

    return False


def get_boosted_gens_for_region(region: str) -> list[int]:
    mapping = {
        "kanto": [1],
        "johto": [2],
        "hoenn": [3],
        "sinnoh": [4],
        "unova": [5],
        "kalos": [6],
        "alola": [7],
        "galar": [8],
        "paldea": [9],
        "hisui": [4, 8],
    }
    return mapping.get(region, [])


def get_boosted_pool_chance(region: str) -> float:
    return 0.40 if region == "hisui" else 0.30


def _form_appears(form_id: int, region: Optional[str]) -> bool:
    """Whether a form is in the wild in ``region`` at this time of day."""
    regions = encounter_data.FORM_REGIONS.get(form_id)
    if regions is not None and region not in regions:
        return False
    return form_id not in encounter_data.EVENING_FORMS or is_evening()


def get_wild_forms(species_id: int, region: Optional[str]) -> dict[int, int]:
    """The forms that share this species' encounters in ``region`` now, by weight."""
    return {
        form_id: weight
        for form_id, weight in encounter_data.FORM_WEIGHTS.get(species_id, {}).items()
        if _form_appears(form_id, region)
    }


def _has_regional_wild_form(species_id: int, region: str) -> bool:
    """Whether the species shares the boost of ``region``, thanks to a form there.

    Only while the generation of the region is on. Without it, there may be nothing
    else to boost, and these few species would take the whole boost.
    """
    return any(
        form_id in encounter_data.FORM_REGIONS
        for form_id in get_wild_forms(species_id, region)
    ) and bool(
        settings_obj.get(
            f"misc.gen{encounter_data.REGIONAL_FORME_GEN[region.capitalize()]}"
        )
    )


def get_base_species_gen(actual_id: int) -> int:
    species_id = actual_id
    if actual_id >= 10000:
        name = search_pokedex_by_id(actual_id)
        if name and name != "Pokémon not found":
            species_id = safe_int(search_pokedex(name, "species_id")) or actual_id

    for gen, max_id in gen_ids.items():
        if species_id <= max_id:
            return int(gen.split("_")[1])
    return 0


def get_all_pokemon_in_tier(tier: str) -> list[int]:
    if tier == "Normal":
        return encounter_data.NORMAL
    if tier == "Baby":
        return encounter_data.BABY
    if tier == "Ultra":
        return encounter_data.ULTRA
    if tier == "Legendary":
        return encounter_data.LEGENDARY
    if tier == "Mythical":
        return encounter_data.MYTHICAL
    if tier == "Mega":
        return encounter_data.MEGA
    if tier == "Gmax":
        return encounter_data.GMAX
    if tier == "Paradox":
        # Paradox Legendaries are Legendary rarity, not Paradox rarity: they
        # only surface when the Legendary tier rolls (they are listed in
        # LEGENDARY too, at the same odds as any other Legendary). Excluding
        # them here keeps the Paradox roll — and the pity/percentage bookkeeping
        # driven by it — from being an extra, easier path to them. Their
        # Paradox membership still drives filters and auto-catch.
        legendary = set(encounter_data.LEGENDARY)
        return [pid for pid in encounter_data.PARADOX if pid not in legendary]
    # if tier == "Starter": return encounter_data.STARTERS #Uncomment to activate starters
    if tier == "Starter":
        return []
    return []


def generate_random_pokemon(
    main_pokemon_level: int,
    ankimon_tracker_obj: AnkimonTracker,
    *args,
    trainer_level: Optional[int] = None,
    main_level: Optional[int] = None,
    **kwargs,
):
    """
    Generates a random wild Pokémon with attributes scaled to the level of the player's main Pokémon.

    This function resets the encounter and battle round state in the provided `AnkimonTracker` object.
    It then selects a valid Pokémon that can appear at the current level range, computes its stats,
    determines its moves, ability, and other combat-relevant characteristics, and returns all necessary
    data required for a battle.

    Args:
        main_pokemon_level (int): The level of the player's main Pokémon. Determines the level range of
            the generated wild Pokémon.
        ankimon_tracker_obj (AnkimonTracker): An object used to track battle state, such as the number
            of Pokémon encountered and cards used in the battle.
        trainer_level / main_level (int, optional): Explicit trainer-card and
            main-Pokémon levels for the tier roll. ``None`` reads the bound
            ``trainer_card`` / ``main_pokemon`` globals (desktop play). Callers
            running off the live singletons (mobile sync) pass them explicitly
            instead of mutating this module's globals.

    Returns:
        tuple: A tuple containing the following elements:
            - name (str): Name of the wild Pokémon.
            - pokemon_id (int): Unique ID of the Pokémon.
            - wild_pokemon_lvl (int): The level of the generated Pokémon.
            - ability (str): The selected ability of the Pokémon.
            - pokemon_type (list[str]): List of type(s) the Pokémon belongs to.
            - base_stats (dict): Dictionary of the Pokémon's base stats.
            - moves (list[str]): List of up to 4 moves the Pokémon can use in battle.
            - base_experience (int): Experience points awarded for defeating the Pokémon.
            - growth_rate (str): Growth rate category of the Pokémon (e.g., "slow", "fast").
            - ev (dict): Effort values (EVs) for each stat.
            - iv (dict): Randomly generated individual values (IVs) for each stat.
            - gender (str): Randomly assigned gender.
            - battle_status (str): Current status of the Pokémon in battle, defaulted to "fighting".
            - final_stats (dict): Final computed stats of the Pokémon.
            - tier (str): Tier from which the Pokémon was selected (e.g., common, rare).
            - ev_yield (dict): Effort values (EVs) awarded upon defeating the Pokémon.
            - is_shiny (bool): Indicates whether the Pokémon is shiny.
            - nature (str): Randomly assigned nature.

    Raises:
        ValueError: If no valid Pokémon can be generated (highly unlikely under normal conditions).
    """
    lvl_variation = 3
    remove_cap = settings_obj.get("misc.remove_level_cap", False)
    min_level = max(1, main_pokemon_level - lvl_variation)
    max_level = max(1, main_pokemon_level + lvl_variation)
    wild_pokemon_lvl = random.randint(min_level, max_level)
    if not remove_cap:
        if main_pokemon_level >= 100:
            wild_pokemon_lvl = 100
        else:
            wild_pokemon_lvl = min(100, wild_pokemon_lvl)

    collected_ids = kwargs.get("collected_ids", None)
    if collected_ids is None and args:
        collected_ids = args[0]

    if collected_ids is None:
        collected_ids = load_collected_pokemon_ids()

    # FALLBACK HIERARCHY
    # If a rolled tier fails, try the next one in the list.
    TIER_ORDER = [
        "Mythical",
        "Mega",
        "Legendary",
        "Paradox",
        "Gmax",
        "Ultra",
        "Starter",
        "Baby",
        "Normal",
    ]
    selected_pokemon_id = None
    selected_tier = None

    # 1. Select the initial tier based on probabilities
    if trainer_level is None:
        trainer_level = trainer_card.level if trainer_card is not None else 1
    initial_tier = get_tier(
        ankimon_tracker_obj.get_total_reviews(), trainer_level, main_level=main_level
    )

    # Find starting point in fallback order
    try:
        start_idx = TIER_ORDER.index(initial_tier)
    except ValueError:
        start_idx = TIER_ORDER.index("Normal")

    active_region = settings_obj.get("misc.active_region")
    if active_region and isinstance(active_region, str):
        active_region = active_region.lower().strip()
    else:
        active_region = None

    def _variant_eligible(variant_id):
        # A regional/boosted variant must pass BOTH guards the base-pool builder
        # applies (Guard 1 generation + Guard 2 min-generate-level); the deleted
        # 500-attempt retry loop enforced the level invariant on the FINAL id.
        if not check_id_ok(variant_id):
            return False
        vname = search_pokedex_by_id(variant_id)
        if not vname or vname == "Pokémon not found":
            return False
        return wild_pokemon_lvl >= check_min_generate_level(str(vname.lower()))

    # Fallback order: try the rolled tier, then degrade STRAIGHT to the common
    # Normal tier. Walking TIER_ORDER forward (rarest -> Normal) instead cascaded
    # an emptied rare tier sideways into the next RARE tier (e.g. a Mega roll that
    # fails its base-ownership/min-level guard fell through to Legendary), which
    # over-represented rare encounters for players who can't yet access the rolled
    # tier. Degrading to Normal keeps the rolled tier's chance while making a
    # failed rare roll resolve to a common encounter, not another rare one.
    rolled_tier = TIER_ORDER[start_idx]
    fallback_tiers = [rolled_tier]
    if rolled_tier != "Normal":
        fallback_tiers.append("Normal")

    for current_tier in fallback_tiers:
        tier_ids = get_all_pokemon_in_tier(current_tier)
        full_pool = []
        for pokemon_id in tier_ids:
            name = search_pokedex_by_id(pokemon_id)
            if not name or name == "Pokémon not found":
                continue

            # Guard 1: Generation check
            if not check_id_ok(pokemon_id):
                continue

            # Guard 2: Level check
            min_allowed_pokemon_lvl = check_min_generate_level(str(name.lower()))
            if wild_pokemon_lvl < min_allowed_pokemon_lvl:
                continue

            # Guard 3: Mega/Gmax base ownership
            if current_tier in ("Mega", "Gmax") and not _player_owns_base_form(
                pokemon_id, collected_ids
            ):
                continue

            # Guard 4: Prerequisite check
            if not _meets_prerequisites(pokemon_id, collected_ids):
                continue

            full_pool.append(pokemon_id)

        if not full_pool:
            continue

        boosted_pool = []

        if active_region:
            boosted_gens = get_boosted_gens_for_region(active_region)

            for pid in full_pool:
                # A species with a form of this region counts as one of its own.
                if get_base_species_gen(pid) in boosted_gens or (
                    _has_regional_wild_form(pid, active_region)
                ):
                    if pid not in boosted_pool:
                        boosted_pool.append(pid)

                # Add eligible regional variants for the active region
                options = (
                    _get_regional_form_lookup().get(pid, {}).get(active_region, [])
                )
                for opt in options:
                    if _variant_eligible(opt) and opt not in boosted_pool:
                        boosted_pool.append(opt)

        if active_region and boosted_pool:
            chance = get_boosted_pool_chance(active_region)
            if random.random() < chance:
                selected_pokemon_id = random.choice(boosted_pool)
            else:
                selected_pokemon_id = random.choice(full_pool)
        else:
            selected_pokemon_id = random.choice(full_pool)

        selected_tier = current_tier
        break

    # Final fallback if somehow everything failed (e.g. settings restrict all IDs)
    if not selected_pokemon_id:
        selected_pokemon_id = 19  # Rattata
        selected_tier = "Normal"
        warn_msg = (
            "Failed to generate a valid Pokémon. Please ensure at least one "
            "generation is enabled in the settings. Defaulting to Rattata."
        )
        if not check_id_ok(selected_pokemon_id):
            warn_msg = (
                "Failed to generate a valid Pokémon and the default (Rattata) is "
                "also restricted by the current settings. Please enable at least "
                "one generation."
            )
        try:
            services.ui.warn(warn_msg)
        except Exception:
            pass

    # --- Regional form resolution ---
    # Apply 7%-per-variant resolution for base species.
    if selected_pokemon_id < 10000:
        region_forms = _get_regional_form_lookup().get(selected_pokemon_id, {})
        eligible_variants = []
        if active_region and active_region not in ("no region", ""):
            variants = region_forms.get(active_region, [])
            for v in variants:
                if _variant_eligible(v):
                    eligible_variants.append(v)
        else:
            for variants in region_forms.values():
                for v in variants:
                    if _variant_eligible(v):
                        eligible_variants.append(v)

        num_eligible = len(eligible_variants)
        if num_eligible > 0:
            if random.random() < 0.07 * num_eligible:
                selected_pokemon_id = random.choice(eligible_variants)
    # Cloaks, sizes and the like (still the species' own roll, not extra odds).
    wild_forms = {
        form_id: weight
        for form_id, weight in get_wild_forms(
            selected_pokemon_id, active_region
        ).items()
        if form_id == selected_pokemon_id or _variant_eligible(form_id)
    }
    if len(wild_forms) > 1:
        selected_pokemon_id = random.choices(
            list(wild_forms), list(wild_forms.values())
        )[0]
    # --- End form resolution ---

    pokemon_id = selected_pokemon_id
    tier = selected_tier

    # Update pity trackers if overhaul system is active
    if USE_OVERHAUL_ENCOUNTER_SYSTEM:
        try:
            pity_trackers = load_pity_trackers()
            rare_tiers = [
                "Ultra",
                "Gmax",
                "Starter",
                "Paradox",
                "Mega",
                "Legendary",
                "Mythical",
            ]
            if tier in rare_tiers:
                pity_trackers[tier] = 0
                for rt in rare_tiers:
                    if rt != tier:
                        pity_trackers[rt] += 1
            else:
                for rt in rare_tiers:
                    pity_trackers[rt] += 1
            save_pity_trackers(pity_trackers)
        except Exception as e:
            print(
                f"[Ankimon] Warning: Error updating pity trackers in generate_random_pokemon: {e}"
            )

    # Paradox species can belong to two tiers at once (a Paradox Legendary is
    # both Paradox and Legendary). Persist and announce both memberships so the
    # collection filters and every always-catch toggle see either one; the
    # rolled tier above still drives pity bookkeeping, and every other species
    # keeps the tier of the pool it was actually drawn from.
    canonical_tier = get_tier_by_id(pokemon_id)
    if canonical_tier and has_tier(canonical_tier, "Paradox"):
        tier = canonical_tier

    name = search_pokedex_by_id(pokemon_id)

    # Now we get all necessary information about the chosen pokemon.
    pokemon_type = search_pokedex(name, "types")
    base_experience = get_base_experience(
        search_pokedex(name, "actual_id")
    )  # Experience that the wild pokemon will give once beaten
    growth_rate = get_growth_rate(search_pokedex(name, "species_id") or pokemon_id)
    ev_yield = get_effort_values(search_pokedex(name, "actual_id"))
    gender = pick_random_gender(name)
    is_shiny = shiny_chance()
    battle_status = "fighting"
    base_stats = search_pokedex(name, "baseStats")

    all_possible_moves = get_all_pokemon_moves(name, wild_pokemon_lvl)
    if len(all_possible_moves) <= 4:
        moves = all_possible_moves
    else:
        moves = random.sample(all_possible_moves, 4)

    ability = "no_ability"  # Default value for ability
    possible_abilities = search_pokedex(name, "abilities")
    if possible_abilities:
        numeric_abilities = {k: v for k, v in possible_abilities.items() if k.isdigit()}
        if numeric_abilities:
            ability = random.choice(list(numeric_abilities.values()))

    # Full competitive spreads gave every wild Pokemon up to 510 EVs from
    # level 1, dwarfing the player's slowly-earned EVs; scale the budget to
    # the wild Pokemon's level so its "training" matches its experience.
    ev = scale_ev_spread_to_level(
        get_ev_spread(random.choice(["random", "pair", "defense", "uniform"])),
        wild_pokemon_lvl,
    )
    stat_names = ["hp", "atk", "def", "spa", "spd", "spe"]
    iv = {stat: random.randint(0, 31) for stat in stat_names}
    nature = random.choice(encounter_data.ALL_NATURES)
    final_stats = base_stats

    ankimon_tracker_obj.pokemon_encounter = 0  # 0: Start of Battle: 1: Current Battle
    ankimon_tracker_obj.cards_battle_round = 0  # Amount of cards in this current battle
    # Their answers belong to the last battle, not to the first round of this one.
    ankimon_tracker_obj.multiplier_card_ratings_count = {
        "again": 0,
        "hard": 0,
        "good": 0,
        "easy": 0,
    }

    return (
        name,
        pokemon_id,
        wild_pokemon_lvl,
        ability,
        pokemon_type,
        base_stats,
        moves,
        base_experience,
        growth_rate,
        ev,
        iv,
        gender,
        battle_status,
        final_stats,
        tier,
        ev_yield,
        is_shiny,
        nature,
    )


def new_pokemon(
    pokemon: PokemonObject,
    test_window: TestWindow,
    ankimon_tracker: AnkimonTracker,
    reviewer_obj: Reviewer_Manager,
    update_hud: bool = False,
) -> PokemonObject:
    """
    Initializes a new wild Pokémon encounter by generating a random Pokémon,
    updating its stats, setting its HP, and preparing the battle scene.

    This function uses the player's main Pokémon level to generate an appropriately
    leveled wild Pokémon with randomized attributes. It updates the provided `pokemon`
    object with generated data, resets HP, triggers any battle scene randomization,
    and updates the reviewer interface if applicable.

    Args:
        pokemon (PokemonObject): The Pokémon object to be updated with the new wild Pokémon's data.
        test_window (TestWindow): Optional UI window to display the first encounter scene.
        ankimon_tracker (AnkimonTracker): Object tracking battle-related state and handling battle scene randomization.
        reviewer_obj (Reviewer_Manager): Manager object responsible for updating battle review elements like life bars.
        update_hud (bool): When True, immediately repaint the reviewer HUD (used
            by the manual catch/defeat flows); auto-battle transitions leave the
            repaint to the next card to avoid redundant webview evals.

    Returns:
        PokemonObject: The updated `pokemon` object representing the newly generated wild Pokémon ready for battle.
    """
    # Clear any auto-battle override from previous encounter
    clear_auto_battle_override()

    ankimon_tracker.faint_processed = False
    ankimon_tracker.caught = 0
    # A queued flee belongs to the encounter it was requested in.
    ankimon_tracker.flee_requested = False

    # Reset the battle simulation state in the battle loop
    try:
        from ..battle_loop import _state

        _state.new_state = None
        _state.mutator_full_reset = 1
        _state.swap_turn_pending = False
    except Exception as e:
        print(f"[Ankimon] Error resetting battle state in new_pokemon: {e}")

    # Clear the PLAYER's volatile statuses as well. The enemy object is rebuilt
    # from `pokemon_data` below, which carries a fresh `volatile_status`, but
    # `main_pokemon` persists across encounters — so a confusion/taunt/leechseed
    # left over from the battle that just ended would otherwise follow the
    # player into the next one and be re-sent to the engine on turn 1. The
    # hooks-level reset in poke_engine_hooks only runs on the
    # `state is not None` path, and this function forces `_state.new_state =
    # None` immediately above, so it can never cover this.
    if main_pokemon is not None and hasattr(main_pokemon, "volatile_status"):
        main_pokemon.volatile_status = set()

    # Force HUD update on next card/refresh via the HUD leaf's public
    # invalidation method, so this call site never has to track the leaf's
    # private cache set. Guarded so it works both before and after that leaf
    # lands (and with the harness recording fakes).
    if reviewer_obj is not None:
        invalidate = getattr(reviewer_obj, "invalidate_hud_cache", None)
        if callable(invalidate):
            invalidate()
    # Smart Battle's level balancing may bench the active Pokémon below; roll
    # the encounter for the band that will actually fight it. Unchanged (the
    # active Pokémon's level, tier read from it) whenever that does not apply.
    roll_level, roll_kwargs = main_pokemon.level, {}
    if not _in_bulk_resolve():
        from .smart_team_switch import encounter_level

        band_level = encounter_level(main_pokemon, settings_obj)
        if band_level != main_pokemon.level:
            roll_level, roll_kwargs = band_level, {"main_level": band_level}
    (
        name,
        pkmn_id,
        level,
        ability,
        pkmn_type,
        base_stats,
        enemy_attacks,
        base_experience,
        growth_rate,
        ev,
        iv,
        gender,
        battle_status,
        battle_stats,
        tier,
        ev_yield,
        is_shiny,
        nature,
    ) = generate_random_pokemon(roll_level, ankimon_tracker_obj, **roll_kwargs)
    replaces_spinda = pokemon.id == SPINDA_ID
    pokemon_data = {
        "name": name,
        "id": pkmn_id,
        "level": level,
        "ability": ability,
        "type": pkmn_type,
        "base_stats": base_stats,
        "attacks": enemy_attacks,
        "base_experience": base_experience,
        "growth_rate": growth_rate,
        "ev": ev,
        "iv": iv,
        "gender": gender,
        "nature": nature,
        "battle_status": battle_status,
        "battle_rounds": 0,
        "already_caught": False,
        "battle_stats": battle_stats,
        "stat_stages": {
            "atk": 0,
            "def": 0,
            "spa": 0,
            "spd": 0,
            "spe": 0,
            "accuracy": 0,
            "evasion": 0,
        },
        "volatile_status": set(),
        "tier": tier,
        "ev_yield": ev_yield,
        "shiny": is_shiny,
    }
    pokemon.update_stats(**pokemon_data)
    max_hp = pokemon.calculate_max_hp()
    pokemon.current_hp = max_hp
    pokemon.hp = max_hp
    pokemon.max_hp = max_hp

    # A successful manual choice settles its faint before reaching here. Any
    # deferral still pending belongs to the encounter this one replaces.
    from ..battle_loop import _cancel_main_faint_deferral

    _cancel_main_faint_deferral()
    pokemon._ankimon_encounter_token = object()

    # Smart Battle: once per new enemy, send out the
    # best team member for this matchup. The player can still cycle freely
    # afterwards; nothing switches again until the next encounter.
    smart_switch_msg = None
    if not _in_bulk_resolve():
        from .smart_team_switch import smart_switch_for_new_enemy

        smart_switch_msg = smart_switch_for_new_enemy(
            main_pokemon, pokemon, settings_obj
        )

    ankimon_tracker.randomize_battle_scene()
    if test_window is not None:
        try:
            test_window.display_first_encounter()
        except RuntimeError:
            pass

    if smart_switch_msg:
        shown = False
        try:
            from .drawing_utils import show_in_ankimon_window

            shown = show_in_ankimon_window(smart_switch_msg)
        except Exception:
            pass
        if not shown:
            try:
                _tell(smart_switch_msg)
            except Exception:
                pass

    # Remember this encounter so restarting Anki resumes it instead of
    # rolling a new one (which made restarts a free reroll).
    db = services.db
    try:
        save_current_encounter(db, pokemon)
    except Exception as e:
        if services.logger is not None:
            services.logger.log("error", f"Could not save the current encounter: {e}")

    # However the last encounter ended, a Spinda that was not caught takes its
    # painted sprites with it. Once the new encounter is saved, as the cleanup
    # keeps the pattern of the saved one.
    if replaces_spinda:
        schedule_cleanup()

    # Track as seen in Pokedex. mark_as_seen ships with the Ankidex leaf;
    # until it lands, fall back to a user_data-backed seen list so no
    # sighting is lost either way.
    if db is not None:
        if hasattr(db, "mark_as_seen"):
            db.mark_as_seen(pkmn_id)
        else:
            try:
                seen_ids = db.get_user_data("pokedex_seen", [])
                if not isinstance(seen_ids, list):
                    seen_ids = []
                if pkmn_id not in seen_ids:
                    seen_ids.append(pkmn_id)
                    db.set_user_data("pokedex_seen", seen_ids)
            except Exception:
                pass

    # Observable: a fresh wild Pokemon appeared.
    events.emit(
        "encounter",
        pokemon=pokemon.name,
        id=pokemon.id,
        level=pokemon.level,
        tier=pokemon.tier,
        shiny=pokemon.shiny,
        hp=pokemon.hp,
        max_hp=pokemon.max_hp,
    )

    # Re-render the reviewer HUD. refresh_hud() grabs the live webview under
    # Anki and is a recorded no-op headless.
    if update_hud and reviewer_obj is not None:
        reviewer_obj.refresh_hud()

    # Encounter tiers are names, not numeric ranks.
    # Show the Rare Encounter Alert for rare/shiny Pokémon if the setting is
    # enabled. The pixel pop-up (dialog_boxes/rare_encounter_alerts) is the
    # alert itself where a presenter can show it; the plain info dialog stands
    # in where it cannot (headless runs, muted reviewer pop-ups).
    if (
        not _in_bulk_resolve()
        and settings_obj.get("gui.pop_up_dialog_message_on_encounter") is True
    ):
        reasons = rare_encounter_reasons(pokemon)
        if pokemon.shiny or reasons:
            name = get_pretty_name_for_name(pokemon.name)
            if pokemon.shiny:
                msg = f"A Shiny wild {name} appeared!"
            else:
                msg = f"A rare wild {name} appeared!"

            alerted = False
            if not reviewer_popups_muted() and services.ui is not None:
                try:
                    alerted = bool(
                        services.ui.show_rare_encounter_alert(
                            name,
                            shiny=bool(pokemon.shiny),
                            groups=_popup_groups(reasons),
                            pokemon_id=int(pokemon.id),
                            pokemon_name=pokemon.name,
                            gender=getattr(pokemon, "gender", "N") or "N",
                            individual=pokemon,
                        )
                    )
                except Exception:
                    alerted = False

            try:
                if services.logger:
                    if alerted:
                        services.logger.log("info", msg)
                    else:
                        show_battle_info(services.logger, msg)
            except Exception:
                pass

    return pokemon


# Defeat rewards a busy save could not take (another writer held it past the
# busy timeout), as {(save file, individual_id): [(exp, ev_yield, id), ...]}. The
# next defeat saves them along with its own. Only the GUI thread's review turns
# touch this.
_unsaved_defeat_rewards = {}


def _is_lock_error(error) -> bool:
    text = str(error).lower()
    return "locked" in text or "busy" in text


def _refresh_live_progress(main_pokemon, record, levels_gained):
    """Make the live Pokémon mirror the progress just committed for it."""
    main_pokemon.xp = int(record.get("xp") or 0)
    main_pokemon.level = int(record.get("level") or main_pokemon.level)
    if isinstance(record.get("ev"), dict):
        main_pokemon.ev = dict(record["ev"])
    burmy.refresh_cloak(main_pokemon, record)
    main_pokemon.friendship = int(record.get("friendship") or 0)
    main_pokemon.pokemon_defeated = int(record.get("pokemon_defeated") or 0)
    if isinstance(record.get("attacks"), list):
        # Moves learned on this level-up are usable right away.
        main_pokemon.attacks = list(record["attacks"])
    main_pokemon.invalidate_cp_cache()
    main_pokemon.update_stats()
    if levels_gained > 0:
        # Levelling up fully heals the Pokemon to its new max HP.
        main_pokemon.hp = main_pokemon.current_hp = main_pokemon.max_hp
        if getattr(main_pokemon, "battle_status", None) == "fainted":
            main_pokemon.battle_status = "fighting"


def save_main_pokemon_progress(
    main_pokemon: PokemonObject,
    enemy_pokemon: PokemonObject,
    exp: int,
    achievements: dict,
    logger: ShowInfoLogger,
    evo_window: EvoWindow,
):
    """Reward the active Pokémon for a defeat; return its level.

    The reward is added to the saved record inside one write transaction with
    no UI in it (the same rules a mobile reward uses), the live Pokémon is
    refreshed from what was committed, and only then do the tooltips, the
    move-replacement prompt and the evolution checks run. A mobile Resolve All
    committing on another thread is therefore added to, never overwritten by
    the live object's older values. A save busy past the timeout keeps the
    reward for the next defeat instead of losing it.
    """
    from .mobile_sync import _calculate_mobile_reward

    db = services.db
    individual_id = getattr(main_pokemon, "individual_id", None)
    key = (str(getattr(db, "db_path", "")), individual_id)
    # Rewards parked by an earlier busy save leave the store only once a
    # save has committed them.
    rewards = list(_unsaved_defeat_rewards.get(key, [])) + [
        (
            exp,
            dict(getattr(enemy_pokemon, "ev_yield", None) or {}),
            getattr(enemy_pokemon, "id", None),
        )
    ]
    notes, pending = [], []
    saved_level = None
    record = moves_before = None
    try:
        with db.pokemon_reward_transaction(
            individual_id, expected_db_identity=db.identity_token()
        ) as stored:
            if stored is not None:
                record = stored
                moves_before = saved_moves(record)
                saved_level = int(record.get("level") or 1)
                record.setdefault("growth_rate", main_pokemon.growth_rate)
                # This battle's wounds; a level-up in the reward heals them.
                record["current_hp"] = int(main_pokemon.hp)
                for reward_exp, ev_yield, defeated_id in rewards:
                    reward_notes, _, reward_pending = (
                        _calculate_mobile_reward(
                            record,
                            reward_exp,
                            ev_yield,
                            settings_obj,
                            1,
                            xp_share=False,
                            defeated_id=defeated_id,
                            moves_before=moves_before,
                        )
                    )
                    notes += reward_notes
                    pending += [m for m in reward_pending if m not in pending]
                keep_rest_clock(record, db._derived_max_hp(record))
    except sqlite3.OperationalError as error:
        if not _is_lock_error(error):
            raise
        _unsaved_defeat_rewards[key] = rewards
        logger.log(
            "warning",
            "The save is busy; this defeat's reward will be saved with the next one.",
        )
        return main_pokemon.level
    except Exception as e:
        services.logger.log("error", f"Error saving main pokemon progress: {str(e)}")
        show_warning_with_traceback(
            exception=e, message="Error loading main pokemon data."
        )
        return main_pokemon.level
    if record is None:
        services.ui.warn(translator.translate("missing_mainpokemon_data"))
        return main_pokemon.level
    _unsaved_defeat_rewards.pop(key, None)

    levels_gained = int(record["level"]) - saved_level
    old_id, old_name = main_pokemon.id, _disp_name(main_pokemon)
    in_bulk = _in_bulk_resolve()
    popups = settings_obj.get("gui.pop_up_dialog_message_on_defeat") is True

    def notify(msg, color="#6A4DAC"):
        if not in_bulk:
            show_message(msg, color)
            if popups:
                show_battle_info(logger, msg)

    for level in range(saved_level + 1, int(record["level"]) + 1):
        # Step the live Pokémon through each level, so whatever observes a
        # level-up sees that level's stats and full heal.
        main_pokemon.level = level
        main_pokemon.update_stats()
        main_pokemon.hp = main_pokemon.current_hp = main_pokemon.max_hp
        if getattr(main_pokemon, "battle_status", None) == "fainted":
            main_pokemon.battle_status = "fighting"
        events.emit("levelup", pokemon=main_pokemon.name, level=level)
        if check_for_badge(achievements, 5) is False:
            achievements = receive_badge(5, achievements)
        msg = f"Your {_disp_name(main_pokemon)} is now level {level} !"
        try:
            services.logger.game_log(f"Level Up: {msg}")
            notify(msg)
        except Exception:
            pass
    for kind, message in notes:
        if kind != "level":
            logger.log(kind, message)
    _refresh_live_progress(main_pokemon, record, levels_gained)
    if main_pokemon.id != old_id:
        burmy.mark_cloak_as_caught(db, main_pokemon.id)
        burmy.show_cloak_in_pc()
        notify(burmy.cloak_message(main_pokemon.id, old_name))

    # Moves with no free slot are asked after the commit, in ONE checklist
    # (the same one XP Share recipients get), then saved by a patch that only
    # applies to the moveset the prompt was shown (another writer may have
    # rewarded the Pokémon meanwhile; that reward is kept).
    attacks = list(record.get("attacks") or [])
    # Taken before any prompt opens, so a save switched meanwhile is refused.
    save_identity = db.identity_token()
    automatic = auto_move_replacement_enabled(services.settings)
    chosen = (
        fit_new_moves(
            logger, _disp_name(main_pokemon), attacks, pending, pokemon=record
        )
        if pending and moves_before is not None
        else attacks
    )
    if chosen != attacks:
        updated = db.update_pokemon_attacks(
            individual_id,
            record,
            chosen,
            expected_db_identity=save_identity,
            automatic=automatic,
            before=moves_before,
        )
        if updated is None:
            # The moves changed while the prompt was open: keep what is saved.
            moves_before = None  # The offered set no longer describes this record.
            show_battle_info(
                logger,
                "Could not teach new moves: "
                f"{_disp_name(main_pokemon)}'s moves changed meanwhile.",
            )
            current = (
                db.get_pokemon(individual_id)
                if db.identity_token() == save_identity
                else None
            )
            if isinstance(current, dict) and isinstance(current.get("attacks"), list):
                attacks = list(current["attacks"])
                main_pokemon.attacks = list(attacks)
        else:
            record = updated
            attacks = list(updated.get("attacks") or chosen)
            main_pokemon.attacks = list(attacks)
            try:
                from ..singletons import notify_stats_changed

                notify_stats_changed()
            except Exception:
                pass  # An open Ankimon window shows the moves at its next refresh.

    # Compare with the moves known before the reward. The checklist or a later
    # reward can replace a move that had only just filled a free slot.
    if levels_gained and moves_before is not None:
        message = learned_moves_message(_disp_name(main_pokemon), moves_before, attacks)
        if message:
            # The tooltip can be turned off, so the log always has it.
            logger.log("info", message)
            notify(message)

    # Evolution checks see the committed level, defeat count and the moveset
    # including any move just learned, so a move-based (levelMove) evolution
    # fires on this level-up rather than one level late.
    evolution_prompted = False
    if levels_gained > 0:
        evo_id = check_evolution_for_pokemon(
            individual_id,
            main_pokemon.id,
            main_pokemon.level,
            evo_window,
            main_pokemon.everstone,
            getattr(main_pokemon, "evolution_rejected", False),
            current_attacks=attacks,
            gender=getattr(main_pokemon, "gender", None),
            nature=getattr(main_pokemon, "nature", None),
        )
        if evo_id is not None:
            evolution_prompted = True
            events.emit(
                "evolution_offered",
                pokemon=main_pokemon.name,
                trigger="level",
                evo_id=evo_id,
            )
            # None-safe: return_name_for_id can return None for an unknown id.
            evo_display_name = return_name_for_id(evo_id)
            evo_display_name = (
                get_pretty_name_for_name(evo_display_name)
                if evo_display_name
                else str(evo_id)
            )
            if not in_bulk:
                show_battle_info(
                    logger,
                    translator.translate(
                        "pokemon_about_to_evolve",
                        main_pokemon_name=_disp_name(main_pokemon),
                        evo_pokemon_name=_evo_display_name(evo_id, evo_display_name),
                        main_pokemon_level=main_pokemon.level,
                    ),
                )

    remove_level_cap = settings_obj.get("misc.remove_level_cap")
    if remove_level_cap or main_pokemon.level < 100:
        experience_till_next_level = int(
            find_experience_for_level(
                main_pokemon.growth_rate,
                main_pokemon.level,
                remove_level_cap,
            )
        )
        message = translator.translate(
            "mainpokemon_gained_xp",
            main_pokemon_name=_disp_name(main_pokemon),
            exp=exp,
            experience_till_next_level=experience_till_next_level,
            main_pokemon_xp=main_pokemon.xp,
        )
    else:
        # At the level cap no XP is added, so say only that the wild Pokémon was
        # defeated. Nothing else tells the player about an automatic defeat (#1047).
        message = translator.translate(
            "defeated_wild_pokemon", enemy_pokemon_name=_disp_name(enemy_pokemon)
        )
    notify(message, "#a17cf7")

    # Skip the friendship-evolution offer when the evo window is dead/None
    # (F31 lazy singletons can leave services.evo_window None):
    # check_friendship_evolution_for_pokemon calls evo_window.ask_pokemon_evo
    # unguarded.
    if not evolution_prompted and evo_window is not None:
        friendship_evo_id = check_friendship_evolution_for_pokemon(
            individual_id,
            main_pokemon.id,
            evo_window,
            main_pokemon.everstone,
            main_pokemon.friendship,
            getattr(main_pokemon, "evolution_rejected", False),
            # The committed moveset, which includes moves learned just now.
            attacks=attacks,
            pokemon_defeated=main_pokemon.pokemon_defeated,
            gender=getattr(main_pokemon, "gender", None),
        )
        if friendship_evo_id is not None:
            events.emit(
                "evolution_offered",
                pokemon=main_pokemon.name,
                trigger="friendship",
                evo_id=friendship_evo_id,
            )
            # return_name_for_id can return None for an id missing from the CSV.
            friendship_evo_name = return_name_for_id(friendship_evo_id)
            friendship_evo_name = (
                get_pretty_name_for_name(friendship_evo_name)
                if friendship_evo_name
                else str(friendship_evo_id)
            )
            if not in_bulk:
                show_battle_info(
                    logger,
                    translator.translate(
                        "pokemon_about_to_evolve_friendship",
                        main_pokemon_name=_disp_name(main_pokemon),
                        evo_pokemon_name=_evo_display_name(
                            friendship_evo_id, friendship_evo_name
                        ),
                    ),
                )

    if levels_gained > 0:
        # Callers outside the defeat path keep the current encounter, so push
        # the level-up stats and heal into its cached engine state; otherwise
        # the next turn writes the pre-level-up HP back.
        try:
            from ..battle_loop import _state
            from ..poke_engine_hooks import (
                sync_active_pokemon_hp,
                sync_active_pokemon_stats,
            )

            sync_active_pokemon_stats(_state.new_state, main_pokemon)
            sync_active_pokemon_hp(_state.new_state, main_pokemon)
        except Exception as error:
            logger.log("warning", f"Could not refresh levelled-up battle HP: {error}")

    return main_pokemon.level


# --- Utility: Sync mainpokemon to mypokemon ---
def sync_mainpokemon_to_mypokemon(main_pokemon):
    """
    Update the relevant entry in mypokemon database with the latest values from mainpokemon.
    Uses database instead of JSON files.
    """
    db = services.db

    # Get main pokemon from database
    main_entry = db.get_main_pokemon()
    if not main_entry:
        return

    main_id = main_entry.get("individual_id", None)
    if not main_id:
        main_id = getattr(main_pokemon, "individual_id", None)
    if not main_id:
        return

    # Save/update in captured_pokemon table
    db.save_pokemon(main_entry)
    return


def kill_pokemon(
    main_pokemon: PokemonObject,
    enemy_pokemon: PokemonObject,
    evo_window: EvoWindow,
    logger: ShowInfoLogger,
    achievements: dict,
    trainer_card: Union[TrainerCard, None] = None,
):
    if getattr(enemy_pokemon, "already_caught", False) is True:
        return  # A Pokémon that joined the collection gives no rewards as well.

    origin_db = services.db
    origin_identity = origin_db.identity_token()
    origin_main_id = main_pokemon.individual_id

    def same_battle_context():
        return (
            services.db is origin_db
            and origin_db.identity_token() == origin_identity
            and main_pokemon.individual_id == origin_main_id
            and getattr(services.main_pokemon, "individual_id", None) == origin_main_id
        )

    events.emit(
        "defeat",
        pokemon=enemy_pokemon.name,
        id=enemy_pokemon.id,
        level=enemy_pokemon.level,
        tier=enemy_pokemon.tier,
    )
    # Choosing moves by hand and Smart Battle both halve XP (not stacked).
    from .smart_battle import reduced_xp

    half_xp = reduced_xp(settings_obj)
    if trainer_card is not None:
        trainer_card.gain_xp(enemy_pokemon.tier, half_xp)
        if not same_battle_context():
            return

    # Calculate experience based on whether moves are chosen manually
    exp = calc_experience(enemy_pokemon.base_experience, enemy_pokemon.level)
    if half_xp:
        exp *= 0.5

    # Ensure exp is at least 1 and round up if it's a decimal
    exp = max(1, math.ceil(exp))

    # Handle XP share logic. "oras" mode applies to the whole active team
    # automatically (no holder to pick), so it must run even when
    # trainer.xp_share (the classic-mode holder) was never set.
    xp_share_individual_id = settings_obj.get("trainer.xp_share")
    xp_share_mode = settings_obj.get("trainer.xp_share_mode", "classic")
    if xp_share_individual_id or xp_share_mode == "oras":
        try:
            exp = xp_share_gain_exp(
                logger,
                settings_obj,
                evo_window,
                main_pokemon.individual_id,
                exp,
                xp_share_individual_id,
            )
        except Exception as e:
            # xp_share_gain_exp's evolution check calls evo_window.ask_pokemon_evo(...)
            # unguarded; a dead/None window (F31 lazy singletons) can raise here.
            # Never let the XP-share side quest abort the main Pokemon's own
            # progress persistence below.
            services.logger.log("error", f"XP-share evolution check failed: {e}")
            if xp_share_mode != "oras":
                # Classic mode still owes the active Pokémon its half —
                # xp_share_gain_exp never got to return it.
                exp = int(exp * 0.5)
            # ORAS mode doesn't reduce the active Pokémon at all, so on
            # failure it just keeps its full, already-calculated `exp`.

    # XP Share can run a nested modal loop. An account/profile switch can
    # replace the database and mutate the shared main object during that loop.
    # Never continue the old battle against the newly loaded save, including
    # when the prompt raised instead of returning normally.
    if not same_battle_context():
        return

    msg = ""

    if main_pokemon.held_item == "lucky-egg":
        exp = int(exp * 1.5)
        msg += f"{_disp_name(main_pokemon)}'s Lucky Egg boosts its XP gained!\n"

    logger.log("info", msg)

    # Save main Pokémon's progress
    main_pokemon.level = save_main_pokemon_progress(
        main_pokemon,
        enemy_pokemon,
        exp,
        achievements,
        logger,
        evo_window,
    )

    ankimon_tracker_obj.general_card_count_for_battle = 0


# The save whose first catch already ran the Shiny Charm dex scan in
# save_caught_pokemon. Keyed on the database identity so a profile switch or a
# save swap starts over.
_SHINY_CHARM_SCAN_NEVER = object()
_shiny_charm_catch_scan_save = _SHINY_CHARM_SCAN_NEVER


def save_caught_pokemon(
    enemy_pokemon: PokemonObject,
    nickname: Union[str, None] = None,
    achievements: Union[dict, None] = None,
    spend_item: Union[str, None] = None,
):
    """Add the wild Pokémon to the collection.

    ``spend_item`` is the ball that caught it. It is paid in the same commit.
    """
    global _shiny_charm_catch_scan_save
    enemy_pokemon.xp = 0
    # Use to_dict() so the caught record shares the canonical shape with
    # saved main Pokemon (includes base_stats, level-scaled stats, cp,
    # nature). Then override caught-only fields.
    _max_hp = enemy_pokemon.calculate_max_hp()
    caught_pokemon = enemy_pokemon.to_dict()
    caught_pokemon.update(
        {
            # Keep the raw pokedex name — capitalizing breaks form lookups
            # (e.g. "rattata-alola", "charizard-gmax"); pretty names are a
            # display concern (get_pretty_name_for_name).
            "name": enemy_pokemon.name,
            "nickname": nickname or "",
            "ev": {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
            "friendship": 0,
            "pokemon_defeated": 0,
            "xp": 0,
            "everstone": False,
            "captured_date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "individual_id": str(uuid.uuid4()),
            "mega": False,
            "special_form": None,
            "is_favorite": False,
            "held_item": None,
            "current_hp": _max_hp,
        }
    )
    # Recompute CP against the overridden (zeroed) EVs.
    caught_pokemon["cp"] = calculate_cp_from_dict(caught_pokemon)

    db = services.db
    if db is None:
        return

    # A later catch can only complete the dex by adding a new species. The
    # first catch against a save scans regardless, so a player whose dex was
    # already complete when the charm arrived still receives it. If that does
    # not grant, the new-species, evolution, trade and fossil paths take over.
    save_identity = (
        db.identity_token() if callable(getattr(db, "identity_token", None)) else None
    )
    check_dex = (
        _shiny_charm_catch_scan_save != save_identity
        or enemy_pokemon.id not in db.get_caught_ids()
    )

    # Save to database (replaces JSON file I/O for performance)
    extra = {}
    is_live_enemy = enemy_pokemon is services.enemy_pokemon
    if is_live_enemy:
        # Until another wild Pokemon replaces it, also after a restart, it must
        # not be caught again. One commit, so that stopping Anki can't split them.
        encounter = encounter_to_dict(enemy_pokemon, just_caught=True)
        extra["user_data"] = {ENCOUNTER_KEY: encounter}
    if spend_item is not None:
        extra["spend_item"] = spend_item
    save_success = db.save_pokemon(caught_pokemon, **extra)

    if save_success and is_live_enemy:
        enemy_pokemon.already_caught = True
        mark_encounter_active(db)

    # Badges persist independently. Wait for both the catch and any ball
    # payment to succeed. A Pokémon with overlapping tiers earns the first match.
    if save_success and achievements is not None:
        for tier, badge in (
            ("Normal", 17),
            ("Baby", 18),
            ("Ultra", 8),
            ("Legendary", 9),
            ("Mythical", 10),
        ):
            if has_tier(enemy_pokemon.tier, tier):
                if not check_for_badge(achievements, badge):
                    achievements = receive_badge(badge, achievements)
                break
        if not check_for_badge(achievements, 7):  # First Pokémon caught
            receive_badge(7, achievements)

    if save_success and check_dex:
        maybe_grant_shiny_charm(db, silent=_in_bulk_resolve())
        _shiny_charm_catch_scan_save = save_identity

    if _in_bulk_resolve():
        # The mobile transaction publishes its own stats only after commit.
        if not save_success:
            raise RuntimeError("Could not save the mobile catch.")
        return

    try:
        from ..singletons import notify_stats_changed

        notify_stats_changed()
    except Exception:
        pass


def catch_pokemon(
    enemy_pokemon: PokemonObject,
    ankimon_tracker_obj: AnkimonTracker,
    logger: Union[ShowInfoLogger, None] = None,
    nickname: Union[str, None] = None,
    collected_pokemon_ids: Union[set, None] = None,
    achievements: Union[dict, None] = None,
    spend_item: Union[str, None] = None,
    announce: bool = True,
):
    """Without ``announce``, the caller tells the player about the catch."""
    ankimon_tracker_obj.caught += 1
    already_caught = getattr(enemy_pokemon, "already_caught", False) is True
    if already_caught or ankimon_tracker_obj.caught > 1:
        if settings_obj.get("gui.pop_up_dialog_message_on_defeat") is True:
            show_battle_info(
                logger, translator.translate("already_caught_pokemon")
            )  # Display a message when the Pokémon is caught
        return

    # If we arrive here, this means that ankimon_tracker_obj.caught == 1
    if not nickname:
        nickname = get_pretty_name_for_name(enemy_pokemon.name)
    try:
        extra = {} if spend_item is None else {"spend_item": spend_item}
        save_caught_pokemon(enemy_pokemon, nickname, achievements, **extra)
    except Exception:
        # It was not saved, so the player must be able to catch it again.
        ankimon_tracker_obj.caught -= 1
        raise
    if collected_pokemon_ids is not None:
        collected_pokemon_ids.add(enemy_pokemon.id)  # Update cache
    events.emit(
        "catch",
        pokemon=enemy_pokemon.name,
        id=enemy_pokemon.id,
        shiny=enemy_pokemon.shiny,
        tier=enemy_pokemon.tier,
        nickname=nickname,
    )

    ankimon_tracker_obj.general_card_count_for_battle = 0
    if not announce:
        return

    msg = translator.translate(
        "caught_wild_pokemon",
        enemy_pokemon_name=getattr(
            enemy_pokemon, "display_name", get_pretty_name_for_name(enemy_pokemon.name)
        ),
    )

    if settings_obj.get("gui.pop_up_dialog_message_on_defeat") is True:
        if logger is not None:
            show_battle_info(logger, msg)

    color = "#a17cf7"  # 6A4DAC" #pokemon leveling info color for tooltip
    try:
        # Tooltip only. A show_in_ankimon_window(msg) here is dead on both
        # paths: every auto branch calls new_pokemon() on the next statement,
        # whose display_first_encounter() overwrites last_message_text with
        # "A wild Y appeared!" before a single frame is painted, and the
        # manual path has already switched the window to the death view, which
        # show_in_ankimon_window() no-ops on.
        show_message(msg, color)
    except Exception as e:
        if logger is not None:
            show_warning_with_traceback(
                exception=e, message="Error while catching Pokemon:"
            )  # Display a message when the Pokémon is caught


def is_on_catch_wishlist(pokemon_id: int, wishlist) -> bool:
    """Whether the player always wants to catch this Pokémon.

    A species on the list stands for all the forms that share its encounters. A form
    on the list stands for itself only.
    """
    if not isinstance(wishlist, list):
        return False
    species_id = encounter_data.FORM_SPECIES.get(pokemon_id, pokemon_id)
    return pokemon_id in wishlist or species_id in wishlist


def _enemy_protected_by_auto_catch(enemy_pokemon: PokemonObject) -> bool:
    """Whether enemy_pokemon's tier is covered by an "always auto-catch" setting.

    Legendary/Mythical/Ultra/Paradox/Starter/Mega/Gmax/Regional Pokémon are each
    exempted from being defeated (auto or override) via their own
    battle.auto_catch_* setting, defaulting to on.
    """
    is_mega = enemy_pokemon.id in encounter_data.MEGA
    is_gmax = enemy_pokemon.id in encounter_data.GMAX
    is_regional = enemy_pokemon.id in encounter_data.REGIONAL_FORM_REGION
    # Overlap-aware: a Paradox Legendary answers True to both Paradox and
    # Legendary, so either tier's toggle protects it from being defeated.
    is_legendary = has_tier(enemy_pokemon.tier, "Legendary")
    is_mythical = has_tier(enemy_pokemon.tier, "Mythical")
    is_ultra = has_tier(enemy_pokemon.tier, "Ultra")
    is_paradox = has_tier(enemy_pokemon.tier, "Paradox")
    is_starter = has_tier(enemy_pokemon.tier, "Starter")

    return (
        (is_legendary and settings_obj.get("battle.auto_catch_legendary", True))
        or (is_mythical and settings_obj.get("battle.auto_catch_mythical", True))
        or (is_ultra and settings_obj.get("battle.auto_catch_ultra", True))
        or (is_paradox and settings_obj.get("battle.auto_catch_paradox", True))
        or (is_starter and settings_obj.get("battle.auto_catch_starter", True))
        or (is_mega and settings_obj.get("battle.auto_catch_mega", True))
        or (is_gmax and settings_obj.get("battle.auto_catch_gmax", True))
        or (is_regional and settings_obj.get("battle.auto_catch_regional", True))
    )


def handle_enemy_faint(
    main_pokemon: PokemonObject,
    enemy_pokemon: PokemonObject,
    collected_pokemon_ids: set,
    test_window: TestWindow,
    evo_window: EvoWindow,
    reviewer_obj: Reviewer_Manager,
    logger: ShowInfoLogger,
    achievements: dict,
):
    """
    Handles what automatically happens when the enemy Pokémon faints, based
    on auto-battle settings and user overrides.

    Returns True when this call replaced ``enemy_pokemon`` with a fresh wild
    encounter (via new_pokemon(), which already painted that encounter's own
    intro frame) — callers use this to skip a same-turn repaint that would
    otherwise immediately overwrite the fresh intro with stale battle-log
    text describing the fight that just ended. False/None otherwise (already
    processed this turn, or manual mode showing the death/catch screen).
    """
    if ankimon_tracker_obj.faint_processed:
        return False

    events.emit("faint", who="enemy", pokemon=enemy_pokemon.name, id=enemy_pokemon.id)

    auto_battle_setting = get_auto_battle_setting(settings_obj)

    if auto_battle_setting == 0:
        clear_auto_battle_override()

    # --- CHECK FOR USER OVERRIDE FIRST ---
    if _auto_battle_override == "catch":
        # Override: Force catch
        ankimon_tracker_obj.faint_processed = True
        try:
            catch_pokemon(
                enemy_pokemon,
                ankimon_tracker_obj,
                logger,
                "",
                collected_pokemon_ids,
                achievements,
            )
            new_pokemon(enemy_pokemon, test_window, ankimon_tracker_obj, reviewer_obj)
            main_pokemon.reset_bonuses()
            ankimon_tracker_obj.general_card_count_for_battle = 0
        finally:
            clear_auto_battle_override()
        return True

    elif _auto_battle_override == "defeat":
        # Override: Force defeat, unless the enemy is protected by an
        # "always auto-catch" tier setting (legendary/mythical/ultra/paradox/
        # starter/mega/gmax/regional) — an explicit defeat override should
        # not be able to permanently kill a protected Pokémon, e.g. via a
        # misclick or a toggle the user forgot was still armed.
        ankimon_tracker_obj.faint_processed = True
        try:
            if _enemy_protected_by_auto_catch(enemy_pokemon):
                catch_pokemon(
                    enemy_pokemon,
                    ankimon_tracker_obj,
                    logger,
                    "",
                    collected_pokemon_ids,
                    achievements,
                )
            else:
                kill_pokemon(
                    main_pokemon,
                    enemy_pokemon,
                    evo_window,
                    logger,
                    achievements,
                    trainer_card,
                )
            new_pokemon(enemy_pokemon, test_window, ankimon_tracker_obj, reviewer_obj)
            main_pokemon.reset_bonuses()
            ankimon_tracker_obj.general_card_count_for_battle = 0
        finally:
            clear_auto_battle_override()
        return True
    # --- END OVERRIDE CHECK ---

    # --- Wishlist fast-path (runs after override check) ---
    _wishlist = settings_obj.get("battle.auto_catch_wishlist", [])
    if is_on_catch_wishlist(enemy_pokemon.id, _wishlist):
        ankimon_tracker_obj.faint_processed = True
        catch_pokemon(
            enemy_pokemon,
            ankimon_tracker_obj,
            logger,
            "",
            collected_pokemon_ids,
            achievements,
        )
        new_pokemon(enemy_pokemon, test_window, ankimon_tracker_obj, reviewer_obj)
        main_pokemon.reset_bonuses()
        ankimon_tracker_obj.general_card_count_for_battle = 0
        return True
    # --- End wishlist fast-path ---

    # The "always auto-catch this tier" safety net is only needed by the
    # normal auto-battle branches below (the wishlist fast-path above and
    # the defeat-override branch above already resolved it or returned
    # without it), so compute it here rather than unconditionally at the
    # top of the function.
    should_catch_always = _enemy_protected_by_auto_catch(enemy_pokemon)

    # --- Normal auto-battle logic (no override) ---
    # Every branch below except the manual-mode else calls new_pokemon(),
    # so default to True and only the else overrides it.
    replaced_encounter = True
    if auto_battle_setting == 3:  # Catch if uncollected
        enemy_id = enemy_pokemon.id
        # Evolution, trades and releases can change ownership between turns.
        # Check the exact form at faint time without replacing the dex cache.
        if auto_catch_uses_collection(settings_obj) and services.db is not None:
            collected = services.db.owns_pokemon_id(enemy_id)
        else:
            collected = enemy_id in load_collected_pokemon_ids()
        if not collected or enemy_pokemon.shiny or should_catch_always:
            ankimon_tracker_obj.faint_processed = True
            catch_pokemon(
                enemy_pokemon,
                ankimon_tracker_obj,
                logger,
                "",
                collected_pokemon_ids,
                achievements,
            )
        else:
            ankimon_tracker_obj.faint_processed = True
            kill_pokemon(
                main_pokemon,
                enemy_pokemon,
                evo_window,
                logger,
                achievements,
                trainer_card,
            )
        new_pokemon(
            enemy_pokemon, test_window, ankimon_tracker_obj, reviewer_obj
        )  # Show a new random Pokémon
    elif auto_battle_setting == 1:  # Existing auto-catch
        ankimon_tracker_obj.faint_processed = True
        catch_pokemon(
            enemy_pokemon,
            ankimon_tracker_obj,
            logger,
            "",
            collected_pokemon_ids,
            achievements,
        )
        new_pokemon(
            enemy_pokemon, test_window, ankimon_tracker_obj, reviewer_obj
        )  # Show a new random Pokémon
    elif auto_battle_setting == 2:  # Existing auto-defeat
        if enemy_pokemon.shiny or should_catch_always:
            ankimon_tracker_obj.faint_processed = True
            catch_pokemon(
                enemy_pokemon,
                ankimon_tracker_obj,
                logger,
                "",
                collected_pokemon_ids,
                achievements,
            )
        else:
            ankimon_tracker_obj.faint_processed = True
            kill_pokemon(
                main_pokemon,
                enemy_pokemon,
                evo_window,
                logger,
                achievements,
                trainer_card,
            )
        new_pokemon(
            enemy_pokemon, test_window, ankimon_tracker_obj, reviewer_obj
        )  # Show a new random Pokémon
    else:
        # For Manual mode (auto_battle_setting == 0): show the death/catch screen
        if test_window is not None:
            try:
                test_window.display_pokemon_death()
            except RuntimeError:
                pass
        replaced_encounter = False

    main_pokemon.reset_bonuses()
    ankimon_tracker_obj.general_card_count_for_battle = 0
    # No explicit clear_auto_battle_override() here: every branch above either
    # already called new_pokemon() (which clears it as its first statement) or
    # is the manual-mode branch, which already cleared it earlier in this
    # function when auto_battle_setting == 0 was detected.
    return replaced_encounter


def handle_main_pokemon_faint(
    main_pokemon: PokemonObject,
    enemy_pokemon: PokemonObject,
    test_window: TestWindow,
    reviewer_obj: Reviewer_Manager,
    translator: Translator,
    spawn_replacement: bool = True,
):
    """
    Handles what happens when the main Pokémon faints.

    ``spawn_replacement`` is False only for the deferred manual-mode double
    faint: there the enemy also fainted the same turn, its catch/defeat screen
    is still open, and the player's answer to it runs ``new_pokemon()`` itself.
    Calling it here as well would stack a second fresh encounter on top of that
    one, so this path does just the faint bookkeeping (heal + reset).
    """
    msg = translator.translate(
        "own_pokemon_fainted",
        main_pokemon_name=get_pretty_name_for_name(main_pokemon.name),
        enemy_pokemon_name=get_pretty_name_for_name(enemy_pokemon.name),
    )
    show_message(msg, "#E12939")
    events.emit("faint", who="main", pokemon=main_pokemon.name)
    play_effect_sound(settings_obj, "Fainted")

    main_pokemon.hp = main_pokemon.max_hp
    main_pokemon.current_hp = main_pokemon.max_hp
    main_pokemon.reset_bonuses()

    # Patch the stored row. Saving the live object would replace that row with
    # to_dict(), whose attacks stay stale after a level-up (the new move is
    # written only onto the DB dict), and save_main_pokemon() would force
    # is_main=1 even when this row is not the saved main.
    db = services.db
    individual_id = getattr(main_pokemon, "individual_id", None)
    stored = (
        db.get_pokemon(individual_id)
        if db is not None and individual_id is not None
        else None
    )
    if stored:
        healed = int(main_pokemon.max_hp)
        stored["current_hp"] = healed
        main_row = db.get_main_pokemon()
        same_main = (
            main_row is not None
            and main_row.get("individual_id") is not None
            and str(main_row.get("individual_id")) == str(individual_id)
        )
        if same_main:
            db.save_main_pokemon(stored)
        else:
            db.save_pokemon(stored)

    if spawn_replacement:
        new_pokemon(
            enemy_pokemon, test_window, ankimon_tracker_obj, reviewer_obj
        )  # Show a new random Pokémon
