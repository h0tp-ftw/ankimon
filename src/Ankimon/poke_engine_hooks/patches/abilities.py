"""
Add Mega and Primal ability behavior to the battle engine.

This module registers ability effects in the engine and provides helpers used by
damage and switch handling. Ankimon uses these handlers to cover abilities that
the pinned engine does not model completely.

The reference is Pokémon Showdown (``data/abilities.ts`` and ``sim/``). The
abilities Legends: Z-A introduced (Aura Guard, Dragonize, Eelevate, Fire Mane,
Mega Sol, Piercing Drill, Spicy Spray) are flagged ``isNonstandard: "Future"``
there, so their details may still change. Three engine handlers are replaced
rather than added to: Parental Bond (was 1.25x power on one hit), Skill Link
(covered six moves) and Fairy/Dark Aura (Aura Break cancelled them instead of
reversing them).

Some Mega abilities have nothing to act on in Ankimon's one-on-one wild battles
and are deliberately not registered: Healer and Stalwart are doubles-only, and team
swaps (where Regenerator would heal) happen outside the engine.
harness/checks/probe_mega_abilities.py fails for any Mega or Primal ability that
is neither checked there nor listed as having no effect.
"""

import re

from ...poke_engine import constants, damage_calculator, instruction_generator
from ...poke_engine.config import ShowdownConfig
from ...poke_engine.objects import Pokemon
from ...poke_engine.special_effects.abilities import (
    end_of_turn,
    modify_attack_against,
    modify_attack_being_used,
    on_switch_in,
)
from ..ability_rules.entry import IMPOSTER, transform
from ..ability_rules.residual import guards_indirect
from ..ability_rules.suppression import effective_ability, effective_weather
from ..ability_rules.traits import becomes, trait

DELTA_STREAM = "deltastream"

# Each strong weather and the ability that keeps it up. Showdown clears one as
# soon as no active Pokémon has its ability any more.
STRONG_WEATHER_SOURCES = {
    constants.DESOLATE_LAND: "desolateland",
    constants.HEAVY_RAIN: "primordialsea",
    DELTA_STREAM: "deltastream",
}
_PRIMAL_WEATHERS = (constants.DESOLATE_LAND, constants.HEAVY_RAIN)
_PARADOX_ABILITIES = {"protosynthesis", "quarkdrive"}

# Private keys the attacker's ability stashes on its move dict for later stages.
_MEGA_SOL = "_ankimon_mega_sol"
_PIERCED_PROTECT = "_ankimon_pierced_protect"
PARENTAL_BOND = "_ankimon_parental_bond"

_VERSION = 1


def _ability_id(name):
    return re.sub(r"[^a-z0-9]", "", str(name or "").lower())


# --- Moves a Mega ability changes while they are being used -------------------

_NO_TYPE_CHANGE = frozenset(
    {
        "judgment",
        "multiattack",
        "naturalgift",
        "revelationdance",
        "technoblast",
        "terrainpulse",
        "weatherball",
    }
)


def dragonize(
    attacking_move,
    defending_move,
    attacking_pokemon,
    defending_pokemon,
    first_move,
    weather,
):
    """Normal-type moves become Dragon-type with 1.2x power (Mega Feraligatr)."""
    if (
        attacking_move[constants.TYPE] == "normal"
        and attacking_move[constants.ID] not in _NO_TYPE_CHANGE
    ):
        attacking_move = attacking_move.copy()
        attacking_move[constants.BASE_POWER] = int(
            attacking_move[constants.BASE_POWER] * 1.2
        )
        attacking_move[constants.TYPE] = "dragon"
    return attacking_move


def normalize(
    attacking_move,
    defending_move,
    attacking_pokemon,
    defending_pokemon,
    first_move,
    weather,
):
    """Every move becomes Normal-type with 1.2x power (Skitty, Delcatty)."""
    if attacking_move[constants.ID] in _NO_TYPE_CHANGE:
        return attacking_move
    return {
        **attacking_move,
        constants.BASE_POWER: attacking_move[constants.BASE_POWER] * 1.2,
        constants.TYPE: "normal",
    }


