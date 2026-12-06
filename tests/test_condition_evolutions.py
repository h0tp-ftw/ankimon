import importlib
import sqlite3
import sys
from types import SimpleNamespace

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
    pokemon = SimpleNamespace(id=234, individual_id="stantler-a")

    assert condition_evolutions.record_stantler_move_use(pokemon, "Psyshield Bash") == 20
    assert pokemon.evo_condition == 20
    assert stantler_db.get_pokemon("stantler-a")["evo_condition"] == 20
    assert stantler_db.get_pokemon("stantler-b")["evo_condition"] == 4


def test_legacy_null_count_starts_at_one(stantler_db):
    with stantler_db.pokemon_reward_transaction("stantler-a") as record:
        record["evo_condition"] = None
    pokemon = SimpleNamespace(id=234, individual_id="stantler-a")
    assert condition_evolutions.record_stantler_move_use(pokemon, "Psyshield Bash") == 1
    assert stantler_db.get_pokemon("stantler-a")["evo_condition"] == 1


def test_other_moves_and_species_do_not_increment_stantler_condition(stantler_db):
    assert condition_evolutions.record_stantler_move_use(
        SimpleNamespace(id=234, individual_id="stantler-a"), "Tackle"
    ) is None
    assert condition_evolutions.record_stantler_move_use(
        SimpleNamespace(id=25, individual_id="other"), "Psyshield Bash"
    ) is None
    assert stantler_db.get_pokemon("stantler-a")["evo_condition"] == 19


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

    pokemon = SimpleNamespace(id=234, individual_id="stantler-a")
    raw.set_trace_callback(commit_reward)
    try:
        assert condition_evolutions.record_stantler_move_use(pokemon, "Psyshield Bash") == 20
    finally:
        raw.set_trace_callback(None)
        reward_db.close()

    assert rewarded
    saved = stantler_db.get_pokemon("stantler-a")
    assert (saved["evo_condition"], saved["xp"]) == (20, 40)


def test_failed_move_use_does_not_advance_the_live_counter(stantler_db):
    stantler_db.execute("""
        CREATE TRIGGER fail_move_use BEFORE UPDATE ON captured_pokemon
        BEGIN SELECT RAISE(ABORT, 'cannot save move use'); END
    """).close()
    pokemon = SimpleNamespace(id=234, individual_id="stantler-a", evo_condition=19)
    with pytest.raises(sqlite3.IntegrityError, match="cannot save move use"):
        condition_evolutions.record_stantler_move_use(pokemon, "Psyshield Bash")
    assert pokemon.evo_condition == 19
    assert stantler_db.get_pokemon("stantler-a")["evo_condition"] == 19
