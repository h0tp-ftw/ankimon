"""The Team screen must not overwrite a party edited elsewhere (reviewer item on PR #950).

``ProfileData.handle_save_team`` receives the party the page loaded and refuses
the save when the stored party no longer matches it. Loads the real
``AnkimonDB`` + ``ProfileData`` + ``team_functions`` hermetically (monkeypatched
``sys.modules``, restored after each test) so nothing leaks into the suite.
"""

import importlib.util
import sys
import types
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

_SRC = Path(__file__).resolve().parent.parent / "src"


class _Logger:
    """Minimal logger with the methods ProfileData and AnkimonDB call."""

    def log(self, level, msg):
        """Swallow."""

    def log_and_showinfo(self, level, msg):
        """Swallow."""

    def _log(self, level, msg):
        """Swallow."""


def _load(name, relpath, monkeypatch):
    """Load one real source file under ``name`` via monkeypatched sys.modules."""
    spec = importlib.util.spec_from_file_location(name, _SRC / relpath)
    mod = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, name, mod)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def env(tmp_path, monkeypatch):
    """Real DB + ProfileData + team seam with every Qt/Anki import stubbed."""
    for name in [
        "aqt", "aqt.qt", "aqt.utils", "aqt.gui_hooks", "aqt.operations",
        "aqt.reviewer", "aqt.webview", "aqt.main",
        "anki", "anki.hooks", "anki.collection", "anki.models",
        "anki.notes", "anki.template", "anki.buildinfo",
    ]:
        monkeypatch.setitem(sys.modules, name, MagicMock())

    class _Resources:
        """Point every resource path at the temp dir."""

        user_path = tmp_path

        def __getattr__(self, name):
            """Any other resource path lives under the temp dir."""
            return tmp_path / name

    monkeypatch.setitem(sys.modules, "Ankimon", types.ModuleType("Ankimon"))
    monkeypatch.setitem(sys.modules, "Ankimon.resources", _Resources())
    monkeypatch.setitem(sys.modules, "Ankimon.singletons", MagicMock())
    monkeypatch.setitem(sys.modules, "Ankimon.utils", MagicMock())
    monkeypatch.setitem(sys.modules, "Ankimon.pyobj", MagicMock())
    monkeypatch.setitem(sys.modules, "Ankimon.functions", types.ModuleType("Ankimon.functions"))
    monkeypatch.setitem(
        sys.modules, "Ankimon.ankimon_profile_web", types.ModuleType("Ankimon.ankimon_profile_web")
    )
    services_mod = types.ModuleType("Ankimon.services")
    services_mod.services = types.SimpleNamespace(
        db=None, main_pokemon=None, settings=None, logger=None, trainer_card=None, items_web=None
    )
    monkeypatch.setitem(sys.modules, "Ankimon.services", services_mod)
    monkeypatch.setitem(sys.modules, "Ankimon.pyobj.error_handler", MagicMock())
    monkeypatch.setitem(sys.modules, "Ankimon.pyobj.pokemon_obj", MagicMock())
    monkeypatch.setitem(sys.modules, "Ankimon.functions.learnset_retrieval", MagicMock())

    db_mod = _load("Ankimon.pyobj.database_manager", "Ankimon/pyobj/database_manager.py", monkeypatch)
    monkeypatch.setattr(db_mod, "user_path", tmp_path, raising=False)
    _load("Ankimon.functions.pokedex_functions", "Ankimon/functions/pokedex_functions.py", monkeypatch)
    team_mod = _load("Ankimon.functions.team_functions", "Ankimon/functions/team_functions.py", monkeypatch)
    profile_mod = _load(
        "Ankimon.ankimon_profile_web.profile_data", "Ankimon/ankimon_profile_web/profile_data.py", monkeypatch
    )

    db = db_mod.AnkimonDB(_Logger())
    for ind_id in ("a", "b", "c"):
        db.save_pokemon({"individual_id": ind_id, "name": "pikachu", "id": 25, "level": 5})
    settings = MagicMock()
    settings.get.return_value = None
    services_mod.services.db = db
    services_mod.services.settings = settings
    profile = profile_mod.ProfileData(tmp_path, None, settings, _Logger())
    return types.SimpleNamespace(db=db, profile=profile, team=team_mod, settings=settings)


def _team(db):
    """Ordered ids in the team table."""
    return [r["individual_id"] for r in db.get_team()]


def test_save_with_matching_loaded_team_writes(env):
    """A save whose loaded party still matches the stored one goes through."""
    env.db.save_team([{"individual_id": "a"}])
    res = env.profile.handle_save_team(["a", "b"], None, None, loaded_team_ids=["a"])
    assert res["ok"] is True and res["count"] == 2
    assert _team(env.db) == ["a", "b"]


