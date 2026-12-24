"""What a Pokémon's ability does when an opposing move reaches it.

Rattled, Cotton Down and Tangling Hair act when their holder is hit. Volt Absorb,
Flash Fire, Wind Rider and their like turn the move away instead and gain from it,
and Wind Rider also gains from a Tailwind on its own side, as it starts or as its
holder enters.

The engine's Cotton Down and Tangling Hair handlers write a Speed drop into the
attacker's own move, where it passes for one the attacker causes itself, and the
engine reads that part of a move only when it has no secondary effect. Rattled
has no handler. Those of the abilities that turn a move away write what the holder
gains into the move, and leave most of what else it does in there: Thunder Wave
healed a Volt Absorb holder and paralysed it. This module adds what the holder's
ability does where the engine resolves the move instead.

The engine folds the hits of a multi-hit move into one strike. Rattled, Cotton
Down and Tangling Hair react to each of them.
"""

import math

from ...poke_engine import (
    constants,
    damage_calculator,
    instruction_generator,
)
from ...poke_engine.special_effects.abilities import modify_attack_against
from ...poke_engine.special_effects.abilities import modify_attack_being_used
from ...poke_engine.special_effects.abilities import on_switch_in
from ..move_tracking import MOVE_PROTECTED, _defender_guard
from .layering import layer, strike_start
from .stat_stages import caused_by, through_contrary
from .suppression import aims_at_holder, charges_first, effective_ability, effective_item

_OPPOSITE = instruction_generator.opposite_side
_ACTIVE = instruction_generator.get_side_from_state
_WIND = "wind"
_FLASH_FIRE = "flashfire"
_WIND_RIDER = "windrider"
_COTTON_DOWN = "cottondown"
_RATTLED = "rattled"
_TANGLING_HAIR = "tanglinghair"
#: The engine evens out the HP by making the move an attack, but it hits nothing.
_PAIN_SPLIT = "painsplit"
_HIT_REACTIONS = frozenset({_COTTON_DOWN, _RATTLED, _TANGLING_HAIR})
_RATTLED_BY = frozenset({"dark", "bug", "ghost"})
#: The type of move each of these turns away. Wind Rider goes by the move's flag.
_TURNS_AWAY = {
    "dryskin": "water",
    "eartheater": "ground",
    _FLASH_FIRE: "fire",
    "lightningrod": "electric",
    "motordrive": "electric",
    "sapsipper": "grass",
    "stormdrain": "water",
    "voltabsorb": "electric",
    "waterabsorb": "water",
    "wellbakedbody": "fire",
}
#: What some of them raise. Flash Fire powers its holder up, and the rest heal it.
_RAISES = {
    "lightningrod": {constants.SPECIAL_ATTACK: 1},
    "motordrive": {constants.SPEED: 1},
    "sapsipper": {constants.ATTACK: 1},
    "stormdrain": {constants.SPECIAL_ATTACK: 1},
    "wellbakedbody": {constants.DEFENSE: 2},
    _WIND_RIDER: {constants.ATTACK: 1},
}
#: Moves that cost their user HP whether or not they do anything.
_PAID_ANYWAY = frozenset({"explosion", "mindblown", "selfdestruct"})
#: Set on a move the holder's ability turned away, to that ability.
_TURNED_AWAY = "_ankimon_turned_away_by"


def _active_with_ability(state, side):
    """The active Pokémon on ``side`` and its ability as the engine may act on it."""
    pokemon = _ACTIVE(state, side).active
    return pokemon, effective_ability(pokemon, _ACTIVE(state, _OPPOSITE[side]).active)


def turns_away(attacking_move, attacking_pokemon, defending_pokemon):
    """Volt Absorb, Flash Fire, Wind Rider and their like: the move does nothing to
    the holder, hit or miss.

    What is left has neither power nor effects, and is marked for ``_running``
    to recognise where the move is actually used.
    """
    ability = defending_pokemon.ability
    flags = attacking_move[constants.FLAGS]
    turned = (
        _WIND in flags
        if ability == _WIND_RIDER
        else attacking_move[constants.TYPE] == _TURNS_AWAY[ability]
    )
    if (
        not turned
        or not aims_at_holder(attacking_move)
        or charges_first(attacking_move, attacking_pokemon)
    ):
        return attacking_move
    paid = attacking_move[constants.ID] in _PAID_ANYWAY
    return {
        **attacking_move,
        _TURNED_AWAY: ability,
        constants.BASE_POWER: 0,
        constants.ACCURACY: True,
        constants.FLAGS: {k: v for k, v in flags.items() if k != constants.DRAG},
        **dict.fromkeys(
            (
                constants.BOOSTS,
                constants.SECONDARY,
                constants.SIDE_CONDITIONS,
                constants.STATUS,
                constants.VOLATILE_STATUS,
            )
        ),
        constants.HEAL: attacking_move.get(constants.HEAL) if paid else None,
    }


