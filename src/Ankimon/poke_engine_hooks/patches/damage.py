"""
Patch battle damage resolution and the Ankimon damage wrapper.
This module handles OHKO moves, Endure, review-scaled damage, extra hits, and on-hit effects.
"""

import math
import copy


from ...poke_engine import constants, instruction_generator
from ...poke_engine.objects import StateMutator
from .items import _effective_boost, _on_hit_item_triggers
from ..ankimon_mechanics import (
    ME_FIRST,
    _ME_FIRST_BOOST_KEY,
    _NIHIL_TARGET,
    _ON_HIT_BOOSTS_KEY,
    _ON_HIT_ITEM_KEY,
    _me_first_boosted,
    review_scaled_damage,
    substitute_absorbs_hit,
)
from ..move_tracking import (
    _MOVE_MARKERS,
    _defender_guard,
    _is_tracked_move,
    _mark_move_outcomes,
    _mark_unfrozen,
    _tracks_move_outcomes,
)
from .abilities import PARENTAL_BOND, after_hit, parental_bond_second_hit
from . import abilities as battle_abilities


# --- F37: review-based damage multiplier, applied at the poke-engine level ---
# poke_engine.find_state_instructions calls
# ``instruction_generator.get_instructions_from_damage`` via module attribute, so
# wrapping that attribute scales opponent-directed damage by the reviewer
# multiplier during instruction generation (and flags it so the post-hoc pass in
# ``simulate_battle_with_poke_engine`` does not double-apply).
#
# The same wrapper also fans out the on-hit held-item boosts described above. They
# belong in this one wrapper rather than a second layer over it: a wrapper wrapping
# the wrapper would delegate to a function that already scales damage, and the next
# import would have no way to tell the two layers apart.
#
# Installation is versioned rather than merely guarded (reload-safe singletons). A
# bare "already wrapped?" guard is only correct while the wrapper never gains a
# feature: an in-process reload on top of an older generation would find the flag
# set, skip the definition, and leave that older wrapper running -- which is exactly
# how a Cell Battery holder would sit through a whole session doing nothing after an
# update, since the item registration below would still stash a payload that the
# older wrapper does not know how to read.
# Version 6 applies Endure to every direct strike after review scaling.
# Version 7 marks the branches in which the player's tracked move connects.
# Version 8 marks them for the opponent's tracked move too.
# Version 9 marks a miss, a hit into Protect and a hit on a Substitute.
# Version 10 lands Parental Bond's second hit and the on-hit/knockout ability
# reactions in battle_abilities (Water Compaction, Innards Out, ...).
# Version 11 applies Me First's boost to the attack it copied.
_DAMAGE_WRAPPER_VERSION = 11


def _damage_wrapper_version(fn):
    """Which generation of the Ankimon damage wrapper ``fn`` is; 0 for none."""
    version = getattr(fn, "_ankimon_damage_wrapper_version", None)
    if version is not None:
        return version
    # Version 1 predates the version attribute and marked itself with a boolean.
    return 1 if getattr(fn, "_ankimon_review_wrapped", False) else 0


def _pristine_damage_fn(fn, version):
    """The untouched engine function underneath ``fn``, or None if unrecoverable.

    Replacing an older wrapper means calling what IT was calling; delegating to the
    old wrapper itself would scale review damage twice.
    """
    if version == 0:
        return fn
    original = getattr(fn, "_ankimon_wrapped_function", None)
    if original is None:
        # Version 1 kept the original in a module global instead of an attribute --
        # this very dict on an in-place reload, and the superseded module's dict
        # when the add-on is reloaded into a fresh module object.
        original = getattr(fn, "__globals__", {}).get(
            "_original_get_instructions_from_damage"
        )
    if original is None or _damage_wrapper_version(original):
        return None
    return original


_installed_damage_fn = instruction_generator.get_instructions_from_damage
_installed_damage_wrapper_version = _damage_wrapper_version(_installed_damage_fn)
_original_get_instructions_from_damage = _pristine_damage_fn(
    _installed_damage_fn, _installed_damage_wrapper_version
)

