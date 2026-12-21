"""
Handle Pokemon entry, switching, and switch-out effects.
This module owns switch-in abilities and items, switch state, and Paradox effects.
"""

import copy

from ...poke_engine import constants
from ...poke_engine import instruction_generator
from ...poke_engine.objects import StateMutator
from ...functions import ramping_moves
from . import abilities as battle_abilities
from .items import _effective_boost

_TERRAIN_SEEDS = {
    "electricseed": ("electricterrain", "defense"),
    "grassyseed": ("grassyterrain", "defense"),
    "mistyseed": ("mistyterrain", "special-defense"),
    "psychicseed": ("psychicterrain", "special-defense"),
}
_PARADOX_ABILITIES = {"protosynthesis", "quarkdrive"}
_STAGE_MULTIPLIER_ABILITIES = {"simple": 2}


def _apply_entry_item(mutator, side, other):
    """Apply the holder's entry item. Booster Energy waits for all entry abilities."""
    holder = mutator.get_side(side).active
    if holder.hp <= 0 or not holder.item or holder.item == "boosterenergy":
        return
    foe = mutator.get_side(other).active
    ability = (
        None if foe.hp > 0 and foe.ability == "neutralizinggas" else holder.ability
    )
    if ability == "klutz":
        return
    seed = _TERRAIN_SEEDS.get(holder.item)
    if seed is None:
        mutator.apply(
            instruction_generator.item_on_switch_in(
                holder.item, mutator.state, side, holder, other, foe
            )
            or ()
        )
        return

    terrain, stat = seed
    if mutator.state.field != terrain:
        return
    delta = -1 if ability == "contrary" else _STAGE_MULTIPLIER_ABILITIES.get(ability, 1)
    stage = holder.get_boost_from_boost_string(stat)
    delta = max(-constants.MAX_BOOSTS - stage, min(constants.MAX_BOOSTS - stage, delta))
    if delta:
        mutator.apply(
            (
                (constants.MUTATOR_BOOST, side, stat, delta),
                (constants.MUTATOR_CHANGE_ITEM, side, None, holder.item),
            )
        )


def _refresh_booster_energy(mutator):
    """Refresh Paradox boosts, giving the field priority over a held Booster Energy."""
    state = mutator.state
    from_booster = state._ankimon_booster_sides
    for side, other in (
        (constants.USER, constants.OPPONENT),
        (constants.OPPONENT, constants.USER),
    ):
        holder = mutator.get_side(side).active
        ability = holder.ability
        if ability not in _PARADOX_ABILITIES:
            continue
        foe = mutator.get_side(other).active
        foe_ability = foe.ability if foe.hp > 0 else None
        active_boosts = {
            flag for flag in holder.volatile_status if flag.startswith(ability)
        }
        if holder.hp <= 0 or (
            foe_ability == "neutralizinggas" and holder.item != "abilityshield"
        ):
            holder.volatile_status.difference_update(active_boosts)
            from_booster.discard(side)
            continue
        if side in from_booster:
            continue  # A spent Booster lasts until this holder switches or loses the ability.
        if ability == "quarkdrive":
            field_active = state.field == constants.ELECTRIC_TERRAIN
        else:
            field_active = state.weather in (
                constants.SUN,
                constants.DESOLATE_LAND,
            ) and foe_ability not in ("airlock", "cloudnine")
        if field_active and active_boosts:
            continue  # Keep the stat selected when the field first activated the ability.
        holder.volatile_status.difference_update(active_boosts)
        if not field_active:
            if holder.item != "boosterenergy":
                continue
            mutator.apply_one((constants.MUTATOR_CHANGE_ITEM, side, None, holder.item))
            from_booster.add(side)
        stats = holder.calculate_boosted_stats()
        best_stat = max(stats, key=stats.get)
        holder.volatile_status.add(
            ability + constants.STAT_ABBREVIATION_REVERSE_LOOKUPS[best_stat]
        )


