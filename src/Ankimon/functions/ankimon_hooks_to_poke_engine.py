import random
from collections import defaultdict
import copy
import itertools
import traceback
from typing import Union

from ..poke_engine import constants
from ..services import services
import math

from ..poke_engine.battle import Move
from ..poke_engine.objects import Pokemon, State, StateMutator, Side
from ..poke_engine.helpers import normalize_name
from ..poke_engine.find_state_instructions import get_all_state_instructions
from ..poke_engine import instruction_generator
from ..pyobj.error_handler import show_warning_with_traceback

# Shared state used as bare module globals below; bound to the live registry
# objects by core.bind_runtime_globals() after composition.
ankimon_tracker_obj = None
settings_obj = None

# Private keys that ``_install_on_hit_boost_items`` stashes on a move dict and the
# damage wrapper below consumes: the boost payload the holder's item is about to
# add, and the item that is spent adding it. They ride on the move instead of the
# move's ``BOOSTS`` because the engine resolves a boost payload through one elif
# chain (find_state_instructions) in which a SECONDARY always wins: a top-level
# BOOSTS is read only for a move that has no secondary effect, which silently drops
# it for 17 of the engine's 37 damaging Electric moves, Thunderbolt included.
_ON_HIT_BOOSTS_KEY = "_ankimon_on_hit_boosts"
_ON_HIT_ITEM_KEY = "_ankimon_on_hit_item"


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


