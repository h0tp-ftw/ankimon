import random
import threading
from collections import defaultdict
import copy
import traceback
from typing import NamedTuple, Union

from ..poke_engine import constants
from ..services import services
import math

from ..poke_engine.battle import Move
from ..poke_engine.objects import Pokemon, State, StateMutator, Side
from ..poke_engine.helpers import normalize_name
from ..poke_engine.find_state_instructions import get_all_state_instructions
from ..poke_engine import instruction_generator
from ..pyobj.error_handler import show_warning_with_traceback
from . import battle_abilities
from . import ramping_moves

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

# Only the resolved move for this action carries the target used for Nihil Light.
_NIHIL_TARGET = "_ankimon_nihil_target"

# The damage multiplier on the attack Me First copied (see _resolve_me_first_move).
_ME_FIRST_BOOST_KEY = "_ankimon_mefirst_boost"


def _me_first_boosted(damage, move):
    """``damage`` with Me First's boost, when ``move`` is the attack it copied.

    Applied to the rolled damage rather than the copy's base power: variable-power
    moves (Low Kick, Electro Ball, Grass Knot...) store 0 and only get their real
    power while damage is generated.
    """
    boost = move.get(_ME_FIRST_BOOST_KEY)
    if boost and damage and damage > 0:
        return max(1, math.floor(damage * boost))
    return damage


# Whether a side's move was used, and whether it connected, in one branch of a
# simulated turn. The instruction list is the only per-branch data the engine
# carries (TransposeInstruction has __slots__ and copies nothing else), and a
# branch's ``frozen`` flag is reset by whichever side acts next, so a no-op marker
# instruction is the one way to carry either fact to the chosen outcome. Markers
# also keep apart branches the engine would otherwise merge as duplicates: a miss
# and a full paralysis both add nothing, and so does a hit a Substitute absorbs.
# Only a mutator armed by ``_track_move`` gets them, and
# ``simulate_battle_with_poke_engine`` strips them before applying the outcome.
_USER_MOVE_USED = ("_ankimon_user_move_used",)
_USER_MOVE_HIT = ("_ankimon_user_move_hit",)
_USER_MOVE_MARKERS = (_USER_MOVE_USED, _USER_MOVE_HIT)
_OPPONENT_MOVE_USED = ("_ankimon_opponent_move_used",)
_OPPONENT_MOVE_HIT = ("_ankimon_opponent_move_hit",)
_MOVE_MARKERS = {
    constants.USER: _USER_MOVE_MARKERS,
    constants.OPPONENT: (_OPPONENT_MOVE_USED, _OPPONENT_MOVE_HIT),
}
_ALL_MOVE_MARKERS = _MOVE_MARKERS[constants.USER] + _MOVE_MARKERS[constants.OPPONENT]
_TRACKED_MOVES = "_ankimon_tracked_moves"


def is_engine_move(move_name: str) -> bool:
    """Whether the engine can simulate ``move_name`` (it raises on unknown moves)."""
    from ..poke_engine.data import all_move_json

    return normalize_name(move_name) in all_move_json


class BattleItemMatch(NamedTuple):
    """A reason to surface a held item and a relative score within that reason."""

    kind: str
    score: float = 0
    move: str = ""


def _preview_combatant(pokemon):
    # An old save can include a move the current engine doesn't know. Its
    # Pokémon constructor looks up every move, even before a turn is played.
    preview = copy.copy(pokemon)
    preview.attacks = [
        normalize_name(name)
        for name in pokemon.attacks or ()
        if isinstance(name, str) and is_engine_move(name)
    ]
    return preview


def _item_preview_moves(state, names):
    """Resolve damaging moves once, including type changes and ability blocks."""
    from .smart_move_selection import SELF_KO_MOVES, _resolved_move
    from ..poke_engine.damage_calculator import type_effectiveness_modifier

    forced = state.user.active.forced_move() or ramping_moves.rolling_move(
        state.user, names
    )
    for name in [forced] if forced else names:
        if name in SELF_KO_MOVES:
            continue
        try:
            move = _resolved_move(state, name, "splash")
            if (
                move[constants.CATEGORY] not in constants.DAMAGING_CATEGORIES
                or not move[constants.BASE_POWER]
                or not move[constants.ACCURACY]
            ):
                continue
            effectiveness = type_effectiveness_modifier(
                move[constants.TYPE], state.opponent.active.types
            )
        except (KeyError, TypeError, ValueError, AttributeError, ZeroDivisionError):
            # Incomplete/unsupported move data must not block using the bag.
            continue
        yield move, effectiveness


def _battle_item_attacks(state, moves, candidates, matches):
    from ..poke_engine.special_effects.items.modify_attack_being_used import (
        item_modify_attack_being_used,
    )
    from .smart_move_selection import _resolved_move

    player, foe = state.user.active, state.opponent.active
    held = player.item
    for move, effectiveness in moves:
        # Ankimon treats some type immunities as heavy resistance (1/8).
        if effectiveness < 1:
            continue
        for key, item in candidates.items():
            if item == "lifeorb" and player.hp < player.maxhp:
                continue
            # Only resolve actual power modifiers again. Population Bomb
            # handles Wide Lens in the move itself instead of the item hook.
            probe = item_modify_attack_being_used(item, move, player, foe)
            if probe[constants.BASE_POWER] <= move[constants.BASE_POWER] and not (
                item == "widelens" and move[constants.ID] == "populationbomb"
            ):
                continue
            try:
                player.item = item
                boosted = _resolved_move(state, move[constants.ID], "splash")
            finally:
                player.item = held
            gain = (
                boosted[constants.BASE_POWER] - move[constants.BASE_POWER]
            ) * effectiveness
            if gain > 0 and (key not in matches or gain > matches[key].score):
                matches[key] = BattleItemMatch("attack", gain, move[constants.NAME])


def _battle_item_defenses(state, attacks, threats, candidates, matches):
    from ..poke_engine.special_effects.items.modify_attack_against import (
        item_modify_attack_against,
    )

    player, foe = state.user.active, state.opponent.active
    physical = any(m[constants.CATEGORY] == constants.PHYSICAL for m, _ in attacks)
    for move, effectiveness in threats:
        if effectiveness < 0.25:
            continue
        power = move[constants.BASE_POWER]
        current = item_modify_attack_against(player.item, move, foe, player)
        for key, item in candidates.items():
            if item == "eviolite" and not _engine_pokedex.get(player.id, {}).get(
                "evos"
            ):
                continue
            changed = item_modify_attack_against(item, move, foe, player)
            if changed is move:
                continue
            reduction = current[constants.BASE_POWER] - changed[constants.BASE_POWER]
            if reduction > 0:
                kind = "guard"
            elif item == "rockyhelmet" and foe.item != "protectivepads":
                kind = "contact"
            elif item == "covertcloak":
                status = move[constants.SECONDARY].get(constants.STATUS)
                if status and instruction_generator.immune_to_status(
                    state, player, foe, status
                ):
                    continue
                kind = "secondary"
            elif (
                item == "cellbattery"
                and physical
                and changed.get(_ON_HIT_BOOSTS_KEY, {}).get(constants.ATTACK, 0) > 0
                and player.attack_boost < constants.MAX_BOOSTS
            ):
                kind = "battery"
            else:
                continue
            score = (reduction if reduction > 0 else power) * effectiveness
            if key not in matches or score > matches[key].score:
                matches[key] = BattleItemMatch(kind, score, move[constants.NAME])


def battle_item_matchups(main, enemy, items, *, live_state=None, reset=1):
    """Preview the current matchup on a private copy. Never roll or play a turn."""
    from ..poke_engine.find_state_instructions import user_moves_first
    from .smart_move_selection import _build_state

    if not items or not enemy or min(main.current_hp, enemy.hp) <= 0:
        return {}
    attacker, defender = _preview_combatant(main), _preview_combatant(enemy)
    state = _build_state(attacker, defender, live_state, reset)
    player, foe = state.user.active, state.opponent.active
    candidates = {key: normalize_name(key) for key in items}
    matches = {}
    attacks = list(_item_preview_moves(state, attacker.attacks))
    _battle_item_attacks(state, attacks, candidates, matches)

    # Compare defenses against the same incoming move before either item
    # modifies it. The opponent's ability, item, field and boosts still apply.
    incoming = copy.copy(state)
    incoming.user, incoming.opponent = state.opponent, state.user
    held, player.item = player.item, None
    try:
        threats = list(_item_preview_moves(incoming, defender.attacks))
    finally:
        player.item = held
    _battle_item_defenses(state, attacks, threats, candidates, matches)

    contact_status = {"static": constants.PARALYZED, "flamebody": constants.BURN}
    for key, item in candidates.items():
        if item == "choicescarf":
            # Account for priority, speed stages, weather and Trick Room.
            slower = [
                (a, b)
                for a, _ in attacks
                for b, _ in threats
                if not user_moves_first(state, a, b)
            ]
            try:
                player.item = item
                if any(user_moves_first(state, a, b) for a, b in slower):
                    matches[key] = BattleItemMatch("speed")
            finally:
                player.item = held
        elif (
            item == "protectivepads"
            and foe.ability in contact_status
            and any(constants.CONTACT in a[constants.FLAGS] for a, _ in attacks)
            and not instruction_generator.immune_to_status(
                state, player, foe, contact_status[foe.ability]
            )
        ):
            matches[key] = BattleItemMatch("pads", move=foe.ability)
    return matches


