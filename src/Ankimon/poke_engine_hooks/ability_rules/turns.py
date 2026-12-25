"""Abilities that decide who acts, when, and what the end of a turn brings.

Truant has its holder loaf every other turn, and Early Bird has it wake sooner. Stall and
Mycelium Might go last, and Quick Draw sometimes first. Dancer joins in every dance.
Infatuation, which only Cute Charm needs from here, is what the move Attract causes as
well: the engine marks it and does nothing with it.

As a turn ends, Shed Skin may shake off a status condition, Moody moves two stats, Pickup
takes what the opponent used up, and what ``traits`` counts down goes on.

The engine lists every outcome of a turn, 16 damage rolls for each attack included, and
one of them is played. Moody and Dancer would multiply that list until a review hangs, so
they draw what they do on each outcome instead. The odds of the turn stay the same.
"""

import random
from contextlib import contextmanager
from contextvars import ContextVar
from copy import copy
from functools import partial

from ...poke_engine import constants, find_state_instructions, instruction_generator
from . import forms
from .layering import do_nothing, layer
from .modifiers import CHARGE
from .on_hit import _in_state
from .reactions import genders
from .suppression import effective_ability, shown_as
from .traits import IDLE, IN_LOVE, LOAFING, becomes, trait

_OPPOSITE = instruction_generator.opposite_side
_ACTIVE = instruction_generator.get_side_from_state
_ATTRACT = "attract"
_DANCER = "dancer"
_DANCED = "_ankimon_danced"
_MYCELIUM_MIGHT = "myceliummight"
_QUICK_DRAW = "quickdraw"
_STATS = (
    constants.ATTACK,
    constants.DEFENSE,
    constants.SPECIAL_ATTACK,
    constants.SPECIAL_DEFENSE,
    constants.SPEED,
)
_MAX = constants.MAX_BOOSTS
#: The side Quick Draw has act first, while the turn on which it does is resolved.
_drawn = ContextVar("ankimon_quick_draw", default=None)


def _ability_on(state, side):
    """The ability of the Pokémon on ``side`` as it works, or None."""
    foe = _ACTIVE(state, _OPPOSITE[side]).active
    return effective_ability(_ACTIVE(state, side).active, foe)


# --- Who goes first ------------------------------------------------------------------


def _priorities(state, user_move, opponent_move):
    if constants.SWITCH_STRING in user_move or constants.SWITCH_STRING in opponent_move:
        return None
    priority = find_state_instructions.get_effective_priority
    return (
        priority(state.user, user_move, state.field),
        priority(state.opponent, opponent_move, state.field),
    )


def _lags(state, side, move):
    ability = _ability_on(state, side)
    return ability == "stall" or (
        ability == _MYCELIUM_MIGHT and move[constants.CATEGORY] == constants.STATUS
    )


def _turn_order(original):
    def user_moves_first(state, user_move, opponent_move):
        first = original(state, user_move, opponent_move)
        priorities = _priorities(state, user_move, opponent_move)
        if priorities is None or priorities[0] != priorities[1]:
            return first
        if _drawn.get():
            return _drawn.get() == constants.USER
        user_lags = _lags(state, constants.USER, user_move)
        if user_lags != _lags(state, constants.OPPONENT, opponent_move):
            return not user_lags
        return first

    return user_moves_first


def _may_draw(state, moves):
    """The side whose Quick Draw could make a difference this turn, or None."""
    first = find_state_instructions.user_moves_first(state, *moves)
    side = constants.OPPONENT if first else constants.USER
    move = moves[1] if first else moves[0]
    priorities = _priorities(state, *moves)
    if (
        _ability_on(state, side) != _QUICK_DRAW
        or move[constants.CATEGORY] == constants.STATUS
        or priorities is None
        or priorities[0] != priorities[1]
        or _ability_on(state, _OPPOSITE[side]) == _QUICK_DRAW
    ):
        return None
    return side


def _turn(original):
    """Quick Draw: in three turns of ten, its slower holder attacks first after all."""

    def all_state_instructions(mutator, user_move, opponent_move, *copied):
        state = mutator.state
        if _QUICK_DRAW not in (state.user.active.ability, state.opponent.active.ability):
            return original(mutator, user_move, opponent_move, *copied)
        look_up = find_state_instructions.lookup_move
        moves = copied[0] if copied else look_up(user_move), look_up(opponent_move)
        side = _may_draw(state, moves)
        outcomes = original(mutator, user_move, opponent_move, *copied)
        if side is None:
            return outcomes
        for outcome in outcomes:
            outcome.update_percentage(0.7)
        token = _drawn.set(side)
        try:
            drawn = original(mutator, user_move, opponent_move, *copied)
        finally:
            _drawn.reset(token)
        for outcome in drawn:
            outcome.update_percentage(0.3)
        return find_state_instructions.remove_duplicate_instructions([*outcomes, *drawn])

    return all_state_instructions


