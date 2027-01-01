"""Mobile level-up decisions belong to the save that earned them (#804)."""

import importlib
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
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


MOVES = ["thundershock", "growl", "tailwhip", "quickattack"]


@pytest.fixture
def mobile(friendship_companion, monkeypatch):
    s = friendship_companion
    _stub_mobile_host()
    s.main = s.create(active=True)
    s.moves = importlib.import_module("Ankimon.functions.mobile_moves")
    s.main.attacks = MOVES.copy()
    functions = importlib.import_module("Ankimon.functions.pokemon_functions")
    s.main.xp = int(functions.find_experience_for_level("medium-fast", 50, False))
    monkeypatch.setattr(
        functions, "get_levelup_move_for_pokemon", lambda *_: ["thunder", "agility"]
    )
    s.db.save_main_pokemon(s.main.to_dict())
    s.db.save_team([{"individual_id": s.main.individual_id}])
    s.choose = Mock(return_value=["thundershock", "tailwhip", "quickattack", "thunder"])
    monkeypatch.setattr(s.services.ui, "choose_moveset", s.choose)
    s.told = []
    trainer = importlib.import_module("Ankimon.functions.trainer_functions")
    monkeypatch.setattr(trainer, "show_message", lambda text, *_: s.told.append(text))
    s.idle = []

    def record_idle(callback, *a, **kw):
        # A profile open also schedules the Item Wishlist's once-a-day shop
        # check; those callbacks are not the mobile moves' business.
        if getattr(callback, "__module__", "").endswith("item_wishlist"):
            return
        s.idle.append(callback)

    scheduler = importlib.import_module("Ankimon.background_ops")
    monkeypatch.setattr(scheduler, "call_when_anki_idle", record_idle)
    return s


@pytest.mark.parametrize("bulk", [False, True], ids=["replay", "resolve-all"])
@pytest.mark.parametrize("auto", [False, True], ids=["manual", "auto"])
@pytest.mark.parametrize("locked", [[], ["tailwhip"], MOVES], ids=len)
def test_mobile_move_choice_and_undo(mobile, monkeypatch, bulk, auto, locked):
    s = mobile
    if locked:
        _lock(s, locked)
    before = s.db.get_main_pokemon()
    _queue(s.db, 1)
    _encounter(monkeypatch, s, s.main)
    _bash_turns(monkeypatch, s, lambda turn: True, win_on=1)
    settings = s.services.settings
    settings.set("battle.automatic_battle", 2)
    settings.set("battle.cards_per_round", 1)
    settings.set("battle.auto_move_replacement", auto)
    pending = _preview(s, s.main.individual_id, s.main, settings)
    assert not s.idle
    if bulk:
        # The mobile screen runs Resolve All on a worker. Only the GUI
        # callback can refresh the active Pokémon or schedule a dialog.
        callbacks = []
        monkeypatch.setattr(s.services.ui, "run_on_main", callbacks.append)
        with ThreadPoolExecutor(1) as pool:
            result = pool.submit(
                s.sync.resolve_all, s.db, settings, None, None, s.main, day_cutoff=1
            ).result(timeout=5)
        assert not s.idle
        assert s.db.get_main_pokemon()["level"] == 51
        assert s.main.level == 50
        (publish,) = callbacks
        publish()
    else:
        result = s.sync.commit_replay_outcome(
            "defeat", pending, s.db, settings, None, s.main
        )
    assert result["success"], result
    assert s.db.get_pending_mobile_count() == 0
    assert s.db.get_main_pokemon()["level"] == s.main.level == 51
    s.choose.assert_not_called()
    if auto:
        assert not s.idle
        # Four locks leave nothing to choose, so the offers count as declined.
        forgotten = {0: "tailwhip", 1: "growl"}.get(len(locked))
        expected = ["thunder" if move == forgotten else move for move in MOVES]
        name = "Growl" if locked else "Tail Whip"
        assert s.told == (
            [f"Your Pikachu forgot {name} and learned Thunder!"] if forgotten else []
        )
    else:
        assert not s.told
        assert s.main.attacks == MOVES
        (show,) = s.idle
        show()
        s.choose.assert_called_once_with("Pikachu", MOVES, ["thunder", "agility"])
        expected = ["thundershock", "thunder", "tailwhip", "quickattack"]
    saved = s.db.get_main_pokemon()
    assert saved["attacks"] == s.main.attacks == expected
    assert not s.db.get_pending_mobile_moves()
    if auto and expected != MOVES:
        assert saved["last_auto_moves"] == {"before": MOVES, "after": expected}
    else:
        assert "last_auto_moves" not in saved
    # A lock ends only with a move that the player gave up.
    assert saved.get("locked_moves", []) == sorted(set(locked) & set(expected))

    undo = importlib.import_module("Ankimon.functions.mobile_undo")
    assert undo.undo(s.db, undo.latest(s.db)["id"]) == 1
    assert s.db.get_main_pokemon() == before
    assert s.main.attacks == MOVES and s.main.level == 50
    assert not s.db.get_pending_mobile_moves()
    assert s.db.get_pending_mobile_count() == 1


