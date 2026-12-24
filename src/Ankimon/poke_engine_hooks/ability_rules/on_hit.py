"""What a Pokémon's ability does when an opposing move reaches it.

Stamina, Justified, Rattled, Cotton Down and their like act when their holder is
hit. Volt Absorb, Flash Fire, Wind Rider and theirs turn the move away instead and
gain from it, and Wind Rider also gains from a Tailwind on its own side, as it
starts or as its holder enters.

The engine's handlers for the first kind write what they do into the attacker's
move. The engine carries out one change of stats per move, and one with a secondary
effect, as Crunch has, keeps that instead. In there, what Cotton Down does also
passes for something the attacker causes itself. A move has room for one loss of its
user's HP too, which Rough Skin, a Rocky Helmet and a Life Orb took from each other,
and which a Substitute did not stop. Those of the abilities that turn a move away write what the holder
gains into the move, and leave most of what else it does in there: Thunder Wave
healed a Volt Absorb holder and paralysed it. This module adds what the holder's
ability does where the engine resolves the move instead.

The engine folds the hits of a multi-hit move into one strike. The abilities react
to each of them.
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
from ...poke_engine.special_effects.items import modify_attack_against as items_against
from ..move_tracking import MOVE_PROTECTED, _defender_guard
from .layering import layer, strike_start
from .residual import guards_indirect
from .stat_stages import caused_by, through_contrary
from .suppression import aims_at_holder, charges_first, effective_ability, effective_item

_OPPOSITE = instruction_generator.opposite_side
_ACTIVE = instruction_generator.get_side_from_state
_WIND = "wind"
_FLASH_FIRE = "flashfire"
_WIND_RIDER = "windrider"
_COTTON_DOWN = "cottondown"
_TANGLING_HAIR = "tanglinghair"
#: The engine evens out the HP by making the move an attack, but it hits nothing.
_PAIN_SPLIT = "painsplit"
#: The stages a hit changes for the holder of each of these.
_CHANGED_BY_HIT = {
    "justified": {constants.ATTACK: 1},
    "rattled": {constants.SPEED: 1},
    "stamina": {constants.DEFENSE: 1},
    "steamengine": {constants.SPEED: 6},
    "thermalexchange": {constants.ATTACK: 1},
    "watercompaction": {constants.DEFENSE: 2},
    "weakarmor": {constants.DEFENSE: -1, constants.SPEED: 2},
}
#: The types of move some of them react to. Weak Armor goes by the category, and
#: Stamina reacts to every hit.
_REACTS_TO = {
    "justified": frozenset({"dark"}),
    "rattled": frozenset({"dark", "bug", "ghost"}),
    "steamengine": frozenset({"fire", "water"}),
    "thermalexchange": frozenset({"fire"}),
    "watercompaction": frozenset({"water"}),
}
#: What part of its HP contact costs the attacker, by the holder's ability or item.
_HURTS_ON_CONTACT = {"ironbarbs": 8, "roughskin": 8}
_ROCKY_HELMET = "rockyhelmet"
_ROCKY_HELMET_HURTS = 6
_HIT_REACTIONS = frozenset(
    {_COTTON_DOWN, _TANGLING_HAIR, *_CHANGED_BY_HIT, *_HURTS_ON_CONTACT}
)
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


def _faints_its_user(move):
    """Whether the user of ``move``, such as Explosion, is gone once it has hit."""
    lost, of = move.get(constants.HEAL) or (0, 1)
    return move.get(constants.HEAL_TARGET) == constants.SELF and lost / of <= -1


def _touches(attacking_move, striker, target):
    """Whether the strike counts as contact for what the holder does about it."""
    return (
        constants.CONTACT in attacking_move.get(constants.FLAGS, {})
        and effective_item(striker, target) != "protectivepads"
    )


def _wears_a_helmet(state, holder):
    """Whether the holder has a Rocky Helmet that works."""
    target = _ACTIVE(state, holder).active
    return effective_item(target, _ACTIVE(state, _OPPOSITE[holder]).active) == _ROCKY_HELMET


def _contact_costs(state, holder, attacking_move, hits, helmet):
    """What touching the holder with ``hits`` costs the attacker. ``helmet``: whether
    it wore one when it was hit, as Knock Off takes that away afterwards."""
    target, ability = _active_with_ability(state, holder)
    attacker = _OPPOSITE[holder]
    striker = _ACTIVE(state, attacker).active
    parts = [_HURTS_ON_CONTACT.get(ability), helmet and _ROCKY_HELMET_HURTS]
    lost = sum(max(1, int(striker.maxhp / part)) * hits for part in parts if part)
    if (
        not lost
        or striker.hp <= 0
        or not _touches(attacking_move, striker, target)
        or guards_indirect(striker, target)
    ):
        return []
    lost = min(lost, striker.hp)
    return [(attacker, holder, (constants.MUTATOR_HEAL, attacker, -lost))]


def _hit_gains(state, holder, attacking_move, hits):
    """What a strike of ``hits`` that landed on the holder makes either side gain."""
    target, ability = _active_with_ability(state, holder)
    if ability in _CHANGED_BY_HIT:
        types = _REACTS_TO.get(ability)
        if (
            target.hp <= 0
            or (types and attacking_move.get(constants.TYPE) not in types)
            or (
                ability == "weakarmor"
                and attacking_move.get(constants.CATEGORY) != constants.PHYSICAL
            )
        ):
            return []
        stages = _CHANGED_BY_HIT[ability]
        return [(holder, holder, {stat: change * hits for stat, change in stages.items()})]
    attacker = _OPPOSITE[holder]
    striker = _ACTIVE(state, attacker).active
    if (
        ability not in (_COTTON_DOWN, _TANGLING_HAIR)
        or _faints_its_user(attacking_move)
        or (ability == _TANGLING_HAIR and not _touches(attacking_move, striker, target))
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
        ):
            return original(mutator, defender, damage, accuracy, attacking_move, instruction)
        # The turn so far may have brought in another Pokémon, or another item by Trick.
        ability, helmet = _in_state(
            mutator,
            instruction,
            lambda state: (
                _active_with_ability(state, defender)[1],
                _wears_a_helmet(state, defender),
            ),
        )
        if ability not in _HIT_REACTIONS and not helmet:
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
                lambda state: _hit_gains(state, defender, attacking_move, hits)
                + _contact_costs(state, defender, attacking_move, hits, helmet),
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
    for ability in _HIT_REACTIONS:
        modify_attack_against.ability_lookup.pop(ability, None)
    items_against.item_lookup.pop(_ROCKY_HELMET, None)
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
