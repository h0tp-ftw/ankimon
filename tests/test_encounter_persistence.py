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
    mark_encounter_active,
    save_current_encounter,
    save_encounter_on_close,
)


@pytest.fixture(autouse=True)
def new_session():
    """Each test starts like a fresh Anki process: no encounter is live yet."""
    mark_encounter_active(None)
    yield
    mark_encounter_active(None)


class FakeDB:
    def __init__(self, db_path="ankimon.db"):
        self.db_path = db_path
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
    base_stats = {"hp": 160, "atk": 110, "def": 65, "spa": 65, "spd": 110, "spe": 30}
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


@pytest.mark.parametrize("saved, loaded", [(4, 4), (None, 0), (-1, 0), ("4", 0)])
def test_battle_rounds_survive_a_restart(saved, loaded):
    db = FakeDB()
    enemy = Enemy()
    enemy.battle_rounds = saved
    save_current_encounter(db, enemy)
    assert load_current_encounter(db)["battle_rounds"] == loaded


@pytest.mark.parametrize("saved", [False, None, "yes"])
def test_an_uncaught_encounter_is_resumed(saved):
    db = FakeDB()
    enemy = Enemy()
    enemy.already_caught = saved
    save_current_encounter(db, enemy)
    assert load_current_encounter(db)["already_caught"] is False


def test_a_caught_encounter_is_not_resumed():
    db = FakeDB()
    enemy = Enemy()
    enemy.already_caught = True
    save_current_encounter(db, enemy)
    # Older versions ignore already_caught and would resume a full record.
    assert db.user_data[ENCOUNTER_KEY] == {"already_caught": True}
    assert save_encounter_on_close(db, enemy)
    assert db.user_data[ENCOUNTER_KEY] == {"already_caught": True}
    assert load_current_encounter(db) is None


def test_a_full_record_marked_caught_is_still_ignored():
    db = FakeDB()
    db.user_data[ENCOUNTER_KEY] = dict(encounter_to_dict(Enemy()), already_caught=True)
    assert load_current_encounter(db) is None


