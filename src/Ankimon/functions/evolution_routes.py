"""Everything one Pokémon can evolve into, as rows for the Pokémon PC (#1359).

``evolution_readiness`` picks one evolution and says whether it can happen now. This lists
them all, from the same data and the same gates, so that a row never promises something
the game then refuses. It only reads.
"""

from __future__ import annotations

from typing import NamedTuple

from ..localized_text import item_name, stat_name, type_name
from ..move_names import format_move_name
from .condition_evolutions import misses_count, recorded_move_uses
from .evolution_requirements import (
    HITMONLEE,
    HITMONTOP,
    TYROGUE,
    ability_allows,
    individual_evolution,
    party_requirement,
)
from .friendship_evolution import (
    _active_region,
    _known_move_types,
    _pokemon_attr,
    _pokemon_gender,
    _settings,
    evolution_readiness,
    get_friendship_evolutions_for_species,
    get_item_evolutions_for_species,
    get_level_evolutions_for_species,
)
from .pokedex_functions import (
    _ITEM_EVO_TRIGGERS,
    _LEVEL_EVO_TRIGGERS,
    _csv_gender_id,
    _evolution_row_gender_id,
    _load_pokedex_cache,
    filter_gender_split_forms,
    filter_nature_split_forms,
    gender_allows_evolution,
    resolve_display_name,
    safe_int,
    search_pokedex_by_id,
)

_WHEN = {"day": "during the day", "evening": "in the evening", "night": "at night"}


class _Route(NamedTuple):
    id: int
    how: str
    # False: something other than level, friendship, time or an item is in the way, such
    # as the gender or the active region. The game picks another evolution, or none.
    open: bool


def evolution_routes(pokemon, readiness=None, now=None, friendship_time_enabled=True):
    """How ``pokemon`` can evolve: ``{"status", "ready_id", "routes"}``.

    * ``status``: one sentence about the Pokémon itself, else ``""``.
    * ``ready_id``: what it can evolve into right now without an item, else None.
    * ``routes``: ``{"id", "how", "ready"}`` for each evolution, what is possible first.

    ``readiness`` is what ``evolution_readiness`` said about the same Pokémon, if the
    caller has it already. Pass one that looked at the team. Without friendship evolutions
    (``friendship_time_enabled``) those rows are left out. A final form has no status and
    no routes.
    """
    if readiness is None:
        readiness = evolution_readiness(pokemon, now)
    if not readiness["evolvable"]:
        return {"status": "", "ready_id": None, "routes": []}

    species_id = int(_pokemon_attr(pokemon, "id"))
    # A species that evolves with friendship never evolves by level: see readiness.
    if not get_friendship_evolutions_for_species(species_id):
        routes = _level_routes(species_id, pokemon)
    elif friendship_time_enabled:
        routes = _friendship_routes(species_id, pokemon)
    else:
        routes = []
    items = _item_routes(species_id, pokemon)

    ready_id = None
    if readiness["ready"] and (
        readiness["method"] != "friendship" or friendship_time_enabled
    ):
        ready_id = readiness["evo_id"]

    status = ""
    if not routes and not items:
        status = "Friendship evolutions are turned off in Settings, so it won't evolve."
    elif _pokemon_attr(pokemon, "everstone"):
        # The Bag doesn't ask about an Everstone.
        if any(route.open for route in items):
            status = "It holds an Everstone, so only an item can evolve it."
        else:
            status = "It holds an Everstone, so it won't evolve."
    elif ready_id is not None and readiness["rejected"]:
        status = "You stopped it from evolving earlier. You can still evolve it."

    ordered = [
        *sorted(routes, key=lambda route: (route.id != ready_id, not route.open)),
        *sorted(items, key=lambda route: not route.open),
    ]
    return {
        "status": status,
        "ready_id": ready_id,
        "routes": [
            {"id": route.id, "how": route.how, "ready": route.id == ready_id}
            for route in ordered
        ],
    }


def _friendship_routes(species_id, pokemon):
    evolutions = get_friendship_evolutions_for_species(species_id)
    known = _known_move_types(pokemon)
    # A Fairy-type move turns every Eevee into Sylveon, at any time of day.
    decided_by = next(
        (evo.known_move_type for evo in evolutions if evo.known_move_type in known),
        None,
    )
    routes = []
    for evo in evolutions:
        how = f"{evo.min_happiness} friendship"
        without = ""
        if evo.known_move_type:
            how += f" and a {type_name(evo.known_move_type)}-type move"
        elif decided_by:
            without = f"without a {type_name(decided_by)}-type move"
        routes.append(
            _Route(
                evo.evo_id,
                _phrase(how, _WHEN.get(evo.time_of_day), without),
                evo.known_move_type == decided_by,
            )
        )
    return routes


