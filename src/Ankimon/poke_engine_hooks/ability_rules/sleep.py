"""Moves that ask whether a Pokémon is asleep.

Comatose, and a Shields Down holder whose shields are up, cannot be put to
sleep, which the engine knows. Comatose is asleep for everything else, so
Dream Eater works on its holder. Rest asks the question the other way round:
it fails for a Pokémon that cannot be put to sleep. A held Flame Orb or Toxic
Orb does nothing to either of them; the engine asks only for the holder's type.
"""

from ...poke_engine import constants, find_state_instructions
from ...poke_engine.special_effects.items import end_of_turn
from .layering import do_nothing, layer
from .shields_down import in_meteor_form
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
        return effective_ability(attacker, defender) == COMATOSE or in_meteor_form(attacker)
    return False


def _move(original):
    def update_attacking_move(
        side, attacker, defender, move, other_move, first, weather, terrain
    ):
        if _fails(move[constants.ID], attacker, defender):
            move = do_nothing(move)
        return original(side, attacker, defender, move, other_move, first, weather, terrain)

    return update_attacking_move


def _orb(original):
    def status_orb(state, side, holder, other_side, opponent):
        if effective_ability(holder, opponent) == COMATOSE or in_meteor_form(holder):
            return None
        return original(state, side, holder, other_side, opponent)

    return status_orb


def install():
    layer(find_state_instructions, "update_attacking_move", "sleep", _move)
    for orb in ("flameorb", "toxicorb"):
        layer(end_of_turn, orb, "sleep.orb", _orb)