def firemane(
    attacking_move,
    defending_move,
    attacking_pokemon,
    defending_pokemon,
    first_move,
    weather,
):
    """1.5x Attack and Sp. Atk for Fire-type moves (Mega Pyroar)."""
    if attacking_move[constants.TYPE] == "fire":
        attacking_move = attacking_move.copy()
        attacking_move[constants.BASE_POWER] *= 1.5
    return attacking_move


def megasol(
    attacking_move,
    defending_move,
    attacking_pokemon,
    defending_pokemon,
    first_move,
    weather,
):
    """The holder's own moves act as if the sun were out (Mega Meganium).

    Modelled: the sun's damage modifier (see :func:`_wrap_calculate_modifier`)
    and Solar Beam/Solar Blade firing without a charging turn. Desolate Land and
    Primordial Sea still decide whether a Fire or Water move works at all.
    """
    attacking_move = attacking_move.copy()
    attacking_move[_MEGA_SOL] = True
    if attacking_move[constants.ID] in ("solarbeam", "solarblade"):
        attacking_move[constants.FLAGS] = attacking_move[constants.FLAGS].copy()
        attacking_move[constants.FLAGS].pop(constants.CHARGE, None)
    return attacking_move


def piercingdrill(
    attacking_move,
    defending_move,
    attacking_pokemon,
    defending_pokemon,
    first_move,
    weather,
):
    """Contact moves hit through Protect for a quarter of the damage (Mega Excadrill)."""
    flags = attacking_move[constants.FLAGS]
    if (
        constants.CONTACT in flags
        and constants.PROTECT in flags
        and any(
            vs in constants.PROTECT_VOLATILE_STATUSES
            for vs in defending_pokemon.volatile_status
        )
    ):
        attacking_move = attacking_move.copy()
        attacking_move[constants.FLAGS] = {
            k: v for k, v in flags.items() if k != constants.PROTECT
        }
        attacking_move[_PIERCED_PROTECT] = True
    return attacking_move


_NO_PARENTAL_BOND = frozenset(
    {
        "dragondarts",
        "dynamaxcannon",
        "endeavor",
        "explosion",
        "finalgambit",
        "fling",
        "iceball",
        "rollout",
        "selfdestruct",
    }
)


def parentalbond(
    attacking_move,
    defending_move,
    attacking_pokemon,
    defending_pokemon,
    first_move,
    weather,
):
    """Mark a move that strikes twice (Mega Kangaskhan).

    The engine approximated Parental Bond as 1.25x power on one hit, so a move's
    effects happened once: Power-Up Punch raised Attack by one stage instead of
    two. The bridge's damage wrapper now lands the second hit itself, at a
    quarter of the damage and after the first hit's guaranteed self-boost.
    """
    if (
        attacking_move[constants.CATEGORY] not in constants.DAMAGING_CATEGORIES
        or attacking_move.get("multihit")
        or attacking_move.get("ohko")
        or constants.CHARGE in attacking_move[constants.FLAGS]
        or attacking_move[constants.ID] in _NO_PARENTAL_BOND
    ):
        return attacking_move
    attacking_move = attacking_move.copy()
    attacking_move[PARENTAL_BOND] = True
    return attacking_move


# Fairy Aura (Mega Floette) and Dark Aura boost every move of their type on the
# field by 1.33x; Aura Break (Mega Zygarde) reverses that into 0.75x. The engine's
# handlers only switched the aura off when Aura Break was present.
def _aura_multiplier(other):
    return 0.75 if other.ability == "aurabreak" else 1.33


def _aura_user(aura_type):
    def aura(
        attacking_move,
        defending_move,
        attacking_pokemon,
        defending_pokemon,
        first_move,
        weather,
    ):
        if attacking_move[constants.TYPE] == aura_type:
            attacking_move = attacking_move.copy()
            attacking_move[constants.BASE_POWER] *= _aura_multiplier(defending_pokemon)
        return attacking_move

    return aura


