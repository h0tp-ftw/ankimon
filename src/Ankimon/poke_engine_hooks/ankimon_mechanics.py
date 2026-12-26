"""Ankimon-specific battle calculations and shared damage rules."""

import copy
import math
from typing import NamedTuple

from ..poke_engine import constants, instruction_generator
from ..poke_engine.damage_calculator import type_effectiveness_modifier
from ..poke_engine.helpers import normalize_name
from ..poke_engine.objects import Pokemon, State
from ..poke_engine.data import pokedex as _engine_pokedex
from ..functions import ramping_moves
from .pokemon_conversion import is_engine_move

_ON_HIT_BOOSTS_KEY = "_ankimon_on_hit_boosts"
_ON_HIT_ITEM_KEY = "_ankimon_on_hit_item"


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
    from ..functions.smart_move_selection import SELF_KO_MOVES, _resolved_move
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
    from ..functions.smart_move_selection import _resolved_move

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
    held = player.item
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
            # A held-item hook reads its item off the holder, as it does when the
            # engine calls it, so each candidate is probed in the holder's hand.
            try:
                player.item = item
                changed = item_modify_attack_against(item, move, foe, player)
            finally:
                player.item = held
            # A Rocky Helmet acts on the hit and leaves the move as it is.
            touched = item == "rockyhelmet" and constants.CONTACT in move[constants.FLAGS]
            if changed is move and not touched:
                continue
            reduction = current[constants.BASE_POWER] - changed[constants.BASE_POWER]
            if reduction > 0:
                kind = "guard"
            elif touched and foe.item != "protectivepads":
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
    from ..functions.smart_move_selection import _build_state
    from .patches.abilities import held_item_works

    if not items or not enemy or min(main.current_hp, enemy.hp) <= 0:
        return {}
    attacker, defender = _preview_combatant(main), _preview_combatant(enemy)
    state = _build_state(attacker, defender, live_state, reset)
    player, foe = state.user.active, state.opponent.active
    if not held_item_works(player, foe):
        return {}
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


def _average_combatant(name, level, types, stats=None):
    """A healthy Pokémon without an item or ability, average unless given stats."""
    average = 5 + (2 * 75 + 15) * level // 100
    stats = stats or {}
    return Pokemon(
        name,
        level,
        types,
        100,
        100,
        None,
        None,
        *(int(stats.get(k) or average) for k in ("atk", "def", "spa", "spd", "spe")),
        moves=[],
    )


def move_learning_data(move_ids, name, level, types, stats):
    """What each move does for its learner on an ordinary correct review.

    The engine rewrites many moves as they are used. It adds up the hits of a
    multi-hit move, works out power from weight or speed, and makes some moves
    fail. So each move is resolved against an average opponent using Splash, as
    Smart Battle would, and returned with its damage factor for every type.
    There are no factors for a move that deals no damage, and there is no move
    if the engine doesn't know it.
    """
    from ..functions.smart_move_selection import _resolved_move
    from ..poke_engine.damage_calculator import (
        SPECIAL_LOGIC_MOVES,
        get_move,
        pokemon_type_indicies,
    )
    from .battle_state import reset_side

    # Linoone's weight is the middle of the Pokédex, for moves such as Low Kick.
    learner = _average_combatant(normalize_name(name), level, types, stats)
    foe = _average_combatant("linoone", level, ["typeless"])
    state = State(reset_side(learner), reset_side(foe), None, None, False)
    targets = [t for t in pokemon_type_indicies if t not in ("typeless", "???")]

    result = {}
    for move_id in move_ids:
        known = get_move(move_id)
        if not known or known[constants.TYPE] not in pokemon_type_indicies:
            result[move_id] = None, ()
            continue
        move = _resolved_move(state, move_id, "splash")
        # Resolving strips the charge flag to see the power of the second turn.
        move = {**move, constants.FLAGS: known[constants.FLAGS]}
        factors = ()
        if (
            move[constants.CATEGORY] in constants.DAMAGING_CATEGORIES
            and move[constants.ACCURACY]
        ):
            element = move[constants.TYPE]
            fixed = SPECIAL_LOGIC_MOVES.get(move_id)
            if fixed:
                # Fixed damage ignores resistances, but not immunities.
                foes = (_average_combatant("linoone", level, [t]) for t in targets)
                factors = tuple(float(any(fixed(learner, f) or ())) for f in foes)
            elif move[constants.BASE_POWER]:
                # As in Smart Battle, Electric hits do no damage against Ground.
                factors = tuple(
                    0.0
                    if element == "electric" and target == "ground"
                    else type_effectiveness_modifier(element, [target])
                    for target in targets
                )
        result[move_id] = move, factors if any(factors) else ()
    return result


def review_scaled_damage(damage, multiplier):
    """Scale damage by Ankimon's review multiplier without allowing positive hits to vanish."""
    if multiplier is None:
        return damage
    scaled = math.floor(damage * multiplier)
    return max(1, scaled) if damage > 0 else scaled


def _review_damage_fallback(mutator, instructions):
    """Scale opponent damage on turns the engine didn't already scale."""
    multiplier = getattr(mutator, "review_based_damage_multiplier", None)
    if multiplier is None or hasattr(mutator, "review_based_damage_multiplier_applied"):
        return instructions
    costs = getattr(mutator, "curse_costs", ())
    result = []
    for instr in instructions:
        if (
            instr[0] == constants.DAMAGE
            and instr[1] == constants.OPPONENT
            and not any(instr is cost for cost in costs)
        ):
            damage = review_scaled_damage(instr[2], multiplier)
            instr = (instr[0], instr[1], damage) + instr[3:]
        result.append(instr)
    return result


