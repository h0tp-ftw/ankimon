"""Everything one Pokémon can evolve into, as rows for the Pokémon PC (#1359).

``evolution_readiness`` picks one evolution and says whether it can happen now. This lists
them all, from the same data and the same gates, so that a row never promises something
the game then refuses. It only reads.
"""

from __future__ import annotations

from typing import NamedTuple

from ..localized_text import item_name, stat_name, type_name
from ..move_names import format_move_name
from ..services import services
from .condition_evolutions import _normalize, misses_count, recorded_move_uses
from .evolution_requirements import (
    HITMONLEE,
    HITMONTOP,
    TYROGUE,
    ability_allows,
    individual_evolution,
    party_allows,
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
    get_time_of_day,
    is_evening,
)
from .move_locks import known_moves
from .pokedex_functions import (
    _ITEM_EVO_TRIGGERS,
    _LEVEL_EVO_TRIGGERS,
    _csv_gender_id,
    _evolution_row_gender_id,
    _load_pokedex_cache,
    evolution_item_matches,
    filter_gender_split_forms,
    filter_nature_split_forms,
    gender_allows_evolution,
    resolve_display_name,
    safe_int,
    search_pokedex_by_id,
)

_WHEN = {"day": "during the day", "evening": "in the evening", "night": "at night"}


class _Need(NamedTuple):
    """One thing that an evolution asks for."""

    text: str
    met: bool
    is_region: bool = False
    # Why it can't evolve without this, if "Needs" and the text don't say it.
    why: str = ""
    # Nothing else helps while this is missing, such as the stone for the wrong gender.
    rules_out: bool = False


class _Route(NamedTuple):
    id: int
    needs: tuple
    # False: something other than level, friendship, time or an item is in the way, such
    # as the gender or the active region. The game picks another evolution, or none.
    open: bool
    # Only the active region is left to do, and nothing else can happen until then.
    set_region: bool = False
    # What it uses up, by its name in the bag. None without an item, or if there is none.
    item: str | None = None


