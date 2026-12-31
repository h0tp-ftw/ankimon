"""Mobile reviews are shared work. Only claiming or dismissing them changes a game."""

import importlib
import json
import random
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from test_mobile_sync import (
    _Settings,
    _bash_turns,
    _encounter,
    _preview,
    _queue,
    _stub_mobile_host,
    friendship_companion as friendship_companion,
)
from test_save_sync import boot, peers as peers


@pytest.fixture
def mobile(friendship_companion, monkeypatch):
    s = friendship_companion
    _stub_mobile_host()
    s.main = s.create(active=True)
    s.db.save_team([{"individual_id": s.main.individual_id}])
    _encounter(monkeypatch, s, s.main)
    _bash_turns(monkeypatch, s, lambda turn: True, win_on=1)
    s.settings = s.services.settings = _Settings(
        {
            "battle.cards_per_round": 1,
            "battle.automatic_battle": 2,
            "trainer.level": 1,
            "trainer.xp": 49,
            "trainer.total_xp": 49,
            "trainer.cash": 20,
            "trainer.cash_reward_interval": 1,
            "trainer.cash_reward_amount": 10,
        }
    )
    s.db.save_all_config(s.settings.d)
    s.card = s.services.trainer_card = SimpleNamespace(
        level=1,
        xp=49,
        total_xp=49,
        cash=20,
        on_level_up=Mock(),
    )
    s.services.achievements = {}
    s.game = importlib.import_module("Ankimon.save_sync")
    s.undo = importlib.import_module("Ankimon.functions.mobile_undo")
    s.rows = lambda: s.game._local(s.db.db_path)[0]
    s.bulk = lambda: s.sync.resolve_all(
        s.db, s.settings, None, s.card, s.main, day_cutoff=1
    )
    s.preview = lambda: _preview(s, s.main.individual_id, s.main, s.settings)
    s.commit = lambda choice, preview: s.sync.commit_replay_outcome(
        choice, preview, s.db, s.settings, s.card, s.main, s.services.achievements
    )
    _queue(s.db, 3)
    return s


def test_preview_and_estimate_never_change_the_game(mobile):
    s = mobile
    before = s.rows()
    state = random.getstate()
    s.preview()
    s.sync.run_mobile_battles(
        commit=False,
        db=s.db,
        settings_obj=s.settings,
        tracker=None,
        trainer_card=s.card,
        main_pokemon=s.main,
        day_cutoff=1,
    )
    assert s.rows() == before
    assert random.getstate() == state


@pytest.mark.parametrize("choice", ["catch", "defeat"])
def test_a_battle_without_enough_reviews_waits_for_more(mobile, monkeypatch, choice):
    """#1306: it used every waiting review, although nobody had fainted."""
    s = mobile
    _bash_turns(monkeypatch, s, lambda turn: True, win_on=5)
    shown = s.sync.resolve_next(
        "", s.db, s.settings, None, s.card, s.main, day_cutoff=1
    )
    assert shown["result"]["unfinished"] is True
    assert shown["result"]["remaining"] == 3
    after_preview = s.rows()
    refused = s.commit(choice, shown["current_pending_outcome"])
    assert refused["success"] is False and "still waiting" in refused["error"]
    assert s.rows() == after_preview
    assert s.undo.latest(s.db) is None

    _queue(s.db, 3, first=503)
    battle = s.preview()
    assert battle["unfinished"] is False and len(battle["review_ids"]) == 5
    result = s.commit(choice, battle)
    assert result["success"], result
    assert result["remaining"] == s.db.get_pending_mobile_count() == 1


@pytest.mark.parametrize("cards_per_round", [2, 5])
def test_more_reviews_do_not_change_the_wild_pokemon(
    mobile, monkeypatch, cards_per_round
):
    """The page promises the same battle, even with less than a round waiting."""
    s = mobile
    s.settings.set("battle.cards_per_round", cards_per_round)
    s.sync.dismiss_mobile_reviews(s.db)
    _bash_turns(monkeypatch, s, lambda turn: True, win_on=3)
    wild = s.sync._generate_encounter()
    met = []

    def generate(level, tracker, *_):
        # The day's reviews decide the odds of each tier.
        met.append((random.random(), tracker.get_total_reviews()))
        return {**wild, "level": random.randint(1, 60)}

    monkeypatch.setattr(s.sync, "_generate_encounter", generate)
    _queue(s.db, 1, first=600)
    first_preview = s.preview()
    assert first_preview["unfinished"]
    saved = s.db.get_user_data(s.sync.PENDING_MOBILE_ENCOUNTER_KEY)
    assert saved is not None
    _queue(s.db, 30, first=601)
    battle = s.preview()
    assert not battle["unfinished"]
    # Persistence keeps the exact saved encounter without re-rolling.
    assert len(met) == 1
    assert battle["enemy_pokemon"].id == saved["id"]
    assert battle["enemy_pokemon"].level == saved["level"]
    assert battle["enemy_pokemon"].individual_id == saved["individual_id"]
    # Auto-Resolve All restores encounter #1 without re-rolling it.
    assert s.bulk()["success"]
    history = s.db.get_mobile_history()
    saved_after = s.db.get_user_data(s.sync.PENDING_MOBILE_ENCOUNTER_KEY)
    # Every encounter started was generated exactly once (no re-roll on #1).
    assert len(met) == len(history) + (1 if saved_after is not None else 0)
    first = history[-1]
    assert first["enemy_level"] == battle["enemy_pokemon"].level
    if saved_after is not None:
        assert saved_after["first_review_id"] != saved["first_review_id"]


def test_only_a_paused_replay_holds_back_auto_resolve(mobile):
    """After a sync, Auto-resolve asks this before it takes the queue (#1306)."""
    s = mobile
    s.settings.set("mobile.resolution_mode", "auto")
    in_progress = lambda: s.sync.replay_in_progress(s.db)  # noqa: E731
    assert not in_progress()
    battle = s.preview()
    assert in_progress()  # paused before the first choice
    assert s.commit("defeat", battle)["success"]
    assert in_progress()  # two reviews are left

    # Undo brings the reviews back, and with them the replay they belong to.
    s.sync.dismiss_mobile_reviews(s.db)
    assert not in_progress()
    s.undo.undo(s.db, s.undo.latest(s.db)["id"])
    assert in_progress()

    # A finished replay does not hold back the reviews of a later sync.
    while s.db.get_pending_mobile_count():
        assert s.commit("catch", s.preview())["success"]
    _queue(s.db, 1, first=600)
    assert not in_progress()


