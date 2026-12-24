"""How strong a move is for one ability.

The engine's handlers for Transistor, Reckless and Dry Skin stop short of what
the abilities do, and its damage formula reads Unaware on the defender against
the wrong stat: a special move still gets the attacker's stat stages.
"""

from ...poke_engine import constants
from ...poke_engine.special_effects.abilities import modify_attack_against
from ...poke_engine.special_effects.abilities import modify_attack_being_used
from ...poke_engine.special_effects.abilities.modify_attack_against import (
    waterabsorb,
)
from .layering import layer_damage
from .suppression import effective_ability, shown_as

UNAWARE = "unaware"
#: Moves whose user crashes on a miss, which the engine's move data does not say.
_CRASHES_TOO = frozenset({"supercellslam"})


def _times_power(attacking_move, factor):
    attacking_move = attacking_move.copy()
    attacking_move[constants.BASE_POWER] *= factor
    return attacking_move


def _transistor(
    attacking_move, defending_move, attacking_pokemon, defending_pokemon, first_move, weather
):
    """Transistor: Electric moves are 1.3 times as strong (the engine has its Gen 8 value)."""
    if attacking_move[constants.TYPE] == "electric":
        attacking_move = _times_power(attacking_move, 1.3)
    return attacking_move


def _reckless(
    attacking_move, defending_move, attacking_pokemon, defending_pokemon, first_move, weather
):
    """Reckless: moves that hurt their own user, by recoil or by crashing, are
    1.2 times as strong."""
    if (
        constants.RECOIL in attacking_move
        or constants.CRASH in attacking_move
        or attacking_move[constants.ID] in _CRASHES_TOO
    ):
        attacking_move = _times_power(attacking_move, 1.2)
    return attacking_move


def _dry_skin(attacking_move, attacking_pokemon, defending_pokemon):
    """Dry Skin: a Water move heals the holder as it does a Water Absorb holder, and
    Fire hurts it a quarter more."""
    attacking_move = waterabsorb(attacking_move, attacking_pokemon, defending_pokemon)
    if (
        attacking_move[constants.TYPE] == "fire"
        and attacking_move[constants.CATEGORY] in constants.DAMAGING_CATEGORIES
    ):
        attacking_move = _times_power(attacking_move, 1.25)
    return attacking_move


def _damage(original):
    def calculate(attacker, defender, move, conditions=None, calc_type="average"):
        # Zero stages make the engine's own Unaware branch land on the plain stat.
        # Photon Geyser and Moongeist Beam ignore the target's ability.
        if (
            defender.ability == UNAWARE
            and isinstance(move, dict)
            and move.get(constants.CATEGORY) == constants.SPECIAL
            and not move.get("ignoreAbility")
            and effective_ability(defender, attacker, move_user=attacker) == UNAWARE
        ):
            with shown_as(attacker, special_attack_boost=0):
                return original(attacker, defender, move, conditions, calc_type)
        return original(attacker, defender, move, conditions, calc_type)

    return calculate


def install():
    modify_attack_being_used.ability_lookup.update(
        transistor=_transistor, reckless=_reckless
    )
    modify_attack_against.ability_lookup["dryskin"] = _dry_skin
    layer_damage("power", _damage)
