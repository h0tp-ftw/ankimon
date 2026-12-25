"""
Add held-item behavior to the battle engine.
This module patches item reactions and keeps consumable items safe across reloads.
"""

import copy

from ...poke_engine import constants
from ...poke_engine import instruction_generator
from ..ankimon_mechanics import _ON_HIT_BOOSTS_KEY, _ON_HIT_ITEM_KEY

_STAT_STAGE_ABILITIES = frozenset({"contrary"})
_STAGE_MULTIPLIER_ABILITIES = {"simple": 2}
_ON_HIT_ITEM_VERSION = 3
_TERRAIN_SEEDS = {
    "electricseed": ("electricterrain", "defense"),
    "grassyseed": ("grassyterrain", "defense"),
    "mistyseed": ("mistyterrain", "special-defense"),
    "psychicseed": ("psychicterrain", "special-defense"),
}


def _apply_entry_item(mutator, side, other):
    """Apply a held item when its owner enters battle."""
    holder = mutator.get_side(side).active
    if holder.hp <= 0 or not holder.item or holder.item == "boosterenergy":
        return
    from ..ability_rules.suppression import effective_ability, effective_item

    foe = mutator.get_side(other).active
    if effective_item(holder, foe) is None:
        return
    ability = effective_ability(holder, foe)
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


def _effective_boost(active, stat, stages):
    """The stage change the engine's boost generator would actually emit.

    Mirrors ``get_instructions_from_boosts``: a raise clamps at MAX_BOOSTS, and a
    drop is refused outright by Clear Body and friends. A zero result means the item
    has nothing left to do -- which is also the one condition under which a
    consumable on-hit item is NOT spent (Cell Battery is held onto at +6 Attack, and
    under Contrary at -6).
    """
    current = active.get_boost_from_boost_string(stat)
    if stages > 0:
        return min(current + stages, constants.MAX_BOOSTS) - current
    if (
        active.ability in constants.IMMUNE_TO_STAT_LOWERING_ABILITIES
        or active.item in constants.IMMUNE_TO_STAT_LOWERING_ITEMS
    ):
        return 0
    return max(current + stages, -1 * constants.MAX_BOOSTS) - current


def _on_hit_item_triggers(
    mutator, instruction_set, defender, boosts, first_added, endured=False
):
    """Whether an on-hit held item should fire for this one outcome.

    The engine's ``frozen`` flag already covers a miss and an immune hit, but three
    conditions it does not express are checked here:

      * this hit actually took HP off the defender. Only the instructions from
        ``first_added`` on are inspected: an instruction set is cumulative over the
        whole turn, so a holder that made a Substitute earlier in the turn has its
        own 25% HP cost sitting in the list, and reading the whole list would take
        that for a hit on the holder and boost a Pokemon that was never struck.
        Within this hit, a blow absorbed by a Substitute adds no damage instruction
        against the defender either, which is the same non-trigger for the same
        reason. ``endured`` is the one hit that counts without: Endure let a holder at
        1 HP keep it.
      * the defender is still standing afterwards. The engine's own faint check in
        ``get_instructions_from_damage`` reads HP from before the killing blow is
        added to the instruction set, so a Pokemon that is about to faint is never
        frozen and would otherwise collect a boost on its way out.
      * the boost has somewhere to go. At the stat cap the engine emits a
        zero-magnitude no-op, and a consumable must not be spent on one.
    """
    if instruction_set.frozen or not (
        endured
        or any(
            instr[0] == constants.MUTATOR_DAMAGE and instr[1] == defender and instr[2] > 0
            for instr in instruction_set.instructions[first_added:]
        )
    ):
        return False
    # Balanced apply/reverse, exactly as get_instructions_from_boosts does a moment
    # later, so the state this wrapper was handed is left as it was found.
    mutator.apply(instruction_set.instructions)
    try:
        active = instruction_generator.get_side_from_state(
            mutator.state, defender
        ).active
        if active.hp <= 0:
            return False
        return any(
            _effective_boost(active, stat, stages) for stat, stages in boosts.items()
        )
    finally:
        mutator.reverse(instruction_set.instructions)


