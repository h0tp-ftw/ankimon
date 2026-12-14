"""The saved wild encounter: round-trips, and malformed saves are ignored.

A malformed or hand-edited save must fall back to rolling a fresh encounter
(load returns None), never crash startup.
"""

import sys
from pathlib import Path

import pytest

_src = Path(__file__).resolve().parents[1] / "src"
if str(_src) not in sys.path:
    sys.path.insert(0, str(_src))

from Ankimon.functions.encounter_persistence import (  # noqa: E402
    ENCOUNTER_KEY,
    encounter_to_dict,
    load_current_encounter,
    save_current_encounter,
)


class FakeDB:
    def __init__(self):
        self.user_data = {}

    def get_user_data(self, key, default=None):
        return self.user_data.get(key, default)

    def set_user_data(self, key, value):
        self.user_data[key] = value


class Enemy:
    name = "Snorlax"
    id = 143
    level = 40
    ability = "thick-fat"
    type = ["Normal"]
    base_stats = {"hp": 160}
    attacks = ["body-slam"]
    iv = {"hp": 31}
    ev = {"hp": 0}
    nature = "adamant"
    shiny = True
    volatile_status = {"confusion"}  # in-battle state: never saved
    current_hp = 77
    hp = 77


def test_round_trip():
    db = FakeDB()
    assert save_current_encounter(db, Enemy())
    loaded = load_current_encounter(db)
    assert loaded["name"] == "Snorlax"
    assert loaded["shiny"] is True
    assert loaded["current_hp"] == 77
    assert "volatile_status" not in loaded


def test_nothing_saved_for_missing_db_or_enemy():
    assert save_current_encounter(None, Enemy()) is False
    assert save_current_encounter(FakeDB(), None) is False
    assert load_current_encounter(None) is None
    assert load_current_encounter(FakeDB()) is None


@pytest.mark.parametrize(
    "change",
    [
        {"name": ""},
        {"name": None},
        {"id": "143"},
        {"id": True},
        {"level": 0},
        {"level": 101},
        {"base_stats": None},
        {"attacks": "body-slam"},
        {"current_hp": -1},
        {"current_hp": "77"},
    ],
)
def test_malformed_saves_are_ignored(change):
    db = FakeDB()
    db.user_data[ENCOUNTER_KEY] = {**encounter_to_dict(Enemy()), **change}
    assert load_current_encounter(db) is None


def test_non_dict_save_is_ignored():
    db = FakeDB()
    db.user_data[ENCOUNTER_KEY] = "Snorlax"
    assert load_current_encounter(db) is None