def test_stale_save_is_refused_and_keeps_the_newer_party(env):
    """The page loaded [a]; the PC added c meanwhile; the page's save of [a, b] is refused."""
    env.db.save_team([{"individual_id": "a"}])
    assert env.team.add_to_party(env.db, "c").ok  # edit made in the Pokémon PC
    res = env.profile.handle_save_team(["a", "b"], "a", None, loaded_team_ids=["a"])
    assert res["ok"] is False and res.get("stale") is True
    assert "changed elsewhere" in res["message"] and "Pokémon Team" in res["message"]
    assert _team(env.db) == ["a", "c"]  # the PC edit survived
    env.settings.set.assert_not_called()  # XP Share untouched too


def test_team_row_without_a_record_does_not_make_every_save_stale(env):
    """A stored id with no Pokémon row is invisible on the page but part of the
    raw ids it loads; the save must still go through when nothing changed."""
    env.db.save_team([{"individual_id": "a"}, {"individual_id": "ghost"}])
    payload = env.profile.get_team_data()
    assert [m["id"] for m in payload["team"]] == ["a"]  # ghost cannot be rendered
    assert payload["team_ids"] == ["a", "ghost"]  # but it is part of the loaded ids
    res = env.profile.handle_save_team(["a", "b"], None, None, loaded_team_ids=payload["team_ids"])
    assert res["ok"] is True, res
    assert _team(env.db) == ["a", "b"]  # the unreadable row is pruned by the save itself


class _CursorFailingOn:
    """Cursor proxy that raises for statements containing ``needle``."""

    def __init__(self, real, needle):
        """Wrap the real cursor and remember which SQL to fail."""
        self._real = real
        self._needle = needle

    def execute(self, sql, *args, **kwargs):
        """Raise for the targeted statement; delegate everything else."""
        if self._needle in sql:
            raise RuntimeError("disk full")
        return self._real.execute(sql, *args, **kwargs)

    def __getattr__(self, name):
        """Delegate every other attribute to the real cursor."""
        return getattr(self._real, name)

    def __enter__(self):
        """Support ``with conn.cursor() as cursor`` like the real wrapper."""
        return self

    def __exit__(self, exc_type, exc, tb):
        """Close the real cursor (and its lease) on exit."""
        self._real.close()
        return False


def test_failed_team_save_rolls_back_and_can_be_retried(env):
    """A save that dies after save_team's DELETE leaves the stored party intact
    (rolled back, also after a later unrelated commit) and the same page can retry."""
    env.db.save_team([{"individual_id": "a"}, {"individual_id": "b"}])
    conn = env.db._get_connection()
    real_cursor = conn.cursor
    with patch.object(conn, "cursor", side_effect=lambda: _CursorFailingOn(real_cursor(), "INSERT INTO team")):
        res = env.profile.handle_save_team(["a", "c"], None, None, loaded_team_ids=["a", "b"])
    assert res["ok"] is False and not res.get("stale")
    assert _team(env.db) == ["a", "b"]
    conn.commit()  # an unrelated commit must not finish the half-written save
    assert _team(env.db) == ["a", "b"]
    env.settings.set.assert_not_called()  # in-memory setting only moves after a commit
    # The stored party still matches what the page loaded, so a retry is allowed.
    res = env.profile.handle_save_team(["a", "c"], None, None, loaded_team_ids=["a", "b"])
    assert res["ok"] is True and res["team_ids"] == ["a", "c"]
    assert _team(env.db) == ["a", "c"]


class _DbBackedSettings:
    """Settings stand-in that persists through the real db like Settings.set does."""

    def __init__(self, db):
        """Remember the db and start with no XP Share."""
        self.db = db
        self.config = {"trainer.xp_share": None}

    def get(self, key, default=None):
        """Read the in-memory value."""
        return self.config.get(key, default)

    def set(self, key, value):
        """Mirror Settings.set: in-memory first, then a committed config row."""
        self.config[key] = value
        self.db.set_config_value(key, value)


def test_xp_share_row_rolls_back_with_the_team_rewrite(env):
    """A config write that fails inside the transaction rolls the team rewrite back too,
    and the in-memory setting never moves; on success both land together."""
    env.db.save_team([{"individual_id": "a"}])
    env.db.set_config_value("trainer.xp_share", "a")
    settings = _DbBackedSettings(env.db)
    settings.config["trainer.xp_share"] = "a"
    env.profile.settings_obj = settings
    conn = env.db._get_connection()
    real_cursor = conn.cursor
    with patch.object(conn, "cursor", side_effect=lambda: _CursorFailingOn(real_cursor(), "INSERT OR REPLACE INTO config")):
        res = env.profile.handle_save_team(["a", "b"], "b", None, loaded_team_ids=["a"])
    assert res["ok"] is False
    assert _team(env.db) == ["a"]  # the team rewrite was rolled back with the config row
    assert env.db.get_config_value("trainer.xp_share") == "a"
    assert settings.config["trainer.xp_share"] == "a"  # in-memory untouched
    res = env.profile.handle_save_team(["a", "b"], "b", None, loaded_team_ids=["a"])
    assert res["ok"] is True
    assert _team(env.db) == ["a", "b"]
    assert env.db.get_config_value("trainer.xp_share") == "b"
    assert settings.config["trainer.xp_share"] == "b"