if (
    _original_get_instructions_from_damage is not None
    and _installed_damage_wrapper_version < _DAMAGE_WRAPPER_VERSION
):

    def _wrapped_get_instructions_from_damage(
        mutator, defender, damage, accuracy, attacking_move, instruction
    ):
        # Everything this call appends starts here. The instruction set arrives
        # carrying the whole turn so far, and an on-hit item must only read the
        # blow it is reacting to. Read before delegating, and only for a move that
        # actually carries a payload -- callers that do not (the F37 unit tests
        # among them) hand this wrapper an opaque instruction stand-in.
        on_hit_boosts = attacking_move.get(_ON_HIT_BOOSTS_KEY)
        turn_so_far = getattr(instruction, "instructions", None)
        real_instruction = isinstance(turn_so_far, list)
        first_added = len(turn_so_far) if real_instruction else 0
        nihil_target = attacking_move.get(_NIHIL_TARGET)
        if nihil_target is not None and not isinstance(accuracy, bool):
            # The engine divides by the target's evasion after applying this
            # branch's instructions. Cancel just that factor, preserving the
            # attacker's accuracy stages, Protect and No Guard.
            accuracy *= instruction_generator.accuracy_multiplier_lookup[
                nihil_target.evasion_boost
            ]
        # Before review scaling, which multiplies the boosted hit like any other.
        damage = _me_first_boosted(damage, attacking_move)
        if (
            defender == constants.OPPONENT
            and hasattr(mutator, "review_based_damage_multiplier")
            and damage is not None
        ):
            damage = review_scaled_damage(
                damage, attacking_move, mutator.review_based_damage_multiplier
            )
            # This strike has been handled, including fixed damage. Recoil
            # and residuals are still generated by their own engine paths.
            mutator.review_based_damage_multiplier_applied = True

        # A strike that reaches this call unfrozen has been used. The pre-move
        # hook normally marked it already; this covers an in-process reload
        # that kept an older pre-move hook, which is installed behind a plain
        # flag rather than a version like this wrapper.
        attacker = (
            constants.USER if defender == constants.OPPONENT else constants.OPPONENT
        )
        used_marker, hit_marker = _MOVE_MARKERS[attacker]
        tracked = _is_tracked_move(mutator, attacker, attacking_move)
        if (
            tracked
            and not instruction.frozen
            and used_marker not in instruction.instructions
        ):
            instruction.add_instruction(used_marker)

        # A damaging strike that was not already prevented. Immunities (damage 0)
        # are told apart from a protected OHKO move inside _mark_move_outcomes.
        marking_outcomes = (
            _tracks_move_outcomes(mutator)
            and not instruction.frozen
            and damage is not None
        )
        guard = marking_outcomes and _defender_guard(
            mutator, defender, attacking_move, instruction
        )

        resolve_damage = _original_get_instructions_from_damage
        if attacking_move.get("ohko") and damage and not instruction.frozen:
            resolve_damage = _ohko_damage_outcomes
        endure_limit = attacking_move.get("_ankimon_endure_damage")
        if endure_limit == 0 and damage and damage > 0 and not instruction.frozen:
            results = _resolve_endure_at_one_hp(
                resolve_damage, mutator, defender, accuracy, attacking_move, instruction
            )
        else:
            if endure_limit is not None and damage is not None:
                damage = min(damage, endure_limit)
            results = resolve_damage(
                mutator, defender, damage, accuracy, attacking_move, instruction
            )
        # Before the on-hit item fan-out below copies branches, while the hit
        # branch is still ``instruction`` itself.
        if marking_outcomes:
            _mark_move_outcomes(defender, accuracy, damage, instruction, guard, results)

        if real_instruction and damage:
            if attacking_move.get(battle_abilities.PARENTAL_BOND):

                def second_strike(strike_damage, branch, move):
                    strike_damage = _me_first_boosted(strike_damage, move)
                    if defender == constants.OPPONENT and hasattr(
                        mutator, "review_based_damage_multiplier"
                    ):
                        strike_damage = review_scaled_damage(
                            strike_damage, move, mutator.review_based_damage_multiplier
                        )
                    # Endure lasts the whole turn. Its cap on the move was taken
                    # before the first hit, so measure it again from what is left.
                    mutator.apply(branch.instructions)
                    try:
                        target = instruction_generator.get_side_from_state(
                            mutator.state, defender
                        ).active
                        striker = instruction_generator.get_side_from_state(
                            mutator.state, attacker
                        ).active
                        endures = (
                            constants.VOLATILE_ENDURE in target.volatile_status
                            and (not substitute_absorbs_hit(striker, target, move))
                        )
                        endure_limit = max(0, target.hp - 1)
                    finally:
                        mutator.reverse(branch.instructions)
                    if endures and endure_limit == 0:
                        return _resolve_endure_at_one_hp(
                            _original_get_instructions_from_damage,
                            mutator,
                            defender,
                            True,
                            move,
                            branch,
                        )
                    if endures:
                        strike_damage = min(strike_damage, endure_limit)
                    return _original_get_instructions_from_damage(
                        mutator, defender, strike_damage, True, move, branch
                    )

                results = battle_abilities.parental_bond_second_hit(
                    mutator,
                    defender,
                    attacking_move,
                    results,
                    first_added,
                    second_strike,
                )
            results = battle_abilities.after_hit(
                mutator, defender, attacking_move, results, first_added
            )

        # Reaching this call already establishes what an on-hit item needs: the move
        # survived every ability and item hook as a damaging move, so the Electric
        # absorbers (Volt Absorb / Lightning Rod / Motor Drive) are out. The engine
        # then freezes the instruction on a miss and on an immune hit (damage == 0),
        # and ``_on_hit_item_triggers`` covers the rest.
        if on_hit_boosts:
            spent_item = attacking_move.get(_ON_HIT_ITEM_KEY)
            boosted = []
            for instruction_set in results:
                if not _on_hit_item_triggers(
                    mutator, instruction_set, defender, on_hit_boosts, first_added
                ):
                    boosted.append(instruction_set)
                    continue
                for fired in instruction_generator.get_instructions_from_boosts(
                    mutator, defender, on_hit_boosts, True, instruction_set
                ):
                    if spent_item is not None:
                        fired.add_instruction(
                            (
                                constants.MUTATOR_CHANGE_ITEM,
                                defender,
                                None,
                                spent_item,
                            )
                        )
                    boosted.append(fired)
            results = boosted

        # The resolver freezes a miss (Protect included), an immune or 0-damage
        # strike and a strike on a fainted target; a move already prevented
        # (flinch, sleep, freeze, paralysis) arrives frozen and stays so.
        if tracked and damage is not None:
            _mark_unfrozen(results, hit_marker)
        return results

    _wrapped_get_instructions_from_damage._ankimon_review_wrapped = True
    _wrapped_get_instructions_from_damage._ankimon_damage_wrapper_version = (
        _DAMAGE_WRAPPER_VERSION
    )
    _wrapped_get_instructions_from_damage._ankimon_wrapped_function = (
        _original_get_instructions_from_damage
    )
    instruction_generator.get_instructions_from_damage = (
        _wrapped_get_instructions_from_damage
    )


