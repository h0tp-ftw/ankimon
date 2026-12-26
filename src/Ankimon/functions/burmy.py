"""Burmy's cloaks.

In the games, Burmy makes a new cloak from what is around it after each battle.
Ankimon has no places, so the type of the Pokémon it defeated stands in for one.
Wormadam keeps the cloak that its Burmy wore.

The games treat the cloaks as looks of a single Burmy, so they have no ids there.
The ids from 20001 are Ankimon's own, far from any that a new game could take, and
their sprites ship with the add-on (``addon_sprites/pokemon``).
"""

from ..services import services

PLANT, SANDY, TRASH = 412, 20001, 20002
CLOAKS = (PLANT, SANDY, TRASH)
_WORMADAM = {PLANT: 413, SANDY: 10004, TRASH: 10005}

_SANDY_TYPES = {"water", "ground", "rock", "dark", "ice"}  # Caves and beaches
_TRASH_TYPES = {"poison", "electric", "ghost", "steel"}  # Buildings


def cloak_for(types) -> int:
    """The Burmy that has just defeated a Pokémon of these types."""
    types = {str(name).lower() for name in types or ()}
    if types & _SANDY_TYPES:
        return SANDY
    return TRASH if types & _TRASH_TYPES else PLANT


def change_cloak(record: dict, defeated_id) -> bool:
    """Put the new cloak on a saved Burmy. False when nothing changes."""
    from .pokedex_functions import safe_int, search_pokedex, search_pokedex_by_id

    old = safe_int(record.get("id"))
    if old not in CLOAKS or not defeated_id:
        return False
    types = search_pokedex(search_pokedex_by_id(defeated_id), "types")
    new = cloak_for(types)
    if not types or new == old:
        return False
    record["id"] = new
    record["name"] = search_pokedex_by_id(new)
    return True


def is_same_burmy(one_id, other_id) -> bool:
    """Whether the two ids are cloaks of Burmy."""
    from .pokedex_functions import safe_int

    return safe_int(one_id) in CLOAKS and safe_int(other_id) in CLOAKS


def evolution_in_cloak(evo_id, burmy_id):
    """``evo_id``, or for a Wormadam, the one in the cloak that this Burmy wears."""
    from .pokedex_functions import safe_int

    if safe_int(evo_id) not in _WORMADAM.values():
        return evo_id  # Mothim has no cloak.
    return _WORMADAM.get(safe_int(burmy_id), evo_id)


def refresh_cloak(pokemon, record: dict) -> None:
    """Make the live Pokémon wear the cloak of its saved record."""
    if is_same_burmy(getattr(pokemon, "id", None), record.get("id")):
        for field in ("id", "name"):
            setattr(pokemon, field, record.get(field))


def mark_cloak_as_caught(db, pokemon_id) -> None:
    """Add the cloak to the Ankidex, once the Burmy that wears it is saved."""
    try:
        db.mark_as_caught(pokemon_id)
    except Exception as error:
        # The next launch adds every owned Pokémon that is missing.
        if services.logger is not None:
            services.logger.log("warning", f"Could not record the cloak: {error}")


def show_cloak_in_pc() -> None:
    """An open PC shows the new cloak. A closed one reads it when it opens."""
    try:
        from ..singletons import notify_stats_changed

        notify_stats_changed()
    except Exception as error:
        if services.logger is not None:
            services.logger.log("warning", f"Could not show the cloak: {error}")


def cloak_message(cloak, name) -> str:
    key = {PLANT: "plant", SANDY: "sandy", TRASH: "trash"}[cloak]
    return services.translator.translate(f"burmy_{key}_cloak", name=name)