def test_auto_resolve_waits_for_a_battle_that_ran_out_of_reviews(mobile, monkeypatch):
    """#1443: the next sync finished it, after the page had said to review more."""
    s = mobile
    s.settings.set("mobile.resolution_mode", "auto")
    in_progress = lambda: s.sync.replay_in_progress(s.db)  # noqa: E731
    _bash_turns(monkeypatch, s, lambda turn: True, win_on=5)
    assert s.preview()["unfinished"]
    assert in_progress()
    _queue(s.db, 3, first=600)
    assert in_progress()

    # The player finishes it. The replay goes on until its last review is used.
    battle = s.preview()
    assert not battle["unfinished"]
    assert s.commit("catch", battle)["success"]
    assert s.db.get_pending_mobile_count() == 1
    assert in_progress()
    s.sync.dismiss_mobile_reviews(s.db)
    _queue(s.db, 1, first=700)
    assert not in_progress()


def _scripted_battles(monkeypatch, s, *lengths):
    """Battle N is won on its turn ``lengths[N]``, and every turn lands a tracked move."""
    bridge = importlib.import_module("Ankimon.poke_engine_hooks")
    fought = []

    def simulate(companion, enemy, user_move, enemy_move, reset, state, grade, **_):
        turn = (state or 0) + 1
        if turn == 1:
            fought.append(enemy)
        if turn == lengths[len(fought) - 1]:
            enemy.hp = 0
        info = {"user_move": "psyshieldbash", "user_move_landed": True}
        return info, turn, 0, 1, 0, []

    monkeypatch.setattr(bridge, "simulate_battle_with_poke_engine", simulate)


def test_auto_resolve_all_keeps_a_battle_it_cannot_finish(mobile, monkeypatch):
    """#1443: on Manual, the wild Pokémon "escaped" with every waiting review."""
    s = mobile
    s.settings.set("mobile.resolution_mode", "manual")
    _scripted_battles(monkeypatch, s, 5, 5, 5)
    assert s.preview()["unfinished"]
    before = s.rows()
    result = s.bulk()
    assert result["success"], result
    assert result["unfinished_reviews"] == 3
    assert result["resolved"] == result["reviews_processed"] == 0
    assert result["cash_gained"] == result["trainer_xp_gained"] == 0
    assert s.db.get_mobile_history() == []
    assert s.rows() == before  # queue, cash, encounter count: nothing moved
    assert s.undo.latest(s.db) is None
    assert s.card.cash == 20

    _queue(s.db, 2, first=600)
    result = s.bulk()
    assert (result["resolved"], result["unfinished_reviews"]) == (1, 0)
    assert s.db.get_pending_mobile_count() == 0
    (row,) = s.db.get_mobile_history()
    assert row["outcome"] in ("caught", "defeated")


@pytest.mark.parametrize("cards_per_round", [1, 2])
def test_auto_resolve_all_pays_only_for_the_battles_it_finished(
    mobile, monkeypatch, cards_per_round
):
    """The kept battle is paid once: when it is finished."""
    s = mobile
    s.settings.set("battle.cards_per_round", cards_per_round)
    s.main.id, s.main.name, s.main.evo_condition = 234, "stantler", 0
    s.db.save_main_pokemon(s.main.to_dict())
    uses = lambda: s.db.get_pokemon(s.main.individual_id)["evo_condition"]  # noqa: E731
    _queue(s.db, 5 * cards_per_round - 3, first=503)  # five turns: 2 + 3 of 4
    before = s.rows()
    _scripted_battles(monkeypatch, s, 2, 4)
    result = s.bulk()
    assert result["resolved"] == 1
    assert result["reviews_processed"] == 2 * cards_per_round
    assert result["unfinished_reviews"] == 3 * cards_per_round
    assert result["cash_gained"] == 20 * cards_per_round
    assert s.db.get_pending_mobile_count() == 3 * cards_per_round
    (row,) = s.db.get_mobile_history()
    assert row["cash_gained"] == result["cash_gained"]
    assert uses() == 2  # not the three of the kept battle
    assert s.sync._encounter_count(s.db, cards_per_round) == 1

    played = result["reviews_processed"]
    assert s.undo.undo(s.db, s.undo.latest(s.db)["id"]) == played
    assert s.rows() == before
    _scripted_battles(monkeypatch, s, 2, 4)
    assert s.bulk()["reviews_processed"] == played

    _queue(s.db, cards_per_round, first=600)
    _scripted_battles(monkeypatch, s, 4)
    result = s.bulk()
    assert (result["resolved"], result["unfinished_reviews"]) == (1, 0)
    assert result["cash_gained"] == 40 * cards_per_round
    assert uses() == 6
    assert s.sync._encounter_count(s.db, cards_per_round) == 2
    assert s.db.get_pending_mobile_count() == 0


def test_a_battle_that_never_ends_does_not_block_the_queue(mobile, monkeypatch):
    s = mobile
    limit = s.sync.AUTO_RESOLVE_TURN_LIMIT
    s.sync.dismiss_mobile_reviews(s.db)
    _queue(s.db, limit - 1, first=1000)
    _scripted_battles(monkeypatch, s, None)
    result = s.bulk()
    assert (result["resolved"], result["unfinished_reviews"]) == (0, limit - 1)

    _queue(s.db, 4, first=2000)
    _scripted_battles(monkeypatch, s, None, 2, 9)
    result = s.bulk()
    assert (result["resolved"], result["unfinished_reviews"]) == (2, 1)
    assert s.db.get_pending_mobile_count() == 1
    assert [row["outcome"] for row in s.db.get_mobile_history()] in (
        ["caught", "escaped"],
        ["defeated", "escaped"],
    )


def test_stop_keeps_the_reviews_of_the_battle_it_interrupts(mobile, monkeypatch):
    s = mobile
    _queue(s.db, 5, first=503)
    _scripted_battles(monkeypatch, s, 2, 6)
    result = s.sync.resolve_all(
        s.db,
        s.settings,
        None,
        s.card,
        s.main,
        day_cutoff=1,
        progress_callback=lambda info: info["processed"] < 5,
    )
    assert (result["resolved"], result["reviews_processed"]) == (1, 2)
    assert result["unfinished_reviews"] == 3
    assert result["cash_gained"] == 20
    assert s.db.get_pending_mobile_count() == 6
    assert len(s.db.get_mobile_history()) == 1


