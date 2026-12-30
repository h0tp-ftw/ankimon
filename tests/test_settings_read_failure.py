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


def _stub_legacy_sync(monkeypatch):
    import sys
    import types

    sync_mod = types.ModuleType("Ankimon.pyobj.ankimon_sync")

    class _JsonSync:
        def _obfuscate_data(self, data):
            return json.dumps(data)

        def _deobfuscate_data(self, text):
            raw = text.split("---", 1)[1] if "---" in text else text
            return json.loads(raw)

    sync_mod.AnkimonDataSync = _JsonSync
    monkeypatch.setitem(sys.modules, "Ankimon.pyobj.ankimon_sync", sync_mod)


def _read_obf(path):
    return json.loads(path.read_text(encoding="utf-8").split("---", 1)[1])


def test_batch_defers_legacy_obf_mirror_until_commit(tmp_path, monkeypatch):
    monkeypatch.setattr(settings_module, "addon_dir", tmp_path)
    monkeypatch.setattr(settings_module, "user_path", tmp_path)
    _stub_legacy_sync(monkeypatch)
    db = AnkimonDB(db_path=tmp_path / "ankimon.db")
    try:
        monkeypatch.setattr(services, "db", db)
        settings = Settings()
        obf_path = tmp_path / "config.obf"
        obf_path.write_text("WARNING\n---" + json.dumps({"trainer.cash": 1000}))
        settings.set("trainer.cash", 1000)
        assert _read_obf(obf_path)["trainer.cash"] == 1000

        with pytest.raises(RuntimeError, match="item write failed"):
            with db.write_batch():
                settings.set("trainer.cash", 500)
                raise RuntimeError("item write failed")
        assert _read_obf(obf_path)["trainer.cash"] == 1000

        with db.write_batch():
            settings.set("trainer.cash", 750)
        assert _read_obf(obf_path)["trainer.cash"] == 750
    finally:
        db.close()


def test_standalone_legacy_obf_fallback_when_db_has_no_config(tmp_path, monkeypatch):
    monkeypatch.setattr(settings_module, "addon_dir", tmp_path)
    monkeypatch.setattr(settings_module, "user_path", tmp_path)
    _stub_legacy_sync(monkeypatch)
    obf_path = tmp_path / "config.obf"
    obf_path.write_text(
        "WARNING\n---" + json.dumps({"trainer.name": "Ash", "trainer.cash": 300})
    )

    db = AnkimonDB(db_path=tmp_path / "ankimon.db")
    try:
        monkeypatch.setattr(services, "db", db)

        def _readonly(*_args, **_kwargs):
            raise sqlite3.OperationalError("attempt to write a readonly database")

        monkeypatch.setattr(db, "save_all_config", _readonly)
        monkeypatch.setattr(db, "set_config_value", _readonly)

        settings = Settings()
        assert settings.load_error is None
        assert db.has_config() is False

        assert settings.set("trainer.name", "Misty") is True
        assert _read_obf(obf_path)["trainer.name"] == "Misty"

        updated = dict(settings.config, **{"trainer.name": "Brock"})
        assert settings.save_config(updated) is True
        assert _read_obf(obf_path)["trainer.name"] == "Brock"

        with db.write_batch():
            assert settings.set("trainer.cash", 1) is False
        assert settings.get("trainer.cash") == 300
        assert _read_obf(obf_path)["trainer.cash"] == 300

        # Once SQLite already has config rows, an orphaned config.obf must not
        # mask a failed SQLite write.
        monkeypatch.setattr(db, "has_config", lambda: True)
        assert settings.set("trainer.name", "Gary") is False
        assert settings.get("trainer.name") == "Brock"
        assert _read_obf(obf_path)["trainer.name"] == "Brock"
    finally:
        db.close()


