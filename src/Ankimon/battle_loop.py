import contextlib
import copy
import random
from dataclasses import dataclass, field
from typing import Any, NamedTuple, Optional

from .services import services
from .events import events
from .ui_port import FLEE_CHOICE
from .functions.encounter_persistence import changes_encounter
from .functions.encounter_functions import (
    handle_enemy_faint,
    handle_main_pokemon_faint,
    new_pokemon,
)
from .functions.badges_functions import (
    handle_review_count_achievement,
    check_for_badge,
    receive_badge,
)
from .functions.battle_functions import (
    update_pokemon_battle_status,
    validate_pokemon_status,
    BattleLine,
    BattleLog,
    battle_lines,
)
from .functions.drawing_utils import show_message
from .utils import (
    safe_get_random_move,
    play_effect_sound,
    play_sound,
    is_alive,
    random_item,
)
from .poke_engine_hooks import (
    COMPANION_SWITCH,
    clear_active_pokemon_status,
    round_interrupts_status_rest,
    locked_in_moves,
    pending_two_turn_moves,
    sample_me_first_copy_source,
    simulate_battle_with_poke_engine,
    switch_out_ability,
    sync_active_pokemon_hp,
)
from .poke_engine_hooks.patches.abilities import traps_player
from .functions.hp_recovery import (
    REGEN_TICK_SECONDS,
    current_timestamp,
    regenerates,
    swap_heals,
)
from .functions.smart_battle import smart_battle_enabled
from .functions.smart_move_selection import choose_best_move
from .functions.condition_evolutions import (
    add_hp_lost,
    flush_unsaved_move_uses,
    move_use_evolution_due,
    record_hp_lost,
    record_move_use,
    tracked_move,
)
from .functions.item_wishlist import received_detail, received_message, wished_items
from .pyobj.error_handler import show_warning_with_traceback

# Shared game state used as bare module globals below. core.bind_runtime_globals()
# points these at the live registry objects after composition (so the module
# imports without `from .singletons import ...`, and thus without aqt). The
# move-selection dialog and the reviewer HUD are reached through services.ui /
# services.reviewer respectively.
main_pokemon = None
enemy_pokemon = None
settings_obj = None

# Set while a manual-mode double faint is waiting on the player's enemy
# catch/defeat choice, so a later battle round does not arm a second deferral.
_main_faint_deferred = False
# The active individuals and encounter must still match when the choice is made.
# Both Pokémon objects are mutable singletons, so retaining their references is
# insufficient to identify the battle that produced the double faint.
_main_faint_context = None


def _cancel_main_faint_deferral():
    """Discard a pending faint when its companion or encounter is abandoned."""
    global _main_faint_deferred, _main_faint_context
    _main_faint_deferred = False
    _main_faint_context = None


def mark_swap_turn_lost():
    """Mark the incoming companion and charge the swap turn cost.

    A battle is under way once a round has been fought against a wild Pokemon
    that is still standing; new_pokemon() clears the engine state for each
    fresh encounter. Choosing who leads an encounter that has not started
    (after startup, or right after a catch or defeat) is free, and so is every
    swap under the classic rule (battle.heal_on_swap).
    """
    enemy = enemy_pokemon
    try:
        in_battle = (
            _state.new_state is not None
            and enemy is not None
            and int(getattr(enemy, "hp", 0) or 0) > 0
        )
    except (TypeError, ValueError):
        in_battle = False
    if in_battle:
        # Remember the switch even if the player returns to the original
        # individual before the next review could observe the change.
        _state.mutator_full_reset = COMPANION_SWITCH
        if not swap_heals(settings_obj):
            _state.swap_turn_pending = True


def outgoing_ability_for_swap(main_pokemon):
    """Read the active ability before a committed switch resets the battle."""
    return switch_out_ability(_state.new_state, main_pokemon, _state.mutator_full_reset)


def outgoing_hp_for_swap(main_pokemon):
    """HP to save for the active Pokemon as it is swapped out.

    A swap cancels a pending manual-mode double faint, and with it the only
    heal the fainted Pokemon would get. If the outgoing Pokemon owns that
    deferral, save it at full HP, as the faint handler would have. Under the
    classic rule (battle.heal_on_swap) every swap heals it.
    """
    if swap_heals(settings_obj) or _main_faint_pending_for(
        main_pokemon, getattr(main_pokemon, "individual_id", None)
    ):
        return main_pokemon.max_hp
    return main_pokemon.current_hp


def publish_active_hp(main_pokemon):
    """Publish the incoming Pokemon's HP if the engine is still bound to it.

    Switching away and back between reviews can leave an engine snapshot for
    this same individual until the next round rebuilds it. Keep that snapshot
    in sync with bench rest or the classic swap heal in the meantime.
    """
    try:
        return sync_active_pokemon_hp(_state.new_state, main_pokemon)
    except Exception as error:
        if logger is not None:
            logger.log("warning", f"Could not publish the active Pokemon's HP: {error}")
        return False


def publish_active_status(main_pokemon):
    """Cure the engine's status for this individual if it no longer has one.

    For a status cured outside a battle round (rest credited while reloading
    the active Pokemon): the next round would otherwise continue the snapshot
    that still has it.
    """
    from .pyobj.pokemon_obj import is_lasting_status

    try:
        if is_lasting_status(getattr(main_pokemon, "battle_status", None)):
            return False
        return clear_active_pokemon_status(_state.new_state, main_pokemon)
    except Exception as error:
        if logger is not None:
            logger.log(
                "warning", f"Could not publish the active Pokemon's status: {error}"
            )
        return False


