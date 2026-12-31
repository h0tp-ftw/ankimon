"""Helpers for comparing a wild Pokémon's total IVs against owned evolution-line members.

Aqt/PyQt6-free so both the headless core (encounter auto-catch) and the reviewer HUD
share the exact same evolution-line mapping and IV calculation.
"""

from __future__ import annotations

import csv
import math
from types import MappingProxyType
from typing import Any, Mapping, Optional

from ..resources import poke_species_path
from ..services import services

IV_STATS = ("hp", "atk", "def", "spa", "spd", "spe")
_CACHE_ATTR = "_iv_comparison_cache"


def _safe_positive_int(value: Any) -> Optional[int]:
    """Return a positive int, rejecting bools, floats with loss, and invalid values."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, float) and (
        not math.isfinite(value) or not value.is_integer()
    ):
        return None
    try:
        parsed = int(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return parsed if parsed > 0 else None


def _load_species_to_chain() -> MappingProxyType[int, int]:
    """Load immutable species_id -> evolution_chain_id mapping from pokemon_species.csv."""
    mapping: dict[int, int] = {}
    try:
        with open(poke_species_path, mode="r", encoding="utf-8") as file:
            reader = csv.DictReader(file)
            for row in reader:
                species_id = _safe_positive_int(row.get("id"))
                chain_id = _safe_positive_int(row.get("evolution_chain_id"))
                if species_id is not None and chain_id is not None:
                    mapping[species_id] = chain_id
    except Exception:
        mapping = {}
    return MappingProxyType(mapping)


# Immutable bundled CSV lookup loaded once at import so reviews do no disk I/O.
_SPECIES_TO_CHAIN: MappingProxyType[int, int] = _load_species_to_chain()


def clear_iv_comparison_cache() -> None:
    """Drop the cached per-chain maximum owned IV snapshot stored on services."""
    setattr(services, _CACHE_ATTR, None)


def resolve_species_id(pokemon_id: Any) -> Optional[int]:
    """Resolve a species, alternate-form (>= 10000), or Ankimon form (>= 20001) ID to its base species ID."""
    pid = _safe_positive_int(pokemon_id)
    if pid is None:
        return None

    try:
        from . import encounter_data

        pid = encounter_data.FORM_SPECIES.get(pid, pid)
    except Exception:
        pass

    if pid >= 10000:
        try:
            from .pokedex_functions import search_pokedex, search_pokedex_by_id

            name = search_pokedex_by_id(pid)
            if not name or name == "Pokémon not found":
                return None
            resolved = _safe_positive_int(search_pokedex(name, "species_id"))
            return resolved
        except Exception:
            return None

    return pid


def get_evolution_chain_id(pokemon_id: Any) -> Optional[int]:
    """Return the evolution chain ID for a Pokémon ID (including forms >= 10000)."""
    species_id = resolve_species_id(pokemon_id)
    if species_id is None:
        return None
    return _SPECIES_TO_CHAIN.get(species_id)


def get_iv_total(iv_data: Any) -> Optional[int]:
    """Sum the six IV stats from a dict, returning None if missing or malformed."""
    if not isinstance(iv_data, dict):
        return None

    total = 0
    for stat in IV_STATS:
        raw = iv_data.get(stat)
        if raw is None or isinstance(raw, bool):
            return None
        if isinstance(raw, float) and (not math.isfinite(raw) or not raw.is_integer()):
            return None
        try:
            parsed = int(raw)
        except (TypeError, ValueError, OverflowError):
            return None
        if parsed < 0:
            return None
        total += parsed
    return total


def get_pokemon_iv_total(pokemon: Any) -> Optional[int]:
    """Extract and sum the IVs from a PokemonObject or serialized Pokémon dict."""
    if pokemon is None:
        return None
    if isinstance(pokemon, dict):
        return get_iv_total(pokemon.get("iv"))
    return get_iv_total(getattr(pokemon, "iv", None))


def _db_cache_key(db: Any) -> Optional[tuple]:
    """Return a cache key only when the DB provides identity and collection revision tokens."""
    if db is None:
        return None
    try:
        identity = db.identity_token()
        revision = db.collection_iv_revision()
    except Exception:
        return None
    if (
        isinstance(identity, tuple)
        and isinstance(revision, int)
        and not isinstance(revision, bool)
    ):
        return (identity, revision)
    return None


def get_owned_max_iv_by_chain(db: Any = None) -> dict[int, int]:
    """Return ``{evolution_chain_id: max_total_iv}`` across all currently owned Pokémon."""
    if db is None:
        db = services.db
    if db is None or not hasattr(db, "get_all_pokemon"):
        return {}

    cache_key = _db_cache_key(db)
    cached = getattr(services, _CACHE_ATTR, None)
    if (
        cache_key is not None
        and isinstance(cached, tuple)
        and len(cached) == 2
        and cached[0] == cache_key
    ):
        return cached[1]

    try:
        owned_rows = db.get_all_pokemon()
    except Exception:
        return {}

    best: dict[int, int] = {}
    if isinstance(owned_rows, (list, tuple)):
        for row in owned_rows:
            if not isinstance(row, dict):
                continue
            chain_id = get_evolution_chain_id(row.get("id"))
            if chain_id is None:
                continue
            total = get_iv_total(row.get("iv"))
            if total is None:
                continue
            prev = best.get(chain_id)
            if prev is None or total > prev:
                best[chain_id] = total

    frozen_best = MappingProxyType(best)
    if cache_key is not None:
        setattr(services, _CACHE_ATTR, (cache_key, frozen_best))
    return frozen_best


def get_best_owned_iv_for_line(pokemon_id: Any, db: Any = None) -> Optional[int]:
    """Return the highest total IV among owned Pokémon in ``pokemon_id``'s evolution line."""
    chain_id = get_evolution_chain_id(pokemon_id)
    if chain_id is None:
        return None
    return get_owned_max_iv_by_chain(db).get(chain_id)


