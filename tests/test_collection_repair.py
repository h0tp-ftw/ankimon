"""Repairs of saved Pokémon from older versions, such as a stale stored ``cp``.

``cp`` is derived from ``business.calculate_cpm`` but is *also* persisted per Pokemon
at catch time, so retuning the CPM formula leaves old-scale values in the database.
"""

import contextlib

import pytest

from Ankimon.business import calculate_cp_from_dict
from Ankimon.functions import collection_repair
from Ankimon.functions.collection_repair import repair_collection
from Ankimon.pyobj.database_manager import AnkimonDB
from Ankimon.services import services

_BASE_STATS = {"hp": 106, "atk": 110, "def": 90, "spa": 154, "spd": 90, "spe": 130}


def _complete_row(individual_id="mewtwo", **overrides):
    """A row that has every default field, so only a stale CP or tier can trigger."""
    row = {
        "individual_id": individual_id,
        "id": 150,
        "name": "mewtwo",
        "nickname": "",
        "gender": "N",
        "ability": "Pressure",
        "type": ["Psychic"],
        "level": 100,
        "stats": dict(_BASE_STATS),
        "iv": dict.fromkeys(_BASE_STATS, 31),
        "ev": dict.fromkeys(_BASE_STATS, 0),
        "attacks": ["psychic"],
        "base_experience": 306,
        "growth_rate": "slow",
        "everstone": False,
        "shiny": False,
        "captured_date": None,
        "mega": False,
        "special_form": None,
        "xp": 0,
        "friendship": 0,
        "pokemon_defeated": 0,
        "tier": "Legendary",
        "is_favorite": False,
        "held_item": None,
    }
    row["cp"] = calculate_cp_from_dict(row)
    return {**row, **overrides}


@pytest.fixture
def db(tmp_path, monkeypatch):
    db = AnkimonDB(db_path=tmp_path / "repair.db")
    monkeypatch.setattr(services, "db", db)
    db.repaired = []
    transaction = db.pokemon_reward_transaction

    @contextlib.contextmanager
    def recorded(individual_id):
        db.repaired.append(individual_id)
        with transaction(individual_id) as pokemon:
            yield pokemon

    monkeypatch.setattr(db, "pokemon_reward_transaction", recorded)
    yield db
    db.close()


def test_stale_cp_is_repaired_when_no_field_is_missing(db):
    """Regression: a quick check for missing fields skipped the CP of such a row."""
    db.save_pokemon(_complete_row(cp=1460))  # From the superseded 0.84/20 CPM
    repair_collection()
    assert db.get_pokemon("mewtwo")["cp"] == _complete_row()["cp"] != 1460


def test_a_row_that_is_up_to_date_is_not_written(db):
    db.save_pokemon(_complete_row())
    repair_collection()
    assert db.repaired == []


def test_missing_fields_and_a_newer_tier_are_filled_in(db):
    row = _complete_row(id=1009, name="walkingwake", tier="Normal")
    for field in ("nickname", "attacks", "cp"):
        del row[field]
    db.save_pokemon(row)
    repair_collection()
    saved = db.get_pokemon("mewtwo")
    assert (saved["nickname"], saved["attacks"]) == ("", ["Struggle"])
    assert saved["tier"] == "Paradox, Legendary"
    assert saved["cp"] == _complete_row()["cp"]


def test_a_malformed_row_does_not_stop_the_others(db):
    db.save_pokemon(_complete_row("bad", stats="not-a-dict", iv=None, level="???"))
    worse = _complete_row("worse", iv="not-a-dict")
    del worse["cp"]
    db.save_pokemon(worse)
    db.save_pokemon(_complete_row("stale", cp=1460))
    repair_collection()
    assert db.get_pokemon("stale")["cp"] == _complete_row()["cp"]


def test_a_reward_during_the_sweep_survives(db, monkeypatch):
    """Regression: the sweep saved every row from its opening snapshot, so a mobile
    reward committed while it ran was replaced with the older values."""
    db.save_pokemon(_complete_row("stale", cp=1460))
    db.save_pokemon(_complete_row("rewarded"))
    snapshot = db.get_all_pokemon()
    monkeypatch.setattr(db, "get_all_pokemon", lambda: snapshot)
    for individual_id in ("stale", "rewarded"):
        db.save_pokemon({**db.get_pokemon(individual_id), "xp": 999})

    repair_collection()

    assert db.repaired == ["stale"]
    assert db.get_pokemon("stale")["cp"] == _complete_row()["cp"]
    assert [db.get_pokemon(i)["xp"] for i in ("stale", "rewarded")] == [999, 999]


def test_many_repairs_share_a_transaction(db):
    """Regression (#1461): a transaction for each Pokémon froze Anki for seconds at the
    first start after an update, because each one waits for the disk."""
    for i in range(20):
        db.save_pokemon(_complete_row(f"stale-{i}", cp=1460))
    statements = []
    db._get_connection()._conn.set_trace_callback(statements.append)
    repair_collection()
    db._get_connection()._conn.set_trace_callback(None)
    assert len(db.repaired) == 20
    assert [s for s in statements if s.startswith("COMMIT")] == ["COMMIT"]
    assert {p["cp"] for p in db.get_all_pokemon()} == {_complete_row()["cp"]}


def test_a_failure_keeps_the_batches_before_it(db, monkeypatch):
    monkeypatch.setattr(collection_repair, "BATCH_SIZE", 2)
    for i in range(4):
        db.save_pokemon(_complete_row(f"stale-{i}", cp=1460))
    transaction = db.pokemon_reward_transaction

    def fail_at_the_last(individual_id):
        if individual_id == "stale-3":
            raise OSError("disk full")
        return transaction(individual_id)

    monkeypatch.setattr(db, "pokemon_reward_transaction", fail_at_the_last)
    with pytest.raises(OSError):
        repair_collection()
    new_cp = _complete_row()["cp"]
    saved = [db.get_pokemon(f"stale-{i}")["cp"] for i in range(4)]
    assert saved == [new_cp, new_cp, 1460, 1460]

    # Saving goes on as usual, and the next start repairs the rest.
    monkeypatch.setattr(db, "pokemon_reward_transaction", transaction)
    repair_collection()
    assert {p["cp"] for p in db.get_all_pokemon()} == {new_cp}
    assert not db._get_connection().in_transaction


def test_the_ankidex_learns_of_repaired_species(db):
    for i, species_id in enumerate((150, 151.0, "152", 0, None, ["bad"])):
        db.save_pokemon(_complete_row(f"stale-{i}", id=species_id, cp=1460))
    db.set_user_data("pokedex_caught", [])
    repair_collection()
    assert set(db.get_user_data("pokedex_caught")) == {150, 151, 152}
