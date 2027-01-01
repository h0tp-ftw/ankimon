"""
Public entry points for Ankimon's poke-engine integration.
Use these exports from other Ankimon modules instead of reaching into patch files.
"""

from . import patch_registry
import random
from ..poke_engine.find_state_instructions import get_all_state_instructions
from ..poke_engine import constants
from ..poke_engine.helpers import normalize_name
from ..poke_engine.objects import Pokemon, Side, State, StateMutator
from .battle import simulate_battle_with_poke_engine
from .battle_state import (
    COMPANION_SWITCH,
    _AnkimonEngineState,
    clear_active_pokemon_confusion,
    clear_active_pokemon_status,
    current_wild_types,
    diff_states,
    locked_in_moves,
    pending_two_turn_moves,
    prepare_battle_state,
    reset_side,
    reset_stat_boosts,
    switch_out_ability,
    sync_active_pokemon_hp,
    sync_active_pokemon_item,
    sync_active_pokemon_stats,
    round_interrupts_status_rest,
)
from .ankimon_mechanics import (
    BattleItemMatch,
    battle_item_matchups,
    move_learning_data,
)
from .patches.abilities import _apply_entry_ability
from .patches.conditions import _track_paradox_field_changes
from .patches.items import _apply_entry_item
from .battle_state import _apply_switch_in_effects
from .patches.moves import (
    ME_FIRST,
    _ME_FIRST_BOOST_KEY,
    _MUST_RECHARGE,
    _all_state_instructions,
    _install_recharge_moves,
    _is_live_recharging,
    _me_first_can_copy,
    _recharge_move_ids,
    _recharge_volatile_for,
    _resolve_me_first_move,
    move_hit_probability,
    review_blocks_ohko,
    _scale_review_damage as review_scaled_damage,
    sample_me_first_copy_source,
    substitute_absorbs_hit,
)
from .pokemon_conversion import is_engine_move, is_engine_type
from .move_tracking import (
    MOVE_MISSED,
    MOVE_PROTECTED,
    MOVE_HIT_SUBSTITUTE,
    _ACTED,
    _ALL_MOVE_MARKERS,
    _charging_turn,
    _MOVE_MARKERS,
    _MOVE_OUTCOME,
    _TRACKED_MOVES,
    _USER_MOVE_HIT,
    _USER_MOVE_MARKERS,
    _USER_MOVE_USED,
    _OPPONENT_MOVE_HIT,
    _OPPONENT_MOVE_USED,
    _track_user_move,
    _track_move_outcomes,
)
