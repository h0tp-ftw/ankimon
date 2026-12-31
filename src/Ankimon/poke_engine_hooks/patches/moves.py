"""
Add and repair move behavior in the battle engine.
These patches cover special moves and move interactions that Ankimon needs.
"""

import copy
import math
import random
from functools import partial

from ...poke_engine import constants, instruction_generator
from ...poke_engine.helpers import normalize_name
from ...poke_engine.special_effects.moves import modify_move
from ..ankimon_mechanics import review_scaled_damage
from ...functions import ramping_moves
from ..move_tracking import (
    _ACTED,
    _MOVE_MARKERS,
    _NATURE_POWER_CALLED,
    _SLEEP_TALK_WOKE,
    _charging_turn,
    _is_tracked_move,
    _mark_unfrozen,
    _no_state_change,
    _tracks_move_outcomes,
)

ME_FIRST = "mefirst"
METRONOME = "metronome"
SLEEP_TALK = "sleeptalk"
NATURE_POWER = "naturepower"
CALLER_MOVES = frozenset({METRONOME, SLEEP_TALK, NATURE_POWER})
_ME_FIRST_BOOST_KEY = "_ankimon_mefirst_boost"
_ME_FIRST_BOOST = 1.5
_SLEEP_TALK_KEY = "_ankimon_sleep_talk"
_NIHIL_TARGET = "_ankimon_nihil_target"
_NATURE_POWER_TERRAIN_MOVES = {
    constants.ELECTRIC_TERRAIN: "thunderbolt",
    constants.GRASSY_TERRAIN: "energyball",
    constants.MISTY_TERRAIN: "moonblast",
    constants.PSYCHIC_TERRAIN: "psychic",
}
_NATURE_POWER_DEFAULT_MOVE = "triattack"


def _me_first_boosted(damage, move):
    """Apply Me First's boost after the copied move's damage roll is known."""
    boost = move.get(_ME_FIRST_BOOST_KEY)
    if boost and damage and damage > 0:
        return max(1, math.floor(damage * boost))
    return damage


def _prepare_damage(damage, accuracy, move):
    """Apply move-specific changes to a resolved strike's damage and accuracy."""
    nihil_target = move.get(_NIHIL_TARGET)
    if nihil_target is not None and not isinstance(accuracy, bool):
        accuracy *= instruction_generator.accuracy_multiplier_lookup[
            nihil_target.evasion_boost
        ]
    return _me_first_boosted(damage, move), accuracy


def _scale_review_damage(damage, move, multiplier):
    """Keep OHKO moves exempt while using Ankimon's shared review-damage rule."""
    if move.get("ohko"):
        return damage
    return review_scaled_damage(damage, multiplier)


def _resolve_move_damage(
    original, mutator, defender, damage, accuracy, move, instruction
):
    """Resolve OHKO and Endure branches before falling back to engine damage."""
    resolve_damage = original
    if move.get("ohko") and damage and not instruction.frozen:
        resolve_damage = partial(_ohko_damage_outcomes, original)
    endure_limit = move.get("_ankimon_endure_damage")
    if endure_limit == 0 and damage and damage > 0 and not instruction.frozen:
        return _resolve_endure_at_one_hp(
            resolve_damage, mutator, defender, accuracy, move, instruction
        )
    if endure_limit is not None and damage is not None:
        damage = min(damage, endure_limit)
    return resolve_damage(mutator, defender, damage, accuracy, move, instruction)


def _resolve_followup_damage(
    original, mutator, defender, damage, move, instruction
):
    """Resolve a follow-up strike without bypassing Endure or Substitute."""
    attacker = instruction_generator.opposite_side[defender]
    mutator.apply(instruction.instructions)
    try:
        target = instruction_generator.get_side_from_state(
            mutator.state, defender
        ).active
        striker = instruction_generator.get_side_from_state(
            mutator.state, attacker
        ).active
        endures = (
            constants.VOLATILE_ENDURE in target.volatile_status
            and not substitute_absorbs_hit(striker, target, move)
        )
        endure_limit = max(0, target.hp - 1)
    finally:
        mutator.reverse(instruction.instructions)
    if endures and endure_limit == 0:
        return _resolve_endure_at_one_hp(
            original, mutator, defender, True, move, instruction
        )
    if endures:
        damage = min(damage, endure_limit)
    return original(mutator, defender, damage, True, move, instruction)


def _ohko_damage_outcomes(original, mutator, defender, damage, accuracy, move, instruction):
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
    results = original(mutator, defender, damage, True, move, instruction)
    if miss is not None:
        results.append(miss)
    return results


def _resolve_endure_at_one_hp(
    resolve_damage, mutator, defender, accuracy, move, instruction
):
    """Keep the engine's hit and miss branches when Endure prevents all HP loss.

    The hit takes 1 HP from a target shown with one more than it has. So it
    leaves the target standing, for everything that reacts to a hit, and what it
    took is dropped again.
    """
    from ..ability_rules.suppression import shown_as

    start = len(instruction.instructions)
    move = {**move, constants.DRAIN: None, constants.RECOIL: None}
    target = instruction_generator.get_side_from_state(mutator.state, defender).active
    with shown_as(target, hp=target.hp + 1):
        results = resolve_damage(mutator, defender, 1, accuracy, move, instruction)
    for outcome in results:
        added = outcome.instructions[start : start + 1]
        if added and added[0][:2] == (constants.MUTATOR_DAMAGE, defender):
            del outcome.instructions[start]
    return results


