"""One-time fossil catching hint after completing all standard wild species.

Strictly ``aqt``/``PyQt6``-free so it stays headless-importable and testable
through ``services.db``, ``services.ui``, and ``events``.

Scope decision:
    "All standard catchable Pokémon" is computed across the full wild-tier
    catalog (Generations 1–9: ``NORMAL``, ``BABY``, ``ULTRA``, ``LEGENDARY``,
    ``MYTHICAL``, and ``PARADOX`` in :mod:`encounter_data`), resolved to base
    species IDs, minus ``FOSSILS`` / ``FOSSIL_PAIRS`` / ``POKEMON_TIERS["Fossil"]``,
    ``UNAVAILABLE``, and ``STARTERS``. This matches
    ``pokedex_functions.get_pokedex_completion()`` and prevents the hint from
    firing prematurely if a player temporarily enables only a subset of
    generations. ``MEGA`` and ``GMAX`` lists are excluded because they contain
    only alternate forms (``>= 10000``), including Starter and Aerodactyl forms.
"""

from __future__ import annotations

from typing import Any, Iterable

from ..events import events
from ..resources import POKEMON_TIERS
from ..services import services
from . import encounter_data

FOSSIL_HINT_FLAG = "fossil_hint_shown"

FOSSIL_HINT_MESSAGE = (
    "Congratulations! You have caught all standard wild Pokémon!\n\n"
    "The remaining fossil Pokémon never appear in the wild. "
    "Find fossil items as battle drops or in the Daily Shop, then revive them "
    "in Items → Bag (Galar fossil halves are revived in pairs)."
)

_STANDARD_WILD_TIERS = (
    "NORMAL",
    "BABY",
    "ULTRA",
    "LEGENDARY",
    "MYTHICAL",
    "PARADOX",
)


def resolve_base_species_id(pokemon_id: Any) -> int | None:
    """Resolve a Pokémon ID (including forms ``>= 10000``) to its base species ID."""
    try:
        pid = int(pokemon_id)
    except (TypeError, ValueError):
        return None
    if pid <= 0:
        return None
    if pid >= 10000:
        from .pokedex_functions import (
            safe_int,
            search_pokedex,
            search_pokedex_by_id,
        )

        name = search_pokedex_by_id(pid)
        if name and name != "Pokémon not found":
            species_id = safe_int(search_pokedex(name, "species_id"))
            if species_id > 0:
                return species_id
    return pid


def get_fossil_base_ids() -> frozenset[int]:
    """Return the base species IDs that are revived directly from fossil items."""
    return frozenset(encounter_data.FOSSILS.values()) | frozenset(
        encounter_data.FOSSIL_PAIRS.keys()
    )


def get_fossil_species_ids() -> frozenset[int]:
    """Return all fossil Pokémon species IDs, including their evolutions."""
    return frozenset(POKEMON_TIERS.get("Fossil", ())) | get_fossil_base_ids()


def get_standard_catchable_ids() -> frozenset[int]:
    """Return the full set of standard wild-catchable base species IDs."""
    excluded = (
        get_fossil_species_ids()
        | frozenset(encounter_data.UNAVAILABLE)
        | frozenset(encounter_data.STARTERS)
    )
    standard: set[int] = set()
    for tier_name in _STANDARD_WILD_TIERS:
        for raw_id in getattr(encounter_data, tier_name, ()):
            base_id = resolve_base_species_id(raw_id)
            if base_id is not None and base_id < 10000 and base_id not in excluded:
                standard.add(base_id)
    return frozenset(standard)


def _collect_caught_base_ids(
    collected_pokemon_ids: Iterable[Any] | None, db: Any
) -> set[int]:
    raw_ids: set[Any] = set()
    if collected_pokemon_ids is not None:
        raw_ids.update(collected_pokemon_ids)
    elif db is not None and hasattr(db, "get_caught_ids"):
        try:
            raw_ids.update(db.get_caught_ids() or ())
        except Exception:
            pass
    caught_base: set[int] = set()
    for raw_id in raw_ids:
        base_id = resolve_base_species_id(raw_id)
        if base_id is not None:
            caught_base.add(base_id)
    return caught_base


def _is_hint_already_shown(db: Any) -> bool:
    if db is None or not hasattr(db, "get_user_data"):
        return False
    try:
        return bool(db.get_user_data(FOSSIL_HINT_FLAG))
    except Exception:
        return True


def should_show_fossil_completion_hint(
    collected_pokemon_ids: Iterable[Any] | None = None,
    db: Any = None,
) -> bool:
    """Return True if the player completed standard wild catches and still lacks a fossil."""
    if db is None:
        db = services.db
    if _is_hint_already_shown(db):
        return False
    caught_base = _collect_caught_base_ids(collected_pokemon_ids, db)
    standard_ids = get_standard_catchable_ids()
    if not standard_ids or not standard_ids.issubset(caught_base):
        return False
    return bool(get_fossil_base_ids() - caught_base)


def maybe_show_fossil_completion_hint(
    collected_pokemon_ids: Iterable[Any] | None = None,
    db: Any = None,
) -> bool:
    """Show the fossil hint once if all standard wild Pokémon are caught.

    Persists ``user_data["fossil_hint_shown"] = True`` in ``services.db`` before
    notifying so the dialog is shown only once per save. Returns ``False`` safely
    if ``db`` is unavailable, read-only, or the hint has already been shown.
    """
    if db is None:
        db = services.db
    if db is None:
        return False
    ui = services.ui
    if ui is None:
        return False

    try:
        if hasattr(db, "get_user_data") and db.get_user_data(FOSSIL_HINT_FLAG):
            return False

        caught_base = _collect_caught_base_ids(collected_pokemon_ids, db)
        standard_ids = get_standard_catchable_ids()
        if not standard_ids or not standard_ids.issubset(caught_base):
            return False

        missing_fossils = sorted(get_fossil_base_ids() - caught_base)
        if not missing_fossils:
            return False

        persisted = db.set_user_data(FOSSIL_HINT_FLAG, True)
        if persisted is False:
            return False
    except Exception as exc:
        logger = services.logger
        if logger is not None:
            logger.log("error", f"Could not check or persist {FOSSIL_HINT_FLAG}: {exc}")
        return False

    failed = False

    def _notify() -> None:
        nonlocal failed
        try:
            ui.notify("info", FOSSIL_HINT_MESSAGE)
        except Exception as exc:
            failed = True
            logger = services.logger
            if logger is not None:
                logger.log("error", f"Could not display {FOSSIL_HINT_FLAG}: {exc}")

    try:
        if hasattr(ui, "run_on_main"):
            ui.run_on_main(_notify)
        else:
            _notify()
    except Exception as exc:
        failed = True
        logger = services.logger
        if logger is not None:
            logger.log("error", f"Could not display {FOSSIL_HINT_FLAG}: {exc}")

    if failed:
        try:
            db.set_user_data(FOSSIL_HINT_FLAG, False)
        except Exception:
            pass
        return False

    events.emit(
        "fossil_hint_shown",
        missing_fossils=missing_fossils,
        standard_count=len(standard_ids),
    )
    return True
