"""A team that can't be read or stored is never lost, and neither is a newer one."""

import sqlite3
from types import SimpleNamespace

import pytest

from Ankimon.ankimon_profile_web.profile_data import ProfileData
from Ankimon.pyobj.database_manager import AnkimonDB
from Ankimon.services import services

TEAM = ["active", "lapras", "snorlax"]
XP_SHARE = "trainer.xp_share"


@pytest.fixture
def db(tmp_path, monkeypatch):
    db = AnkimonDB(db_path=tmp_path / "team.db")
    monkeypatch.setattr(services, "db", db)
    monkeypatch.setattr(services, "main_pokemon", None)
    for number, key in zip((25, 131, 143, 133), [*TEAM, "eevee"]):
        db.save_pokemon({"individual_id": key, "id": number, "name": key, "level": 20})
    db.save_team([{"individual_id": key} for key in TEAM])
    yield db
    db.close()


@pytest.fixture
def settings():
    values = {XP_SHARE: "lapras"}
    return SimpleNamespace(get=values.get, set=values.__setitem__)


@pytest.fixture
def page(db, settings):
    return ProfileData("", None, settings, None)


def stored(db):
    """The team as another connection sees it, so without what is still pending."""
    with sqlite3.connect(db.db_path) as other:
        rows = other.execute("SELECT individual_id FROM team ORDER BY slot_position")
        return [row[0] for row in rows]


def fail_in_slot(db, slot):
    db.execute(
        f"CREATE TEMP TRIGGER broken BEFORE INSERT ON team WHEN NEW.slot_position = {slot} "
        "BEGIN SELECT RAISE(ABORT, 'disk is full'); END"
    )


def cannot_read(*_args):
    raise sqlite3.OperationalError("database is locked")


def test_the_picker_searches_nicknames(db, page, monkeypatch):
    """The roster carries a chosen nickname (`nk`) beside the species name."""
    values = {"misc.language": 9}
    monkeypatch.setattr(
        services, "settings", SimpleNamespace(get=values.get, set=values.__setitem__)
    )
    db.save_pokemon(
        {"individual_id": "spark", "id": 25, "name": "pikachu", "level": 20, "nickname": "Sparky"}
    )
    # The nickname that every catch gets isn't one the player chose.
    db.save_pokemon(
        {"individual_id": "auto", "id": 131, "name": "lapras", "level": 20, "nickname": "Lapras"}
    )
    named = {mon["id"]: mon.get("nk") for mon in page.get_roster_data()["choices"]}
    assert named["spark"] == "Sparky" and named["auto"] is None
    page._roster_cache = None
    db.save_pokemon(
        {"individual_id": "spark", "id": 25, "name": "pikachu", "level": 20, "nickname": ""}
    )
    named = {mon["id"]: mon.get("nk") for mon in page.get_roster_data()["choices"]}
    assert named["spark"] is None


@pytest.mark.parametrize("slot", [1, 2])
def test_a_failed_save_is_not_stored_later(db, slot):
    fail_in_slot(db, slot)
    with pytest.raises(sqlite3.IntegrityError):
        db.save_team([{"individual_id": "eevee"}, {"individual_id": "active"}])
    db.set_user_data("anything", "else")
    assert stored(db) == TEAM


def test_a_team_that_is_part_of_a_larger_change_is_left_to_its_owner(db):
    fail_in_slot(db, 2)
    conn = db._get_connection()
    conn.execute("BEGIN IMMEDIATE")
    with pytest.raises(sqlite3.IntegrityError):
        db.save_team([{"individual_id": key} for key in TEAM], commit=False)
    assert conn.in_transaction
    conn.rollback()
    assert stored(db) == TEAM