def _extract_pokemon_id(pokemon: Any) -> Any:
    if isinstance(pokemon, dict):
        return pokemon.get("id")
    return getattr(pokemon, "id", None)


def is_better_iv_than_best_map(
    enemy_pokemon: Any, best_owned_by_chain: Mapping[int, int]
) -> bool:
    """Return True iff the wild Pokémon strictly beats the mapped max IV for its line."""
    wild_total = get_pokemon_iv_total(enemy_pokemon)
    if wild_total is None:
        return False
    chain_id = get_evolution_chain_id(_extract_pokemon_id(enemy_pokemon))
    if chain_id is None:
        return False
    best_owned = best_owned_by_chain.get(chain_id)
    if best_owned is None:
        return False
    return wild_total > best_owned


def record_caught_iv(best_owned_by_chain: dict[int, int], pokemon: Any) -> None:
    """Update a mutable batch-local ``{chain_id: max_iv}`` map after catching ``pokemon``."""
    total = get_pokemon_iv_total(pokemon)
    if total is None:
        return
    chain_id = get_evolution_chain_id(_extract_pokemon_id(pokemon))
    if chain_id is None:
        return
    prev = best_owned_by_chain.get(chain_id)
    if prev is None or total > prev:
        best_owned_by_chain[chain_id] = total


def auto_catch_better_iv_enabled(auto_battle_setting: Any, settings_obj: Any) -> bool:
    """Return True when better-IV auto-catching applies to ``auto_battle_setting``."""
    return auto_battle_setting in (2, 3) and bool(
        settings_obj and settings_obj.get("battle.auto_catch_better_iv", False)
    )


def should_auto_catch_better_iv(
    enemy_pokemon: Any,
    auto_battle_setting: Any,
    settings_obj: Any,
    db: Any = None,
    *,
    best_owned_by_chain: Optional[Mapping[int, int]] = None,
) -> bool:
    """Shared better-IV auto-catch rule for desktop battles and mobile resolution."""
    if not auto_catch_better_iv_enabled(auto_battle_setting, settings_obj):
        return False
    if best_owned_by_chain is not None:
        return is_better_iv_than_best_map(enemy_pokemon, best_owned_by_chain)
    return is_better_iv_than_owned(enemy_pokemon, db=db)


def is_better_iv_than_owned(enemy_pokemon: Any, db: Any = None) -> bool:
    """Return True iff the wild Pokémon strictly beats every owned member of its evolution line.

    Returns False when the player owns zero members of the evolution line or when
    IV/species data is missing or invalid.
    """
    wild_total = get_pokemon_iv_total(enemy_pokemon)
    if wild_total is None:
        return False

    best_owned = get_best_owned_iv_for_line(_extract_pokemon_id(enemy_pokemon), db=db)
    if best_owned is None:
        return False
    return wild_total > best_owned
