"""Stat stages: Simple doubles them, Mirror Armor reflects them, Defiant answers them, and
who may lower them.

Every stat change the engine resolves for a move goes through
``get_instructions_from_boosts``. It refuses every drop for Clear Body, Full
Metal Body and White Smoke, who refuse only drops other Pokémon cause, and it
knows neither Hyper Cutter, Mirror Armor nor Simple. This module decides each
stage change first and hands the engine the part that lands on the holder.

A move's user causes the changes the move makes, except where the opponent turns
them back on it: Silk Trap's Speed drop, and a move Magic Bounce returns. The
engine writes both into the move as if they were the user's own.

Defiant and Competitive answer each stat that another Pokémon lowers with two stages of
their own. The engine wrote those into the move, for moves with a single target only
(so not Growl or Icy Wind), and also when nothing was lowered in the end.
"""

from contextlib import contextmanager
from contextvars import ContextVar
from typing import NamedTuple, Optional

from ...poke_engine import constants, find_state_instructions, instruction_generator
from ...poke_engine.special_effects.abilities import modify_attack_against
from ...poke_engine.special_effects.abilities.modify_attack_against import (
    ability_modify_attack_against,
)
from .layering import layer
from .suppression import (
    EngineView,
    SteppedMutator,
    aims_at_holder,
    effective_ability,
    effective_item,
)

_MAX = constants.MAX_BOOSTS
#: How a move that makes its user faint, such as Memento, says so.
_FAINTS = [-1, 1]
_OPPOSITE = instruction_generator.opposite_side
_ACTIVE = instruction_generator.get_side_from_state
_CONTRARY = "contrary"
_MIRROR_ARMOR = "mirrorarmor"
_SIMPLE = "simple"
#: The stat that rises when another Pokémon lowers one.
_ANSWERS = {"defiant": constants.ATTACK, "competitive": constants.SPECIAL_ATTACK}
#: Abilities that decide what becomes of a stage change.
_DECIDING = constants.IMMUNE_TO_STAT_LOWERING_ABILITIES | {
    _CONTRARY,
    _MIRROR_ARMOR,
    _SIMPLE,
}
#: Abilities that keep others from lowering one of their holder's stats.
_KEEPS_UP = {
    "bigpecks": constants.DEFENSE,
    "hypercutter": constants.ATTACK,
    "illuminate": constants.ACCURACY,
    "keeneye": constants.ACCURACY,
    "mindseye": constants.ACCURACY,
}
#: Raises its holder's stats as its opponent raises its own.
_OPPORTUNIST = "opportunist"
#: Moves with this flag reach a Pokémon behind its Substitute, as sounds do.
_PAST_SUBSTITUTE = "bypasssub"
#: Defog has it to clear the field. What it does to evasion stops at a Substitute.
_NOT_ITS_STAGES = "defog"


class _Cause(NamedTuple):
    """What brings about the stat changes being resolved."""

    #: The side, or None when it is not known.
    side: Optional[str] = None
    #: Whether a Substitute on the other side leaves them be.
    through_substitute: bool = True
    #: How many of the turn's instructions came before the move that makes them.
    began: int = 0
    #: Whether that is a status move.
    status_move: bool = False
    #: Whether its user faints as it is used.
    user_faints: bool = False


_cause = ContextVar("ankimon_stat_change_cause", default=_Cause())


class _TurnedBack(dict):
    """A move's stages that the opponent turned back on the move's user."""


@contextmanager
def caused_by(side, **details):
    """Mark ``side`` as causing the stat changes the engine resolves in this block."""
    token = _cause.set(_Cause(side, **details))
    try:
        yield
    finally:
        _cause.reset(token)


def by_status_move_of(side):
    """Whether what is being resolved comes from a status move ``side`` uses."""
    cause = _cause.get()
    return cause.side == side and cause.status_move


def refuses_drop(ability, item, stat):
    """Whether an ability or item blocks a drop of ``stat`` another Pokémon caused."""
    return (
        ability in constants.IMMUNE_TO_STAT_LOWERING_ABILITIES
        or _KEEPS_UP.get(ability) == stat
        or item in constants.IMMUNE_TO_STAT_LOWERING_ITEMS
    )