def _on_hit_item_triggers(mutator, instruction_set, defender, boosts, first_added):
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
        reason.
      * the defender is still standing afterwards. The engine's own faint check in
        ``get_instructions_from_damage`` reads HP from before the killing blow is
        added to the instruction set, so a Pokemon that is about to faint is never
        frozen and would otherwise collect a boost on its way out.
      * the boost has somewhere to go. At the stat cap the engine emits a
        zero-magnitude no-op, and a consumable must not be spent on one.
    """
    if not any(
        instr[0] == constants.MUTATOR_DAMAGE and instr[1] == defender and instr[2] > 0
        for instr in instruction_set.instructions[first_added:]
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


# --- F37: review-based damage multiplier, applied at the poke-engine level ---
# poke_engine.find_state_instructions calls
# ``instruction_generator.get_instructions_from_damage`` via module attribute, so
# wrapping that attribute scales opponent-directed damage by the reviewer
# multiplier during instruction generation (and flags it so the post-hoc pass in
# ``simulate_battle_with_poke_engine`` does not double-apply).
#
# The same wrapper also fans out the on-hit held-item boosts described above. They
# belong in this one wrapper rather than a second layer over it: a wrapper wrapping
# the wrapper would delegate to a function that already scales damage, and the next
# import would have no way to tell the two layers apart.
#
# Installation is versioned rather than merely guarded (reload-safe singletons). A
# bare "already wrapped?" guard is only correct while the wrapper never gains a
# feature: an in-process reload on top of an older generation would find the flag
# set, skip the definition, and leave that older wrapper running -- which is exactly
# how a Cell Battery holder would sit through a whole session doing nothing after an
# update, since the item registration below would still stash a payload that the
# older wrapper does not know how to read.
_DAMAGE_WRAPPER_VERSION = 3


def _damage_wrapper_version(fn):
    """Which generation of the Ankimon damage wrapper ``fn`` is; 0 for none."""
    version = getattr(fn, "_ankimon_damage_wrapper_version", None)
    if version is not None:
        return version
    # Version 1 predates the version attribute and marked itself with a boolean.
    return 1 if getattr(fn, "_ankimon_review_wrapped", False) else 0


def _pristine_damage_fn(fn, version):
    """The untouched engine function underneath ``fn``, or None if unrecoverable.

    Replacing an older wrapper means calling what IT was calling; delegating to the
    old wrapper itself would scale review damage twice.
    """
    if version == 0:
        return fn
    original = getattr(fn, "_ankimon_wrapped_function", None)
    if original is None:
        # Version 1 kept the original in a module global instead of an attribute --
        # this very dict on an in-place reload, and the superseded module's dict
        # when the add-on is reloaded into a fresh module object.
        original = getattr(fn, "__globals__", {}).get(
            "_original_get_instructions_from_damage"
        )
    if original is None or _damage_wrapper_version(original):
        return None
    return original


_installed_damage_fn = instruction_generator.get_instructions_from_damage
_installed_damage_wrapper_version = _damage_wrapper_version(_installed_damage_fn)
_original_get_instructions_from_damage = _pristine_damage_fn(
    _installed_damage_fn, _installed_damage_wrapper_version
)

if (
    _original_get_instructions_from_damage is not None
    and _installed_damage_wrapper_version < _DAMAGE_WRAPPER_VERSION
):

    def _wrapped_get_instructions_from_damage(
        mutator, defender, damage, accuracy, attacking_move, instruction
    ):
        # Everything this call appends starts here. The instruction set arrives
        # carrying the whole turn so far, and an on-hit item must only read the
        # blow it is reacting to. Read before delegating, and only for a move that
        # actually carries a payload -- callers that do not (the F37 unit tests
        # among them) hand this wrapper an opaque instruction stand-in.
        on_hit_boosts = attacking_move.get(_ON_HIT_BOOSTS_KEY)
        first_added = len(instruction.instructions) if on_hit_boosts else 0
        if (
            defender == constants.OPPONENT
            and attacking_move.get(_ME_FIRST_BOOST_KEY)
            and damage is not None
        ):
            # Me First's 1.5x boost lands here, after the engine has resolved
            # any dynamic base power (Electro Ball, Low Kick, Grass Knot and the
            # rest live in modify_move and replace the stored base power of 0
            # during damage generation). Rewriting BASE_POWER on the copy would
            # give those moves a near-zero power instead.
            boost = attacking_move[_ME_FIRST_BOOST_KEY]
            if damage > 0:
                damage = max(1, math.floor(damage * boost))
            else:
                damage = math.floor(damage * boost)
        if (
            defender == constants.OPPONENT
            and hasattr(mutator, "review_based_damage_multiplier")
            and damage is not None
        ):
            if damage > 0:
                damage = max(
                    1, math.floor(damage * mutator.review_based_damage_multiplier)
                )
            else:
                damage = math.floor(damage * mutator.review_based_damage_multiplier)
            mutator.review_based_damage_multiplier_applied = True
        results = _original_get_instructions_from_damage(
            mutator, defender, damage, accuracy, attacking_move, instruction
        )

        # Reaching this call already establishes what an on-hit item needs: the move
        # survived every ability and item hook as a damaging move, so the Electric
        # absorbers (Volt Absorb / Lightning Rod / Motor Drive) are out. The engine
        # then freezes the instruction on a miss and on an immune hit (damage == 0),
        # and ``_on_hit_item_triggers`` covers the rest.
        if on_hit_boosts:
            spent_item = attacking_move.get(_ON_HIT_ITEM_KEY)
            boosted = []
            for instruction_set in results:
                if not _on_hit_item_triggers(
                    mutator, instruction_set, defender, on_hit_boosts, first_added
                ):
                    boosted.append(instruction_set)
                    continue
                for fired in instruction_generator.get_instructions_from_boosts(
                    mutator, defender, on_hit_boosts, True, instruction_set
                ):
                    if spent_item is not None:
                        fired.add_instruction(
                            (
                                constants.MUTATOR_CHANGE_ITEM,
                                defender,
                                None,
                                spent_item,
                            )
                        )
                    boosted.append(fired)
            results = boosted
        return results

    _wrapped_get_instructions_from_damage._ankimon_review_wrapped = True
    _wrapped_get_instructions_from_damage._ankimon_damage_wrapper_version = (
        _DAMAGE_WRAPPER_VERSION
    )
    _wrapped_get_instructions_from_damage._ankimon_wrapped_function = (
        _original_get_instructions_from_damage
    )
    instruction_generator.get_instructions_from_damage = (
        _wrapped_get_instructions_from_damage
    )


# --- Non-canonical form-id tolerance for engine pokedex lookups ---------------
# Ankimon battles Mega/Gmax/regional forms (actual_id >= 10000, e.g. "golurkmega",
# "darkraimega" — Golurk/Darkrai have no real Mega) whose normalized id is NOT a
# Smogon pokedex key. The vendored engine's weight-based moves (Heavy Slam / Heat
# Crash / Low Kick / Grass Knot) index ``pokedex[pokemon.id][WEIGHT]`` directly, so
# such a form raised ``KeyError``. That error is caught, but the handler
# (show_warning_with_traceback) then builds a Qt dialog — and mobile bulk
# auto-resolve runs on a worker thread, where constructing a QWidget is a C++-level
# abort ("force-close" after ~230 reviews, once a Mega/Gmax battler is drawn).
#
# The engine is a git submodule (its edits are lost on ``git submodule update``),
# so instead of patching it we install a form-tolerant *view* of its pokedex on the
# modules that do id-keyed lookups. A missing form id resolves to the longest base
# species key it starts with (``golurkmega`` -> ``golurk``); canonical ids pass
# through unchanged, so battle behaviour for known Pokemon is identical. Applied
# once and idempotent under the reload-safe-singletons module reload (it always
# wraps the raw data-module dict, never a previously installed view).
from ..poke_engine.data import pokedex as _engine_pokedex

_pokedex_key_cache = {}


def resolve_pokedex_key(name):
    """Return an engine-pokedex key for ``name`` (itself if canonical, else the
    longest base-species key it starts with), or ``None`` if nothing matches."""
    if name in _engine_pokedex:
        return name
    if name in _pokedex_key_cache:
        return _pokedex_key_cache[name]
    best = None
    for key in _engine_pokedex:
        if name.startswith(key) and (best is None or len(key) > len(best)):
            best = key
    _pokedex_key_cache[name] = best
    return best


class _FormTolerantPokedex:
    """Read-through view of the engine pokedex that resolves non-canonical form
    ids to their base species so id-keyed lookups (notably weight-based moves)
    never KeyError. Every other mapping operation delegates to the real pokedex."""

    __slots__ = ("_base",)
    # Only ever returned for a totally unresolvable id (no base-species prefix
    # exists) — eff. impossible for real data, since base species are always
    # present; a neutral weight keeps weight-based moves functional regardless.
    _FALLBACK = {constants.WEIGHT: 100.0}

    def __init__(self, base):
        self._base = base

    def __getitem__(self, key):
        base = self._base
        if key in base:
            return base[key]
        resolved = resolve_pokedex_key(key)
        return base[resolved] if resolved is not None else self._FALLBACK

    def __contains__(self, key):
        return key in self._base

    def __iter__(self):
        return iter(self._base)

    def __len__(self):
        return len(self._base)

    def get(self, key, default=None):
        return self._base.get(key, default)

    def keys(self):
        return self._base.keys()

    def values(self):
        return self._base.values()

    def items(self):
        return self._base.items()


def _patch_engine_constants():
    # 'allies' is the doubles target for Howl, Life Dew, Jungle Healing and Lunar
    # Blessing, but the engine never listed it as self-targeting, so anything keyed
    # on MOVE_TARGET_SELF resolved to the defender. In practice that is Howl alone:
    # the boost target in find_state_instructions flipped to the opponent, so the
    # player buffed the wild Pokemon's Attack. (The heals are unaffected -- recovery
    # goes through get_instructions_from_attacker_recovery, which keys on
    # heal_target, not on this list.) Ankimon is singles-only, so 'allies' is always
    # the user.
    if "allies" not in constants.MOVE_TARGET_SELF:
        constants.MOVE_TARGET_SELF.append("allies")


def _install_form_tolerant_pokedex():
    # Patch the modules whose lookups are keyed by a live battler's id/name. The
    # weight moves in modify_move are the confirmed crash; damage_calculator's
    # (terastallize-gated) STAB lookup is guarded defensively too. Always wraps the
    # raw dict so a module reload can't nest views.
    from ..poke_engine.special_effects.moves import modify_move
    from ..poke_engine import damage_calculator

    view = _FormTolerantPokedex(_engine_pokedex)
    modify_move.pokedex = view
    damage_calculator.pokedex = view


def _install_two_turn_release():
    """End semi-invulnerability when the committed attack misses or is interrupted."""
    from ..poke_engine import find_state_instructions

    resolve_move = find_state_instructions.get_state_instructions_from_move
    if getattr(resolve_move, "_ankimon_two_turn_release", False):
        return

    def resolve_and_release(mutator, attacking_move, defending_move, attacker,
                            defender, first_move, instructions):
        release = None
        if constants.CHARGE in attacking_move.get(constants.FLAGS, {}):
            # The faster actor may have switched the attacker out or changed
            # its volatiles. Inspect the actual state at this action's start.
            mutator.apply(instructions.instructions)
            try:
                forced = mutator.get_side(attacker).active.forced_move()
                if forced == attacking_move[constants.ID]:
                    release = (constants.MUTATOR_REMOVE_VOLATILE_STATUS, attacker, forced)
            finally:
                mutator.reverse(instructions.instructions)

        outcomes = resolve_move(mutator, attacking_move, defending_move, attacker,
                                defender, first_move, instructions)
        if release:
            # The engine's damage handler releases an ordinary hit or miss.
            # Frozen and immune outcomes skip it. Complete those outcomes
            # here so the next actor sees the attacker back on the field.
            for outcome in outcomes:
                if release not in outcome.instructions:
                    outcome.add_instruction(release)
        return outcomes

    resolve_and_release._ankimon_two_turn_release = True
    find_state_instructions.get_state_instructions_from_move = resolve_and_release


def _install_stancechange_compat():
    """Support Shield's explicit id and reversible stats for all Aegislash forms.

    poke-engine uses ``aegislash`` for Shield Forme, while Ankimon serializes
    that same battler as ``aegislashshield``. Temporarily translate only for
    the engine call and restore the live object even if the engine raises.
    The engine also puts current HP in its old-stat tuple, but its mutator
    reverses that field into max HP. Correct it before outcome exploration.
    """
    from ..poke_engine.special_effects.abilities import before_move

    original_stancechange = before_move.stancechange
    if getattr(original_stancechange, "_ankimon_stancechange_compat", False) == 2:
        return

    def patched_stancechange(
        state, attacking_side, attacking_move, attacking_pokemon, defending_pokemon
    ):
        original_id = attacking_pokemon.id
        if original_id not in ("aegislashshield", "aegislash", "aegislashblade"):
            return original_stancechange(
                state,
                attacking_side,
                attacking_move,
                attacking_pokemon,
                defending_pokemon,
            )

        original_maxhp = attacking_pokemon.maxhp
        if original_id == "aegislashshield":
            attacking_pokemon.id = "aegislash"
        try:
            instructions = original_stancechange(
                state,
                attacking_side,
                attacking_move,
                attacking_pokemon,
                defending_pokemon,
            )
        finally:
            attacking_pokemon.id = original_id

        if instructions is None:
            return None
        return [
            (instr[0], instr[1], instr[2], (original_maxhp, *instr[3][1:]))
            if instr[0] == constants.MUTATOR_CHANGE_STATS and instr[1] == attacking_side
            else instr
            for instr in instructions
        ]

    # Version the guard so hot-reloading over the older id-only adapter still
    # installs this correction, while repeated installation remains idempotent.
    patched_stancechange._ankimon_stancechange_compat = 2
    before_move.stancechange = patched_stancechange


# Abilities the ENGINE implements that do nothing to an incoming boost payload but
# transform it, and so may be replayed over an on-hit item's boost. The allowlist is
# load-bearing rather than cautious: most of the engine's defender-ability hooks
# REPLACE a move's BOOSTS (stamina sets {defense: 1}), which would swallow the item's
# payload and hand back the ability's own.
_STAT_STAGE_ABILITIES = frozenset({"contrary"})

# Stage multipliers the engine does NOT implement, mapped to their factor. Replaying
# a payload through the engine only works for an ability it has a handler for, and
# 'simple' appears nowhere in its ability hooks -- only in BYPASSABLE_ABILITIES -- so
# the engine would hand the payload straight back and the battery would be spent on
# an undoubled +1. These are applied on this side instead, which is why they cannot
# simply join the allowlist above.
_STAGE_MULTIPLIER_ABILITIES = {"simple": 2}

# Abilities that switch a held item off. The engine models no item-disabling ability
# at all -- 'klutz' appears nowhere in it, and ``item_modify_attack_against`` invokes
# a registered callback unconditionally -- and nothing upstream strips the item
# either, since ``to_engine_format`` passes ability and held item through side by
# side. So an on-hit item has to ask this itself before it fires.
_ITEM_DISABLING_ABILITIES = frozenset({"klutz"})

# Bumped when the shape of what an on-hit effect stashes on a move changes, or when
# what it stashes it FOR does, so an in-process reload replaces an older shim instead
# of leaving it registered. Version 2 added the Simple and Klutz interactions: a v1
# shim stashes a payload this wrapper still understands, but one that is +1 under
# Simple and present at all under Klutz.
_ON_HIT_ITEM_VERSION = 2


def _ability_suppressed(attacking_pokemon, defending_pokemon):
    """Whether the engine would treat the defender's ability as switched off.

    Mirrors the guard at the top of the engine's ``ability_modify_attack_against``:
    Neutralizing Gas on either side turns both abilities off, and a mold-breaker
    attacker ignores a defender ability the engine lists as bypassable.

    Mirrored rather than read back out of that dispatcher by probing it with an
    ability it does implement, because such a probe answers this question only for as
    long as the ability probed with stays implemented AND stays a detectable
    transform. A submodule bump that renamed Contrary's handler would leave the probe
    reporting every defender as suppressed -- Simple quietly no longer doubling and,
    worse, Klutz quietly no longer disabling. Only the three-line structure is copied
    here: WHICH abilities suppress and which are bypassable is still read from the
    engine's own constants, so a bump that adds to either set is picked up for free.
    """
    if (
        attacking_pokemon.ability == "neutralizinggas"
        or defending_pokemon.ability == "neutralizinggas"
    ):
        return True
    return (
        attacking_pokemon.ability in constants.ABILITIES_THAT_IGNORE_OTHER_ABILITIES
        and defending_pokemon.ability in constants.BYPASSABLE_ABILITIES
    )


def _install_on_hit_boost_items():
    """Give Cell Battery its battle effect: +1 Attack when hit by an Electric move.

    Ankimon sells Cell Battery (items.csv id 589) and lets any Pokemon hold it, and
    the held item does reach the engine -- ``to_engine_format`` normalizes
    "cell-battery" to "cellbattery" and passes it to ``Pokemon.item``. The engine
    just has no entry for it in ``item_modify_attack_against``, so the item sat on
    its holder doing nothing at all. The engine is a git submodule (edits there are
    lost on ``git submodule update``), so the effect is registered from this side.

    The engine's own equivalent, ``weaknesspolicy``, sets the move's ``BOOSTS`` and
    lets find_state_instructions apply them to the defender. That route is not usable
    here: the boost payload is resolved by one elif chain in which a SECONDARY wins,
    so a top-level BOOSTS never survives Thunderbolt, Thunder, Spark, Thunder Punch,
    Discharge or Volt Tackle -- 17 of the 37 damaging Electric moves. (The same
    shadowing already makes weaknesspolicy and the on-hit abilities Stamina,
    Justified, Weak Armor and Steam Engine inert against those moves. Repairing the
    chain would move outcomes for about ten abilities, so it is left alone here.)
    Instead the boost is stashed on the move under ``_ON_HIT_BOOSTS_KEY`` and fanned
    out by the damage wrapper at the top of this module, which also means the
    ability's own ``BOOSTS`` is never touched.

    Cell Battery is consumed, as the real item is: the wrapper emits a reversible
    change_item instruction alongside the boost, and only when the boost has a stage
    left to move. That is a deliberate difference from the engine's own one-shot
    items (weaknesspolicy, whiteherb, airballoon), which it models as reusable
    because ``modify_attack_against`` returns a move dict and cannot emit an
    instruction -- a limit of that hook, not of the engine. This effect does its work
    in the instruction wrapper, where the instruction is expressible. Consumption is
    scoped to the encounter: the item lives on the engine State, which
    ``simulate_battle_with_poke_engine`` never writes back to the Pokemon object and
    rebuilds from it on every reset.

    Three holder abilities change the outcome here and the engine applies none of
    them on this path: Contrary inverts the boost, Simple doubles it, and Klutz stops
    the item firing at all. Each is handled on this side, and each honours the
    engine's own suppression rules -- so Neutralizing Gas hands a Klutz holder its
    battery back, and a mold-breaker attacker leaves Simple's doubling off.
    """
    from ..poke_engine.damage_calculator import type_effectiveness_modifier
    from ..poke_engine.special_effects.abilities.modify_attack_against import (
        ability_modify_attack_against,
    )
    from ..poke_engine.special_effects.items import modify_attack_against

    def _through_stat_stage_ability(boosts, attacking_pokemon, defending_pokemon):
        """Replay the holder's stat-stage ability over the boost the item adds.

        poke-engine runs a defender's ability hook BEFORE its item hook, so a boost
        an item adds afterwards never meets Contrary: the holder would gain +1 Attack
        where the mechanic says it loses one. The payload is handed back to the
        engine's own ability hook on a synthetic opponent-targeting move carrying
        nothing but these boosts, so the suppression rules (neutralizinggas,
        mold-breaker-style bypass) stay the engine's rather than a second copy of
        them, and only the abilities on ``_STAT_STAGE_ABILITIES`` are routed through
        it.

        Simple has to be applied on this side instead. It doubles a stage change, but
        the engine has no handler for it, so replaying the payload would return it
        unchanged and spend the battery on a +1. No Pokemon has both abilities, so
        the two branches never compete for one payload. The doubled payload is
        deliberately NOT clamped here: ``_effective_boost`` already decides whether a
        partial raise is still worth spending the item on and the engine's boost
        generator clamps what it emits, so a Simple holder at +5 takes the one stage
        it has left and a holder at the cap keeps its battery.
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
        multiplier = _STAGE_MULTIPLIER_ABILITIES.get(defending_pokemon.ability)
        if multiplier is not None and not _ability_suppressed(
            attacking_pokemon, defending_pokemon
        ):
            return {stat: stages * multiplier for stat, stages in boosts.items()}
        return boosts

    def _on_hit_boost(move_type, stat, stages):
        def effect(attacking_move, attacking_pokemon, defending_pokemon):
            # Klutz switches the item off, so the hit lands but the battery neither
            # boosts nor is spent -- refusing here, before anything is stashed, is
            # what keeps BOTH of those out of the wrapper's hands. Suppression-aware
            # on purpose: Neutralizing Gas turns Klutz off as well, and then the
            # battery works normally, so an unconditional check on the ability name
            # would be wrong in exactly that matchup.
            if defending_pokemon.ability in _ITEM_DISABLING_ABILITIES and (
                not _ability_suppressed(attacking_pokemon, defending_pokemon)
            ):
                return attacking_move
            # Requiring a damaging category rules out the Electric-absorbing
            # abilities (Volt Absorb / Lightning Rod / Motor Drive): they run first
            # and turn the move into a STATUS move carrying their own boost.
            if (
                attacking_move[constants.CATEGORY] not in constants.DAMAGING_CATEGORIES
                or attacking_move[constants.TYPE] != move_type
            ):
                return attacking_move
            try:
                if type_effectiveness_modifier(move_type, defending_pokemon.types) == 0:
                    return attacking_move
            except KeyError:
                # Unrecognised type id. The engine's own damage path raises on this
                # same lookup moments later; an item must not be what breaks first.
                return attacking_move

            attacking_move = attacking_move.copy()
            attacking_move[_ON_HIT_BOOSTS_KEY] = _through_stat_stage_ability(
                {stat: stages}, attacking_pokemon, defending_pokemon
            )
            attacking_move[_ON_HIT_ITEM_KEY] = defending_pokemon.item
            return attacking_move

        return effect

    # item id -> (triggering move type, boosted stat, stages). Absorb Bulb (588),
    # Snowball (689) and Luminous Moss (688) are the same shape and are also in
    # Ankimon's item list; they are left for a follow-up so this change stays
    # reviewable against one item's documented behaviour.
    on_hit_boosts = {
        "cellbattery": ("electric", constants.ATTACK, 1),
    }
    for item_name, (move_type, stat, stages) in on_hit_boosts.items():
        installed = modify_attack_against.item_lookup.get(item_name)
        if installed is not None and (
            getattr(installed, "__module__", None) == modify_attack_against.__name__
            or getattr(installed, "_ankimon_on_hit_item_version", 0)
            >= _ON_HIT_ITEM_VERSION
        ):
            # An entry defined in the engine's own module means a submodule bump
            # implements the item natively now, and that must win over this shim;
            # the same shim version means a reload is a no-op. Anything older is
            # replaced -- leaving an earlier shim installed would pair a stale
            # payload with the current wrapper.
            continue
        effect = _on_hit_boost(move_type, stat, stages)
        effect.__name__ = item_name
        effect._ankimon_on_hit_item_version = _ON_HIT_ITEM_VERSION
        modify_attack_against.item_lookup[item_name] = effect