def substitute_absorbs_hit(attacker, defender, move):
    """Whether Substitute absorbs this direct hit."""
    return (
        constants.SUBSTITUTE in defender.volatile_status
        and constants.SOUND not in move.get(constants.FLAGS, {})
        and attacker.ability != "infiltrator"
    )


def move_hit_probability(move, attacker, defender):
    """Chance for a resolved damaging move to hit, using the engine's stages."""
    accuracy = move.get(constants.ACCURACY, True)
    if accuracy is False:
        return 0.0
    if accuracy is True or "glaiverush" in defender.volatile_status:
        return 1.0
    try:
        accuracy = min(100.0, float(accuracy))
    except (ValueError, TypeError):
        return 1.0
    if move.get("ohko"):
        return max(0.0, accuracy) / 100.0
    stages = instruction_generator.accuracy_multiplier_lookup
    accuracy *= stages[attacker.accuracy_boost]
    if move.get(constants.ID) != "nihillight":
        accuracy /= stages[defender.evasion_boost]
    return max(0.0, min(100.0, accuracy)) / 100.0


def _reversal_power(
    side, move, other_move, attacker, defender, first, weather, terrain
):
    hp_band = 48 * attacker.hp // attacker.maxhp
    for threshold, power in ((2, 200), (5, 150), (10, 100), (17, 80), (33, 40)):
        if hp_band < threshold:
            return {**move, constants.BASE_POWER: power}
    return {**move, constants.BASE_POWER: 20}


def review_blocks_ohko(grade):
    """OHKO moves fail on review grades where the player should take a risk."""
    return grade in ("again", "hard")


def _fissure_target(attacker, defender):
    """Apply grounding to the target seen by Fissure's type and ability checks."""
    volatile = defender.volatile_status
    from ..ability_rules.suppression import effective_ability

    grounded = bool(volatile.intersection(("smackdown", "ingrain"))) or (
        defender.item == "ironball"
        and effective_ability(defender, attacker, move_user=attacker) != "klutz"
    )
    if not grounded and not (
        constants.ROOST in volatile and "flying" in defender.types
    ):
        return defender
    target = copy.copy(defender)
    target.types = [t for t in defender.types if t != "flying"]
    if grounded:
        target.volatile_status = volatile.difference(("magnetrise", "telekinesis"))
        if target.ability in ("levitate", "eelevate"):
            target.ability = None
        if target.item == "airballoon":
            target.item = None
    return target


def _me_first_can_copy(move):
    """Check the engine flag and the move exclusions missing from its data."""
    return (
        move.get(constants.CATEGORY) in constants.DAMAGING_CATEGORIES
        and "failmefirst" not in move.get(constants.FLAGS, {})
        and move.get(constants.ID) != "chatter"
        and not move.get("isZ")
    )


def sample_me_first_copy_source(enemy_pokemon, user_move):
    """Choose a copyable move when the opponent's action was suppressed."""
    if normalize_name(str(user_move or "")) != ME_FIRST:
        return None
    from ...poke_engine.find_state_instructions import lookup_move

    candidates = []
    for attack in getattr(enemy_pokemon, "attacks", None) or []:
        try:
            move = lookup_move(normalize_name(attack))
        except KeyError:
            continue
        if _me_first_can_copy(move):
            candidates.append(attack)
    return random.choice(candidates) if candidates else None


def _resolve_me_first_move(state, user_move, opponent_move, copy_source=None):
    """Return Me First's copied attack, or None when the move fails."""
    if user_move != ME_FIRST:
        return None
    from ...poke_engine.damage_calculator import SPECIAL_LOGIC_MOVES
    from ...poke_engine.find_state_instructions import (
        cannot_use_move,
        get_effective_priority,
        lookup_move,
        user_moves_first,
    )

    try:
        me_first = lookup_move(ME_FIRST)
        target_move = lookup_move(opponent_move)
        if copy_source and opponent_move == constants.DO_NOTHING_MOVE:
            target_move = lookup_move(normalize_name(copy_source))
    except KeyError:
        return None
    user = state.user.active
    if (
        not _me_first_can_copy(target_move)
        or cannot_use_move(user, me_first)
        or (user.ability == "prankster" and "dark" in state.opponent.active.types)
        or not user_moves_first(state, me_first, target_move)
    ):
        return None

    copied = dict(target_move)
    copied[constants.PRIORITY] = get_effective_priority(
        state.user, me_first, state.field
    )
    if copied[constants.ID] not in SPECIAL_LOGIC_MOVES and not copied.get("ohko"):
        copied[_ME_FIRST_BOOST_KEY] = _ME_FIRST_BOOST
    return copied


def _metronome_can_call(move_id, move):
    """Whether Metronome is allowed to call ``move_id`` (uses Showdown's flag)."""
    return (
        move_id != METRONOME
        and bool(move.get(constants.FLAGS, {}).get("metronome"))
        and not move.get("isZ")
    )


def _metronome_candidates():
    """Sorted list of move ids Metronome can call (deterministic under seeded RNG)."""
    from ...poke_engine.data import all_move_json

    return sorted(
        move_id
        for move_id, move in all_move_json.items()
        if _metronome_can_call(move_id, move)
    )


def _sleep_talk_can_call(move_id, move):
    """Whether Sleep Talk is allowed to call ``move_id``."""
    return (
        move_id != SLEEP_TALK
        and "nosleeptalk" not in move.get(constants.FLAGS, {})
        and not move.get("isZ")
    )