def _install_on_hit_boost_items():
    """Give Cell Battery and Weakness Policy their battle effects.

    Cell Battery raises Attack by one stage when an Electric move hits its holder, and
    Weakness Policy raises both attacks by two when a super-effective one does.

    Ankimon sells Cell Battery (items.csv id 589) and lets any Pokemon hold it, and
    the held item does reach the engine -- ``to_engine_format`` normalizes
    "cell-battery" to "cellbattery" and passes it to ``Pokemon.item``. The engine
    just has no entry for it in ``item_modify_attack_against``, so the item sat on
    its holder doing nothing at all. The engine is a git submodule (edits there are
    lost on ``git submodule update``), so the effect is registered from this side.

    The engine's own ``weaknesspolicy`` sets the move's ``BOOSTS`` and lets
    find_state_instructions apply them to the defender. That route is not usable:
    the boost payload is resolved by one elif chain in which a SECONDARY wins, so a
    top-level BOOSTS never survives Thunderbolt, Thunder, Spark, Thunder Punch,
    Discharge or Volt Tackle -- 17 of the 37 damaging Electric moves. (What the
    on-hit abilities do had the same fate; see ability_rules.on_hit.) Instead the
    boost is stashed on the move under ``_ON_HIT_BOOSTS_KEY`` and fanned out by the
    damage wrapper in ankimon_mechanics, which also means the ability's own
    ``BOOSTS`` is never touched.

    Both items are consumed, as the real ones are: the wrapper emits a reversible
    change_item instruction alongside the boost, and only when the boost has a stage
    left to move. That is a deliberate difference from the engine's own one-shot
    items (whiteherb, airballoon), which it models as reusable because
    ``modify_attack_against`` returns a move dict and cannot emit an instruction --
    a limit of that hook, not of the engine. These effects do their work in the
    instruction wrapper, where the instruction is expressible. Consumption is
    scoped to the encounter: the item lives on the engine State, which
    ``simulate_battle_with_poke_engine`` never writes back to the Pokemon object and
    rebuilds from it on every reset.

    Two holder abilities change the outcome here and the engine applies neither
    on this path: Contrary inverts the boost, and Klutz stops the item firing at
    all. Each is handled on this side, and each honours the engine's own
    suppression rules -- so Neutralizing Gas hands a Klutz holder its battery
    back. Simple is not among them: like every stage change the engine resolves,
    the boost passes through ability_rules.stat_stages, which doubles it.
    """
    from ...poke_engine.damage_calculator import (
        SPECIAL_LOGIC_MOVES,
        type_effectiveness_modifier,
    )
    from ...poke_engine.special_effects.abilities.modify_attack_against import (
        ability_modify_attack_against,
    )
    from ...poke_engine.special_effects.items import modify_attack_against

    def _through_stat_stage_ability(boosts, attacking_pokemon, defending_pokemon):
        """Replay Contrary over the boost the item adds.

        poke-engine runs a defender's ability hook BEFORE its item hook, so a boost
        an item adds afterwards never meets Contrary: the holder would gain +1 Attack
        where the mechanic says it loses one. The payload is handed back to the
        engine's own ability hook on a synthetic opponent-targeting move carrying
        nothing but these boosts, so the suppression rules (neutralizinggas,
        mold-breaker-style bypass) stay the engine's rather than a second copy of
        them, and only the abilities on ``_STAT_STAGE_ABILITIES`` are routed through
        it. The payload is deliberately NOT clamped here: ``_effective_boost``
        already decides whether a partial change is still worth spending the item
        on and the engine's boost generator clamps what it emits.
        """
        if defending_pokemon.ability in _STAT_STAGE_ABILITIES:
            probe = ability_modify_attack_against(
                defending_pokemon.ability,
                {
                    constants.TARGET: constants.NORMAL,
                    constants.BOOSTS: dict(boosts),
                    constants.SECONDARY: None,
                },
                attacking_pokemon,
                defending_pokemon,
            )
            return probe.get(constants.BOOSTS) or boosts
        return boosts


    def _on_hit_boost(triggers, boosts):
        def effect(attacking_move, attacking_pokemon, defending_pokemon):
            # Klutz switches the item off, so the hit lands but the item neither
            # boosts nor is spent -- refusing here, before anything is stashed, is
            # what keeps BOTH of those out of the wrapper's hands. Suppression-aware
            # on purpose: Neutralizing Gas turns Klutz off as well, and then the
            # item works normally, so an unconditional check on the ability name
            # would be wrong in exactly that matchup.
            from ..ability_rules.suppression import effective_item

            if effective_item(defending_pokemon, attacking_pokemon) is None:
                return attacking_move
            # An Electric-absorbing ability (Volt Absorb / Lightning Rod / Motor
            # Drive) runs first and leaves the move no power, so nothing is hit.
            if attacking_move[constants.CATEGORY] not in constants.DAMAGING_CATEGORIES:
                return attacking_move
            try:
                effectiveness = type_effectiveness_modifier(
                    attacking_move[constants.TYPE], defending_pokemon.types
                )
            except KeyError:
                # Unrecognised type id. The engine's own damage path raises on this
                # same lookup moments later; an item must not be what breaks first.
                return attacking_move
            if effectiveness == 0 or not triggers(attacking_move, effectiveness):
                return attacking_move

            attacking_move = attacking_move.copy()
            attacking_move[_ON_HIT_BOOSTS_KEY] = _through_stat_stage_ability(
                boosts, attacking_pokemon, defending_pokemon
            )
            attacking_move[_ON_HIT_ITEM_KEY] = defending_pokemon.item
            return attacking_move

        return effect

    def _is_electric(attacking_move, _effectiveness):
        return attacking_move[constants.TYPE] == "electric"

    def _hits_a_weakness(attacking_move, effectiveness):
        # Seismic Toss and the like do the same damage to every type.
        return effectiveness > 1 and attacking_move[constants.ID] not in SPECIAL_LOGIC_MOVES

    # item id -> (what triggers it, the boosts). Absorb Bulb (588),
    # Snowball (689) and Luminous Moss (688) are the same shape and are also in
    # Ankimon's item list; they are left for a follow-up so this change stays
    # reviewable against one item's documented behaviour.
    on_hit_boosts = {
        "cellbattery": (_is_electric, {constants.ATTACK: 1}),
        "weaknesspolicy": (
            _hits_a_weakness,
            {constants.ATTACK: 2, constants.SPECIAL_ATTACK: 2},
        ),
    }
    # The engine's own handler for this one is replaced, for the reasons above.
    replaced = {"weaknesspolicy"}
    for item_name, (triggers, boosts) in on_hit_boosts.items():
        installed = modify_attack_against.item_lookup.get(item_name)
        if installed is not None and (
            (
                getattr(installed, "__module__", None) == modify_attack_against.__name__
                and item_name not in replaced
            )
            or getattr(installed, "_ankimon_on_hit_item_version", 0)
            >= _ON_HIT_ITEM_VERSION
        ):
            # An entry defined in the engine's own module means a submodule bump
            # implements the item natively now, and that must win over this shim;
            # the same shim version means a reload is a no-op. Anything older is
            # replaced -- leaving an earlier shim installed would pair a stale
            # payload with the current wrapper.
            continue
        effect = _on_hit_boost(triggers, boosts)
        effect.__name__ = item_name
        effect._ankimon_on_hit_item_version = _ON_HIT_ITEM_VERSION
        modify_attack_against.item_lookup[item_name] = effect