@pytest.mark.parametrize("field", ["ball_missed", "ball_thrown"])
@pytest.mark.parametrize("saved, loaded", [(True, True), (None, False), ("yes", False)])
def test_a_thrown_ball_survives_a_restart(field, saved, loaded):
    db = FakeDB()
    enemy = Enemy()
    setattr(enemy, field, saved)
    save_current_encounter(db, enemy)
    assert load_current_encounter(db)[field] is loaded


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
        {"level": -5},
        {"base_stats": None},
        {"attacks": "body-slam"},
        {"attacks": [123]},
        {"attacks": ["body-slam", None]},
        {"attacks": [""]},
        {"attacks": ["   "]},
        {"attacks": ["body-slam", "not-a-real-move"]},
        {"current_hp": -1},
        {"current_hp": "77"},
        # Defeat pays trainer XP before using the enemy's XP and EV rewards.
        {"base_experience": "51"},
        {"base_experience": None},
        {"base_experience": True},
        {"base_experience": -1},
        {"base_experience": -0.5},
        {"base_experience": float("inf")},
        {"base_experience": float("nan")},
        {"base_experience": 1e308},  # finite, but overflows at level 40
        {"base_experience": 10**400},
        {"ev_yield": "null"},
        {"ev_yield": []},
        {"ev_yield": None},
        {"ev_yield": {"speed": -1}},
        {"ev_yield": {"atk": "2"}},
        {"ev_yield": {"special-defense": False}},
        {"ev_yield": {"hp": []}},
        # Each of these restored, then failed every battle turn (found by
        # harness/checks/probe_saved_encounter_fuzz.py).
        {"type": None},
        {"type": "Normal"},
        {"type": []},
        {"type": ["Normal", -7.5]},
        {"type": ["not-a-type"]},
        {"ability": 5},
        {"ability": ["thick-fat"]},
        {"base_stats": {}},
        {"base_stats": {"hp": 160, "atk": 110, "def": 65, "spa": 65, "spd": 110}},
        {
            "base_stats": {
                "hp": 160,
                "atk": 110,
                "def": 65,
                "spa": 65,
                "spd": {},
                "spe": 30,
            }
        },
        {
            "base_stats": {
                "hp": 0,
                "atk": 110,
                "def": 65,
                "spa": 65,
                "spd": 110,
                "spe": 30,
            }
        },
        {
            "base_stats": {
                "hp": True,
                "atk": 110,
                "def": 65,
                "spa": 65,
                "spd": 110,
                "spe": 30,
            }
        },
        # A negative HP EV or IV restored with a negative max HP.
        {"ev": {"hp": -(10**9), "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0}},
        {"iv": {"hp": -1, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0}},
        {"ev": {"hp": "0", "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0}},
        {"ev": [0, 0, 0, 0, 0, 0]},
    ],
)
def test_malformed_saves_are_ignored(change):
    db = FakeDB()
    db.user_data[ENCOUNTER_KEY] = {**encounter_to_dict(Enemy()), **change}
    assert load_current_encounter(db) is None


def test_legacy_encounter_has_its_own_reward_defaults():
    # update_stats only replaces supplied fields. A legacy save must not
    # inherit rewards from the placeholder or the previous wild encounter.
    db = FakeDB()
    db.user_data[ENCOUNTER_KEY] = encounter_to_dict(Enemy())
    loaded = load_current_encounter(db)
    assert loaded["base_experience"] == 0
    assert loaded["ev_yield"] == {}


def test_fractional_experience_keeps_a_resumable_encounter():
    enemy = Enemy()
    enemy.base_experience = 4.5
    db = FakeDB()
    assert save_current_encounter(db, enemy)
    loaded = load_current_encounter(db)
    assert loaded["base_experience"] == 4.5
    assert loaded["current_hp"] == 77


@pytest.mark.parametrize("reward", [{}, {"atk": 1, "spd": 2}, {"special-attack": 2}])
def test_saved_rewards_accept_both_stat_spellings(reward):
    db = FakeDB()
    db.user_data[ENCOUNTER_KEY] = {
        **encounter_to_dict(Enemy()),
        "base_experience": 51,
        "ev_yield": reward,
    }
    loaded = load_current_encounter(db)
    assert loaded["base_experience"] == 51
    assert loaded["ev_yield"] == reward


@pytest.mark.parametrize("attacks", [["body-slam", "Body Slam", "bodyslam"], []])
def test_moves_the_engine_accepts_are_kept(attacks):
    # No moves is fine too: the battle loop falls back to Splash.
    db = FakeDB()
    db.user_data[ENCOUNTER_KEY] = {**encounter_to_dict(Enemy()), "attacks": attacks}
    assert load_current_encounter(db)["attacks"] == attacks


@pytest.mark.parametrize(
    "change",
    [
        {"type": ["Water", "Flying"]},
        {"type": ["fairy"]},
        {"ability": None},
        {"ability": "Not A Real Ability"},
    ],
)
def test_types_and_abilities_the_engine_accepts_are_kept(change):
    # Unknown abilities are harmless to the engine; only the type is looked up.
    db = FakeDB()
    db.user_data[ENCOUNTER_KEY] = {**encounter_to_dict(Enemy()), **change}
    loaded = load_current_encounter(db)
    assert loaded is not None
    for key, value in change.items():
        assert loaded[key] == value


def test_non_dict_save_is_ignored():
    db = FakeDB()
    db.user_data[ENCOUNTER_KEY] = "Snorlax"
    assert load_current_encounter(db) is None


@pytest.mark.parametrize("level", [101, 104, 250])
def test_uncapped_levels_are_kept(level):
    # misc.remove_level_cap lets a level-100 main roll a level-101+ encounter;
    # that save is valid and must not be rerolled on startup.
    db = FakeDB()
    db.user_data[ENCOUNTER_KEY] = {**encounter_to_dict(Enemy()), "level": level}
    assert load_current_encounter(db)["level"] == level


class Placeholder(Enemy):
    name = "Rattata"
    id = 19


def test_close_without_restored_encounter_keeps_the_save():
    # Startup stopped early (missing assets): nothing was restored or rolled,
    # so the live enemy is the placeholder. Closing must not save it.
    db = FakeDB()
    db.user_data[ENCOUNTER_KEY] = encounter_to_dict(Enemy())
    assert save_encounter_on_close(db, Placeholder()) is False
    # Nor after the profile is reopened and closed again.
    assert save_encounter_on_close(db, Placeholder()) is False
    assert load_current_encounter(db)["name"] == "Snorlax"


def test_close_after_restore_saves_live_hp():
    db = FakeDB()
    mark_encounter_active(db)  # startup restored it
    wounded = Enemy()
    wounded.current_hp = 12
    assert save_encounter_on_close(db, wounded) is True
    assert load_current_encounter(db)["current_hp"] == 12


def test_close_saves_again_after_the_profile_is_reopened():
    # Anki reopens a profile without reloading add-ons: the enemy stays live
    # and startup does not run again.
    db = FakeDB()
    enemy = Enemy()
    save_current_encounter(db, enemy)
    assert save_encounter_on_close(db, enemy) is True
    enemy.current_hp = 12
    assert save_encounter_on_close(db, enemy) is True
    assert load_current_encounter(db)["current_hp"] == 12


def test_close_retries_an_encounter_whose_first_save_failed():
    class LockedDB(FakeDB):
        locked = True

        def set_user_data(self, key, value):
            if self.locked:
                raise RuntimeError("database is locked")
            super().set_user_data(key, value)

    db = LockedDB()
    with pytest.raises(RuntimeError):
        save_current_encounter(db, Enemy())
    db.locked = False
    assert save_encounter_on_close(db, Enemy()) is True
    assert load_current_encounter(db)["name"] == "Snorlax"


def test_close_does_not_save_after_the_db_object_switches_files():
    # The dev-account switch repoints the same AnkimonDB object at another
    # file; until an encounter is rolled there, the live enemy is the old one.
    db = FakeDB("ankimon.db")
    save_current_encounter(db, Enemy())
    db.db_path, db.user_data = "ankimonDEV.db", {}
    assert save_encounter_on_close(db, Enemy()) is False
    assert ENCOUNTER_KEY not in db.user_data


def test_close_only_saves_to_the_database_the_encounter_belongs_to():
    db, other = FakeDB(), FakeDB()
    save_current_encounter(db, Enemy())
    assert save_encounter_on_close(other, Placeholder()) is False
    assert ENCOUNTER_KEY not in other.user_data
