"""Air Lock and Cloud Nine: while one of them is out, the weather does nothing.

The weather stays set, and moves and abilities still set it; only its effects
are switched off. The engine tests for these abilities in two handlers and
reads the weather straight from the state everywhere else. Readers that receive
the whole state get it with the weather cleared (``suppression.weatherless``);
the ones that receive the weather as an argument are covered in
``suppression.install``, and the end of a turn in ``residual``.
"""

from ...poke_engine import instruction_generator
from .layering import layer
from .suppression import weatherless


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


def install():
    layer(instruction_generator, "ability_on_switch_in", "weather", _switch_in)
    layer(
        instruction_generator,
        "get_instructions_from_side_conditions",
        "weather",
        _side_conditions,
    )