def _leaf_guard_protects(weather, holder, opponent, *, opposing_move=False):
    if holder.ability != "leafguard" or holder.item == "utilityumbrella":
        return False
    if opponent.hp > 0 and opponent.ability in ("airlock", "cloudnine", "neutralizinggas"):
        return False
    if opposing_move and opponent.ability in constants.ABILITIES_THAT_IGNORE_OTHER_ABILITIES:
        return False
    return weather in (constants.SUN, constants.DESOLATE_LAND)


def _install_leaf_guard_compat():
    """Add sunlight status immunity and cover the engine effects that bypass it."""
    from functools import partial

    from ..poke_engine import find_state_instructions
    from ..poke_engine.special_effects.items import end_of_turn

    original_immunity = instruction_generator.immune_to_status
    if getattr(original_immunity, "_ankimon_leaf_guard", False):
        return
    original_move = find_state_instructions.update_attacking_move

    def immune_to_status(state, defending_pkmn, attacking_pkmn, status):
        if defending_pkmn.ability == "leafguard":
            opponent = state.opponent.active
            if defending_pkmn is opponent:
                opponent = state.user.active
            # Toxic Spikes passes the holder as both arguments.
            if _leaf_guard_protects(
                state.weather, defending_pkmn, opponent,
                opposing_move=attacking_pkmn is not defending_pkmn,
            ):
                return True
        return original_immunity(state, defending_pkmn, attacking_pkmn, status)

    def status_orb(original, state, side, holder, other_side, opponent):
        if _leaf_guard_protects(state.weather, holder, opponent):
            return None
        return original(state, side, holder, other_side, opponent)

    def update_attacking_move(
        attacking_side, attacking_pokemon, defending_pokemon, attacking_move,
        defending_move, first_move, weather, terrain,
    ):
        move = original_move(
            attacking_side, attacking_pokemon, defending_pokemon, attacking_move,
            defending_move, first_move, weather, terrain,
        )
        # Rest has a separate healing effect and Yawn sets a volatile status.
        # Read the resolved target so Magic Bounce can reflect Yawn.
        if move[constants.ID] in ("rest", "yawn"):
            if move[constants.TARGET] == constants.SELF:
                protected = _leaf_guard_protects(weather, attacking_pokemon, defending_pokemon)
            else:
                protected = _leaf_guard_protects(
                    weather, defending_pokemon, attacking_pokemon, opposing_move=True
                )
            if protected:
                return find_state_instructions.lookup_move(constants.DO_NOTHING_MOVE)
        return move

    immune_to_status._ankimon_leaf_guard = True
    instruction_generator.immune_to_status = immune_to_status
    end_of_turn.flameorb = partial(status_orb, end_of_turn.flameorb)
    end_of_turn.toxicorb = partial(status_orb, end_of_turn.toxicorb)
    find_state_instructions.update_attacking_move = update_attacking_move