# Version 11 applies Me First's boost to the attack it copied.
# Version 12 marks unfrozen damaging hits for recharge moves.
_DAMAGE_WRAPPER_VERSION = 12


def _damage_wrapper_version(fn):
    """Which generation of the Ankimon damage wrapper ``fn`` is; 0 for none."""
    version = getattr(fn, "_ankimon_damage_wrapper_version", None)
    if version is not None:
        return version
    return 1 if getattr(fn, "_ankimon_review_wrapped", False) else 0


def _pristine_damage_fn(fn, version):
    """Find the engine function underneath a previous Ankimon wrapper."""
    if version == 0:
        return fn
    original = getattr(fn, "_ankimon_wrapped_function", None)
    if original is None:
        original = getattr(fn, "__globals__", {}).get(
            "_original_get_instructions_from_damage"
        )
    if original is None or _damage_wrapper_version(original):
        return None
    return original


# Resolved at import, not only by the installer: an already installed wrapper reads
# this global on every call, so an in-place reload must never leave it empty.
_original_get_instructions_from_damage = _pristine_damage_fn(
    instruction_generator.get_instructions_from_damage,
    _damage_wrapper_version(instruction_generator.get_instructions_from_damage),
)


def _install_damage_mechanics():
    """Apply shared Ankimon damage, ability, item, and outcome behavior."""
    global _original_get_instructions_from_damage

    from .patches import moves as move_patches
    from .patches.abilities import PARENTAL_BOND, after_hit, parental_bond_second_hit
    from .patches.items import _on_hit_item_triggers
    from . import move_tracking

    installed = instruction_generator.get_instructions_from_damage
    installed_version = _damage_wrapper_version(installed)
    original = _pristine_damage_fn(installed, installed_version)
    _original_get_instructions_from_damage = original
    if original is None or installed_version >= _DAMAGE_WRAPPER_VERSION:
        return

    def wrapped_get_instructions_from_damage(
        mutator, defender, damage, accuracy, attacking_move, instruction
    ):
        on_hit_boosts = attacking_move.get(_ON_HIT_BOOSTS_KEY)
        endured = attacking_move.get("_ankimon_endure_damage") == 0
        turn_so_far = getattr(instruction, "instructions", None)
        real_instruction = isinstance(turn_so_far, list)
        first_added = len(turn_so_far) if real_instruction else 0
        damage, accuracy = move_patches._prepare_damage(
            damage, accuracy, attacking_move
        )
        if (
            defender == constants.OPPONENT
            and hasattr(mutator, "review_based_damage_multiplier")
            and damage is not None
        ):
            damage = move_patches._scale_review_damage(
                damage, attacking_move, mutator.review_based_damage_multiplier
            )
            mutator.review_based_damage_multiplier_applied = True

        attacker = (
            constants.USER if defender == constants.OPPONENT else constants.OPPONENT
        )
        used_marker, hit_marker = move_tracking._MOVE_MARKERS[attacker]
        tracked = move_tracking._is_tracked_move(
            mutator, attacker, attacking_move
        )
        if (
            tracked
            and not instruction.frozen
            and used_marker not in instruction.instructions
        ):
            instruction.add_instruction(used_marker)

        marking_outcomes = (
            move_tracking._tracks_move_outcomes(mutator)
            and not instruction.frozen
            and damage is not None
        )
        guard = marking_outcomes and move_tracking._defender_guard(
            mutator, defender, attacking_move, instruction
        )
        results = move_patches._resolve_move_damage(
            _original_get_instructions_from_damage,
            mutator,
            defender,
            damage,
            accuracy,
            attacking_move,
            instruction,
        )
        if marking_outcomes:
            move_tracking._mark_move_outcomes(
                defender, accuracy, damage, instruction, guard, results
            )

        if real_instruction and damage:
            if attacking_move.get(PARENTAL_BOND):

                def second_strike(strike_damage, branch, move):
                    strike_damage = move_patches._prepare_damage(
                        strike_damage, True, move
                    )[0]
                    if defender == constants.OPPONENT and hasattr(
                        mutator, "review_based_damage_multiplier"
                    ):
                        strike_damage = move_patches._scale_review_damage(
                            strike_damage,
                            move,
                            mutator.review_based_damage_multiplier,
                        )
                    return move_patches._resolve_followup_damage(
                        _original_get_instructions_from_damage,
                        mutator,
                        defender,
                        strike_damage,
                        move,
                        branch,
                    )

                results = parental_bond_second_hit(
                    mutator,
                    defender,
                    attacking_move,
                    results,
                    first_added,
                    second_strike,
                )
            results = after_hit(mutator, defender, results, first_added)

        if on_hit_boosts:
            spent_item = attacking_move.get(_ON_HIT_ITEM_KEY)
            boosted = []
            for instruction_set in results:
                if not _on_hit_item_triggers(
                    mutator, instruction_set, defender, on_hit_boosts, first_added, endured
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

        if tracked and damage is not None:
            move_tracking._mark_unfrozen(results, hit_marker)
        if (
            move_tracking._tracks_recharge_hits(mutator)
            and damage is not None
            and damage > 0
        ):
            recharge_marker = move_tracking._RECHARGE_HIT_MARKERS[attacker]
            for outcome in results:
                if not outcome.frozen and recharge_marker not in outcome.instructions:
                    outcome.add_instruction(recharge_marker)
        return results

    wrapped_get_instructions_from_damage._ankimon_review_wrapped = True
    wrapped_get_instructions_from_damage._ankimon_damage_wrapper_version = (
        _DAMAGE_WRAPPER_VERSION
    )
    wrapped_get_instructions_from_damage._ankimon_wrapped_function = original
    instruction_generator.get_instructions_from_damage = (
        wrapped_get_instructions_from_damage
    )