def _lock(s, moves):
    with s.db.pokemon_reward_transaction(s.main.individual_id) as saved:
        saved["locked_moves"] = sorted(moves)


def _take_back(saved):
    from Ankimon.functions.move_locks import take_back

    assert take_back(saved)
    return saved


def _reward(s):
    """Commit the reward but simulate losing the GUI callback at shutdown."""
    with s.sync.mobile_sync_guard(), s.sync._mobile_transaction(s.db):
        s.sync._attribute_xp_and_evs_to_companion(
            s.main.individual_id, 5, {}, s.services.settings, db=s.db, after_commit=[]
        )


def _offer(s):
    s.moves.offer_mobile_moves(s.db, s.db.identity_token())


def test_reopen_recovers_moves_without_new_reviews_and_decline_is_final(
    mobile, monkeypatch
):
    from test_profile_hooks import _exec_profile_hooks, _fresh_gui_hooks

    s = mobile
    _reward(s)
    assert s.db.close()
    s.db = s.services.db = type(s.db)(s.services.logger, db_path=s.db.db_path)
    try:
        s.choose.return_value = None
        # Run the actual profile hook with an empty Anki review log.
        with monkeypatch.context() as host:
            profile = _exec_profile_hooks(host, _fresh_gui_hooks())
            profile.mw.col = SimpleNamespace(db=SimpleNamespace(scalar=lambda *_: 0))
            profile.mw.taskman = SimpleNamespace(run_in_background=lambda *_: None)
            profile.settings_obj = _Settings({"mobile.enabled": False})
            profile._on_profile_did_open(False)()
        (show,) = s.idle
        s.choose.assert_not_called()
        show()
        _offer(s)
        assert s.choose.call_count == 1
        assert not s.db.get_pending_mobile_moves()
        assert s.db.get_main_pokemon()["attacks"] == MOVES
    finally:
        s.db.close()


def test_no_offer_escapes_a_failed_mobile_transaction(mobile):
    s = mobile
    with pytest.raises(RuntimeError, match="rollback"):
        with s.sync._mobile_transaction(s.db):
            s.sync._attribute_xp_and_evs_to_companion(
                s.main.individual_id,
                5,
                {},
                s.services.settings,
                db=s.db,
                after_commit=[],
            )
            assert len(s.db.get_pending_mobile_moves()) == 2
            raise RuntimeError("rollback")
    assert not s.db.get_pending_mobile_moves()
    assert s.db.get_main_pokemon()["level"] == 50
    s.choose.assert_not_called()


def test_mobile_reward_fills_vacant_slots_without_prompting(mobile):
    s = mobile
    with s.db.pokemon_reward_transaction(s.main.individual_id) as saved:
        saved["attacks"] = MOVES[:2]
    _reward(s)
    assert s.db.get_main_pokemon()["attacks"] == [*MOVES[:2], "thunder", "agility"]
    assert "last_auto_moves" not in s.db.get_main_pokemon()  # The setting is off.
    assert not s.db.get_pending_mobile_moves()
    s.choose.assert_not_called()