# --- Whether it acts at all ------------------------------------------------------------


@contextmanager
def _waking_early(active):
    """Early Bird sleeps half as long."""
    usual = constants.WAKE_UP_PERCENT
    constants.WAKE_UP_PERCENT = min(1, usual * 2) if active else usual
    try:
        yield
    finally:
        constants.WAKE_UP_PERCENT = usual


def _running(original):
    def get_instructions_from_statuses_that_freeze_the_state(
        mutator, attacker, defender, move, opponent_move, instruction
    ):
        def look(state):
            user, target = _ACTIVE(state, attacker).active, _ACTIVE(state, defender).active
            ability = effective_ability(user, target)
            return (
                ability == "earlybird",
                ability == "truant" and trait(user, "_ankimon_loafing"),
                _ATTRACT in user.volatile_status and target.hp > 0,
                CHARGE in user.volatile_status,
            )

        early, loafs, in_love, charged = _in_state(mutator, instruction, look)
        stopped = instruction.frozen
        if loafs:
            move = do_nothing(move)
        with _waking_early(early):
            outcomes = original(
                mutator, attacker, defender, move, opponent_move, instruction
            )
        if stopped:
            return outcomes
        if loafs:
            instruction.add_instruction((IDLE, attacker, LOAFING))
            instruction.frozen = True
            return outcomes
        if in_love:
            smitten = copy(instruction)
            smitten.add_instruction((IDLE, attacker, IN_LOVE))
            smitten.frozen = True
            for outcome in (smitten, instruction):
                outcome.update_percentage(0.5)
            outcomes = [*outcomes, smitten]
        if charged and move[constants.TYPE] == "electric" and move[constants.ID] != CHARGE:
            instruction.add_instruction(
                (constants.MUTATOR_REMOVE_VOLATILE_STATUS, attacker, CHARGE)
            )
        return outcomes

    return get_instructions_from_statuses_that_freeze_the_state


def _allowed(original):
    """Cursed Body: the move it disabled does nothing."""

    def cannot_use_move(attacking_pokemon, attacking_move):
        return disabled_move(attacking_pokemon) == attacking_move[
            constants.ID
        ] or original(attacking_pokemon, attacking_move)

    return cannot_use_move


def disabled_move(pokemon):
    """The move of ``pokemon`` that Cursed Body disabled, or None."""
    disabled = trait(pokemon, "_ankimon_disabled")
    return disabled[0] if disabled and "disable" in pokemon.volatile_status else None


def _charm(original):
    """Only opposite genders fall for each other. One that is not known may be either."""

    def get_instructions_from_volatile_statuses(
        mutator, volatile_status, attacker, affected_side, first_move, instruction
    ):
        if volatile_status == _ATTRACT:
            known = genders(mutator.state.user.active, mutator.state.opponent.active)
            if None not in known and known != {"M", "F"}:
                return [instruction]
        return original(
            mutator, volatile_status, attacker, affected_side, first_move, instruction
        )

    return get_instructions_from_volatile_statuses


# --- The move itself -------------------------------------------------------------------


def _past_abilities(original, user_of, move_of):
    """Mycelium Might: its holder's status moves ignore abilities, as Mold Breaker's do."""

    def resolve(*args):
        user = user_of(*args)
        if (
            user.ability != _MYCELIUM_MIGHT
            or move_of(*args).get(constants.CATEGORY) != constants.STATUS
        ):
            return original(*args)
        with shown_as(user, ability="moldbreaker"):
            return original(*args)

    return resolve


def _mycelium_action(original):
    return _past_abilities(
        original,
        lambda mutator, move, other, attacker, *_: _ACTIVE(mutator.state, attacker).active,
        lambda mutator, move, *_: move,
    )


def _mycelium_move(original):
    return _past_abilities(
        original,
        lambda side, attacker, defender, move, *_: attacker,
        lambda side, attacker, defender, move, *_: move,
    )


def _joins_in(state, side):
    dancer = _ACTIVE(state, side).active
    return (
        dancer.hp > 0
        and dancer.status not in (constants.SLEEP, constants.FROZEN)
        # In the air, underground or vanished.
        and dancer.forced_move() is None
        and _ACTIVE(state, _OPPOSITE[side]).active.hp > 0
        and _ability_on(state, side) == _DANCER
    )


