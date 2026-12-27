"""
Keep the battle engine's Pokemon and field state between Ankimon turns.
This module creates fresh encounters and updates or copies an existing battle state.
"""

from collections import defaultdict
import copy
from typing import Union

from ..poke_engine import constants
from ..poke_engine.helpers import normalize_name
from ..poke_engine.objects import Pokemon, Side, State, StateMutator
from ..poke_engine import instruction_generator
from ..poke_engine.data import pokedex as _engine_pokedex
from ..functions import ramping_moves
from .patches.abilities import (
    _apply_entry_ability,
    _refresh_booster_energy,
    clear_abandoned_strong_weather,
)
from .ability_rules.suppression import (
    effective_ability,
    effective_item,
    keeps_off,
    shown_as,
    switched_off,
)
from .patches.items import _apply_entry_item

COMPANION_SWITCH = 2
# Abilities that act on entry once in a battle, so not again as Neutralizing Gas lifts.
_ONCE_A_BATTLE = frozenset({"dauntlessshield", "intrepidsword"})


def diff_states(state_before, state_after, path="", changes=None):
    """Return a list describing the differences between two battle states."""
    if changes is None:
        changes = []

    if state_before is None and state_after is None:
        return changes
    if state_before is None or state_after is None:
        changes.append(
            {"key": path or "root", "before": state_before, "after": state_after}
        )
        return changes

    if isinstance(state_before, (int, float, str, bool)) or isinstance(
        state_after, (int, float, str, bool)
    ):
        if state_before != state_after:
            changes.append(
                {"key": path or "root", "before": state_before, "after": state_after}
            )
        return changes

    if isinstance(state_before, set) or isinstance(state_after, set):
        if state_before != state_after:
            changes.append(
                {"key": path or "root", "before": state_before, "after": state_after}
            )
        return changes

    if isinstance(state_before, tuple) or isinstance(state_after, tuple):
        if state_before != state_after:
            changes.append(
                {"key": path or "root", "before": state_before, "after": state_after}
            )
        return changes

    if isinstance(state_before, list) and isinstance(state_after, list):
        if len(state_before) != len(state_after):
            changes.append(
                {
                    "key": f"{path}.length" if path else "length",
                    "before": len(state_before),
                    "after": len(state_after),
                }
            )
        min_len = min(len(state_before), len(state_after))
        for i in range(min_len):
            new_path = f"{path}[{i}]" if path else f"[{i}]"
            diff_states(state_before[i], state_after[i], new_path, changes)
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

    if isinstance(state_before, dict) and isinstance(state_after, dict):
        all_keys = set(state_before.keys()) | set(state_after.keys())
        for key in all_keys:
            new_path = f"{path}.{key}" if path else str(key)
            diff_states(state_before.get(key), state_after.get(key), new_path, changes)
        return changes

    if type(state_before) != type(state_after):
        changes.append(
            {"key": path or "root", "before": state_before, "after": state_after}
        )
        return changes

    attrs = set()
    for obj in (state_before, state_after):
        if hasattr(obj, "__dict__"):
            attrs.update(vars(obj).keys())
        for cls in obj.__class__.__mro__:
            slots = cls.__dict__.get("__slots__", ())
            if isinstance(slots, str):
                slots = (slots,)
            attrs.update(slots)

    for attr in attrs:
        if attr in ("__dict__", "__weakref__") or attr.startswith("_ankimon_"):
            continue
        before_val = getattr(state_before, attr, None)
        after_val = getattr(state_after, attr, None)
        new_path = f"{path}.{attr}" if path else attr
        diff_states(before_val, after_val, new_path, changes)
    return changes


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


