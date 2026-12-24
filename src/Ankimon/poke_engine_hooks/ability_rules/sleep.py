"""Moves that ask whether a Pokémon is asleep.

Comatose, and a Shields Down holder whose shields are up, cannot be put to
sleep, which the engine knows. Comatose is asleep for everything else, so
Dream Eater works on its holder, and Hex, Infernal Parade and Wake-Up Slap are twice
as strong.
Rest asks the question the other way round: it fails for a Pokémon that cannot
be put to sleep. A held Flame Orb or Toxic Orb does nothing to either of them;
the engine asks only for the holder's type.

The engine has no rule for Infernal Parade, nor for Wake-Up Slap, which also wakes
whom it hits.
"""

from ...poke_engine import constants, find_state_instructions
from ...poke_engine.special_effects.items import end_of_turn
from ...poke_engine.special_effects.moves import after_move, modify_move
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


def _doubled_against(condition):
    """A move that is twice as strong against a target ``condition`` holds for."""

    def modify(side, move, other_move, attacker, defender, first, weather, terrain):
        if condition(defender, attacker):
            move = {**move, constants.BASE_POWER: move[constants.BASE_POWER] * 2}
        return move

    return modify


def _has_status(target, attacker):
    return target.status is not None or asleep(target, attacker)


def _wakes(state, attacker, defender, attacking_side, defending_side, move_hit, hit_sub):
    """Wake-Up Slap wakes a sleeper. Comatose is no status that could end."""
    if move_hit and not hit_sub and defending_side.active.status == constants.SLEEP:
        return [(constants.MUTATOR_REMOVE_STATUS, defender, constants.SLEEP)]
    return None


def _orb(original):
    def status_orb(state, side, holder, other_side, opponent):
        if effective_ability(holder, opponent) == COMATOSE or in_meteor_form(holder):
            return None
        return original(state, side, holder, other_side, opponent)

    return status_orb


def install():
    layer(find_state_instructions, "update_attacking_move", "sleep", _move)
    modify_move.move_lookup.update(
        hex=_doubled_against(_has_status),
        infernalparade=_doubled_against(_has_status),
        wakeupslap=_doubled_against(asleep),
    )
    # after_move dispatches through the module's globals().
    after_move.wakeupslap = _wakes
    for orb in ("flameorb", "toxicorb"):
        layer(end_of_turn, orb, "sleep.orb", _orb)
