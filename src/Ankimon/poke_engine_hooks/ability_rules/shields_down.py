"""Shields Down: Minior's form follows its HP.

Above half its HP Minior is in Meteor form: its shields keep off status
conditions, which the engine knows, and off weather damage (``residual``), and
it has Meteor's stats. At half or below it is in Core form, with Core's stats.
Ankimon keeps the two forms apart as species, so the switch is shown to the
engine as a change of stats rather than of species.
"""

from contextlib import ExitStack, contextmanager

from ...poke_engine import constants, find_state_instructions
from ...poke_engine.data import pokedex
from .layering import layer, layer_damage
from .suppression import effective_ability, shown_as

SHIELDS_DOWN = "shieldsdown"
_CORE = "minior"
_METEOR = "miniormeteor"
#: Stat of a base-stat table, by the attribute the engine reads it from.
_ATTRIBUTES = {
    constants.ATTACK: "attack",
    constants.DEFENSE: "defense",
    constants.SPECIAL_ATTACK: "special_attack",
    constants.SPECIAL_DEFENSE: "special_defense",
    constants.SPEED: "speed",
}


def in_meteor_form(pokemon, foe):
    """Whether ``pokemon`` is a Shields Down holder whose shields are up."""
    return effective_ability(pokemon, foe) == SHIELDS_DOWN and pokemon.hp * 2 > pokemon.maxhp


def _stat_line(pokemon, base_stats):
    """How this Pokémon's stats follow its base stats: ``stat = slope * base + offset``.

    Both formulas in play, the engine's and Ankimon's own, are straight lines
    in the base stat, so the other form's stats follow the same line.
    """
    xs = [base_stats[stat] for stat in _ATTRIBUTES]
    ys = [getattr(pokemon, attribute) for attribute in _ATTRIBUTES.values()]
    mean_x, mean_y = sum(xs) / len(xs), sum(ys) / len(ys)
    spread = sum((x - mean_x) ** 2 for x in xs)
    if not spread:
        return mean_y / mean_x, 0
    slope = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys)) / spread
    return slope, mean_y - slope * mean_x


def _stats_shown(pokemon, foe):
    """The other form's stats, for a Minior whose shields do not match its species."""
    if effective_ability(pokemon, foe) != SHIELDS_DOWN or not pokemon.id.startswith(_CORE):
        return {}
    shields_up = pokemon.hp * 2 > pokemon.maxhp
    if shields_up == (pokemon.id == _METEOR):
        return {}
    own = pokedex.get(pokemon.id)
    other = pokedex.get(_METEOR if shields_up else _CORE)
    if not own or not other:
        return {}
    slope, offset = _stat_line(pokemon, own["baseStats"])
    return {
        _ATTRIBUTES[stat]: round(slope * other["baseStats"][stat] + offset)
        for stat in _ATTRIBUTES
        if other["baseStats"][stat] != own["baseStats"][stat]
    }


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