def _aura_target(aura_type, ability):
    def aura(attacking_move, attacking_pokemon, defending_pokemon):
        # A shared aura counts once; the attacker's handler already applied it.
        if (
            attacking_move[constants.TYPE] == aura_type
            and attacking_pokemon.ability != ability
        ):
            attacking_move = attacking_move.copy()
            attacking_move[constants.BASE_POWER] *= _aura_multiplier(attacking_pokemon)
        return attacking_move

    return aura


# --- Moves a Mega ability changes while they are aimed at it -------------------


def auraguard(attacking_move, attacking_pokemon, defending_pokemon):
    """Contact moves deal half damage to the holder (Mega Lucario Z)."""
    if constants.CONTACT in attacking_move[constants.FLAGS]:
        attacking_move = attacking_move.copy()
        attacking_move[constants.BASE_POWER] *= 0.5
    return attacking_move


def eelevate(attacking_move, attacking_pokemon, defending_pokemon):
    """The holder floats like Levitate (Mega Eelektross)."""
    return modify_attack_against.levitate(
        attacking_move, attacking_pokemon, defending_pokemon
    )


# --- Entry and end of turn ------------------------------------------------------


def deltastream(
    state, attacking_side, attacking_pokemon, defending_side, defending_pokemon
):
    """Strong winds (Mega Rayquaza). Like the primal weathers, it replaces any weather."""
    if state.weather == DELTA_STREAM:
        return None
    return [(constants.MUTATOR_WEATHER_START, DELTA_STREAM, state.weather)]


def baddreams(
    state, attacking_side, attacking_pokemon, defending_side, defending_pokemon
):
    """A sleeping foe loses 1/8 of its max HP each turn (Mega Darkrai)."""
    foe = defending_pokemon
    if foe.hp <= 0 or guards_indirect(foe, attacking_pokemon):
        return None
    if foe.status != constants.SLEEP and effective_ability(foe, attacking_pokemon) != "comatose":
        return None
    return (
        constants.MUTATOR_DAMAGE,
        defending_side,
        min(foe.hp, max(1, round(0.125 * foe.maxhp))),
    )


# Abilities Trace cannot copy: Showdown's ``notrace`` flag.
_NOT_TRACEABLE = frozenset(
    {
        "asoneglastrier",
        "asonespectrier",
        "battlebond",
        "comatose",
        "commander",
        "disguise",
        "embodyaspectcornerstone",
        "embodyaspecthearthflame",
        "embodyaspectteal",
        "embodyaspectwellspring",
        "flowergift",
        "forecast",
        "hungerswitch",
        "iceface",
        "illusion",
        "imposter",
        "multitype",
        "neutralizinggas",
        "poisonpuppeteer",
        "powerconstruct",
        "powerofalchemy",
        "protosynthesis",
        "quarkdrive",
        "receiver",
        "rkssystem",
        "schooling",
        "shieldsdown",
        "stancechange",
        "teraformzero",
        "terashell",
        "terashift",
        "trace",
        "zenmode",
        "zerotohero",
    }
)


def apply_trace(entrant, foe):
    """Copy the foe's ability onto an entering Trace holder (Mega Alakazam, Mega Meowstic).

    The engine has no instruction that changes an ability, so this edits the
    battler directly. That is safe because it runs while the bridge prepares the
    battle, outside outcome exploration. Returns the copied ability or None.
    """
    if entrant.ability != "trace" or foe is None or foe.hp <= 0:
        return None
    if (
        not foe.ability
        or foe.ability in _NOT_TRACEABLE
        or entrant.item == "abilityshield"
    ):
        return None
    entrant.ability = foe.ability
    return foe.ability


def clear_abandoned_strong_weather(mutator):
    """End a strong weather whose source has left the field (Showdown's ``onEnd``)."""
    state = mutator.state
    source = STRONG_WEATHER_SOURCES.get(state.weather)
    if source is None:
        return
    for side in (state.user, state.opponent):
        if side.active.hp > 0 and side.active.ability == source:
            return
    mutator.apply_one((constants.MUTATOR_WEATHER_START, None, state.weather))