# (individual_id, timestamp) of the last regeneration credited to the active
# Pokemon, so the per-card loop touches the database once a tick, not per card.
_last_rest_credit = None


def _credit_rest_to_active(main_pokemon, state):
    """Regenerate the active Pokemon's HP for the time since its last credit.

    Runs before a battle round so the engine fights with the regenerated HP.
    A fainted Pokemon does not rest. With regeneration off
    (battle.hp_regeneration) the rest is settled without a gain. Returns True
    when regeneration has just brought the Pokemon back to full HP.
    """
    global _last_rest_credit
    individual_id = getattr(main_pokemon, "individual_id", None)
    db = services.db
    if not individual_id or db is None:
        return False
    now = current_timestamp()
    if _last_rest_credit is not None:
        last_id, last_at = _last_rest_credit
        if last_id == str(individual_id) and 0 <= now - last_at < REGEN_TICK_SECONDS:
            return False
    try:
        if int(main_pokemon.current_hp) <= 0:
            return False
        _last_rest_credit = (str(individual_id), now)
        gained = db.regenerate_pokemon_hp(
            str(individual_id), now=now, heal=regenerates(settings_obj)
        ).get(str(individual_id), 0)
        if isinstance(gained, int) and gained > 0:
            healed = min(
                int(main_pokemon.max_hp), int(main_pokemon.current_hp) + gained
            )
            main_pokemon.hp = main_pokemon.current_hp = healed
            sync_active_pokemon_hp(state, main_pokemon)
            events.emit("regen", pokemon=main_pokemon.name, gained=gained, hp=healed)
            return healed >= int(main_pokemon.max_hp)
    except Exception as error:
        logger.log("warning", f"Could not regenerate the active Pokemon's HP: {error}")
    return False


def _rest_active_status(main_pokemon, state, reached_full=False):
    """Credit rest toward curing the active Pokemon's lasting status.

    Runs before every round (not throttled like HP: it touches no database),
    so a clock left over from a status that has since ended is dropped before
    a new status can land, and again after it, so a status that lands starts
    resting at once. Returns the cured status, or None.
    """
    from .pyobj.pokemon_obj import rest_lasting_status

    try:
        status = getattr(main_pokemon, "battle_status", None)
        if not rest_lasting_status(
            main_pokemon,
            current_timestamp(),
            heal=regenerates(settings_obj),
            reached_full=reached_full,
        ):
            return None
        clear_active_pokemon_status(state, main_pokemon)
        events.emit("status_cured", pokemon=main_pokemon.name, status=status)
        return status
    except Exception as error:
        logger.log("warning", f"Could not rest the active Pokemon's status: {error}")
        return None


def _main_faint_pending_for(main_pokemon, individual_id):
    """Whether this active individual still owns the unresolved double faint."""
    if not _main_faint_deferred or _main_faint_context is None:
        return False
    original_main, original_id = _main_faint_context[:2]
    return (
        main_pokemon is original_main
        and original_id is not None
        and individual_id is not None
        and str(getattr(main_pokemon, "individual_id", None)) == str(original_id)
        and str(individual_id) == str(original_id)
    )


def _defer_main_faint_until_enemy_resolved(
    main_pokemon, enemy_pokemon, reviewer_obj, translator
):
    """Manual-mode double faint: run handle_main_pokemon_faint() only after the
    player answers the enemy catch/defeat screen that handle_enemy_faint() left
    open. Doing it now would heal the main Pokemon and spawn a fresh encounter
    over that screen before the choice is made.

    Returns True when a deferral is in effect -- newly armed here, or already
    armed by an earlier round -- and False when one could not be armed at all.
    On False the caller MUST handle the faint immediately; a deferral nothing
    can resolve would strand the main Pokemon at 0 HP forever.
    """
    global _main_faint_deferred, _main_faint_context
    if _main_faint_deferred:
        return True

    try:
        from . import hook_registry  # noqa: F401 - verify the dispatcher exists
    except Exception:
        # The headless harness has no catch/defeat dispatcher. Deferring there
        # would park the main Pokemon at 0 HP with no way back -- so report
        # failure and let the caller handle the faint immediately.
        return False

    # new_pokemon() gives every encounter a fresh token. An encounter already
    # in progress before this change gets one here, without replacing it.
    encounter_token = getattr(enemy_pokemon, "_ankimon_encounter_token", None)
    if encounter_token is None:
        encounter_token = object()
        enemy_pokemon._ankimon_encounter_token = encounter_token
    _main_faint_deferred = True
    _main_faint_context = (
        main_pokemon,
        getattr(main_pokemon, "individual_id", None),
        enemy_pokemon,
        encounter_token,
        reviewer_obj,
        translator,
    )
    return True


def _resolve_main_faint_for_enemy(main, enemy):
    """Settle the pending faint for this choice before the enemy is replaced."""
    context = _main_faint_context
    if not _main_faint_deferred or context is None:
        return
    original_main, individual_id, original_enemy, token, reviewer, translator = context
    _cancel_main_faint_deferral()
    if (
        main is not original_main
        or getattr(main, "individual_id", None) != individual_id
        or enemy is not original_enemy
        or getattr(enemy, "_ankimon_encounter_token", None) is not token
        or main.hp > 0
        or enemy.hp > 0
    ):
        return
    resolve_window = services.test_window
    handle_main_pokemon_faint(
        main,
        enemy,
        resolve_window if is_alive(resolve_window) else None,
        reviewer,
        translator,
        spawn_replacement=False,
    )
    try:
        reviewer.refresh_hud()
    except Exception:
        pass