def _apply_switch_in_effects(mutator, *, both_enter, gas_left=False):
    """Run entrant abilities and items in battle order, then refresh field boosts.

    ``gas_left``: the Pokemon that was switched out had kept the wild one's ability off
    with Neutralizing Gas, so that ability starts over.
    """
    from ..poke_engine.find_state_instructions import get_effective_speed

    state = mutator.state
    clear_abandoned_strong_weather(mutator)
    if min(state.user.active.hp, state.opponent.active.hp) <= 0:
        return
    entrants = [(constants.USER, constants.OPPONENT)]
    if both_enter:
        entrants.append((constants.OPPONENT, constants.USER))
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
    if not both_enter and (gas_left or state.opponent.active.ability == "trace"):
        # A Trace that met an ability it can't copy waits for the next Pokemon.
        _apply_entry_ability(mutator, constants.OPPONENT, constants.USER)
    _cure_what_abilities_keep_off(state)
    _refresh_booster_energy(mutator)


def _gas_lifts(wild, leaving, entering):
    """Whether Neutralizing Gas no longer keeps ``wild``'s ability off after a switch."""
    # A holder that has fainted took its gas along, but only now is it replaced.
    with shown_as(leaving, hp=max(1, leaving.hp)):
        was_off = switched_off(wild, leaving)
    return (
        was_off
        and wild.ability not in _ONCE_A_BATTLE
        and not switched_off(wild, entering)
    )


def _cure_what_abilities_keep_off(state):
    """Take off what landed on an Immunity or Limber holder under Neutralizing Gas,
    once the gas has left with its holder."""
    for side, foe in ((state.user, state.opponent), (state.opponent, state.user)):
        ability = effective_ability(side.active, foe.active)
        if keeps_off(ability, side.active.status):
            side.active.status = None
        for volatile in list(side.active.volatile_status):
            if keeps_off(ability, volatile):
                side.active.volatile_status.remove(volatile)


def _enemy_key(enemy_pokemon):
    return (enemy_pokemon.name, getattr(enemy_pokemon, "individual_id", None))


def current_wild_types(state, enemy_pokemon):
    """The types of the wild Pokemon now, which Protean and Libero change."""
    if getattr(state, "_ankimon_enemy_key", None) == _enemy_key(enemy_pokemon):
        return state.opponent.active.types
    return enemy_pokemon.type


def prepare_battle_state(main_pokemon, enemy_pokemon, state, reset, entry_changes=None):
    """Prepare a new encounter, a companion switch, or an ordinary review turn."""
    enemy_key = _enemy_key(enemy_pokemon)
    same_encounter = (
        state is not None
        and reset in (0, COMPANION_SWITCH)
        and getattr(state, "_ankimon_enemy_key", None) == enemy_key
    )
    if same_encounter and _continues_battle(state, main_pokemon, reset):
        return state

    gas_left = False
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
        if state.user.future_sight[1] == state.user.active.id:
            # Its attack can still be on the way, and hits with its own stats.
            state._ankimon_future_sight_user = reset_stat_boosts(state.user.active)
        gas_left = _gas_lifts(state.opponent.active, state.user.active, player)
        state.user.active = player
        # The badly-poisoned counter restarts on a switch (the engine's own
        # switch-out ends it; this swap bypasses that).
        state.user.side_conditions[constants.TOXIC_COUNT] = 0
        ramping_moves.break_hit_streak(state.user)
        state._ankimon_booster_sides.discard(constants.USER)
    else:
        # Mobile sync reuses a companion for its next fight without the old state.
        player.volatile_status.discard(ramping_moves.DEFENSE_CURL)
        player.volatile_status.discard("curse")
        player.volatile_status.discard("flashfire")
        wild = reset_stat_boosts(enemy_pokemon.to_poke_engine_Pokemon())
        wild.volatile_status.discard("curse")
        if state is not None:
            wild.volatile_status.clear()
        state = _AnkimonEngineState(
            reset_side(player), reset_side(wild), None, None, False
        )
        state._ankimon_bench_items = {}
        state._ankimon_booster_sides = set()
        state._ankimon_enemy_key = enemy_key

    state._ankimon_choice_lock = None
    state._ankimon_main_individual_id = getattr(main_pokemon, "individual_id", None)
    state._ankimon_main_stats = dict(main_pokemon.stats)
    state._ankimon_equipped_item = equipped_item
    before_entry = copy.deepcopy(state) if entry_changes is not None else None
    _apply_switch_in_effects(
        StateMutator(state), both_enter=not same_encounter, gas_left=gas_left
    )
    if before_entry is not None:
        diff_states(before_entry, state, changes=entry_changes)
    return state