def _as_simple_doubles_it(ability, stages):
    """Simple doubles a stage change the holder receives."""
    return stages * 2 if ability == _SIMPLE else stages


def _as_contrary_inverts_it(ability, stages):
    """Contrary inverts a stage change the holder receives."""
    return -stages if ability == _CONTRARY else stages


def through_contrary(boosts, striker, holder):
    """``boosts`` added on this side of the engine, as Contrary leaves them.

    poke-engine inverts a move's stages in its ability hook, before they reach
    ``get_instructions_from_boosts``. A change added afterwards, as Cotton
    Down's is, is handed back to that hook on a move carrying nothing else, so
    its suppression rules stay the engine's.
    """
    if holder.ability != _CONTRARY:
        return boosts
    probe = ability_modify_attack_against(
        _CONTRARY,
        {
            constants.TARGET: constants.NORMAL,
            constants.BOOSTS: dict(boosts),
            constants.SECONDARY: None,
        },
        striker,
        holder,
    )
    return probe.get(constants.BOOSTS) or boosts


def _for_holder(holder, striker, boosts, behind_substitute):
    """Split ``boosts`` into what lands on ``holder``, what Mirror Armor reflects,
    and which of the holder's attributes the engine must not see.

    The engine refuses every drop for those attributes; here they refuse only a
    drop ``striker`` caused. Contrary has already inverted the move's stages.
    ``behind_substitute``: a Substitute took the ``striker``'s move, so none of it
    reaches ``holder``.
    """
    if behind_substitute:
        return {}, {}, {}
    ability = holder.ability
    item = effective_item(holder, striker)
    kept, reflected = {}, {}
    for stat, stages in boosts.items():
        stages = _as_simple_doubles_it(ability, stages)
        if stages < 0 and striker is not None:
            # A Clear Amulet acts before Mirror Armor does.
            if refuses_drop(ability, item, stat):
                continue
            if (
                ability == _MIRROR_ARMOR
                and holder.get_boost_from_boost_string(stat) > -_MAX
            ):
                # A fainted holder sends nothing back.
                if holder.hp > 0:
                    reflected[stat] = stages
                continue
        kept[stat] = stages
    hide = {}
    if any(stages < 0 for stages in kept.values()):
        if ability in constants.IMMUNE_TO_STAT_LOWERING_ABILITIES:
            hide["ability"] = None
        # A Clear Amulet that does not work, as under Klutz, must not refuse either.
        if holder.item in constants.IMMUNE_TO_STAT_LOWERING_ITEMS:
            hide["item"] = None
    return kept, reflected, hide


def _for_striker(striker, holder, reflected):
    """The same drop, as clamped changes to ``striker``.

    From the striker's point of view another Pokémon causes it, so its own
    Clear Body, Hyper Cutter or Clear Amulet refuses it, and its Contrary turns
    it into a raise.
    """
    if striker.hp <= 0:
        return {}
    ability = striker.ability
    item = effective_item(striker, holder)
    changes = {}
    for stat, stages in reflected.items():
        stages = _as_simple_doubles_it(
            ability, _as_contrary_inverts_it(ability, stages)
        )
        if stages < 0 and refuses_drop(ability, item, stat):
            continue
        current = striker.get_boost_from_boost_string(stat)
        delta = max(-_MAX, min(_MAX, current + stages)) - current
        if delta:
            changes[stat] = delta
    return changes


def _answer(mutator, side, outcome, first_added):
    """Have Defiant or Competitive answer the drops that ``outcome`` brought ``side``.

    ``first_added``: where in ``outcome`` the changes begin that the other side caused.
    """
    lowered = sum(
        step[0] == constants.MUTATOR_BOOST and step[1] == side and step[3] < 0
        for step in outcome.instructions[first_added:]
    )
    if not lowered:
        return
    mutator.apply(outcome.instructions)
    try:
        holder = _ACTIVE(mutator.state, side).active
        foe = _ACTIVE(mutator.state, _OPPOSITE[side]).active
        stat = _ANSWERS.get(effective_ability(holder, foe))
        if stat is None or holder.hp <= 0:
            return
        gained = min(2 * lowered, _MAX - holder.get_boost_from_boost_string(stat))
    finally:
        mutator.reverse(outcome.instructions)
    outcome.add_instruction((constants.MUTATOR_BOOST, side, stat, gained))