def _ohko_damage_outcomes(mutator, defender, damage, accuracy, move, instruction):
    """Roll the level-based OHKO chance once. An OHKO miss cannot trigger Blunder Policy."""
    miss = None
    if accuracy is not True and accuracy < 100:
        miss = copy.copy(instruction)
        miss.frozen = True
        if not accuracy:
            return [miss]
        miss.update_percentage(1 - accuracy / 100)
        instruction.update_percentage(accuracy / 100)

    damage = max(damage, move.get("_ankimon_substitute_hp", 0))
    # The native hit handles Substitute, knockout boosts and subsequent effects.
    # It always subtracts 1 HP for full-health Sturdy, even after Mold Breaker
    # bypassed it. Hide that ability for this hit only and restore it on exit.
    holder = move.get("_ankimon_bypassed_sturdy")
    if holder is not None:
        holder.ability = None
    try:
        results = _original_get_instructions_from_damage(
            mutator,
            defender,
            damage,
            True,
            move,
            instruction,
        )
    finally:
        if holder is not None:
            holder.ability = "sturdy"
    if miss is not None:
        results.append(miss)
    return results

def _resolve_endure_at_one_hp(
    resolve_damage, mutator, defender, accuracy, move, instruction
):
    """Keep the engine's hit and miss branches when Endure prevents all HP loss."""
    # Native damage=0 means immunity: it suppresses both the accuracy roll and
    # on-hit effects. Resolve a 1-damage strike, with no damage to drain or
    # recoil from, then discard the direct damage and its possible Beast Boost.
    start = len(instruction.instructions)
    move = {**move, constants.DRAIN: None, constants.RECOIL: None}
    results = resolve_damage(mutator, defender, 1, accuracy, move, instruction)
    for outcome in results:
        if outcome.frozen:
            continue
        added = outcome.instructions[start:]
        if added and added[0][:2] == (constants.MUTATOR_DAMAGE, defender):
            end = start + 1
            if len(added) > 1 and added[1][0] == constants.MUTATOR_BOOST:
                end += 1
            del outcome.instructions[start:end]
    return results