reviewer_obj = None
ankimon_tracker_obj = None
test_window = None
evo_window = None
logger = None
achievements = None
trainer_card = None
translator = None


@dataclass
class BattleState:
    new_state: Any = None
    mutator_full_reset: int = 1
    user_hp_after: int = 0
    opponent_hp_after: int = 0
    dmg_from_enemy_move: int = 0
    dmg_from_user_move: int = 0
    item_receive_value: int = 0
    collected_pokemon_ids: set = field(default_factory=set)
    # Set when the active Pokemon is swapped mid-battle: the incoming Pokemon
    # spends the next battle round switching in and does not attack.
    swap_turn_pending: bool = False
    # HP the active Pokemon (by individual_id) has lost in this battle.
    hp_lost: int = 0
    hp_lost_by: Any = None


_state = BattleState()


def init_battle_state(collected_pokemon_ids: set):
    _state.item_receive_value = random.randint(3, 385)
    _state.collected_pokemon_ids = collected_pokemon_ids
    _state.swap_turn_pending = False


def _get_cards_per_round() -> int:
    current_settings = services.settings or settings_obj
    if current_settings is None:
        return 2
    cards_per_round = current_settings.get("battle.cards_per_round")
    if isinstance(cards_per_round, int):
        return cards_per_round
    if isinstance(cards_per_round, str) and "-" in cards_per_round:
        try:
            min_val, max_val = map(int, cards_per_round.split("-"))
            return random.randint(min_val, max_val)
        except (ValueError, IndexError):
            return 2
    return 2


def _settle_enemy_faint(s, window):
    """Catch or defeat the fainted wild Pokemon, or ask. True if a new one came."""
    evo = services.evo_window
    replaced = handle_enemy_faint(
        main_pokemon,
        enemy_pokemon,
        s.collected_pokemon_ids,
        window if is_alive(window) else None,
        evo if is_alive(evo) else None,
        reviewer_obj,
        logger,
        achievements,
    )
    s.mutator_full_reset = 1
    return bool(replaced)