def test_save_reports_the_ids_actually_stored(env):
    """Duplicates and overflow are dropped server-side; the reply says what was kept."""
    env.db.save_team([])
    res = env.profile.handle_save_team(["a", "a", "b", "", None], None, None, loaded_team_ids=[])
    assert res["ok"] is True
    assert res["team_ids"] == ["a", "b"] == _team(env.db)


def test_save_without_loaded_team_keeps_legacy_behaviour(env):
    """Callers that do not send the loaded party (older pages) still save."""
    env.db.save_team([{"individual_id": "a"}])
    res = env.profile.handle_save_team(["b"], None, None)
    assert res["ok"] is True
    assert _team(env.db) == ["b"]


def test_unreadable_team_table_refuses_the_save_without_calling_it_stale(env):
    """A team read failure is reported as a failure, not as a stale page."""
    env.db.save_team([{"individual_id": "a"}])
    original = env.db.get_team
    env.db.get_team = lambda: (_ for _ in ()).throw(RuntimeError("database is locked"))
    try:
        res = env.profile.handle_save_team(["a", "b"], None, None, loaded_team_ids=["a"])
    finally:
        env.db.get_team = original
    assert res["ok"] is False and not res.get("stale")
    assert _team(env.db) == ["a"]


def test_companion_that_cannot_be_applied_still_reports_the_committed_team(env, monkeypatch):
    """The team is committed before the companion is applied, so a companion
    failure is reported on a successful save: the page's baseline must follow
    the stored party, or its next save would be refused as stale."""
    battle_loop = MagicMock()
    battle_loop._main_faint_pending_for.return_value = False
    monkeypatch.setitem(sys.modules, "Ankimon.battle_loop", battle_loop)
    monkeypatch.setitem(sys.modules, "Ankimon.functions.hp_recovery", MagicMock())
    env.db.save_team([{"individual_id": "a"}])
    monkeypatch.setattr(
        env.profile,
        "_apply_companion",
        MagicMock(side_effect=RuntimeError("The selected companion was not found")),
    )
    res = env.profile.handle_save_team(["a", "b"], None, "b", loaded_team_ids=["a"])
    assert res["ok"] is True
    assert "companion was not applied" in res["message"]
    assert res["team_ids"] == ["a", "b"] == _team(env.db)
    env.profile._apply_companion.assert_called_once()


def _failing(message="database is locked"):
    """Build a callable that raises like an unreadable database."""

    def boom(*args, **kwargs):
        """Raise the configured read error."""
        raise RuntimeError(message)

    return boom


def test_failed_member_read_cannot_be_saved_over_the_party(env):
    """The page gets a load-failed payload; a later XP Share save is refused.

    Without this, the empty view plus the real stored ids would pass the stale
    check and the save would replace the party with nothing.
    """
    env.db.save_team([{"individual_id": "a"}, {"individual_id": "b"}])
    with patch.object(env.db, "get_pokemons_by_individual_ids", side_effect=_failing()):
        payload = env.profile.get_team_data()

    assert payload["team_load_failed"] is True
    assert payload["team"] == []
    assert payload["team_ids"] == [env.profile.TEAM_LOAD_FAILED_ID]
    assert "could not be loaded" in payload["load_failed_message"]

    # The user picks an XP Share holder on that empty view and saves.
    res = env.profile.handle_save_team([], "a", None, loaded_team_ids=payload["team_ids"])

    assert res["ok"] is False and res.get("load_failed") is True and not res.get("stale")
    assert "could not be loaded" in res["message"]
    assert _team(env.db) == ["a", "b"]
    env.settings.set.assert_not_called()


def test_failed_team_table_read_is_a_load_failure_too(env):
    """An unreadable team table yields the same refused stand-in, not an empty party."""
    env.db.save_team([{"individual_id": "a"}])
    with patch.object(env.db, "get_team", side_effect=_failing()):
        payload = env.profile.get_team_data()
    assert payload["team_load_failed"] is True
    assert payload["team_ids"] == [env.profile.TEAM_LOAD_FAILED_ID]
    res = env.profile.handle_save_team(["b"], None, None, loaded_team_ids=payload["team_ids"])
    assert res["ok"] is False and res.get("load_failed") is True
    assert _team(env.db) == ["a"]


