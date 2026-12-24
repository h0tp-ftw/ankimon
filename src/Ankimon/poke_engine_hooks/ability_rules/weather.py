"""Air Lock and Cloud Nine: while one of them is out, the weather does nothing.

The weather stays set, and moves and abilities still set it; only its effects
are switched off. The engine tests for these abilities in two handlers and
reads the weather straight from the state everywhere else.
``suppression.effective_weather`` is the one check: ``suppression.install``
covers what resolves a move and ``residual`` the end of a turn, which leaves
Aurora Veil.
"""

from ...poke_engine import constants, instruction_generator
from .layering import layer
from .suppression import EngineView, SteppedMutator, effective_weather


def _side_conditions(original):
    # Aurora Veil needs hail or snow, which this same turn may have started.
    def get_instructions_from_side_conditions(
        mutator, attacker_string, side_string, condition, instruction
    ):
        if condition != constants.AURORA_VEIL:
            return original(mutator, attacker_string, side_string, condition, instruction)
        state = mutator.state

        def seen():
            weather = effective_weather(state.user.active, state.opponent.active, state.weather)
            return [(state, {"weather": weather}, ())]

        with EngineView(seen) as view:
            return original(
                SteppedMutator(mutator, view),
                attacker_string,
                side_string,
                condition,
                instruction,
            )

    return get_instructions_from_side_conditions


def install():
    layer(
        instruction_generator,
        "get_instructions_from_side_conditions",
        "weather",
        _side_conditions,
    )
