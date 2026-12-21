"""
Ankimon rules and battle calculations that for the poke engine.
This module provides helpers for review damage, held-item previews, Me First,
OHKO checks, move hits, and other Ankimon-specific mechanics.
"""

import copy
import math
import random
from typing import NamedTuple

from ..poke_engine import constants, instruction_generator
from ..poke_engine.damage_calculator import type_effectiveness_modifier
from ..poke_engine.helpers import normalize_name
from ..poke_engine.data import pokedex as _engine_pokedex
from ..functions import ramping_moves
from .pokemon_conversion import is_engine_move

_ME_FIRST_BOOST_KEY = "_ankimon_mefirst_boost"
ME_FIRST = "mefirst"
_ME_FIRST_BOOST = 1.5
_ON_HIT_BOOSTS_KEY = "_ankimon_on_hit_boosts"
_ON_HIT_ITEM_KEY = "_ankimon_on_hit_item"
_NIHIL_TARGET = "_ankimon_nihil_target"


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
    from ..functions.smart_move_selection import _build_state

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

    opponent_move = engine.lookup_move(opponent_move_string)
    bot_moves_first = engine.user_moves_first(mutator.state, user_move, opponent_move)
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