def _level_routes(species_id, pokemon):
    evolutions = [
        evo
        for evo in get_level_evolutions_for_species(species_id)
        if ability_allows(species_id, evo.evo_id, pokemon)
    ]
    regions = [_entry(evo.evo_id).get("evoRegion") for evo in evolutions]

    # Which of these forms it becomes never changes, so the others are left out.
    possible = filter_gender_split_forms(
        [evo.evo_id for evo in evolutions], _pokemon_gender(pokemon)
    )
    possible = filter_nature_split_forms(possible, _pokemon_attr(pokemon, "nature"))
    decided = individual_evolution(species_id, pokemon)
    # A Tyrogue's stats do change.
    if species_id != TYROGUE and decided in possible:
        possible = [decided]

    routes = []
    for evo in evolutions:
        if evo.evo_id not in possible:
            continue
        region, region_ok = _region(_entry(evo.evo_id).get("evoRegion"), regions)
        gender, gender_ok = _gender(evo.evo_id, pokemon, _LEVEL_EVO_TRIGGERS)
        how = _phrase(
            # Evolutions without a level count as level 1.
            evo.min_level > 1 and f"At Lv {evo.min_level}",
            _condition(_entry(evo.evo_id), pokemon),
            _teammate(party_requirement(evo.evo_id)),
            species_id == TYROGUE and _tyrogue_stats(evo.evo_id),
            _WHEN.get(evo.time_of_day),
            region,
            gender,
        )
        stats_ok = species_id != TYROGUE or evo.evo_id == decided
        routes.append(_Route(evo.evo_id, how, region_ok and gender_ok and stats_ok))
    return _distinct(routes)


def _item_routes(species_id, pokemon):
    evolutions = get_item_evolutions_for_species(species_id)
    routes = []
    for evo in evolutions:
        regions = [
            _entry(other.evo_id).get("evoRegion")
            for other in evolutions
            if other.required_item == evo.required_item
        ]
        # The region only decides between evolutions with the same item.
        region, region_ok = (
            _region(_entry(evo.evo_id).get("evoRegion"), regions)
            if len(regions) > 1
            else ("", True)
        )
        gender, gender_ok = _gender(evo.evo_id, pokemon, _ITEM_EVO_TRIGGERS)
        how = _phrase(
            # Milcery takes every Sweet: see evolution_item_matches.
            "any Sweet"
            if evo.required_item == "Sweet"
            else item_name(evo.required_item, evo.required_item),
            _WHEN.get(evo.time_of_day),
            region,
            gender,
        )
        routes.append(_Route(evo.evo_id, how, region_ok and gender_ok))
    return _distinct(routes)


def _distinct(routes):
    """One route for each evolution that can happen.

    When two evolutions ask for the same, the game always takes the first, so the others
    never happen.
    """
    distinct = []
    for route in routes:
        if not any(route.id == seen.id or route.how == seen.how for seen in distinct):
            distinct.append(route)
    return distinct


def _phrase(*parts):
    text = ", ".join(part for part in parts if part)
    return text[:1].upper() + text[1:]


def _entry(evo_id):
    return _load_pokedex_cache().get(search_pokedex_by_id(evo_id)) or {}


def _region(region, all_regions):
    """What an evolution asks of the active region, and whether that is met."""
    active = (_active_region() or "").casefold()
    if region:
        return f"in {region}", region.casefold() == active
    for other in all_regions:
        if other and other.casefold() == active:
            return f"outside {other}", False
    return "", True


def _gender(evo_id, pokemon, triggers):
    """The gender an evolution needs if this Pokémon has another one."""
    if gender_allows_evolution(
        evo_id, _csv_gender_id(_pokemon_gender(pokemon)), triggers
    ):
        return "", True
    female = _evolution_row_gender_id(evo_id, triggers) == 1
    return "female only" if female else "male only", False


def _condition(entry, pokemon):
    """What an evolution asks for beside a level, from its pokedex.json entry."""
    hp_lost = safe_int(entry.get("evoHpLost"))
    if hp_lost > 0:
        return f"{hp_lost} HP lost in one battle, without fainting"
    if (entry.get("evoCondition") or "").lower() == "minimumdefeated":
        return f"{safe_int(entry.get('evoDefeated'))} defeated Pokémon"
    if entry.get("evoType") != "levelMove":
        return ""
    move = format_move_name(entry["evoMove"])
    uses = safe_int(entry.get("evoMoveUses"))
    if uses <= 0:
        return f"knows {move}"
    count = recorded_move_uses(
        _pokemon_attr(pokemon, "individual_id"), _pokemon_attr(pokemon, "evo_condition")
    )
    so_far = f" ({count} so far)" if 0 < count < uses else ""
    verb = "used" if misses_count() else "landed"
    return f"{move} {verb} {uses} times{so_far}"


def _teammate(requirement):
    if requirement is None:
        return ""
    if requirement.species_id:
        teammate = resolve_display_name(
            requirement.species_id,
            search_pokedex_by_id(requirement.species_id),
            "",
            _settings().get("misc.language", 9),
        )
    else:
        teammate = f"{type_name(requirement.type_name)}-type Pokémon"
    return f"with a {teammate} on your team"


def _tyrogue_stats(evo_id):
    attack, defense = stat_name("attack"), stat_name("defense")
    if evo_id == HITMONTOP:
        return f"with equal {attack} and {defense}"
    if evo_id == HITMONLEE:
        return f"with more {attack} than {defense}"
    return f"with more {defense} than {attack}"