def _dance(original):
    """Dancer: its holder at once uses every dance the opponent does."""

    def resolve(mutator, move, other_move, attacker, defender, first_move, instructions):
        outcomes = original(
            mutator, move, other_move, attacker, defender, first_move, instructions
        )
        if (
            _ACTIVE(mutator.state, defender).active.ability != _DANCER
            or "dance" not in move.get(constants.FLAGS, {})
            or _DANCED in move
        ):
            return outcomes
        out = []
        for outcome in outcomes:
            if outcome.frozen or not _in_state(
                mutator, outcome, lambda state: _joins_in(state, defender)
            ):
                out.append(outcome)
                continue
            share = outcome.percentage
            danced = find_state_instructions.get_state_instructions_from_move(
                mutator, {**move, _DANCED: True}, move, defender, attacker, False, outcome
            )
            weights = [result.percentage for result in danced]
            drawn = random.choices(danced, weights)[0] if any(weights) else danced[0]
            drawn.percentage = share
            out.append(drawn)
        return out

    return resolve


# --- The end of the turn -----------------------------------------------------------------


def _toxic_count(state, side):
    return _ACTIVE(state, side).side_conditions[constants.TOXIC_COUNT]


def _sheds(mutator, outcome):
    """Shed Skin: a third of the time a status condition is gone before it hurts."""
    outcomes = [outcome]
    for side in _OPPOSITE:
        if _ACTIVE(mutator.state, side).active.ability != "shedskin":
            continue

        def status(state, side=side):
            holder = _ACTIVE(state, side).active
            works = holder.hp > 0 and _ability_on(state, side) == "shedskin"
            return holder.status if works else None

        shed = _in_state(mutator, outcome, status)
        if shed is None:
            continue
        for branch in list(outcomes):
            cured = copy(branch)
            cured.add_instruction((constants.MUTATOR_REMOVE_STATUS, side, shed))
            # The next bad poisoning starts from the beginning.
            count = _in_state(mutator, branch, partial(_toxic_count, side=side))
            if count:
                cured.add_instruction(
                    (constants.MUTATOR_SIDE_END, side, constants.TOXIC_COUNT, count)
                )
            cured.update_percentage(0.33)
            branch.update_percentage(0.67)
            outcomes.append(cured)
    return outcomes


def _soften_burn(mutator, outcome, start):
    """Heatproof: a burn does half as much. The engine deals it last of its kind."""
    for side in _OPPOSITE:
        holder = _ACTIVE(mutator.state, side).active
        if holder.ability != "heatproof":
            continue
        burned = _in_state(
            mutator,
            outcome,
            lambda state, side=side: _ACTIVE(state, side).active.status == constants.BURN
            and _ability_on(state, side) == "heatproof",
        )
        full = int(holder.maxhp * 0.0625)
        for index in range(len(outcome.instructions) - 1, start - 1, -1):
            step = outcome.instructions[index]
            if burned and step[:2] == (constants.MUTATOR_DAMAGE, side) and step[2] <= full:
                softened = min(step[2], int(holder.maxhp / 32))
                outcome.instructions[index] = (*step[:2], softened)
                break


def _picked_up(state, side, instructions, move):
    """Pickup: its holder takes the item its opponent used up this turn."""
    other = _OPPOSITE[side]
    holder, foe = _ACTIVE(state, side).active, _ACTIVE(state, other).active
    if holder.item is not None or foe.item is not None or move[constants.ID] == "knockoff":
        return None
    changes = [step for step in instructions if step[0] == constants.MUTATOR_CHANGE_ITEM]
    if any(step[1] == side for step in changes):
        # It lost one of its own, or the two were traded or stolen.
        return None
    used = [step[3] for step in changes if step[1] == other and step[2] is None]
    return (constants.MUTATOR_CHANGE_ITEM, side, used[-1], None) if used else None