@changes_encounter
def on_review_card(*args):
    # Startup-readiness gate: a review that arrives before the async boot has
    # finished cannot be battled. Instead of reading exp's raw
    # ``mw.ankimon_startup_finished`` here, the gate is applied one level up on
    # the seam — ``__init__``'s ``_on_review_card_gated`` forwards to this
    # function only once ``services.startup_finished`` is True (F32) — so this
    # body always runs against a fully-booted registry.
    """Process a review event and advance the current battle state."""
    global _state
    s = _state
    # The Pokémon a move-use evolution is due for this turn, if any.
    move_use_offer = None

    try:
        # Uses a busy database refused on earlier turns.
        flush_unsaved_move_uses()
        battle_sounds = settings_obj.get("audio.battle_sounds")

        ankimon_tracker_obj.cards_battle_round += 1
        ankimon_tracker_obj.cry_counter += 1
        cry_counter = ankimon_tracker_obj.cry_counter
        today_str, total_reviews = ankimon_tracker_obj.refresh_study_day()
        reviewer_obj.seconds = 0
        reviewer_obj.myseconds = 0
        ankimon_tracker_obj.general_card_count_for_battle += 1

        handle_review_count_achievement(total_reviews, achievements)

        s.item_receive_value -= 1
        if s.item_receive_value <= 0:
            s.item_receive_value = random.randint(3, 385)
            # Reward the item every time this trigger fires. The reward is
            # rolled and granted here, so it is never dropped: display_item()
            # only paints it. Two reasons the pop-up may be skipped: the user
            # turned it off (it interrupts reviews), or the liveness guard
            # (F24) found the seam window dead — it may have been closed (its
            # C++ object deleted) since boot. With the pop-up turned off, an
            # item on the Item Wishlist still gets a pop-up of its own.
            item_window = services.test_window
            reviewer_popups = settings_obj.get("gui.show_reviewer_popups", True)
            show_item_popup = reviewer_popups and settings_obj.get(
                "gui.pop_up_dialog_message_on_item", True
            )
            wishes = wished_items()  # An item that reaches its goal leaves the list.
            try:
                item_name = random_item()
            except Exception as exc:
                item_name = None
                if services.logger is not None:
                    services.logger.log("error", f"Could not grant the item reward: {exc}")
            if show_item_popup and item_name is not None and is_alive(item_window):
                try:
                    item_window.display_item(item_name)
                except RuntimeError as exc:
                    if services.logger is not None:
                        services.logger.log(
                            "error", f"Failed to display item reward popup: {exc}"
                        )
            elif (
                reviewer_popups
                and not show_item_popup
                and settings_obj.get(
                    "gui.pop_up_dialog_message_wishlist_override", True
                )
                and item_name in wishes
            ):
                # Presentation only: the reward is already granted, and the
                # rest of the review (badge, cash) is still due whether the
                # pop-up succeeds or not. A failure here is logged, not retried.
                try:
                    services.ui.show_wishlist_popup(
                        received_message(item_name),
                        detail=received_detail(item_name),
                        items=[item_name],
                    )
                except Exception as exc:
                    if services.logger is not None:
                        services.logger.log(
                            "error", f"Failed to show the wishlist item popup: {exc}"
                        )
            if not check_for_badge(achievements, 6):
                receive_badge(6, achievements)

        try:
            cash_interval = int(settings_obj.get("trainer.cash_reward_interval", 10))
            cash_amount = int(settings_obj.get("trainer.cash_reward_amount", 100))
        except (ValueError, TypeError):
            cash_interval = 10
            cash_amount = 100
        # Amulet Coin / Lucky Incense: both double prize money in the mainline
        # games (yes, identically — held either doubles the payout, not
        # stacking if you somehow had both). There's no "trainer battle" here
        # to key off of, so the effect applies to Ankimon's own cash-reward
        # interval instead.
        if getattr(main_pokemon, "held_item", None) in ("amulet-coin", "luck-incense"):
            cash_amount *= 2
        if cash_interval > 0 and total_reviews % cash_interval == 0:
            old_date = settings_obj.get("trainer.last_cash_reward_date", "")
            old_earned = settings_obj.get("trainer.cash_earned_today", 0)
            day_changed = old_date != today_str
            cash_earned_today = 0 if day_changed else old_earned

            if cash_earned_today < 400:
                allowed_amount = min(cash_amount, 400 - cash_earned_today)
                if allowed_amount > 0:
                    old_cash = settings_obj.get("trainer.cash")
                    new_cash = old_cash + allowed_amount
                    new_earned = cash_earned_today + allowed_amount
                    batch = (
                        getattr(services.db, "write_batch", None)
                        if services.db is not None
                        else None
                    )
                    # Write date (on day rollover), balance, and daily cap inside one
                    # batch so a failure never strands a new date or burns allowance.
                    class _RewardRollback(Exception):
                        pass

                    reward_saved = False
                    use_batch = callable(batch)
                    try:
                        with batch() if use_batch else contextlib.nullcontext():
                            date_ok = True
                            if day_changed:
                                date_ok = (
                                    settings_obj.set(
                                        "trainer.last_cash_reward_date", today_str
                                    )
                                    is not False
                                )
                            cash_ok = date_ok and (
                                settings_obj.set("trainer.cash", new_cash) is not False
                            )
                            earned_ok = cash_ok and (
                                settings_obj.set(
                                    "trainer.cash_earned_today", new_earned
                                )
                                is not False
                            )
                            if not earned_ok:
                                if use_batch:
                                    raise _RewardRollback()
                                if cash_ok:
                                    settings_obj.set("trainer.cash", old_cash)
                                if day_changed and date_ok:
                                    settings_obj.set(
                                        "trainer.last_cash_reward_date", old_date
                                    )
                        if earned_ok:
                            reward_saved = True
                    except Exception as reward_err:
                        reward_saved = False
                        cfg = getattr(settings_obj, "config", None)
                        if isinstance(cfg, dict):
                            cfg["trainer.cash"] = old_cash
                            cfg["trainer.cash_earned_today"] = old_earned
                            cfg["trainer.last_cash_reward_date"] = old_date
                        if hasattr(settings_obj, "compute_gui_config"):
                            settings_obj.compute_gui_config()
                        if not isinstance(reward_err, _RewardRollback):
                            report_failure = getattr(
                                settings_obj, "_report_save_failure", None
                            )
                            if callable(report_failure):
                                report_failure(reward_err, "save cash reward")
                            elif logger is not None:
                                logger.log(
                                    "warning",
                                    f"Could not save cash reward: {reward_err}",
                                )
                    if reward_saved:
                        trainer_card.cash = settings_obj.get("trainer.cash")
                        try:
                            from .singletons import notify_stats_changed

                            notify_stats_changed()
                        except Exception:
                            pass
            elif day_changed:
                settings_obj.set("trainer.last_cash_reward_date", today_str)

        if (
            battle_sounds == True
            and ankimon_tracker_obj.general_card_count_for_battle == 1
        ):
            play_sound(enemy_pokemon.id, settings_obj)

        # This turn's battle-log line and per-side damage. Only the
        # cards-per-round batch below actually runs the poke_engine
        # simulation, so on every other review they keep these defaults —
        # bound here rather than read back out of locals() by name further
        # down, where a rename would silently disable the message box and
        # both shakes instead of raising.
        formatted_battle_log = None
        true_dmg_from_user_move = 0
        true_dmg_from_enemy_move = 0

        round_due = ankimon_tracker_obj.cards_battle_round >= _get_cards_per_round()
        if round_due:
            enemy_pokemon.ball_thrown = False
        if round_due and getattr(enemy_pokemon, "already_caught", False) is True:
            # It was caught, but the next wild Pokemon could not be made then.
            # Try again instead of fighting one that is in the collection.
            ankimon_tracker_obj.cards_battle_round = 0
            _next_wild_pokemon()
            encounter_replaced = True
        elif round_due and enemy_pokemon.hp < 1:
            # The wild Pokemon waits for Catch or Defeat. No round is fought until
            # then, or poison and burns would go on hurting the player's Pokemon.
            # A queued flee does nothing here: the choice ends this battle.
            ankimon_tracker_obj.cards_battle_round = 0
            encounter_replaced = _settle_enemy_faint(s, services.test_window)
        elif round_due:
            ankimon_tracker_obj.cards_battle_round = 0
            ankimon_tracker_obj.attack_counter = 0
            # A flee queued from the Ankimon > Game menu takes this turn: the
            # battle ends with no exp and no capture, and a new wild Pokemon
            # appears.
            if (
                getattr(ankimon_tracker_obj, "flee_requested", False)
                and not _trapped_from_fleeing()
            ):
                _flee_from_battle()
                return
            ankimon_tracker_obj.pokemon_encounter += 1
            ankimon_tracker_obj.calc_multiply_card_rating()
            multiplier = ankimon_tracker_obj.multiplier
            review_grade = ankimon_tracker_obj.last_review_grade
            is_review_based_damage_enabled = settings_obj.get(
                "battle.review_based_damage", True
            )
            _rest_active_status(
                main_pokemon,
                s.new_state,
                reached_full=_credit_rest_to_active(main_pokemon, s.new_state),
            )

            user_forced, opponent_forced = pending_two_turn_moves(
                s.new_state, main_pokemon, s.mutator_full_reset
            )
            user_locked, opponent_locked = locked_in_moves(
                s.new_state, main_pokemon, enemy_pokemon, s.mutator_full_reset
            )
            user_forced = user_forced or user_locked

            enemy_active = (
                ankimon_tracker_obj.pokemon_encounter > 0 and enemy_pokemon.hp > 0
            )
            enemy_attack = "splash"
            color_move = None
            if enemy_active and (opponent_forced or multiplier < 1):
                enemy_attack = (
                    opponent_forced
                    or opponent_locked
                    or random.choice(enemy_pokemon.attacks or ["splash"])
                )
                color_move = enemy_attack

            lost_turn_to_swap = s.swap_turn_pending
            s.swap_turn_pending = False
            if lost_turn_to_swap:
                user_attack = "splash"
            else:
                user_attack = user_forced or random.choice(
                    main_pokemon.attacks or ["splash"]
                )

            if enemy_active and main_pokemon.hp > 0:
                if not lost_turn_to_swap and not user_forced:
                    if smart_battle_enabled(settings_obj):
                        user_attack = choose_best_move(
                            main_pokemon,
                            enemy_pokemon,
                            enemy_attack,
                            live_state=s.new_state,
                            mutator_full_reset=s.mutator_full_reset,
                            fallback=user_attack,
                            review_grade=review_grade,
                            review_multiplier=multiplier
                            if is_review_based_damage_enabled
                            else None,
                        )
                    elif settings_obj.get("controls.allow_to_choose_moves") == True:
                        chosen = services.ui.choose_move(main_pokemon.attacks)
                        if chosen == FLEE_CHOICE:
                            if not _trapped_from_fleeing():
                                _flee_from_battle()
                                return
                            # Trapped: the turn goes ahead with the move it had.
                            chosen = None
                        user_attack = chosen or user_attack
                color_move = user_attack

            color = "#F0B27A"
            if color_move:
                category = safe_get_random_move([color_move], logger=logger).get(
                    "category"
                )
                color = {"Status": "#F7DC6F", "Special": "#D2B4DE"}.get(category, color)

            # A correct answer makes the wild Pokemon sit out (it uses Splash),
            # which would leave Me First nothing to copy. Let it copy a damaging
            # move from the wild Pokemon's moveset instead.
            me_first_copy_source = None
            if enemy_active and not (opponent_forced or multiplier < 1):
                me_first_copy_source = sample_me_first_copy_source(
                    enemy_pokemon, user_attack
                )

            # A new battle, or a switch: also one back to the same Pokemon.
            fresh_start = s.mutator_full_reset != 0
            results = simulate_battle_with_poke_engine(
                main_pokemon,
                enemy_pokemon,
                user_attack,
                enemy_attack,
                s.mutator_full_reset,
                s.new_state,
                review_grade,
                track_move=tracked_move(main_pokemon.id),
                me_first_copy_source=me_first_copy_source,
            )
            if results is None:
                # The engine failed and has already shown its own error window.
                return

            # Unlike pokemon_encounter, this is kept when the window repaints.
            enemy_pokemon.battle_rounds = getattr(enemy_pokemon, "battle_rounds", 0) + 1
            battle_info = results[0]
            s.new_state = copy.deepcopy(results[1])
            s.dmg_from_enemy_move = results[2]
            s.dmg_from_user_move = results[3]
            s.mutator_full_reset = results[4]
            current_battle_info_changes = results[5]
            instructions = results[0]["instructions"]
            heals_to_user = sum(
                inst[2] for inst in instructions if inst[0:2] == ["heal", "user"]
            )
            heals_to_opponent = sum(
                inst[2] for inst in instructions if inst[0:2] == ["heal", "opponent"]
            )
            true_dmg_from_enemy_move = sum(
                inst[2] for inst in instructions if inst[0:2] == ["damage", "user"]
            )
            true_dmg_from_user_move = sum(
                inst[2] for inst in instructions if inst[0:2] == ["damage", "opponent"]
            )

            if true_dmg_from_enemy_move < 0:
                # abs() must be taken BEFORE zeroing, or the heal tooltip always
                # shows +0 instead of the recovered magnitude.
                heals_to_user += abs(true_dmg_from_enemy_move)
                true_dmg_from_enemy_move = 0
            if true_dmg_from_user_move < 0:
                heals_to_opponent += abs(true_dmg_from_user_move)
                true_dmg_from_user_move = 0

            # Count a landed use toward a move-use evolution (e.g. Stantler ->
            # Wyrdeer). Offer it on the use that completes it, and again at the
            # start of each battle while it stays due (say, until the player
            # travels to the required region).
            #
            # Galarian Yamask counts the HP it lost in this battle instead. A
            # switch or a faint starts over.
            if fresh_start or s.hp_lost_by != main_pokemon.individual_id:
                s.hp_lost, s.hp_lost_by = 0, main_pokemon.individual_id
            s.hp_lost = add_hp_lost(
                s.hp_lost, s.new_state.user.active.hp, battle_info
            )
            if (
                record_move_use(main_pokemon, battle_info)
                or record_hp_lost(main_pokemon, s.hp_lost)
                or (
                    ankimon_tracker_obj.pokemon_encounter == 1
                    and move_use_evolution_due(main_pokemon)
                )
            ):
                move_use_offer = _MoveUseOffer(
                    main_pokemon.individual_id,
                    main_pokemon.id,
                    main_pokemon.level,
                    getattr(main_pokemon, "gender", None),
                )

            main_pokemon.hp = s.new_state.user.active.hp
            main_pokemon.current_hp = s.new_state.user.active.hp
            enemy_pokemon.hp = s.new_state.opponent.active.hp
            enemy_pokemon.current_hp = s.new_state.opponent.active.hp

            enemy_status_changed, main_status_changed = update_pokemon_battle_status(
                battle_info, enemy_pokemon, main_pokemon
            )
            enemy_pokemon.battle_status = validate_pokemon_status(enemy_pokemon)
            main_pokemon.battle_status = validate_pokemon_status(main_pokemon)
            if round_interrupts_status_rest(battle_info):
                # Rest counts from the last hit or the end of the last status,
                # even if the round healed it back to full or put it back to
                # sleep.
                from .pyobj.pokemon_obj import restart_status_rest

                restart_status_rest(getattr(main_pokemon, "individual_id", None))
            # A status that landed this round starts resting toward a cure.
            _rest_active_status(main_pokemon, s.new_state)

            lines = battle_lines(
                battle_info=battle_info,
                multiplier=multiplier,
                main_pokemon=main_pokemon,
                enemy_pokemon=enemy_pokemon,
                user_attack=user_attack,
                enemy_attack=enemy_attack,
                dmg_from_user_move=true_dmg_from_user_move,
                dmg_from_enemy_move=true_dmg_from_enemy_move,
                user_hp_after=main_pokemon.hp,
                opponent_hp_after=enemy_pokemon.hp,
                battle_status=main_pokemon.battle_status,
                pokemon_encounter=ankimon_tracker_obj.pokemon_encounter,
                translator=translator,
                changes=current_battle_info_changes,
                review_based_damage=is_review_based_damage_enabled,
                explain_no_damage=settings_obj.get(
                    "gui.show_missed_and_blocked_attacks", False
                ),
            )

            if lost_turn_to_swap:
                swapped_name = (
                    getattr(main_pokemon, "display_name", None) or main_pokemon.name
                )
                text = f"{swapped_name} is switching in and lost its turn!"
                lines.insert(0, BattleLine(text, "user", headline=True))

            formatted_battle_log = BattleLog("\n".join(lines), lines)
            show_message(formatted_battle_log, color)

            # Observable turn outcome for the agent harness.
            events.emit(
                "battle",
                user=main_pokemon.name,
                enemy=enemy_pokemon.name,
                user_move=user_attack,
                enemy_move=enemy_attack,
                dmg_to_enemy=int(true_dmg_from_user_move),
                dmg_to_user=int(true_dmg_from_enemy_move),
                user_hp=int(main_pokemon.hp),
                enemy_hp=int(enemy_pokemon.hp),
                multiplier=multiplier,
            )

            if true_dmg_from_enemy_move > 0:
                _show_hp_change(-int(true_dmg_from_enemy_move), x=-150)
            if true_dmg_from_enemy_move > 0 and (multiplier < 1 or opponent_forced):
                reviewer_obj.myseconds = settings_obj.compute_special_variable(
                    "animate_time"
                )
                play_effect_sound(settings_obj, "HurtNormal")

            if true_dmg_from_user_move > 0:
                reviewer_obj.seconds = settings_obj.compute_special_variable(
                    "animate_time"
                )
                _show_hp_change(-int(true_dmg_from_user_move), x=150)
                if is_review_based_damage_enabled:
                    if multiplier == 1:
                        play_effect_sound(settings_obj, "HurtNormal")
                    elif multiplier < 1:
                        play_effect_sound(settings_obj, "HurtNotEffective")
                    elif multiplier > 1:
                        play_effect_sound(settings_obj, "HurtSuper")
                else:
                    play_effect_sound(settings_obj, "HurtNormal")
            else:
                reviewer_obj.seconds = 0

            if int(heals_to_user) != 0:
                _show_hp_change(int(heals_to_user), x=-300)

            if int(heals_to_opponent) != 0:
                _show_hp_change(int(heals_to_opponent), x=300)

            encounter_replaced = False
            if enemy_pokemon.hp < 1:
                enemy_pokemon.hp = 0
                # Liveness guards (F24): resolve both windows fresh from the
                # registry and only touch/pass them while their C++ objects are
                # alive. A dead window becomes None so the faint handler's own
                # None-checks (new_pokemon / display paths) take over instead of
                # raising "wrapped C/C++ object deleted".
                faint_window = services.test_window
                live_faint_window = faint_window if is_alive(faint_window) else None
                # Only when the window is actually showing the battle view.
                if (
                    live_faint_window is not None
                    and getattr(live_faint_window, "current_view", None) == "battle"
                ):
                    try:
                        # The killing blow's own frame: this turn's log line
                        # over the enemy sprite tipped on its side at 0 HP.
                        # It has to carry message_text — the end-of-turn
                        # repaint further down is skipped on exactly the
                        # turns a side faints, so without it the message box
                        # would show the PREVIOUS turn's text on the frame
                        # where the enemy actually died, and the last line of
                        # every battle would never be shown at all.
                        # force_ + paint_now because the faint handler
                        # replaces this frame (fresh encounter, or the death
                        # screen) inside this same call stack, well within
                        # the debounce window and long before Qt would paint
                        # on its own. No shake: the animation's timer steps
                        # would land on the NEXT encounter and jitter the
                        # wrong sprites.
                        live_faint_window.force_display_battle(
                            message_text=formatted_battle_log, paint_now=True
                        )
                    except RuntimeError:
                        live_faint_window = None
                # handle_enemy_faint() returns True when it replaced
                # enemy_pokemon with a fresh wild encounter (auto-catch/
                # auto-defeat/override/wishlist all do, via new_pokemon(),
                # which already painted that encounter's own intro frame) —
                # same reasoning as handle_main_pokemon_faint below: skip the
                # end-of-turn display_battle() so it doesn't immediately
                # overwrite that intro frame with this turn's stale text.
                # Manual mode (False) shows the death/catch screen instead,
                # already excluded from that repaint via the enemy_pokemon.hp
                # > 0 check further down.
                encounter_replaced = _settle_enemy_faint(s, live_faint_window)
        else:
            encounter_replaced = False

        if cry_counter == 10 and battle_sounds is True:
            play_sound(enemy_pokemon.id, settings_obj)

        if main_pokemon.hp < 1:
            main_pokemon.hp = 0
            # Liveness guard (F24): hand the faint handler a live window or None
            # (new_pokemon already None-checks before painting).
            main_faint_window = services.test_window
            live_main_faint_window = (
                main_faint_window if is_alive(main_faint_window) else None
            )
            # Not on a double faint: handle_enemy_faint() has already replaced
            # enemy_pokemon with a fresh wild encounter, so this frame would
            # show the NEXT enemy at full HP standing over the tipped-out main
            # Pokémon under the previous fight's log line.
            #
            # The current_view check mirrors the enemy-faint branch above, and
            # a same-turn double faint is exactly when it earns its keep: in
            # manual mode handle_enemy_faint() puts the death/catch screen up
            # and returns False, so encounter_replaced stays False and this
            # paint_now repaint would flash the battle scene over the screen
            # the player still has to answer.
            if (
                live_main_faint_window is not None
                and not encounter_replaced
                and getattr(live_main_faint_window, "current_view", None) == "battle"
            ):
                try:
                    # Mirror of the enemy-faint frame above, and it has to
                    # happen HERE: handle_main_pokemon_faint() heals the main
                    # Pokémon back to full HP as one of its first statements,
                    # so this is the only moment its sprite can be drawn
                    # tipped over at 0 HP, and the only moment the killing
                    # blow's log line can reach the message box before
                    # new_pokemon() paints the replacement encounter.
                    live_main_faint_window.force_display_battle(
                        message_text=formatted_battle_log, paint_now=True
                    )
                except RuntimeError:
                    live_main_faint_window = None
            # Manual-mode double faint: handle_enemy_faint() left the enemy
            # catch/defeat decision to the player instead of replacing the
            # encounter. Running handle_main_pokemon_faint() now would heal
            # main and spawn a fresh encounter before they answer it, so defer
            # the main-faint bookkeeping until the choice completes.
            #
            # "Enemy still fainted AND not replaced" is the whole condition.
            # This also used to require the Ankimon Window to be alive and on
            # its "death" view, which silently excluded the case where that
            # window is CLOSED -- the decision is still pending there, just via
            # the reviewer-side Catch/Defeat buttons (mw.catchpokemon /
            # mw.defeatpokemon) rather than the popup. In that case the faint
            # was handled immediately, new_pokemon() refreshed enemy_pokemon in
            # place to full HP, and the player's later Catch hit
            # CatchPokemonHook's `enemy_pokemon.hp < 1` guard and silently did
            # nothing -- the fainted Pokemon was simply lost.
            #
            # Auto modes cannot reach here: they replace the encounter, so
            # encounter_replaced is True by this point.
            enemy_decision_pending = not encounter_replaced and enemy_pokemon.hp < 1
            if enemy_decision_pending and _defer_main_faint_until_enemy_resolved(
                main_pokemon, enemy_pokemon, reviewer_obj, translator
            ):
                pass  # the resolver will run handle_main_pokemon_faint() later
            else:
                # Handling the faint HERE supersedes any deferral still armed
                # from an earlier round the player walked away from (they
                # closed the Ankimon Window rather than answering its death
                # screen). Disarm it first, or its stale callback fires a
                # phantom faint on the next unrelated catch/defeat.
                _cancel_main_faint_deferral()
                handle_main_pokemon_faint(
                    main_pokemon,
                    enemy_pokemon,
                    live_main_faint_window,
                    reviewer_obj,
                    translator,
                )
            s.mutator_full_reset = 1
            # Either a fresh encounter now stands in enemy_pokemon's place, or
            # (deferred double faint) the enemy death screen is up — neither
            # wants the end-of-turn repaint below.
            # handle_main_pokemon_faint() heals main and, via new_pokemon(),
            # replaces enemy_pokemon with a fresh wild encounter AND already
            # painted that encounter's own intro frame. Below, the final
            # display_battle() call would otherwise immediately repaint over
            # that intro frame with THIS turn's now-stale battle-log text and
            # shake flags — both describe the fight that just ended against
            # the enemy that no longer exists.
            encounter_replaced = True

        reviewer_obj.refresh_hud()
        # Liveness guard (F24): is_alive replaces the bare None-check so a
        # deleted-but-non-None widget can't raise on the end-of-turn repaint.
        final_window = services.test_window
        if not encounter_replaced and is_alive(final_window) and enemy_pokemon.hp > 0:
            # The ATTACKER shakes, not the one hit: main dealing damage means
            # main attacked (shake main's sprite), enemy dealing damage means
            # enemy attacked (shake enemy's sprite) — both can be true in the
            # same turn if neither side fainted the other first.
            try:
                final_window.display_battle(
                    message_text=formatted_battle_log,
                    shake_enemy=bool(true_dmg_from_enemy_move),
                    shake_main=bool(true_dmg_from_user_move),
                )
            except RuntimeError:
                pass

        if move_use_offer is not None:
            _offer_move_use_evolution(move_use_offer)
    except Exception as e:
        show_warning_with_traceback(
            exception=e, message="An error occurred in reviewer:"
        )