def _resolve_nature_power_move_id(terrain):
    """Map the active terrain to the move Nature Power calls."""
    return _NATURE_POWER_TERRAIN_MOVES.get(terrain, _NATURE_POWER_DEFAULT_MOVE)


def _resolve_metronome_move(state, side_name):
    from ...poke_engine.find_state_instructions import (
        cannot_use_move,
        get_effective_priority,
        lookup_move,
    )

    side = state.user if side_name == constants.USER else state.opponent
    caller = lookup_move(METRONOME)
    if cannot_use_move(side.active, caller):
        return None
    candidates = _metronome_candidates()
    if not candidates:
        return None
    chosen_id = random.choice(candidates)
    copied = dict(lookup_move(chosen_id))
    copied[constants.PRIORITY] = get_effective_priority(side, caller, state.field)
    return copied


def _resolve_sleep_talk_move(state, side_name, attacks=None):
    from ...poke_engine.find_state_instructions import (
        cannot_use_move,
        get_effective_priority,
        lookup_move,
    )
    from ..ability_rules.sleep import asleep

    side = state.user if side_name == constants.USER else state.opponent
    other_side = state.opponent if side_name == constants.USER else state.user
    caller = lookup_move(SLEEP_TALK)
    if cannot_use_move(side.active, caller) or not asleep(
        side.active, other_side.active
    ):
        return None
    if attacks is None:
        attacks = [
            m.name for m in getattr(side.active, "moves", ()) if hasattr(m, "name")
        ]
    candidates = []
    seen = set()
    for attack in attacks or ():
        move_id = normalize_name(str(attack or ""))
        if not move_id or move_id in seen:
            continue
        try:
            move = lookup_move(move_id)
        except KeyError:
            continue
        if _sleep_talk_can_call(move_id, move):
            seen.add(move_id)
            candidates.append(move)
    if not candidates:
        return None
    copied = dict(random.choice(candidates))
    copied[constants.PRIORITY] = get_effective_priority(side, caller, state.field)
    copied[_SLEEP_TALK_KEY] = True
    return copied


def _resolve_nature_power_move(state, side_name):
    from ...poke_engine.find_state_instructions import (
        cannot_use_move,
        get_effective_priority,
        lookup_move,
    )
    from ..ability_rules.suppression import effective_ability

    side = state.user if side_name == constants.USER else state.opponent
    other_side = state.opponent if side_name == constants.USER else state.user
    caller = lookup_move(NATURE_POWER)
    if cannot_use_move(side.active, caller):
        return None
    if (
        effective_ability(side.active, other_side.active) == "prankster"
        and "dark" in other_side.active.types
    ):
        return None
    try:
        copied = dict(lookup_move(_resolve_nature_power_move_id(state.field)))
    except KeyError:
        return None
    copied[constants.PRIORITY] = get_effective_priority(side, caller, state.field)
    return copied


def _resolve_called_move(state, move_id, side_name=constants.USER, attacks=None):
    """Resolve Metronome, Sleep Talk, or Nature Power to its called move dict."""
    try:
        if move_id == METRONOME:
            return _resolve_metronome_move(state, side_name)
        if move_id == SLEEP_TALK:
            return _resolve_sleep_talk_move(state, side_name, attacks=attacks)
        if move_id == NATURE_POWER:
            return _resolve_nature_power_move(state, side_name)
    except KeyError:
        return None
    return None


def _resolve_nature_power_in_branch(mutator, side_name, caller_move, instruction):
    """Resolve Nature Power against the branch's live terrain after prior actions."""
    mutator.apply(instruction.instructions)
    try:
        if mutator.get_side(side_name).active.hp == 0:
            return caller_move, None
        called = _resolve_nature_power_move(mutator.state, side_name)
    finally:
        mutator.reverse(instruction.instructions)
    if called is None:
        return caller_move, None
    return called, called[constants.ID]


def _all_state_instructions(
    mutator, user_move_string, opponent_move_string, user_move, opponent_move=None
):
    """Generate turn outcomes for pre-resolved or branch-resolved caller moves."""
    from ...poke_engine import find_state_instructions as engine

    if user_move is None:
        user_move = engine.lookup_move(user_move_string)
    if opponent_move is None:
        opponent_move = engine.lookup_move(opponent_move_string)
    if (
        (user_move_string == NATURE_POWER or opponent_move_string == NATURE_POWER)
        and _NATURE_POWER_CALLED not in mutator.apply_instructions
    ):
        mutator.apply_instructions[_NATURE_POWER_CALLED] = _no_state_change
        mutator.reverse_instructions[_NATURE_POWER_CALLED] = _no_state_change

    bot_moves_first = engine.user_moves_first(mutator.state, user_move, opponent_move)
    if bot_moves_first:
        first_side, second_side = constants.USER, constants.OPPONENT
        first_move_str, second_move_str = user_move_string, opponent_move_string
        first_move_dict, second_move_dict = user_move, opponent_move
    else:
        first_side, second_side = constants.OPPONENT, constants.USER
        first_move_str, second_move_str = opponent_move_string, user_move_string
        first_move_dict, second_move_dict = opponent_move, user_move

    instructions = engine.TransposeInstruction(1.0, [], False)
    if first_move_str == NATURE_POWER:
        resolved_first, first_called_id = _resolve_nature_power_in_branch(
            mutator, first_side, first_move_dict, instructions
        )
    else:
        resolved_first, first_called_id = first_move_dict, None

    first_outcomes = engine.get_state_instructions_from_move(
        mutator,
        resolved_first,
        second_move_dict,
        first_side,
        second_side,
        True,
        instructions,
    )
    if first_called_id is not None:
        marker = (_NATURE_POWER_CALLED, first_side, first_called_id)
        for outcome in first_outcomes:
            outcome.add_instruction(marker)

    all_instructions = []
    for instruction in first_outcomes:
        if second_move_str == NATURE_POWER:
            resolved_second, second_called_id = _resolve_nature_power_in_branch(
                mutator, second_side, second_move_dict, instruction
            )
        else:
            resolved_second, second_called_id = second_move_dict, None
        second_outcomes = engine.get_state_instructions_from_move(
            mutator,
            resolved_second,
            resolved_first,
            second_side,
            first_side,
            False,
            instruction,
        )
        if second_called_id is not None:
            marker = (_NATURE_POWER_CALLED, second_side, second_called_id)
            for outcome in second_outcomes:
                outcome.add_instruction(marker)
        all_instructions += second_outcomes

    if engine.end_of_turn_triggered(user_move_string, opponent_move_string):
        all_instructions = [
            final
            for instruction_set in all_instructions
            for final in engine.instruction_generator.get_end_of_turn_instructions(
                mutator, instruction_set, user_move, opponent_move, bot_moves_first
            )
        ]
    return engine.remove_duplicate_instructions(all_instructions)


