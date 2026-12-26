"""Fills in what older versions of the add-on left out of saved Pokémon."""

import uuid
from copy import copy
from typing import Optional

from ..business import calculate_cp_from_dict, pokemon_cp_is_stale
from ..services import services
from ..utils import get_tier_by_id, repair_pokemon_tier
from .learnset_retrieval import get_random_moves_for_pokemon
from .move_locks import change_moves
from .pokedex_functions import search_pokedex_by_id

_STRUGGLE_REPAIR_PREFIXES = ("minior", "maushold")
_STRUGGLE_REPAIR_IDS = frozenset({774, 925})

DEFAULT_VALUES = {
    "nickname": "",
    "gender": "N",
    "ability": "Illuminate",
    "type": ["Normal"],
    "attacks": ["Struggle"],
    "base_experience": 0,
    "growth_rate": "medium",
    "everstone": False,
    "shiny": False,
    "captured_date": None,
    "individual_id": lambda p: str(uuid.uuid4()),
    "mega": False,
    "special_form": None,
    "xp": 0,
    "friendship": 0,
    "pokemon_defeated": 0,
    "tier": lambda p: (
        repair_pokemon_tier(p)
        or p.get("tier")
        or get_tier_by_id(p.get("id", 0))
        or "Normal"
    ),
    "is_favorite": False,
    "held_item": None,
    "cp": calculate_cp_from_dict,
}

# How many Pokémon share a transaction. Between two of them, a mobile battle that is
# being resolved at the same time gets its turn to save.
BATCH_SIZE = 500
_UNSET = object()


def add_missing_fields(pokemon: dict) -> bool:
    """Give a record the fields that older versions and trades left out, in place.

    ``PokemonObject.from_dict`` needs them. Return whether anything was missing.
    """
    missing = [key for key in DEFAULT_VALUES if key not in pokemon]
    for key in missing:
        default = DEFAULT_VALUES[key]
        pokemon[key] = default(pokemon) if callable(default) else copy(default)
    return bool(missing)


def _species_id(pokemon: dict) -> int:
    try:
        return int(pokemon.get("id") or 0)
    except (TypeError, ValueError, OverflowError):
        return 0


def _is_empty_attacks(attacks) -> bool:
    if attacks is None:
        return True
    if isinstance(attacks, list):
        return len(attacks) == 0
    if isinstance(attacks, str):
        return not attacks.strip()
    return False


def _is_struggle_only(attacks) -> bool:
    return (
        isinstance(attacks, list)
        and len(attacks) == 1
        and isinstance(attacks[0], str)
        and attacks[0].strip().lower() == "struggle"
    )


def _matches_struggle_repair_name(name) -> bool:
    return (
        isinstance(name, str)
        and name.strip().lower().startswith(_STRUGGLE_REPAIR_PREFIXES)
    )


def _is_struggle_repair_species(pokemon: dict) -> bool:
    if _matches_struggle_repair_name(pokemon.get("name")):
        return True
    species_id = _species_id(pokemon)
    if species_id in _STRUGGLE_REPAIR_IDS:
        return True
    if species_id >= 10000:
        try:
            resolved = search_pokedex_by_id(species_id)
        except Exception:
            return False
        return _matches_struggle_repair_name(resolved)
    return False


def _needs_attack_repair(pokemon: dict) -> bool:
    if "attacks" not in pokemon:
        return False
    attacks = pokemon["attacks"]
    if _is_empty_attacks(attacks):
        return True
    return _is_struggle_only(attacks) and _is_struggle_repair_species(pokemon)


def _resolve_repair_moves(pokemon: dict) -> Optional[list[str]]:
    if not _needs_attack_repair(pokemon):
        return None
    try:
        candidates = []
        raw_name = pokemon.get("name")
        if isinstance(raw_name, str) and raw_name.strip():
            candidates.append(raw_name.strip())
        species_id = _species_id(pokemon)
        if species_id:
            resolved = search_pokedex_by_id(species_id)
            if (
                isinstance(resolved, str)
                and resolved
                and resolved != "Pokémon not found"
                and resolved not in candidates
            ):
                candidates.append(resolved)

        try:
            level = max(1, int(pokemon.get("level") or 1))
        except (TypeError, ValueError, OverflowError):
            level = 1

        current = pokemon.get("attacks")
        for candidate in candidates:
            moves = get_random_moves_for_pokemon(candidate, level)
            if (
                isinstance(moves, list)
                and moves
                and moves != current
                and not (_is_struggle_only(moves) and _is_struggle_only(current))
            ):
                return moves
    except Exception:
        return None
    return None


def _repair_attacks(pokemon: dict, resolved_moves=_UNSET) -> bool:
    moves = (
        _resolve_repair_moves(pokemon) if resolved_moves is _UNSET else resolved_moves
    )
    if moves is None:
        return False
    try:
        change_moves(pokemon, moves)
        return True
    except Exception:
        return False


