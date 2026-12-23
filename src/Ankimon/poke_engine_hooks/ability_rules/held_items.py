"""Held items, and the abilities that change what they do.

Klutz switches its holder's held item off. The engine tests for it in one
place of its own and reads the item straight off the Pokémon everywhere else:
in its four item dispatchers, and where a function looks an item up itself
(Protective Pads, Blunder Policy, Population Bomb's Wide Lens).
``suppression.effective_item`` is the one check; those readers are shown a
switched-off item as absent. The item is still held either way, which is what
Knock Off, Trick and Acrobatics ask.
"""

from contextlib import nullcontext

from ...poke_engine import constants, find_state_instructions, instruction_generator
from ...poke_engine.special_effects.moves import modify_move
from .layering import layer, layer_lookup, strike_start
from .suppression import effective_ability, effective_item, shown_as

BLUNDER_POLICY = "blunderpolicy"
SIMPLE = "simple"

_OPPOSITE = instruction_generator.opposite_side
_ACTIVE = instruction_generator.get_side_from_state


def itemless(pokemon, foe):
    """Show the engine ``pokemon`` with no item in hand while Klutz switches it off."""
    if pokemon is None or not pokemon.item or effective_item(pokemon, foe) is not None:
        return nullcontext()
    return shown_as(pokemon, item=None)


def _dispatches_nothing(holder_at, foe_at):
    """Wrap an item dispatcher so that it is handed no item for a Klutz holder."""

    def wrap(original):
        def dispatch(item_name, *args):
            if item_name and effective_item(args[holder_at], args[foe_at]) is None:
                item_name = None
            return original(item_name, *args)

        return dispatch

    return wrap


def _doubles_blunder_policy(mutator, outcomes, acting, first_added, attacker, striker, holder):
    """Simple doubles the Speed Blunder Policy raises on a miss.

    The engine writes that stage change itself instead of resolving it as one,
    so its stage cap does not apply: keep the doubled raise within the stages
    the striker had left before it activated.
    """
    if (
        effective_item(striker, holder) != BLUNDER_POLICY
        or effective_ability(striker, holder) != SIMPLE
    ):
        return
    mutator.apply(acting.instructions)
    try:
        room = constants.MAX_BOOSTS - striker.get_boost_from_boost_string(constants.SPEED)
    finally:
        mutator.reverse(acting.instructions)
    raised = (constants.MUTATOR_BOOST, attacker, constants.SPEED, 2)
    doubled = (constants.MUTATOR_BOOST, attacker, constants.SPEED, min(4, room))
    for outcome in outcomes:
        if outcome is not acting:
            outcome.instructions[first_added:] = [
                doubled if step == raised else step for step in outcome.instructions[first_added:]
            ]


def _strike(original):
    def get_instructions_from_damage(
        mutator, defender, damage, accuracy, attacking_move, instruction
    ):
        start = strike_start(instruction)
        attacker = _OPPOSITE[defender]
        striker, holder = _battlers(mutator, defender) if start is not None else (None, None)
        with itemless(striker, holder):
            results = original(
                mutator, defender, damage, accuracy, attacking_move, instruction
            )
        if start is not None:
            _doubles_blunder_policy(
                mutator, results, instruction, start, attacker, striker, holder
            )
        return results

    return get_instructions_from_damage


def _status(original):
    def get_instructions_from_status_effects(
        mutator, defender, status, accuracy, instruction
    ):
        start = strike_start(instruction)
        attacker = _OPPOSITE[defender]
        striker, holder = _battlers(mutator, defender) if start is not None else (None, None)
        with itemless(striker, holder):
            results = original(mutator, defender, status, accuracy, instruction)
        if start is not None:
            _doubles_blunder_policy(
                mutator, results, instruction, start, attacker, striker, holder
            )
        return results

    return get_instructions_from_status_effects


def _battlers(mutator, defender):
    """The Pokémon using the move and the one it is aimed at."""
    return (
        _ACTIVE(mutator.state, _OPPOSITE[defender]).active,
        _ACTIVE(mutator.state, defender).active,
    )


def _after_move(original):
    def get_instructions_from_defenders_ability_after_move(
        mutator, move, ability_name, attacking_pokemon, attacker_string, instruction
    ):
        defending = _ACTIVE(mutator.state, _OPPOSITE[attacker_string]).active
        with itemless(attacking_pokemon, defending):
            return original(
                mutator, move, ability_name, attacking_pokemon, attacker_string, instruction
            )

    return get_instructions_from_defenders_ability_after_move


def _population_bomb(original):
    def populationbomb(
        attacking_side,
        attacking_move,
        defending_move,
        attacking_pokemon,
        defending_pokemon,
        first_move,
        weather,
        terrain,
    ):
        with itemless(attacking_pokemon, defending_pokemon):
            return original(
                attacking_side,
                attacking_move,
                defending_move,
                attacking_pokemon,
                defending_pokemon,
                first_move,
                weather,
                terrain,
            )

    return populationbomb


def install():
    layer(
        find_state_instructions,
        "item_modify_attack_being_used",
        "held_items",
        _dispatches_nothing(holder_at=1, foe_at=2),
    )
    layer(
        find_state_instructions,
        "item_modify_attack_against",
        "held_items",
        _dispatches_nothing(holder_at=2, foe_at=1),
    )
    for dispatcher in ("item_on_switch_in", "item_end_of_turn"):
        layer(instruction_generator, dispatcher, "held_items", _dispatches_nothing(2, 4))
    layer(instruction_generator, "get_instructions_from_damage", "held_items", _strike)
    layer(instruction_generator, "get_instructions_from_status_effects", "held_items", _status)
    layer(
        instruction_generator,
        "get_instructions_from_defenders_ability_after_move",
        "held_items",
        _after_move,
    )
    layer_lookup(modify_move.move_lookup, "populationbomb", "held_items", _population_bomb)