def test_auto_move_replacement_fills_a_vacant_slot_without_queuing_a_weaker_move(
    mobile,
):
    s = mobile
    s.services.settings.set("battle.auto_move_replacement", True)
    with s.db.pokemon_reward_transaction(s.main.individual_id) as saved:
        saved["attacks"] = MOVES[:3]
    _reward(s)

    saved = s.db.get_main_pokemon()
    assert saved["level"] == 51
    assert saved["attacks"] == [*MOVES[:3], "thunder"]
    assert not s.db.get_pending_mobile_moves()
    s.choose.assert_not_called()


def test_a_pokemon_rewarded_twice_in_a_batch_is_announced_once(mobile, monkeypatch):
    s = mobile
    s.services.settings.set("battle.auto_move_replacement", True)
    functions = importlib.import_module("Ankimon.functions.pokemon_functions")
    offers = {51: ["spark"], 52: ["thunderbolt", "irontail", "surf", "playrough"]}
    monkeypatch.setattr(
        functions, "get_levelup_move_for_pokemon", lambda _, level: offers.get(level)
    )
    need = int(functions.find_experience_for_level("medium-fast", 51, False))
    after_commit = []
    with s.sync.mobile_sync_guard(), s.sync._mobile_transaction(s.db):
        for xp in (5, need):  # Its own battle, then XP Share.
            s.sync._attribute_xp_and_evs_to_companion(
                s.main.individual_id,
                xp,
                {},
                s.services.settings,
                db=s.db,
                after_commit=after_commit,
            )
    s.sync._run_after_commit(after_commit)
    saved = s.db.get_main_pokemon()
    assert saved["level"] == 52 and "spark" not in saved["attacks"]
    (message,) = s.told
    assert "Spark" not in message and "Thunderbolt" in message
    # Take back is about the whole batch too.
    assert saved["last_auto_moves"] == {"before": MOVES, "after": saved["attacks"]}
    assert _take_back(saved)["attacks"] == MOVES
    assert s.db._get_connection()._moves_before_rewards is None


@pytest.mark.parametrize("auto", [False, True])
def test_offers_wait_for_an_unreadable_moveset(mobile, auto):
    s = mobile
    s.services.settings.set("battle.auto_move_replacement", auto)
    with s.db.pokemon_reward_transaction(s.main.individual_id) as saved:
        saved["attacks"] = "[unreadable"
    _reward(s)
    saved = s.db.get_main_pokemon()
    assert (saved["level"], saved["attacks"]) == (51, "[unreadable")
    assert [row["move"] for row in s.db.get_pending_mobile_moves()] == [
        "thunder",
        "agility",
    ]
    _offer(s)
    assert len(s.db.get_pending_mobile_moves()) == 2
    s.choose.assert_not_called()


@pytest.mark.parametrize(
    "moves", [MOVES, [*MOVES, "tackle"]], ids=["scoring-fails", "five-moves"]
)
def test_an_offer_waits_if_no_automatic_choice_can_be_made(mobile, monkeypatch, moves):
    s = mobile
    _reward(s)
    with s.db.pokemon_reward_transaction(s.main.individual_id) as saved:
        saved["attacks"] = moves
    trainer = importlib.import_module("Ankimon.functions.trainer_functions")
    monkeypatch.setattr(trainer, "best_moves", Mock(side_effect=ValueError))
    s.services.settings.set("battle.auto_move_replacement", True)
    _offer(s)
    assert len(s.db.get_pending_mobile_moves()) == 2
    assert s.db.get_main_pokemon()["attacks"] == moves
    assert not s.told