def _apply_engine_patch(patch):
    """Apply one hardening patch, recording a failure without propagating it.

    Never let a hardening patch break battle import; the raw engine still works
    for every canonical Pokemon, which is the overwhelming majority. The patches
    are independent, so a failure in one must not swallow the others.

    Failing silently, though, is how a lost patch becomes an unexplainable bug
    report months later: without _patch_engine_constants Howl's boost goes back
    on the opponent, and without _install_stancechange_compat Aegislash keeps the
    wrong stance. Log it instead. ``services.logger`` is None until the registry
    is populated (headless imports, Tier-1 harness), so the record is best-effort
    by design and its own failure must not escape either.
    """
    try:
        patch()
    except Exception as e:
        logger = getattr(services, "logger", None)
        if logger is None:
            return
        try:
            logger.log(
                "error",
                f"poke-engine compatibility patch {patch.__name__} failed: {e}",
            )
        except Exception:
            pass


_apply_engine_patch(_install_two_turn_release)
_apply_engine_patch(_patch_engine_constants)
_apply_engine_patch(_install_form_tolerant_pokedex)
_apply_engine_patch(_install_stancechange_compat)
_apply_engine_patch(_install_leaf_guard_compat)
_apply_engine_patch(_install_on_hit_boost_items)


def reset_stat_boosts(pokemon: Pokemon) -> Pokemon:
    """
    Resets all stat boosts of a given Pokemon to zero.

    Args:
        pokemon (Pokemon): The Pokemon whose stat boosts will be reset.

    Returns:
        Pokemon: The same Pokemon object with all stat boosts reset to zero.
    """
    pokemon.attack_boost = 0
    pokemon.defense_boost = 0
    pokemon.special_attack_boost = 0
    pokemon.special_defense_boost = 0
    pokemon.speed_boost = 0
    pokemon.accuracy_boost = 0
    pokemon.evasion_boost = 0
    return pokemon


def reset_side(pokemon: Pokemon, side_conditions: Union[dict, None] = None) -> Side:
    """
    Resets and returns a new Side object for the given Pokemon with default or provided side conditions.

    If no side conditions are provided, a default set with all conditions initialized to zero is used.

    Args:
        pokemon (Pokemon): The active Pokemon for the side.
        side_conditions (Union[dict, None], optional): A dictionary of side conditions to apply.
            If None, defaults to all conditions set to zero.

    Returns:
        Side: A new Side object with the specified active Pokemon, an empty reserve,
              default wish and future sight settings, and the given or default side conditions.
    """
    if side_conditions is None:
        side_conditions = defaultdict(
            int,
            {
                "stealthrock": 0,
                "spikes": 0,
                "toxicspikes": 0,
                "tailwind": 0,
                "reflect": 0,
                "lightscreen": 0,
                "auroraveil": 0,
                "protect": 0,
            },
        )
    side = Side(
        active=pokemon,
        reserve={},
        wish=(0, 0),
        side_conditions=side_conditions,
        future_sight=(0, 0),
    )
    return side


