"""Pokémon that change form in battle by their ability.

Ankimon keeps the forms apart as species, and a battle goes by its Pokémon's species,
so the holder keeps its own and takes on the types and stats of the other form, as
Shields Down has it. Its maximum HP stays, because Ankimon's HP belongs to the saved
Pokémon: Zygarde heals to the part of its HP it would have in Complete form.

A form that follows the weather, the terrain or a held item changes as soon as those
do (``settle``). One that follows the HP changes as the turn ends.
"""

from ...poke_engine import constants, find_state_instructions, instruction_generator
from ...poke_engine.data import pokedex
from ...poke_engine.special_effects.moves import modify_move
from .layering import layer, layer_lookup
from .modifiers import SUNNY, held_type
from .shields_down import stats_in_form
from .suppression import effective_ability, effective_weather
from .traits import becomes, trait

_OPPOSITE = instruction_generator.opposite_side
_ACTIVE = instruction_generator.get_side_from_state
_RAINY = frozenset({constants.RAIN, constants.HEAVY_RAIN})
_TERRAIN_TYPES = {
    constants.ELECTRIC_TERRAIN: "electric",
    constants.GRASSY_TERRAIN: "grass",
    constants.MISTY_TERRAIN: "fairy",
    constants.PSYCHIC_TERRAIN: "psychic",
}
#: Abilities that give their holder a type by what is around it, or by what it holds.
_TYPE_GIVERS = frozenset({"forecast", "mimicry", "multitype", "rkssystem"})
_HUNGRY = "morpekohangry"


def current_form(pokemon):
    """The Pokédex key of the form ``pokemon`` is in."""
    return trait(pokemon, "_ankimon_form") or pokemon.id


def form_values(pokemon, form):
    """What ``pokemon`` has to become to be in ``form``."""
    own, other = pokedex[current_form(pokemon)], pokedex[form]
    values = {"_ankimon_form": form, **stats_in_form(pokemon, own, other)}
    if not pokemon.terastallized and own[constants.TYPES] != other[constants.TYPES]:
        values["types"] = [kind.lower() for kind in other[constants.TYPES]]
    return values


def _into(side, pokemon, form, **values):
    """The instruction that brings ``pokemon`` into ``form``, or None if there is none."""
    now = current_form(pokemon)
    if (
        form == now
        or form not in pokedex
        or now not in pokedex
        or not hasattr(pokemon, "_ankimon_form")
    ):
        return None
    return becomes(side, pokemon, **{**form_values(pokemon, form), **values})


# --- Types that follow the field or an item ----------------------------------------


def _given_type(state, pokemon, foe):
    """The type ``pokemon``'s ability gives it now, or None for its own."""
    ability = effective_ability(pokemon, foe)
    if ability == "forecast" and pokemon.id.startswith("castform"):
        weather = effective_weather(pokemon, foe, state.weather)
        if weather in SUNNY:
            return "fire"
        if weather in _RAINY:
            return "water"
        return "ice" if weather in constants.HAIL_OR_SNOW else "normal"
    if ability == "mimicry":
        return _TERRAIN_TYPES.get(state.field)
    if ability == "multitype" and pokemon.id.startswith("arceus"):
        return held_type(pokemon, "plate")
    if ability == "rkssystem" and pokemon.id.startswith("silvally"):
        return held_type(pokemon, "memory")
    return None


def settle(state):
    """The instructions that give each battler the type its ability gives it now."""
    steps = []
    for side, other in _OPPOSITE.items():
        pokemon, foe = _ACTIVE(state, side).active, _ACTIVE(state, other).active
        own = trait(pokemon, "_ankimon_own_types")
        if (pokemon.ability not in _TYPE_GIVERS and own is None) or pokemon.hp <= 0:
            continue
        given = None if pokemon.terastallized else _given_type(state, pokemon, foe)
        if given:
            values = {"types": [given], "_ankimon_own_types": own or pokemon.types}
        elif own:
            values = {"types": own, "_ankimon_own_types": None}
        else:
            continue
        step = becomes(side, pokemon, **values)
        if step:
            steps.append(step)
    return steps


def _action(original):
    def resolve(mutator, *args):
        state = mutator.state
        outcomes = original(mutator, *args)
        battlers = state.user.active, state.opponent.active
        if not any(
            p.ability in _TYPE_GIVERS or trait(p, "_ankimon_own_types") for p in battlers
        ):
            return outcomes
        for outcome in outcomes:
            mutator.apply(outcome.instructions)
            steps = settle(state)
            mutator.reverse(outcome.instructions)
            for step in steps:
                outcome.add_instruction(step)
        return outcomes

    return resolve


# --- Forms that follow the HP, or the turn -------------------------------------------


def _zen(side, pokemon):
    """Zen Mode: at half its HP or less, Darmanitan is in Zen form."""
    if not pokemon.id.startswith("darmanitan"):
        return None
    base = pokemon.id.removesuffix("zen")
    return _into(side, pokemon, f"{base}zen" if pokemon.hp * 2 <= pokemon.maxhp else base)