def test_auto_move_replacement_settles_already_queued_choices(mobile):
    s = mobile
    events = importlib.import_module("Ankimon.events").events
    _reward(s)
    assert len(s.db.get_pending_mobile_moves()) == 2
    s.services.settings.set("battle.auto_move_replacement", True)
    events.enable()
    events.drain()
    _offer(s)
    (changed,) = [e for e in events.drain() if e["type"] == "moves_changed"]
    assert changed["attacks"] == ["thundershock", "growl", "thunder", "quickattack"]
    assert s.told == ["Your Pikachu forgot Tail Whip and learned Thunder!"]
    assert not s.db.get_pending_mobile_moves()
    s.services.settings.set("battle.auto_move_replacement", False)
    _offer(s)
    s.choose.assert_not_called()
    assert (
        s.db.get_main_pokemon()["attacks"]
        == s.main.attacks
        == ["thundershock", "growl", "thunder", "quickattack"]
    )


@pytest.mark.parametrize("locked", [["tailwhip"], MOVES], ids=len)
def test_a_waiting_offer_cannot_replace_a_locked_move(mobile, locked):
    s = mobile
    _reward(s)
    _lock(s, locked)
    s.services.settings.set("battle.auto_move_replacement", True)
    _offer(s)
    s.choose.assert_not_called()
    assert not s.db.get_pending_mobile_moves()
    saved = s.db.get_main_pokemon()
    assert saved["locked_moves"] == sorted(locked)
    if locked == MOVES:
        assert saved["attacks"] == s.main.attacks == MOVES
        assert "last_auto_moves" not in saved and not s.told
        return
    expected = ["thundershock", "thunder", "tailwhip", "quickattack"]
    assert saved["attacks"] == s.main.attacks == expected
    assert saved["last_auto_moves"] == {"before": MOVES, "after": expected}
    returned = _take_back(saved)
    assert returned["attacks"] == MOVES
    assert returned["locked_moves"] == ["growl", "tailwhip"]


@pytest.mark.parametrize("auto", [False, True])
def test_turning_the_setting_on_settles_waiting_offers(mobile, monkeypatch, auto):
    s = mobile
    _reward(s)
    settings_type = importlib.import_module("Ankimon.pyobj.settings").Settings
    settings = settings_type()
    monkeypatch.setattr(s.services, "settings", settings)
    s.idle.clear()
    settings.save_config({**settings.config, "battle.auto_move_replacement": auto})
    # Saving with the setting off must not open a dialog.
    assert len(s.idle) == auto
    for show in s.idle:
        show()
    s.choose.assert_not_called()
    assert len(s.db.get_pending_mobile_moves()) == (0 if auto else 2)
    assert ("thunder" in s.db.get_main_pokemon()["attacks"]) == auto


def test_recovery_preserves_unreadable_moves_and_recognizes_legacy_names(mobile):
    s = mobile
    _reward(s)
    with s.db.pokemon_reward_transaction(s.main.individual_id) as saved:
        saved["attacks"] = "unreadable"
    _offer(s)
    assert s.db.get_main_pokemon()["attacks"] == "unreadable"
    assert len(s.db.get_pending_mobile_moves()) == 2
    with s.db.pokemon_reward_transaction(s.main.individual_id) as saved:
        saved["attacks"] = json.dumps(["Quick Attack", "quickattack", "Thunder"])
        s.db.queue_mobile_moves(saved, ["Agility"])
    _offer(s)
    assert s.db.get_main_pokemon()["attacks"] == ["Quick Attack", "Thunder", "agility"]
    assert not s.db.get_pending_mobile_moves()
    s.choose.assert_not_called()


def test_mobile_choice_preserves_concurrent_reward_and_only_consumes_shown_moves(
    mobile,
):
    s = mobile
    _reward(s)

    def edit():
        other = type(s.db)(s.services.logger, db_path=s.db.db_path)
        try:
            with other.pokemon_reward_transaction(s.main.individual_id) as saved:
                saved.update(xp=42, friendship=500, current_hp=2, nickname="Sparky")
                other.queue_mobile_moves(saved, ["thunder", "spark"])
        finally:
            other.close()

    def choose(*_):
        _offer(s)  # A nested event loop must not present a second copy.
        with ThreadPoolExecutor(1) as pool:
            pool.submit(edit).result(timeout=5)
        s.main.hp = s.main.current_hp = 2
        return s.choose.return_value

    s.choose.side_effect = choose
    _offer(s)
    saved = s.db.get_main_pokemon()
    assert s.choose.call_count == 1
    assert saved["attacks"] == s.main.attacks == ["thundershock", "thunder", *MOVES[2:]]
    assert (saved["xp"], saved["friendship"], saved["nickname"]) == (42, 500, "Sparky")
    assert saved["current_hp"] == s.main.hp == 2
    assert [r["move"] for r in s.db.get_pending_mobile_moves()] == ["spark"]