def _refresh_booster_energy(mutator):
    """Recalculate Paradox ability boosts after a field or weather change."""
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
        active_boosts = {
            flag for flag in holder.volatile_status if flag.startswith(ability)
        }
        if holder.hp <= 0 or effective_ability(holder, foe) is None:
            holder.volatile_status.difference_update(active_boosts)
            from_booster.discard(side)
            continue
        if side in from_booster:
            continue
        if ability == "quarkdrive":
            field_active = state.field == constants.ELECTRIC_TERRAIN
        else:
            field_active = effective_weather(holder, foe, state.weather) in (
                constants.SUN,
                constants.DESOLATE_LAND,
            )
        if field_active and active_boosts:
            continue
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


def _apply_entry_ability(mutator, side, other):
    """Apply the entrant's ability, including Ankimon's Intimidate interactions."""
    from .items import _effective_boost

    entrant = mutator.get_side(side).active
    foe = mutator.get_side(other).active
    apply_trace(entrant, foe)
    if entrant.ability == IMPOSTER:
        transform(mutator, side, other)
    if entrant.ability == "intimidate":
        if constants.SUBSTITUTE in foe.volatile_status:
            return
        if foe.ability == "contrary":
            mutator.boost(
                other, constants.ATTACK, _effective_boost(foe, constants.ATTACK, 1)
            )
            return
        if foe.attack_boost == -constants.MAX_BOOSTS:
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


# --- Reactions to a landed hit ---------------------------------------------------

_ON_HIT_DEFENDER = frozenset({"berserk", "spicyspray", "innardsout"})
#: The stat a knockout raises for each of these. Eelevate raises the holder's best.
_RAISED_BY_KO = {
    "asoneglastrier": constants.ATTACK,
    "asonespectrier": constants.SPECIAL_ATTACK,
    "chillingneigh": constants.ATTACK,
    "grimneigh": constants.SPECIAL_ATTACK,
    "moxie": constants.ATTACK,
    "soulheart": constants.SPECIAL_ATTACK,
}
_BATTLE_BOND = "battlebond"
_ON_KO_ATTACKER = frozenset({"eelevate", _BATTLE_BOND, *_RAISED_BY_KO})


def _boost(holder, side, stat, stages):
    """One clamped boost instruction, honouring Contrary and Simple, or None."""
    if holder.ability == "contrary":
        stages = -stages
    elif holder.ability == "simple":
        stages *= 2
    current = holder.get_boost_from_boost_string(stat)
    if stages < 0 and (
        holder.ability in constants.IMMUNE_TO_STAT_LOWERING_ABILITIES
        or holder.item in constants.IMMUNE_TO_STAT_LOWERING_ITEMS
    ):
        return None
    new = max(-constants.MAX_BOOSTS, min(constants.MAX_BOOSTS, current + stages))
    if new == current:
        return None
    return (constants.MUTATOR_BOOST, side, stat, new - current)


def _hp_lost(instruction_set, defender, first_added):
    return sum(
        instr[2]
        for instr in instruction_set.instructions[first_added:]
        if instr[0] == constants.MUTATOR_DAMAGE
        and instr[1] == defender
        and instr[2] > 0
    )