def _no_state_change(*_args):
    return None


def _track_move(mutator, side, move_id):
    """Mark, per branch, whether ``side`` uses ``move_id`` and whether it hits."""
    setattr(
        mutator, _TRACKED_MOVES, {**getattr(mutator, _TRACKED_MOVES, {}), side: move_id}
    )
    for (opcode,) in _MOVE_MARKERS[side]:
        mutator.apply_instructions[opcode] = _no_state_change
        mutator.reverse_instructions[opcode] = _no_state_change


def _track_user_move(mutator, move_id):
    _track_move(mutator, constants.USER, move_id)


def _is_tracked_move(mutator, side, move):
    tracked = getattr(mutator, _TRACKED_MOVES, {}).get(side)
    return (
        tracked is not None
        and isinstance(move, dict)
        and move.get(constants.ID) == tracked
    )


def _charging_turn(move):
    """``update_attacking_move`` turns a two-turn move's first turn into a status move."""
    return (
        constants.CHARGE in move.get(constants.FLAGS, {})
        and move.get(constants.CATEGORY) == constants.STATUS
        and move.get(constants.VOLATILE_STATUS) == move.get(constants.ID)
    )


def _mark_unfrozen(outcomes, marker):
    for outcome in outcomes:
        if not outcome.frozen:
            outcome.add_instruction(marker)


def _move_landed(move_id, used, hit):
    """Whether the player's move landed: a damaging move hit, a status move ran."""
    from ..poke_engine.data import all_move_json

    move = all_move_json.get(move_id) or {}
    if move.get(constants.CATEGORY) in constants.DAMAGING_CATEGORIES:
        return hit
    return used


# Why a strike did nothing, per attacking side, so the battle text can say so. A
# missed hit, a hit into Protect and a hit a Substitute absorbs all leave the
# target's HP untouched, and without a message the turn reads as a bug. Carried
# the same way as the player-move markers above: a no-op instruction in the
# branch, armed per mutator, stripped from the chosen outcome before it is applied.
_MOVE_OUTCOME = "_ankimon_move_outcome"
MOVE_MISSED = "missed"
MOVE_PROTECTED = "protected"
MOVE_HIT_SUBSTITUTE = "substitute"


# Whether a side got to act at all, or was stopped by its own condition first: full
# paralysis, sleep, freeze or a flinch. The battle text needs it to say "X is
# paralyzed! It can't move!" only on the turns it really couldn't. Armed together
# with the outcome markers, and stripped the same way.
_ACTED = {
    constants.USER: ("_ankimon_user_acted",),
    constants.OPPONENT: ("_ankimon_opponent_acted",),
}

# Marks an unfrozen damaging strike for recharge moves (including Substitute hits,
# Endure at 1 HP where MUTATOR_DAMAGE is stripped, and 1-damage vs full-HP Sturdy).
# Armed per resolve_move call by ``_install_recharge_moves`` and stripped immediately
# after inspection so callers never see it.
_RECHARGE_HIT = "_ankimon_recharge_hit"
_RECHARGE_HIT_MARKERS = {
    constants.USER: (_RECHARGE_HIT, constants.USER),
    constants.OPPONENT: (_RECHARGE_HIT, constants.OPPONENT),
}


def _tracks_recharge_hits(mutator):
    apply_instructions = getattr(mutator, "apply_instructions", None)
    return isinstance(apply_instructions, dict) and _RECHARGE_HIT in apply_instructions


def _track_move_outcomes(mutator):
    """Have this mutator's simulated strikes record a miss, Protect or Substitute,
    and whether each side acted."""
    for opcode in (_MOVE_OUTCOME, *(marker[0] for marker in _ACTED.values())):
        mutator.apply_instructions[opcode] = _no_state_change
        mutator.reverse_instructions[opcode] = _no_state_change


def _tracks_move_outcomes(mutator):
    apply_instructions = getattr(mutator, "apply_instructions", None)
    return isinstance(apply_instructions, dict) and _MOVE_OUTCOME in apply_instructions


def _defender_guard(mutator, defender, attacking_move, instruction):
    """What stands in front of the defender for this strike: Protect, a Substitute, or None.

    Both are the engine's own tests (``get_state_instructions_from_move`` for Protect,
    ``get_instructions_from_damage`` for a Substitute), read from the state that call
    works on: the turn so far applied, then put back exactly as found. Protect is
    checked from the target's state rather than from ``accuracy is False``, which
    the engine also uses for Soundproof and Armor Tail; the game does not say
    "protected itself" for those.
    """
    flags = attacking_move.get(constants.FLAGS, {})
    attacker = instruction_generator.opposite_side[defender]
    mutator.apply(instruction.instructions)
    try:
        attacking = instruction_generator.get_side_from_state(
            mutator.state, attacker
        ).active
        defending = instruction_generator.get_side_from_state(
            mutator.state, defender
        ).active
        if (
            constants.PROTECT in flags
            and any(
                vs in constants.PROTECT_VOLATILE_STATUSES
                for vs in defending.volatile_status
            )
            and not (attacking.ability == "unseenfist" and constants.CONTACT in flags)
        ):
            return MOVE_PROTECTED
        if (
            constants.SUBSTITUTE in defending.volatile_status
            and constants.SOUND not in flags
            and attacking.ability != "infiltrator"
        ):
            return MOVE_HIT_SUBSTITUTE
        return None
    finally:
        mutator.reverse(instruction.instructions)


def _mark_move_outcomes(defender, accuracy, damage, instruction, guard, results):
    """Tag each branch of one strike with why it did no damage, if it did none.

    The engine resolves a strike in place: the branch where it hits is
    ``instruction`` itself, and the branch where it misses is a frozen copy.

      * Protected: every branch, which is all frozen. A protected OHKO move has
        damage 0, so the engine returns ``instruction`` itself, frozen, rather
        than a miss copy.
      * Otherwise damage 0 is an immunity, which the engine never rolls: no mark.
      * A Substitute is marked on the hit branch.
      * A frozen copy is a miss, unless accuracy was ``False`` (blocked by an
        ability such as Soundproof) or a numeric 0 (a move that fails on its own,
        such as Sucker Punch into a status move).
    """
    attacker = instruction_generator.opposite_side[defender]
    for outcome in results:
        if guard == MOVE_PROTECTED:
            kind = MOVE_PROTECTED if outcome.frozen else None
        elif damage == 0:
            kind = None
        elif outcome is instruction:
            kind = guard
        elif not outcome.frozen or accuracy is False:
            kind = None
        elif accuracy is True or accuracy:
            kind = MOVE_MISSED
        else:
            kind = None
        if kind is not None:
            outcome.add_instruction((_MOVE_OUTCOME, attacker, kind))


