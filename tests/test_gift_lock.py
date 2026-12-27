"""A gift that waits for a trainer level can be owned and traded, but not used (#1435).

The trade window: test_pokemon_trade.py. Shedinja: test_evolution_item_consumption.py.
Undo: test_mobile_handoff.py. The pages: harness/checks/probe_real_pc.py.
"""

import importlib
import sqlite3
from contextlib import closing
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import pytest

from Ankimon.ankimon_pc_web.pc_data import PcData
from Ankimon.ankimon_profile_web.profile_data import ProfileData
from Ankimon.functions.gift_codes import request_gift, save_gift
from Ankimon.functions.gift_lock import HIGHEST, unlock_level, why_locked
from Ankimon.functions.mobile_sync import _xp_share_split
from Ankimon.functions.trainer_functions import xp_share_gain_exp
from Ankimon.pyobj.database_manager import AnkimonDB
from Ankimon.pyobj.evolution_window import EvoWindow
from Ankimon.pyobj.pokemon_obj import PokemonObject
from Ankimon.services import services

from test_gift_codes import CLAIM, CODE, db, gift, open_save, reason, server  # noqa: F401

WHY = "Locked until your trainer level is 50. You are at 12."
MEW_WHY = WHY.replace("Locked", "Mew is locked")
LOCK = {"individual_id", "unlock_level"}


