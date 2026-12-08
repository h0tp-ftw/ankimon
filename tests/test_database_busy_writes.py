"""A write that finds the save busy must not keep a transaction open.

Python opens a transaction implicitly before a write statement. If that
statement then fails because another connection holds the write lock (a mobile
Resolve All on its worker thread), the transaction stays open and, in the
default rollback-journal mode, keeps the read lock the statement took. The
other writer's commit then waits on that lock until it fails as well.
"""

import importlib
import sqlite3
import sys

import pytest

from conftest import isolated_modules


@pytest.fixture
def two_connections(tmp_path):
    with isolated_modules(
        "aqt", extra=("Ankimon.resources", "Ankimon.pyobj.database_manager")
    ):
        sys.modules["aqt"] = None
        module = importlib.import_module("Ankimon.pyobj.database_manager")
        db = module.AnkimonDB(db_path=tmp_path / "save.db")
        other = module.AnkimonDB(db_path=tmp_path / "save.db")
        db.save_pokemon({"individual_id": "a", "name": "stantler", "id": 234, "xp": 0})
        db._get_connection()._conn.execute("PRAGMA busy_timeout=50")
        other._get_connection()._conn.execute("PRAGMA busy_timeout=500")
        try:
            yield db, other
        finally:
            other.close()
            db.close()


@pytest.mark.parametrize("write", ["connection", "cursor"])
def test_a_busy_write_releases_its_lock_so_the_other_writer_commits(two_connections, write):
    db, other = two_connections
    conn = db._get_connection()

    with other.pokemon_reward_transaction("a") as record:  # holds the write lock
        record["xp"] = 5
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            if write == "connection":
                db.set_config_value("trainer.xp", 10)
            else:
                conn.cursor().execute(
                    "INSERT OR REPLACE INTO config (key, value) VALUES ('k', 'v')"
                )
        assert not conn._conn.in_transaction
    # The other writer's commit went through instead of timing out.
    assert db.get_pokemon("a")["xp"] == 5
    assert db.set_config_value("trainer.xp", 10)


def test_a_caller_owned_transaction_is_left_to_its_owner(two_connections):
    db, other = two_connections
    conn = db._get_connection()
    with conn:  # an explicit transaction a bulk resolve would own
        conn.execute("SELECT 1").fetchone()
        with other.pokemon_reward_transaction("a"):
            pass  # commits: nothing holds a write lock yet
        conn.execute("INSERT OR REPLACE INTO config (key, value) VALUES ('k', 'v')")
        assert conn._conn.in_transaction
    row = conn.execute("SELECT value FROM config WHERE key = 'k'").fetchone()
    assert row[0] == "v"


def test_a_reward_reaches_a_legacy_record_with_a_numeric_id(two_connections):
    # individual_id is TEXT in the schema, but older saves can hold it as a
    # number inside the record's JSON; the reward must still find the record.
    db, _ = two_connections
    db.save_pokemon({"individual_id": 7, "name": "pikachu", "id": 25, "xp": 0})
    with db.pokemon_reward_transaction("7") as record:
        assert record is not None
        record["xp"] = 9
    assert db.get_pokemon("7")["xp"] == 9
