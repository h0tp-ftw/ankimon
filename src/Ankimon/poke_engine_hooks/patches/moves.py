"""
Add and repair move behavior in the battle engine.
These patches cover special moves and move interactions that Ankimon needs.
"""

import copy
import math
import random
import threading
from functools import partial

from ...poke_engine import constants, instruction_generator
from ...poke_engine.helpers import normalize_name
from ...poke_engine.special_effects.moves import modify_move
from ..ankimon_mechanics import review_scaled_damage
from ...functions import ramping_moves
from ..move_tracking import (
    _ACTED,
    _MOVE_MARKERS,
    _RECHARGE_HIT,
    _RECHARGE_HIT_MARKERS,
    _charging_turn,
    _is_tracked_move,
    _mark_unfrozen,
    _no_state_change,
    _tracks_move_outcomes,
)

ME_FIRST = "mefirst"
_ME_FIRST_BOOST_KEY = "_ankimon_mefirst_boost"
_ME_FIRST_BOOST = 1.5
_NIHIL_TARGET = "_ankimon_nihil_target"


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
    if _recharge_volatile_for(state.opponent.active):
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


def _all_state_instructions(mutator, user_move_string, opponent_move_string, user_move):
    """Generate turn outcomes for a move dict, used for Me First's copied move."""
    from ...poke_engine import find_state_instructions as engine

    suppressed = _recharging_sides_for_turn(
        mutator.state, user_move_string, opponent_move_string
    )
    recharging_sides = _recharging_side_names(
        mutator.state, user_move_string, opponent_move_string
    )
    switch_prefix = constants.SWITCH_STRING + " "
    user_is_switch = user_move_string.startswith(switch_prefix)
    user_move_string, opponent_move_string = _substitute_recharge_moves(
        mutator.state, user_move_string, opponent_move_string
    )
    if not user_is_switch and _is_live_recharging(mutator.state.user.active):
        user_move = engine.lookup_move(constants.DO_NOTHING_MOVE)
    opponent_move = engine.lookup_move(opponent_move_string)
    prev = getattr(_RECHARGE_PRIORITY_SUPPRESS, "active_ids", None)
    _RECHARGE_PRIORITY_SUPPRESS.active_ids = suppressed or None
    try:
        bot_moves_first = engine.user_moves_first(
            mutator.state, user_move, opponent_move
        )
    finally:
        _RECHARGE_PRIORITY_SUPPRESS.active_ids = prev
    instructions = engine.TransposeInstruction(1.0, [], False)
    all_instructions = []
    if bot_moves_first:
        for instruction in engine.get_state_instructions_from_move(
            mutator, user_move, opponent_move, constants.USER, constants.OPPONENT,
            True, instructions,
        ):
            all_instructions += engine.get_state_instructions_from_move(
                mutator, opponent_move, user_move, constants.OPPONENT, constants.USER,
                False, instruction,
            )
    else:
        for instruction in engine.get_state_instructions_from_move(
            mutator, opponent_move, user_move, constants.OPPONENT, constants.USER,
            True, instructions,
        ):
            all_instructions += engine.get_state_instructions_from_move(
                mutator, user_move, opponent_move, constants.USER, constants.OPPONENT,
                False, instruction,
            )
    if engine.end_of_turn_triggered(user_move_string, opponent_move_string):
        all_instructions = [
            final
            for instruction_set in all_instructions
            for final in engine.instruction_generator.get_end_of_turn_instructions(
                mutator, instruction_set, user_move, opponent_move, bot_moves_first
            )
        ]
    return _strip_recharge_disable_instructions(
        engine.remove_duplicate_instructions(all_instructions),
        recharging_sides,
        engine.remove_duplicate_instructions,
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


_MUST_RECHARGE = "mustrecharge"


def _build_recharge_move_ids():
    try:
        from ...poke_engine.data import all_move_json
    except (ImportError, AttributeError):
        return frozenset()

    return frozenset(
        move_id
        for move_id, move in all_move_json.items()
        if (move.get(constants.FLAGS) or {}).get("recharge")
        or (move.get(constants.SELF) or {}).get(constants.VOLATILE_STATUS)
        == _MUST_RECHARGE
    )


_RECHARGE_MOVE_IDS = _build_recharge_move_ids()


def _recharge_move_ids():
    """Return all engine move IDs that require a recharge turn after hitting."""
    return _RECHARGE_MOVE_IDS


def _recharge_volatile_for(pokemon):
    """Return the active recharge volatile on ``pokemon``, or None."""
    volatiles = getattr(pokemon, "volatile_status", None)
    if not volatiles:
        return None
    recharge_ids = _recharge_move_ids()
    for vs in sorted(volatiles):
        if vs in recharge_ids or vs == _MUST_RECHARGE:
            return vs
    return None


def _is_live_recharging(pokemon):
    """Whether ``pokemon`` is alive and currently forced to spend this turn recharging."""
    return getattr(pokemon, "hp", 0) > 0 and _recharge_volatile_for(pokemon) is not None


_RECHARGE_PRIORITY_SUPPRESS = threading.local()


def _recharging_sides_for_turn(state, user_move_string, opponent_move_string):
    """Return active Pokemon IDs whose move was substituted for a recharge turn."""
    switch_prefix = constants.SWITCH_STRING + " "
    suppressed = set()
    if not user_move_string.startswith(switch_prefix) and _is_live_recharging(
        state.user.active
    ):
        suppressed.add(id(state.user.active))
    if not opponent_move_string.startswith(switch_prefix) and _is_live_recharging(
        state.opponent.active
    ):
        suppressed.add(id(state.opponent.active))
    return suppressed


def _recharging_side_names(state, user_move_string, opponent_move_string):
    """Return side constants whose move was substituted for a recharge turn."""
    switch_prefix = constants.SWITCH_STRING + " "
    sides = set()
    if not user_move_string.startswith(switch_prefix) and _is_live_recharging(
        state.user.active
    ):
        sides.add(constants.USER)
    if not opponent_move_string.startswith(switch_prefix) and _is_live_recharging(
        state.opponent.active
    ):
        sides.add(constants.OPPONENT)
    return sides


def _strip_recharge_disable_instructions(outcomes, recharging_sides, dedupe):
    """Drop MUTATOR_DISABLE_MOVE emitted for recharging sides whose move became splash."""
    if not recharging_sides:
        return outcomes
    filtered = []
    for outcome in outcomes:
        kept = [
            ins
            for ins in outcome.instructions
            if not (
                ins[0] == constants.MUTATOR_DISABLE_MOVE and ins[1] in recharging_sides
            )
        ]
        if len(kept) != len(outcome.instructions):
            outcome.instructions = kept
        filtered.append(outcome)
    return dedupe(filtered)


def _substitute_recharge_moves(state, user_move_string, opponent_move_string):
    """Replace a live recharging side's move with DO_NOTHING_MOVE (preserving switches)."""
    switch_prefix = constants.SWITCH_STRING + " "
    if not user_move_string.startswith(switch_prefix) and _is_live_recharging(
        state.user.active
    ):
        user_move_string = constants.DO_NOTHING_MOVE
    if not opponent_move_string.startswith(switch_prefix) and _is_live_recharging(
        state.opponent.active
    ):
        opponent_move_string = constants.DO_NOTHING_MOVE
    return user_move_string, opponent_move_string


def _install_recharge_moves():
    """Enforce the mandatory recharge turn for Giga Impact and peers."""
    import sys
    from functools import wraps

    from ...poke_engine import find_state_instructions

    recharge_ids = _recharge_move_ids()
    resolve_move = find_state_instructions.get_state_instructions_from_move
    if not getattr(resolve_move, "_ankimon_recharge_moves", False):

        @wraps(resolve_move)
        def resolve_with_recharge(
            mutator,
            attacking_move,
            defending_move,
            attacker,
            defender,
            first_move,
            instructions,
        ):
            if constants.SWITCH_STRING in attacking_move:
                return resolve_move(
                    mutator,
                    attacking_move,
                    defending_move,
                    attacker,
                    defender,
                    first_move,
                    instructions,
                )

            move_id = attacking_move.get(constants.ID)
            mutator.apply(instructions.instructions)
            try:
                active_attacker = mutator.get_side(attacker).active
                recharge_vol = _recharge_volatile_for(active_attacker)
                attacker_hp = active_attacker.hp
                has_flinch = constants.FLINCH in active_attacker.volatile_status
            finally:
                mutator.reverse(instructions.instructions)

            # Case A: Attacker is already recharging. Skip its attack and clear the volatile.
            if recharge_vol is not None:
                if attacker_hp <= 0:
                    return [instructions]
                instructions.frozen = False
                clear = (
                    constants.MUTATOR_REMOVE_VOLATILE_STATUS,
                    attacker,
                    recharge_vol,
                )
                if clear not in instructions.instructions:
                    instructions.add_instruction(clear)
                # Clear flinch directly without invoking get_instructions_from_flinched
                # so Steadfast does not grant a Speed boost on a recharge turn.
                if has_flinch:
                    clear_flinch = (
                        constants.MUTATOR_REMOVE_VOLATILE_STATUS,
                        attacker,
                        constants.FLINCH,
                    )
                    if clear_flinch not in instructions.instructions:
                        instructions.add_instruction(clear_flinch)
                return [instructions]

            # Phased out before acting; neither attack nor recharge occurs.
            if not first_move and constants.DRAG in defending_move.get(
                constants.FLAGS, {}
            ):
                return resolve_move(
                    mutator,
                    attacking_move,
                    defending_move,
                    attacker,
                    defender,
                    first_move,
                    instructions,
                )

            # Case B: Attacker used a recharge move. Arm the per-call damage-hit marker
            # so only genuine unfrozen damaging strikes trigger recharge.
            if move_id not in recharge_ids:
                return resolve_move(
                    mutator,
                    attacking_move,
                    defending_move,
                    attacker,
                    defender,
                    first_move,
                    instructions,
                )

            before_len = len(instructions.instructions)
            apply_map = getattr(mutator, "apply_instructions", None)
            reverse_map = getattr(mutator, "reverse_instructions", None)
            armed = isinstance(apply_map, dict) and isinstance(reverse_map, dict)
            prev_apply = apply_map.get(_RECHARGE_HIT) if armed else None
            prev_reverse = reverse_map.get(_RECHARGE_HIT) if armed else None
            had_apply = armed and _RECHARGE_HIT in apply_map
            had_reverse = armed and _RECHARGE_HIT in reverse_map
            if armed:
                apply_map[_RECHARGE_HIT] = _no_state_change
                reverse_map[_RECHARGE_HIT] = _no_state_change
            try:
                outcomes = resolve_move(
                    mutator,
                    attacking_move,
                    defending_move,
                    attacker,
                    defender,
                    first_move,
                    instructions,
                )
            finally:
                if armed:
                    if had_apply:
                        apply_map[_RECHARGE_HIT] = prev_apply
                    else:
                        apply_map.pop(_RECHARGE_HIT, None)
                    if had_reverse:
                        reverse_map[_RECHARGE_HIT] = prev_reverse
                    else:
                        reverse_map.pop(_RECHARGE_HIT, None)

            recharge_marker = _RECHARGE_HIT_MARKERS[attacker]
            apply_recharge = (
                constants.MUTATOR_APPLY_VOLATILE_STATUS,
                attacker,
                move_id,
            )
            for outcome in outcomes:
                hit = recharge_marker in outcome.instructions[before_len:]
                if any(instr[0] == _RECHARGE_HIT for instr in outcome.instructions):
                    outcome.instructions = [
                        instr
                        for instr in outcome.instructions
                        if instr[0] != _RECHARGE_HIT
                    ]
                if not hit or apply_recharge in outcome.instructions:
                    continue
                if any(
                    instr[0] == constants.MUTATOR_SWITCH and instr[1] == attacker
                    for instr in outcome.instructions[before_len:]
                ):
                    continue
                mutator.apply(outcome.instructions)
                try:
                    still_alive = mutator.get_side(attacker).active.hp > 0
                finally:
                    mutator.reverse(outcome.instructions)
                if still_alive:
                    outcome.add_instruction(apply_recharge)

            return outcomes

        resolve_with_recharge._ankimon_recharge_moves = True
        find_state_instructions.get_state_instructions_from_move = resolve_with_recharge

    get_priority = find_state_instructions.get_effective_priority
    if not getattr(get_priority, "_ankimon_recharge_moves", False):

        @wraps(get_priority)
        def get_priority_with_recharge(side, move, field):
            suppressed = getattr(_RECHARGE_PRIORITY_SUPPRESS, "active_ids", None)
            if suppressed and id(getattr(side, "active", None)) in suppressed:
                return 0
            return get_priority(side, move, field)

        get_priority_with_recharge._ankimon_recharge_moves = True
        find_state_instructions.get_effective_priority = get_priority_with_recharge

    get_all = find_state_instructions.get_all_state_instructions
    if not getattr(get_all, "_ankimon_recharge_moves", False):

        @wraps(get_all)
        def get_all_with_recharge(mutator, user_move_string, opponent_move_string):
            suppressed = _recharging_sides_for_turn(
                mutator.state, user_move_string, opponent_move_string
            )
            recharging_sides = _recharging_side_names(
                mutator.state, user_move_string, opponent_move_string
            )
            user_move_string, opponent_move_string = _substitute_recharge_moves(
                mutator.state, user_move_string, opponent_move_string
            )
            if not suppressed:
                return get_all(mutator, user_move_string, opponent_move_string)
            prev = getattr(_RECHARGE_PRIORITY_SUPPRESS, "active_ids", None)
            _RECHARGE_PRIORITY_SUPPRESS.active_ids = suppressed
            try:
                outcomes = get_all(mutator, user_move_string, opponent_move_string)
            finally:
                _RECHARGE_PRIORITY_SUPPRESS.active_ids = prev
            return _strip_recharge_disable_instructions(
                outcomes,
                recharging_sides,
                find_state_instructions.remove_duplicate_instructions,
            )

        get_all_with_recharge._ankimon_recharge_moves = True
        find_state_instructions.get_all_state_instructions = get_all_with_recharge

    pkg_name = (__package__ or "").rpartition(".")[0]
    pkg = sys.modules.get(pkg_name) if pkg_name else None
    if pkg is not None and hasattr(pkg, "get_all_state_instructions"):
        pkg.get_all_state_instructions = (
            find_state_instructions.get_all_state_instructions
        )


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