def _move_outcomes(instructions):
    """The first outcome marker per attacking side, e.g. ``{"user": "missed"}``."""
    outcomes = {}
    for instr in instructions:
        if instr[0] == _MOVE_OUTCOME:
            outcomes.setdefault(instr[1], instr[2])
    return outcomes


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
# Version 6 applies Endure to every direct strike after review scaling.
# Version 7 marks the branches in which the player's tracked move connects.
# Version 8 marks them for the opponent's tracked move too.
# Version 9 marks a miss, a hit into Protect and a hit on a Substitute.
# Version 10 lands Parental Bond's second hit and the on-hit/knockout ability
# reactions in battle_abilities (Water Compaction, Innards Out, ...).
# Version 11 applies Me First's boost to the attack it copied.
# Version 12 marks unfrozen damaging hits for recharge moves.
# Version 13 substitutes DO_NOTHING_MOVE for recharging sides in get_all_state_instructions.
_DAMAGE_WRAPPER_VERSION = 13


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
        turn_so_far = getattr(instruction, "instructions", None)
        real_instruction = isinstance(turn_so_far, list)
        first_added = len(turn_so_far) if real_instruction else 0
        nihil_target = attacking_move.get(_NIHIL_TARGET)
        if nihil_target is not None and not isinstance(accuracy, bool):
            # The engine divides by the target's evasion after applying this
            # branch's instructions. Cancel just that factor, preserving the
            # attacker's accuracy stages, Protect and No Guard.
            accuracy *= instruction_generator.accuracy_multiplier_lookup[
                nihil_target.evasion_boost
            ]
        # Before review scaling, which multiplies the boosted hit like any other.
        damage = _me_first_boosted(damage, attacking_move)
        if (
            defender == constants.OPPONENT
            and hasattr(mutator, "review_based_damage_multiplier")
            and damage is not None
        ):
            damage = review_scaled_damage(
                damage, attacking_move, mutator.review_based_damage_multiplier
            )
            # This strike has been handled, including fixed damage. Recoil
            # and residuals are still generated by their own engine paths.
            mutator.review_based_damage_multiplier_applied = True

        # A strike that reaches this call unfrozen has been used. The pre-move
        # hook normally marked it already; this covers an in-process reload
        # that kept an older pre-move hook, which is installed behind a plain
        # flag rather than a version like this wrapper.
        attacker = (
            constants.USER if defender == constants.OPPONENT else constants.OPPONENT
        )
        used_marker, hit_marker = _MOVE_MARKERS[attacker]
        tracked = _is_tracked_move(mutator, attacker, attacking_move)
        if (
            tracked
            and not instruction.frozen
            and used_marker not in instruction.instructions
        ):
            instruction.add_instruction(used_marker)

        # A damaging strike that was not already prevented. Immunities (damage 0)
        # are told apart from a protected OHKO move inside _mark_move_outcomes.
        marking_outcomes = (
            _tracks_move_outcomes(mutator)
            and not instruction.frozen
            and damage is not None
        )
        guard = marking_outcomes and _defender_guard(
            mutator, defender, attacking_move, instruction
        )

        resolve_damage = _original_get_instructions_from_damage
        if attacking_move.get("ohko") and damage and not instruction.frozen:
            resolve_damage = _ohko_damage_outcomes
        endure_limit = attacking_move.get("_ankimon_endure_damage")
        if endure_limit == 0 and damage and damage > 0 and not instruction.frozen:
            results = _resolve_endure_at_one_hp(
                resolve_damage, mutator, defender, accuracy, attacking_move, instruction
            )
        else:
            if endure_limit is not None and damage is not None:
                damage = min(damage, endure_limit)
            results = resolve_damage(
                mutator, defender, damage, accuracy, attacking_move, instruction
            )
        # Before the on-hit item fan-out below copies branches, while the hit
        # branch is still ``instruction`` itself.
        if marking_outcomes:
            _mark_move_outcomes(defender, accuracy, damage, instruction, guard, results)

        if real_instruction and damage:
            if attacking_move.get(battle_abilities.PARENTAL_BOND):

                def second_strike(strike_damage, branch, move):
                    strike_damage = _me_first_boosted(strike_damage, move)
                    if defender == constants.OPPONENT and hasattr(
                        mutator, "review_based_damage_multiplier"
                    ):
                        strike_damage = review_scaled_damage(
                            strike_damage, move, mutator.review_based_damage_multiplier
                        )
                    # Endure lasts the whole turn. Its cap on the move was taken
                    # before the first hit, so measure it again from what is left.
                    mutator.apply(branch.instructions)
                    try:
                        target = instruction_generator.get_side_from_state(
                            mutator.state, defender
                        ).active
                        striker = instruction_generator.get_side_from_state(
                            mutator.state, attacker
                        ).active
                        endures = (
                            constants.VOLATILE_ENDURE in target.volatile_status
                            and (not substitute_absorbs_hit(striker, target, move))
                        )
                        endure_limit = max(0, target.hp - 1)
                    finally:
                        mutator.reverse(branch.instructions)
                    if endures and endure_limit == 0:
                        return _resolve_endure_at_one_hp(
                            _original_get_instructions_from_damage,
                            mutator,
                            defender,
                            True,
                            move,
                            branch,
                        )
                    if endures:
                        strike_damage = min(strike_damage, endure_limit)
                    return _original_get_instructions_from_damage(
                        mutator, defender, strike_damage, True, move, branch
                    )

                results = battle_abilities.parental_bond_second_hit(
                    mutator,
                    defender,
                    attacking_move,
                    results,
                    first_added,
                    second_strike,
                )
            results = battle_abilities.after_hit(
                mutator, defender, attacking_move, results, first_added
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

        # The resolver freezes a miss (Protect included), an immune or 0-damage
        # strike and a strike on a fainted target; a move already prevented
        # (flinch, sleep, freeze, paralysis) arrives frozen and stays so.
        if tracked and damage is not None:
            _mark_unfrozen(results, hit_marker)
        if _tracks_recharge_hits(mutator) and damage is not None and damage > 0:
            recharge_marker = _RECHARGE_HIT_MARKERS[attacker]
            for outcome in results:
                if not outcome.frozen and recharge_marker not in outcome.instructions:
                    outcome.add_instruction(recharge_marker)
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
    constants.KNOWN_VOLATILE_STATUSES.update(_recharge_move_ids())
    constants.KNOWN_VOLATILE_STATUSES.add(_MUST_RECHARGE)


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


def review_scaled_damage(damage, move, multiplier):
    if multiplier is None or move.get("ohko"):
        return damage
    scaled = math.floor(damage * multiplier)
    return max(1, scaled) if damage > 0 else scaled


def substitute_absorbs_hit(attacker, defender, move):
    """Match the pinned engine's Substitute check for a direct strike."""
    return (
        constants.SUBSTITUTE in defender.volatile_status
        and constants.SOUND not in move.get(constants.FLAGS, {})
        and attacker.ability != "infiltrator"
    )


def move_hit_probability(move, attacker, defender):
    """Chance for a resolved damaging move to hit, using the engine's stages."""
    accuracy = move.get(constants.ACCURACY, True)
    if accuracy is False:
        return 0.0
    if accuracy is True or "glaiverush" in defender.volatile_status:
        return 1.0
    try:
        accuracy = min(100.0, float(accuracy))
    except (ValueError, TypeError):
        return 1.0

    if move.get("ohko"):
        return max(0.0, accuracy) / 100.0

    stages = instruction_generator.accuracy_multiplier_lookup
    accuracy *= stages[attacker.accuracy_boost]
    if move.get(constants.ID) != "nihillight":
        accuracy /= stages[defender.evasion_boost]
    return max(0.0, min(100.0, accuracy)) / 100.0


def _install_nihil_light():
    """Register the move and share its effective target between AI and battle."""
    from ..poke_engine import damage_calculator, find_state_instructions
    from ..poke_engine.data import all_move_json

    # Nihil Light is Core Enforcer's upgrade: same type, category, accuracy, PP,
    # target and flags, but 200 power (Legends: Z-A). Use the engine's
    # already-loaded record so bridge initialization needs no Pokédex/GUI imports.
    move = copy.deepcopy(all_move_json["coreenforcer"])
    move.update(id="nihillight", name="Nihil Light", basePower=200)
    all_move_json["nihillight"] = move
    calculate = damage_calculator._calculate_damage
    if getattr(calculate, "_ankimon_nihil_light", False):
        return
    update = find_state_instructions.update_attacking_move

    def update_move(
        attacking_side,
        attacking_pokemon,
        defending_pokemon,
        attacking_move,
        defending_move,
        first_move,
        weather,
        terrain,
    ):
        is_nihil_light = attacking_move.get(constants.ID) == "nihillight"
        if is_nihil_light:
            # Item and ability checks (e.g. Wonder Guard) use the same
            # matchup as damage. Only Fairy's Dragon immunity is bypassed.
            defending_pokemon = copy.copy(defending_pokemon)
            defending_pokemon.types = [
                t for t in defending_pokemon.types if t != "fairy"
            ]
        move = update(
            attacking_side,
            attacking_pokemon,
            defending_pokemon,
            attacking_move,
            defending_move,
            first_move,
            weather,
            terrain,
        )
        if is_nihil_light:
            defending_pokemon.special_defense_boost = 0
            move = {**move, _NIHIL_TARGET: defending_pokemon}
            if (
                not isinstance(move[constants.ACCURACY], bool)
                and move_hit_probability(move, attacking_pokemon, defending_pokemon)
                == 1.0
            ):
                # The engine uses True for guaranteed hits. Multiplying and
                # dividing by evasion can round 100% down to a spurious miss.
                move[constants.ACCURACY] = True
        return move

    def calculate_damage(
        attacker, defender, move, conditions=None, calc_type="average"
    ):
        if isinstance(move, dict):
            defender = move.get(_NIHIL_TARGET, defender)
        return calculate(attacker, defender, move, conditions, calc_type)

    calculate_damage._ankimon_nihil_light = True
    damage_calculator._calculate_damage = calculate_damage
    find_state_instructions._calculate_damage = calculate_damage
    find_state_instructions.update_attacking_move = update_move


def _reversal_power(
    side, move, other_move, attacker, defender, first, weather, terrain
):
    hp_band = 48 * attacker.hp // attacker.maxhp
    for threshold, power in ((2, 200), (5, 150), (10, 100), (17, 80), (33, 40)):
        if hp_band < threshold:
            return {**move, constants.BASE_POWER: power}
    return {**move, constants.BASE_POWER: 20}


def review_blocks_ohko(grade):
    return grade in ("again", "hard")


def _fissure_target(attacker, defender):
    """Apply grounding to the target seen by type, item and ability checks for this hit."""
    volatile = defender.volatile_status
    grounded = bool(volatile.intersection(("smackdown", "ingrain"))) or (
        defender.item == "ironball"
        and (defender.ability != "klutz" or attacker.ability == "neutralizinggas")
    )
    if not grounded and not (
        constants.ROOST in volatile and "flying" in defender.types
    ):
        return defender
    target = copy.copy(defender)
    target.types = [t for t in defender.types if t != "flying"]
    if grounded:
        target.volatile_status = volatile.difference(("magnetrise", "telekinesis"))
        if target.ability in ("levitate", "eelevate"):
            target.ability = None
        if target.item == "airballoon":
            target.item = None
    return target


def _ohko_damage_outcomes(mutator, defender, damage, accuracy, move, instruction):
    """Roll the level-based OHKO chance once. An OHKO miss cannot trigger Blunder Policy."""
    miss = None
    if accuracy is not True and accuracy < 100:
        miss = copy.copy(instruction)
        miss.frozen = True
        if not accuracy:
            return [miss]
        miss.update_percentage(1 - accuracy / 100)
        instruction.update_percentage(accuracy / 100)

    damage = max(damage, move.get("_ankimon_substitute_hp", 0))
    # The native hit handles Substitute, knockout boosts and subsequent effects.
    # It always subtracts 1 HP for full-health Sturdy, even after Mold Breaker
    # bypassed it. Hide that ability for this hit only and restore it on exit.
    holder = move.get("_ankimon_bypassed_sturdy")
    if holder is not None:
        holder.ability = None
    try:
        results = _original_get_instructions_from_damage(
            mutator,
            defender,
            damage,
            True,
            move,
            instruction,
        )
    finally:
        if holder is not None:
            holder.ability = "sturdy"
    if miss is not None:
        results.append(miss)
    return results


def _resolve_endure_at_one_hp(
    resolve_damage, mutator, defender, accuracy, move, instruction
):
    """Keep the engine's hit and miss branches when Endure prevents all HP loss."""
    # Native damage=0 means immunity: it suppresses both the accuracy roll and
    # on-hit effects. Resolve a 1-damage strike, with no damage to drain or
    # recoil from, then discard the direct damage and its possible Beast Boost.
    start = len(instruction.instructions)
    move = {**move, constants.DRAIN: None, constants.RECOIL: None}
    results = resolve_damage(mutator, defender, 1, accuracy, move, instruction)
    for outcome in results:
        if outcome.frozen:
            continue
        added = outcome.instructions[start:]
        if added and added[0][:2] == (constants.MUTATOR_DAMAGE, defender):
            end = start + 1
            if len(added) > 1 and added[1][0] == constants.MUTATOR_BOOST:
                end += 1
            del outcome.instructions[start:end]
    return results


def _install_ohko_reversal_flail_logic():
    from contextvars import ContextVar

    from ..business import _load_type_chart
    from ..poke_engine import damage_calculator, find_state_instructions
    from ..poke_engine.special_effects.moves import modify_move

    modify_move.move_lookup.update(reversal=_reversal_power, flail=_reversal_power)
    native_calculate = damage_calculator._calculate_damage
    freeze = instruction_generator.get_instructions_from_statuses_that_freeze_the_state
    if getattr(freeze, "_ankimon_ohko", False):
        return

    update_move = find_state_instructions.update_attacking_move

    def prepare_attack(
        side, attacker, defender, move, other_move, first, weather, terrain
    ):
        ohko = move.get("ohko")
        if (
            constants.VOLATILE_ENDURE in defender.volatile_status
            and not substitute_absorbs_hit(attacker, defender, move)
            # The pinned engine already leaves a full-health Sturdy defender
            # on 1 HP. Capping its input too would leave it on 2.
            and (ohko or defender.ability != "sturdy" or defender.hp != defender.maxhp)
        ):
            move = {**move, "_ankimon_endure_damage": max(0, defender.hp - 1)}
        if not ohko:
            return update_move(
                side, attacker, defender, move, other_move, first, weather, terrain
            )

        level_bonus = attacker.level - defender.level
        immune_type = ohko.lower() if isinstance(ohko, str) else None
        if (
            level_bonus < 0
            or immune_type in defender.types
            or (
                defender.ability == "sturdy"
                and not _ability_suppressed(attacker, defender)
            )
        ):
            return {**move, "_ankimon_ohko_failed": True}

        chance = move[constants.ACCURACY] + level_bonus
        if immune_type and immune_type not in attacker.types:
            chance -= 10
        move = {**move, constants.BASE_POWER: defender.hp}
        if defender.ability == "sturdy":
            move["_ankimon_bypassed_sturdy"] = defender
        if substitute_absorbs_hit(attacker, defender, move):
            move["_ankimon_substitute_hp"] = defender.maxhp / 4

        if move[constants.TYPE] == "ground":
            ground_target = _fissure_target(attacker, defender)
            if ground_target is not defender:
                defender = ground_target
                move["_ankimon_ground_target"] = defender
        # Scrappy bypasses Ghost immunity for Normal and Fighting attacks only.
        if attacker.ability == "scrappy" and move[constants.TYPE] not in (
            "normal",
            "fighting",
        ):
            attacker = copy.copy(attacker)
            attacker.ability = None

        resolved = update_move(
            side, attacker, defender, move, other_move, first, weather, terrain
        )
        if not isinstance(resolved[constants.ACCURACY], bool):
            resolved[constants.ACCURACY] = (
                True if "glaiverush" in defender.volatile_status else min(100, chance)
            )
        return resolved

    chart = _load_type_chart()
    roll_types = ("average", "min", "max", "min_max", "min_max_average", "all")

    def calculate(attacker, defender, move, conditions=None, calc_type="average"):
        if (
            not isinstance(move, dict)
            or not move.get("ohko")
            or calc_type not in roll_types
        ):
            return native_calculate(attacker, defender, move, conditions, calc_type)
        if move[constants.CATEGORY] not in constants.DAMAGING_CATEGORIES:
            return None
        if (
            move.get("_ankimon_ohko_failed")
            or not move[constants.BASE_POWER]
            or move[constants.ACCURACY] is False
        ):
            return [0]
        move_type = move[constants.TYPE]
        defender = move.get("_ankimon_ground_target", defender)
        matchups = chart.get(move_type.capitalize(), {})
        # Foresight and Odor Sleuth both set this volatile on the target.
        if (
            move_type in ("normal", "fighting")
            and constants.VOLATILE_FORESIGHT in defender.volatile_status
        ):
            matchups = {**matchups, "Ghost": 1}
        if any(matchups.get(t.capitalize()) == 0 for t in defender.types):
            return [0]
        if move_type == "ground" and defender.volatile_status.intersection(
            ("magnetrise", "telekinesis")
        ):
            return [0]
        # No Guard can reach a target even during Phantom Force or Shadow Force.
        abilities = (attacker.ability, defender.ability)
        no_guard = "noguard" in abilities and "neutralizinggas" not in abilities
        hidden = defender.volatile_status.intersection(
            ("fly", "bounce", "dive", "phantomforce", "shadowforce", "skydrop")
        )
        if not no_guard and (
            hidden
            or ("dig" in defender.volatile_status and move[constants.ID] != "fissure")
        ):
            return [0]
        return [defender.hp]

    def freeze_failed_ohko(
        mutator, attacker, defender, move, opponent_move, instruction
    ):
        # Frozen on arrival: the attacker flinched. A failed OHKO, frozen below,
        # was still used.
        could_act = not instruction.frozen
        if move.get("ohko") and (
            move.get("_ankimon_ohko_failed")
            or (
                attacker == constants.USER
                and getattr(mutator, "block_player_ohko", False)
            )
        ):
            # This is the engine's pre-hit failure state, shared by misses and
            # prevented attacks. The next actor starts a fresh action.
            instruction.frozen = True
        outcomes = freeze(mutator, attacker, defender, move, opponent_move, instruction)
        # A branch still unfrozen here acts: flinch, sleep, freeze, full paralysis,
        # an Electric move into a Ground type, a powder move into a Grass type and a
        # failed or review-blocked OHKO are frozen by now, and a fainted (or phased)
        # attacker never gets here. A two-turn move is used on the turn it strikes.
        if _is_tracked_move(mutator, attacker, move) and not _charging_turn(move):
            _mark_unfrozen(outcomes, _MOVE_MARKERS[attacker][0])
        # ``instruction`` is the branch where the attacker's condition let it
        # act; full paralysis, sleep and freeze were split off as frozen copies.
        if could_act and _tracks_move_outcomes(mutator):
            instruction.add_instruction(_ACTED[attacker])
        return outcomes

    can_apply_volatile = instruction_generator.can_be_volatile_statused
    end_turn = instruction_generator.get_end_of_turn_instructions
    future_damage = damage_calculator.calculate_futuresight_damage
    # The pinned engine calls the delayed strike's calculator with only the
    # state. Carry this turn's review scaling through that call on this thread.
    delayed_strike_turn = ContextVar("ankimon_delayed_strike_turn", default=None)

    def future_sight_with_endure(
        state, attacking_side_string, future_sight_user, calc_type="average"
    ):
        rolls = future_damage(
            state, attacking_side_string, future_sight_user, calc_type
        )
        mutator = delayed_strike_turn.get()
        from_player = attacking_side_string == constants.USER
        # A paralyzed Endure user has protected and unprotected branches.
        # Resolve review scaling in both before deciding which one survives.
        if (
            from_player
            and mutator is not None
            and hasattr(mutator, "review_based_damage_multiplier")
        ):
            multiplier = mutator.review_based_damage_multiplier
            rolls = [review_scaled_damage(dmg, {}, multiplier) for dmg in rolls]
            mutator.review_based_damage_multiplier_applied = True
        target = state.opponent.active if from_player else state.user.active
        enduring = constants.VOLATILE_ENDURE in target.volatile_status
        if mutator is None and not enduring:
            return rolls
        # A delayed hit is applied before recovery items. Negative HP would
        # count as alive to the engine and let Leftovers revive a knocked-out target.
        limit = max(0, target.hp - 1) if enduring else max(0, target.hp)
        return [min(dmg, limit) for dmg in rolls]

    def can_apply_with_endure(side, volatile_status, first_move):
        # Use the same first-move and consecutive-use checks as Protect.
        if volatile_status == constants.VOLATILE_ENDURE:
            volatile_status = constants.PROTECT
        return can_apply_volatile(side, volatile_status, first_move)

    def end_turn_with_endure(
        mutator, instruction, bot_move, opponent_move, bot_moves_first
    ):
        # Future Sight is a direct hit generated during the residual pass. Scale
        # it at impact even if the player already attacked or Endure failed.
        token = None
        if (
            mutator.state.user.future_sight[0] == 1
            or mutator.state.opponent.future_sight[0] == 1
        ):
            token = delayed_strike_turn.set(mutator)
        try:
            outcomes = end_turn(
                mutator, instruction, bot_move, opponent_move, bot_moves_first
            )
        finally:
            if token is not None:
                delayed_strike_turn.reset(token)

        # The pinned engine emits Endure as a volatile but never expires it.
        # Read the branch after both actions, including misses and switches.
        if (
            bot_move.get(constants.ID) != "endure"
            and opponent_move.get(constants.ID) != "endure"
            and "endure" not in mutator.state.user.active.volatile_status
            and "endure" not in mutator.state.opponent.active.volatile_status
        ):
            return outcomes
        for outcome in outcomes:
            mutator.apply(outcome.instructions)
            try:
                enduring_sides = [
                    side
                    for side in (constants.USER, constants.OPPONENT)
                    if constants.VOLATILE_ENDURE
                    in mutator.get_side(side).active.volatile_status
                ]
            finally:
                mutator.reverse(outcome.instructions)
            for side in enduring_sides:
                outcome.add_instruction(
                    (
                        constants.MUTATOR_REMOVE_VOLATILE_STATUS,
                        side,
                        constants.VOLATILE_ENDURE,
                    )
                )
                outcome.add_instruction(
                    (constants.MUTATOR_SIDE_START, side, constants.PROTECT, 1)
                )
        return outcomes

    instruction_generator.can_be_volatile_statused = can_apply_with_endure
    damage_calculator.calculate_futuresight_damage = future_sight_with_endure
    instruction_generator.get_end_of_turn_instructions = end_turn_with_endure
    instruction_generator.get_instructions_from_statuses_that_freeze_the_state = (
        freeze_failed_ohko
    )
    freeze_failed_ohko._ankimon_ohko = True
    find_state_instructions.update_attacking_move = prepare_attack
    # The active turn imported the private function by value. The public
    # preview API uses its own module's binding and has a different signature.
    damage_calculator._calculate_damage = find_state_instructions._calculate_damage = (
        calculate
    )


def _install_two_turn_release():
    """End semi-invulnerability when the committed attack misses or is interrupted."""
    from ..poke_engine import find_state_instructions

    resolve_move = find_state_instructions.get_state_instructions_from_move
    if getattr(resolve_move, "_ankimon_two_turn_release", False):
        return

    def resolve_and_release(
        mutator,
        attacking_move,
        defending_move,
        attacker,
        defender,
        first_move,
        instructions,
    ):
        release = None
        if constants.CHARGE in attacking_move.get(constants.FLAGS, {}):
            # The faster actor may have switched the attacker out or changed
            # its volatiles. Inspect the actual state at this action's start.
            mutator.apply(instructions.instructions)
            try:
                forced = mutator.get_side(attacker).active.forced_move()
                if forced == attacking_move[constants.ID]:
                    release = (
                        constants.MUTATOR_REMOVE_VOLATILE_STATUS,
                        attacker,
                        forced,
                    )
            finally:
                mutator.reverse(instructions.instructions)

        outcomes = resolve_move(
            mutator,
            attacking_move,
            defending_move,
            attacker,
            defender,
            first_move,
            instructions,
        )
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
    if opponent.hp > 0 and opponent.ability in (
        "airlock",
        "cloudnine",
        "neutralizinggas",
    ):
        return False
    if (
        opposing_move
        and opponent.ability in constants.ABILITIES_THAT_IGNORE_OTHER_ABILITIES
    ):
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
                state.weather,
                defending_pkmn,
                opponent,
                opposing_move=attacking_pkmn is not defending_pkmn,
            ):
                return True
        return original_immunity(state, defending_pkmn, attacking_pkmn, status)

    def status_orb(original, state, side, holder, other_side, opponent):
        if _leaf_guard_protects(state.weather, holder, opponent):
            return None
        return original(state, side, holder, other_side, opponent)

    def update_attacking_move(
        attacking_side,
        attacking_pokemon,
        defending_pokemon,
        attacking_move,
        defending_move,
        first_move,
        weather,
        terrain,
    ):
        move = original_move(
            attacking_side,
            attacking_pokemon,
            defending_pokemon,
            attacking_move,
            defending_move,
            first_move,
            weather,
            terrain,
        )
        # Rest has a separate healing effect and Yawn sets a volatile status.
        # Read the resolved target so Magic Bounce can reflect Yawn.
        if move[constants.ID] in ("rest", "yawn"):
            if move[constants.TARGET] == constants.SELF:
                protected = _leaf_guard_protects(
                    weather, attacking_pokemon, defending_pokemon
                )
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