class _AnkimonEngineState(State):
    """Keep the active individual's identity alongside the slotted engine state."""

    __slots__ = ("_ankimon_main_individual_id", "_ankimon_main_stats")


def _bind_main_pokemon(state, main_pokemon):
    if not isinstance(state, _AnkimonEngineState):
        state = _AnkimonEngineState(
            state.user, state.opponent, state.weather, state.field, state.trick_room
        )
    state._ankimon_main_individual_id = getattr(main_pokemon, "individual_id", None)
    state._ankimon_main_stats = dict(main_pokemon.stats)
    return state


def sync_active_pokemon_hp(state, main_pokemon):
    """Publish committed HP to this individual's battle without resetting it."""
    individual_id = getattr(main_pokemon, "individual_id", None)
    if (
        state is None
        or individual_id is None
        or str(getattr(state, "_ankimon_main_individual_id", None))
        != str(individual_id)
    ):
        return False
    try:
        max_hp = int(main_pokemon.max_hp)
        current_hp = int(main_pokemon.current_hp)
    except (TypeError, ValueError, OverflowError):
        return False
    if max_hp < 1:
        return False
    state.user.active.maxhp = max_hp
    state.user.active.hp = max(0, min(current_hp, max_hp))
    return True


def sync_active_pokemon_stats(state, main_pokemon):
    """Apply committed training to this individual's ongoing battle in place.

    Engine raw stats can differ from the owner's intrinsic stats after a form
    change. Apply only the intrinsic difference so training preserves that live
    form, as well as HP, boosts, statuses, moves, held items and field conditions.
    The snapshot makes repeated notifications idempotent. Transform retains its
    copied non-HP stats; its HP and the owner's EVs still belong to the original.
    """
    individual_id = getattr(main_pokemon, "individual_id", None)
    if (
        state is None
        or individual_id is None
        or str(getattr(state, "_ankimon_main_individual_id", None))
        != str(individual_id)
    ):
        return False
    active = state.user.active
    if active.id != normalize_name(main_pokemon.name):
        return False

    old_stats = state._ankimon_main_stats
    new_stats = dict(main_pokemon.stats)
    new_evs = tuple(
        main_pokemon.ev.get(stat, 0)
        for stat in ("hp", "atk", "def", "spa", "spd", "spe")
    )
    stat_fields = (
        ("atk", "attack"),
        ("def", "defense"),
        ("spa", "special_attack"),
        ("spd", "special_defense"),
        ("spe", "speed"),
    )
    if constants.TRANSFORM not in active.volatile_status:
        deltas = {stat: new_stats[stat] - old_stats[stat] for stat, _ in stat_fields}
        if active.ability == "stancechange" and active.id in (
            "aegislash",
            "aegislashshield",
            "aegislashblade",
        ):
            # Stance Change leaves the id unchanged and recalculates four stats
            # with the engine's formula. Identify that live form before applying
            # training: a nature's rounding can differ between Blade and Shield.
            from ..poke_engine.helpers import calculate_stats

            stance_fields = tuple(
                zip(
                    stat_fields[:4],
                    (
                        constants.ATTACK,
                        constants.DEFENSE,
                        constants.SPECIAL_ATTACK,
                        constants.SPECIAL_DEFENSE,
                    ),
                )
            )
            for form in ("aegislash", "aegislashblade"):
                base_stats = _engine_pokedex[form][constants.BASESTATS]
                before = calculate_stats(
                    base_stats, active.level, evs=active.evs, nature=active.nature
                )
                if not all(
                    getattr(active, field) == before[engine_stat]
                    for (_, field), engine_stat in stance_fields
                ):
                    continue
                after = calculate_stats(
                    base_stats,
                    main_pokemon.level,
                    evs=new_evs,
                    nature=main_pokemon.nature,
                )
                deltas.update(
                    {
                        stat: after[engine_stat] - before[engine_stat]
                        for (stat, _), engine_stat in stance_fields
                    }
                )
                break
        for stat, field in stat_fields:
            setattr(active, field, getattr(active, field) + deltas[stat])
    active.maxhp = main_pokemon.max_hp
    active.hp = min(active.hp, active.maxhp)
    active.level = main_pokemon.level
    active.nature = main_pokemon.nature
    active.evs = new_evs
    state._ankimon_main_stats = new_stats
    return True


# Me First copies the opponent's move under a temporary key in the engine's
# shared ``all_move_json`` table. The key is unique per simulation: a desktop
# review and a background mobile turn can run at the same time, and one shared key
# let the two overwrite or remove each other's entry mid-turn.
_ME_FIRST_TEMP_KEY_PREFIX = "__ankimon_mefirst_copy__"
_me_first_temp_keys = itertools.count()
# Set on the copied move dict and consumed by the damage wrapper above. The 1.5x
# boost lands after the engine resolves dynamic base power instead of on a stored
# base power, which several damaging moves do not have.
_ME_FIRST_BOOST_KEY = "_ankimon_mefirst_boost"
_ME_FIRST_BOOST = 1.5
_ME_FIRST_DISPLAY_KEY = "_ankimon_mefirst_display"


def _is_powder_or_ground_immunity(move_data, defending_pokemon):
    """Whether the engine froze this move because it simply cannot affect the target.

    Mirrors the two checks at the end of the engine's
    ``get_instructions_from_statuses_that_freeze_the_state``: a powder move
    against Grass/Overcoat, and an Electric move against a Grounded target. Those
    freeze the state exactly like a prevented action, but the move is still used
    and announced -- so they must not be reported as "can't move".
    """
    if move_data is None:
        return False
    if constants.POWDER in move_data.get(constants.FLAGS, {}) and (
        "grass" in defending_pokemon.types
        or defending_pokemon.ability == "overcoat"
    ):
        return True
    return (
        move_data.get(constants.TYPE) == "electric"
        and "ground" in defending_pokemon.types
    )


def sample_me_first_copy_source(enemy_pokemon, user_move):
    """A damaging move from ``enemy_pokemon``'s moveset for Me First to copy.

    Only used when the opponent's action is suppressed: the battle loop passes
    "splash" instead of a chosen move on Good/Easy rounds, so there is nothing
    to peek at. A genuine Splash (or any other status move) still makes Me
    First fail when no copy source is supplied.
    """
    if normalize_name(str(user_move)) != "mefirst":
        return None
    from ..poke_engine.find_state_instructions import lookup_move

    candidates = []
    for attack in getattr(enemy_pokemon, "attacks", None) or []:
        try:
            move = lookup_move(normalize_name(attack))
        except KeyError:
            continue
        if (
            move.get(constants.CATEGORY) in constants.DAMAGING_CATEGORIES
            and "failmefirst" not in move.get(constants.FLAGS, {})
        ):
            candidates.append(attack)
    return random.choice(candidates) if candidates else None


