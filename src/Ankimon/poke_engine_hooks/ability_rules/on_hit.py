"""What a Pokémon's ability does when an opposing move reaches it.

Rattled and Cotton Down act when their holder is hit. Flash Fire and Wind
Rider turn the move away instead and gain from it, and Wind Rider also gains
from any use of Tailwind.

The engine's Cotton Down handler writes a Speed drop into every move the
holder is hit by, status moves included, and the engine reads that part of a
move only when it has no secondary effect. Rattled has no handler, and neither
has what Flash Fire and Wind Rider gain from a move they turn away. This
module reads each move after the engine resolved it instead.
"""

from ...poke_engine import constants, find_state_instructions, instruction_generator
from ...poke_engine.special_effects.abilities import modify_attack_against
from ...poke_engine.special_effects.abilities import modify_attack_being_used
from ..move_tracking import _defender_guard
from .layering import layer, strike_start
from .stat_stages import caused_by, through_contrary
from .suppression import aims_at_holder, effective_ability

_OPPOSITE = instruction_generator.opposite_side
_ACTIVE = instruction_generator.get_side_from_state
_SIDES = (constants.USER, constants.OPPONENT)
#: The instruction that starts Tailwind, on either side.
_TAILWIND_STARTED = tuple(
    (constants.MUTATOR_SIDE_START, side, constants.TAILWIND) for side in _SIDES
)
_WIND = "wind"
_FLASH_FIRE = "flashfire"
_WIND_RIDER = "windrider"
_COTTON_DOWN = "cottondown"
_RATTLED_BY = frozenset({"dark", "bug", "ghost"})


def _active_with_ability(state, side):
    """The active Pokémon on ``side`` and its ability as the engine may act on it."""
    pokemon = _ACTIVE(state, side).active
    return pokemon, effective_ability(pokemon, _ACTIVE(state, _OPPOSITE[side]).active)


def turned_away_by(ability, attacking_move):
    """Whether ``ability`` turns an aimed ``attacking_move`` away."""
    if not aims_at_holder(attacking_move):
        return False
    if ability == _FLASH_FIRE:
        return attacking_move.get(constants.TYPE) == "fire"
    return ability == _WIND_RIDER and _WIND in (attacking_move.get(constants.FLAGS) or {})


def _absorbs_wind(attacking_move, attacking_pokemon, defending_pokemon):
    """Wind Rider: a damaging wind move aimed at the holder deals nothing and
    raises the holder's Attack instead, the way the engine's own immunities do
    (see its ``wellbakedbody``). The engine then applies the raise like any
    other a move carries.
    """
    if (
        _WIND in attacking_move[constants.FLAGS]
        and attacking_move[constants.CATEGORY] in constants.DAMAGING_CATEGORIES
        and aims_at_holder(attacking_move)
    ):
        attacking_move = attacking_move.copy()
        attacking_move[constants.BASE_POWER] = 0
        attacking_move[constants.STATUS] = None
        attacking_move[constants.SECONDARY] = None
        attacking_move[constants.CATEGORY] = constants.STATUS
        attacking_move[constants.BOOSTS] = {constants.ATTACK: 1}
    return attacking_move


# --- What a move makes the holder gain: (side, causing side, change) triples ---


def _turned_away_gain(target, side, ability):
    """What the holder gains from a move its ability turned away: Flash Fire's
    boost, or Wind Rider's Attack."""
    if ability == _FLASH_FIRE:
        if _FLASH_FIRE in target.volatile_status:
            return None
        return (constants.MUTATOR_APPLY_VOLATILE_STATUS, side, _FLASH_FIRE)
    return {constants.ATTACK: 1}


def _hit_gain(state, holder, damage, attacking_move):
    """What the holder gains from this strike.

    One that lands for nothing is a move Flash Fire turned away, on a branch
    the engine has frozen: only an instruction can be added there.
    """
    target, ability = _active_with_ability(state, holder)
    if not damage:
        if not turned_away_by(ability, attacking_move):
            return []
        gain = _turned_away_gain(target, holder, ability)
        return [(holder, holder, gain)] if gain else []
    if ability == _COTTON_DOWN:
        # The attacker loses Speed even when the holder has just fainted.
        return [(_OPPOSITE[holder], holder, {constants.SPEED: -1})]
    rattled = (
        ability == "rattled"
        and target.hp > 0
        and attacking_move.get(constants.TYPE) in _RATTLED_BY
    )
    return [(holder, holder, {constants.SPEED: 1})] if rattled else []


def _status_move_gain(state, defender, attacking_move):
    """A status move the holder's ability turns away: Will-O-Wisp for Flash
    Fire, a wind move for Wind Rider."""
    target, ability = _active_with_ability(state, defender)
    if not turned_away_by(ability, attacking_move):
        return []
    gain = _turned_away_gain(target, defender, ability)
    return [(defender, defender, gain)] if gain else []