# --- What a move makes the holder gain: (side, causing side, change) triples ---


def _turned_away_gains(state, defender, attacking_move):
    """What the holder gains from a move its ability turned away, and what the move
    costs its user all the same. Nothing if the move could not reach the holder."""
    target = _ACTIVE(state, defender).active
    user = _OPPOSITE[defender]
    attacker = _ACTIVE(state, user).active
    if target.hp <= 0 or not damage_calculator.volatile_status_modifier(
        attacking_move, attacker, target
    ):
        # Fainted, or underground, in the air or vanished by the engine's own rules.
        return []
    gains = []
    if attacking_move[constants.ID] in _PAID_ANYWAY and attacking_move[constants.HEAL]:
        lost, of = attacking_move[constants.HEAL]
        change = max(attacker.maxhp * lost / of, -attacker.hp)
        gains.append((user, user, (constants.MUTATOR_HEAL, user, change)))
    ability = attacking_move[_TURNED_AWAY]
    if ability in _RAISES:
        gains.append((defender, defender, _RAISES[ability]))
    elif ability == _FLASH_FIRE:
        if _FLASH_FIRE not in target.volatile_status:
            boost = (constants.MUTATOR_APPLY_VOLATILE_STATUS, defender, _FLASH_FIRE)
            gains.append((defender, defender, boost))
    elif target.hp < target.maxhp:
        healed = min(target.maxhp / 4, target.maxhp - target.hp)
        gains.append((defender, defender, (constants.MUTATOR_HEAL, defender, healed)))
    return gains


def _hits_landed(attacking_move, striker_ability, damage, hp):
    """How many hits a strike that dealt ``damage`` to ``hp`` stands for.

    A move that hits two to five times counts as three, about its average. The
    hits end with the one that knocks the target out.
    """
    hits = attacking_move.get("multihit") or 1
    if isinstance(hits, (list, tuple)):
        hits = hits[-1] if striker_ability == "skilllink" else 3
    return min(hits, math.ceil(hits * hp / damage))


def _hit_gains(state, holder, attacking_move, hits):
    """What a strike of ``hits`` that landed on the holder makes either side gain."""
    target, ability = _active_with_ability(state, holder)
    if ability not in _HIT_REACTIONS:
        return []
    if ability == _RATTLED:
        if target.hp > 0 and attacking_move.get(constants.TYPE) in _RATTLED_BY:
            return [(holder, holder, {constants.SPEED: hits})]
        return []
    attacker = _OPPOSITE[holder]
    striker = _ACTIVE(state, attacker).active
    if ability == _TANGLING_HAIR and (
        constants.CONTACT not in attacking_move.get(constants.FLAGS, {})
        or effective_item(striker, target) == "protectivepads"
    ):
        return []
    # The attacker loses Speed even when the holder has just fainted.
    return [(attacker, holder, {constants.SPEED: -hits})]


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


# --- Engine wrappers ---------------------------------------------------------------