def _install_ramping_moves():
    from ..poke_engine.special_effects.moves import modify_move

    modify_move.move_lookup.update(ramping_moves.MOVE_POWERS)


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


_MUST_RECHARGE = "mustrecharge"
_RECHARGE_MOVE_IDS = None


def _recharge_move_ids():
    """Return all engine move IDs that require a recharge turn after hitting."""
    global _RECHARGE_MOVE_IDS
    if _RECHARGE_MOVE_IDS is None:
        from ..poke_engine.data import all_move_json

        _RECHARGE_MOVE_IDS = frozenset(
            move_id
            for move_id, move in all_move_json.items()
            if (move.get(constants.FLAGS) or {}).get("recharge")
            or (move.get(constants.SELF) or {}).get(constants.VOLATILE_STATUS)
            == _MUST_RECHARGE
        )
    return _RECHARGE_MOVE_IDS


def _recharge_volatile_for(pokemon):
    """Return the active recharge volatile on ``pokemon``, or None."""
    volatiles = getattr(pokemon, "volatile_status", None)
    if not volatiles:
        return None
    recharge_ids = _recharge_move_ids()
    for vs in sorted(volatiles):
        if vs in recharge_ids or vs == _MUST_RECHARGE:
            return vs
    return None


def _is_live_recharging(pokemon):
    """Whether ``pokemon`` is alive and currently forced to spend this turn recharging."""
    return getattr(pokemon, "hp", 0) > 0 and _recharge_volatile_for(pokemon) is not None