def test_the_estimate_pays_what_auto_resolve_all_pays(mobile, monkeypatch):
    s = mobile
    _queue(s.db, 2, first=503)
    _scripted_battles(monkeypatch, s, 2, 4)
    estimate = s.sync.run_mobile_battles(
        commit=False,
        db=s.db,
        settings_obj=s.settings,
        tracker=None,
        trainer_card=s.card,
        main_pokemon=s.main,
        day_cutoff=1,
    )
    _scripted_battles(monkeypatch, s, 2, 4)
    result = s.bulk()
    assert estimate["encounters"] == result["resolved"] == 1
    assert estimate["cash"] == result["cash_gained"] == 20


def test_auto_resolve_all_takes_over_a_paused_replay(mobile, monkeypatch):
    """The next sync finishes the battle it kept. Undo brings the replay back."""
    s = mobile
    s.settings.set("mobile.resolution_mode", "auto")
    in_progress = lambda: s.sync.replay_in_progress(s.db)  # noqa: E731
    _scripted_battles(monkeypatch, s, 1)
    s.preview()
    assert in_progress()
    _scripted_battles(monkeypatch, s, 1, 5)
    result = s.bulk()
    assert (result["resolved"], result["unfinished_reviews"]) == (1, 2)
    assert not in_progress()
    s.undo.undo(s.db, s.undo.latest(s.db)["id"])
    assert in_progress()

    # Stop is not a decision to auto-resolve the rest.
    _scripted_battles(monkeypatch, s, 5)
    s.sync.resolve_all(
        s.db,
        s.settings,
        None,
        s.card,
        s.main,
        day_cutoff=1,
        progress_callback=lambda info: info["processed"] < 2,
    )
    assert in_progress()


def test_a_replay_is_remembered_only_where_a_sync_could_resolve_it(mobile):
    s = mobile
    s.settings.set("mobile.resolution_mode", "manual")
    s.preview()
    assert not s.sync.replay_in_progress(s.db)


@pytest.mark.parametrize("mode", ["replay", "bulk"])
def test_failed_turn_leaves_the_whole_batch_pending(mobile, monkeypatch, mode):
    s = mobile
    bridge = importlib.import_module("Ankimon.poke_engine_hooks")
    simulate = bridge.simulate_battle_with_poke_engine
    calls = 0

    def fail(*args, **kwargs):
        nonlocal calls
        calls += 1
        if mode == "bulk" and calls == 1:
            return simulate(*args, **kwargs)
        if mode == "bulk":
            return None  # the engine's own failure signal
        raise ValueError("simulation error")

    monkeypatch.setattr(bridge, "simulate_battle_with_poke_engine", fail)
    before = s.rows()
    state = random.getstate()
    with pytest.raises(RuntimeError, match="still pending"):
        s.preview() if mode == "replay" else s.bulk()
    assert s.rows() == before
    assert random.getstate() == state
    assert s.undo.latest(s.db) is None
    assert s.card.cash == 20


@pytest.mark.parametrize("stop,played", [(0, 0), (2, 0), (5, 3)])
def test_stop_keeps_an_unplayed_turn_and_its_payout_pending(mobile, stop, played):
    s = mobile
    s.settings.set("battle.cards_per_round", 3)
    _queue(s.db, 3, first=503)
    before = s.rows()
    result = s.sync.resolve_all(
        s.db,
        s.settings,
        None,
        s.card,
        s.main,
        day_cutoff=1,
        progress_callback=lambda info: info["processed"] < stop,
    )
    assert result["reviews_processed"] == played
    assert result["cash_gained"] == 10 * played
    assert s.db.get_pending_mobile_count() == 6 - played
    if played:
        assert s.undo.undo(s.db, s.undo.latest(s.db)["id"]) == played
    assert s.rows() == before


def test_phone_answer_on_the_same_card_is_still_available(mobile):
    s = mobile
    col = SimpleNamespace(db=Mock())
    col.db.list.return_value = [111, 222]
    col.db.all.return_value = [(111, 7, 3, 600, 1), (222, 7, 3, 600, 1)]
    try:
        s.sync.record_desktop_review(222, card_id=7)
        excluded = s.sync.get_desktop_session_revlog_ids(col)
        assert [r["id"] for r in s.sync.detect_mobile_reviews(col, 100, excluded)] == [
            111
        ]
        col.db.list.assert_not_called()
    finally:
        s.sync.clear_desktop_session()


def test_mobile_preview_does_not_send_ally_only_moves_to_a_singles_battle(
    friendship_companion,
):
    s = friendship_companion
    main = s.create(active=True)
    enemy = s.create(individual_id="enemy")
    main.attacks = ["Helping Hand"]
    enemy.attacks = ["dragoncheer"]
    assert s.sync._mobile_turn_moves(main, enemy, None, 1, 1) == ("splash", "splash")
    enemy.attacks = ["tackle"]
    assert s.sync._mobile_turn_moves(main, enemy, None, 1, 1) == ("splash", "tackle")


def test_undo_does_not_reactivate_an_old_replay(mobile):
    s = mobile
    preview = s.preview()
    assert s.commit("defeat", preview)["success"]
    s.undo.undo(s.db, s.undo.latest(s.db)["id"])
    before = s.rows()
    result = s.commit("catch", preview)
    assert not result["success"] and result["stale"]
    assert s.rows() == before
    fresh = s.commit("catch", s.preview())
    assert fresh["success"], fresh


def test_no_catch_after_loss_or_reward_for_a_released_companion(mobile):
    s = mobile
    preview = s.preview()
    before = s.rows()
    assert not s.commit("catch", dict(preview, companion_fainted=True))["success"]
    assert s.rows() == before
    with s.db._get_connection() as conn:
        conn.execute(
            "DELETE FROM captured_pokemon WHERE individual_id=?",
            (s.main.individual_id,),
        )
    after = s.rows()
    assert s.commit("defeat", preview)["stale"]
    assert s.rows() == after


def test_replay_and_bulk_work_are_bound_to_the_scan_at_click_time(mobile, monkeypatch):
    s = mobile
    sync = Mock()
    monkeypatch.setattr(s.services, "_save_sync", sync, raising=False)
    sync.mobile_permission.return_value = 1
    expected = s.sync.mobile_permission(s.db)
    preview = s.preview()
    before = s.rows()
    sync.mobile_permission.return_value = 2
    result = s.commit("defeat", preview)
    assert result["stale"] and not result["success"]
    with pytest.raises(s.sync.StaleMobileReplay):
        s.sync.resolve_all(
            s.db, s.settings, None, s.card, s.main, day_cutoff=1, expected=expected
        )
    assert s.rows() == before


