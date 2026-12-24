"""Held items, and the abilities that change what they do.

Klutz switches its holder's held item off. The engine tests for it in one
place of its own and reads the item straight off the Pokémon everywhere else:
in its item dispatchers, and where a function looks an item up itself (Protective
Pads, Blunder Policy, Population Bomb's Wide Lens). ``suppression.effective_item``
is the one check; those readers are shown a switched-off item as absent. This
module covers the ones a move goes through, ``patches.items`` the item its holder
enters with, and ``residual`` the end of a turn. The item is still held either
way, which is what Knock Off, Trick and Acrobatics ask.
"""

from ...poke_engine import constants, find_state_instructions, instruction_generator
from ...poke_engine.special_effects.moves import modify_move
from .layering import layer, layer_lookup, strike_start
from .stat_stages import by_status_move_of
from .suppression import (
    KLUTZ,
    EngineView,
    SteppedMutator,
    effective_ability,
    effective_item,
    show_engine,
)

SIMPLE = "simple"

_OPPOSITE = instruction_generator.opposite_side
_ACTIVE = instruction_generator.get_side_from_state


def _without_item(resolve, mutator, striker, holder):
    """``resolve`` with a mutator, showing the engine no item in the striker's hand
    while Klutz switches it off, one it was handed earlier this turn included."""
    if striker.ability != KLUTZ:
        return resolve(mutator)

    def seen():
        off = effective_item(striker, holder) != striker.item
        return [(striker, {"item": None}, ())] if off else []

    with EngineView(seen) as view:
        return resolve(SteppedMutator(mutator, view))


def _dispatches_nothing(holder_at, foe_at):
    """Wrap an item dispatcher so that it is handed no item for a Klutz holder."""

    def wrap(original):
        def dispatch(item_name, *args):
            if item_name and effective_item(args[holder_at], args[foe_at]) is None:
                item_name = None
            return original(item_name, *args)

        return dispatch

    return wrap


def _fit_blunder_policy(
    mutator, outcomes, acting, first_added, attacker, striker, holder, *, rolled_to_hit
):
    """Give the Speed Blunder Policy raises on a miss the stages it should have.

    The engine writes that stage change itself instead of resolving it as one:
    Simple does not double it, and nothing stops it at the highest stage, past
    which the engine cannot work out a Speed. The engine also writes it where the
    move did hit and only its added status did not follow (not ``rolled_to_hit``).
    """
    raised = (constants.MUTATOR_BOOST, attacker, constants.SPEED, 2)
    missed = [
        outcome
        for outcome in outcomes
        if outcome is not acting and raised in outcome.instructions[first_added:]
    ]
    if not missed:
        return
    if not rolled_to_hit:
        for outcome in missed:
            del outcome.instructions[outcome.instructions.index(raised, first_added)]
        return
    # As the strike found the striker: what a hit does to it is no part of a miss.
    before = acting.instructions[:first_added]
    mutator.apply(before)
    try:
        stages = 4 if effective_ability(striker, holder) == SIMPLE else 2
        room = constants.MAX_BOOSTS - striker.get_boost_from_boost_string(constants.SPEED)
    finally:
        mutator.reverse(before)
    fitted = (constants.MUTATOR_BOOST, attacker, constants.SPEED, min(stages, room))
    for outcome in missed:
        outcome.instructions[first_added:] = [
            fitted if step == raised else step for step in outcome.instructions[first_added:]
        ]


def _strike(original):
    def get_instructions_from_damage(
        mutator, defender, damage, accuracy, attacking_move, instruction
    ):
        start = strike_start(instruction)
        if start is None:
            return original(mutator, defender, damage, accuracy, attacking_move, instruction)
        striker, holder = _battlers(mutator, defender)
        results = _without_item(
            lambda seen: original(
                seen, defender, damage, accuracy, attacking_move, instruction
            ),
            mutator,
            striker,
            holder,
        )
        _fit_blunder_policy(
            mutator,
            results,
            instruction,
            start,
            _OPPOSITE[defender],
            striker,
            holder,
            rolled_to_hit=True,
        )
        return results

    return get_instructions_from_damage


def _status(original):
    def get_instructions_from_status_effects(
        mutator, defender, status, accuracy, instruction
    ):
        start = strike_start(instruction)
        if start is None:
            return original(mutator, defender, status, accuracy, instruction)
        striker, holder = _battlers(mutator, defender)
        results = _without_item(
            lambda seen: original(seen, defender, status, accuracy, instruction),
            mutator,
            striker,
            holder,
        )
        _fit_blunder_policy(
            mutator,
            results,
            instruction,
            start,
            _OPPOSITE[defender],
            striker,
            holder,
            rolled_to_hit=by_status_move_of(_OPPOSITE[defender]),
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
        return _without_item(
            lambda seen: original(
                seen, move, ability_name, attacking_pokemon, attacker_string, instruction
            ),
            mutator,
            attacking_pokemon,
            defending,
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
        with show_engine(attacking_pokemon, defending_pokemon, attacking=False, items=True):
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
    layer(instruction_generator, "get_instructions_from_damage", "held_items", _strike)
    layer(instruction_generator, "get_instructions_from_status_effects", "held_items", _status)
    layer(
        instruction_generator,
        "get_instructions_from_defenders_ability_after_move",
        "held_items",
        _after_move,
    )
    layer_lookup(modify_move.move_lookup, "populationbomb", "held_items", _population_bomb)