def _answered(original):
    def get_instructions_from_boosts(
        mutator, side_string, boosts, accuracy, instruction
    ):
        first_added = len(instruction.instructions)
        results = original(mutator, side_string, boosts, accuracy, instruction)
        source = _cause.get().side
        if isinstance(boosts, _TurnedBack) or source == _OPPOSITE[side_string]:
            for outcome in results:
                _answer(mutator, side_string, outcome, first_added)
        return results

    return get_instructions_from_boosts


def _reflect(mutator, source, reflected, results, landed):
    """Add the reflected stages to ``landed``, the outcome where the holder's change hit.

    A missed move changes nothing on either side.
    """
    out = []
    for outcome in results:
        if outcome is not landed:
            out.append(outcome)
            continue
        mutator.apply(outcome.instructions)
        try:
            changes = _for_striker(
                _ACTIVE(mutator.state, source).active,
                _ACTIVE(mutator.state, _OPPOSITE[source]).active,
                reflected,
            )
        finally:
            mutator.reverse(outcome.instructions)
        first_added = len(outcome.instructions)
        for stat, delta in changes.items():
            outcome.add_instruction((constants.MUTATOR_BOOST, source, stat, delta))
        _answer(mutator, source, outcome, first_added)
        out.append(outcome)
    return out


def _decides_stages(state, side_string):
    """Whether anything here can change what the engine makes of a stage change.

    The turn so far can still have traded a Clear Amulet to the other side.
    """
    holder = _ACTIVE(state, side_string).active
    foe = _ACTIVE(state, _OPPOSITE[side_string]).active
    return (
        holder.ability in _DECIDING
        or holder.ability in _KEEPS_UP
        or holder.item in constants.IMMUNE_TO_STAT_LOWERING_ITEMS
        or foe.item in constants.IMMUNE_TO_STAT_LOWERING_ITEMS
    )


def _copied(original):
    """Opportunist: every raise of the opponent's stats is its holder's as well."""

    def get_instructions_from_boosts(mutator, side_string, boosts, accuracy, instruction):
        start = len(instruction.instructions)
        outcomes = original(mutator, side_string, boosts, accuracy, instruction)
        copier = _OPPOSITE[side_string]
        if _ACTIVE(mutator.state, copier).active.ability != _OPPORTUNIST:
            return outcomes
        for outcome in outcomes:
            raises = [
                step
                for step in outcome.instructions[start:]
                if step[:2] == (constants.MUTATOR_BOOST, side_string) and step[3] > 0
            ]
            if not raises:
                continue
            mutator.apply(outcome.instructions)
            holder = _ACTIVE(mutator.state, copier).active
            works = (
                holder.hp > 0
                and effective_ability(holder, _ACTIVE(mutator.state, side_string).active)
                == _OPPORTUNIST
            )
            now = {step[2]: holder.get_boost_from_boost_string(step[2]) for step in raises}
            mutator.reverse(outcome.instructions)
            for *_, stat, stages in raises if works else ():
                gained = min(stages, _MAX - now[stat])
                if gained > 0:
                    outcome.add_instruction((constants.MUTATOR_BOOST, copier, stat, gained))
                    now[stat] += gained
        return outcomes

    return get_instructions_from_boosts