@pytest.mark.parametrize("action", ["bulk", "undo"])
def test_interruption_rolls_back_both_action_and_undo(mobile, monkeypatch, action):
    s = mobile
    assert s.commit("defeat", s.preview())["success"]
    receipt = s.undo.latest(s.db)
    before = s.rows()
    sync = Mock()
    monkeypatch.setattr(s.services, "_save_sync", sync, raising=False)
    sync.mobile_permission.side_effect = [1, 2]
    with pytest.raises(ValueError, match="synced"):
        if action == "bulk":
            s.bulk()
        else:
            s.undo.undo(s.db, receipt["id"])
    assert s.rows() == before
    assert s.undo.latest(s.db) == receipt
    assert s.card.cash == s.db.get_config_value("trainer.cash")


@pytest.mark.parametrize("action", ["bulk", "defeat", "catch", "dismiss"])
def test_undo_returns_the_exact_game_and_reviews_once(mobile, action):
    s = mobile
    undo = importlib.import_module("Ankimon.functions.mobile_undo")
    before = s.rows()
    if action == "bulk":
        assert s.bulk()["success"]
    elif action == "dismiss":
        assert s.sync.dismiss_mobile_reviews(s.db) == 3
    else:
        result = s.commit(action, s.preview())
        assert result["success"], result
    receipt = undo.latest(s.db)
    assert receipt["reviews"] == (3 if action in ("bulk", "dismiss") else 1)
    assert s.db.get_pending_mobile_count() == 3 - receipt["reviews"]
    if action in ("defeat", "bulk"):
        assert s.db.get_config_value("trainer.level") == s.card.level == 2
        assert s.db.get_config_value("trainer.cash") == s.card.cash > 20
    undo.undo(s.db, receipt["id"])
    assert s.rows() == before
    assert s.db.get_pending_mobile_count() == 3
    assert s.card.level == 1 and s.card.cash == 20
    assert s.settings.get("trainer.cash") == 20
    assert undo.latest(s.db) is None
    with pytest.raises(ValueError):
        undo.undo(s.db, receipt["id"])
    assert s.rows() == before


def test_undo_does_not_leave_a_locked_gift_in_battle(mobile):
    """Undo takes back the trainer level that opened it (#1435)."""
    s = mobile
    s.create(individual_id="FIGHTER")
    s.db.save_team([{"individual_id": "FIGHTER"}])
    gift = s.create(individual_id="GIFT").to_dict()
    s.db.save_pokemon({**gift, "nickname": "Mewmew", "unlock_level": 2})
    before = s.rows()
    assert s.db.set_main_pokemon("GIFT") is False
    assert s.bulk()["success"] and s.db.get_config_value("trainer.level") == 2
    assert s.db.set_main_pokemon("GIFT")
    after = s.rows()
    receipt = s.undo.latest(s.db)["id"]
    why = (
        "Without these rewards, Mewmew is locked until your trainer level is 2. "
        "Make another Pokémon active first."
    )
    with pytest.raises(ValueError, match=why):
        s.undo.undo(s.db, receipt)
    assert s.rows() == after
    s.db.set_main_pokemon(s.main.individual_id)
    assert s.undo.undo(s.db, receipt) == 3
    assert s.rows() == before


def test_undo_goes_back_to_the_very_level_that_a_gift_needs(mobile):
    s = mobile
    s.create(individual_id="FIGHTER")
    s.db.save_team([{"individual_id": "FIGHTER"}])
    s.db.save_pokemon({**s.db.get_main_pokemon(), "unlock_level": 1})
    assert s.bulk()["success"]
    assert s.undo.undo(s.db, s.undo.latest(s.db)["id"]) == 3
    assert s.db.get_config_value("trainer.level") == 1


def test_undo_still_works_after_the_start_up_cp_repair(mobile):
    """Start-up rewrites a saved CP that doesn't fit its Pokémon, and Undo refuses
    a Pokémon that has changed, so a reward must leave nothing to repair (#1409)."""
    from Ankimon.business import calculate_cp_from_dict, pokemon_cp_is_stale

    s = mobile
    main_id = s.main.individual_id
    with s.db.pokemon_reward_transaction(main_id) as row:
        row["xp"] = 10**5
        row["cp"] = old_cp = calculate_cp_from_dict(row)
    before = s.rows()
    assert s.bulk()["success"]
    assert calculate_cp_from_dict(s.db.get_pokemon(main_id)) > old_cp
    for pokemon in s.db.get_all_pokemon():
        if pokemon_cp_is_stale(pokemon):
            with s.db.pokemon_reward_transaction(pokemon["individual_id"]) as row:
                row["cp"] = calculate_cp_from_dict(row)
    assert s.undo.undo(s.db, s.undo.latest(s.db)["id"]) == 3
    assert s.rows() == before


@pytest.mark.parametrize(
    "change", ["cash", "training", "nickname", "team", "xp-share", "history"]
)
def test_undo_never_discards_later_edits_or_dependent_catches(mobile, change):
    s = mobile
    catch = change in ("nickname", "team", "xp-share")
    result = s.commit("catch" if catch else "defeat", s.preview())
    assert result["success"], result
    if catch:
        caught = next(key for key, main, _ in s.rows()["captured_pokemon"] if not main)
        if change == "team":
            s.db.save_team([{"individual_id": caught}])
        elif change == "xp-share":
            s.db.set_config_value("trainer.xp_share", caught)
        else:
            with s.db.pokemon_reward_transaction(caught) as row:
                row["nickname"] = "Snowy"
    elif change == "cash":
        s.db.set_config_value("trainer.cash", 17)
    elif change == "training":
        with s.db.pokemon_reward_transaction(s.main.individual_id) as row:
            row["xp"] += 1
    else:
        s.db.clear_mobile_history()
    after = s.rows()
    with pytest.raises(ValueError, match="changed|in use"):
        s.undo.undo(s.db, s.undo.latest(s.db)["id"])
    assert s.rows() == after


