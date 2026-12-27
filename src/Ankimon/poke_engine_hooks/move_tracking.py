"""
Track which moves are used and how they resolve during a simulated turn.
These small markers let Ankimon tell move misses, Protect, Substitute, and landed hits apart.
"""

from ..poke_engine import constants, instruction_generator

_USER_MOVE_USED = ("_ankimon_user_move_used",)
_USER_MOVE_HIT = ("_ankimon_user_move_hit",)
_USER_MOVE_MARKERS = (_USER_MOVE_USED, _USER_MOVE_HIT)
_OPPONENT_MOVE_USED = ("_ankimon_opponent_move_used",)
_OPPONENT_MOVE_HIT = ("_ankimon_opponent_move_hit",)
_MOVE_MARKERS = {
    constants.USER: _USER_MOVE_MARKERS,
    constants.OPPONENT: (_OPPONENT_MOVE_USED, _OPPONENT_MOVE_HIT),
}
_ALL_MOVE_MARKERS = _MOVE_MARKERS[constants.USER] + _MOVE_MARKERS[constants.OPPONENT]
_TRACKED_MOVES = "_ankimon_tracked_moves"

_MOVE_OUTCOME = "_ankimon_move_outcome"
MOVE_MISSED = "missed"
MOVE_PROTECTED = "protected"
MOVE_HIT_SUBSTITUTE = "substitute"

_ACTED = {
    constants.USER: ("_ankimon_user_acted",),
    constants.OPPONENT: ("_ankimon_opponent_acted",),
}

# Marks an unfrozen damaging strike for recharge moves (including Substitute hits,
# Endure at 1 HP where MUTATOR_DAMAGE is stripped, and 1-damage vs full-HP Sturdy).
# Armed per resolve_move call by ``_install_recharge_moves`` and stripped immediately
# after inspection so callers never see it.
_RECHARGE_HIT = "_ankimon_recharge_hit"
_RECHARGE_HIT_MARKERS = {
    constants.USER: (_RECHARGE_HIT, constants.USER),
    constants.OPPONENT: (_RECHARGE_HIT, constants.OPPONENT),
}


def _tracks_recharge_hits(mutator):
    apply_instructions = getattr(mutator, "apply_instructions", None)
    return isinstance(apply_instructions, dict) and _RECHARGE_HIT in apply_instructions


def _no_state_change(*_args):
    return None


def _track_move(mutator, side, move_id):
    """Mark, per branch, whether ``side`` uses ``move_id`` and whether it hits."""
    setattr(
        mutator, _TRACKED_MOVES, {**getattr(mutator, _TRACKED_MOVES, {}), side: move_id}
    )
    for (opcode,) in _MOVE_MARKERS[side]:
        mutator.apply_instructions[opcode] = _no_state_change
        mutator.reverse_instructions[opcode] = _no_state_change


def _track_user_move(mutator, move_id):
    _track_move(mutator, constants.USER, move_id)


def _is_tracked_move(mutator, side, move):
    tracked = getattr(mutator, _TRACKED_MOVES, {}).get(side)
    return (
        tracked is not None
        and isinstance(move, dict)
        and move.get(constants.ID) == tracked
    )


def _charging_turn(move):
    """``update_attacking_move`` turns a two-turn move's first turn into a status move."""
    return (
        constants.CHARGE in move.get(constants.FLAGS, {})
        and move.get(constants.CATEGORY) == constants.STATUS
        and move.get(constants.VOLATILE_STATUS) == move.get(constants.ID)
    )


def _mark_unfrozen(outcomes, marker):
    for outcome in outcomes:
        if not outcome.frozen:
            outcome.add_instruction(marker)


def _move_landed(move_id, used, hit):
    """Whether the player's move landed: a damaging move hit, a status move ran."""
    from ..poke_engine.data import all_move_json

    move = all_move_json.get(move_id) or {}
    if move.get(constants.CATEGORY) in constants.DAMAGING_CATEGORIES:
        return hit
    return used


def _track_move_outcomes(mutator):
    """Have this mutator's simulated strikes record a miss, Protect or Substitute,
    and whether each side acted."""
    for opcode in (_MOVE_OUTCOME, *(marker[0] for marker in _ACTED.values())):
        mutator.apply_instructions[opcode] = _no_state_change
        mutator.reverse_instructions[opcode] = _no_state_change


def _tracks_move_outcomes(mutator):
    apply_instructions = getattr(mutator, "apply_instructions", None)
    return isinstance(apply_instructions, dict) and _MOVE_OUTCOME in apply_instructions


def _defender_guard(mutator, defender, attacking_move, instruction):
    """What stands in front of the defender for this strike: Protect, a Substitute, or None.

    Both are the engine's own tests (``get_state_instructions_from_move`` for Protect,
    ``get_instructions_from_damage`` for a Substitute), read from the state that call
    works on: the turn so far applied, then put back exactly as found. Protect is
    checked from the target's state rather than from ``accuracy is False``, which
    the engine also uses for Soundproof and Armor Tail; the game does not say
    "protected itself" for those.
    """
    flags = attacking_move.get(constants.FLAGS, {})
    attacker = instruction_generator.opposite_side[defender]
    mutator.apply(instruction.instructions)
    try:
        attacking = instruction_generator.get_side_from_state(
            mutator.state, attacker
        ).active
        defending = instruction_generator.get_side_from_state(
            mutator.state, defender
        ).active
        if (
            constants.PROTECT in flags
            and any(
                vs in constants.PROTECT_VOLATILE_STATUSES
                for vs in defending.volatile_status
            )
            and not (attacking.ability == "unseenfist" and constants.CONTACT in flags)
        ):
            return MOVE_PROTECTED
        if (
            constants.SUBSTITUTE in defending.volatile_status
            and constants.SOUND not in flags
            and attacking.ability != "infiltrator"
        ):
            return MOVE_HIT_SUBSTITUTE
        return None
    finally:
        mutator.reverse(instruction.instructions)


def _mark_move_outcomes(defender, accuracy, damage, instruction, guard, results):
    """Tag each branch of one strike with why it did no damage, if it did none.

    The engine resolves a strike in place: the branch where it hits is
    ``instruction`` itself, and the branch where it misses is a frozen copy.

      * Protected: every branch, which is all frozen. A protected OHKO move has
        damage 0, so the engine returns ``instruction`` itself, frozen, rather
        than a miss copy.
      * Otherwise damage 0 is an immunity, which the engine never rolls: no mark.
      * A Substitute is marked on the hit branch.
      * A frozen copy is a miss, unless accuracy was ``False`` (blocked by an
        ability such as Soundproof) or a numeric 0 (a move that fails on its own,
        such as Sucker Punch into a status move).
    """
    attacker = instruction_generator.opposite_side[defender]
    for outcome in results:
        if guard == MOVE_PROTECTED:
            kind = MOVE_PROTECTED if outcome.frozen else None
        elif damage == 0:
            kind = None
        elif outcome is instruction:
            kind = guard
        elif not outcome.frozen or accuracy is False:
            kind = None
        elif accuracy is True or accuracy:
            kind = MOVE_MISSED
        else:
            kind = None
        if kind is not None:
            outcome.add_instruction((_MOVE_OUTCOME, attacker, kind))


def _move_outcomes(instructions):
    """The first outcome marker per attacking side, e.g. ``{"user": "missed"}``."""
    outcomes = {}
    for instr in instructions:
        if instr[0] == _MOVE_OUTCOME:
            outcomes.setdefault(instr[1], instr[2])
    return outcomes