def _install_sleep_talk():
    """Let Sleep Talk execute its called move while asleep, and fail on wake-up."""
    freeze = instruction_generator.get_instructions_from_statuses_that_freeze_the_state
    if getattr(freeze, "_ankimon_sleep_talk", False):
        return

    def freeze_with_sleep_talk(
        mutator, attacker, defender, move, opponent_move, instruction
    ):
        could_act = not instruction.frozen
        if not could_act or not (isinstance(move, dict) and move.get(_SLEEP_TALK_KEY)):
            return freeze(mutator, attacker, defender, move, opponent_move, instruction)

        mutator.apply(instruction.instructions)
        try:
            attacker_active = instruction_generator.get_side_from_state(
                mutator.state, attacker
            ).active
            attacker_status = attacker_active.status
            defender_active = instruction_generator.get_side_from_state(
                mutator.state, defender
            ).active
            move_target = move.get(constants.TARGET)
            targets_foe = move_target not in constants.MOVE_TARGET_SELF and (
                move_target not in ("all", "allySide", "allyTeam")
            )
            blocked_by_immunity = targets_foe and (
                (
                    constants.POWDER in move.get(constants.FLAGS, {})
                    and (
                        "grass" in defender_active.types
                        or defender_active.ability == "overcoat"
                    )
                )
                or (
                    move.get(constants.TYPE) == "electric"
                    and "ground" in defender_active.types
                )
            )
            from ..ability_rules.sleep import asleep

            still_asleep = attacker_status == constants.SLEEP or asleep(
                attacker_active, defender_active
            )
        finally:
            mutator.reverse(instruction.instructions)

        outcomes = freeze(mutator, attacker, defender, move, opponent_move, instruction)
        tracking_outcomes = _tracks_move_outcomes(mutator)
        used_marker = _MOVE_MARKERS[attacker][0]
        if attacker_status != constants.SLEEP:
            if still_asleep:
                return outcomes
            for outcome in outcomes:
                outcome.frozen = True
                if used_marker in outcome.instructions:
                    outcome.instructions.remove(used_marker)
                if tracking_outcomes:
                    outcome.add_instruction((_SLEEP_TALK_WOKE, attacker))
            return outcomes

        remove_sleep = (
            constants.MUTATOR_REMOVE_STATUS,
            attacker,
            constants.SLEEP,
        )
        tracked_move = _is_tracked_move(mutator, attacker, move) and not _charging_turn(
            move
        )
        for outcome in outcomes:
            if remove_sleep in outcome.instructions:
                # Woke up this turn: Sleep Talk fails when the user is no longer asleep.
                outcome.frozen = True
                if used_marker in outcome.instructions:
                    outcome.instructions.remove(used_marker)
                if tracking_outcomes:
                    outcome.add_instruction((_SLEEP_TALK_WOKE, attacker))
            else:
                # Stayed asleep: Sleep Talk executes the called move.
                outcome.frozen = blocked_by_immunity
                if not blocked_by_immunity and tracked_move:
                    if used_marker not in outcome.instructions:
                        outcome.add_instruction(used_marker)
                if tracking_outcomes and _ACTED[attacker] not in outcome.instructions:
                    outcome.add_instruction(_ACTED[attacker])
        return outcomes

    freeze_with_sleep_talk._ankimon_sleep_talk = True
    instruction_generator.get_instructions_from_statuses_that_freeze_the_state = (
        freeze_with_sleep_talk
    )


def _stages_power(
    attacking_side,
    attacking_move,
    defending_move,
    attacking_pokemon,
    defending_pokemon,
    first_move,
    weather,
    terrain,
):
    """Stored Power, Power Trip: 20 power, and 20 more for every stage a stat is raised.

    The engine leaves out the first 20, takes lowered stats off and passes over
    accuracy and evasion. It has no rule for Power Trip.
    """
    stages = (
        attacking_pokemon.attack_boost,
        attacking_pokemon.defense_boost,
        attacking_pokemon.special_attack_boost,
        attacking_pokemon.special_defense_boost,
        attacking_pokemon.speed_boost,
        attacking_pokemon.accuracy_boost,
        attacking_pokemon.evasion_boost,
    )
    raised = sum(stage for stage in stages if stage > 0)
    return {
        **attacking_move,
        constants.BASE_POWER: attacking_move[constants.BASE_POWER] * (1 + raised),
    }


