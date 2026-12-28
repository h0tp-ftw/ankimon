"""What the weather does besides damage: Air Lock, Cloud Nine and the primal weathers.

While Air Lock or Cloud Nine is out, the weather does nothing.

The weather stays set, and moves and abilities still set it; only its effects
are switched off. The engine tests for these abilities in two handlers and
reads the weather straight from the state everywhere else.
``suppression.effective_weather`` is the one check: ``suppression.install``
covers what resolves a move and ``residual`` the end of a turn, which leaves
Aurora Veil.

Primordial Sea is rain and Desolate Land is sun, for everything that looks at either.
The engine knows that for damage and at the end of a turn, but not for a move that the
weather changes (Thunder, Solar Beam, Synthesis, Growth, Weather Ball) nor for the
Speed of Swift Swim and Chlorophyll.
"""

from ...poke_engine import constants, find_state_instructions, instruction_generator
from .layering import layer
from .suppression import EngineView, SteppedMutator, effective_weather, shown_as

_PLAIN = {constants.HEAVY_RAIN: constants.RAIN, constants.DESOLATE_LAND: constants.SUN}


def _side_conditions(original):
    # Aurora Veil needs hail or snow, which this same turn may have started.
    def get_instructions_from_side_conditions(
        mutator, attacker_string, side_string, condition, instruction
    ):
        if condition != constants.AURORA_VEIL:
            return original(
                mutator, attacker_string, side_string, condition, instruction
            )
        state = mutator.state

        def seen():
            weather = effective_weather(
                state.user.active, state.opponent.active, state.weather
            )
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


def _move(original):
    def modify_attack_being_used(
        side, move, other_move, user, target, first, weather, terrain
    ):
        weather = _PLAIN.get(weather, weather)
        return original(side, move, other_move, user, target, first, weather, terrain)

    return modify_attack_being_used


def _speed(original):
    def get_effective_speed(state, side):
        with shown_as(state, weather=_PLAIN.get(state.weather, state.weather)):
            return original(state, side)

    return get_effective_speed


def install():
    layer(find_state_instructions, "modify_attack_being_used", "weather.primal", _move)
    layer(find_state_instructions, "get_effective_speed", "weather.primal", _speed)
    layer(
        instruction_generator,
        "get_instructions_from_side_conditions",
        "weather",
        _side_conditions,
    )