def test_undo_restores_shared_xp_and_trimmed_history_keeps_unrelated_edits(mobile):
    s = mobile
    shared = s.create(individual_id="share", friendship=30)
    s.settings.set("trainer.xp_share", shared.individual_id)
    s.db.set_config_value("trainer.xp_share", shared.individual_id)
    s.db.add_mobile_history_entries_batch([{"timestamp": i} for i in range(500)])
    before = s.rows()
    assert s.bulk()["success"]
    assert s.db.get_pokemon(shared.individual_id)["xp"] > shared.xp
    _queue(s.db, 1, first=505)
    s.db.set_config_value("trainer.name", "Robin")
    s.db.set_config_value("gui.language", "fr")
    s.db.set_config_value("leaderboard.api_key", "private")
    undo_id = s.undo.latest(s.db)["id"]
    assert "private" not in dict(s.rows()["metadata"])["mobile_undo"]
    assert s.undo.undo(s.db, undo_id) == 3
    now = s.rows()
    assert now["captured_pokemon"] == before["captured_pokemon"]
    assert now["mobile_battle_history"] == before["mobile_battle_history"]
    assert now["pending_mobile_battles"][:-1] == before["pending_mobile_battles"]
    assert s.db.get_pending_mobile_count() == 4
    assert s.db.get_config_value("trainer.name") == "Robin"
    assert s.db.get_config_value("gui.language") == "fr"
    assert s.db.get_config_value("leaderboard.api_key") == "private"


@pytest.mark.parametrize("fail", ["history", "receipt", "catch", "undo"])
def test_failed_write_keeps_original_queue_rewards_and_undo(mobile, monkeypatch, fail):
    s = mobile
    assert s.commit("defeat", s.preview())["success"]
    original = s.rows()
    achievements = dict(s.services.achievements)
    if fail == "history":
        monkeypatch.setattr(
            s.db, "add_mobile_history_entries_batch", lambda entries: False
        )
        with pytest.raises(RuntimeError, match="history"):
            s.bulk()
    elif fail == "receipt":
        monkeypatch.setattr(
            s.undo, "_save", Mock(side_effect=sqlite3.OperationalError("disk full"))
        )
        with pytest.raises(sqlite3.OperationalError):
            s.bulk()
    elif fail == "catch":
        monkeypatch.setattr(s.db, "save_pokemon", lambda *args: False)
        result = s.commit("catch", s.preview())
        assert not result["success"] and "catch" in result["error"]
    else:
        with s.db._get_connection() as conn:
            conn.execute(
                "CREATE TRIGGER prevent_undo BEFORE DELETE ON metadata WHEN old.key='mobile_undo' "
                "BEGIN SELECT RAISE(ABORT, 'disk full'); END"
            )
        with pytest.raises(sqlite3.IntegrityError, match="disk full"):
            s.undo.undo(s.db, s.undo.latest(s.db)["id"])
    assert s.rows() == original
    assert s.services.achievements == achievements
    assert s.db.get_config_value("trainer.cash") == s.card.cash


def test_altered_undo_record_cannot_overwrite_progress(mobile):
    s = mobile
    assert s.bulk()["success"]
    receipt = json.loads(dict(s.rows()["metadata"])["mobile_undo"])
    receipt["before"]["config"][0][1] = ["trainer.cash", "999"]
    with s.db._get_connection() as conn:
        conn.execute(
            "UPDATE metadata SET value=? WHERE key='mobile_undo'",
            (json.dumps(receipt),),
        )
    after = s.rows()
    with pytest.raises(ValueError):
        s.undo.undo(s.db, receipt["id"])
    assert s.rows() == after


def test_silent_partial_restore_is_detected_and_rolled_back(mobile):
    s = mobile
    assert s.bulk()["success"]
    receipt = s.undo.latest(s.db)
    original = s.rows()
    with s.db._get_connection() as conn:
        conn.execute(
            "CREATE TRIGGER skip_cash BEFORE INSERT ON config WHEN new.key='trainer.cash' "
            "BEGIN SELECT RAISE(IGNORE); END"
        )
    with pytest.raises(ValueError, match="completely"):
        s.undo.undo(s.db, receipt["id"])
    assert s.rows() == original
    assert s.undo.latest(s.db) == receipt


def test_stop_only_commits_processed_reviews_and_preserves_previous_undo_if_empty(
    mobile,
):
    s = mobile
    previous = s.rows()
    first = s.sync.resolve_all(
        s.db,
        s.settings,
        None,
        s.card,
        s.main,
        day_cutoff=1,
        progress_callback=lambda info: info["processed"] < 1,
    )
    assert first["reviews_processed"] == 1
    assert s.db.get_pending_mobile_count() == 2
    receipt = s.undo.latest(s.db)
    after = s.rows()
    second = s.sync.resolve_all(
        s.db,
        s.settings,
        None,
        s.card,
        s.main,
        day_cutoff=1,
        progress_callback=lambda info: False,
    )
    assert second["reviews_processed"] == 0
    assert s.rows() == after
    assert s.undo.undo(s.db, receipt["id"]) == 1
    assert s.rows() == previous


@pytest.mark.parametrize("paired", ["normal", "dev"])
def test_normal_and_developer_mirror_cannot_bypass_pairing(mobile, paired):
    s = mobile
    with closing(type(s.db)(db_path=s.db.db_path.with_name("ankimonDEV.db"))) as dev:
        _queue(dev, 2)
        path = s.game.pairing_path(s.db.db_path if paired == "normal" else dev.db_path)
        path.parent.mkdir()
        path.write_text("{}")
        s.db.sync_resolutions_to_other_db([500], 1000)
        dev.sync_resolutions_to_other_db([501], 1001)
        assert s.db.get_pending_mobile_count() == 3
        assert dev.get_pending_mobile_count() == 2


def test_two_computers_can_see_the_same_reviews_without_a_fork(peers):
    from Ankimon.pyobj.database_manager import AnkimonDB
    from Ankimon.functions import mobile_sync, mobile_undo

    a, b = peers
    view = b.inspect()
    b.choose(view, view.heads[0].id)
    boot(b)
    for peer in (a, b):
        with closing(AnkimonDB(db_path=peer.target)) as db:
            _queue(db, 2)
            # Discovery time and local IDs are incidental.
            with db._get_connection() as conn:
                conn.execute(
                    "UPDATE pending_mobile_battles SET queued_at=?",
                    (50 if peer is a else 60,),
                )
        assert not peer.inspect().changed
        assert not peer.publish()
    with closing(AnkimonDB(db_path=b.target)) as db:
        assert mobile_sync.dismiss_mobile_reviews(db) == 2
    assert b.publish()
    assert a.receive_at_startup()
    with closing(AnkimonDB(db_path=a.target)) as db:
        assert db.get_pending_mobile_count() == 0
        mobile_undo.undo(db, mobile_undo.latest(db)["id"])
        assert db.get_pending_mobile_count() == 2
    assert a.publish()
    assert b.receive_at_startup()
    assert not b.publish()
    with closing(sqlite3.connect(b.target)) as conn:
        assert conn.execute(
            "SELECT revlog_id, resolved FROM pending_mobile_battles ORDER BY 1"
        ).fetchall() == [(500, 0), (501, 0)]


