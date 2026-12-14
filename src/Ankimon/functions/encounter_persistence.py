"""Keep the current wild encounter across Anki restarts.

The wild Pokemon used to live only in memory, and startup always rolled a new
one, so closing and reopening Anki was a free way to reroll encounters. The
encounter is now stored in the save database (``user_data``) whenever a new
one is rolled and when the profile closes (to keep its current HP), and
startup restores it instead of rolling.

Storing it in the per-profile database (not a side file) means switching
between the normal and dev databases keeps each one's own encounter.

aqt-free: callers pass in the db, so this is importable headless.
"""

from typing import Any, Optional

ENCOUNTER_KEY = "current_encounter"

# Everything that defines a wild encounter. HP is stored as ``current_hp``;
# max HP is derived from base_stats/level/iv/ev on restore.
_FIELDS = (
    "name",
    "id",
    "level",
    "ability",
    "type",
    "base_stats",
    "attacks",
    "base_experience",
    "growth_rate",
    "ev",
    "iv",
    "gender",
    "nature",
    "battle_status",
    "tier",
    "ev_yield",
    "shiny",
    "mega",
    "special_form",
    "current_hp",
)


def encounter_to_dict(pokemon) -> dict:
    """The JSON-serialisable fields that describe ``pokemon`` as an encounter."""
    data = {}
    for field in _FIELDS:
        if not hasattr(pokemon, field):
            continue
        value = getattr(pokemon, field)
        if isinstance(value, (set, tuple)):
            value = list(value)
        data[field] = value
    if data.get("current_hp") is None:
        data["current_hp"] = getattr(pokemon, "hp", None)
    return data


def save_current_encounter(db, pokemon) -> bool:
    """Store ``pokemon`` as the profile's current encounter. True on success."""
    if db is None or pokemon is None or not getattr(pokemon, "name", None):
        return False
    db.set_user_data(ENCOUNTER_KEY, encounter_to_dict(pokemon))
    return True


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def load_current_encounter(db) -> Optional[dict]:
    """The stored encounter, or None if there is none or it is malformed."""
    if db is None:
        return None
    data = db.get_user_data(ENCOUNTER_KEY, None)
    if not isinstance(data, dict):
        return None
    if not isinstance(data.get("name"), str) or not data["name"]:
        return None
    if not _is_int(data.get("id")) or not _is_int(data.get("level")):
        return None
    if not 1 <= data["level"] <= 100:
        return None
    if not isinstance(data.get("base_stats"), dict):
        return None
    if not isinstance(data.get("attacks"), list):
        return None
    if not _is_int(data.get("current_hp")) or data["current_hp"] < 0:
        return None
    return {key: data[key] for key in _FIELDS if key in data}


def apply_saved_encounter(pokemon, data: dict) -> None:
    """Load a stored encounter into ``pokemon`` with fresh in-battle state.

    ``update_stats`` recomputes max HP and clamps ``current_hp`` into
    ``[0, max_hp]``, so a hand-edited value can't produce an impossible HP.
    """
    pokemon.update_stats(
        **data,
        stat_stages={
            "atk": 0,
            "def": 0,
            "spa": 0,
            "spd": 0,
            "spe": 0,
            "accuracy": 0,
            "evasion": 0,
        },
        volatile_status=set(),
    )
