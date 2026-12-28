"""Abilities that give a move another type: Pixilate and its like, and Normalize.

Each also makes the moves it changes 1.2 times as strong. The damage formula looks
at the type afterwards, so a holder of the new type gets its same-type bonus on top:
1.8 times in all.

The engine has four of them. They also change moves that take their type from
something else, such as Weather Ball. Dragonize and Normalize it doesn't have.

A move can become Electric this way, and the engine ends every Electric move aimed
at a Ground type. The games do so with attacks and Thunder Wave only: a Protect or
Growl that Galvanize changed still works there, as do Charge and Magnet Rise.

Super Fang and its like do a fixed amount of damage, unless the target is immune to
their type. The engine only ever asks whether the target is a Ghost type.
"""

from ...poke_engine import constants, instruction_generator
from ...poke_engine.damage_calculator import type_effectiveness_modifier
from ...poke_engine.special_effects.abilities import modify_attack_being_used
from .layering import do_nothing, layer, layer_damage
from .suppression import shown_as

NORMAL = "normal"
THUNDER_WAVE = "thunderwave"
#: A status move that the engine resolves as an attack.
PAIN_SPLIT = "painsplit"
#: The type each ability gives its holder's Normal moves.
_NEW_TYPES = {
    "aerilate": "flying",
    "dragonize": "dragon",
    "galvanize": "electric",
    "pixilate": "fairy",
    "refrigerate": "ice",
}
#: Moves that decide their own type, which none of these abilities changes.
_OWN_TYPE = frozenset(
    {
        "judgment",
        "multiattack",
        "naturalgift",
        "revelationdance",
        "struggle",
        "technoblast",
        "terrainpulse",
        "weatherball",
    }
)
#: Normalize also leaves Hidden Power alone. In the games that move always has another
#: type, so the other abilities never change it. In Ankimon it is a Normal move.
_NOT_NORMALIZED = _OWN_TYPE | {"hiddenpower"}
#: Moves whose damage depends on no type, but that an immunity stops.
_FIXED_DAMAGE = frozenset(
    {
        "endeavor",
        "finalgambit",
        "naturesmadness",
        "nightshade",
        "ruination",
        "seismictoss",
        "superfang",
    }
)
#: What the engine's type chart has for an immunity.
_IMMUNE = 1 / 8


def _with_type(attacking_move, new_type):
    return {
        **attacking_move,
        constants.TYPE: new_type,
        constants.BASE_POWER: attacking_move[constants.BASE_POWER] * 1.2,
    }


def _from_normal(new_type):
    """Pixilate, Aerilate, Refrigerate, Galvanize, Dragonize: for Normal moves."""

    def change(
        attacking_move,
        defending_move,
        attacking_pokemon,
        defending_pokemon,
        first_move,
        weather,
    ):
        if (
            attacking_move[constants.TYPE] != NORMAL
            or attacking_move[constants.ID] in _OWN_TYPE
        ):
            return attacking_move
        return _with_type(attacking_move, new_type)

    return change


def _normalize(
    attacking_move,
    defending_move,
    attacking_pokemon,
    defending_pokemon,
    first_move,
    weather,
):
    """Normalize: every move is a Normal move, those that already were included."""
    if attacking_move[constants.ID] in _NOT_NORMALIZED:
        return attacking_move
    attacking_move = _with_type(attacking_move, NORMAL)
    # The one status move that a type can be immune to. The engine's own check
    # for it only knows the Ground types that an Electric one leaves alone.
    if (
        attacking_move[constants.ID] == THUNDER_WAVE
        and "ghost" in defending_pokemon.types
    ):
        return do_nothing(attacking_move)
    return attacking_move


def _status_moves_reach_ground(original):
    def get_instructions_from_statuses_that_freeze_the_state(
        mutator, attacker, defender, move, opponent_move, instruction
    ):
        if (
            move[constants.TYPE] == "electric"
            and move[constants.ID] != THUNDER_WAVE
            and (
                move[constants.CATEGORY] == constants.STATUS
                or move[constants.ID] == PAIN_SPLIT
            )
        ):
            move = {**move, constants.TYPE: "typeless"}
        return original(mutator, attacker, defender, move, opponent_move, instruction)

    return get_instructions_from_statuses_that_freeze_the_state


def _fixed_damage(original):
    def calculate(attacker, defender, move, conditions=None, calc_type="average"):
        if not isinstance(move, dict) or move[constants.ID] not in _FIXED_DAMAGE:
            return original(attacker, defender, move, conditions, calc_type)
        if any(
            type_effectiveness_modifier(move[constants.TYPE], [held]) == _IMMUNE
            for held in defender.types
        ):
            return [0]
        with shown_as(defender, types=[]):
            return original(attacker, defender, move, conditions, calc_type)

    return calculate


def install():
    modify_attack_being_used.ability_lookup.update(
        {ability: _from_normal(new_type) for ability, new_type in _NEW_TYPES.items()},
        normalize=_normalize,
    )
    layer(
        instruction_generator,
        "get_instructions_from_statuses_that_freeze_the_state",
        "move_types.ground",
        _status_moves_reach_ground,
    )
    layer_damage("move_types.fixed", _fixed_damage)