@pytest.mark.parametrize("change", ["released", "evolved", "space", "known", "edited"])
def test_recheck_recipient_and_moves_after_dialog(mobile, change):
    s = mobile
    _reward(s)
    edited = ["surf", *MOVES[1:]]

    def choose(_name, attacks, new):
        if s.choose.call_count == 2:
            return ["surf", "agility", *MOVES[2:]]
        if change == "released":
            s.db.delete_pokemon(s.main.individual_id)
        else:
            with s.db.pokemon_reward_transaction(s.main.individual_id) as saved:
                if change == "evolved":
                    saved.update(id=26, name="raichu")
                elif change == "space":
                    saved["attacks"] = json.dumps(MOVES[:2])
                elif change == "known":
                    saved["attacks"] = ["Thunder", "agility", *MOVES[2:]]
                else:
                    saved["attacks"] = edited
        return s.choose.return_value

    s.choose.side_effect = choose
    _offer(s)
    assert not s.db.get_pending_mobile_moves()
    assert s.choose.call_count == (2 if change == "edited" else 1)
    saved = s.db.get_main_pokemon()
    if change == "released":
        assert saved is None
    elif change == "evolved":
        assert saved["name"] == "raichu" and saved["attacks"] == MOVES
    elif change == "space":
        assert saved["attacks"] == [*MOVES[:2], "thunder", "agility"]
    elif change == "known":
        assert saved["attacks"] == ["Thunder", "agility", *MOVES[2:]]
    else:
        s.choose.assert_called_with("Pikachu", edited, ["thunder", "agility"])
        assert saved["attacks"] == ["surf", "agility", *MOVES[2:]]


def test_failed_settlement_rolls_back_moves_and_retries_without_repaying_xp(mobile):
    s = mobile
    _reward(s)
    before = s.db.get_main_pokemon()
    s.db.execute("""
        CREATE TRIGGER fail_settle BEFORE DELETE ON pending_mobile_moves
        BEGIN SELECT RAISE(ABORT, 'write failed'); END
    """).close()
    _offer(s)
    assert s.db.get_main_pokemon() == before
    assert s.main.attacks == MOVES
    assert len(s.db.get_pending_mobile_moves()) == 2
    assert not s.db._get_connection().in_transaction
    s.db.execute("DROP TRIGGER fail_settle").close()
    _offer(s)
    assert not s.db.get_pending_mobile_moves()
    assert s.db.get_main_pokemon() == dict(before, attacks=s.main.attacks)
    assert "thunder" in s.main.attacks


def test_save_switch_during_dialog_preserves_both_saves(mobile):
    s = mobile
    _reward(s)

    def change_save(*_):
        s.db.switch_database("ankimonDEV.db")
        s.db.save_main_pokemon(s.main.to_dict())
        _reward(s)
        return s.choose.return_value

    s.choose.side_effect = change_save
    _offer(s)
    assert s.db.db_path.name == "ankimonDEV.db"
    assert len(s.db.get_pending_mobile_moves()) == 2
    assert s.db.get_main_pokemon()["attacks"] == s.main.attacks == MOVES
    s.db.switch_database("ankimon.db")
    assert len(s.db.get_pending_mobile_moves()) == 2
    assert s.db.get_main_pokemon()["attacks"] == MOVES


def test_failed_queue_insert_cannot_commit_the_reward(mobile):
    s = mobile
    s.db.execute("""
        CREATE TRIGGER fail_queue BEFORE INSERT ON pending_mobile_moves
        WHEN new.move = 'agility' BEGIN SELECT RAISE(ABORT, 'queue failed'); END
    """).close()
    with pytest.raises(sqlite3.IntegrityError, match="queue failed"):
        _reward(s)
    assert not s.db.get_pending_mobile_moves()
    assert s.db.get_main_pokemon()["level"] == s.main.level == 50


