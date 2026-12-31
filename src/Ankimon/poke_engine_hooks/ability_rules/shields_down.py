"""Shields Down: Minior's form follows its HP.

Above half its HP Minior is in Meteor form: its shields keep off status
conditions, and it has Meteor's stats. At half or below it is in Core form, with
Core's stats. It changes form as it enters and at the end of a turn, not in the
middle of one, so the HP it began the turn with decides both. Ankimon keeps the
two forms apart as species, so the switch is shown to the engine as a change of
stats rather than of species.

Neither Neutralizing Gas nor Mold Breaker reaches this ability, and it does
nothing for any other Pokémon.
"""

from contextlib import ExitStack
from contextvars import ContextVar

from ...poke_engine import constants, find_state_instructions, instruction_generator
from ...poke_engine.data import pokedex
from ...pyobj.pokemon_obj import PokemonObject
from .layering import layer, layer_damage
from .suppression import shown_as

SHIELDS_DOWN = "shieldsdown"
_CORE = "minior"
_METEOR = "miniormeteor"
#: Each stat the two forms differ in, by the attribute the engine reads it
#: from, the name Ankimon's formula calls it, and its slot in the engine
#: Pokémon's ``evs`` tuple.
_STAT_INPUTS = {
    constants.ATTACK: ("attack", "atk", 1),
    constants.DEFENSE: ("defense", "def", 2),
    constants.SPECIAL_ATTACK: ("special_attack", "spa", 3),
    constants.SPECIAL_DEFENSE: ("special_defense", "spd", 4),
    constants.SPEED: ("speed", "spe", 5),
}


#: While a turn is resolved: whether each holder began it with its shields up.
_shields_up = ContextVar("ankimon_shields_up", default={})


def in_meteor_form(pokemon):
    """Whether ``pokemon`` is a Minior whose shields are up. No one else has any."""
    if (
        pokemon.ability != SHIELDS_DOWN
        or not pokemon.id.startswith(_CORE)
        or constants.TRANSFORM in getattr(pokemon, "volatile_status", ())
    ):
        return False
    began_up = _shields_up.get().get(pokemon)
    return pokemon.hp * 2 > pokemon.maxhp if began_up is None else began_up


def _form_stat(own_stat, own_base, other_base, level, ev, name, nature):
    """The stat of ``other_base``, with the same training as ``own_stat``.

    The engine's Pokémon carries the final stat but not the IV, which the other
    form's stat needs. Several IVs can give the same stat, and the one in the
    middle is never far off. A stat that no IV gives is taken for the nearest
    one that some IV does.
    """
    multiplier = PokemonObject.get_nature_stat_mult(name, nature)

    def stat(base, iv):
        return int((5 + int((2 * base + iv + int(ev / 4)) * level / 100)) * multiplier)

    off_by = {iv: abs(stat(own_base, iv) - own_stat) for iv in range(32)}
    closest = min(off_by.values())
    fitting = [iv for iv, difference in off_by.items() if difference == closest]
    return stat(other_base, fitting[len(fitting) // 2])


def _stats_shown(pokemon):
    """The other form's stats, for a Minior whose shields do not match its species.

    Each stat follows its own level, IV, EV and nature. Fitting one line across
    the stats, as the raw base-stat ratios suggest, would let one stat's
    training drag the others along.
    """
    if (
        pokemon.ability != SHIELDS_DOWN
        or not pokemon.id.startswith(_CORE)
        or constants.TRANSFORM in getattr(pokemon, "volatile_status", ())
    ):
        return {}
    shields_up = in_meteor_form(pokemon)
    if shields_up == (pokemon.id == _METEOR):
        return {}
    # The engine's Pokédex has one Core entry for every colour.
    core, meteor = pokedex[_CORE], pokedex[_METEOR]
    own, other = (core, meteor) if shields_up else (meteor, core)
    shown = {}
    for stat, (attribute, name, slot) in _STAT_INPUTS.items():
        if other["baseStats"][stat] == own["baseStats"][stat]:
            continue
        shown[attribute] = _form_stat(
            getattr(pokemon, attribute),
            own["baseStats"][stat],
            other["baseStats"][stat],
            pokemon.level,
            pokemon.evs[slot],
            name,
            pokemon.nature,
        )
    return shown


def _in_their_forms(battlers_of):
    """Wrap a function that reads stats, to show it each Minior in the form it is in.

    ``battlers_of`` picks the two battlers out of the function's arguments.
    """

    def wrap(original):
        def read(*args, **kwargs):
            battlers = battlers_of(*args)
            if all(pokemon.ability != SHIELDS_DOWN for pokemon in battlers):
                return original(*args, **kwargs)
            with ExitStack() as stack:
                for pokemon in battlers:
                    changes = _stats_shown(pokemon)
                    if changes:
                        stack.enter_context(shown_as(pokemon, **changes))
                return original(*args, **kwargs)

        return read

    return wrap


def _turn(original):
    """The form each holder began the turn in holds until the turn is over.

    Both functions this wraps are handed the battle as the turn began, with the
    turn so far as instructions still to be applied.
    """

    def resolve(mutator, *args):
        state = mutator.state
        shields = {
            pokemon: in_meteor_form(pokemon)
            for pokemon in (state.user.active, state.opponent.active)
            if pokemon.ability == SHIELDS_DOWN
        }
        if not shields:
            return original(mutator, *args)
        token = _shields_up.set(shields)
        try:
            return original(mutator, *args)
        finally:
            _shields_up.reset(token)

    return resolve


def _status(original):
    # The engine's own check reads the HP the turn so far has left.
    def immune_to_status(state, defending_pkmn, attacking_pkmn, status):
        if defending_pkmn.ability != SHIELDS_DOWN:
            return original(state, defending_pkmn, attacking_pkmn, status)
        if in_meteor_form(defending_pkmn):
            return True
        with shown_as(defending_pkmn, ability=None):
            return original(state, defending_pkmn, attacking_pkmn, status)

    return immune_to_status


def install():
    layer_damage(
        "shields_down", _in_their_forms(lambda attacker, defender, *_: (attacker, defender))
    )
    layer(
        find_state_instructions,
        "get_effective_speed",
        "shields_down",
        _in_their_forms(lambda state, side: (side.active,)),
    )
    # Foul Play, Gyro Ball and others read the stats as they set their power.
    layer(
        find_state_instructions,
        "update_attacking_move",
        "shields_down",
        _in_their_forms(lambda side, attacker, defender, *_: (attacker, defender)),
    )
    layer(instruction_generator, "immune_to_status", "shields_down", _status)
    layer(find_state_instructions, "get_state_instructions_from_move", "shields_down", _turn)
    layer(instruction_generator, "get_end_of_turn_instructions", "shields_down", _turn)