def _school(side, pokemon):
    """Schooling: from level 20, Wishiwashi forms a school above a quarter of its HP."""
    if not pokemon.id.startswith("wishiwashi") or pokemon.level < 20:
        return None
    schools = pokemon.hp * 4 > pokemon.maxhp
    return _into(side, pokemon, "wishiwashischool" if schools else "wishiwashi")


def _complete(side, pokemon):
    """Power Construct: at half its HP or less, Zygarde completes itself for good."""
    now, whole = current_form(pokemon), "zygardecomplete"
    if now not in ("zygarde", "zygarde10") or pokemon.hp * 2 > pokemon.maxhp:
        return None
    gained = 2 * (
        pokedex[whole][constants.BASESTATS]["hp"] - pokedex[now][constants.BASESTATS]["hp"]
    )
    gained = int(gained * pokemon.level / 100)
    hp = int(pokemon.maxhp * (pokemon.hp + gained) / (pokemon.maxhp + gained))
    step = _into(side, pokemon, whole)
    return [step, (constants.MUTATOR_HEAL, side, hp - pokemon.hp)] if step else None


def _switch_hunger(side, pokemon):
    """Hunger Switch: Morpeko is full one turn and hungry the next."""
    if not pokemon.id.startswith("morpeko") or pokemon.terastallized:
        return None
    full = current_form(pokemon) == _HUNGRY
    return _into(side, pokemon, "morpeko" if full else _HUNGRY)


_AT_END_OF_TURN = {
    "hungerswitch": _switch_hunger,
    "powerconstruct": _complete,
    "schooling": _school,
    "zenmode": _zen,
}


def at_end_of_turn(state, side, instructions):
    """The instructions that change the form of the Pokémon on ``side`` as a turn ends
    in which ``instructions`` happened."""
    pokemon = _ACTIVE(state, side).active
    if pokemon.hp <= 0:
        return []
    ability = effective_ability(pokemon, _ACTIVE(state, _OPPOSITE[side]).active)
    if ability == "iceface":
        steps = _refreezes(state, side, pokemon, instructions)
    elif ability in _AT_END_OF_TURN:
        steps = _AT_END_OF_TURN[ability](side, pokemon)
    else:
        return []
    return steps if isinstance(steps, list) else [steps] if steps else []


def _refreezes(state, side, pokemon, instructions):
    """Ice Face: hail or snow that starts gives Eiscue its face back."""
    if current_form(pokemon) != "eiscuenoice" or state.weather not in constants.HAIL_OR_SNOW:
        return None
    started = [step for step in instructions if step[0] == constants.MUTATOR_WEATHER_START]
    return _into(side, pokemon, "eiscue") if started else None


# --- Entering ------------------------------------------------------------------------


def _enters_as_school(state, side, entrant, other_side, foe):
    step = _school(side, entrant)
    return [step] if step else None


#: Forms that last until the encounter ends, also on the bench, by ability.
LASTING = {"iceface": "eiscuenoice", "powerconstruct": "zygardecomplete"}


def lasting(pokemon):
    """The abilities whose form ``pokemon`` is still in when it comes back."""
    form = trait(pokemon, "_ankimon_form")
    return {ability for ability, kept in LASTING.items() if pokemon.hp > 0 and form == kept}


def _enters_changed(state, side, entrant, other_side, foe):
    """Ice Face, Power Construct: the holder comes back as it left. Hail or snow gives
    Eiscue its face back."""
    ability = entrant.ability
    if ability not in trait(entrant, "_ankimon_spent") or (
        ability == "iceface" and state.weather in constants.HAIL_OR_SNOW
    ):
        return None
    step = _into(side, entrant, LASTING[ability])
    return [step] if step else None


def _enters_as_hero(state, side, entrant, other_side, foe):
    """Zero to Hero: Palafin is a hero once it has left the battle and come back."""
    if "zerotohero" not in trait(entrant, "_ankimon_spent") or entrant.id != "palafin":
        return None
    step = _into(side, entrant, "palafinhero")
    return [step] if step else None


def _shifts(state, side, entrant, other_side, foe):
    """Tera Shift: Terapagos enters in Terastal form, whose ability is Tera Shell."""
    if entrant.id != "terapagos":
        return None
    step = _into(side, entrant, "terapagosterastal", ability="terashell")
    return [step] if step else None


def _aura_wheel(original):
    def aurawheel(side, move, other_move, attacker, *turn):
        if trait(attacker, "_ankimon_form") is None:
            return original(side, move, other_move, attacker, *turn)
        hungry = current_form(attacker) == _HUNGRY
        return {**move, constants.TYPE: "dark" if hungry else "electric"}

    return aurawheel


ENTRIES = {
    **dict.fromkeys(LASTING, _enters_changed),
    "schooling": _enters_as_school,
    "terashift": _shifts,
    "zerotohero": _enters_as_hero,
}


def install():
    layer(find_state_instructions, "get_state_instructions_from_move", "forms", _action)
    layer_lookup(modify_move.move_lookup, "aurawheel", "forms", _aura_wheel)