def _resolve_me_first_move(
    state, main_move_normalized, enemy_move_normalized, copy_source=None
):
    """Return the move Me First copies this turn, or None when it fails.

    ``copy_source`` is only supplied when the opponent's action is suppressed
    (the battle loop passes "splash" on Good/Easy rounds): there is no chosen
    move to peek at, so a damaging move is copied from the opponent's own
    moveset instead. With no copy source a genuine Splash or any other status
    move still makes Me First fail, as it does in the games.
    """
    if main_move_normalized != "mefirst":
        return None
    from ..poke_engine.find_state_instructions import (
        get_effective_priority,
        lookup_move,
        user_moves_first,
    )

    try:
        mefirst_data = lookup_move("mefirst")
        enemy_move_data = lookup_move(enemy_move_normalized)
    except KeyError:
        return None
    # The priority that decides whether Me First may act first, ability and
    # terrain included (Prankster lifts this status move by one).
    mefirst_priority = get_effective_priority(state.user, mefirst_data, state.field)
    if not user_moves_first(state, mefirst_data, enemy_move_data):
        return None

    candidate = enemy_move_data
    display = enemy_move_normalized
    if (
        candidate.get(constants.CATEGORY) not in constants.DAMAGING_CATEGORIES
        or "failmefirst" in candidate.get(constants.FLAGS, {})
    ):
        if copy_source is None:
            return None
        try:
            candidate = lookup_move(normalize_name(copy_source))
        except KeyError:
            return None
        if (
            candidate.get(constants.CATEGORY) not in constants.DAMAGING_CATEGORIES
            or "failmefirst" in candidate.get(constants.FLAGS, {})
        ):
            return None
        display = normalize_name(copy_source)

    copied = dict(candidate)
    copied[_ME_FIRST_DISPLAY_KEY] = display
    # The copy is a damaging move, so it gets none of Me First's ability priority
    # on its own; keep it at the effective priority that made Me First eligible.
    # Otherwise a Prankster user passes eligibility at +1 and the copy falls back
    # to the raw 0, letting a faster opponent slip in first.
    copied[constants.PRIORITY] = mefirst_priority
    copied[_ME_FIRST_BOOST_KEY] = _ME_FIRST_BOOST
    return copied


# Literal engine ids rather than constants attributes: this module is reloaded
# against stand-in modules that only provide the handful of constants a reload
# test exercises, and resolving them here would break that reload.
_USER_PREVENTING_STATUSES = ("slp", "frz", "par")


def _status_prevented(frozen, status, flinched):
    """Whether a freeze flag means the user could not move at all.

    The engine sets ``frozen`` for an immobilizing status, but also later in damage
    generation for a missed attack, an immune hit and a blow that faints the
    target -- none of which is a prevented action. The status (or a flinch) the
    user had when its action resolved is what separates the two.
    """
    return bool(frozen) and (
        status in _USER_PREVENTING_STATUSES or bool(flinched)
    )


def _tagged_state_instructions(mutator, user_move_string, opponent_move_string):
    """The engine's turn outcomes, each tagged with whether the user's action was prevented.

    Mirrors poke_engine.find_state_instructions.get_all_state_instructions, which
    drops the freeze flag of the first mover: the second move's generation resets
    ``instructions.frozen`` on the set it is handed. That flag is exactly the
    engine's own answer to "was this action prevented by status?", and it is
    captured here before the reset. Deriving the answer from the final
    instructions instead cannot work: the opponent's Substitute HP cost and other
    self-directed effects look like the user's own effects, and a successful
    Splash emits no instructions at all, so it looks like a prevented action.

    Equivalent outcomes are merged as the engine merges them, except that two
    outcomes whose prevention flags differ are kept apart -- that is what keeps a
    fully paralysed Splash distinguishable from a Splash that was used.
    """
    from ..poke_engine.find_state_instructions import (
        end_of_turn_triggered,
        get_state_instructions_from_move,
        lookup_move,
        user_moves_first,
    )
    from ..poke_engine.instruction_generator import get_end_of_turn_instructions
    from ..poke_engine.objects import TransposeInstruction

    user_move = lookup_move(user_move_string)
    opponent_move = lookup_move(opponent_move_string)
    bot_moves_first = user_moves_first(mutator.state, user_move, opponent_move)
    instructions = TransposeInstruction(1.0, [], False)

    tagged = []
    if bot_moves_first:
        # The user acts before anything else can change its status.
        user_status = mutator.state.user.active.status
        user_flinched = constants.FLINCH in mutator.state.user.active.volatile_status
        user_outcomes = get_state_instructions_from_move(
            mutator, user_move, opponent_move,
            constants.USER, constants.OPPONENT, True, instructions,
        )
        for user_outcome in user_outcomes:
            prevented = _status_prevented(
                getattr(user_outcome, "frozen", False), user_status, user_flinched
            )
            if prevented and _is_powder_or_ground_immunity(
                user_move, mutator.state.opponent.active
            ):
                prevented = False
            for final in get_state_instructions_from_move(
                mutator, opponent_move, user_move,
                constants.OPPONENT, constants.USER, False, user_outcome,
            ):
                tagged.append((final, prevented))
    else:
        opponent_outcomes = get_state_instructions_from_move(
            mutator, opponent_move, user_move,
            constants.OPPONENT, constants.USER, True, instructions,
        )
        for opponent_outcome in opponent_outcomes:
            # Status the faster opponent inflicted this turn counts: read the
            # user's status at the point its own action actually resolves.
            mutator.apply(opponent_outcome.instructions)
            try:
                user_status = mutator.state.user.active.status
                user_flinched = (
                    constants.FLINCH in mutator.state.user.active.volatile_status
                )
            finally:
                mutator.reverse(opponent_outcome.instructions)
            for final in get_state_instructions_from_move(
                mutator, user_move, opponent_move,
                constants.USER, constants.OPPONENT, False, opponent_outcome,
            ):
                # The user is the last mover in this order, so the surviving
                # flag is the user's own action.
                prevented = _status_prevented(
                    getattr(final, "frozen", False), user_status, user_flinched
                )
                if prevented and _is_powder_or_ground_immunity(
                    user_move, mutator.state.opponent.active
                ):
                    prevented = False
                tagged.append((final, prevented))

    if end_of_turn_triggered(user_move_string, opponent_move_string):
        after_end_of_turn = []
        for instruction_set, prevented in tagged:
            for final in get_end_of_turn_instructions(
                mutator, instruction_set, user_move, opponent_move, bot_moves_first
            ):
                after_end_of_turn.append((final, prevented))
        tagged = after_end_of_turn

    merged = []
    for instruction_set, prevented in tagged:
        for index, (existing, existing_prevented) in enumerate(merged):
            if (
                prevented == existing_prevented
                and instruction_set.has_same_instructions_as(existing)
            ):
                existing.percentage += instruction_set.percentage
                break
        else:
            merged.append((instruction_set, prevented))
    return merged


def _continues_battle(state, main_pokemon, mutator_full_reset):
    """A mid-battle companion change resets both engine sides on their next turn."""
    if state is None or mutator_full_reset != 0:
        return False
    if state.user.active.id != normalize_name(main_pokemon.name):
        return False
    previous_id = getattr(state, "_ankimon_main_individual_id", None)
    current_id = getattr(main_pokemon, "individual_id", None)
    return previous_id is None or str(previous_id) == str(current_id)


def pending_two_turn_moves(state, main_pokemon, mutator_full_reset):
    """Return the player and opponent moves already committed for this round."""
    if _continues_battle(state, main_pokemon, mutator_full_reset):
        return state.user.active.forced_move(), state.opponent.active.forced_move()
    return None, None


