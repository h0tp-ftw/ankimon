"""
Helpers that translate Ankimon Pokémon data for the battle engine.
This module keeps Pokémon-name normalization and engine-move checks in one place.
"""

from ..poke_engine.helpers import normalize_name


def is_engine_move(move_name: str) -> bool:
    """Whether the engine can simulate ``move_name`` (it raises on unknown moves)."""
    from ..poke_engine.data import all_move_json

    return normalize_name(move_name) in all_move_json