def _counts_down(state, side):
    """What ``traits`` counts, one turn later."""
    pokemon = _ACTIVE(state, side).active
    steps = []
    if _ability_on(state, side) == "truant":
        loafing = not trait(pokemon, "_ankimon_loafing")
        steps.append(becomes(side, pokemon, _ankimon_loafing=loafing))
    slow = trait(pokemon, "_ankimon_slow")
    if slow:
        steps.append(becomes(side, pokemon, _ankimon_slow=slow - 1))
    disabled = trait(pokemon, "_ankimon_disabled")
    if disabled:
        move, left = disabled
        lasts = left > 1 and "disable" in pokemon.volatile_status
        steps.append(
            becomes(side, pokemon, _ankimon_disabled=(move, left - 1) if lasts else None)
        )
        if not lasts and "disable" in pokemon.volatile_status:
            steps.append((constants.MUTATOR_REMOVE_VOLATILE_STATUS, side, "disable"))
    perish = trait(pokemon, "_ankimon_perish")
    if perish:
        sung = "perishsong" in pokemon.volatile_status
        steps.append(becomes(side, pokemon, _ankimon_perish=perish - 1 if sung else None))
        if sung and perish == 1:
            steps.append((constants.MUTATOR_DAMAGE, side, pokemon.hp))
    return [step for step in steps if step]


def _last_steps(state, instructions, moves):
    steps = []
    for side in _OPPOSITE:
        if _ACTIVE(state, side).active.hp <= 0:
            continue
        steps += forms.at_end_of_turn(state, side, instructions)
        if _ability_on(state, side) == "pickup":
            found = _picked_up(state, side, instructions, moves[side])
            steps += [found] if found else []
        steps += _counts_down(state, side)
    return steps


def _moods(state, side):
    """Moody: every pair of a stat it may raise by two and another it may lower by one."""
    holder = _ACTIVE(state, side).active
    if holder.hp <= 0 or _ability_on(state, side) != "moody":
        return []
    stages = {stat: holder.get_boost_from_boost_string(stat) for stat in _STATS}
    pairs = []
    for up in [stat for stat in _STATS if stages[stat] < _MAX] or [None]:
        for down in [s for s in _STATS if s != up and stages[s] > -_MAX] or [None]:
            steps = []
            if up:
                gained = min(2, _MAX - stages[up])
                steps.append((constants.MUTATOR_BOOST, side, up, gained))
            if down:
                steps.append((constants.MUTATOR_BOOST, side, down, -1))
            pairs.append(steps)
    return pairs


def _add_moods(mutator, outcome):
    for side in _OPPOSITE:
        if _ACTIVE(mutator.state, side).active.ability != "moody":
            continue
        pairs = _in_state(mutator, outcome, lambda state, side=side: _moods(state, side))
        if pairs:
            outcome.instructions += random.choice(pairs)


def _end_of_turn(original):
    def get_end_of_turn_instructions(
        mutator, instruction, bot_move, opponent_move, bot_moves_first
    ):
        moves = {constants.USER: bot_move, constants.OPPONENT: opponent_move}
        out = []
        for branch in _sheds(mutator, instruction):
            start = len(branch.instructions)
            for outcome in original(
                mutator, branch, bot_move, opponent_move, bot_moves_first
            ):
                _soften_burn(mutator, outcome, start)
                outcome.instructions += _in_state(
                    mutator,
                    outcome,
                    lambda state, done=outcome.instructions: _last_steps(state, done, moves),
                )
                outcome.instructions += _in_state(mutator, outcome, forms.settle)
                _add_moods(mutator, outcome)
                out.append(outcome)
        return out

    return get_end_of_turn_instructions


def _merged(original):
    """The engine compares every outcome with every other one, which takes seconds for
    the thousands that Effect Spore and the like leave."""

    def remove_duplicate_instructions(outcomes):
        merged = {}
        for outcome in outcomes:
            first = merged.setdefault(repr(outcome.instructions), outcome)
            if first is not outcome:
                first.percentage += outcome.percentage
        return list(merged.values())

    return remove_duplicate_instructions


def install():
    from ..patches import moves

    engine = find_state_instructions
    layer(engine, "user_moves_first", "turns", _turn_order)
    layer(engine, "get_all_state_instructions", "turns", _turn)
    layer(engine, "remove_duplicate_instructions", "turns", _merged)
    # The same for a turn on which Me First copies a move.
    layer(moves, "_all_state_instructions", "turns", _turn)
    layer(engine, "cannot_use_move", "turns", _allowed)
    layer(engine, "update_attacking_move", "turns.mycelium_might", _mycelium_move)
    layer(engine, "get_state_instructions_from_move", "turns.mycelium_might", _mycelium_action)
    layer(engine, "get_state_instructions_from_move", "turns.dancer", _dance)
    layer(
        instruction_generator,
        "get_instructions_from_statuses_that_freeze_the_state",
        "turns",
        _running,
    )
    layer(
        instruction_generator, "get_instructions_from_volatile_statuses", "turns.charm", _charm
    )
    layer(instruction_generator, "get_end_of_turn_instructions", "turns", _end_of_turn)