def _install_nihil_light():
    """Register the move and share its effective target between AI and battle."""
    from ...poke_engine import damage_calculator, find_state_instructions
    from ...poke_engine.data import all_move_json
    from ..ability_rules.suppression import shown_as

    # Nihil Light is Core Enforcer's upgrade: same type, category, accuracy, PP,
    # target and flags, but 200 power (Legends: Z-A). Use the engine's
    # already-loaded record so bridge initialization needs no Pokédex/GUI imports.
    move = copy.deepcopy(all_move_json["coreenforcer"])
    move.update(id="nihillight", name="Nihil Light", basePower=200)
    all_move_json["nihillight"] = move
    calculate = damage_calculator._calculate_damage
    if getattr(calculate, "_ankimon_nihil_light", False):
        return
    update = find_state_instructions.update_attacking_move


    def update_move(
        attacking_side,
        attacking_pokemon,
        defending_pokemon,
        attacking_move,
        defending_move,
        first_move,
        weather,
        terrain,
    ):
        is_nihil_light = attacking_move.get(constants.ID) == "nihillight"
        if is_nihil_light:
            # Item and ability checks (e.g. Wonder Guard) use the same
            # matchup as damage. Only Fairy's Dragon immunity is bypassed.
            defending_pokemon = copy.copy(defending_pokemon)
            defending_pokemon.types = [
                t for t in defending_pokemon.types if t != "fairy"
            ]
        move = update(
            attacking_side,
            attacking_pokemon,
            defending_pokemon,
            attacking_move,
            defending_move,
            first_move,
            weather,
            terrain,
        )
        if is_nihil_light:
            defending_pokemon.special_defense_boost = 0
            move = {**move, _NIHIL_TARGET: defending_pokemon}
            if (
                not isinstance(move[constants.ACCURACY], bool)
                and move_hit_probability(move, attacking_pokemon, defending_pokemon)
                == 1.0
            ):
                # The engine uses True for guaranteed hits. Multiplying and
                # dividing by evasion can round 100% down to a spurious miss.
                move[constants.ACCURACY] = True
        return move


    def calculate_damage(
        attacker, defender, move, conditions=None, calc_type="average"
    ):
        target = move.get(_NIHIL_TARGET) if isinstance(move, dict) else None
        if target is None:
            return calculate(attacker, defender, move, conditions, calc_type)
        # Shown on the defender itself, not on its copy: Shields Down keeps the
        # form each battler began the turn in.
        with shown_as(
            defender, types=target.types, special_defense_boost=target.special_defense_boost
        ):
            return calculate(attacker, defender, move, conditions, calc_type)

    calculate_damage._ankimon_nihil_light = True
    damage_calculator._calculate_damage = calculate_damage
    find_state_instructions._calculate_damage = calculate_damage
    find_state_instructions.update_attacking_move = update_move