@pytest.mark.parametrize("automatic", [False, True])
def test_incoming_game_keeps_only_new_local_answers_and_survives_colliding_queue_ids(
    peers, automatic
):
    from Ankimon.pyobj.database_manager import AnkimonDB
    from Ankimon.functions import mobile_sync, mobile_undo

    a, b = peers
    b.choose(b.inspect(), b.inspect().heads[0].id)
    boot(b)
    # A sees one answer paid on B, a desktop turn made by B and a phone
    # review that hasn't reached B yet. B has an extra earlier phone review.
    with closing(AnkimonDB(db_path=a.target)) as db:
        _queue(db, 3, first=501)
    assert not a.inspect().changed
    with closing(AnkimonDB(db_path=b.target)) as db:
        _queue(db, 2, first=500)
        db.record_desktop_processed_review(502)
        assert mobile_sync.dismiss_mobile_reviews(db) == 2
    assert b.publish()
    if automatic:
        assert a.receive_at_startup()
    else:
        view = a.inspect()
        a.choose(view, view.heads[0].id)
        boot(a)
    assert not a.inspect().changed
    assert not a.publish()
    with closing(AnkimonDB(db_path=a.target)) as db:
        assert [r["revlog_id"] for r in db.get_next_pending_mobile_batch(10)] == [503]
        assert mobile_undo.undo(db, mobile_undo.latest(db)["id"]) == 2
        assert [r["revlog_id"] for r in db.get_next_pending_mobile_batch(10)] == [
            500,
            501,
            503,
        ]
        assert 502 in db.get_desktop_processed_revlog_ids()


def test_unprovable_local_answer_below_incoming_boundary_needs_a_choice(peers):
    from Ankimon.pyobj.database_manager import AnkimonDB

    a, b = peers
    b.choose(b.inspect(), b.inspect().heads[0].id)
    boot(b)
    with closing(AnkimonDB(db_path=a.target)) as db:
        _queue(db, 2, first=500)
    with closing(AnkimonDB(db_path=b.target)) as db:
        db.set_mobile_watermark(500)
        db.set_config_value("trainer.cash", 300)
    assert b.publish()
    view = a.inspect()
    assert view.overlap == 1
    assert not view.can_receive
    assert not a.receive_at_startup()
    assert a.inspect() == view
    a.choose(view, view.heads[0].id)
    boot(a)
    with closing(AnkimonDB(db_path=a.target)) as db:
        assert [r["revlog_id"] for r in db.get_next_pending_mobile_batch(10)] == [501]


def test_paid_queue_can_settle_without_causing_a_fork(peers):
    from Ankimon.pyobj.database_manager import AnkimonDB
    from Ankimon.functions import mobile_sync, mobile_undo

    a, b = peers
    with closing(AnkimonDB(db_path=a.target)) as db:
        _queue(db, 2, first=500 + 7 * 86_400_000)
        mobile_sync.dismiss_mobile_reviews(db)
    assert a.publish()
    b.choose(b.inspect(), b.inspect().heads[0].id)
    boot(b)
    for peer in peers:
        with closing(AnkimonDB(db_path=peer.target)) as db:
            db.set_mobile_watermark(501)
            _queue(db, 1, first=502)
        assert not peer.inspect().changed
        assert not peer.publish()
    with closing(AnkimonDB(db_path=b.target)) as db:
        assert mobile_undo.undo(db, mobile_undo.latest(db)["id"]) == 2
    assert b.publish()
    assert a.receive_at_startup()
    with closing(AnkimonDB(db_path=a.target)) as db:
        assert db.get_pending_mobile_count() == 3


@pytest.mark.parametrize("journal", ["delete", "wal"])
def test_process_exit_on_both_sides_of_reward_and_undo_commit(tmp_path, journal):
    """Lose the process without unwinding the transaction, then reopen the same save."""
    from Ankimon.pyobj.database_manager import AnkimonDB

    target = tmp_path / "ankimon.db"
    with closing(AnkimonDB(db_path=target, wal=journal == "wal")) as db:
        db.set_config_value("trainer.cash", 42)
        _queue(db, 10_000)

    worker = """
import os, sys
from pathlib import Path
from harness.bootstrap import bootstrap
root, journal, action, phase = sys.argv[1:]
bootstrap(root)
from Ankimon.functions import mobile_sync, mobile_undo
from Ankimon.pyobj.database_manager import AnkimonDB
db = AnkimonDB(db_path=Path(root) / "ankimon.db", wal=journal == "wal")
conn = db._get_connection()
assert conn.execute("PRAGMA journal_mode").fetchone()[0] == journal
conn.execute("PRAGMA cache_size=12")
commit = conn._commit
def stop():
    if phase == "after":
        commit()
    os._exit(87)
conn._commit = stop
if action == "undo":
    mobile_undo.undo(db, mobile_undo.latest(db)["id"])
else:
    with mobile_sync.mobile_sync_guard(), mobile_sync._mobile_transaction(db, kind="bulk"):
        conn.execute("UPDATE config SET value='97' WHERE key='trainer.cash'")
        conn.execute("UPDATE pending_mobile_battles SET resolved=1, resolved_at=1876")
        assert db.add_mobile_history_entry(dict(timestamp=1876, outcome="defeated"))
"""
    pending = (10_000, 42, 0, 0)
    claimed = (0, 97, 1, 1)
    for action, phase, expected in (
        ("claim", "before", pending),
        ("claim", "after", claimed),
        ("undo", "before", claimed),
        ("undo", "after", pending),
    ):
        proc = subprocess.run(
            [sys.executable, "-c", worker, str(tmp_path), journal, action, phase],
            cwd=Path(__file__).resolve().parents[1],
            timeout=30,
        )
        assert proc.returncode == 87
        with closing(AnkimonDB(db_path=target, wal=journal == "wal")) as db:
            assert db.execute("PRAGMA quick_check").fetchone()[0] == "ok"
            actual = (
                db.get_pending_mobile_count(),
                db.get_config_value("trainer.cash"),
                len(db.get_mobile_history()),
                db.execute(
                    "SELECT COUNT(*) FROM metadata WHERE key='mobile_undo'"
                ).fetchone()[0],
            )
            assert actual == expected, (action, phase)