def evolution_routes(pokemon, readiness=None, now=None, friendship_time_enabled=True):
    """How ``pokemon`` can evolve: ``{"status", "ready_id", "routes"}``.

    * ``status``: one sentence about the Pokémon itself, else ``""``.
    * ``ready_id``: what it can evolve into right now without an item, else None.
    * ``routes``: one for each evolution, what is possible first. ``ready`` marks the one
      of ``ready_id``, and ``now`` that one and those whose ``item`` is in the bag. With
      ``set_region``, only the active region is left to do. ``needs`` has a ``text`` for
      each thing it asks for, whether that is ``met``, and whether it ``is_region``.
      ``note`` says what it uses up, or what is missing: what rules it out, else the first.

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
        routes = _level_routes(species_id, pokemon, now)
    elif friendship_time_enabled:
        routes = _friendship_routes(species_id, pokemon, now)
    else:
        routes = []
    items = _item_routes(species_id, pokemon, now)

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

    def is_possible(route):
        if route.id == ready_id:
            return True
        return route.item is not None and all(need.met for need in route.needs)

    ordered = [
        *sorted(routes, key=lambda route: (route.id != ready_id, not route.open)),
        *sorted(items, key=lambda route: not route.open),
    ]
    # Eevee has more than a low window shows at once.
    ordered.sort(key=lambda route: not is_possible(route))
    return {
        "status": status,
        "ready_id": ready_id,
        "routes": [
            {
                "id": route.id,
                "ready": route.id == ready_id,
                "now": is_possible(route),
                "item": route.item,
                "set_region": route.set_region,
                "note": _note(route, is_possible(route)),
                "needs": [
                    {"text": need.text, "met": need.met, "is_region": need.is_region}
                    for need in route.needs
                ],
            }
            for route in ordered
        ],
    }


def _note(route, is_possible):
    if is_possible:
        # The player may have several that fit, such as two Sweets.
        used = route.item and item_name(
            route.item, route.item.replace("-", " ").title()
        )
        return f"Uses your {used}" if used else "Ready to evolve"
    missing = [need for need in route.needs if not need.met]
    if not missing:
        return "It holds an Everstone"
    return next((need for need in missing if need.rules_out), missing[0]).why


def _friendship_routes(species_id, pokemon, now):
    evolutions = get_friendship_evolutions_for_species(species_id)
    friendship = safe_int(_pokemon_attr(pokemon, "friendship"))
    known = _known_move_types(pokemon)
    # A Fairy-type move turns every Eevee into Sylveon, at any time of day.
    decided_by = next(
        (evo.known_move_type for evo in evolutions if evo.known_move_type in known),
        None,
    )
    routes = []
    for evo in evolutions:
        move = None
        if evo.known_move_type:
            kind = type_name(evo.known_move_type)
            move = _Need(f"a {kind}-type move", evo.known_move_type in known)
        elif decided_by:
            without = f"without a {type_name(decided_by)}-type move"
            move = _Need(without, False, why=f"Only {without}", rules_out=True)
        needs = _needs(
            _Need(f"{evo.min_happiness} friendship", friendship >= evo.min_happiness),
            move,
            _time(evo.time_of_day, now),
        )
        routes.append(_Route(evo.evo_id, needs, evo.known_move_type == decided_by))
    return routes


def _level_routes(species_id, pokemon, now):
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
        entry = _entry(evo.evo_id)
        level_ok = safe_int(_pokemon_attr(pokemon, "level")) >= evo.min_level
        region = _region(entry.get("evoRegion"), regions)
        gender = _gender(evo.evo_id, pokemon, _LEVEL_EVO_TRIGGERS)
        stats = species_id == TYROGUE and _tyrogue_stats(evo.evo_id, decided)
        needs = _needs(
            # Evolutions without a level count as level 1.
            evo.min_level > 1 and _Need(f"Lv {evo.min_level}", level_ok),
            _condition(entry, pokemon),
            _teammate(party_requirement(evo.evo_id)),
            stats,
            _time(evo.time_of_day, now),
            region,
            gender,
        )
        routes.append(
            _Route(
                evo.evo_id,
                needs,
                all(need.met for need in (region, gender, stats) if need),
                _only_the_region_is_left(entry, needs, pokemon),
            )
        )
    return _distinct(routes)


def _item_routes(species_id, pokemon, now):
    evolutions = get_item_evolutions_for_species(species_id)
    bag = _items_in_the_bag() if evolutions else ()
    routes = []
    for evo in evolutions:
        regions = [
            _entry(other.evo_id).get("evoRegion")
            for other in evolutions
            if other.required_item == evo.required_item
        ]
        # The region only decides between evolutions with the same item.
        region = len(regions) > 1 and _region(
            _entry(evo.evo_id).get("evoRegion"), regions
        )
        gender = _gender(evo.evo_id, pokemon, _ITEM_EVO_TRIGGERS)
        wanted = {"evoItem": evo.required_item}
        item = next(
            (name for name in bag if evolution_item_matches(wanted, name)), None
        )
        name = item_name(evo.required_item, evo.required_item)
        needs = _needs(
            _Need(
                # Milcery takes every Sweet: see evolution_item_matches.
                "any Sweet" if evo.required_item == "Sweet" else name,
                item is not None,
                why=f"You have no {name}",
            ),
            _time(evo.time_of_day, now),
            region,
            gender,
        )
        is_open = all(need.met for need in (region, gender) if need)
        routes.append(_Route(evo.evo_id, needs, is_open, item=item))
    return _distinct(routes)


def _distinct(routes):
    """One route for each evolution that can happen.

    When two evolutions ask for the same, the game always takes the first, so the others
    never happen.
    """
    distinct = []
    for route in routes:
        if not any(
            route.id == seen.id or route.needs == seen.needs for seen in distinct
        ):
            distinct.append(route)
    return distinct


def _needs(*needs):
    """Those that apply, as the start of a line each."""
    return tuple(
        need._replace(
            text=need.text[:1].upper() + need.text[1:],
            why=need.why or f"Needs {need.text}",
        )
        for need in needs
        if need
    )


def _entry(evo_id):
    return _load_pokedex_cache().get(search_pokedex_by_id(evo_id)) or {}


def _region(region, all_regions):
    """What an evolution asks of the active region, if anything.

    It names the setting: "in Hisui" sounds like a place to travel to (#1405).
    """
    active = (_active_region() or "").casefold()
    if region:
        if region.casefold() == active:
            return _Need(f"Active region: {region}", True, True)
        text = f"Switch Active region to {region}"
        return _Need(text, False, True, why=text)
    for other in all_regions:
        if other and other.casefold() == active:
            text = f"Switch Active region away from {other}"
            return _Need(text, False, True, why=text)
    return None


def _only_the_region_is_left(entry, needs, pokemon):
    """Wyrdeer has no other form to become, so its Stantler waits for the region alone."""
    return (
        safe_int(entry.get("evoMoveUses")) > 0
        and [need.is_region for need in needs if not need.met] == [True]
        and not _pokemon_attr(pokemon, "everstone")
    )


def _time(time_of_day, now):
    if not time_of_day:
        return None
    when = _WHEN[time_of_day]
    if time_of_day == "evening":
        met = is_evening(now)
    else:
        met = get_time_of_day(now) == time_of_day
    return _Need(when, met, why=f"Only {when}")


def _items_in_the_bag():
    db = services.db
    if db is None:
        return ()
    return [
        row["item_name"]
        for row in db.get_all_items()
        if safe_int(row.get("quantity")) > 0
    ]


def _gender(evo_id, pokemon, triggers):
    """The gender an evolution needs if this Pokémon has another one."""
    if gender_allows_evolution(
        evo_id, _csv_gender_id(_pokemon_gender(pokemon)), triggers
    ):
        return None
    female = _evolution_row_gender_id(evo_id, triggers) == 1
    text = "female only" if female else "male only"
    why = f"Only for {'females' if female else 'males'}"
    return _Need(text, False, why=why, rules_out=True)


def _condition(entry, pokemon):
    """What an evolution asks for beside a level, from its pokedex.json entry."""
    # Losing enough HP is saved as one use (see condition_evolutions).
    uses = recorded_move_uses(
        _pokemon_attr(pokemon, "individual_id"), _pokemon_attr(pokemon, "evo_condition")
    )
    hp_lost = safe_int(entry.get("evoHpLost"))
    if hp_lost > 0:
        return _Need(f"{hp_lost} HP lost in one battle, without fainting", uses > 0)
    if (entry.get("evoCondition") or "").lower() == "minimumdefeated":
        defeated = safe_int(_pokemon_attr(pokemon, "pokemon_defeated"))
        return _count("defeated Pokémon", defeated, safe_int(entry.get("evoDefeated")))
    if entry.get("evoType") != "levelMove":
        return None
    move = format_move_name(entry["evoMove"])
    wanted = safe_int(entry.get("evoMoveUses"))
    if wanted > 0:
        return _count(f"{move} {'uses' if misses_count() else 'hits'}", uses, wanted)
    known = {_normalize(attack) for attack in known_moves(pokemon)}
    met = _normalize(entry["evoMove"]) in known
    return _Need(f"knows {move}", met, why=f"Needs to know {move}")


def _count(what, done, wanted):
    text = f"{what}: {min(done, wanted)}/{wanted}"
    return _Need(text, done >= wanted, why=text[:1].upper() + text[1:])


def _teammate(requirement):
    if requirement is None:
        return None
    if requirement.species_id:
        teammate = resolve_display_name(
            requirement.species_id,
            search_pokedex_by_id(requirement.species_id),
            "",
            _settings().get("misc.language", 9),
        )
    else:
        teammate = f"{type_name(requirement.type_name)}-type Pokémon"
    return _Need(f"a {teammate} on your team", party_allows(requirement))


def _tyrogue_stats(evo_id, decided):
    attack, defense = stat_name("attack"), stat_name("defense")
    if evo_id == HITMONTOP:
        text = f"{attack} equals {defense}"
        why = f"Its {attack} must equal its {defense}"
    elif evo_id == HITMONLEE:
        text = f"{attack} above {defense}"
        why = f"Its {attack} must be above its {defense}"
    else:
        text = f"{defense} above {attack}"
        why = f"Its {defense} must be above its {attack}"
    return _Need(text, evo_id == decided, why=why)