def test_loaded_party_payload_is_marked_as_loaded(env):
    """A readable party is not flagged, and its save still goes through."""
    env.db.save_team([{"individual_id": "a"}])
    payload = env.profile.get_team_data()
    assert payload["team_load_failed"] is False
    assert payload["team_ids"] == ["a"]
    res = env.profile.handle_save_team(["a", "b"], None, None, loaded_team_ids=payload["team_ids"])
    assert res["ok"] is True and _team(env.db) == ["a", "b"]


def test_unreadable_member_row_blocks_the_save_instead_of_dropping_it(env):
    """A member whose row exists but cannot be read is never pruned by a Team save.

    No read raises here: the row simply yields no record, so the page would
    show one member fewer. That view counts as a failed load.
    """
    env.db.save_team([{"individual_id": "a"}, {"individual_id": "b"}])
    conn = env.db._get_connection()
    conn.execute(
        "UPDATE captured_pokemon SET data = ? WHERE individual_id = ?",
        (env.db._obfuscate([]), "b"),
    )
    conn.commit()

    payload = env.profile.get_team_data()
    assert payload["team_load_failed"] is True and payload["team"] == []
    res = env.profile.handle_save_team(["a"], "a", None, loaded_team_ids=payload["team_ids"])

    assert res["ok"] is False and res.get("load_failed") is True
    assert _team(env.db) == ["a", "b"]


def test_failed_main_pokemon_read_still_returns_a_payload(env):
    """The display-only main-Pokémon read cannot make the whole payload raise."""
    env.db.save_team([{"individual_id": "a"}])
    with patch.object(env.db, "get_main_pokemon", side_effect=_failing()):
        payload = env.profile.get_team_data()
    assert payload["team_load_failed"] is False
    assert payload["team_ids"] == ["a"] and payload["companion"] is None


def test_save_never_stores_ids_without_a_pokemon(env):
    """Draft and XP Share ids released meanwhile are dropped, not written as ghosts."""
    env.db.save_team([{"individual_id": "a"}])
    assert env.db.delete_pokemon("c")  # released in the PC; the party is unchanged
    res = env.profile.handle_save_team(["a", "c", "b"], "c", None, loaded_team_ids=["a"])
    assert res["ok"] is True and res["team_ids"] == ["a", "b"]
    assert _team(env.db) == ["a", "b"]
    assert env.db.get_config_value("trainer.xp_share") in (None, "", "None")
    env.settings.set.assert_called_with("trainer.xp_share", None)


def test_the_load_failed_stand_in_is_refused_in_the_draft_too(env):
    """The sentinel id can never be written, wherever it shows up."""
    env.db.save_team([{"individual_id": "a"}])
    sentinel = env.profile.TEAM_LOAD_FAILED_ID
    res = env.profile.handle_save_team([sentinel, "b"], None, None, loaded_team_ids=["a"])
    assert res["ok"] is False and res.get("load_failed") is True
    assert _team(env.db) == ["a"]


def test_a_team_of_seven_is_not_cut_by_a_save(env):
    """The page shows six, so a save would drop a member the player never saw."""
    team = [f"m{i}" for i in range(7)]
    for ind_id in team:
        env.db.save_pokemon({"individual_id": ind_id, "name": "pikachu", "id": 25, "level": 5})
    env.db.save_team([{"individual_id": i} for i in team])
    res = env.profile.handle_save_team(team[:6], "m0", None, loaded_team_ids=team)
    assert res["ok"] is False and "more than 6" in res["message"]
    assert _team(env.db) == team


def test_an_unreadable_xp_share_holder_is_kept(env):
    """A row that cannot be read is still there, so the holder is not gone."""
    conn = env.db._get_connection()
    conn.execute(
        "UPDATE captured_pokemon SET data = ? WHERE individual_id = ?",
        (env.db._obfuscate([]), "c"),
    )
    conn.commit()
    env.settings.get.side_effect = lambda key, default=None: (
        "c" if key == "trainer.xp_share" else default
    )
    assert env.profile.get_team_data()["xp_share"] == "c"
    assert env.db.delete_pokemon("c")
    assert env.profile.get_team_data()["xp_share"] is None


def test_a_dead_seventh_row_does_not_block_the_save(env):
    """Six members and an id without a Pokémon are a full team, not one too many."""
    team = [f"m{i}" for i in range(6)]
    for ind_id in team:
        env.db.save_pokemon({"individual_id": ind_id, "name": "pikachu", "id": 25, "level": 5})
    env.db.save_team([{"individual_id": i} for i in [*team, "ghost"]])
    res = env.profile.handle_save_team(team[::-1], None, None, loaded_team_ids=[*team, "ghost"])
    assert res["ok"] is True
    assert _team(env.db) == team[::-1]