def test_save_sync_round_trips_pending_mobile_encounter_and_clears_stale_local(
    peers, monkeypatch
):
    from Ankimon import save_sync
    from Ankimon.functions import mobile_sync
    from Ankimon.pyobj.database_manager import AnkimonDB

    a, b = peers
    monkeypatch.setattr(
        mobile_sync,
        "_generate_encounter",
        lambda *args, **kwargs: {
            "name": "pikachu",
            "id": 25,
            "level": 12,
            "ability": "Static",
            "type": ["Electric"],
            "base_stats": {
                "hp": 35,
                "atk": 55,
                "def": 40,
                "spa": 50,
                "spd": 50,
                "spe": 90,
            },
            "attacks": ["thunder-shock"],
            "base_experience": 112,
            "growth_rate": "medium-fast",
            "ev": {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
            "iv": {"hp": 15, "atk": 15, "def": 15, "spa": 15, "spd": 15, "spe": 15},
            "gender": "M",
            "nature": "jolly",
            "battle_status": "Fighting",
            "tier": "Normal",
            "ev_yield": {"spe": 2},
            "shiny": False,
        },
    )
    bridge = importlib.import_module("Ankimon.poke_engine_hooks")

    def simulate(companion, enemy, user_move, enemy_move, reset, state, grade, **_):
        return {"user_move": user_move}, None, 0, 1, 1, []

    monkeypatch.setattr(bridge, "simulate_battle_with_poke_engine", simulate)

    with closing(AnkimonDB(db_path=a.target)) as db_a:
        _queue(db_a, 2, first=500)
        from Ankimon.pyobj.pokemon_obj import PokemonObject

        main_obj = PokemonObject(
            type=["Normal"],
            name="eevee",
            id=133,
            shiny=False,
            level=5,
            ability="Run Away",
            gender="N",
            growth_rate="medium-fast",
            captured_date=None,
            tier="Normal",
            individual_id="abc",
        )
        db_a.save_main_pokemon(main_obj.to_dict())
        preview = mobile_sync.resolve_next(
            "",
            db_a,
            _Settings({"battle.cards_per_round": 1}),
            None,
            SimpleNamespace(level=1, xp=0, total_xp=0, cash=200),
            main_obj,
            day_cutoff=1,
        )
        assert preview["result"]["unfinished"] is True
        saved_on_a = db_a.get_user_data(mobile_sync.PENDING_MOBILE_ENCOUNTER_KEY)
        assert saved_on_a is not None

    with closing(AnkimonDB(db_path=b.target)) as db_b:
        db_b.set_user_data(
            mobile_sync.PENDING_MOBILE_ENCOUNTER_KEY,
            {"id": 999, "name": "stale-local", "first_review_id": 500},
        )

    assert a.publish()
    view = b.inspect()
    b.choose(view, view.heads[0].id)
    boot(b)
    assert save_sync._local(a.target)[0] == save_sync._local(b.target)[0]
    with closing(AnkimonDB(db_path=b.target)) as db_b:
        assert (
            db_b.get_user_data(mobile_sync.PENDING_MOBILE_ENCOUNTER_KEY) == saved_on_a
        )

    with closing(AnkimonDB(db_path=a.target)) as db_a:
        assert mobile_sync.dismiss_mobile_reviews(db_a) == 2
        assert db_a.get_user_data(mobile_sync.PENDING_MOBILE_ENCOUNTER_KEY) is None

    assert a.publish()
    assert b.receive_at_startup()
    with closing(AnkimonDB(db_path=b.target)) as db_b:
        assert db_b.get_user_data(mobile_sync.PENDING_MOBILE_ENCOUNTER_KEY) is None


def test_undo_restores_pending_mobile_encounter_on_resolve_and_dismiss(
    mobile, monkeypatch
):
    s = mobile
    with s.db._get_connection() as conn:
        conn.execute("DELETE FROM pending_mobile_battles")
    _bash_turns(monkeypatch, s, lambda turn: True, win_on=4)
    wild = s.sync._generate_encounter()
    monkeypatch.setattr(
        s.sync, "_generate_encounter", lambda *args, **kwargs: {**wild, "level": 42}
    )

    _queue(s.db, 2, first=600)
    assert s.preview()["unfinished"]
    saved_snapshot = s.db.get_user_data(s.sync.PENDING_MOBILE_ENCOUNTER_KEY)
    assert saved_snapshot is not None and saved_snapshot["level"] == 42

    # 1. Dismiss clears pending_mobile_encounter; Undo restores it.
    before_dismiss = s.rows()
    assert s.sync.dismiss_mobile_reviews(s.db) == 2
    assert s.db.get_user_data(s.sync.PENDING_MOBILE_ENCOUNTER_KEY) is None
    s.undo.undo(s.db, s.undo.latest(s.db)["id"])
    assert s.rows() == before_dismiss
    assert s.db.get_user_data(s.sync.PENDING_MOBILE_ENCOUNTER_KEY) == saved_snapshot

    # 2. Resolve All clears pending_mobile_encounter; Undo restores it even after team edits.
    _queue(s.db, 2, first=602)
    before_bulk = s.rows()
    result = s.bulk()
    assert result["success"] and result["resolved"] == 1
    assert s.db.get_user_data(s.sync.PENDING_MOBILE_ENCOUNTER_KEY) is None
    s.undo.undo(s.db, s.undo.latest(s.db)["id"])
    assert s.rows() == before_bulk
    assert s.db.get_user_data(s.sync.PENDING_MOBILE_ENCOUNTER_KEY) == saved_snapshot

    # Replaying after Undo still uses the locked encounter without re-rolling.
    monkeypatch.setattr(
        s.sync,
        "_generate_encounter",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("re-rolled")),
    )
    reopened = s.preview()
    assert not reopened["unfinished"]
    assert reopened["enemy_pokemon"].level == 42