def _install_ohko_reversal_flail_logic():
    from contextvars import ContextVar

    from ...business import _load_type_chart
    from ...poke_engine import damage_calculator, find_state_instructions
    from ...poke_engine.special_effects.moves import modify_move
    from ..ability_rules.suppression import effective_ability

    modify_move.move_lookup.update(reversal=_reversal_power, flail=_reversal_power)
    native_calculate = damage_calculator._calculate_damage
    freeze = instruction_generator.get_instructions_from_statuses_that_freeze_the_state
    if getattr(freeze, "_ankimon_ohko", False):
        return

    update_move = find_state_instructions.update_attacking_move


    def prepare_attack(
        side, attacker, defender, move, other_move, first, weather, terrain
    ):
        ohko = move.get("ohko")
        if (
            constants.VOLATILE_ENDURE in defender.volatile_status
            and not substitute_absorbs_hit(attacker, defender, move)
        ):
            move = {**move, "_ankimon_endure_damage": max(0, defender.hp - 1)}
        if not ohko:
            return update_move(
                side, attacker, defender, move, other_move, first, weather, terrain
            )

        level_bonus = attacker.level - defender.level
        immune_type = ohko.lower() if isinstance(ohko, str) else None
        if (
            level_bonus < 0
            or immune_type in defender.types
            or effective_ability(defender, attacker, move_user=attacker) == "sturdy"
        ):
            return {**move, "_ankimon_ohko_failed": True}

        chance = move[constants.ACCURACY] + level_bonus
        if immune_type and immune_type not in attacker.types:
            chance -= 10
        move = {**move, constants.BASE_POWER: defender.hp}
        if substitute_absorbs_hit(attacker, defender, move):
            move["_ankimon_substitute_hp"] = defender.maxhp / 4

        if move[constants.TYPE] == "ground":
            ground_target = _fissure_target(attacker, defender)
            if ground_target is not defender:
                defender = ground_target
                move["_ankimon_ground_target"] = defender
        # Scrappy bypasses Ghost immunity for Normal and Fighting attacks only.
        if attacker.ability == "scrappy" and move[constants.TYPE] not in (
            "normal",
            "fighting",
        ):
            attacker = copy.copy(attacker)
            attacker.ability = None

        resolved = update_move(
            side, attacker, defender, move, other_move, first, weather, terrain
        )
        if not isinstance(resolved[constants.ACCURACY], bool):
            resolved[constants.ACCURACY] = (
                True if "glaiverush" in defender.volatile_status else min(100, chance)
            )
        return resolved

    chart = _load_type_chart()
    roll_types = ("average", "min", "max", "min_max", "min_max_average", "all")


    def calculate(attacker, defender, move, conditions=None, calc_type="average"):
        if (
            not isinstance(move, dict)
            or not move.get("ohko")
            or calc_type not in roll_types
        ):
            return native_calculate(attacker, defender, move, conditions, calc_type)
        if move[constants.CATEGORY] not in constants.DAMAGING_CATEGORIES:
            return None
        if (
            move.get("_ankimon_ohko_failed")
            or not move[constants.BASE_POWER]
            or move[constants.ACCURACY] is False
        ):
            return [0]
        move_type = move[constants.TYPE]
        defender = move.get("_ankimon_ground_target", defender)
        matchups = chart.get(move_type.capitalize(), {})
        # Foresight and Odor Sleuth both set this volatile on the target.
        if (
            move_type in ("normal", "fighting")
            and constants.VOLATILE_FORESIGHT in defender.volatile_status
        ):
            matchups = {**matchups, "Ghost": 1}
        if any(matchups.get(t.capitalize()) == 0 for t in defender.types):
            return [0]
        if move_type == "ground" and defender.volatile_status.intersection(
            ("magnetrise", "telekinesis")
        ):
            return [0]
        # No Guard can reach a target even during Phantom Force or Shadow Force.
        no_guard = any(
            effective_ability(pokemon, other) == "noguard"
            for pokemon, other in ((attacker, defender), (defender, attacker))
        )
        hidden = defender.volatile_status.intersection(
            ("fly", "bounce", "dive", "phantomforce", "shadowforce", "skydrop")
        )
        if not no_guard and (
            hidden
            or ("dig" in defender.volatile_status and move[constants.ID] != "fissure")
        ):
            return [0]
        return [defender.hp]


    def freeze_failed_ohko(
        mutator, attacker, defender, move, opponent_move, instruction
    ):
        # Frozen on arrival: the attacker flinched. A failed OHKO, frozen below,
        # was still used.
        could_act = not instruction.frozen
        if move.get("ohko") and (
            move.get("_ankimon_ohko_failed")
            or (
                attacker == constants.USER
                and getattr(mutator, "block_player_ohko", False)
            )
        ):
            # This is the engine's pre-hit failure state, shared by misses and
            # prevented attacks. The next actor starts a fresh action.
            instruction.frozen = True
        outcomes = freeze(mutator, attacker, defender, move, opponent_move, instruction)
        # A branch still unfrozen here acts: flinch, sleep, freeze, full paralysis,
        # an Electric move into a Ground type, a powder move into a Grass type and a
        # failed or review-blocked OHKO are frozen by now, and a fainted (or phased)
        # attacker never gets here. A two-turn move is used on the turn it strikes.
        if _is_tracked_move(mutator, attacker, move) and not _charging_turn(move):
            _mark_unfrozen(outcomes, _MOVE_MARKERS[attacker][0])
        # ``instruction`` is the branch where the attacker's condition let it
        # act; full paralysis, sleep and freeze were split off as frozen copies.
        if could_act and _tracks_move_outcomes(mutator):
            instruction.add_instruction(_ACTED[attacker])
        return outcomes

    can_apply_volatile = instruction_generator.can_be_volatile_statused
    end_turn = instruction_generator.get_end_of_turn_instructions
    future_damage = damage_calculator.calculate_futuresight_damage
    # The pinned engine calls the delayed strike's calculator with only the
    # state. Carry this turn's review scaling through that call on this thread.
    delayed_strike_turn = ContextVar("ankimon_delayed_strike_turn", default=None)


    def future_sight_with_endure(
        state, attacking_side_string, future_sight_user, calc_type="average"
    ):
        from_player = attacking_side_string == constants.USER
        side = state.user if from_player else state.opponent
        # The engine looks for a user that left in the reserve, which is empty here.
        # Lend it that Pokémon for the damage only: Roar could bring it back in.
        absent = future_sight_user not in (side.active.id, *side.reserve)
        if absent:
            user = getattr(state, "_ankimon_future_sight_user", None)
            if not from_player or user is None or user.id != future_sight_user:
                user = side.active
            side.reserve[future_sight_user] = user
        try:
            rolls = future_damage(
                state, attacking_side_string, future_sight_user, calc_type
            )
        finally:
            if absent:
                del side.reserve[future_sight_user]
        mutator = delayed_strike_turn.get()
        # A paralyzed Endure user has protected and unprotected branches.
        # Resolve review scaling in both before deciding which one survives.
        if (
            from_player
            and mutator is not None
            and hasattr(mutator, "review_based_damage_multiplier")
        ):
            multiplier = mutator.review_based_damage_multiplier
            rolls = [review_scaled_damage(dmg, multiplier) for dmg in rolls]
            mutator.review_based_damage_multiplier_applied = True
        target = state.opponent.active if from_player else state.user.active
        enduring = constants.VOLATILE_ENDURE in target.volatile_status
        if mutator is None and not enduring:
            return rolls
        # A delayed hit is applied before recovery items. Negative HP would
        # count as alive to the engine and let Leftovers revive a knocked-out target.
        limit = max(0, target.hp - 1) if enduring else max(0, target.hp)
        return [min(dmg, limit) for dmg in rolls]


    def can_apply_with_endure(side, volatile_status, first_move):
        # Use the same first-move and consecutive-use checks as Protect.
        if volatile_status == constants.VOLATILE_ENDURE:
            volatile_status = constants.PROTECT
        return can_apply_volatile(side, volatile_status, first_move)


    def end_turn_with_endure(
        mutator, instruction, bot_move, opponent_move, bot_moves_first
    ):
        # Future Sight is a direct hit generated during the residual pass. Scale
        # it at impact even if the player already attacked or Endure failed.
        token = None
        if (
            mutator.state.user.future_sight[0] == 1
            or mutator.state.opponent.future_sight[0] == 1
        ):
            token = delayed_strike_turn.set(mutator)
        try:
            outcomes = end_turn(
                mutator, instruction, bot_move, opponent_move, bot_moves_first
            )
        finally:
            if token is not None:
                delayed_strike_turn.reset(token)

        # The pinned engine emits Endure as a volatile but never expires it.
        # Read the branch after both actions, including misses and switches.
        if (
            bot_move.get(constants.ID) != "endure"
            and opponent_move.get(constants.ID) != "endure"
            and "endure" not in mutator.state.user.active.volatile_status
            and "endure" not in mutator.state.opponent.active.volatile_status
        ):
            return outcomes
        for outcome in outcomes:
            mutator.apply(outcome.instructions)
            try:
                enduring_sides = [
                    side
                    for side in (constants.USER, constants.OPPONENT)
                    if constants.VOLATILE_ENDURE
                    in mutator.get_side(side).active.volatile_status
                ]
            finally:
                mutator.reverse(outcome.instructions)
            for side in enduring_sides:
                outcome.add_instruction(
                    (
                        constants.MUTATOR_REMOVE_VOLATILE_STATUS,
                        side,
                        constants.VOLATILE_ENDURE,
                    )
                )
                outcome.add_instruction(
                    (constants.MUTATOR_SIDE_START, side, constants.PROTECT, 1)
                )
        return outcomes

    instruction_generator.can_be_volatile_statused = can_apply_with_endure
    damage_calculator.calculate_futuresight_damage = future_sight_with_endure
    instruction_generator.get_end_of_turn_instructions = end_turn_with_endure
    instruction_generator.get_instructions_from_statuses_that_freeze_the_state = (
        freeze_failed_ohko
    )
    freeze_failed_ohko._ankimon_ohko = True
    find_state_instructions.update_attacking_move = prepare_attack
    # The active turn imported the private function by value. The public
    # preview API uses its own module's binding and has a different signature.
    damage_calculator._calculate_damage = find_state_instructions._calculate_damage = (
        calculate
    )


