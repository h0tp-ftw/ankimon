"""Moves that ask whether a Pokémon is asleep.

Comatose, and a Shields Down holder whose shields are up, cannot be put to
sleep, which the engine knows. Comatose is asleep for everything else, so
Dream Eater works on its holder. Rest asks the question the other way round:
it fails for a Pokémon that cannot be put to sleep.
"""

from ...poke_engine import constants, find_state_instructions
from .layering import layer
from .shields_down import SHIELDS_DOWN, in_meteor_form
from .suppression import effective_ability

COMATOSE = "comatose"


def asleep(target, attacker):
    """Whether ``target`` counts as asleep to a move ``attacker`` uses."""
    return target.status == constants.SLEEP or (
        effective_ability(target, attacker, move_user=attacker) == COMATOSE
    )


def _fails(move_id, attacker, defender):
    if move_id == "dreameater":
        return not asleep(defender, attacker)
    if move_id == "rest":
        ability = effective_ability(attacker, defender)
        return ability == COMATOSE or (
            ability == SHIELDS_DOWN and in_meteor_form(attacker, defender)
        )
    return False


def _move(original):
    # A move that cannot work does nothing, as one Good as Gold stops does.
    def update_attacking_move(
        side, attacker, defender, move, other_move, first, weather, terrain
    ):
        if _fails(move[constants.ID], attacker, defender):
            move = find_state_instructions.lookup_move(constants.DO_NOTHING_MOVE)
        return original(side, attacker, defender, move, other_move, first, weather, terrain)

    return update_attacking_move


def install():
    layer(find_state_instructions, "update_attacking_move", "sleep", _move)