def test_previewing_next_unfinished_battle_does_not_block_undo(mobile, monkeypatch):
    s = mobile
    with s.db._get_connection() as conn:
        conn.execute("DELETE FROM pending_mobile_battles")
    _bash_turns(monkeypatch, s, lambda turn: True, win_on=4)
    wild = s.sync._generate_encounter()
    levels = iter([42, 77])
    monkeypatch.setattr(
        s.sync,
        "_generate_encounter",
        lambda *args, **kwargs: {**wild, "level": next(levels)},
    )

    _queue(s.db, 2, first=600)
    assert s.preview()["unfinished"]
    saved_a = s.db.get_user_data(s.sync.PENDING_MOBILE_ENCOUNTER_KEY)
    assert saved_a is not None and saved_a["level"] == 42

    _queue(s.db, 3, first=602)
    battle_a = s.preview()
    assert not battle_a["unfinished"]
    before_commit = s.rows()
    assert s.commit("defeat", battle_a)["success"]
    assert s.db.get_user_data(s.sync.PENDING_MOBILE_ENCOUNTER_KEY) is None

    # Previewing the remaining review as an unfinished battle B writes a new
    # snapshot without awarding anything; A's rewards must remain undoable.
    assert s.preview()["unfinished"]
    saved_b = s.db.get_user_data(s.sync.PENDING_MOBILE_ENCOUNTER_KEY)
    assert saved_b is not None and saved_b["level"] == 77

    assert s.undo.undo(s.db, s.undo.latest(s.db)["id"]) == 4
    assert s.rows() == before_commit
    assert s.db.get_user_data(s.sync.PENDING_MOBILE_ENCOUNTER_KEY) == saved_a


def test_pending_encounter_restores_turn_one_rng_state_across_replay_and_bulk(
    mobile, monkeypatch
):
    s = mobile
    s.sync.dismiss_mobile_reviews(s.db)
    s.main.attacks = ["tackle", "scratch", "bite", "quickattack"]
    s.db.save_main_pokemon(s.main.to_dict())

    wild = {
        **s.sync._generate_encounter(),
        "level": 18,
        "attacks": ["growl", "leer", "tailwhip", "sandattack"],
    }

    def generate(*args, **kwargs):
        # Consume random draws as real encounter generation does.
        for _ in range(17):
            random.random()
        return dict(wild)

    monkeypatch.setattr(s.sync, "_generate_encounter", generate)

    bridge = importlib.import_module("Ankimon.poke_engine_hooks")
    recorded = []

    def simulate(companion, enemy, user_move, enemy_move, reset, state, grade, **_):
        turn = (state or 0) + 1
        roll = random.random()
        recorded.append((turn, user_move, enemy_move, roll))
        if turn >= 4:
            enemy.hp = 0
        else:
            enemy.hp = max(1, enemy.max_hp - turn * 3)
        return {"user_move": user_move, "user_move_landed": True}, turn, 0, 1, 0, []

    monkeypatch.setattr(bridge, "simulate_battle_with_poke_engine", simulate)

    _queue(s.db, 2, first=700)
    first_shown = s.sync.resolve_next(
        "", s.db, s.settings, None, s.card, s.main, day_cutoff=1
    )
    assert first_shown["result"]["unfinished"] is True
    first_prefix_turns = list(first_shown["result"]["turns"])
    first_prefix_rng = list(recorded)
    assert len(first_prefix_rng) == 2
    saved = s.db.get_user_data(s.sync.PENDING_MOBILE_ENCOUNTER_KEY)
    assert saved is not None and "rng_state" in saved

    _queue(s.db, 2, first=702)
    recorded.clear()
    second_shown = s.sync.resolve_next(
        "", s.db, s.settings, None, s.card, s.main, day_cutoff=1
    )
    assert second_shown["result"]["unfinished"] is False
    assert second_shown["result"]["turns"][:2] == first_prefix_turns
    assert recorded[:2] == first_prefix_rng

    recorded.clear()
    bulk_result = s.bulk()
    assert bulk_result["success"] and bulk_result["resolved"] == 1
    assert recorded[:2] == first_prefix_rng


def test_blocked_commit_on_standalone_pending_encounter_rolls_back(mobile):
    """A SQLITE_BUSY failure at COMMIT must roll back so later writes are not blocked."""
    from Ankimon.pyobj.pokemon_obj import PokemonObject

    s = mobile
    s.db._get_connection()._conn.execute("PRAGMA busy_timeout=50")
    enemy = PokemonObject(
        type=["Normal"],
        name="eevee",
        id=133,
        shiny=False,
        level=5,
        ability="Run Away",
        gender="N",
        growth_rate="medium-fast",
        captured_date=None,
        tier="Normal",
        individual_id="wild-busy-1",
    )
    with closing(type(s.db)(db_path=s.db.db_path)) as other:
        other_conn = other._get_connection()
        other_conn._conn.execute("PRAGMA busy_timeout=50")
        # Hold a rollback-journal SHARED lock so COMMIT fails with SQLITE_BUSY
        # after the INSERT succeeds with a RESERVED lock.
        other_conn._conn.execute("BEGIN")
        other_conn._conn.execute("SELECT 1 FROM user_data").fetchone()
        try:
            assert (
                s.sync._save_pending_encounter(s.db, enemy, first_review_id=700)
                is False
            )
            assert not s.db._get_connection()._conn.in_transaction
        finally:
            other_conn._conn.rollback()

        assert other.set_config_value("trainer.cash", 77)
    assert s.db.get_config_value("trainer.cash") == 77


@pytest.mark.parametrize("spread", ["ev", "iv"])
def test_load_pending_encounter_rejects_partial_ev_or_iv(mobile, spread):
    """A saved snapshot missing any of the 6 stats must be ignored instead of crashing replay."""
    from Ankimon.pyobj.pokemon_obj import PokemonObject

    s = mobile
    enemy = PokemonObject(
        type=["Normal"],
        name="eevee",
        id=133,
        shiny=False,
        level=5,
        ability="Run Away",
        gender="N",
        growth_rate="medium-fast",
        captured_date=None,
        tier="Normal",
        individual_id="wild-partial-spread",
    )
    assert s.sync._save_pending_encounter(s.db, enemy, first_review_id=700) is True
    saved = s.db.get_user_data(s.sync.PENDING_MOBILE_ENCOUNTER_KEY)
    assert saved is not None
    assert s.sync._load_pending_encounter(s.db, first_review_id=700) is not None

    corrupted = dict(saved)
    corrupted[spread] = {"hp": 0}
    s.db.set_user_data(s.sync.PENDING_MOBILE_ENCOUNTER_KEY, corrupted)
    assert s.sync._load_pending_encounter(s.db, first_review_id=700) is None
