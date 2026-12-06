import importlib
import sqlite3
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from Ankimon.functions import condition_evolutions
from conftest import isolated_modules


@pytest.fixture
def stantler_db(tmp_path, monkeypatch):
    with isolated_modules(
        "aqt", extra=("Ankimon.resources", "Ankimon.pyobj.database_manager")
    ):
        sys.modules["aqt"] = None
        module = importlib.import_module("Ankimon.pyobj.database_manager")
        db = module.AnkimonDB(db_path=tmp_path / "stantler.db")
        monkeypatch.setattr(condition_evolutions.services, "db", db)
        for individual_id, count in (("stantler-a", 19), ("stantler-b", 4)):
            db.save_pokemon({
                "individual_id": individual_id,
                "name": "stantler",
                "id": 234,
                "evo_condition": count,
                "xp": 0,
            })
        try:
            yield db
        finally:
            db.close()


def test_move_use_count_is_saved_to_the_matching_stantler_record(stantler_db):

    assert condition_evolutions.record_stantler_move_uses(stantler_db, "stantler-a", 1) == 20
    assert stantler_db.get_pokemon("stantler-a")["evo_condition"] == 20
    assert stantler_db.get_pokemon("stantler-b")["evo_condition"] == 4


def test_legacy_null_count_starts_at_one(stantler_db):
    with stantler_db.pokemon_reward_transaction("stantler-a") as record:
        record["evo_condition"] = None
    assert condition_evolutions.record_stantler_move_uses(stantler_db, "stantler-a", 1) == 1
    assert stantler_db.get_pokemon("stantler-a")["evo_condition"] == 1


def test_move_use_keeps_overlapping_xp_reward(stantler_db):
    # Let a second connection commit XP just before the Bash writer acquires
    # its write lock. A previous, unlocked get_pokemon() snapshot loses the XP.
    reward_db = type(stantler_db)(db_path=stantler_db.db_path)
    raw = stantler_db._get_connection()._conn
    rewarded = []

    def commit_reward(statement):
        if not rewarded and statement.startswith("BEGIN"):
            with reward_db.pokemon_reward_transaction("stantler-a") as record:
                record["xp"] += 40
            rewarded.append(True)

    raw.set_trace_callback(commit_reward)
    try:
        assert condition_evolutions.record_stantler_move_uses(stantler_db, "stantler-a", 1) == 20
    finally:
        raw.set_trace_callback(None)
        reward_db.close()

    assert rewarded
    saved = stantler_db.get_pokemon("stantler-a")
    assert (saved["evo_condition"], saved["xp"]) == (20, 40)


def test_failed_move_use_rolls_back(stantler_db):
    stantler_db.execute("""
        CREATE TRIGGER fail_move_use BEFORE UPDATE ON captured_pokemon
        BEGIN SELECT RAISE(ABORT, 'cannot save move use'); END
    """).close()
    with pytest.raises(sqlite3.IntegrityError, match="cannot save move use"):
        condition_evolutions.record_stantler_move_uses(stantler_db, "stantler-a", 1)
    assert stantler_db.get_pokemon("stantler-a")["evo_condition"] == 19

@pytest.mark.parametrize("save", ["save_pokemon", "save_main_pokemon"])
def test_stale_save_preserves_committed_uses(stantler_db, save):
    stale = stantler_db.get_pokemon("stantler-a")
    condition_evolutions.record_stantler_move_uses(stantler_db, "stantler-a", 1)
    getattr(stantler_db, save)(stale)
    assert stantler_db.get_pokemon("stantler-a")["evo_condition"] == 20


def test_queued_hits_retry_when_locked_and_offer_once(stantler_db, monkeypatch):
    jobs = []
    def submit(task, success, failure):
        jobs.append((task, success))

    db = stantler_db
    main = SimpleNamespace(id=234, individual_id="stantler-a", evo_condition=19)
    monkeypatch.setattr(condition_evolutions.services, "main_pokemon", main)
    monkeypatch.setattr(condition_evolutions.services, "ui", SimpleNamespace(run_background=submit))
    identity = db.identity_token()
    offer = Mock()
    with sqlite3.connect(db.db_path) as writer:
        writer.execute("BEGIN IMMEDIATE")
        db.execute("PRAGMA busy_timeout=0").close()
        for _ in range(3):
            condition_evolutions.queue_stantler_move_use(db, identity, "stantler-a", offer)
        assert len(jobs) == 1
        assert main.evo_condition == 19
        # Release the independent SQLite writer after the worker's first busy result.
        release = Mock(side_effect=lambda delay: writer.rollback())
        monkeypatch.setattr(condition_evolutions.time, "sleep", release)
        while jobs:
            task, success = jobs.pop(0)
            success(task())
        release.assert_called_once()
    offer.assert_called_once_with(identity, "stantler-a")
    assert db.get_pokemon("stantler-a")["evo_condition"] == main.evo_condition == 22


def test_queued_use_cannot_credit_a_replacement_save(stantler_db, monkeypatch):
    jobs = []
    db = stantler_db
    monkeypatch.setattr(condition_evolutions.services, "ui", SimpleNamespace(
        run_background=lambda task, success, failure: jobs.append((task, success))
    ))
    identity = db.identity_token()
    offer = Mock()
    condition_evolutions.queue_stantler_move_use(db, identity, "stantler-a", offer)
    monkeypatch.setattr(db, "identity_token", lambda: (identity[0], identity[1] + 1))
    task, success = jobs.pop()
    success(task())
    assert db.get_pokemon("stantler-a")["evo_condition"] == 19
    offer.assert_not_called()