def _tailwind_gain(state, side):
    """Tailwind raises the Attack of every Wind Rider holder, on either side."""
    holder, ability = _active_with_ability(state, side)
    if ability == _WIND_RIDER and holder.hp > 0:
        return [(side, side, {constants.ATTACK: 1})]
    return []


def _in_state(mutator, outcome, read):
    """``read`` on the state ``outcome`` leaves, put back afterwards."""
    mutator.apply(outcome.instructions)
    try:
        return read(mutator.state)
    finally:
        mutator.reverse(outcome.instructions)


def _add(mutator, outcome, side, source, gain):
    """Add one ``gain`` for ``side`` to ``outcome``.

    Stat stages go through the engine's stat-stage generator, so Simple, Clear
    Body and Mirror Armor treat them like any other change.
    """
    if not isinstance(gain, dict):
        if gain not in outcome.instructions:
            outcome.add_instruction(gain)
        return [outcome]
    sides = instruction_generator.get_side_from_state
    stages = through_contrary(
        gain, sides(mutator.state, source).active, sides(mutator.state, side).active
    )
    with caused_by(source):
        return instruction_generator.get_instructions_from_boosts(
            mutator, side, stages, True, outcome
        )


def _with_gains(mutator, outcome, gains):
    branches = [outcome]
    for side, source, gain in gains:
        branches = [
            new for branch in branches for new in _add(mutator, branch, side, source, gain)
        ]
    return branches


def _after_hit(mutator, holder, damage, attacking_move, results, landed, guard):
    """Add the holder's reaction to ``landed``, the outcome where the strike
    reached it.

    Every other outcome is a copy on which the attacker did not act or the
    move missed. ``guard`` is what stood in front of the holder before the
    strike: a Substitute this hit breaks is removed by the strike itself, and
    the reaction must still know it was up.
    """
    out = []
    for outcome in results:
        if outcome is not landed:
            out.append(outcome)
        elif guard:
            # Protect or a Substitute stopped the move before any ability could act on it.
            out.append(outcome)
        else:
            gains = _in_state(
                mutator, outcome, lambda s: _hit_gain(s, holder, damage, attacking_move)
            )
            out.extend(_with_gains(mutator, outcome, gains))
    return out


def _after_move(mutator, defender, attacking_move, outcomes, landed, start):
    """A status move the holder's ability turned away, and any use of Tailwind."""
    status = attacking_move.get(constants.CATEGORY) == constants.STATUS and aims_at_holder(
        attacking_move
    )
    out = []
    for outcome in outcomes:
        gains = []
        if (
            status
            and outcome is landed
            # A frozen branch is a move that never ran: an attacker flinched or
            # is too feeble to move, and its aim turns nothing away.
            and not outcome.frozen
            and not _defender_guard(mutator, defender, attacking_move, outcome)
        ):
            gains += _in_state(
                mutator, outcome, lambda s: _status_move_gain(s, defender, attacking_move)
            )
        if any(step[:3] in _TAILWIND_STARTED for step in outcome.instructions[start:]):
            for side in _SIDES:
                gains += _in_state(
                    mutator, outcome, lambda s, side=side: _tailwind_gain(s, side)
                )
        out.extend(_with_gains(mutator, outcome, gains) if gains else [outcome])
    return out


# --- Engine wrappers ---------------------------------------------------------------


def _damage(original):
    def get_instructions_from_damage(
        mutator, defender, damage, accuracy, attacking_move, instruction
    ):
        acting = strike_start(instruction) is not None
        # What stands in front of the defender before the strike: the engine
        # adds a broken Substitute's removal to the outcome, which would hide
        # it from the reaction below.
        guard = (
            _defender_guard(mutator, defender, attacking_move, instruction)
            if acting
            else None
        )
        results = original(mutator, defender, damage, accuracy, attacking_move, instruction)
        if acting and damage is not None:
            results = _after_hit(
                mutator, defender, damage, attacking_move, results, instruction, guard
            )
        return results

    return get_instructions_from_damage


def _action(original):
    def resolve(
        mutator, attacking_move, defending_move, attacker, defender, first_move, instructions
    ):
        start = len(instructions.instructions)
        outcomes = original(
            mutator, attacking_move, defending_move, attacker, defender, first_move, instructions
        )
        if constants.SWITCH_STRING in attacking_move:
            return outcomes
        return _after_move(mutator, defender, attacking_move, outcomes, instructions, start)

    return resolve


def install():
    # Cotton Down's own handler and Wind Rider's are replaced by this module.
    modify_attack_against.ability_lookup.update(windrider=_absorbs_wind)
    modify_attack_against.ability_lookup.pop(_COTTON_DOWN, None)
    modify_attack_being_used.ability_lookup.pop(_WIND_RIDER, None)
    layer(instruction_generator, "get_instructions_from_damage", "on_hit", _damage)
    layer(find_state_instructions, "get_state_instructions_from_move", "on_hit", _action)
