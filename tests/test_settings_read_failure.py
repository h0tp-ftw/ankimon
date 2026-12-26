"""Settings that could not be read are never replaced by the defaults (#1470).

A single failed read at the start used to set cash, trainer level and XP to 0 in the save.
"""

import json
import sqlite3

import pytest

from Ankimon.pyobj import settings as settings_module
from Ankimon.pyobj.database_manager import AnkimonDB
from Ankimon.pyobj.settings import DEFAULT_CONFIG, Settings
from Ankimon.services import services

SAVED = {"trainer.cash": 54521, "trainer.level": 37, "trainer.name": "Lea"}


@pytest.fixture
def save(tmp_path, monkeypatch):
    monkeypatch.setattr(settings_module, "addon_dir", tmp_path)
    monkeypatch.setattr(settings_module, "user_path", tmp_path)
    db = AnkimonDB(db_path=tmp_path / "ankimon.db")
    monkeypatch.setattr(services, "db", db)
    settings = Settings()
    for key, value in SAVED.items():
        settings.set(key, value)
    yield db
    db.close()


def _on_disk(db):
    with sqlite3.connect(db.db_path) as conn:
        rows = dict(conn.execute("SELECT key, value FROM config"))
    return {key: rows[key] for key in SAVED}


STORED = {key: str(value) for key, value in SAVED.items()}


def _locked(*_args):
    raise sqlite3.OperationalError("database is locked")


@pytest.mark.parametrize("method", ["has_config", "get_all_config"])
def test_a_failed_read_at_the_start_leaves_the_save_alone(save, monkeypatch, method):
    with monkeypatch.context() as patch:
        patch.setattr(save, method, _locked)
        settings = Settings()
    assert settings.load_error is not None
    assert settings.get("trainer.cash") == DEFAULT_CONFIG["trainer.cash"]

    # The save can be read again, but the game still runs on the defaults.
    assert settings.set("trainer.cash", 40) is False
    assert settings.save_config(dict(settings.config, **{"trainer.level": 1})) is False
    assert _on_disk(save) == STORED

    # Nor does opening Settings turn saving on again: the trainer card still has
    # level 0 from the start, and would save level 1 at its next level-up.
    settings.load_config()
    assert settings.set("trainer.level", 1) is False
    assert _on_disk(save) == STORED

    # The next start gets everything back.
    settings = Settings()
    assert {key: settings.get(key) for key in SAVED} == SAVED
    assert settings.load_error is None
    assert settings.set("trainer.cash", 7) is True
    assert _on_disk(save)["trainer.cash"] == "7"


def test_a_failed_reload_keeps_what_was_read_before(save, monkeypatch):
    settings = Settings()
    with monkeypatch.context() as patch:
        patch.setattr(save, "get_all_config", _locked)
        assert settings.load_config() is settings.config
    assert {key: settings.get(key) for key in SAVED} == SAVED
    assert settings.set("trainer.cash", 7) is True
    assert _on_disk(save) == {**STORED, "trainer.cash": "7"}


def test_a_failed_switch_does_not_carry_the_other_save_over(
    save, monkeypatch, tmp_path
):
    settings = Settings()
    other = AnkimonDB(db_path=tmp_path / "ankimonDEV.db")
    other.save_all_config({**DEFAULT_CONFIG, "trainer.cash": 5, "trainer.name": "Dev"})
    monkeypatch.setattr(services, "db", other)
    with monkeypatch.context() as patch:
        patch.setattr(other, "get_all_config", _locked)
        settings.load_config()
    assert settings.get("trainer.name") != "Lea"
    settings.set("trainer.cash", 99)
    settings = Settings()
    assert (settings.get("trainer.cash"), settings.get("trainer.name")) == (5, "Dev")
    other.close()


def test_old_settings_do_not_stand_in_for_unreadable_ones(save, monkeypatch, tmp_path):
    """meta.json and config.obf are for a save without settings (#1462)."""
    (tmp_path / "mypokemon.json").write_text("[]")
    (tmp_path / "config.obf").write_text("untouched")
    (tmp_path / "meta.json").write_text(json.dumps({"config": {"trainer.cash": 1}}))
    with monkeypatch.context() as patch:
        patch.setattr(save, "has_config", _locked)
        settings = Settings()
        assert settings.get("trainer.cash") == 0
        settings.set("trainer.cash", 40)
    assert _on_disk(save) == STORED
    assert (tmp_path / "config.obf").read_text() == "untouched"


def test_a_null_does_not_make_the_others_unreadable(save):
    """A table that an import had to create allows it."""
    save.execute("CREATE TABLE config_2 (key TEXT PRIMARY KEY, value TEXT)")
    save.execute("INSERT INTO config_2 SELECT key, value FROM config")
    save.execute("UPDATE config_2 SET value = NULL WHERE key = 'trainer.sprite'")
    save.execute("DROP TABLE config")
    save.execute("ALTER TABLE config_2 RENAME TO config")
    save._get_connection().commit()
    settings = Settings()
    assert settings.load_error is None
    assert settings.get("trainer.sprite") == DEFAULT_CONFIG["trainer.sprite"]
    assert {key: settings.get(key) for key in SAVED} == SAVED


def test_one_damaged_value_costs_only_itself(save):
    save.execute(
        "UPDATE config SET value = CAST(x'C328' AS TEXT) WHERE key = 'trainer.sprite'"
    )
    save._get_connection().commit()
    settings = Settings()
    assert settings.load_error is None
    assert {key: settings.get(key) for key in SAVED} == SAVED


@pytest.mark.parametrize("value", [["a"], {"a": 1}, float("inf"), float("nan")])
def test_a_value_that_no_version_wrote_is_not_taken_over(tmp_path, monkeypatch, value):
    """A list as a shortcut stopped every start, as it was saved in the database."""
    monkeypatch.setattr(settings_module, "addon_dir", tmp_path)
    monkeypatch.setattr(settings_module, "user_path", tmp_path)
    monkeypatch.setattr(services, "db", None)
    (tmp_path / "mypokemon.json").write_text("[]")
    old = {"controls.catch_key": value, "trainer.cash": value, "trainer.name": "Lea"}
    (tmp_path / "meta.json").write_text(json.dumps({"config": old}))
    settings = Settings()
    for key in ("controls.catch_key", "trainer.cash"):
        assert settings.get(key) == DEFAULT_CONFIG[key]
    assert settings.get("trainer.name") == "Lea"
