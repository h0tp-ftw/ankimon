"""
Add and repair move behavior in the battle engine.
These patches cover special moves and move interactions that Ankimon needs.
"""

import copy
import traceback

from ...poke_engine import constants, instruction_generator
from ...poke_engine.special_effects.moves import modify_move
from .damage import _ohko_damage_outcomes, _resolve_endure_at_one_hp
from ..ankimon_mechanics import review_scaled_damage
from ...functions import ramping_moves
from ..ankimon_mechanics import (
    _NIHIL_TARGET,
    _fissure_target,
    _reversal_power,
    move_hit_probability,
    substitute_absorbs_hit,
)
from .items import _ability_suppressed
from ..move_tracking import (
    _ACTED,
    _MOVE_MARKERS,
    _charging_turn,
    _is_tracked_move,
    _mark_unfrozen,
    _tracks_move_outcomes,
)


def _install_nihil_light():
    """Register the move and share its effective target between AI and battle."""
    from ...poke_engine import damage_calculator, find_state_instructions
    from ...poke_engine.data import all_move_json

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
        if isinstance(move, dict):
            defender = move.get(_NIHIL_TARGET, defender)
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
            # The pinned engine already leaves a full-health Sturdy defender
            # on 1 HP. Capping its input too would leave it on 2.
            and (ohko or defender.ability != "sturdy" or defender.hp != defender.maxhp)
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
            or (
                defender.ability == "sturdy"
                and not _ability_suppressed(attacker, defender)
            )
        ):
            return {**move, "_ankimon_ohko_failed": True}

        chance = move[constants.ACCURACY] + level_bonus
        if immune_type and immune_type not in attacker.types:
            chance -= 10
        move = {**move, constants.BASE_POWER: defender.hp}
        if defender.ability == "sturdy":
            move["_ankimon_bypassed_sturdy"] = defender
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
        abilities = (attacker.ability, defender.ability)
        no_guard = "noguard" in abilities and "neutralizinggas" not in abilities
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
        rolls = future_damage(
            state, attacking_side_string, future_sight_user, calc_type
        )
        mutator = delayed_strike_turn.get()
        from_player = attacking_side_string == constants.USER
        # A paralyzed Endure user has protected and unprotected branches.
        # Resolve review scaling in both before deciding which one survives.
        if (
            from_player
            and mutator is not None
            and hasattr(mutator, "review_based_damage_multiplier")
        ):
            multiplier = mutator.review_based_damage_multiplier
            rolls = [review_scaled_damage(dmg, {}, multiplier) for dmg in rolls]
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


def _install_ramping_moves():
    from ...poke_engine.special_effects.moves import modify_move

    modify_move.move_lookup.update(ramping_moves.MOVE_POWERS)