def _reactions(mutator, defender, hp_lost):
    """Instructions the abilities of both battlers add after this hit, in the state it left."""
    attacker = instruction_generator.opposite_side[defender]
    holder = instruction_generator.get_side_from_state(mutator.state, defender).active
    striker = instruction_generator.get_side_from_state(mutator.state, attacker).active
    added = []
    ability = effective_ability(holder, striker)
    striker_ability = effective_ability(striker, holder)
    if ability == "berserk" and holder.hp > 0:
        half = holder.maxhp / 2
        if holder.hp <= half < holder.hp + hp_lost:
            added.append(_boost(holder, defender, constants.SPECIAL_ATTACK, 1))
    elif ability == "spicyspray" and striker.hp > 0 and striker.status is None:
        if not instruction_generator.immune_to_status(
            mutator.state, striker, holder, constants.BURN
        ):
            added.append((constants.MUTATOR_APPLY_STATUS, attacker, constants.BURN))
    elif ability == "innardsout" and holder.hp <= 0 and striker.hp > 0:
        if not guards_indirect(striker, holder):
            added.append((constants.MUTATOR_DAMAGE, attacker, min(striker.hp, hp_lost)))

    if holder.hp <= 0 and striker.hp > 0:
        if striker_ability == "eelevate":
            added.append(_boost(striker, attacker, striker.get_highest_stat(), 1))
        elif striker_ability in _RAISED_BY_KO:
            added.append(_boost(striker, attacker, _RAISED_BY_KO[striker_ability], 1))
        elif striker_ability == _BATTLE_BOND:
            spent = trait(striker, "_ankimon_spent")
            if _BATTLE_BOND not in spent:
                stats = constants.ATTACK, constants.SPECIAL_ATTACK, constants.SPEED
                added += [_boost(striker, attacker, stat, 1) for stat in stats]
                added.append(
                    becomes(attacker, striker, _ankimon_spent=spent | {_BATTLE_BOND})
                )
    return [a for a in added if a is not None]


def after_hit(mutator, defender, results, first_added):
    """Add on-hit and knockout ability reactions to every branch where this hit landed."""
    state = mutator.state
    holders = {
        instruction_generator.get_side_from_state(state, defender).active.ability,
        instruction_generator.get_side_from_state(
            state, instruction_generator.opposite_side[defender]
        ).active.ability,
    }
    if not holders & (_ON_HIT_DEFENDER | _ON_KO_ATTACKER):
        return results
    for branch in results:
        if branch.frozen:
            continue
        hp_lost = _hp_lost(branch, defender, first_added)
        if not hp_lost:
            continue
        mutator.apply(branch.instructions)
        try:
            added = _reactions(mutator, defender, hp_lost)
        finally:
            mutator.reverse(branch.instructions)
        for instr in added:
            branch.add_instruction(instr)
    return results


def _guaranteed_self_boosts(move):
    secondary = move.get(constants.SECONDARY) or {}
    if secondary.get(constants.CHANCE) == 100:
        boosts = (secondary.get(constants.SELF) or {}).get(constants.BOOSTS)
        if boosts:
            return boosts
    return None


def parental_bond_second_hit(
    mutator, defender, attacking_move, results, first_added, resolve
):
    """Land Parental Bond's second strike on every branch where the first one connected.

    ``resolve(damage, branch)`` resolves a strike the way the bridge's damage
    wrapper does (review scaling included) and returns the resulting branches.
    The first hit's guaranteed self-boost is applied before the second hit is
    calculated, as in the games; the engine applies the move's boost once more
    afterwards, so Power-Up Punch ends up raising Attack by two stages.
    """
    attacker = instruction_generator.opposite_side[defender]
    boosts = _guaranteed_self_boosts(attacking_move)
    fixed = attacking_move[constants.ID] in damage_calculator.SPECIAL_LOGIC_MOVES
    second_move = {k: v for k, v in attacking_move.items() if k != PARENTAL_BOND}
    out = []
    for branch in results:
        if branch.frozen or not _hp_lost(branch, defender, first_added):
            out.append(branch)
            continue
        mutator.apply(branch.instructions)
        pre = []
        try:
            striker_side = instruction_generator.get_side_from_state(
                mutator.state, attacker
            )
            target_side = instruction_generator.get_side_from_state(
                mutator.state, defender
            )
            striker, target = striker_side.active, target_side.active
            damage = None
            if striker.hp > 0 and target.hp > 0:
                for stat, stages in (boosts or {}).items():
                    instr = _boost(striker, attacker, stat, stages)
                    if instr is not None:
                        mutator.apply_one(instr)
                        pre.append(instr)
                conditions = {
                    constants.REFLECT: target_side.side_conditions[constants.REFLECT],
                    constants.LIGHT_SCREEN: target_side.side_conditions[
                        constants.LIGHT_SCREEN
                    ],
                    constants.AURORA_VEIL: target_side.side_conditions[
                        constants.AURORA_VEIL
                    ],
                    constants.WEATHER: mutator.state.weather,
                    constants.TERRAIN: mutator.state.field,
                }
                rolls = damage_calculator._calculate_damage(
                    striker,
                    target,
                    second_move,
                    conditions=conditions,
                    calc_type=ShowdownConfig.damage_calc_type,
                )
                if rolls:
                    damage = int(sum(rolls) / len(rolls))
                    if not fixed:
                        damage = max(1, int(damage * 0.25)) if damage > 0 else 0
            if pre:
                mutator.reverse(pre)
        finally:
            mutator.reverse(branch.instructions)
        if not damage:
            out.append(branch)
            continue
        for instr in pre:
            branch.add_instruction(instr)
        out.extend(resolve(damage, branch, second_move))
    return out