def _damage(original):
    def get_instructions_from_damage(
        mutator, defender, damage, accuracy, attacking_move, instruction
    ):
        if damage and attacking_move.get(_TURNED_AWAY):
            # Sonic Boom, Super Fang and the like do damage without any power.
            damage = 0
        if (
            not damage
            or attacking_move.get(constants.ID) == _PAIN_SPLIT
            or strike_start(instruction) is None
            or _ACTIVE(mutator.state, defender).active.ability not in _HIT_REACTIONS
        ):
            return original(mutator, defender, damage, accuracy, attacking_move, instruction)
        # What stands in front of the defender before the strike: the engine
        # adds a broken Substitute's removal to the outcome, which would hide
        # it from the reaction below.
        guard = _defender_guard(mutator, defender, attacking_move, instruction)
        hits = _in_state(
            mutator,
            instruction,
            lambda state: _hits_landed(
                attacking_move,
                _active_with_ability(state, _OPPOSITE[defender])[1],
                damage,
                _ACTIVE(state, defender).active.hp,
            ),
        )
        out = []
        for outcome in original(
            mutator, defender, damage, accuracy, attacking_move, instruction
        ):
            # Every outcome but ``instruction`` is a copy on which the move missed.
            if outcome is not instruction or guard:
                out.append(outcome)
                continue
            gains = _in_state(
                mutator,
                outcome,
                lambda state: _hit_gains(state, defender, attacking_move, hits),
            )
            out.extend(_with_gains(mutator, outcome, gains))
        return out

    return get_instructions_from_damage


def _running(original):
    """Where the engine lets a move run: what a move turned away gives the holder.

    The engine gets here with the move as resolved (Splash for a taunted user),
    and not at all for a user that has fainted. The outcomes on which the user
    flinched, slept or was paralysed are frozen.
    """

    def get_instructions_from_statuses_that_freeze_the_state(
        mutator, attacker, defender, move, opponent_move, instruction
    ):
        if not move.get(_TURNED_AWAY):
            return original(mutator, attacker, defender, move, opponent_move, instruction)
        # The ability acts before an immunity of its holder's own does: a Ground type's
        # to Electric moves, a Grass type's to powders, or one from Magnet Rise.
        unhindered = {**move, constants.TYPE: "typeless", constants.FLAGS: {}}
        outcomes = original(
            mutator, attacker, defender, unhindered, opponent_move, instruction
        )
        if (
            instruction.frozen
            or _defender_guard(mutator, defender, move, instruction) == MOVE_PROTECTED
        ):
            return outcomes
        gains = _in_state(
            mutator, instruction, lambda state: _turned_away_gains(state, defender, unhindered)
        )
        out = []
        for outcome in outcomes:
            out.extend(
                _with_gains(mutator, outcome, gains) if outcome is instruction else [outcome]
            )
        return out

    return get_instructions_from_statuses_that_freeze_the_state


def _side_conditions(original):
    def get_instructions_from_side_conditions(
        mutator, attacker_string, side_string, condition, instruction
    ):
        start = len(instruction.instructions)
        outcomes = original(mutator, attacker_string, side_string, condition, instruction)
        if condition != constants.TAILWIND:
            return outcomes
        out = []
        for outcome in outcomes:
            gains = [
                (side, side, {constants.ATTACK: 1})
                for side in _OPPOSITE
                if any(
                    step[:3] == (constants.MUTATOR_SIDE_START, side, constants.TAILWIND)
                    for step in outcome.instructions[start:]
                )
                and _active_with_ability(mutator.state, side)[1] == _WIND_RIDER
            ]
            out.extend(_with_gains(mutator, outcome, gains))
        return out

    return get_instructions_from_side_conditions


def _enters_with_tailwind(state, side, entrant, other_side, foe):
    """Wind Rider: its holder also gains when it enters while its side has a Tailwind."""
    if (
        _ACTIVE(state, side).side_conditions[constants.TAILWIND]
        and entrant.attack_boost < constants.MAX_BOOSTS
    ):
        return [(constants.MUTATOR_BOOST, side, constants.ATTACK, 1)]
    return None


def install():
    # These handlers of the engine's own are replaced by this module.
    modify_attack_against.ability_lookup.update(
        dict.fromkeys((*_TURNS_AWAY, _WIND_RIDER), turns_away)
    )
    for ability in (_COTTON_DOWN, _TANGLING_HAIR):
        modify_attack_against.ability_lookup.pop(ability, None)
    modify_attack_being_used.ability_lookup.pop(_WIND_RIDER, None)
    on_switch_in.ability_lookup[_WIND_RIDER] = _enters_with_tailwind
    layer(instruction_generator, "get_instructions_from_damage", "on_hit", _damage)
    layer(
        instruction_generator,
        "get_instructions_from_statuses_that_freeze_the_state",
        "on_hit.running",
        _running,
    )
    layer(
        instruction_generator,
        "get_instructions_from_side_conditions",
        "on_hit.tailwind",
        _side_conditions,
    )