def _show_hp_change(amount, x):
    """Show "-5 HP" or "+5 HP". ``x`` puts it on the side of the Pokémon that it is about.

    Onigiri's HUD knows these messages by exactly this text, in every language."""
    if amount:  # Shedinja's Substitute costs a quarter of 1 HP.
        show_message(f"{amount:+d} HP", "#68FA94" if amount > 0 else "#F06060", x=x)


def _trapped_from_fleeing():
    """Whether a wild Shadow Tag holder keeps the player in battle. If so, say why
    and drop the queued flee, so the battle simply carries on."""
    if not traps_player(enemy_pokemon, main_pokemon):
        return False
    from .localized_text import ability_name

    ankimon_tracker_obj.flee_requested = False
    name = (
        getattr(enemy_pokemon, "display_name", None)
        or str(enemy_pokemon.name).capitalize()
    )
    events.emit("flee_trapped", pokemon=enemy_pokemon.name, id=enemy_pokemon.id)
    show_message(
        services.translator.translate(
            "flee_trapped",
            pokemon_name=name,
            ability=ability_name("shadowtag", "Shadow Tag"),
        ),
        "#E74C3C",
    )
    return True


def _next_wild_pokemon():
    test_window = services.test_window
    new_pokemon(
        enemy_pokemon,
        test_window if is_alive(test_window) else None,
        ankimon_tracker_obj,
        reviewer_obj,
        update_hud=True,
    )