class _AnkimonEngineState(State):
    """Keep the active individual's identity alongside the slotted engine state."""

    __slots__ = (
        "_ankimon_main_individual_id",
        "_ankimon_main_stats",
        "_ankimon_equipped_item",
        "_ankimon_bench_items",
        "_ankimon_enemy_key",
        "_ankimon_booster_sides",
        "_ankimon_future_sight_user",
        "_ankimon_choice_lock",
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
    new_item = normalize_name(held) if held else None
    if new_item != getattr(state, "_ankimon_equipped_item", None) or (
        new_item != state.user.active.item
    ):
        state._ankimon_choice_lock = None
    # Keep the switch-out snapshot in sync too. A previous item that was
    # consumed or knocked off this encounter must not replace the new one.
    state._ankimon_equipped_item = new_item
    state.user.active.item = new_item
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


def clear_active_pokemon_confusion(state, main_pokemon):
    """End the confusion in this individual's ongoing battle, if any."""
    individual_id = getattr(main_pokemon, "individual_id", None)
    if (
        state is None
        or individual_id is None
        or str(getattr(state, "_ankimon_main_individual_id", None))
        != str(individual_id)
    ):
        return False
    state.user.active.volatile_status.discard(constants.CONFUSION)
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
    return effective_ability(state.user.active, state.opponent.active)


def pending_two_turn_moves(state, main_pokemon, mutator_full_reset):
    """Return the player and opponent moves already committed for this round."""
    if state is None or mutator_full_reset not in (0, COMPANION_SWITCH):
        return None, None
    user_move = None
    if _continues_battle(state, main_pokemon, mutator_full_reset):
        user_move = state.user.active.forced_move()
    return user_move, state.opponent.active.forced_move()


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


def choice_locked_move(state, main_pokemon, mutator_full_reset):
    """Return the move the player's Choice item locks them into, or None."""
    if not _continues_battle(state, main_pokemon, mutator_full_reset):
        return None
    lock = getattr(state, "_ankimon_choice_lock", None)
    if not lock:
        return None
    locked_item, locked_move = lock
    item = effective_item(state.user.active, state.opponent.active)
    if item not in constants.CHOICE_ITEMS or item != locked_item:
        return None
    for name in main_pokemon.attacks or ():
        if normalize_name(name) == locked_move:
            return name
    # The locked move is no longer in the moveset (e.g. edited mid-battle).
    state._ankimon_choice_lock = None
    return None


def update_choice_lock(state, main_pokemon, move_id, acted=True):
    """Update the player's Choice item move lock after a turn resolves."""
    if not hasattr(state, "_ankimon_choice_lock"):
        return
    if min(state.user.active.hp, state.opponent.active.hp) <= 0:
        state._ankimon_choice_lock = None
        return
    item = effective_item(state.user.active, state.opponent.active)
    lock = getattr(state, "_ankimon_choice_lock", None)
    if item not in constants.CHOICE_ITEMS:
        state._ankimon_choice_lock = None
        return
    if lock is not None and lock[0] != item:
        state._ankimon_choice_lock = None
        lock = None
    if not acted:
        return
    normalized = normalize_name(move_id) if move_id else ""
    if not normalized or normalized == "struggle":
        return
    known_moves = {normalize_name(m) for m in (main_pokemon.attacks or ())}
    if normalized not in known_moves:
        return
    if lock is None:
        state._ankimon_choice_lock = (item, normalized)