def test_xp_share_offers_only_the_recipients_own_moves(mobile, monkeypatch):
    s = mobile
    other = s.create(individual_id="OTHER")
    other.nickname = "Sparky"
    other.xp = s.main.xp
    other.attacks = ["surf", *MOVES[1:]]
    s.db.save_pokemon(other.to_dict())
    _queue(s.db, 1)
    _encounter(monkeypatch, s, s.main)
    _bash_turns(monkeypatch, s, lambda turn: True, win_on=1)
    settings = _Settings({"trainer.xp_share": "OTHER", "battle.cards_per_round": 1})
    pending = _preview(s, s.main.individual_id, s.main, settings)
    s.choose.side_effect = [["surf", "agility", *MOVES[2:]], None]
    result = s.sync.commit_replay_outcome(
        "defeat", pending, s.db, settings, None, s.main
    )
    assert result["success"], result
    (show,) = s.idle
    show()
    assert [c.args[0] for c in s.choose.call_args_list] == ["Sparky", "Pikachu"]
    assert s.db.get_pokemon("OTHER")["attacks"] == ["surf", "agility", *MOVES[2:]]
    assert s.db.get_main_pokemon()["attacks"] == s.main.attacks == MOVES
    assert not s.db.get_pending_mobile_moves()


def test_worker_defers_dialog_even_without_qt(mobile, monkeypatch):
    s = mobile
    callbacks = []
    monkeypatch.setattr(s.services.ui, "run_on_main", callbacks.append)
    with ThreadPoolExecutor(1) as pool:
        pool.submit(
            s.sync._attribute_xp_and_evs_to_companion,
            s.main.individual_id,
            5,
            {},
            s.services.settings,
            db=s.db,
        ).result(timeout=5)
    assert len(s.db.get_pending_mobile_moves()) == 2
    assert s.main.level == 50
    s.choose.assert_not_called()
    (publish,) = callbacks
    publish()
    assert s.main.level == 51
    assert s.choose.call_count == 1
    assert not s.db.get_pending_mobile_moves()


def test_profile_closed_by_modal_is_not_a_decline(mobile, monkeypatch):
    from test_profile_hooks import _exec_profile_hooks, _fresh_gui_hooks

    s = mobile
    _reward(s)

    def close_profile(*_):
        with monkeypatch.context() as host:
            _exec_profile_hooks(host, _fresh_gui_hooks())._on_profile_close()
        return None

    s.choose.side_effect = close_profile
    _offer(s)
    assert s.choose.call_count == 1
    assert len(s.db.get_pending_mobile_moves()) == 2


def test_busy_save_keeps_choices_and_restores_connection_timeout(mobile):
    s = mobile
    _reward(s)
    conn = s.db._get_connection()
    timeout = conn.execute("PRAGMA busy_timeout").fetchone()[0]
    other = sqlite3.connect(s.db.db_path)
    try:
        other.execute("BEGIN IMMEDIATE")
        _offer(s)
        assert len(s.db.get_pending_mobile_moves()) == 2
        assert s.db.get_main_pokemon()["attacks"] == s.main.attacks == MOVES
        assert conn.execute("PRAGMA busy_timeout").fetchone()[0] == timeout
        assert not conn.in_transaction
    finally:
        other.close()
    _offer(s)
    assert "thunder" in s.main.attacks
    assert not s.db.get_pending_mobile_moves()


def test_locked_read_does_not_wait_for_a_paused_writer(mobile):
    s = mobile
    _reward(s)
    conn = s.db._get_connection()
    conn.execute("PRAGMA busy_timeout=500").close()
    other = sqlite3.connect(s.db.db_path)
    statements = []
    try:
        other.execute("BEGIN EXCLUSIVE")
        conn._conn.set_trace_callback(statements.append)
        _offer(s)
        s.choose.assert_not_called()
        assert conn.execute("PRAGMA busy_timeout").fetchone()[0] == 500
    finally:
        conn._conn.set_trace_callback(None)
        other.close()
    assert "PRAGMA busy_timeout=100" in statements
    assert len(s.db.get_pending_mobile_moves()) == 2