def test_settings_set_rolls_back_derived_keys_atomically(save):
    settings = Settings()
    assert settings.get("gui.show_sprites_across_ankimon") is True
    real_set = save.set_config_value

    def _fail_derived(key, value):
        if key == "gui.hud_enemy_sprite":
            raise sqlite3.OperationalError("database is locked")
        return real_set(key, value)

    save.set_config_value = _fail_derived
    assert settings.set("gui.show_sprites_across_ankimon", False) is False
    assert settings.get("gui.show_sprites_across_ankimon") is True
    assert save.get_all_config()["gui.show_sprites_across_ankimon"] is True


def test_readonly_implicit_transaction_rolls_back_so_writes_recover(tmp_path, monkeypatch):
    import os

    if os.geteuid() == 0:
        pytest.skip("root bypasses chmod")

    ro_dir = tmp_path / "ro_save"
    ro_dir.mkdir()
    monkeypatch.setattr(settings_module, "addon_dir", ro_dir)
    monkeypatch.setattr(settings_module, "user_path", ro_dir)
    db = AnkimonDB(db_path=ro_dir / "ankimon.db")
    try:
        monkeypatch.setattr(services, "db", db)
        # Use rollback-journal mode so making the directory read-only causes
        # live writes on the open connection to fail immediately, then recover
        # on the exact same connection once permissions are restored.
        db.execute("PRAGMA journal_mode=DELETE")
        db._get_connection().commit()
        settings = Settings()

        os.chmod(ro_dir, 0o555)
        try:
            with pytest.raises(sqlite3.OperationalError):
                db.set_user_data("todays_shop", {"items": ["potion"]})
            assert db._get_connection().in_transaction is False

            assert settings.set("trainer.cash", 999) is False
            assert db._get_connection().in_transaction is False

            with pytest.raises(sqlite3.OperationalError):
                db.save_badge("1", {"id": 1, "achieved": True})
            assert db._get_connection().in_transaction is False
        finally:
            os.chmod(ro_dir, 0o755)

        # Once writable again, batched and standalone writes on the same
        # connection must succeed without "cannot start a transaction within a transaction".
        with db.write_batch():
            assert settings.set("trainer.cash", 888) is True
        assert settings.get("trainer.cash") == 888
        assert db.get_all_config()["trainer.cash"] == 888
        assert db.save_badge("1", {"id": 1, "achieved": True}) is True
    finally:
        try:
            os.chmod(ro_dir, 0o755)
        except OSError:
            pass
        db.close()


def test_failed_settings_write_releases_cursor_lease_for_immediate_close(
    save, monkeypatch
):
    settings = Settings()
    conn = save._get_connection()
    orig_cursor = conn.cursor

    class _FailingCursor:
        def __init__(self, inner):
            self._inner = inner

        def __enter__(self):
            self._inner.__enter__()
            return self

        def __exit__(self, exc_type, exc_val, exc_tb):
            return self._inner.__exit__(exc_type, exc_val, exc_tb)

        def execute(self, *_args, **_kwargs):
            raise sqlite3.OperationalError("database is locked")

        def __getattr__(self, name):
            return getattr(self._inner, name)

    monkeypatch.setattr(conn, "cursor", lambda *a, **kw: _FailingCursor(orig_cursor(*a, **kw)))
    assert settings.save_config(dict(settings.config, **{"trainer.cash": 123})) is False

    def _fail_execute(*_args, **_kwargs):
        with orig_cursor():
            raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(conn, "execute", _fail_execute)
    assert settings.set("trainer.cash", 456) is False

    # No traceback cycle may keep a cursor lease alive and block db.close().
    assert save.close(wait_seconds=0.1) is True