def simulate_battle_with_poke_engine(
    main_pokemon: Pokemon,
    enemy_pokemon: Pokemon,
    main_move: str,
    enemy_move: str,
    mutator_full_reset: int,
    state: Union[State, None] = None,
    mefirst_copy_source: Union[str, None] = None,
):
    """
    Simulates a battle between two Pokémon using the poke-engine if available.
    The function selects the Pokémon moves (either provided or random), handles state changes,
    and applies battle instructions based on the current battle state. The function then
    computes and returns the battle results, including damage dealt, missed moves,
    and the updated battle state.

    Args:
        main_pokemon (Pokemon): The user's active Pokémon.
        enemy_pokemon (Pokemon): The opponent's active Pokémon.
        main_move (str or None): The move chosen by the user's Pokémon. If None, a random move will be selected.
        enemy_move (str or None): The move chosen by the opponent's Pokémon. If None, a random move will be selected.
        new_state (State): The current battle state, including the Pokémon's stats, field conditions, etc.
        mutator_full_reset (int): A flag controlling whether the battle state should be reset.

    Returns:
        tuple: A tuple containing:
            - battle_info (dict): A dictionary with the battle header and instructions for each Pokémon move.
            - new_state (State): The updated battle state after the battle simulation.
            - dmg_from_enemy_move (int): The damage dealt to the user's Pokémon by the enemy.
            - dmg_from_user_move (int): The damage dealt to the enemy's Pokémon by the user.
            - mutator_full_reset (int): The flag indicating if the battle state was reset.

    Raises:
        Exception: If any unexpected error occurs during the simulation, the traceback will be printed.

    Notes:
        - If no moves are provided for the Pokémon, a random move is selected.
        - The outcome of the battle is determined based on probability, with weights reflecting typical battle mechanics.
        - The function prints a summary of the battle result, including damage dealt and whether any moves missed.
        - The state mutator is applied to update the battle state after the moves are resolved.
    """

    # If no move is provided, use a random move
    if main_move is None and main_pokemon.attacks:
        main_move = random.choice(main_pokemon.attacks)
    if enemy_move is None and enemy_pokemon.attacks:
        enemy_move = random.choice(enemy_pokemon.attacks)
    if not main_move:
        main_move = "Splash"
    if not enemy_move:
        enemy_move = "Splash"

    if not _continues_battle(state, main_pokemon, mutator_full_reset):
        mutator_full_reset = 1

    try:
        main_move_normalized = normalize_name(main_move)
        enemy_move_normalized = normalize_name(enemy_move)

        # Store only the chosen outcome
        battle_header = {
            "user": {
                "name": main_pokemon.name,
                "level": main_pokemon.level,
                "move": main_move,
            },
            "opponent": {
                "name": enemy_pokemon.name,
                "level": enemy_pokemon.level,
                "move": enemy_move,
            },
        }

        # Create Pokemon objects
        main_pokemon_poke_engine = main_pokemon.to_poke_engine_Pokemon()
        enemy_pokemon_poke_engine = enemy_pokemon.to_poke_engine_Pokemon()

        # Default side_conditions with all needed keys
        side_conditions = defaultdict(
            int,
            {
                "stealthrock": 0,
                "spikes": 0,
                "toxicspikes": 0,
                "tailwind": 0,
                "reflect": 0,
                "lightscreen": 0,
                "auroraveil": 0,
                "protect": 0,
            },
        )

        if state is None:
            state = State(
                user=reset_side(main_pokemon_poke_engine),
                opponent=reset_side(enemy_pokemon_poke_engine),
                weather=None,
                field=None,
                trick_room=False,
            )
            state = _bind_main_pokemon(state, main_pokemon)
        else:
            if mutator_full_reset == 0:  # Combat is ongoing
                pass
            elif mutator_full_reset == 1:  # Reset both sides of the fight
                state.user.active = reset_stat_boosts(state.user.active)
                state.user = reset_side(main_pokemon_poke_engine)
                state.opponent = reset_side(enemy_pokemon_poke_engine)

                # Reset battle_status and volatile_status for both engine state Pokémon
                if hasattr(state.user.active, "battle_status"):
                    state.user.active.battle_status = "fighting"
                if hasattr(state.user.active, "volatile_status"):
                    state.user.active.volatile_status = set()
                if hasattr(state.opponent.active, "battle_status"):
                    state.opponent.active.battle_status = "fighting"
                if hasattr(state.opponent.active, "volatile_status"):
                    state.opponent.active.volatile_status = set()
                # Clear Future Sight state on reset - NEW
                if hasattr(state.user, "future_sight"):
                    state.user.future_sight = (0, 0)
                if hasattr(state.opponent, "future_sight"):
                    state.opponent.future_sight = (0, 0)

                # Also reset the main_pokemon and enemy_pokemon Python objects
                main_pokemon.battle_status = "fighting"
                main_pokemon.volatile_status = set()
                enemy_pokemon.battle_status = "fighting"
                enemy_pokemon.volatile_status = set()

                state.weather = None  # Reset weather to None
                state.field = None  # Reset field to None
                state.trick_room = False  # Reset trick room to None
                state = _bind_main_pokemon(state, main_pokemon)

            else:
                raise ValueError(
                    f"Wrong mutator_full_reset encountered : {mutator_full_reset}"
                )

        mutator = StateMutator(state)

        if settings_obj and settings_obj.get("battle.review_based_damage"):
            mutator.review_based_damage_multiplier = (
                ankimon_tracker_obj.multiplier
                if (ankimon_tracker_obj and hasattr(ankimon_tracker_obj, "multiplier"))
                else 1.0
            )

        if state.opponent.active.hp == 0:
            main_move = "Splash"
            enemy_move = "Splash"
            main_move_normalized = normalize_name(main_move)
            enemy_move_normalized = normalize_name(enemy_move)

        mefirst_copied_move = None
        engine_main_move = main_move_normalized
        copied_move_dict = _resolve_me_first_move(
            state, main_move_normalized, enemy_move_normalized, mefirst_copy_source
        )
        if copied_move_dict is not None:
            mefirst_copied_move = copied_move_dict.get(_ME_FIRST_DISPLAY_KEY)

        # Every possible outcome, each tagged with whether the user's action was
        # prevented by status this turn.
        if copied_move_dict is not None:
            from ..poke_engine.data import all_move_json

            engine_main_move = (
                f"{_ME_FIRST_TEMP_KEY_PREFIX}{next(_me_first_temp_keys)}"
            )
            all_move_json[engine_main_move] = copied_move_dict
            try:
                tagged_outcomes = _tagged_state_instructions(
                    mutator, engine_main_move, enemy_move_normalized
                )
            finally:
                all_move_json.pop(engine_main_move, None)
        else:
            tagged_outcomes = _tagged_state_instructions(
                mutator, engine_main_move, enemy_move_normalized
            )
        transpose_instructions = [outcome for outcome, _ in tagged_outcomes]

        # Randomly select ONE outcome from possible outcomes, using probability weights for the outcomes in actual Pokemon battles
        # e.g. if P(outcome 1):P(outcome 2) = 20% : 80%, then 20% chance to pick outcome 1 (picks randomly)
        weights = [outcome.percentage for outcome in transpose_instructions]
        chosen_outcome = random.choices(transpose_instructions, weights=weights, k=1)[0]
        user_immobilized = next(
            prevented
            for outcome, prevented in tagged_outcomes
            if outcome is chosen_outcome
        )

        if settings_obj and settings_obj.get("battle.review_based_damage"):
            instrs = []
            for instr in chosen_outcome.instructions:
                if instr[0] == constants.DAMAGE and instr[1] == constants.OPPONENT:
                    if hasattr(mutator, "review_based_damage_multiplier_applied"):
                        # Engine-level wrapper already scaled this damage.
                        instrs.append(instr)
                    else:
                        tracker_mult = (
                            ankimon_tracker_obj.multiplier
                            if ankimon_tracker_obj
                            else 1.0
                        )
                        raw_dmg = instr[2]
                        if raw_dmg > 0:
                            mult_dmg = max(1, math.floor(raw_dmg * tracker_mult))
                        else:
                            mult_dmg = math.floor(raw_dmg * tracker_mult)
                        modified_instr = (instr[0], instr[1], mult_dmg) + instr[3:]
                        instrs.append(modified_instr)
                else:
                    instrs.append(instr)
        else:
            instrs = chosen_outcome.instructions

        user_hp_before = int(state.user.active.hp)
        opponent_hp_before = int(state.opponent.active.hp)

        # Capture the per-key state changes (before/after applying instructions)
        # so the reviewer HUD can render what happened this turn — returned below
        # as ``battle_info_changes`` and consumed by battle_loop.
        state_before = copy.deepcopy(mutator.state)
        mutator.apply(instrs)
        # Recovery can produce fractional HP (e.g. half of an odd maximum).
        # Publish the integer health used by saves and the HUD into the cached
        # engine state too, so the next turn cannot resurrect a lost fraction.
        # Keep native instructions and within-turn calculations unchanged.
        for side in (mutator.state.user, mutator.state.opponent):
            side.active.hp = max(0, min(int(side.active.hp), int(side.active.maxhp)))
        state_after = mutator.state
        battle_info_changes = diff_states(state_before, state_after)

        # Save changes from State to Pokemon objects (enhanced for volatile status)
        main_pokemon.hp = state.user.active.hp
        main_pokemon.current_hp = state.user.active.hp
        enemy_pokemon.hp = state.opponent.active.hp
        enemy_pokemon.current_hp = state.opponent.active.hp

        main_pokemon.stat_stages = {
            "atk": state.user.active.attack_boost,
            "def": state.user.active.defense_boost,
            "spa": state.user.active.special_attack_boost,
            "spd": state.user.active.special_defense_boost,
            "spe": state.user.active.speed_boost,
            "accuracy": state.user.active.accuracy_boost,
            "evasion": state.user.active.evasion_boost,
        }

        # Save volatile status from poke-engine state to Pokemon object - NEW
        if hasattr(state.user.active, "volatile_status"):
            main_pokemon.volatile_status = state.user.active.volatile_status.copy()
        elif not hasattr(main_pokemon, "volatile_status"):
            main_pokemon.volatile_status = set()

        # Same for enemy Pokemon
        enemy_pokemon.stat_stages = {
            "atk": state.opponent.active.attack_boost,
            "def": state.opponent.active.defense_boost,
            "spa": state.opponent.active.special_attack_boost,
            "spd": state.opponent.active.special_defense_boost,
            "spe": state.opponent.active.speed_boost,
            "accuracy": state.opponent.active.accuracy_boost,
            "evasion": state.opponent.active.evasion_boost,
        }

        # Save volatile status for enemy - NEW
        if hasattr(state.opponent.active, "volatile_status"):
            enemy_pokemon.volatile_status = state.opponent.active.volatile_status.copy()
        elif not hasattr(enemy_pokemon, "volatile_status"):
            enemy_pokemon.volatile_status = set()

        new_state = copy.deepcopy(state)

        mutator_full_reset = (
            0  # preserve battle state - until something else changes this value
        )

        user_hp_after = int(new_state.user.active.hp)
        opponent_hp_after = int(new_state.opponent.active.hp)

        dmg_from_user_move = int(opponent_hp_before - opponent_hp_after)
        dmg_from_enemy_move = int(user_hp_before - user_hp_after)

        # Reference to the founder and creator of Ankimon, Unlucky-life.
        # Unlucky, we are very proud of you for your work. You are a legend.
        # It's been a pleasure being part of this journey. -- h0tp (and friends)

        if int(chosen_outcome.percentage) == 0:
            unlucky_life = 1
        else:
            unlucky_life = int(chosen_outcome.percentage)

        # On a serious note, the function above is the CHANCE that the chosen_outcome was picked out of ALL
        # the choices in transpose_instructions, based on factors like accuracy rate, the chance to
        # inflict a certain status (like sleep or paralyze), etc.

        battle_effects = []
        for instr in instrs:
            battle_effects.append(list(instr))  # Convert tuples to lists

        battle_info = {
            "battle_header": battle_header,
            "instructions": battle_effects,
            "state": new_state,
            "user_immobilized": user_immobilized,
        }
        if mefirst_copied_move is not None:
            battle_info["mefirst_copied_move"] = mefirst_copied_move

        return (
            battle_info,
            new_state,
            dmg_from_enemy_move,
            dmg_from_user_move,
            mutator_full_reset,
            battle_info_changes,
        )

    except Exception as e:
        show_warning_with_traceback(exception=e, message="Error simulating battle:")