_RECHARGE_PRIORITY_SUPPRESS = threading.local()


def _recharging_sides_for_turn(state, user_move_string, opponent_move_string):
    """Return active Pokemon IDs whose move was substituted for a recharge turn."""
    switch_prefix = constants.SWITCH_STRING + " "
    suppressed = set()
    if not user_move_string.startswith(switch_prefix) and _is_live_recharging(
        state.user.active
    ):
        suppressed.add(id(state.user.active))
    if not opponent_move_string.startswith(switch_prefix) and _is_live_recharging(
        state.opponent.active
    ):
        suppressed.add(id(state.opponent.active))
    return suppressed


def _substitute_recharge_moves(state, user_move_string, opponent_move_string):
    """Replace a live recharging side's move with DO_NOTHING_MOVE (preserving switches)."""
    switch_prefix = constants.SWITCH_STRING + " "
    if not user_move_string.startswith(switch_prefix) and _is_live_recharging(
        state.user.active
    ):
        user_move_string = constants.DO_NOTHING_MOVE
    if not opponent_move_string.startswith(switch_prefix) and _is_live_recharging(
        state.opponent.active
    ):
        opponent_move_string = constants.DO_NOTHING_MOVE
    return user_move_string, opponent_move_string


def _install_recharge_moves():
    """Enforce the mandatory recharge turn for Giga Impact and peers."""
    from functools import wraps

    from ..poke_engine import find_state_instructions

    recharge_ids = _recharge_move_ids()
    resolve_move = find_state_instructions.get_state_instructions_from_move
    if not getattr(resolve_move, "_ankimon_recharge_moves", False):

        @wraps(resolve_move)
        def resolve_with_recharge(
            mutator,
            attacking_move,
            defending_move,
            attacker,
            defender,
            first_move,
            instructions,
        ):
            if constants.SWITCH_STRING in attacking_move:
                return resolve_move(
                    mutator,
                    attacking_move,
                    defending_move,
                    attacker,
                    defender,
                    first_move,
                    instructions,
                )

            move_id = attacking_move.get(constants.ID)
            mutator.apply(instructions.instructions)
            try:
                active_attacker = mutator.get_side(attacker).active
                recharge_vol = _recharge_volatile_for(active_attacker)
                attacker_hp = active_attacker.hp
                has_flinch = constants.FLINCH in active_attacker.volatile_status
            finally:
                mutator.reverse(instructions.instructions)

            # Case A: Attacker is already recharging. Skip its attack and clear the volatile.
            if recharge_vol is not None:
                if attacker_hp <= 0:
                    return [instructions]
                instructions.frozen = False
                clear = (
                    constants.MUTATOR_REMOVE_VOLATILE_STATUS,
                    attacker,
                    recharge_vol,
                )
                if clear not in instructions.instructions:
                    instructions.add_instruction(clear)
                # Clear flinch directly without invoking get_instructions_from_flinched
                # so Steadfast does not grant a Speed boost on a recharge turn.
                if has_flinch:
                    clear_flinch = (
                        constants.MUTATOR_REMOVE_VOLATILE_STATUS,
                        attacker,
                        constants.FLINCH,
                    )
                    if clear_flinch not in instructions.instructions:
                        instructions.add_instruction(clear_flinch)
                return [instructions]

            # Phased out before acting; neither attack nor recharge occurs.
            if not first_move and constants.DRAG in defending_move.get(
                constants.FLAGS, {}
            ):
                return resolve_move(
                    mutator,
                    attacking_move,
                    defending_move,
                    attacker,
                    defender,
                    first_move,
                    instructions,
                )

            # Case B: Attacker used a recharge move. Arm the per-call damage-hit marker
            # so only genuine unfrozen damaging strikes trigger recharge.
            if move_id not in recharge_ids:
                return resolve_move(
                    mutator,
                    attacking_move,
                    defending_move,
                    attacker,
                    defender,
                    first_move,
                    instructions,
                )

            before_len = len(instructions.instructions)
            apply_map = getattr(mutator, "apply_instructions", None)
            reverse_map = getattr(mutator, "reverse_instructions", None)
            armed = isinstance(apply_map, dict) and isinstance(reverse_map, dict)
            prev_apply = apply_map.get(_RECHARGE_HIT) if armed else None
            prev_reverse = reverse_map.get(_RECHARGE_HIT) if armed else None
            had_apply = armed and _RECHARGE_HIT in apply_map
            had_reverse = armed and _RECHARGE_HIT in reverse_map
            if armed:
                apply_map[_RECHARGE_HIT] = _no_state_change
                reverse_map[_RECHARGE_HIT] = _no_state_change
            try:
                outcomes = resolve_move(
                    mutator,
                    attacking_move,
                    defending_move,
                    attacker,
                    defender,
                    first_move,
                    instructions,
                )
            finally:
                if armed:
                    if had_apply:
                        apply_map[_RECHARGE_HIT] = prev_apply
                    else:
                        apply_map.pop(_RECHARGE_HIT, None)
                    if had_reverse:
                        reverse_map[_RECHARGE_HIT] = prev_reverse
                    else:
                        reverse_map.pop(_RECHARGE_HIT, None)

            recharge_marker = _RECHARGE_HIT_MARKERS[attacker]
            apply_recharge = (
                constants.MUTATOR_APPLY_VOLATILE_STATUS,
                attacker,
                move_id,
            )
            for outcome in outcomes:
                hit = recharge_marker in outcome.instructions[before_len:]
                if any(instr[0] == _RECHARGE_HIT for instr in outcome.instructions):
                    outcome.instructions = [
                        instr
                        for instr in outcome.instructions
                        if instr[0] != _RECHARGE_HIT
                    ]
                if not hit or apply_recharge in outcome.instructions:
                    continue
                mutator.apply(outcome.instructions)
                try:
                    still_alive = mutator.get_side(attacker).active.hp > 0
                finally:
                    mutator.reverse(outcome.instructions)
                if still_alive:
                    outcome.add_instruction(apply_recharge)

            return outcomes

        resolve_with_recharge._ankimon_recharge_moves = True
        find_state_instructions.get_state_instructions_from_move = resolve_with_recharge

    get_priority = find_state_instructions.get_effective_priority
    if not getattr(get_priority, "_ankimon_recharge_moves", False):

        @wraps(get_priority)
        def get_priority_with_recharge(side, move, field):
            suppressed = getattr(_RECHARGE_PRIORITY_SUPPRESS, "active_ids", None)
            if suppressed and id(getattr(side, "active", None)) in suppressed:
                return 0
            return get_priority(side, move, field)

        get_priority_with_recharge._ankimon_recharge_moves = True
        find_state_instructions.get_effective_priority = get_priority_with_recharge

    get_all = find_state_instructions.get_all_state_instructions
    if not getattr(get_all, "_ankimon_recharge_moves", False):

        @wraps(get_all)
        def get_all_with_recharge(mutator, user_move_string, opponent_move_string):
            suppressed = _recharging_sides_for_turn(
                mutator.state, user_move_string, opponent_move_string
            )
            user_move_string, opponent_move_string = _substitute_recharge_moves(
                mutator.state, user_move_string, opponent_move_string
            )
            if not suppressed:
                return get_all(mutator, user_move_string, opponent_move_string)
            prev = getattr(_RECHARGE_PRIORITY_SUPPRESS, "active_ids", None)
            _RECHARGE_PRIORITY_SUPPRESS.active_ids = suppressed
            try:
                return get_all(mutator, user_move_string, opponent_move_string)
            finally:
                _RECHARGE_PRIORITY_SUPPRESS.active_ids = prev

        get_all_with_recharge._ankimon_recharge_moves = True
        find_state_instructions.get_all_state_instructions = get_all_with_recharge

    globals()["get_all_state_instructions"] = (
        find_state_instructions.get_all_state_instructions
    )


