"""Damage that no attack deals, and the abilities that keep it out.

Magic Guard leaves its holder to be hurt by attacks only. The engine knows that
for weather, poison, burn and Leech Seed, and not for recoil, Life Orb, binding
moves, Salt Cure or Liquid Ooze. Overcoat and Minior in Meteor form are not
hurt by weather.

``guards_indirect`` is the one Magic Guard check. The engine's own checks read
the ability straight off the Pokémon, so they are shown a switched-off ability
as absent.
"""

from contextlib import ExitStack

from ...poke_engine import constants, instruction_generator
from ...poke_engine.special_effects.abilities import modify_attack_being_used
from ...poke_engine.special_effects.items import modify_attack_being_used as items_being_used
from .layering import layer, strike_start
from .shields_down import in_meteor_form
from .suppression import effective_ability, show_engine, shown_as, without_volatiles

MAGIC_GUARD = "magicguard"
OVERCOAT = "overcoat"
LIFE_ORB = "lifeorb"
#: Volatile statuses whose end-of-turn damage the engine adds without a check.
_UNCHECKED_VOLATILES = frozenset({"partiallytrapped", "saltcure"})
#: The types the engine's weather damage passes over: Ice in hail, Rock in sand.
_WEATHER_PROOF_TYPES = ("ice", "rock")

_OPPOSITE = instruction_generator.opposite_side
_ACTIVE = instruction_generator.get_side_from_state


def guards_indirect(pokemon, foe):
    """Whether ``pokemon``'s working ability keeps out damage that no attack dealt."""
    return effective_ability(pokemon, foe) == MAGIC_GUARD


def safe_from_weather(pokemon, foe):
    """Whether ``pokemon``'s working ability keeps out weather damage."""
    return effective_ability(pokemon, foe) == OVERCOAT or in_meteor_form(pokemon, foe)


def _residual_view(state):
    """``suppression.show_engine`` for an end of turn, extended by this module's rules.

    The engine has no check for a binding move or Salt Cure: it reads the
    volatile status. And it decides weather damage by type.
    """
    first = state.user.active
    second = state.opponent.active
    stack = ExitStack()
    for pokemon, foe in ((first, second), (second, first)):
        if pokemon.hp <= 0:
            continue
        if guards_indirect(pokemon, foe):
            stack.enter_context(without_volatiles(pokemon, _UNCHECKED_VOLATILES))
        if safe_from_weather(pokemon, foe):
            stack.enter_context(
                shown_as(pokemon, types=[*pokemon.types, *_WEATHER_PROOF_TYPES])
            )
    stack.enter_context(show_engine(first, second, attacking=False, items=True))
    return stack


def _end_of_turn(original):
    def get_end_of_turn_instructions(
        mutator, instruction, bot_move, opponent_move, bot_moves_first
    ):
        # What each Pokémon is left with this turn decides what can hurt it.
        mutator.apply(instruction.instructions)
        try:
            view = _residual_view(mutator.state)
        finally:
            mutator.reverse(instruction.instructions)
        with view:
            return original(mutator, instruction, bot_move, opponent_move, bot_moves_first)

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
