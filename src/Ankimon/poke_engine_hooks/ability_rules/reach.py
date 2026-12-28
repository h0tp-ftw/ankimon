"""Which moves reach the Pokémon they are aimed at.

The engine stops a status move, as Protect does, by taking its accuracy away. Only
stat stages and status conditions go by that, so Leech Seed, Taunt and Trick worked
all the same. A status move that is stopped does nothing here.

Two more things decide it. A Pokémon underground, in the air or vanished is out of
reach of most moves, which the engine knows in its damage formula alone: status moves
hit it, and so did moves of fixed damage. And a Silk Trap or an Obstruct keeps out
attacks only.

No Guard reaches a Pokémon wherever it is. The engine leaves out Phantom Force and
Shadow Force.

A Dark type is immune to status moves Prankster hurries along. The engine had its user
fail with its own Swords Dance or Spikes as well.
"""

import copy

from ...poke_engine import constants, damage_calculator, find_state_instructions
from ...poke_engine.special_effects.abilities import modify_attack_being_used
from .layering import do_nothing, layer, layer_damage, layer_lookup
from .suppression import aims_at_holder

_OBSTRUCT = "obstruct"
_VANISHED = frozenset({"phantomforce", "shadowforce"})


def _out_of_reach(move, user, target):
    """Whether ``target`` is where ``move`` cannot get to it, by the engine's own rules."""
    if "noguard" in (user.ability, target.ability) or (
        move[constants.ID] == "toxic" and "poison" in user.types
    ):
        return False
    # The same rules hold what Magnet Rise does to Ground moves, which is an immunity.
    move = {**move, constants.TYPE: "typeless"}
    return not damage_calculator.volatile_status_modifier(move, user, target)


def _no_guard(original):
    def volatile_status_modifier(attacking_move, attacker, defender):
        if "noguard" in (attacker.ability, defender.ability):
            vanished = _VANISHED.intersection(defender.volatile_status)
            if vanished:
                defender = copy.copy(defender)
                defender.volatile_status = set(defender.volatile_status) - vanished
        return original(attacking_move, attacker, defender)

    return volatile_status_modifier


def _shielded_from_attacks_only(target, target_move):
    # The engine knows an Obstruct as a Protect.
    return constants.SILK_TRAP in target.volatile_status or (
        constants.PROTECT in target.volatile_status
        and target_move.get(constants.ID) == _OBSTRUCT
    )


def _prankster(original):
    def prankster(attacking_move, *turn):
        if not aims_at_holder(attacking_move):
            return attacking_move
        return original(attacking_move, *turn)

    return prankster


def _move(original):
    def update_attacking_move(
        side, attacker, defender, move, other_move, first, weather, terrain
    ):
        if defender.hp <= 0 and constants.CRASH in move:
            # The battle ends before anyone could crash into a Pokémon that has fainted.
            move = {key: value for key, value in move.items() if key != constants.CRASH}
        aimed = move[constants.CATEGORY] == constants.STATUS and aims_at_holder(move)
        if aimed:
            if _out_of_reach(move, attacker, defender):
                return do_nothing(move)
            if _shielded_from_attacks_only(defender, other_move):
                flags = move[constants.FLAGS]
                move = {
                    **move,
                    constants.FLAGS: {
                        k: v for k, v in flags.items() if k != constants.PROTECT
                    },
                }
        resolved = original(
            side, attacker, defender, move, other_move, first, weather, terrain
        )
        if aimed and resolved[constants.ACCURACY] is False:
            return do_nothing(resolved)
        return resolved

    return update_attacking_move


def _damage(original):
    def calculate(attacker, defender, move, conditions=None, calc_type="average"):
        rolls = original(attacker, defender, move, conditions, calc_type)
        if (
            isinstance(move, dict)
            and move[constants.CATEGORY] in constants.DAMAGING_CATEGORIES
            and move[constants.ID] in damage_calculator.SPECIAL_LOGIC_MOVES
            and (rolls is None or _out_of_reach(move, attacker, defender))
        ):
            # Zero is a move that failed. None, as for Final Gambit into a Ghost type,
            # is one that does no damage and still costs its user what it costs.
            return [0]
        return rolls

    return calculate


def install():
    layer(find_state_instructions, "update_attacking_move", "reach", _move)
    layer_damage("reach", _damage)
    layer(damage_calculator, "volatile_status_modifier", "reach.no_guard", _no_guard)
    layer_lookup(
        modify_attack_being_used.ability_lookup, "prankster", "reach", _prankster
    )
