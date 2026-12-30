"""
Run one Ankimon battle turn through the poke engine.
This module chooses and resolves a turn, then publishes the result back to Ankimon.
"""

import copy
import random
from typing import Union

from ..poke_engine import constants
from ..poke_engine.battle import Move
from ..poke_engine.helpers import normalize_name
from ..poke_engine.objects import Pokemon, State, StateMutator
from ..pyobj.error_handler import show_warning_with_traceback
from ..services import services
from ..functions import ramping_moves
from .patches.moves import (
    CALLER_MOVES,
    ME_FIRST,
    NATURE_POWER,
    _all_state_instructions,
    _resolve_called_move,
    _resolve_me_first_move,
    review_blocks_ohko,
)
from .battle_state import prepare_battle_state
from .battle_state import diff_states
from .ankimon_mechanics import _review_damage_fallback
from .patches.conditions import _track_paradox_field_changes
from .move_tracking import (
    _ACTED,
    _ALL_MOVE_MARKERS,
    _MOVE_MARKERS,
    _MOVE_OUTCOME,
    _NATURE_POWER_CALLED,
    _SLEEP_TALK_WOKE,
    _move_landed,
    _move_outcomes,
    _track_move,
    _track_move_outcomes,
    _track_user_move,
)
from .patches import abilities as battle_abilities

ankimon_tracker_obj = None
settings_obj = None