def _flee_from_battle():
    """End the wild battle without exp or capture and roll a new encounter."""
    fled_from = enemy_pokemon.name
    name = getattr(enemy_pokemon, "display_name", None) or str(fled_from).capitalize()
    ankimon_tracker_obj.general_card_count_for_battle = 0
    events.emit(
        "flee", pokemon=fled_from, id=enemy_pokemon.id, level=enemy_pokemon.level
    )
    _next_wild_pokemon()
    show_message(
        services.translator.translate("flee_success", pokemon_name=name), "#5DADE2"
    )


class _MoveUseOffer(NamedTuple):
    """The Pokémon a move-use evolution became due for, as it was that turn."""

    individual_id: str
    id: int
    level: int
    gender: Optional[str]


def _offer_move_use_evolution(offer):
    """Offer the evolution to the Pokémon that earned it this turn.

    A faint or a reward this turn can switch the active companion, so the offer
    goes to the individual that made the use, wherever it now is. A level-up of
    that individual this turn has already run the evolution check, and an
    evolution has changed its species; either way there is nothing to offer.
    """
    from .functions.pokedex_functions import check_evolution_for_pokemon, safe_int

    if getattr(main_pokemon, "individual_id", None) == offer.individual_id:
        pokemon = main_pokemon
        species, level = pokemon.id, pokemon.level
        everstone = pokemon.everstone
        rejected = getattr(pokemon, "evolution_rejected", False)
        name = pokemon.name
        nature = getattr(pokemon, "nature", None)
    else:
        record = services.db.get_pokemon(offer.individual_id)
        if not record:
            return
        species, level = record.get("id"), record.get("level")
        everstone = record.get("everstone", False)
        rejected = record.get("evolution_rejected", False)
        name = record.get("name")
        nature = record.get("nature")
    if safe_int(species) != safe_int(offer.id) or safe_int(level) != safe_int(
        offer.level
    ):
        return
    evo_id = check_evolution_for_pokemon(
        offer.individual_id,
        offer.id,
        offer.level,
        services.ui.get_evolution_window(),
        everstone,
        rejected,
        gender=offer.gender,
        nature=nature,
    )
    if evo_id is not None:
        events.emit(
            "evolution_offered",
            pokemon=name,
            individual_id=offer.individual_id,
            trigger="move_use",
            evo_id=evo_id,
        )