def test_unavailable_presenter_and_invalid_answer_are_not_declines(mobile, monkeypatch):
    s = mobile
    _reward(s)
    with monkeypatch.context() as unavailable:
        unavailable.setattr(s.services, "ui", None)
        _offer(s)
    s.choose.return_value = ["not-offered", *MOVES[1:]]
    _offer(s)
    assert s.choose.call_count == 1
    assert len(s.db.get_pending_mobile_moves()) == 2
    assert s.db.get_main_pokemon()["attacks"] == MOVES


def test_settling_pending_move_triggers_move_based_evolution_and_undo_invalidates(
    mobile, monkeypatch
):
    """Yanma learning Ancient Power via pending mobile moves offers Yanmega."""
    s = mobile
    functions = importlib.import_module("Ankimon.functions.pokemon_functions")
    monkeypatch.setattr(
        functions, "get_levelup_move_for_pokemon", lambda *_: ["ancientpower"]
    )
    yanma_xp = int(functions.find_experience_for_level("medium-fast", 32, False))
    with s.db.pokemon_reward_transaction(s.main.individual_id) as saved:
        saved.update(
            id=193,
            name="Yanma",
            level=32,
            xp=yanma_xp,
            growth_rate="medium-fast",
            attacks=MOVES.copy(),
        )
    s.main.id = 193
    s.main.name = "Yanma"
    s.main.level = 32
    s.main.xp = yanma_xp
    s.main.growth_rate = "medium-fast"
    s.main.attacks = MOVES.copy()

    _queue(s.db, 1)
    _encounter(monkeypatch, s, s.main)
    _bash_turns(monkeypatch, s, lambda turn: True, win_on=1)
    settings = s.services.settings
    settings.set("battle.automatic_battle", 2)
    settings.set("battle.cards_per_round", 1)
    settings.set("battle.auto_move_replacement", False)

    from test_mobile_sync import _make_serialised_evo_window

    evo_window = _make_serialised_evo_window()
    evo_window.bound = None
    evo_window.bind_mobile_offer = lambda db_obj, action: setattr(
        evo_window, "bound", (db_obj, action)
    )

    def invalidate(db_obj, action=None):
        if evo_window.bound == (db_obj, action):
            evo_window.bound = None
            evo_window.dismiss()

    evo_window.invalidate_mobile_offer = invalidate
    monkeypatch.setattr(s.services, "evo_window", evo_window)
    monkeypatch.setattr(s.services.ui, "get_evolution_window", lambda: evo_window)

    result = s.sync.run_mobile_battles(
        commit=True,
        db=s.db,
        settings_obj=settings,
        tracker=None,
        trainer_card=None,
        main_pokemon=s.main,
        day_cutoff=1,
    )
    assert result["success"] is True, result
    assert s.db.get_main_pokemon()["level"] == 33
    # Ancient Power is still pending, so Yanmega cannot be offered yet.
    assert evo_window.offered == []
    assert [r["move"] for r in s.db.get_pending_mobile_moves()] == ["ancientpower"]

    # Choose Ancient Power in the deferred move picker -> Yanmega is offered.
    s.choose.return_value = [*MOVES[:3], "ancientpower"]
    (show,) = s.idle
    show()
    assert evo_window.offered == [(s.main.individual_id, 193, 469)]
    assert evo_window.active_offer == (s.main.individual_id, 193, 469)

    # Undoing the battle (which also includes the settled move choice) closes
    # the Yanmega offer and restores Yanma to level 32 without Ancient Power.
    undo = importlib.import_module("Ankimon.functions.mobile_undo")
    assert undo.undo(s.db, undo.latest(s.db)["id"]) == 1
    assert evo_window.active_offer is None
    restored = s.db.get_main_pokemon()
    assert restored["level"] == 32
    assert restored["attacks"] == MOVES
