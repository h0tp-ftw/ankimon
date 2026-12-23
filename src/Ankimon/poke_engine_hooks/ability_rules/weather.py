"""Air Lock and Cloud Nine: while one of them is out, the weather does nothing.

The weather stays set, and moves and abilities still set it; only its effects
are switched off. The engine tests for these abilities in two handlers and
reads the weather straight from the state everywhere else. Readers that receive
the whole state get it with the weather cleared (``suppression.weatherless``);
the ones that receive the weather as an argument are covered in
``suppression.install``.
"""

from contextlib import contextmanager

from ...poke_engine import instruction_generator
from .layering import layer
from .suppression import SteppedMutator, effective_weather, weatherless


@contextmanager
def _as_at_end_of_turn(mutator, instruction):
    """The weather the engine may act on for the end of the turn this branch leaves.

    Applied first, and carried on the mutator the engine hands back: the branch
    itself can still start the weather (Sandstorm this turn), and the engine
    reads it only after its own apply of that branch — so the view is
    re-installed after every step the engine takes. The actual weather is put
    back when the call ends.
    """
    mutator.apply(instruction.instructions)
    try:
        state = mutator.state
        applied = state.weather
        seen = effective_weather(state.user.active, state.opponent.active, applied)
    finally:
        mutator.reverse(instruction.instructions)
    if seen == applied:
        yield mutator
        return

    real = state.weather

    def reinstall():
        state.weather = seen

    reinstall()
    try:
        yield SteppedMutator(mutator, reinstall)
    finally:
        state.weather = real


def _switch_in(original):
    def ability_on_switch_in(
        ability_name, state, attacking_side, attacking_pokemon, defending_side, defending_pokemon
    ):
        with weatherless(state):
            return original(
                ability_name,
                state,
                attacking_side,
                attacking_pokemon,
                defending_side,
                defending_pokemon,
            )

    return ability_on_switch_in


def _side_conditions(original):
    # Aurora Veil needs hail or snow.
    def get_instructions_from_side_conditions(
        mutator, attacker_string, side_string, condition, instruction
    ):
        with weatherless(mutator.state):
            return original(mutator, attacker_string, side_string, condition, instruction)

    return get_instructions_from_side_conditions


def _end_of_turn(original):
    def get_end_of_turn_instructions(
        mutator, instruction, bot_move, opponent_move, bot_moves_first
    ):
        with _as_at_end_of_turn(mutator, instruction) as stepped:
            return original(
                stepped, instruction, bot_move, opponent_move, bot_moves_first
            )

    return get_end_of_turn_instructions


def install():
    layer(instruction_generator, "ability_on_switch_in", "weather", _switch_in)
    layer(
        instruction_generator,
        "get_instructions_from_side_conditions",
        "weather",
        _side_conditions,
    )
    layer(instruction_generator, "get_end_of_turn_instructions", "weather", _end_of_turn)