_apply_engine_patch(_install_ohko_reversal_flail_logic)
_apply_engine_patch(_install_two_turn_release)
_apply_engine_patch(_install_recharge_moves)
_apply_engine_patch(_patch_engine_constants)
_apply_engine_patch(_install_form_tolerant_pokedex)
_apply_engine_patch(_install_stancechange_compat)
_apply_engine_patch(_install_leaf_guard_compat)
_apply_engine_patch(_install_nihil_light)
_apply_engine_patch(_install_on_hit_boost_items)
_apply_engine_patch(_install_ramping_moves)
_apply_engine_patch(battle_abilities.install)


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
    side = ramping_moves.RampingSide(
        active=pokemon,
        reserve={},
        wish=(0, 0),
        side_conditions=side_conditions,
        future_sight=(0, 0),
    )
    return side


COMPANION_SWITCH = 2  # Preserve the wild Pokémon and field across a team change.


def prepare_battle_state(main_pokemon, enemy_pokemon, state, reset, entry_changes=None):
    """Prepare a new encounter, a companion switch, or an ordinary review turn."""
    enemy_key = (enemy_pokemon.name, getattr(enemy_pokemon, "individual_id", None))
    same_encounter = (
        state is not None
        and reset in (0, COMPANION_SWITCH)
        and getattr(state, "_ankimon_enemy_key", None) == enemy_key
    )
    if same_encounter and _continues_battle(state, main_pokemon, reset):
        return state

    player = reset_stat_boosts(main_pokemon.to_poke_engine_Pokemon())
    equipped_item = player.item
    if state is not None:
        player.volatile_status.clear()
    if same_encounter:
        # The database tracks equipped items. Keep consumption and item changes
        # local to this encounter, including when an individual comes back in.
        previous_id = state._ankimon_main_individual_id
        bench_items = state._ankimon_bench_items
        original_item = state._ankimon_equipped_item
        if previous_id is not None and original_item != state.user.active.item:
            bench_items[previous_id] = (original_item, state.user.active.item)
        previous_item = bench_items.pop(
            getattr(main_pokemon, "individual_id", None), None
        )
        if previous_item is not None and previous_item[0] == equipped_item:
            player.item = previous_item[1]
        state.user.active = player
        # The badly-poisoned counter restarts on a switch (the engine's own
        # switch-out ends it; this swap bypasses that).
        state.user.side_conditions[constants.TOXIC_COUNT] = 0
        ramping_moves.break_hit_streak(state.user)
        state._ankimon_booster_sides.discard(constants.USER)
    else:
        # Mobile sync reuses a companion for its next fight without the old state.
        player.volatile_status.discard(ramping_moves.DEFENSE_CURL)
        recharge_ids = _recharge_move_ids()
        player.volatile_status = {
            vs
            for vs in player.volatile_status
            if vs not in recharge_ids and vs != _MUST_RECHARGE
        }
        wild = reset_stat_boosts(enemy_pokemon.to_poke_engine_Pokemon())
        if state is not None:
            wild.volatile_status.clear()
        else:
            wild.volatile_status = {
                vs
                for vs in wild.volatile_status
                if vs not in recharge_ids and vs != _MUST_RECHARGE
            }
        state = _AnkimonEngineState(
            reset_side(player), reset_side(wild), None, None, False
        )
        state._ankimon_bench_items = {}
        state._ankimon_booster_sides = set()
        state._ankimon_enemy_key = enemy_key

    state._ankimon_main_individual_id = getattr(main_pokemon, "individual_id", None)
    state._ankimon_main_stats = dict(main_pokemon.stats)
    state._ankimon_equipped_item = equipped_item
    before_entry = copy.deepcopy(state) if entry_changes is not None else None
    _apply_switch_in_effects(StateMutator(state), both_enter=not same_encounter)
    if before_entry is not None:
        diff_states(before_entry, state, changes=entry_changes)
    return state


