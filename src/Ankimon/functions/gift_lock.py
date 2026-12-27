"""A gift that can't be used before a certain trainer level (#1435).

The player owns such a Pokémon and can trade it, but it can't be active, in the team, in a
phone battle or the holder of XP Share. Its record has the level as ``unlock_level``. That
stays for good: after a trade it counts for the new owner, too. So never save whether a
Pokémon is locked. Ask ``why_locked`` each time.

Most Pokémon don't have the field. Don't write defaults: other code compares whole records.
"""

UNLOCK_LEVEL = "unlock_level"
# Trainer levels have no end. This is the most that a gift or a trade can ask for.
HIGHEST = 999


def is_unlock_level(value):
    """Whether this can be the level of a lock. type(), because True is an int."""
    return type(value) is int and 1 <= value <= HIGHEST


def unlock_level(pokemon):
    """The trainer level that the Pokémon with this record needs, or 0 without a lock."""
    level = pokemon.get(UNLOCK_LEVEL)
    return level if is_unlock_level(level) else 0


def lock_sentence(level, name=""):
    """Players can take it for the level of the Pokémon, so it says whose it is."""
    start = f"{name} is locked" if name else "Locked"
    return f"{start} until your trainer level is {level}."


def why_locked(pokemon, db, name=""):
    """Why the player can't use the Pokémon with this record yet, or "" if they can.

    ``db`` is the save that it is in. Its trainer level counts, and not the one in
    ``services``: the save is checked before those exist, and a second one can be open.
    """
    needed = unlock_level(pokemon)
    if not needed:
        return ""
    level = saved_trainer_level(db)
    if level >= needed:
        return ""
    return f"{lock_sentence(needed, name)} You are at {level}."


def saved_trainer_level(db):
    return trainer_level(db.get_config_value("trainer.level", 0))


def trainer_level(value):
    """The saved ``trainer.level`` as a number. 0 for one that can't be read."""
    try:
        return int(float(value))
    except (TypeError, ValueError, OverflowError):
        return 0