def _install_two_turn_release():
    """End semi-invulnerability when the committed attack misses or is interrupted."""
    from ...poke_engine import find_state_instructions

    resolve_move = find_state_instructions.get_state_instructions_from_move
    if getattr(resolve_move, "_ankimon_two_turn_release", False):
        return

    def resolve_and_release(
        mutator,
        attacking_move,
        defending_move,
        attacker,
        defender,
        first_move,
        instructions,
    ):
        release = None
        if constants.CHARGE in attacking_move.get(constants.FLAGS, {}):
            # The faster actor may have switched the attacker out or changed
            # its volatiles. Inspect the actual state at this action's start.
            mutator.apply(instructions.instructions)
            try:
                forced = mutator.get_side(attacker).active.forced_move()
                if forced == attacking_move[constants.ID]:
                    release = (
                        constants.MUTATOR_REMOVE_VOLATILE_STATUS,
                        attacker,
                        forced,
                    )
            finally:
                mutator.reverse(instructions.instructions)

        outcomes = resolve_move(
            mutator,
            attacking_move,
            defending_move,
            attacker,
            defender,
            first_move,
            instructions,
        )
        if release:
            # The engine's damage handler releases an ordinary hit or miss.
            # Frozen and immune outcomes skip it. Complete those outcomes
            # here so the next actor sees the attacker back on the field.
            for outcome in outcomes:
                if release not in outcome.instructions:
                    outcome.add_instruction(release)
        return outcomes

    resolve_and_release._ankimon_two_turn_release = True
    find_state_instructions.get_state_instructions_from_move = resolve_and_release


def _install_stancechange_compat():
    """Support Shield's explicit id and reversible stats for all Aegislash forms.

    poke-engine uses ``aegislash`` for Shield Forme, while Ankimon serializes
    that same battler as ``aegislashshield``. Temporarily translate only for
    the engine call and restore the live object even if the engine raises.
    The engine also puts current HP in its old-stat tuple, but its mutator
    reverses that field into max HP. Correct it before outcome exploration.
    """
    from ...poke_engine.special_effects.abilities import before_move

    original_stancechange = before_move.stancechange
    if getattr(original_stancechange, "_ankimon_stancechange_compat", False) == 2:
        return


    def patched_stancechange(
        state, attacking_side, attacking_move, attacking_pokemon, defending_pokemon
    ):
        original_id = attacking_pokemon.id
        if original_id not in ("aegislashshield", "aegislash", "aegislashblade"):
            return original_stancechange(
                state,
                attacking_side,
                attacking_move,
                attacking_pokemon,
                defending_pokemon,
            )

        original_maxhp = attacking_pokemon.maxhp
        if original_id == "aegislashshield":
            attacking_pokemon.id = "aegislash"
        try:
            instructions = original_stancechange(
                state,
                attacking_side,
                attacking_move,
                attacking_pokemon,
                defending_pokemon,
            )
        finally:
            attacking_pokemon.id = original_id

        if instructions is None:
            return None
        return [
            (instr[0], instr[1], instr[2], (original_maxhp, *instr[3][1:]))
            if instr[0] == constants.MUTATOR_CHANGE_STATS and instr[1] == attacking_side
            else instr
            for instr in instructions
        ]

    # Version the guard so hot-reloading over the older id-only adapter still
    # installs this correction, while repeated installation remains idempotent.
    patched_stancechange._ankimon_stancechange_compat = 2
    before_move.stancechange = patched_stancechange