_TERRAIN_SEEDS = {
    "electricseed": ("electricterrain", "defense"),
    "grassyseed": ("grassyterrain", "defense"),
    "mistyseed": ("mistyterrain", "special-defense"),
    "psychicseed": ("psychicterrain", "special-defense"),
}
_PARADOX_ABILITIES = {"protosynthesis", "quarkdrive"}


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
    from ..poke_engine.find_state_instructions import get_effective_speed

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


class _AnkimonEngineState(State):
    """Keep the active individual's identity alongside the slotted engine state."""

    __slots__ = (
        "_ankimon_main_individual_id",
        "_ankimon_main_stats",
        "_ankimon_equipped_item",
        "_ankimon_bench_items",
        "_ankimon_enemy_key",
        "_ankimon_booster_sides",
    )


def sync_active_pokemon_item(state, main_pokemon):
    """Publish a committed equip without resetting the turn, field or boosts."""
    individual_id = getattr(main_pokemon, "individual_id", None)
    if state is None or individual_id is None:
        return False
    # The UI may have switched before the engine sees the next review.
    # A fresh equip supersedes this individual's old Knock Off/consumption
    # record even if the player switches back to the same item.
    getattr(state, "_ankimon_bench_items", {}).pop(individual_id, None)
    if str(getattr(state, "_ankimon_main_individual_id", None)) != str(individual_id):
        return False
    held = main_pokemon.held_item
    # Keep the switch-out snapshot in sync too. A previous item that was
    # consumed or knocked off this encounter must not replace the new one.
    state._ankimon_equipped_item = normalize_name(held) if held else None
    state.user.active.item = state._ankimon_equipped_item
    return True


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


def round_interrupts_status_rest(battle_info):
    """Whether a round damaged the player's Pokémon or ended its status.

    Either restarts its rest toward a status cure, even when the round ends
    with the Pokémon back at full HP (healed) or asleep again (re-applied).
    """
    instructions = (
        battle_info.get("instructions") if isinstance(battle_info, dict) else None
    )
    for instr in instructions or ():
        if not isinstance(instr, (list, tuple)) or len(instr) < 2:
            continue
        if instr[1] != constants.USER:
            continue
        if instr[0] == constants.MUTATOR_REMOVE_STATUS:
            return True
        if instr[0] == constants.MUTATOR_DAMAGE:
            try:
                if len(instr) >= 3 and float(instr[2]) > 0:
                    return True
            except (TypeError, ValueError):
                continue
    return False


def clear_active_pokemon_status(state, main_pokemon):
    """Cure the lasting status of this individual's ongoing battle, if any."""
    individual_id = getattr(main_pokemon, "individual_id", None)
    if (
        state is None
        or individual_id is None
        or str(getattr(state, "_ankimon_main_individual_id", None))
        != str(individual_id)
    ):
        return False
    state.user.active.status = None
    state.user.side_conditions[constants.TOXIC_COUNT] = 0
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


# --- Me First -----------------------------------------------------------------
# The pinned engine has no Me First: it is a status move that does nothing. The
# bridge resolves it before the turn instead. When it succeeds, the user's action
# becomes a copy of the attack it copied, used at Me First's priority, and the
# damage wrapper boosts that copy's damage (_ME_FIRST_BOOST_KEY).
ME_FIRST = "mefirst"
_ME_FIRST_BOOST = 1.5


def _me_first_can_copy(move):
    """Check the engine flag and the Gen VII exclusions missing from its data."""
    return (
        move.get(constants.CATEGORY) in constants.DAMAGING_CATEGORIES
        and "failmefirst" not in move.get(constants.FLAGS, {})
        and move.get(constants.ID) != "chatter"
        and not move.get("isZ")
    )


def sample_me_first_copy_source(enemy_pokemon, user_move):
    """A random move from ``enemy_pokemon``'s moveset that Me First can copy.

    For turns on which the wild Pokémon's action is suppressed (on a correct
    answer it uses Splash), which would leave Me First nothing to copy. Returns
    None unless ``user_move`` is Me First, or when the opponent knows nothing Me
    First can copy.
    """
    if normalize_name(str(user_move or "")) != ME_FIRST:
        return None
    from ..poke_engine.find_state_instructions import lookup_move

    candidates = []
    for attack in getattr(enemy_pokemon, "attacks", None) or []:
        try:
            move = lookup_move(normalize_name(attack))
        except KeyError:
            continue
        if _me_first_can_copy(move):
            candidates.append(attack)
    return random.choice(candidates) if candidates else None


def _resolve_me_first_move(state, user_move, opponent_move, copy_source=None):
    """The attack Me First uses this turn, or None when Me First fails.

    Me First copies the opponent's move when that is a damaging move and the user
    acts before it. ``copy_source`` stands in for an opponent whose action was
    suppressed: when the opponent sits the turn out (Splash), Me First copies
    ``copy_source`` instead, under the same rules.
    """
    if user_move != ME_FIRST:
        return None
    if _recharge_volatile_for(state.opponent.active):
        return None
    from ..poke_engine.damage_calculator import SPECIAL_LOGIC_MOVES
    from ..poke_engine.find_state_instructions import (
        cannot_use_move,
        get_effective_priority,
        lookup_move,
        user_moves_first,
    )

    try:
        me_first = lookup_move(ME_FIRST)
        target_move = lookup_move(opponent_move)
        if copy_source and opponent_move == constants.DO_NOTHING_MOVE:
            target_move = lookup_move(normalize_name(copy_source))
    except KeyError:
        return None
    user = state.user.active
    if (
        not _me_first_can_copy(target_move)
        # Taunt blocks Me First itself. Checked here because the engine only
        # sees the damaging copy, which Taunt allows.
        or cannot_use_move(user, me_first)
        # A Prankster-boosted status move fails against a Dark type. The engine
        # applies that rule to status moves only, and the copy is not one.
        or (user.ability == "prankster" and "dark" in state.opponent.active.types)
        or not user_moves_first(state, me_first, target_move)
    ):
        return None

    copied = dict(target_move)
    # A damaging copy would lose the priority Prankster gives the status move Me
    # First, letting the opponent act first. Keep the priority it was used at.
    copied[constants.PRIORITY] = get_effective_priority(
        state.user, me_first, state.field
    )
    # Fixed-damage moves (Seismic Toss, Super Fang, OHKO moves...) have no power
    # to boost.
    if copied[constants.ID] not in SPECIAL_LOGIC_MOVES and not copied.get("ohko"):
        copied[_ME_FIRST_BOOST_KEY] = _ME_FIRST_BOOST
    return copied