def _repair_row(pokemon: dict, resolved_moves=_UNSET) -> bool:
    """Apply the sweep's repairs in place; return whether anything changed."""
    changed = False

    # Always recalculate CP to ensure it matches the current formula in business.py.
    # This runs for every row at startup, so a single malformed
    # legacy row must not stop the rest.
    old_cp = pokemon.get("cp")
    try:
        new_cp = calculate_cp_from_dict(pokemon)
    except Exception:
        new_cp = old_cp
    if old_cp != new_cp:
        pokemon["cp"] = new_cp
        changed = True

    # A row can carry a stale tier even when the key exists: Paradox
    # Pokémon caught before the tier existed still say "Normal", which
    # hides them from the Paradox filter. Rewire to the canonical
    # (possibly multi-tier) value.
    repaired_tier = repair_pokemon_tier(pokemon)
    if repaired_tier is not None:
        pokemon["tier"] = repaired_tier
        changed = True

    if _repair_attacks(pokemon, resolved_moves=resolved_moves):
        changed = True

    return add_missing_fields(pokemon) or changed


def repair_collection():
    """
    Iterates through all Pokémon to ensure they have required non-stat fields,
    adding default values if fields are missing. This handles data
    from older addon versions. Stat-related fields are ignored.
    """
    pokemon_list = services.db.get_all_pokemon()
    if not pokemon_list:
        return

    resolved_moves_by_id: dict[str, Optional[list[str]]] = {}

    def _has_repairable_attacks(pokemon: dict) -> bool:
        if not _needs_attack_repair(pokemon):
            return False
        moves = _resolve_repair_moves(pokemon)
        individual_id = pokemon.get("individual_id")
        if individual_id:
            resolved_moves_by_id[str(individual_id)] = moves
        return moves is not None

    # --- QUICK CHECK ---
    # First, quickly determine if any migration is needed at all.
    # A row needs repair if a default field is missing *or* its persisted
    # ``cp`` no longer matches the current formula. Without the staleness
    # arm, a save whose fields are all present short-circuits here and
    # never reaches the "Always recalculate CP" pass below — which is
    # exactly the population carrying pre-retune CP values.
    is_migration_needed = any(
        any(key not in pokemon for key in DEFAULT_VALUES)
        or pokemon_cp_is_stale(pokemon)
        or repair_pokemon_tier(pokemon) is not None
        or _has_repairable_attacks(pokemon)
        for pokemon in pokemon_list
        if isinstance(pokemon, dict)
    )

    if not is_migration_needed:
        return  # All Pokémon are up-to-date, exit early.

    # --- FULL MIGRATION (only if needed) ---
    stale_ids = []
    for pokemon in pokemon_list:
        if not isinstance(pokemon, dict):
            continue

        # Decide from the scan snapshot, so an up-to-date collection takes
        # no write intent at all. The snapshot itself is never written back.
        try:
            individual_id = pokemon.get("individual_id")
            pre_resolved = (
                resolved_moves_by_id.get(str(individual_id), _UNSET)
                if individual_id
                else _UNSET
            )
            needs_repair = _repair_row(pokemon, resolved_moves=pre_resolved)
        except Exception as error:
            # A row that is too damaged must not stop the ones after it.
            if services.logger is not None:
                services.logger.log("warning", f"Could not repair a Pokémon: {error!r}")
            continue
        if not needs_repair:
            continue
        if individual_id:
            stale_ids.append(individual_id)

    # Repair each row under write intent, re-reading it there (the
    # ``pokemon_reward_transaction`` pattern). The scan above can be stale:
    # another writer -- a mobile reward committed while this sweep runs, for
    # example -- may have changed this row or a neighbouring one since, and
    # writing our snapshot back would restore the old values over that
    # committed work.
    main_pokemon = services.main_pokemon
    main_id = (
        getattr(main_pokemon, "individual_id", None)
        if main_pokemon is not None
        else None
    )
    repaired_species = set()
    for start in range(0, len(stale_ids), BATCH_SIZE):
        with services.db.write_batch():
            for individual_id in stale_ids[start : start + BATCH_SIZE]:
                with services.db.pokemon_reward_transaction(individual_id) as fresh:
                    if fresh is None:
                        continue
                    old_attacks = copy(fresh.get("attacks"))
                    if _repair_row(fresh):
                        repaired_species.add(_species_id(fresh))
                        if (
                            main_id is not None
                            and str(main_id) == str(individual_id)
                            and fresh.get("attacks") != old_attacks
                            and isinstance(fresh.get("attacks"), list)
                            and fresh["attacks"]
                        ):
                            main_pokemon.attacks = list(fresh["attacks"])

    # Same Pokedex bookkeeping the former whole-collection save did.
    for species_id in repaired_species - {0}:
        try:
            services.db.mark_as_caught(species_id)
        except Exception:
            pass
