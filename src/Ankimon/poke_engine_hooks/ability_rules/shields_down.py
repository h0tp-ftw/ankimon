"""Shields Down: Minior's form follows its HP.

Above half its HP Minior is in Meteor form: its shields keep off status
conditions, which the engine knows, and off weather damage (``residual``), and
it has Meteor's stats. At half or below it is in Core form, with Core's stats.
Ankimon keeps the two forms apart as species, so the switch is shown to the
engine as a change of stats rather than of species.
"""

import math
from contextlib import ExitStack, contextmanager

from ...poke_engine import constants, find_state_instructions
from ...poke_engine.data import pokedex
from ...pyobj.pokemon_obj import PokemonObject
from .layering import layer, layer_damage
from .suppression import effective_ability, shown_as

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


def in_meteor_form(pokemon, foe):
    """Whether ``pokemon`` is a Shields Down holder whose shields are up."""
    return effective_ability(pokemon, foe) == SHIELDS_DOWN and pokemon.hp * 2 > pokemon.maxhp


def _iv_of(own_stat, own_base, level, ev, multiplier):
    """An IV that yields ``own_stat`` under Ankimon's stat formula.

    The engine's Pokémon carries the final stat but not the IV, and the other
    form's stat needs the whole formula. Both formulas in play are straight
    lines in the base stat, so the IV read back out of the form the engine
    carries shifts the other stat by its own base difference.
    """
    feed = 2 * own_base + int(ev / 4)
    stage = round(own_stat / multiplier) - 5  # int((feed + iv) * level / 100)
    low = max(0, math.ceil(100 * stage / level - feed))
    high = min(31, math.ceil(100 * (stage + 1) / level - feed) - 1)
    for iv in (31, (low + high) // 2, low):
        if low <= iv <= high:
            return iv
    return 31


def _form_stat(own_stat, own_base, other_base, level, ev, name, nature):
    """The stat of ``other_base``, with the same training as ``own_stat``."""
    multiplier = PokemonObject.get_nature_stat_mult(name, nature)
    iv = _iv_of(own_stat, own_base, level, ev, multiplier)
    stage = int((2 * other_base + iv + int(ev / 4)) * level / 100)
    return int((5 + stage) * multiplier)


def _stats_shown(pokemon, foe):
    """The other form's stats, for a Minior whose shields do not match its species.

    Each stat follows its own level, IV, EV and nature. Fitting one line across
    the stats, as the raw base-stat ratios suggest, would let one stat's
    training drag the others along.
    """
    if effective_ability(pokemon, foe) != SHIELDS_DOWN or not pokemon.id.startswith(_CORE):
        return {}
    shields_up = pokemon.hp * 2 > pokemon.maxhp
    if shields_up == (pokemon.id == _METEOR):
        return {}
    own = pokedex.get(pokemon.id)
    other = pokedex.get(_METEOR if shields_up else _CORE)
    if not own or not other:
        return {}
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


@contextmanager
def _in_their_forms(first, second):
    """Show the engine each Minior with the stats of the form it is in."""
    with ExitStack() as stack:
        for pokemon, foe in ((first, second), (second, first)):
            changes = _stats_shown(pokemon, foe)
            if changes:
                stack.enter_context(shown_as(pokemon, **changes))
        yield


def _damage(original):
    def calculate(attacker, defender, move, conditions=None, calc_type="average"):
        with _in_their_forms(attacker, defender):
            return original(attacker, defender, move, conditions, calc_type)

    return calculate


def _speed(original):
    def get_effective_speed(state, side):
        if side == state.user:
            first, second = state.user.active, state.opponent.active
        else:
            first, second = state.opponent.active, state.user.active
        with _in_their_forms(first, second):
            return original(state, side)

    return get_effective_speed


def install():
    layer_damage("shields_down", _damage)
    layer(find_state_instructions, "get_effective_speed", "shields_down", _speed)