def _install_double_shock():
    """Keep Double Shock from stripping its user's Electric type off the live battle.

    The engine records the type its user loses with the old and new types
    swapped: applying it changes nothing, and undoing it, as every look ahead
    within a turn does, takes the type away. The move then fails for a user that
    moves second. Double Shock has never cost the type in Ankimon, so it doesn't here.
    """
    from ...poke_engine.special_effects.moves import after_move

    def doubleshock(*_turn):
        return None

    after_move.doubleshock = doubleshock


def _install_ramping_moves():
    from ...poke_engine.special_effects.moves import modify_move
    modify_move.move_lookup.update(ramping_moves.MOVE_POWERS)
    modify_move.move_lookup.update(storedpower=_stages_power, powertrip=_stages_power)


def _install_memento():
    """Have Memento's user faint only if the move reaches its target.

    The engine makes the user faint even when a Substitute stops the move or the target
    has just fainted. What else stops it, as Protect does, is ``ability_rules.reach``'s.
    """
    from ...poke_engine.special_effects.moves import modify_move
    from ..ability_rules.layering import do_nothing

    def memento(_side, move, _other_move, user, target, *_turn):
        if target.hp > 0 and not substitute_absorbs_hit(user, target, move):
            return move
        return do_nothing(move)

    modify_move.move_lookup["memento"] = memento


def _install_fixed_damage_moves():
    """Register fixed-damage moves missing from poke-engine's SPECIAL_LOGIC_MOVES."""
    from functools import wraps

    from ...poke_engine import damage_calculator, find_state_instructions
    from ..ability_rules.suppression import effective_ability

    _semi_invulnerable_volatiles = frozenset(
        {"fly", "bounce", "dig", "dive", "phantomforce", "shadowforce", "skydrop"}
    )

    def _wonder_guard_stops(attacker, defender, move_type, types):
        return (
            effective_ability(defender, attacker, move_user=attacker) == "wonderguard"
            and damage_calculator.type_effectiveness_modifier(move_type, types) <= 1
        )

    def _is_semi_invulnerable(attacker, defender):
        volatiles = getattr(defender, "volatile_status", None) or ()
        if not any(v in _semi_invulnerable_volatiles for v in volatiles):
            return False
        return "noguard" not in (
            effective_ability(attacker, defender),
            effective_ability(defender, attacker),
        )

    # [0] tells the engine the move had no effect. None would let Life Orb recoil
    # and the target's on-hit reactions happen anyway.
    def _resolve_dragon_rage(attacker, defender, move_type="dragon"):
        if _is_semi_invulnerable(attacker, defender):
            return [0]
        types = [str(t).lower() for t in (getattr(defender, "types", None) or ())]
        resolved_type = str(move_type or "dragon").lower()
        if resolved_type == "dragon" and "fairy" in types:
            return [0]
        if _wonder_guard_stops(attacker, defender, resolved_type, types):
            return [0]
        return [40]

    def _resolve_sonic_boom(attacker, defender, move_type="normal"):
        if _is_semi_invulnerable(attacker, defender):
            return [0]
        types = [str(t).lower() for t in (getattr(defender, "types", None) or ())]
        resolved_type = str(move_type or "normal").lower()
        if (
            resolved_type == "normal"
            and "ghost" in types
            and effective_ability(attacker, defender) not in ("scrappy", "mindseye")
        ):
            return [0]
        if _wonder_guard_stops(attacker, defender, resolved_type, types):
            return [0]
        return [20]

    def _dragon_rage(attacker, defender):
        return _resolve_dragon_rage(attacker, defender)

    def _sonic_boom(attacker, defender):
        return _resolve_sonic_boom(attacker, defender)

    damage_calculator.SPECIAL_LOGIC_MOVES.setdefault("dragonrage", _dragon_rage)
    damage_calculator.SPECIAL_LOGIC_MOVES.setdefault("sonicboom", _sonic_boom)

    native_calculate = damage_calculator._calculate_damage
    if getattr(native_calculate, "_ankimon_fixed_damage_moves", False):
        return

    @wraps(native_calculate)
    def calculate_damage(
        attacker, defender, move, conditions=None, calc_type="average"
    ):
        attacking_move = damage_calculator.get_move(move)
        if attacking_move and attacking_move.get(constants.CATEGORY) in (
            constants.PHYSICAL,
            constants.SPECIAL,
        ):
            move_id = attacking_move.get(constants.ID)
            if move_id == "sonicboom":
                return _resolve_sonic_boom(
                    attacker, defender, attacking_move.get(constants.TYPE) or "normal"
                )
            if move_id == "dragonrage":
                return _resolve_dragon_rage(
                    attacker, defender, attacking_move.get(constants.TYPE) or "dragon"
                )
        return native_calculate(
            attacker, defender, move, conditions=conditions, calc_type=calc_type
        )

    calculate_damage._ankimon_fixed_damage_moves = True
    damage_calculator._calculate_damage = calculate_damage
    find_state_instructions._calculate_damage = calculate_damage
