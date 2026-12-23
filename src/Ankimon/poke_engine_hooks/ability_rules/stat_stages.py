"""Stat stages: Simple doubles them, Mirror Armor reflects them, and who may lower them.

Every stat change the engine resolves for a move goes through
``get_instructions_from_boosts``. It refuses every drop for Clear Body, Full
Metal Body and White Smoke, who refuse only drops other Pokémon cause, and it
knows neither Hyper Cutter, Mirror Armor nor Simple. This module decides each
stage change first and hands the engine the part that lands on the holder.
"""

from contextlib import contextmanager, nullcontext
from contextvars import ContextVar

from ...poke_engine import constants, find_state_instructions, instruction_generator
from ...poke_engine.special_effects.abilities.modify_attack_against import (
    ability_modify_attack_against,
)
from .layering import layer
from .suppression import effective_item, shown_as

_MAX = constants.MAX_BOOSTS
_OPPOSITE = instruction_generator.opposite_side
#: The side causing the stat changes being resolved; None when it is not known.
_source = ContextVar("ankimon_stat_change_source", default=None)


@contextmanager
def caused_by(side):
    """Mark ``side`` as causing the stat changes the engine resolves in this block."""
    token = _source.set(side)
    try:
        yield
    finally:
        _source.reset(token)


def refuses_drop(ability, item, stat):
    """Whether an ability or item blocks a drop of ``stat`` another Pokémon caused."""
    return (
        ability in constants.IMMUNE_TO_STAT_LOWERING_ABILITIES
        or (ability, stat) == ("hypercutter", constants.ATTACK)
        or item in constants.IMMUNE_TO_STAT_LOWERING_ITEMS
    )


def _as_simple_doubles_it(ability, stages):
    """Simple doubles a stage change the holder receives."""
    return stages * 2 if ability == "simple" else stages


def _as_contrary_inverts_it(ability, stages):
    """Contrary inverts a stage change the holder receives."""
    return -stages if ability == "contrary" else stages


def through_contrary(boosts, striker, holder):
    """``boosts`` added on this side of the engine, as Contrary leaves them.

    poke-engine inverts a move's stages in its ability hook, before they reach
    ``get_instructions_from_boosts``. A change added afterwards, as Cotton
    Down's is, is handed back to that hook on a move carrying nothing else, so
    its suppression rules stay the engine's.
    """
    if holder.ability != "contrary":
        return boosts
    probe = ability_modify_attack_against(
        "contrary",
        {
            constants.TARGET: constants.NORMAL,
            constants.BOOSTS: dict(boosts),
            constants.SECONDARY: None,
        },
        striker,
        holder,
    )
    return probe.get(constants.BOOSTS) or boosts


def _for_holder(holder, striker, boosts):
    """Split ``boosts`` into what lands on ``holder``, what Mirror Armor reflects,
    and which of the holder's attributes the engine must not see.

    The engine refuses every drop for those attributes; here they refuse only a
    drop ``striker`` caused. Contrary has already inverted the move's stages.
    """
    ability = holder.ability
    item = effective_item(holder, striker)
    # A Substitute keeps an opposing move off its holder altogether, so nothing
    # is left for Mirror Armor to send back.
    if "substitute" in holder.volatile_status:
        striker = None
    kept, reflected = {}, {}
    for stat, stages in boosts.items():
        stages = _as_simple_doubles_it(ability, stages)
        if stages < 0 and striker is not None:
            if ability == "mirrorarmor":
                reflected[stat] = stages
                continue
            if refuses_drop(ability, item, stat):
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
    ability = striker.ability
    item = effective_item(striker, holder)
    changes = {}
    for stat, stages in reflected.items():
        stages = _as_simple_doubles_it(ability, _as_contrary_inverts_it(ability, stages))
        if stages < 0 and refuses_drop(ability, item, stat):
            continue
        current = striker.get_boost_from_boost_string(stat)
        delta = max(-_MAX, min(_MAX, current + stages)) - current
        if delta:
            changes[stat] = delta
    return changes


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
            sides = instruction_generator.get_side_from_state
            changes = _for_striker(
                sides(mutator.state, source).active,
                sides(mutator.state, _OPPOSITE[source]).active,
                reflected,
            )
        finally:
            mutator.reverse(outcome.instructions)
        for stat, delta in changes.items():
            outcome.add_instruction((constants.MUTATOR_BOOST, source, stat, delta))
        out.append(outcome)
    return out


def _boosts(original):
    def get_instructions_from_boosts(mutator, side_string, boosts, accuracy, instruction):
        # An accuracy of False is a move that failed on the way (a Substitute, Soundproof).
        if instruction.frozen or not boosts or accuracy is False:
            return original(mutator, side_string, boosts, accuracy, instruction)
        source = _source.get()
        mutator.apply(instruction.instructions)
        try:
            sides = instruction_generator.get_side_from_state
            holder = sides(mutator.state, side_string).active
            striker = (
                None if source in (None, side_string) else sides(mutator.state, source).active
            )
            kept, reflected, hide = _for_holder(holder, striker, boosts)
        finally:
            mutator.reverse(instruction.instructions)
        if not kept and reflected:
            # A drop that is only reflected still lands or misses by the
            # move's accuracy: hand the engine one no-op stage so it splits
            # both branches for the reflection to follow.
            kept = {next(iter(reflected)): 0}
        with shown_as(holder, **hide) if hide else nullcontext():
            results = original(mutator, side_string, kept, accuracy, instruction)
        if reflected:
            results = _reflect(mutator, source, reflected, results, instruction)
        return results

    return get_instructions_from_boosts


def _action(original):
    # A move's user causes every stat change the engine resolves for it.
    def resolve(
        mutator, attacking_move, defending_move, attacker, defender, first_move, instructions
    ):
        with caused_by(attacker):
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


def install():
    layer(instruction_generator, "get_instructions_from_boosts", "stat_stages", _boosts)
    layer(
        find_state_instructions, "get_state_instructions_from_move", "stat_stages.source", _action
    )