@pytest.fixture
def mew(db):  # noqa: F811
    """The id of a locked Mew, in a save with trainer level 12 and a main Eevee, "abc"."""
    db.set_config_value("trainer.level", 12)
    for number, key in ((131, "lapras"), (143, "snorlax")):
        db.save_pokemon({"individual_id": key, "id": number, "name": key, "level": 40 - number // 10})
    return save_gift({**gift(151, 60), "unlock_level": 50})["individual_id"]


def main_of(db):  # noqa: F811
    rows = db.execute("SELECT individual_id FROM captured_pokemon WHERE is_main = 1")
    return [row[0] for row in rows.fetchall()]


def on_disk(db, query):  # noqa: F811
    """What another connection sees, so without what is still pending."""
    with closing(sqlite3.connect(db.db_path)) as other:
        return [row[0] for row in other.execute(query)]


def as_older_ankimon(db, mew, **changes):  # noqa: F811
    """What 2.9.0 does with the active Pokémon: it drops the lock and keeps the gift."""
    record = {key: value for key, value in db.get_pokemon(mew).items() if key != "unlock_level"}
    db.execute(
        "UPDATE captured_pokemon SET data = ? WHERE individual_id = ?",
        (db._obfuscate({**record, **changes}), mew),
    )
    db.execute("UPDATE captured_pokemon SET is_main = (individual_id = ?)", (mew,))
    db._get_connection().commit()


# ---------------- The rule ----------------
@pytest.mark.parametrize(
    ("value", "level"),
    [(1, 1), (50, 50), (HIGHEST, HIGHEST), (0, 0), (-1, 0), (HIGHEST + 1, 0)]
    + [(value, 0) for value in (None, True, "50", 50.0, [50], MagicMock())],
)
def test_only_a_whole_number_is_a_lock(value, level):
    assert unlock_level({"unlock_level": value}) == level


@pytest.mark.parametrize(
    ("trainer", "why"),
    [(0, 0), (49, 49), ("49", 49), (None, 0), ("?", 0), (50, None), ("50", None), (120, None)],
)
def test_the_trainer_level_opens_it(trainer, why):
    """The level of the Pokémon doesn't count, however high it is."""
    save = SimpleNamespace(get_config_value=lambda key, default: trainer)
    why = "" if why is None else f"Locked until your trainer level is 50. You are at {why}."
    mew = {"unlock_level": 50, "level": 100}
    assert why_locked(mew, save) == why
    assert why_locked(mew, save, "Mew") == why.replace("Locked", "Mew is locked")


def test_other_pokemon_do_not_even_ask_for_the_level():
    save = Mock()
    assert why_locked({"level": 5}, save) == why_locked({}, save) == ""
    assert why_locked(MagicMock(), save) == ""
    save.get_config_value.assert_not_called()


# ---------------- From the server to the save ----------------
def test_the_lock_arrives_in_the_save(server, db, monkeypatch):  # noqa: F811
    server.replies = [(200, {"gift": {**gift(151, 60), "unlock_level": 50}})]
    received = request_gift(CODE, CLAIM)
    assert server.requests[0][1]["locks"] is True
    monkeypatch.setattr(services, "db", db)
    db.set_config_value("trainer.level", 12)
    mon = db.get_pokemon(save_gift(received)["individual_id"])
    assert mon["unlock_level"] == 50 and why_locked(mon, db) == WHY


@pytest.mark.parametrize("nothing", [0, None])
def test_a_gift_without_a_lock_has_no_field_for_it(db, nothing):  # noqa: F811
    assert "unlock_level" not in save_gift({**gift(), "unlock_level": nothing})
    assert "unlock_level" not in save_gift(gift(gift_id="older"))
    assert not db.execute(
        "SELECT 1 FROM pokemon_history WHERE individual_id GLOB 'level-lock:*'"
    ).fetchall()


@pytest.mark.parametrize("wrong", ["50", 50.5, True, -1, HIGHEST + 1, [50]])
def test_a_lock_that_cannot_be_read_is_not_ignored(server, wrong):  # noqa: F811
    server.replies = [(200, {"gift": {**gift(), "unlock_level": wrong}})]
    assert reason(request_gift, CODE, CLAIM) == "server"


# ---------------- Every way to use it ----------------
def test_it_cannot_become_the_main_pokemon(db, mew):  # noqa: F811
    record = db.get_pokemon(mew)
    without = PokemonObject(**record).to_dict()  # As every switch saves it
    assert "unlock_level" not in without
    assert not db.save_main_pokemon(without) and not db.set_main_pokemon(mew)
    assert main_of(db) == ["abc"] and db.get_pokemon(mew) == record
    # One that isn't saved yet
    new = {"individual_id": "new", "id": 151, "name": "mew", "unlock_level": 13}
    assert not db.save_main_pokemon(new) and db.get_pokemon("new") is None

    db.set_config_value("trainer.level", 50)
    assert db.save_main_pokemon(without) and main_of(db) == [mew]
    assert db.get_pokemon(mew)["unlock_level"] == 50  # For its next owner


def test_a_main_pokemon_is_saved_even_if_the_level_falls(db, mew):  # noqa: F811
    db.set_config_value("trainer.level", 50)
    assert db.set_main_pokemon(mew)
    db.set_config_value("trainer.level", 49)
    assert db.save_main_pokemon({**db.get_pokemon(mew), "xp": 77})
    assert db.get_pokemon(mew)["xp"] == 77 and main_of(db) == [mew]


def test_the_pc_says_why(db, mew):  # noqa: F811
    collection = importlib.import_module("Ankimon.pyobj.collection_dialog")
    active = SimpleNamespace(individual_id="abc", name="eevee", id=133, nickname="")
    result = collection.MainPokemon(db.get_pokemon(mew), active, Mock(), None, None, None)
    assert result == {"ok": False, "message": MEW_WHY}
    assert main_of(db) == ["abc"]


def test_the_pc_shows_it_until_the_level_is_reached(db, mew):  # noqa: F811
    pc = PcData()
    tile = lambda key: next(mon for mon in pc._box("")["pokemon"] if mon["id"] == key)
    assert tile(mew)["unusable"] == pc._details(mew)["unusable"] == WHY
    assert pc._details(mew)["kept"] == ""  # It can be traded.
    assert pc._details(mew)["trainer"] == {"now": 12, "need": 50}
    assert "unusable" not in tile("abc") and pc._details("abc")["unusable"] == ""
    db.set_config_value("trainer.level", 50)
    assert "unusable" not in tile(mew) and pc._details(mew)["unusable"] == ""


@pytest.fixture
def page(db):  # noqa: F811
    values = {"trainer.xp_share": "snorlax"}
    settings = SimpleNamespace(get=values.get, set=values.__setitem__, values=values)
    db.save_team([{"individual_id": "abc"}, {"individual_id": "lapras"}])
    return ProfileData("", None, settings, None)


def test_it_cannot_join_the_team_or_hold_xp_share(db, mew, page):  # noqa: F811
    saved = page.get_team_data()["saved_ids"]
    for choice in ([["abc", mew], None, None], [["abc"], mew, None], [["abc"], None, mew]):
        result = page.handle_save_team(*choice, saved)
        assert result == {
            "ok": False,
            "message": f"{MEW_WHY} Nothing was saved.",
        }
    assert db.get_team() == [{"individual_id": "abc"}, {"individual_id": "lapras"}]
    assert page.settings_obj.values["trainer.xp_share"] == "snorlax"
    roster = {mon["id"]: mon.get("unusable") for mon in page.get_roster_data()["choices"]}
    assert roster == {mew: WHY, "abc": None, "lapras": None, "snorlax": None}

    db.set_config_value("trainer.level", 50)
    assert page.handle_save_team(["abc", mew], mew, None, saved)["ok"]
    assert page.get_team_data()["xp_share"] == mew


def test_one_that_is_in_the_team_already_does_not_fight(db, mew, page):  # noqa: F811
    """An older Ankimon lets it join, and Undo can take a trainer level back."""
    db.save_team([{"individual_id": key} for key in (mew, "gone", "lapras")])
    page.settings_obj.set("trainer.xp_share", mew)
    assert [row["individual_id"] for row in db.get_team()] == ["gone", "lapras"]
    shown = page.get_team_data()
    assert (shown["saved_ids"], shown["xp_share"]) == (["gone", "lapras"], None)
    # What the page shows can be saved.
    assert page.handle_save_team(["lapras"], None, None, shown["saved_ids"])["ok"]


@pytest.mark.parametrize(
    ("before", "after", "said"),
    [
        (["abc", "mew", "nincada"], ["abc", "mew", "nincada", "shedinja"], "on your team too!"),
        (["gone", "mew", "abc"], ["mew", "abc", "shedinja"], "on your team too!"),
        # Nobody else can fight, so the active one joins and still fights the mobile battles.
        (["mew"], ["mew", "abc", "shedinja"], "on your team too!"),
        # The Team page shows a free place here, so it must not say that there is none.
        (
            ["mew", "abc", "lapras", "snorlax", "nincada", "eevee"],
            ["mew", "abc", "lapras", "snorlax", "nincada", "eevee"],
            "in your PC too! A locked Pokémon has the last place on your team.",
        ),
    ],
)
def test_a_shedinja_leaves_its_place_in_the_team_alone(db, mew, monkeypatch, before, after, said):  # noqa: F811
    """The whole team is saved again when a Nincada evolves and a Shedinja joins."""
    monkeypatch.setattr(services, "trainer_card", None)
    ninjask = {"individual_id": "nincada", "id": 291, "name": "Ninjask", "level": 20, "attacks": ["scratch"]}
    db.save_pokemon(ninjask)
    db.save_pokemon({"individual_id": "eevee", "id": 133, "name": "eevee", "level": 5})
    db.save_team([{"individual_id": mew if key == "mew" else key} for key in before])
    window = Mock()
    EvoWindow._leave_shedinja(window, db, ninjask, ["scratch"])
    [shedinja] = on_disk(db, "SELECT individual_id FROM captured_pokemon WHERE pokedex_id = 292")
    names = {mew: "mew", shedinja: "shedinja"}
    team = on_disk(db, "SELECT individual_id FROM team ORDER BY slot_position")
    assert [names.get(key, key) for key in team] == after
    window.logger.log_and_showinfo.assert_called_once_with("info", f"A Shedinja appeared {said}")


def test_a_trade_leaves_its_place_in_the_team_alone(db, mew):  # noqa: F811
    """It fights again as soon as the level is back."""
    db.save_team([{"individual_id": key} for key in ("abc", mew, "lapras")])
    record = db.get_pokemon("lapras")
    row = db.execute("SELECT rowid FROM captured_pokemon WHERE individual_id = 'lapras'").fetchone()[0]
    assert db.replace_pokemon({"individual_id": "new", "id": 7, "name": "squirtle"}, "lapras")
    assert PcData().traded(record, row) == "new"
    assert on_disk(db, "SELECT individual_id FROM team ORDER BY slot_position") == ["abc", mew]


def test_xp_share_gives_it_nothing(db, mew, monkeypatch):  # noqa: F811
    module = importlib.import_module("Ankimon.functions.trainer_functions")
    monkeypatch.setattr(module, "_grant_xp_to_pokemon", granted := Mock())
    values = {"trainer.xp_share": mew, "trainer.xp_share_mode": "classic"}
    settings = SimpleNamespace(get=values.get, set=values.__setitem__)
    share = lambda: xp_share_gain_exp(Mock(), settings, None, "abc", 100, mew)
    assert share() == 100 and not granted.called
    assert _xp_share_split(100, "abc", settings, db) == (100, {})
    assert values["trainer.xp_share"] == mew  # It works once the level is reached.
    db.set_config_value("trainer.level", 50)
    assert share() == 50 and granted.called
    assert _xp_share_split(100, "abc", settings, db) == (50, {mew: 50})


# ---------------- Saves from somewhere else ----------------
def test_the_lock_comes_back_after_an_older_ankimon(db, mew, open_save):  # noqa: F811
    as_older_ankimon(db, mew, xp=9)
    assert why_locked(db.get_pokemon(mew), db) == "" and main_of(db) == [mew]
    db = open_save(db.db_path)
    mon = db.get_pokemon(mew)
    assert (mon["unlock_level"], mon["xp"]) == (50, 9)
    # The strongest of the others takes its place.
    assert main_of(db) == on_disk(db, "SELECT individual_id FROM captured_pokemon WHERE is_main") == ["lapras"]


def test_the_lock_comes_back_for_one_that_is_not_active_any_more(db, mew, open_save):  # noqa: F811
    as_older_ankimon(db, mew)
    assert db.set_main_pokemon("abc")
    db = open_save(db.db_path)
    assert main_of(db) == ["abc"]
    lock = "SELECT json_extract(data, '$.unlock_level') FROM captured_pokemon WHERE name = 'mew'"
    assert on_disk(db, lock) == [50]


def test_without_another_pokemon_nobody_is_active(db, mew, open_save):  # noqa: F811
    as_older_ankimon(db, mew)
    for other in ("abc", "lapras", "snorlax"):
        db.delete_pokemon(other)
    assert main_of(open_save(db.db_path)) == []


def test_a_start_changes_nothing_once_the_level_is_reached(db, mew, open_save):  # noqa: F811
    db.set_config_value("trainer.level", 50)
    db.set_main_pokemon(mew)
    before = db.get_pokemon(mew)
    db = open_save(db.db_path)
    assert main_of(db) == [mew] and db.get_pokemon(mew) == before


def test_each_save_has_its_own_trainer_level(db, mew, tmp_path):  # noqa: F811
    """The save of another account can be opened beside this one."""
    db.set_config_value("trainer.level", 50)
    path = tmp_path / "other.db"
    other = AnkimonDB(db_path=path)
    other.set_config_value("trainer.level", 3)
    other.save_main_pokemon({"individual_id": "first", "id": 1, "name": "bulbasaur", "level": 5})
    other.save_pokemon(db.get_pokemon(mew))
    assert not other.set_main_pokemon(mew) and db.set_main_pokemon(mew)
    other.close()


def test_a_traded_one_keeps_its_lock(db, mew, open_save):  # noqa: F811
    """The new owner has no row that says that a gift was opened."""
    traded = {"individual_id": "traded", "id": 151, "name": "mew", "level": 60, "unlock_level": 30}
    assert not db.replace_pokemon(traded, "abc")  # The main one
    assert main_of(db) == ["abc"] and db.get_pokemon("traded") is None
    assert db.replace_pokemon(traded, "snorlax")
    as_older_ankimon(db, "traded")
    db = open_save(db.db_path)
    assert db.get_pokemon("traded")["unlock_level"] == 30 and main_of(db) == ["lapras"]
    assert db.count_opened_gifts() == 1  # Only the Mew


def test_a_rejected_challenge_does_not_leave_it_in_battle(db, mew):  # noqa: F811
    db.save_pokemon({"individual_id": "monthly", "id": 25, "name": "pikachu", "level": 1})
    db.execute("UPDATE captured_pokemon SET is_main = 0")
    assert db.reject_monthly_challenge("monthly")
    assert main_of(db) == ["lapras"]  # Mew has the highest level.