def simulate_battle_with_poke_engine(
    main_pokemon: Pokemon,
    enemy_pokemon: Pokemon,
    main_move: str,
    enemy_move: str,
    mutator_full_reset: int,
    state: Union[State, None] = None,
    review_grade=None,
    track_move=None,
    me_first_copy_source=None,
):
    """
    Simulates a battle between two Pokémon using the poke-engine if available.
    The function selects the Pokémon moves (either provided or random), handles state changes,
    and applies battle instructions based on the current battle state. The function then
    computes and returns the battle results, including damage dealt, missed moves,
    and the updated battle state.

    Args:
        main_pokemon (Pokemon): The user's active Pokémon.
        enemy_pokemon (Pokemon): The opponent's active Pokémon.
        main_move (str or None): The move chosen by the user's Pokémon. If None, a random move will be selected.
        enemy_move (str or None): The move chosen by the opponent's Pokémon. If None, a random move will be selected.
        mutator_full_reset (int): 0 continues the battle, 1 starts a new encounter,
            and COMPANION_SWITCH replaces only the active companion.
        state (State): The current battle state, including the Pokémon's stats and field conditions.
        review_grade (str or None): Actual grade on the card that triggers this turn.
        track_move (str or None): A move whose use this turn should be reported
            (``battle_info["user_move_used" / "user_move_hit" / "user_move_landed"]``).
            Only arms the engine markers when the player actually chose it.
        me_first_copy_source (str or None): A move from the opponent's moveset for
            Me First to copy when the opponent's action is suppressed (it uses
            Splash on a correct answer). See sample_me_first_copy_source.

    Returns:
        tuple: A tuple containing:
            - battle_info (dict): A dictionary with the battle header and instructions for each Pokémon move.
            - new_state (State): The updated battle state after the battle simulation.
            - dmg_from_enemy_move (int): The damage dealt to the user's Pokémon by the enemy.
            - dmg_from_user_move (int): The damage dealt to the enemy's Pokémon by the user.
            - mutator_full_reset (int): The flag indicating if the battle state was reset.

    Raises:
        Exception: If any unexpected error occurs during the simulation, the traceback will be printed.

    Notes:
        - If no moves are provided for the Pokémon, a random move is selected.
        - The outcome of the battle is determined based on probability, with weights reflecting typical battle mechanics.
        - The function prints a summary of the battle result, including damage dealt and whether any moves missed.
        - The state mutator is applied to update the battle state after the moves are resolved.
    """

    # If no move is provided, use a random move
    if main_move is None and main_pokemon.attacks:
        main_move = random.choice(main_pokemon.attacks)
    if enemy_move is None and enemy_pokemon.attacks:
        enemy_move = random.choice(enemy_pokemon.attacks)
    if not main_move:
        main_move = "Splash"
    if not enemy_move:
        enemy_move = "Splash"

    try:
        main_move_normalized = normalize_name(main_move)
        enemy_move_normalized = normalize_name(enemy_move)

        # Store only the chosen outcome
        battle_header = {
            "user": {
                "name": main_pokemon.name,
                "level": main_pokemon.level,
                "move": main_move,
            },
            "opponent": {
                "name": enemy_pokemon.name,
                "level": enemy_pokemon.level,
                "move": enemy_move,
            },
        }

        entry_changes = []
        state = prepare_battle_state(
            main_pokemon, enemy_pokemon, state, mutator_full_reset, entry_changes
        )
        # A status an ability shook off on entry has to end on the Pokémon as well,
        # which follows the turn's instructions.
        entry_cures = [
            [constants.MUTATOR_REMOVE_STATUS, change["key"].split(".")[0], change["before"]]
            for change in entry_changes
            if change["key"].endswith(".active.status") and change["after"] is None
        ]
        mutator = StateMutator(state)
        _track_paradox_field_changes(mutator)

        if settings_obj and settings_obj.get("battle.review_based_damage"):
            mutator.review_based_damage_multiplier = (
                ankimon_tracker_obj.multiplier
                if (ankimon_tracker_obj and hasattr(ankimon_tracker_obj, "multiplier"))
                else 1.0
            )

        if state.opponent.active.hp == 0:
            main_move = "Splash"
            enemy_move = "Splash"
            main_move_normalized = normalize_name(main_move)
            enemy_move_normalized = normalize_name(enemy_move)

        # Get all possible outcomes
        mutator.block_player_ohko = review_blocks_ohko(review_grade)
        # After the Splash override above: a move swapped out is never used.
        tracking = (
            track_move is not None
            and normalize_name(track_move) == main_move_normalized
        )
        if tracking:
            _track_user_move(mutator, main_move_normalized)
        _track_move_outcomes(mutator)
        me_first_copy = _resolve_me_first_move(
            state, main_move_normalized, enemy_move_normalized, me_first_copy_source
        )
        user_called = me_first_copy or (
            None
            if main_move_normalized == NATURE_POWER
            else _resolve_called_move(
                state,
                main_move_normalized,
                constants.USER,
                attacks=getattr(main_pokemon, "attacks", None),
            )
        )
        enemy_called = (
            None
            if enemy_move_normalized == NATURE_POWER
            else _resolve_called_move(
                state,
                enemy_move_normalized,
                constants.OPPONENT,
                attacks=getattr(enemy_pokemon, "attacks", None),
            )
        )
        # Record the attack that ran for successive-hit power and lock-in.
        # Keep the selection separate for announcements and evolution counters.
        turn_moves = {
            constants.USER: (
                user_called[constants.ID] if user_called else main_move_normalized
            ),
            constants.OPPONENT: (
                enemy_called[constants.ID] if enemy_called else enemy_move_normalized
            ),
        }
        for side, move_id in turn_moves.items():
            if move_id in ramping_moves.RAMPING_MOVES:
                _track_move(mutator, side, move_id)
        if (
            user_called is None
            and enemy_called is None
            and main_move_normalized != NATURE_POWER
            and enemy_move_normalized != NATURE_POWER
        ):
            from . import get_all_state_instructions
            transpose_instructions = get_all_state_instructions(
                mutator, main_move_normalized, enemy_move_normalized
            )
        else:
            transpose_instructions = _all_state_instructions(
                mutator,
                main_move_normalized,
                enemy_move_normalized,
                user_called,
                enemy_called,
            )

        # Randomly select ONE outcome from possible outcomes, using probability weights for the outcomes in actual Pokemon battles
        # e.g. if P(outcome 1):P(outcome 2) = 20% : 80%, then 20% chance to pick outcome 1 (picks randomly)
        weights = [outcome.percentage for outcome in transpose_instructions]
        chosen_outcome = random.choices(transpose_instructions, weights=weights, k=1)[0]
        sleep_talk_woke = {
            instr[1]
            for instr in chosen_outcome.instructions
            if instr[0] == _SLEEP_TALK_WOKE
        }
        nature_power_called = {
            instr[1]: instr[2]
            for instr in chosen_outcome.instructions
            if instr[0] == _NATURE_POWER_CALLED
        }
        for side, called_id in nature_power_called.items():
            turn_moves[side] = called_id
        if constants.USER in sleep_talk_woke:
            turn_moves[constants.USER] = main_move_normalized
        if constants.OPPONENT in sleep_talk_woke:
            turn_moves[constants.OPPONENT] = enemy_move_normalized
        turn_result = {
            side: (
                move_id,
                *(
                    marker in chosen_outcome.instructions
                    for marker in _MOVE_MARKERS[side]
                ),
            )
            for side, move_id in turn_moves.items()
        }
        user_move_used = user_move_hit = False
        if tracking:
            _, user_move_used, user_move_hit = turn_result[constants.USER]
        move_outcomes = _move_outcomes(chosen_outcome.instructions)
        acted = {
            side: marker in chosen_outcome.instructions
            for side, marker in _ACTED.items()
        }
        chosen_outcome.instructions = [
            instr
            for instr in chosen_outcome.instructions
            if instr not in _ALL_MOVE_MARKERS
            and instr not in _ACTED.values()
            and instr[0] not in (_MOVE_OUTCOME, _SLEEP_TALK_WOKE, _NATURE_POWER_CALLED)
        ]

        instrs = chosen_outcome.instructions
        if not getattr(mutator, "curse_turn_resolved", False):
            instrs = _review_damage_fallback(mutator, instrs)

        user_hp_before = int(state.user.active.hp)
        opponent_hp_before = int(state.opponent.active.hp)

        # Capture the per-key state changes (before/after applying instructions)
        # so the reviewer HUD can render what happened this turn — returned below
        # as ``battle_info_changes`` and consumed by battle_loop.
        state_before = copy.deepcopy(mutator.state)
        mutator.apply(instrs)
        # Recovery can produce fractional HP (e.g. half of an odd maximum).
        # Publish the integer health used by saves and the HUD into the cached
        # engine state too, so the next turn cannot resurrect a lost fraction.
        # Keep native instructions and within-turn calculations unchanged.
        for side in (mutator.state.user, mutator.state.opponent):
            side.active.hp = max(0, min(int(side.active.hp), int(side.active.maxhp)))
        state_after = mutator.state
        battle_info_changes = diff_states(
            state_before, state_after, changes=entry_changes
        )
        # After the diff, so the counters never read as a change to report.
        user_caller = (
            ME_FIRST
            if me_first_copy
            else (
                main_move_normalized
                if user_called and constants.USER not in sleep_talk_woke
                else None
            )
        )
        ramping_moves.record_turn(mutator.state, turn_result, user_caller=user_caller)

        # Save changes from State to Pokemon objects (enhanced for volatile status)
        main_pokemon.hp = state.user.active.hp
        main_pokemon.current_hp = state.user.active.hp
        enemy_pokemon.hp = state.opponent.active.hp
        enemy_pokemon.current_hp = state.opponent.active.hp

        main_pokemon.stat_stages = {
            "atk": state.user.active.attack_boost,
            "def": state.user.active.defense_boost,
            "spa": state.user.active.special_attack_boost,
            "spd": state.user.active.special_defense_boost,
            "spe": state.user.active.speed_boost,
            "accuracy": state.user.active.accuracy_boost,
            "evasion": state.user.active.evasion_boost,
        }

        # Save volatile status from poke-engine state to Pokemon object - NEW
        if hasattr(state.user.active, "volatile_status"):
            main_pokemon.volatile_status = state.user.active.volatile_status.copy()
        elif not hasattr(main_pokemon, "volatile_status"):
            main_pokemon.volatile_status = set()

        # Same for enemy Pokemon
        enemy_pokemon.stat_stages = {
            "atk": state.opponent.active.attack_boost,
            "def": state.opponent.active.defense_boost,
            "spa": state.opponent.active.special_attack_boost,
            "spd": state.opponent.active.special_defense_boost,
            "spe": state.opponent.active.speed_boost,
            "accuracy": state.opponent.active.accuracy_boost,
            "evasion": state.opponent.active.evasion_boost,
        }

        # Save volatile status for enemy - NEW
        if hasattr(state.opponent.active, "volatile_status"):
            enemy_pokemon.volatile_status = state.opponent.active.volatile_status.copy()
        elif not hasattr(enemy_pokemon, "volatile_status"):
            enemy_pokemon.volatile_status = set()

        new_state = copy.deepcopy(state)

        mutator_full_reset = (
            0  # preserve battle state - until something else changes this value
        )

        user_hp_after = int(new_state.user.active.hp)
        opponent_hp_after = int(new_state.opponent.active.hp)

        dmg_from_user_move = int(opponent_hp_before - opponent_hp_after)
        dmg_from_enemy_move = int(user_hp_before - user_hp_after)

        # Reference to the founder and creator of Ankimon, Unlucky-life.
        # Unlucky, we are very proud of you for your work. You are a legend.
        # It's been a pleasure being part of this journey. -- h0tp (and friends)

        if int(chosen_outcome.percentage) == 0:
            unlucky_life = 1
        else:
            unlucky_life = int(chosen_outcome.percentage)

        # On a serious note, the function above is the CHANCE that the chosen_outcome was picked out of ALL
        # the choices in transpose_instructions, based on factors like accuracy rate, the chance to
        # inflict a certain status (like sleep or paralyze), etc.

        battle_effects = entry_cures
        for instr in instrs:
            battle_effects.append(list(instr))  # Convert tuples to lists

        battle_info = {
            "battle_header": battle_header,
            "instructions": battle_effects,
            # The player's move as actually resolved (Splash when the target was
            # already down), and, when it was tracked, whether it was used this
            # turn, whether it hit, and whether it landed (a hit for a damaging
            # move, a use for a status move).
            "user_move": main_move_normalized,
            "user_move_used": user_move_used,
            "user_move_hit": user_move_hit,
            "user_move_landed": tracking
            and _move_landed(main_move_normalized, user_move_used, user_move_hit),
            # Why a strike did nothing, keyed by the side that attacked:
            # MOVE_MISSED, MOVE_PROTECTED or MOVE_HIT_SUBSTITUTE.
            "move_outcomes": move_outcomes,
            # Per side, whether it acted rather than being stopped by full
            # paralysis, sleep, freeze or a flinch.
            "acted": acted,
            "state": new_state,
        }
        if main_move_normalized == ME_FIRST:
            # The attack Me First copied, or None when it failed.
            battle_info["me_first_copied"] = (
                me_first_copy[constants.ID] if me_first_copy is not None else None
            )
        called_moves = {}
        if main_move_normalized in CALLER_MOVES:
            called_moves[constants.USER] = (
                nature_power_called.get(constants.USER)
                if main_move_normalized == NATURE_POWER
                else (
                    user_called[constants.ID]
                    if user_called is not None and constants.USER not in sleep_talk_woke
                    else None
                )
            )
        if enemy_move_normalized in CALLER_MOVES:
            called_moves[constants.OPPONENT] = (
                nature_power_called.get(constants.OPPONENT)
                if enemy_move_normalized == NATURE_POWER
                else (
                    enemy_called[constants.ID]
                    if enemy_called is not None
                    and constants.OPPONENT not in sleep_talk_woke
                    else None
                )
            )
        if called_moves:
            battle_info["called_moves"] = called_moves

        return (
            battle_info,
            new_state,
            dmg_from_enemy_move,
            dmg_from_user_move,
            mutator_full_reset,
            battle_info_changes,
        )

    except Exception as e:
        show_warning_with_traceback(exception=e, message="Error simulating battle:")