# --- Skill Link ---------------------------------------------------------------------
# The engine has no multi-hit strikes. It folds each multi-hit move's hits into its
# power (Bullet Seed and eight others x3.2 in modify_move.tailslap, which skips a
# Skill Link holder), and its own Skill Link handler then multiplied power by five
# for six of those moves only: a Skill Link Bone Rush or Scale Shot hit once.

# Every hit landing, for the moves whose later hits roll accuracy again; the
# engine's own handlers set an average for these.
_ALL_HITS_POWER = {"tripleaxel": 120, "triplekick": 60, "populationbomb": 200}


def skilllink(
    attacking_move,
    defending_move,
    attacking_pokemon,
    defending_pokemon,
    first_move,
    weather,
):
    """2-to-5-hit moves always hit five times (Mega Heracross)."""
    hits = attacking_move.get("multihit")
    move_id = attacking_move[constants.ID]
    if isinstance(hits, (list, tuple)):
        attacking_move = attacking_move.copy()
        attacking_move[constants.BASE_POWER] *= hits[-1]
    elif move_id in _ALL_HITS_POWER:
        attacking_move = attacking_move.copy()
        attacking_move[constants.BASE_POWER] = _ALL_HITS_POWER[move_id]
    return attacking_move


# --- Engine wrappers ---------------------------------------------------------------


def _wrap_calculate_modifier(original):
    """Delta Stream, Mega Sol and Piercing Drill's damage modifiers."""

    def calculate_modifier(
        attacker, defender, defending_types, attacking_move, conditions
    ):
        weather = conditions.get(constants.WEATHER)
        if attacking_move.get(_MEGA_SOL) and weather not in _PRIMAL_WEATHERS:
            conditions = {**conditions, constants.WEATHER: constants.SUN}
        modifier = original(
            attacker, defender, defending_types, attacking_move, conditions
        )
        if weather == DELTA_STREAM and "flying" in defending_types:
            # Strong winds: the Flying type takes neutral damage from what it is weak to.
            vs_flying = damage_calculator.type_effectiveness_modifier(
                attacking_move[constants.TYPE], ["flying"]
            )
            if vs_flying > 1:
                modifier /= vs_flying
        if attacking_move.get(_PIERCED_PROTECT):
            modifier *= 0.25
        return modifier

    calculate_modifier._ankimon_battle_abilities = _VERSION
    calculate_modifier._ankimon_wrapped_function = original
    return calculate_modifier


def _wrap_flinched(original):
    """Steadfast: flinching raises the holder's Speed by one stage (Mega Mewtwo X)."""

    def get_instructions_from_flinched(mutator, attacker, instruction):
        active = instruction_generator.get_side_from_state(
            mutator.state, attacker
        ).active
        flinched = constants.FLINCH in active.volatile_status
        instruction = original(mutator, attacker, instruction)
        if flinched and active.ability == "steadfast" and active.hp > 0:
            foe = instruction_generator.get_side_from_state(
                mutator.state, instruction_generator.opposite_side[attacker]
            ).active
            boost = (
                None
                if effective_ability(active, foe) is None
                else _boost(active, attacker, constants.SPEED, 1)
            )
            if boost is not None:
                mutator.apply_one(boost)
                instruction.add_instruction(boost)
        return instruction

    get_instructions_from_flinched._ankimon_battle_abilities = _VERSION
    get_instructions_from_flinched._ankimon_wrapped_function = original
    return get_instructions_from_flinched