def _all_state_instructions(mutator, user_move_string, opponent_move_string, user_move):
    """The engine's ``get_all_state_instructions``, with ``user_move`` given as a dict.

    The engine looks the user's move up by name. Me First's copy is a modified
    move with no name of its own, and writing it into the engine's shared move
    table would leak into a mobile turn simulated at the same time. This mirrors
    the engine's function step for step otherwise.
    """
    from ..poke_engine import find_state_instructions as engine

    suppressed = _recharging_sides_for_turn(
        mutator.state, user_move_string, opponent_move_string
    )
    switch_prefix = constants.SWITCH_STRING + " "
    user_is_switch = user_move_string.startswith(switch_prefix)
    user_move_string, opponent_move_string = _substitute_recharge_moves(
        mutator.state, user_move_string, opponent_move_string
    )
    if not user_is_switch and _is_live_recharging(mutator.state.user.active):
        user_move = engine.lookup_move(constants.DO_NOTHING_MOVE)
    opponent_move = engine.lookup_move(opponent_move_string)
    prev = getattr(_RECHARGE_PRIORITY_SUPPRESS, "active_ids", None)
    _RECHARGE_PRIORITY_SUPPRESS.active_ids = suppressed or None
    try:
        bot_moves_first = engine.user_moves_first(
            mutator.state, user_move, opponent_move
        )
    finally:
        _RECHARGE_PRIORITY_SUPPRESS.active_ids = prev
    instructions = engine.TransposeInstruction(1.0, [], False)

    all_instructions = []
    if bot_moves_first:
        for instruction in engine.get_state_instructions_from_move(
            mutator,
            user_move,
            opponent_move,
            constants.USER,
            constants.OPPONENT,
            True,
            instructions,
        ):
            all_instructions += engine.get_state_instructions_from_move(
                mutator,
                opponent_move,
                user_move,
                constants.OPPONENT,
                constants.USER,
                False,
                instruction,
            )
    else:
        for instruction in engine.get_state_instructions_from_move(
            mutator,
            opponent_move,
            user_move,
            constants.OPPONENT,
            constants.USER,
            True,
            instructions,
        ):
            all_instructions += engine.get_state_instructions_from_move(
                mutator,
                user_move,
                opponent_move,
                constants.USER,
                constants.OPPONENT,
                False,
                instruction,
            )

    if engine.end_of_turn_triggered(user_move_string, opponent_move_string):
        all_instructions = [
            final
            for instruction_set in all_instructions
            for final in engine.instruction_generator.get_end_of_turn_instructions(
                mutator, instruction_set, user_move, opponent_move, bot_moves_first
            )
        ]

    return engine.remove_duplicate_instructions(all_instructions)


def _continues_battle(state, main_pokemon, mutator_full_reset):
    """Whether the same active companion continues into this review turn."""
    if state is None or mutator_full_reset != 0:
        return False
    if state.user.active.id != normalize_name(main_pokemon.name):
        return False
    previous_id = getattr(state, "_ankimon_main_individual_id", None)
    current_id = getattr(main_pokemon, "individual_id", None)
    return previous_id is None or str(previous_id) == str(current_id)


def switch_out_ability(state, pokemon, reset):
    """Use the battler's current ability without changing its saved ability."""
    if not _continues_battle(state, pokemon, reset):
        return pokemon.ability
    active = state.user.active
    foe = state.opponent.active
    if (
        foe.hp > 0
        and foe.ability == "neutralizinggas"
        and active.item != "abilityshield"
    ):
        return None
    return active.ability


def pending_two_turn_moves(state, main_pokemon, mutator_full_reset):
    """Return the player and opponent moves already committed for this round."""
    if state is None or mutator_full_reset not in (0, COMPANION_SWITCH):
        return None, None
    user_move = None
    if _continues_battle(state, main_pokemon, mutator_full_reset):
        user_move = (
            state.user.active.forced_move()
            or _recharge_volatile_for(state.user.active)
        )
    opponent_move = (
        state.opponent.active.forced_move()
        or _recharge_volatile_for(state.opponent.active)
    )
    return user_move, opponent_move


def locked_in_moves(state, main_pokemon, enemy_pokemon, mutator_full_reset):
    """Return the Rollout or Ice Ball each side has to repeat when it attacks.

    Unlike a two-turn move, this never makes a wild Pokémon attack on a turn it
    would have spent idle: a correct answer still stops it, which ends its roll.
    """
    if state is None or mutator_full_reset not in (0, COMPANION_SWITCH):
        return None, None
    user_move = None
    if _continues_battle(state, main_pokemon, mutator_full_reset):
        user_move = ramping_moves.rolling_move(state.user, main_pokemon.attacks)
    return user_move, ramping_moves.rolling_move(state.opponent, enemy_pokemon.attacks)


def simulate_battle_with_poke_engine(
    main_pokemon: Pokemon,
    enemy_pokemon: Pokemon,
    main_move: str,
    enemy_move: str,
    mutator_full_reset: int,
    state: Union[State, None] = None,
    review_grade=None,
    track_move=None,
    me_first_copy_source=None,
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
        mutator_full_reset (int): 0 continues the battle, 1 starts a new encounter,
            and COMPANION_SWITCH replaces only the active companion.
        state (State): The current battle state, including the Pokémon's stats and field conditions.
        review_grade (str or None): Actual grade on the card that triggers this turn.
        track_move (str or None): A move whose use this turn should be reported
            (``battle_info["user_move_used" / "user_move_hit" / "user_move_landed"]``).
            Only arms the engine markers when the player actually chose it.
        me_first_copy_source (str or None): A move from the opponent's moveset for
            Me First to copy when the opponent's action is suppressed (it uses
            Splash on a correct answer). See sample_me_first_copy_source.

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

        entry_changes = []
        state = prepare_battle_state(
            main_pokemon, enemy_pokemon, state, mutator_full_reset, entry_changes
        )
        mutator = StateMutator(state)
        _track_paradox_field_changes(mutator)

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

        user_recharging = _is_live_recharging(state.user.active)
        opponent_recharging = _is_live_recharging(state.opponent.active)
        recharging = {
            constants.USER: user_recharging,
            constants.OPPONENT: opponent_recharging,
        }
        battle_header["recharging"] = dict(recharging)

        # Get all possible outcomes
        mutator.block_player_ohko = review_blocks_ohko(review_grade)
        # After the Splash override above: a move swapped out is never used.
        tracking = (
            track_move is not None
            and not user_recharging
            and normalize_name(track_move) == main_move_normalized
        )
        if tracking:
            _track_user_move(mutator, main_move_normalized)
        _track_move_outcomes(mutator)
        me_first_copy = (
            None
            if user_recharging
            else _resolve_me_first_move(
                state,
                main_move_normalized,
                enemy_move_normalized,
                me_first_copy_source,
            )
        )
        # Record the attack that ran for successive-hit power and lock-in.
        # Keep the selection separate for announcements and evolution counters.
        turn_moves = {
            constants.USER: (
                me_first_copy[constants.ID] if me_first_copy else main_move_normalized
            ),
            constants.OPPONENT: enemy_move_normalized,
        }
        for side, move_id in turn_moves.items():
            if move_id in ramping_moves.RAMPING_MOVES and not recharging[side]:
                _track_move(mutator, side, move_id)
        if me_first_copy is None:
            transpose_instructions = get_all_state_instructions(
                mutator, main_move_normalized, enemy_move_normalized
            )
        else:
            transpose_instructions = _all_state_instructions(
                mutator, main_move_normalized, enemy_move_normalized, me_first_copy
            )

        # Randomly select ONE outcome from possible outcomes, using probability weights for the outcomes in actual Pokemon battles
        # e.g. if P(outcome 1):P(outcome 2) = 20% : 80%, then 20% chance to pick outcome 1 (picks randomly)
        weights = [outcome.percentage for outcome in transpose_instructions]
        chosen_outcome = random.choices(transpose_instructions, weights=weights, k=1)[0]
        turn_result = {
            side: (
                move_id,
                *(
                    marker in chosen_outcome.instructions
                    for marker in _MOVE_MARKERS[side]
                ),
            )
            for side, move_id in turn_moves.items()
        }
        user_move_used = user_move_hit = False
        if tracking:
            _, user_move_used, user_move_hit = turn_result[constants.USER]
        move_outcomes = _move_outcomes(chosen_outcome.instructions)
        acted = {
            side: marker in chosen_outcome.instructions
            for side, marker in _ACTED.items()
        }
        chosen_outcome.instructions = [
            instr
            for instr in chosen_outcome.instructions
            if instr not in _ALL_MOVE_MARKERS
            and instr not in _ACTED.values()
            and instr[0] not in (_MOVE_OUTCOME, _RECHARGE_HIT)
        ]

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
        battle_info_changes = diff_states(
            state_before, state_after, changes=entry_changes
        )
        # After the diff, so the counters never read as a change to report.
        ramping_moves.record_turn(
            mutator.state, turn_result, user_caller=ME_FIRST if me_first_copy else None
        )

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
            "recharging": dict(recharging),
            "instructions": battle_effects,
            # The player's move as actually resolved (Splash when the target was
            # already down), and, when it was tracked, whether it was used this
            # turn, whether it hit, and whether it landed (a hit for a damaging
            # move, a use for a status move).
            "user_move": main_move_normalized,
            "user_move_used": user_move_used,
            "user_move_hit": user_move_hit,
            "user_move_landed": tracking
            and _move_landed(main_move_normalized, user_move_used, user_move_hit),
            # Why a strike did nothing, keyed by the side that attacked:
            # MOVE_MISSED, MOVE_PROTECTED or MOVE_HIT_SUBSTITUTE.
            "move_outcomes": move_outcomes,
            # Per side, whether it acted rather than being stopped by full
            # paralysis, sleep, freeze or a flinch.
            "acted": acted,
            "state": new_state,
        }
        if main_move_normalized == ME_FIRST:
            # The attack Me First copied, or None when it failed.
            battle_info["me_first_copied"] = (
                me_first_copy[constants.ID] if me_first_copy is not None else None
            )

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
