"""Damage that no attack deals, and the abilities that keep it out.

Magic Guard leaves its holder to be hurt by attacks only. The engine knows that
for weather, poison, burn and Leech Seed, and not for recoil, Life Orb, binding
moves, Salt Cure or Liquid Ooze. Overcoat and Minior in Meteor form are not
hurt by weather.

``guards_indirect`` is the one Magic Guard check. The engine's own checks read
the ability straight off the Pokémon, so they are shown a switched-off ability
as absent.
"""

from contextlib import ExitStack, contextmanager
from contextvars import ContextVar

from ...poke_engine import constants, damage_calculator, instruction_generator
from ...poke_engine.special_effects.abilities import modify_attack_being_used
from ...poke_engine.special_effects.items import modify_attack_being_used as items_being_used
from .layering import layer, strike_start
from .shields_down import in_meteor_form
from .suppression import (
    SteppedMutator,
    effective_ability,
    refreshing,
    shown_as,
    without_volatiles,
)

MAGIC_GUARD = "magicguard"
OVERCOAT = "overcoat"
LIFE_ORB = "lifeorb"
#: Volatile statuses whose end-of-turn damage the engine adds without a check.
_UNCHECKED_VOLATILES = frozenset({"partiallytrapped", "saltcure"})
#: The types the engine's weather damage passes over: Ice in hail, Rock in sand.
_WEATHER_PROOF_TYPES = ("ice", "rock")

_OPPOSITE = instruction_generator.opposite_side
_ACTIVE = instruction_generator.get_side_from_state

#: The types each battler really has, while the synthetic weather-proof types
#: stand in for them.
_real_types = ContextVar("ankimon_residual_real_types", default=None)


def guards_indirect(pokemon, foe):
    """Whether ``pokemon``'s working ability keeps out damage that no attack dealt."""
    return effective_ability(pokemon, foe) == MAGIC_GUARD


def safe_from_weather(pokemon, foe):
    """Whether ``pokemon``'s working ability keeps out weather damage."""
    return effective_ability(pokemon, foe) == OVERCOAT or in_meteor_form(pokemon, foe)


@contextmanager
def weather_proof(pokemon):
    """Show the engine ``pokemon`` with the types no weather hurts.

    The engine decides weather chip by type. The synthetic types must stay out
    of the damage formula — a Rock type added during a sandstorm earns the
    calculator's Special Defence bonus — so ``_delayed`` puts the real types
    back for Future Sight, the one hit the end of a turn calculates.
    """
    real = _real_types.get() or {}
    token = _real_types.set(
        real if pokemon in real else {**real, pokemon: pokemon.types}
    )
    try:
        with shown_as(pokemon, types=[*pokemon.types, *_WEATHER_PROOF_TYPES]):
            yield
    finally:
        _real_types.reset(token)


def _delayed(original):
    """``calculate_futuresight_damage``, with the real types back in place."""
    def calculate_futuresight_damage(state, *args):
        with ExitStack() as stack:
            for pokemon, types in (_real_types.get() or {}).items():
                stack.enter_context(shown_as(pokemon, types=types))
            return original(state, *args)

    return calculate_futuresight_damage


def _residual_view(mutator):
    """``suppression.show_engine`` for an end of turn, extended by this module's rules.

    The engine has no check for a binding move or Salt Cure: it reads the
    volatile status. And it decides weather damage by type. The suppression
    mask itself is re-decided after every phase the engine works through —
    ``_end_of_turn`` hands it a mutator that calls ``remask`` — because weather
    chip can faint the Neutralizing Gas holder before burn resolves, and the
    other battler's Magic Guard must then keep the burn out after all.

    Returns the contexts to enter and the callback that re-decides the mask.
    """
    state = mutator.state
    first = state.user.active
    second = state.opponent.active
    stack = ExitStack()
    for pokemon, foe in ((first, second), (second, first)):
        if pokemon.hp <= 0:
            continue
        if guards_indirect(pokemon, foe):
            stack.enter_context(without_volatiles(pokemon, _UNCHECKED_VOLATILES))
        if safe_from_weather(pokemon, foe):
            stack.enter_context(weather_proof(pokemon))
    remask = stack.enter_context(refreshing(first, second, items=True))
    return stack, remask


def _end_of_turn(original):
    def get_end_of_turn_instructions(
        mutator, instruction, bot_move, opponent_move, bot_moves_first
    ):
        # What each Pokémon is left with this turn decides what can hurt it.
        mutator.apply(instruction.instructions)
        try:
            view, remask = _residual_view(mutator)
        finally:
            mutator.reverse(instruction.instructions)
        with view:
            return original(
                SteppedMutator(mutator, remask),
                instruction,
                bot_move,
                opponent_move,
                bot_moves_first,
            )

    return get_end_of_turn_instructions


def _no_recoil(
    attacking_move, defending_move, attacking_pokemon, defending_pokemon, first_move, weather
):
    """Magic Guard: the user takes no recoil or crash damage from its own move.

    The same place the engine's Rock Head handler removes it.
    """
    if constants.RECOIL in attacking_move or constants.CRASH in attacking_move:
        attacking_move = {
            key: value
            for key, value in attacking_move.items()
            if key not in (constants.RECOIL, constants.CRASH)
        }
    return attacking_move


def _life_orb_without_cost(original):
    def lifeorb(attacking_move, attacking_pokemon, defending_pokemon):
        attacking_move = original(attacking_move, attacking_pokemon, defending_pokemon)
        if constants.HEAL in attacking_move and guards_indirect(
            attacking_pokemon, defending_pokemon
        ):
            attacking_move = {
                key: value
                for key, value in attacking_move.items()
                if key not in (constants.HEAL, constants.HEAL_TARGET)
            }
        return attacking_move

    return lifeorb


def _damage(original):
    def get_instructions_from_damage(
        mutator, defender, damage, accuracy, attacking_move, instruction
    ):
        start = strike_start(instruction)
        results = original(mutator, defender, damage, accuracy, attacking_move, instruction)
        if start is not None and attacking_move.get(constants.DRAIN):
            attacker = _OPPOSITE[defender]
            striker = _ACTIVE(mutator.state, attacker).active
            holder = _ACTIVE(mutator.state, defender).active
            if guards_indirect(striker, holder):
                # Liquid Ooze turns the drain into a loss (``liquidooze`` flips its sign).
                for outcome in results:
                    outcome.instructions[start:] = [
                        step
                        for step in outcome.instructions[start:]
                        if not (
                            step[:2] == (constants.MUTATOR_HEAL, attacker)
                            and step[2] < 0
                        )
                    ]
        return results

    return get_instructions_from_damage


def install():
    modify_attack_being_used.ability_lookup[MAGIC_GUARD] = _no_recoil
    layer(items_being_used, LIFE_ORB, "residual.life_orb", _life_orb_without_cost)
    layer(instruction_generator, "get_instructions_from_damage", "residual", _damage)
    layer(instruction_generator, "get_end_of_turn_instructions", "residual", _end_of_turn)
    layer(
        damage_calculator,
        "calculate_futuresight_damage",
        "residual.futuresight",
        _delayed,
    )