def _unwrapped(fn):
    while getattr(fn, "_ankimon_battle_abilities", None) is not None:
        fn = fn._ankimon_wrapped_function
    return fn


def _is_grounded(self):
    if self.ability == "eelevate":
        return False
    return _original_is_grounded(self)


_original_is_grounded = getattr(
    Pokemon.is_grounded, "_ankimon_wrapped_function", Pokemon.is_grounded
)
_is_grounded._ankimon_wrapped_function = _original_is_grounded


def install():
    """Register every handler above with the engine. Idempotent and reload-safe."""
    modify_attack_being_used.ability_lookup.update(
        {
            "dragonize": dragonize,
            "normalize": normalize,
            "firemane": firemane,
            "megasol": megasol,
            "piercingdrill": piercingdrill,
            "parentalbond": parentalbond,
            "skilllink": skilllink,
            "fairyaura": _aura_user("fairy"),
            "darkaura": _aura_user("dark"),
        }
    )
    modify_attack_against.ability_lookup.update(
        {
            "auraguard": auraguard,
            "eelevate": eelevate,
            "fairyaura": _aura_target("fairy", "fairyaura"),
            "darkaura": _aura_target("dark", "darkaura"),
        }
    )
    on_switch_in.ability_lookup["deltastream"] = deltastream
    # ability_end_of_turn dispatches through the module's globals().
    end_of_turn.baddreams = baddreams

    constants.IRREVERSIBLE_WEATHER.add(DELTA_STREAM)
    # Mold Breaker and friends ignore these, as Showdown's ``breakable`` flag says.
    constants.BYPASSABLE_ABILITIES.update({"auraguard", "eelevate"})

    Pokemon.is_grounded = _is_grounded
    damage_calculator.calculate_modifier = _wrap_calculate_modifier(
        _unwrapped(damage_calculator.calculate_modifier)
    )
    instruction_generator.get_instructions_from_flinched = _wrap_flinched(
        _unwrapped(instruction_generator.get_instructions_from_flinched)
    )


# --- Outside battle ---------------------------------------------------------------


def held_item_works(holder, foe):
    """Whether an item in ``holder``'s hand does anything in front of ``foe``.

    Klutz switches it off, unless Neutralizing Gas switches off Klutz.
    """
    return (
        _ability_id(getattr(holder, "ability", None)) != "klutz"
        or _ability_id(getattr(foe, "ability", None)) == "neutralizinggas"
    )


#: The abilities that keep a Pokémon from fleeing, by id, and their English names.
TRAPPING_ABILITIES = {
    "arenatrap": "Arena Trap",
    "magnetpull": "Magnet Pull",
    "shadowtag": "Shadow Tag",
}


def traps_player(enemy, main):
    """The ability with which a wild Pokémon stops the player's from fleeing, or None.

    Shadow Tag holds everyone but another holder, Arena Trap those on the ground, and
    Magnet Pull Steel types. As in the main series, a Ghost-type, Run Away and a held
    Smoke Ball all still get away, and Neutralizing Gas switches it off.
    """
    if enemy is None or main is None or getattr(enemy, "hp", 0) <= 0:
        return None
    trap = _ability_id(getattr(enemy, "ability", None))
    own = _ability_id(getattr(main, "ability", None))
    item = _ability_id(getattr(main, "held_item", None))
    types = {_ability_id(t) for t in getattr(main, "type", None) or []}
    if (
        trap not in TRAPPING_ABILITIES
        or own in ("runaway", "neutralizinggas")
        or item == "smokeball"
        or "ghost" in types
    ):
        return None
    if trap == "shadowtag":
        held = own != trap
    elif trap == "magnetpull":
        held = "steel" in types
    else:
        floats = own in ("levitate", "eelevate") or item == "airballoon"
        held = "flying" not in types and not floats
    return trap if held else None
