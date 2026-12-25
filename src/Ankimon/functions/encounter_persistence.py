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

import math
from functools import wraps
from typing import Any, Optional

ENCOUNTER_KEY = "current_encounter"

# Only the GUI thread advances this marker. Workers can check identity without
# reading a mutable Pokémon or making card answers wait for a snapshot.
_revision = object()


def encounter_revision():
    """None while an action can change both the live enemy and the save."""
    return _revision


def changes_encounter(action):
    """Invalidate old captures before the first write, including nested dialogs."""

    @wraps(action)
    def run(*args, **kwargs):
        global _revision
        outer = _revision is not None
        _revision = None
        try:
            return action(*args, **kwargs)
        finally:
            if outer:
                _revision = object()

    return run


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
    "battle_rounds",
    "already_caught",
    "ball_missed",
    "ball_thrown",
    "tier",
    "ev_yield",
    "shiny",
    "mega",
    "special_form",
    "current_hp",
)


def encounter_to_dict(pokemon, *, just_caught: bool = False) -> dict:
    """The JSON-serialisable fields that describe ``pokemon`` as an encounter."""
    # Older clients ignore already_caught. Leave them no opponent to restore
    # between the catch commit and the next encounter, even on close or sync.
    if just_caught or getattr(pokemon, "already_caught", False) is True:
        return {"already_caught": True}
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


# The database whose encounter the live enemy currently is, as (db, db_path):
# the dev-account switch points the same db object at another file. Until
# startup has restored or rolled an encounter, the live enemy is still the
# placeholder built at import (a named Rattata), and saving it on close would
# overwrite the encounter the database actually holds. Closing a profile keeps
# this: Anki can reopen one without reloading add-ons, and the enemy stays live.
_owner = None


def _owner_key(db):
    return None if db is None else (db, getattr(db, "db_path", None))


def mark_encounter_active(db) -> None:
    """Record that the live enemy is ``db``'s real encounter (restored or rolled)."""
    global _owner
    _owner = _owner_key(db)


def save_current_encounter(db, pokemon) -> bool:
    """Store ``pokemon``, a real encounter, as the current one. True on success."""
    if db is None or pokemon is None or not getattr(pokemon, "name", None):
        return False
    # Before the write: if it raises, the close save can still retry.
    mark_encounter_active(db)
    db.set_user_data(ENCOUNTER_KEY, encounter_to_dict(pokemon))
    return True


def has_live_encounter(db, pokemon) -> bool:
    """Has this save restored or generated a real opponent?"""
    return (
        db is not None
        and _owner == _owner_key(db)
        and bool(getattr(pokemon, "name", None))
    )


def live_encounter(db, pokemon) -> Optional[dict]:
    """Freeze the active encounter for a close or sync, excluding placeholders."""
    if not has_live_encounter(db, pokemon):
        return None
    return encounter_to_dict(pokemon)


def save_encounter_on_close(db, pokemon) -> bool:
    """Store the live encounter's HP on profile close.

    Saves only when this session restored or rolled an encounter for ``db``:
    if startup stopped early (missing assets, say), the live enemy is the
    placeholder and the saved encounter must be left as it is.
    """
    data = live_encounter(db, pokemon)
    if data is None:
        return False
    db.set_user_data(ENCOUNTER_KEY, data)
    return True


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _valid_base_experience(value, level):
    # Older saves can contain fractional XP. Defeat rounds after scaling it
    # by level, so keep the original value if that calculation is safe.
    if not (_is_int(value) or isinstance(value, float)) or value < 0:
        return False
    try:
        return math.isfinite(value * level)
    except OverflowError:
        return False  # A JSON integer can be too large to convert to float.


# The battle engine reads all six base stats, and divides by some of them.
_BASE_STATS = ("hp", "atk", "def", "spa", "spd", "spe")


def load_current_encounter(db) -> Optional[dict]:
    """The stored encounter, or None if there is none, or it is over or malformed."""
    if db is None:
        return None
    data = db.get_user_data(ENCOUNTER_KEY, None)
    if not isinstance(data, dict):
        return None
    # Its catch is saved, so that battle is over: the caller rolls a new one.
    if data.get("already_caught") is True:
        return None
    if not isinstance(data.get("name"), str) or not data["name"]:
        return None
    if not _is_int(data.get("id")) or not _is_int(data.get("level")):
        return None
    # No upper bound: with misc.remove_level_cap, wild levels go past 100.
    if data["level"] < 1:
        return None
    base_stats = data.get("base_stats")
    if not isinstance(base_stats, dict):
        return None
    if not all(_is_int(base_stats.get(s)) and base_stats[s] > 0 for s in _BASE_STATS):
        return None
    # A negative EV or IV gives a negative max HP, which no battle can use.
    for spread in ("ev", "iv"):
        values = data.get(spread)
        if values is None:
            continue
        if not isinstance(values, dict):
            return None
        if not all(
            _is_int(v) and v >= 0 for s, v in values.items() if s in _BASE_STATS
        ):
            return None
    # The engine only normalises the ability's name, so any string will do.
    if data.get("ability") is not None and not isinstance(data["ability"], str):
        return None
    # Lazy: the bridge pulls in the whole battle engine.
    from ..poke_engine_hooks import is_engine_move, is_engine_type

    types = data.get("type")
    if not isinstance(types, list) or not types:
        return None
    if not all(isinstance(t, str) and is_engine_type(t) for t in types):
        return None

    attacks = data.get("attacks")
    if not isinstance(attacks, list):
        return None
    if not all(isinstance(move, str) and is_engine_move(move) for move in attacks):
        return None
    if not _is_int(data.get("current_hp")) or data["current_hp"] < 0:
        return None

    # Defeat credits trainer XP before calculating these rewards. A bad value
    # would leave a fainted enemy that can pay trainer XP again on retry.
    # Older saves may omit either field. Supply the defaults explicitly so
    # update_stats cannot inherit the previous encounter's rewards.
    base_experience = data.get("base_experience", 0)
    if not _valid_base_experience(base_experience, data["level"]):
        return None
    ev_yield = data.get("ev_yield", {})
    if not isinstance(ev_yield, dict) or not all(
        _is_int(value) and value >= 0 for value in ev_yield.values()
    ):
        return None
    encounter = {key: data[key] for key in _FIELDS if key in data}
    encounter["base_experience"] = base_experience
    encounter["ev_yield"] = ev_yield
    # Older saves have no count, and must not inherit the previous enemy's.
    rounds = data.get("battle_rounds")
    encounter["battle_rounds"] = rounds if _is_int(rounds) and rounds >= 0 else 0
    encounter["already_caught"] = False
    encounter["ball_missed"] = data.get("ball_missed") is True
    encounter["ball_thrown"] = data.get("ball_thrown") is True
    # A wild Pokemon saved before pokedex.json corrected its form's ability
    # (#1145) would otherwise fight with, and be caught with, the old one.
    # Best effort: failing to check must never cost the player the encounter.
    try:
        from ..pyobj.database_manager import required_species_ability

        ability = required_species_ability(encounter)
    except Exception:
        ability = None
    if ability is not None:
        encounter["ability"] = ability
    return encounter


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