def test_a_failed_save_leaves_xp_share_alone_and_can_be_repeated(db, page, settings):
    loaded = page.get_team_data()["saved_ids"]
    fail_in_slot(db, 2)
    result = page.handle_save_team(["eevee", "active"], "snorlax", None, loaded)
    assert not result["ok"] and not result.get("outdated")
    assert settings.get(XP_SHARE) == "lapras"
    assert stored(db) == TEAM

    db.execute("DROP TRIGGER broken")
    result = page.handle_save_team(["eevee", "active"], "snorlax", None, loaded)
    assert result["ok"] and result["saved_ids"] == ["eevee", "active"] == stored(db)
    assert settings.get(XP_SHARE) == "snorlax"


@pytest.mark.parametrize("read", ["get_team", "get_pokemons_by_individual_ids"])
def test_a_team_that_could_not_be_read_is_not_saved_as_empty(db, page, settings, monkeypatch, read):
    with monkeypatch.context() as broken:
        broken.setattr(db, read, cannot_read)
        data = page.get_team_data()
    assert (data["team"], data["saved_ids"]) == ([], None)

    result = page.handle_save_team([], "snorlax", None, data["saved_ids"])
    assert not result["ok"] and result["outdated"]
    assert stored(db) == TEAM
    assert settings.get(XP_SHARE) == "lapras"


def test_nothing_is_saved_while_the_stored_team_cannot_be_read(db, page, monkeypatch):
    with monkeypatch.context() as broken:
        broken.setattr(db, "get_team", cannot_read)
        result = page.handle_save_team(["eevee"], None, None, TEAM)
    assert not result["ok"]
    assert stored(db) == TEAM


def test_an_empty_team_is_not_an_unreadable_one(db, page):
    db.save_team([])
    loaded = page.get_team_data()["saved_ids"]
    assert loaded == []
    assert page.handle_save_team(["eevee"], None, None, loaded)["ok"]
    assert stored(db) == ["eevee"]


def test_a_page_that_missed_a_change_does_not_undo_it(db, page, settings):
    """A Shedinja can join the team while the page is open."""
    loaded = page.get_team_data()["saved_ids"]
    db.save_team([{"individual_id": key} for key in [*TEAM, "eevee"]])
    result = page.handle_save_team(TEAM, "snorlax", None, loaded)
    assert not result["ok"] and result["outdated"]
    assert stored(db) == [*TEAM, "eevee"]
    assert settings.get(XP_SHARE) == "lapras"


def test_a_place_without_a_pokemon_does_not_block_saving(db, page):
    db.save_team([{"individual_id": key} for key in ["active", "gone", "lapras"]])
    data = page.get_team_data()
    assert [member["id"] for member in data["team"]] == ["active", "lapras"]
    result = page.handle_save_team(["active", "lapras"], None, None, data["saved_ids"])
    assert result["ok"] and stored(db) == ["active", "lapras"]


def test_the_pc_adds_and_removes_one_member_at_once(db, page, settings):
    result = page.handle_set_team_member("eevee", True)
    assert result["ok"] and result["saved_ids"] == [*TEAM, "eevee"] == stored(db)
    assert settings.get(XP_SHARE) == "lapras"  # The holder is untouched.

    assert page.handle_set_team_member("active", False)["saved_ids"] == [
        "lapras",
        "snorlax",
        "eevee",
    ]
    assert stored(db) == ["lapras", "snorlax", "eevee"]


def test_the_pc_refuses_a_full_team(db, page, settings):
    for key in ("aaa", "bbb", "ccc"):
        db.save_pokemon({"individual_id": key, "id": 133, "name": "eevee", "level": 5})
        assert page.handle_set_team_member(key, True)["ok"]
    result = page.handle_set_team_member("eevee", True)
    assert not result["ok"] and "full" in result["message"]
    assert stored(db) == [*TEAM, "aaa", "bbb", "ccc"]
    assert settings.get(XP_SHARE) == "lapras"


def test_the_pc_sets_the_xp_share_without_touching_the_team(db, page, settings):
    assert page.handle_set_xp_share("eevee", True)["ok"]
    assert settings.get(XP_SHARE) == "eevee" and stored(db) == TEAM

    assert page.handle_set_xp_share("eevee", False)["ok"]
    assert not settings.get(XP_SHARE) and stored(db) == TEAM