def diff_states(state_before, state_after, path="", changes=None):
    """
    Recursively compare two state objects and return a list of changed attributes.
    Returns changes in format: {'key': path, 'before': value_before, 'after': value_after}
    """
    if changes is None:
        changes = []

    # Handle None cases
    if state_before is None and state_after is None:
        return changes
    if state_before is None or state_after is None:
        changes.append(
            {"key": path or "root", "before": state_before, "after": state_after}
        )
        return changes

    # Handle primitive types (int, float, str, bool)
    if isinstance(state_before, (int, float, str, bool)) or isinstance(
        state_after, (int, float, str, bool)
    ):
        if state_before != state_after:
            changes.append(
                {"key": path or "root", "before": state_before, "after": state_after}
            )
        return changes

    # Handle sets
    if isinstance(state_before, set) or isinstance(state_after, set):
        if state_before != state_after:
            changes.append(
                {"key": path or "root", "before": state_before, "after": state_after}
            )
        return changes

    # Handle tuples
    if isinstance(state_before, tuple) or isinstance(state_after, tuple):
        if state_before != state_after:
            changes.append(
                {"key": path or "root", "before": state_before, "after": state_after}
            )
        return changes

    # Handle lists
    if isinstance(state_before, list) and isinstance(state_after, list):
        # Compare list lengths and elements
        if len(state_before) != len(state_after):
            changes.append(
                {
                    "key": f"{path}.length" if path else "length",
                    "before": len(state_before),
                    "after": len(state_after),
                }
            )

        # Compare elements up to the shorter length
        min_len = min(len(state_before), len(state_after))
        for i in range(min_len):
            new_path = f"{path}[{i}]" if path else f"[{i}]"
            diff_states(state_before[i], state_after[i], new_path, changes)

        # Handle extra elements in longer list
        if len(state_before) > min_len:
            for i in range(min_len, len(state_before)):
                new_path = f"{path}[{i}]" if path else f"[{i}]"
                changes.append(
                    {"key": new_path, "before": state_before[i], "after": None}
                )
        elif len(state_after) > min_len:
            for i in range(min_len, len(state_after)):
                new_path = f"{path}[{i}]" if path else f"[{i}]"
                changes.append(
                    {"key": new_path, "before": None, "after": state_after[i]}
                )
        return changes

    # Handle dictionaries
    if isinstance(state_before, dict) and isinstance(state_after, dict):
        all_keys = set(state_before.keys()) | set(state_after.keys())
        for key in all_keys:
            new_path = f"{path}.{key}" if path else str(key)
            before_val = state_before.get(key, None)
            after_val = state_after.get(key, None)
            diff_states(before_val, after_val, new_path, changes)
        return changes

    # Handle custom objects - check if they're the same type
    if type(state_before) != type(state_after):
        changes.append(
            {"key": path or "root", "before": state_before, "after": state_after}
        )
        return changes

    # Custom class: inherited slots remain part of the battle state too.
    attrs = set()
    for obj in (state_before, state_after):
        # __dict__ attributes
        if hasattr(obj, "__dict__"):
            attrs.update(vars(obj).keys())
        for cls in obj.__class__.__mro__:
            slots = cls.__dict__.get("__slots__", ())
            if isinstance(slots, str):
                slots = (slots,)
            attrs.update(slots)

    if attrs:
        for attr in attrs:
            if attr in ("__dict__", "__weakref__") or attr.startswith("_ankimon_"):
                continue
            before_val = getattr(state_before, attr, None)
            after_val = getattr(state_after, attr, None)
            new_path = f"{path}.{attr}" if path else attr
            diff_states(before_val, after_val, new_path, changes)

    return changes