def test_shared_readonly_warning_fires_once_across_startup_settings_and_badges(
    save, monkeypatch
):
    from types import SimpleNamespace

    from Ankimon.functions import badges_functions
    from Ankimon.pyobj.database_manager import (
        READONLY_SAVE_WARNING_MESSAGE,
        save_identity,
        warned_readonly_saves,
    )

    warnings = []
    fake_ui = SimpleNamespace(warn=warnings.append)
    monkeypatch.setattr(services, "ui", fake_ui)
    monkeypatch.setattr(services, "_warned_readonly_saves", set(), raising=False)

    settings = Settings()
    readonly_err = sqlite3.OperationalError("attempt to write a readonly database")

    with monkeypatch.context() as m:
        # 1. Transient lock must not warn as a read-only save.
        m.setattr(
            save,
            "set_config_value",
            lambda *_a, **_kw: (_ for _ in ()).throw(
                sqlite3.OperationalError("database is locked")
            ),
        )
        assert settings.set("trainer.cash", 1) is False
        assert warnings == []

        # 2. A read-only error warns once with the shared player-facing message,
        #    never naming internal keys like trainer.last_cash_reward_date.
        m.setattr(
            save,
            "set_config_value",
            lambda *_a, **_kw: (_ for _ in ()).throw(readonly_err),
        )
        assert settings.set("trainer.last_cash_reward_date", "2026-12-30") is False
        assert len(warnings) == 1
        assert warnings[0] == READONLY_SAVE_WARNING_MESSAGE
        assert "trainer.last_cash_reward_date" not in warnings[0]
        assert "badge progress" not in warnings[0]

        # 3. Subsequent badge/metadata and settings failures on the same save do not
        #    open additional pop-ups.
        m.setattr(
            save,
            "save_badge",
            lambda *_a, **_kw: (_ for _ in ()).throw(readonly_err),
        )
        achievements = {}
        assert badges_functions.receive_badge(1, achievements) == {}
        assert achievements == {}
        badges_functions._report_badge_write_failure(save, "metadata:badge_11", readonly_err)
        assert len(warnings) == 1

        # 4. If startup already warned for this save, runtime metadata/settings failures stay quiet.
        warnings.clear()
        warned_readonly_saves().clear()
        warned_readonly_saves().add(save_identity(save))
        badges_functions._report_badge_write_failure(save, "metadata:badge_11", readonly_err)
        assert settings.set("trainer.cash", 2) is False
        assert warnings == []

    # 5. A successful write clears the warned mark so a later failure can warn once again.
    assert settings.set("trainer.cash", 50) is True
    assert save_identity(save) not in warned_readonly_saves()

    with monkeypatch.context() as m:
        m.setattr(
            save,
            "save_badge",
            lambda *_a, **_kw: (_ for _ in ()).throw(readonly_err),
        )
        badges_functions._report_badge_write_failure(save, "metadata:badge_11", readonly_err)
    assert len(warnings) == 1
    assert "badge progress" not in warnings[0]


def test_headless_early_readonly_warning_does_not_suppress_gui_warning(
    save, monkeypatch
):
    from types import SimpleNamespace

    from Ankimon.pyobj.database_manager import (
        READONLY_SAVE_WARNING_MESSAGE,
        report_readonly_save_warning,
        save_identity,
        warned_readonly_saves,
    )
    from Ankimon.ui_port import HeadlessPresenter

    monkeypatch.setattr(services, "_warned_readonly_saves", set(), raising=False)
    monkeypatch.setattr(services, "ui", HeadlessPresenter())
    readonly_err = sqlite3.OperationalError("attempt to write a readonly database")

    # Early core/migration failures before QtPresenter is wired must not consume
    # the once-per-save GUI warning slot.
    assert (
        report_readonly_save_warning(save, readonly_err, "early settings failure")
        is False
    )
    assert save_identity(save) not in warned_readonly_saves()

    warnings = []
    monkeypatch.setattr(services, "ui", SimpleNamespace(warn=warnings.append))
    assert (
        report_readonly_save_warning(save, readonly_err, "later settings failure")
        is True
    )
    assert warnings == [READONLY_SAVE_WARNING_MESSAGE]
    assert save_identity(save) in warned_readonly_saves()

    # A second GUI warning on the same save identity stays suppressed.
    assert (
        report_readonly_save_warning(save, readonly_err, "duplicate failure")
        is False
    )
    assert len(warnings) == 1