def _boosts(original):
    def get_instructions_from_boosts(
        mutator, side_string, boosts, accuracy, instruction
    ):
        if (
            instruction.frozen
            or not boosts
            or not _decides_stages(mutator.state, side_string)
        ):
            return original(mutator, side_string, boosts, accuracy, instruction)
        cause = _cause.get()
        turned_back = isinstance(boosts, _TurnedBack)
        if turned_back:
            cause = _Cause(_OPPOSITE[side_string])
        source = cause.side
        mutator.apply(instruction.instructions)
        try:
            holder = _ACTIVE(mutator.state, side_string).active
            striker = (
                None
                if source in (None, side_string)
                else _ACTIVE(mutator.state, source).active
            )
            if turned_back:
                # Contrary's own hook saw these as aimed at the opponent.
                boosts = {
                    stat: _as_contrary_inverts_it(holder.ability, stages)
                    for stat, stages in boosts.items()
                }
            # The hit that breaks a Substitute does not reach its holder either.
            behind_substitute = (
                striker is not None
                and not cause.through_substitute
                and (
                    constants.SUBSTITUTE in holder.volatile_status
                    or (
                        constants.MUTATOR_REMOVE_VOLATILE_STATUS,
                        side_string,
                        constants.SUBSTITUTE,
                    )
                    in instruction.instructions[cause.began :]
                )
            )
            kept, reflected, hide = _for_holder(
                holder, striker, boosts, behind_substitute
            )
        finally:
            mutator.reverse(instruction.instructions)
        if not kept and reflected:
            # A drop that is only reflected still lands or misses by the
            # move's accuracy: hand the engine one no-op stage so it splits
            # both branches for the reflection to follow.
            kept = {next(iter(reflected)): 0}
        if hide:
            with EngineView(lambda: [(holder, hide, ())]) as view:
                results = original(
                    SteppedMutator(mutator, view),
                    side_string,
                    kept,
                    accuracy,
                    instruction,
                )
        else:
            results = original(mutator, side_string, kept, accuracy, instruction)
        # Memento's user is gone before the drop could come back at it.
        if reflected and not cause.user_faints:
            results = _reflect(mutator, source, reflected, results, instruction)
        return results

    return get_instructions_from_boosts


def _action(original):
    # A move's user causes every stat change the engine resolves for it.
    def resolve(
        mutator,
        attacking_move,
        defending_move,
        attacker,
        defender,
        first_move,
        instructions,
    ):
        striker = _ACTIVE(mutator.state, attacker).active
        holder = _ACTIVE(mutator.state, defender).active
        flags = attacking_move.get(constants.FLAGS) or {}
        through_substitute = (
            constants.SOUND in flags
            or (
                _PAST_SUBSTITUTE in flags
                and attacking_move.get(constants.ID) != _NOT_ITS_STAGES
            )
            or effective_ability(striker, holder) == "infiltrator"
        )
        with caused_by(
            attacker,
            through_substitute=through_substitute,
            began=len(instructions.instructions),
            status_move=attacking_move.get(constants.CATEGORY) == constants.STATUS,
            user_faints=attacking_move.get(constants.HEAL) == _FAINTS
            and attacking_move.get(constants.HEAL_TARGET) == constants.SELF,
        ):
            return original(
                mutator,
                attacking_move,
                defending_move,
                attacker,
                defender,
                first_move,
                instructions,
            )

    return resolve


def _turned_back(defender, move, resolved):
    """Whether the opponent put the stages in ``resolved`` on the user of ``move``."""
    if (
        not resolved.get(constants.BOOSTS)
        or resolved[constants.TARGET] != constants.SELF
    ):
        return False
    if aims_at_holder(move):
        return True
    # Counter and Bide name no opponent, and still spring a Silk Trap.
    flags = resolved[constants.FLAGS]
    return (
        constants.SILK_TRAP in defender.volatile_status
        and constants.PROTECT in flags
        and constants.CONTACT in flags
    )


def _move(original):
    def update_attacking_move(
        side, attacker, defender, move, other_move, first, weather, terrain
    ):
        resolved = original(
            side, attacker, defender, move, other_move, first, weather, terrain
        )
        if _turned_back(defender, move, resolved):
            resolved = {
                **resolved,
                constants.BOOSTS: _TurnedBack(resolved[constants.BOOSTS]),
            }
        return resolved

    return update_attacking_move


def install():
    layer(instruction_generator, "get_instructions_from_boosts", "stat_stages", _boosts)
    for ability in _ANSWERS:
        modify_attack_against.ability_lookup.pop(ability, None)
    layer(
        instruction_generator,
        "get_instructions_from_boosts",
        "stat_stages.answered",
        _answered,
    )
    # Around the answers, as Opportunist copies those as well.
    layer(
        instruction_generator,
        "get_instructions_from_boosts",
        "stat_stages.copied",
        _copied,
    )
    layer(
        find_state_instructions,
        "update_attacking_move",
        "stat_stages.turned_back",
        _move,
    )
    layer(
        find_state_instructions,
        "get_state_instructions_from_move",
        "stat_stages.source",
        _action,
    )