def _track_paradox_field_changes(mutator):
    """Apply Paradox effects inside each candidate turn and undo them on branch reversal."""
    state = mutator.state
    if (
        state.user.active.ability not in _PARADOX_ABILITIES
        and state.opponent.active.ability not in _PARADOX_ABILITIES
    ):
        return
    from functools import partial

    holders = [
        p
        for p in (state.user.active, state.opponent.active)
        if p.ability in _PARADOX_ABILITIES
    ]
    snapshots = []

    def apply_field(apply, *args):
        snapshots.append(
            (
                state._ankimon_booster_sides.copy(),
                [(holder.item, holder.volatile_status.copy()) for holder in holders],
            )
        )
        apply(*args)
        _refresh_booster_energy(mutator)

    def reverse_field(reverse, *args):
        reverse(*args)
        sources, previous = snapshots.pop()
        state._ankimon_booster_sides = sources
        for holder, (item, volatiles) in zip(holders, previous):
            holder.item = item
            holder.volatile_status = volatiles

    for opcode in (
        constants.MUTATOR_WEATHER_START,
        constants.MUTATOR_FIELD_START,
        constants.MUTATOR_FIELD_END,
    ):
        mutator.apply_instructions[opcode] = partial(
            apply_field, mutator.apply_instructions[opcode]
        )
        mutator.reverse_instructions[opcode] = partial(
            reverse_field, mutator.reverse_instructions[opcode]
        )


def _apply_switch_in_effects(mutator, *, both_enter):
    """Run actual entrants' abilities in Speed order and resolve their held items."""
    from ...poke_engine.find_state_instructions import get_effective_speed

    state = mutator.state
    # A Primal or Mega Rayquaza that left takes its strong weather with it, before
    # the entrant's own weather ability gets a chance to replace it.
    battle_abilities.clear_abandoned_strong_weather(mutator)
    if min(state.user.active.hp, state.opponent.active.hp) <= 0:
        return
    entrants = [(constants.USER, constants.OPPONENT)]
    if both_enter:
        entrants.append((constants.OPPONENT, constants.USER))
        # The engine gives Speed ties to the opponent.
        if get_effective_speed(state, state.opponent) >= get_effective_speed(
            state, state.user
        ):
            entrants.reverse()
    for side, other in entrants:
        previous_field = state.field
        _apply_entry_ability(mutator, side, other)
        _apply_entry_item(mutator, side, other)
        if state.field != previous_field or (
            not both_enter and state.user.active.ability == "neutralizinggas"
        ):
            _apply_entry_item(mutator, other, side)
    _refresh_booster_energy(mutator)


def _apply_entry_ability(mutator, side, other):
    """Apply the engine's entry ability with the target's Intimidate modifiers."""
    entrant = mutator.get_side(side).active
    foe = mutator.get_side(other).active
    # Trace becomes the foe's ability first, so a traced Intimidate still fires.
    battle_abilities.apply_trace(entrant, foe)
    if entrant.ability == "intimidate":
        if constants.SUBSTITUTE in foe.volatile_status:
            return
        if foe.ability == "contrary":
            # Reverse before checking the stage cap or Clear Amulet.
            mutator.boost(
                other, constants.ATTACK, _effective_boost(foe, constants.ATTACK, 1)
            )
            return
        if foe.attack_boost == -constants.MAX_BOOSTS:
            # An ineffective drop cannot trigger Defiant, Competitive or Rattled.
            return
        if foe.ability == "guarddog":
            mutator.boost(
                other, constants.ATTACK, _effective_boost(foe, constants.ATTACK, 1)
            )
            return
        if foe.ability == "simple":
            mutator.boost(
                other, constants.ATTACK, _effective_boost(foe, constants.ATTACK, -2)
            )
            return
        if (
            foe.ability == "mirrorarmor"
            and foe.item not in constants.IMMUNE_TO_STAT_LOWERING_ITEMS
        ):
            mutator.boost(
                side, constants.ATTACK, _effective_boost(entrant, constants.ATTACK, -1)
            )
            return
        if foe.item in constants.IMMUNE_TO_STAT_LOWERING_ITEMS:
            if foe.ability == "klutz":
                mutator.boost(other, constants.ATTACK, -1)
            return
    mutator.apply(
        instruction_generator.ability_on_switch_in(
            entrant.ability, mutator.state, side, entrant, other, foe
        )
        or ()
    )
