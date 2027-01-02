"""Characterization tests for the asynchronous startup boot (F32).

Pins the background/UI split of ``startup.py`` and the boot ordering of
``__init__.py`` without Qt:

* ``run_startup_background_checks`` is the aqt-free half: it returns a plain
  results dict and performs NO UI work (no dialogs, no window construction).
* ``run_startup_ui_callbacks`` is the main-thread half: migration dialog,
  sprite downloader, first-enemy stat application, starter window and rate
  prompt all happen here, driven purely by the results dict.
* The legacy ``battle.automatic_catch_special`` toggle folds into F28's seven
  ``battle.auto_catch_*`` keys exactly once (tombstoned afterwards).
* ``__init__.py`` registers every module-scope hook (profile hooks, gated
  review hook, changelog schedule) BEFORE starting the QueryOp boot, keeps
  the changelog check on REAL connectivity, calls ``create_menu_actions``
  with the full base argument list (no exp None placeholders), calls
  ``setup_reviewer_ui`` with base's 3-argument signature, and flips
  ``services.startup_finished`` when the boot completes.
* Re-executing ``__init__.py`` (add-on reload / double boot) must not stack a
  second ``reviewer_did_answer_card`` handler (NR-21): the registration
  record lives on the surviving services registry.

House pattern: mock aqt + the collaborating Ankimon modules in
``sys.modules``, then exec the real module file under its dotted name
(tests/conftest.py provides the package stubs).
"""

import importlib.util
import logging
import sys
import types
from pathlib import Path
from types import SimpleNamespace

import pytest

_src = Path(__file__).parent.parent / "src"

ENEMY_INFO = (
    "Pikachu",  # name
    25,  # id
    7,  # level
    "static",  # ability
    ["electric"],  # type
    {"hp": 35},  # base_stats
    ["thunder-shock"],  # enemy_attacks
    112,  # base_experience
    "medium",  # growth_rate
    {"hp": 0},  # ev
    {"hp": 1},  # iv
    "male",  # gender
    None,  # battle_status
    {},  # battle_stats
    "Normal",  # tier
    {"hp": 0},  # ev_yield
    False,  # shiny
    "hardy",  # nature
)

AUTO_CATCH_KEYS = (
    "battle.auto_catch_legendary",
    "battle.auto_catch_mythical",
    "battle.auto_catch_ultra",
    "battle.auto_catch_starter",
    "battle.auto_catch_mega",
    "battle.auto_catch_gmax",
    "battle.auto_catch_regional",
)


def _stub_module(name, **attrs):
    mod = types.ModuleType(name)
    for key, value in attrs.items():
        setattr(mod, key, value)
    return mod


class FakeLogger:
    def __init__(self, calls):
        self.calls = calls

    def log(self, level, message):
        self.calls.append(("log", level, message))

    def log_and_showinfo(self, level, message):
        self.calls.append(("log_and_showinfo", level, message))


class FakeSettings:
    load_error = None

    def __init__(self, config=None):
        self.config = dict(config or {})
        self.set_calls = []

    def get(self, key, default=None):
        value = self.config.get(key)
        if value is not None:
            return value
        return default

    def set(self, key, value):
        self.config[key] = value
        self.set_calls.append((key, value))


class FakeDB:
    def __init__(self, migrated=True, pokemon_count=3, user_data=None):
        self.migrated = migrated
        self.pokemon_count = pokemon_count
        self.main_pokemon = {"name": "Pikachu"} if pokemon_count else None
        self.user_data = dict(user_data or {})

    def is_migrated(self):
        return self.migrated

    def get_pokemon_count(self):
        return self.pokemon_count

    def get_main_pokemon(self):
        return self.main_pokemon

    def get_user_data(self, key, default=None):
        return self.user_data.get(key, default)

    def set_user_data(self, key, value):
        self.user_data[key] = value


class FakeEnemy:
    def __init__(self):
        self.update_kwargs = None
        self.current_hp = None
        self.hp = None
        self.max_hp = None

    def update_stats(self, **kwargs):
        self.update_kwargs = kwargs
        for key, value in kwargs.items():
            setattr(self, key, value)

    def calculate_max_hp(self):
        return 42


class FakeTracker:
    def __init__(self, calls):
        self.calls = calls
        self.pokemon_encounter = 99
        # Answered while the add-on was still starting.
        self.multiplier_card_ratings_count = {
            "again": 1,
            "hard": 0,
            "good": 0,
            "easy": 0,
        }

    def randomize_battle_scene(self):
        self.calls.append(("randomize_battle_scene",))


class FakeBackupManager:
    instances = []

    def __init__(self, logger, settings_obj):
        type(self).instances.append(self)
        self.create_calls = []
        self.settings_obj = settings_obj

    def run_profile_backup_tasks(self):
        if self.settings_obj.get("misc.developer_mode"):
            self.create_backup(manual=False)

    def create_backup(self, manual=False):
        self.create_calls.append(manual)

    def on_anki_close(self):
        pass


class FakeCheckFiles:
    instances = []

    def __init__(self):
        type(self).instances.append(self)
        self.shown = False

    def show(self):
        self.shown = True


class FakeStarterWindow:
    def __init__(self, calls):
        self.calls = calls

    def display_starter_pokemon(self):
        self.calls.append(("display_starter_pokemon",))


# ---------------------------------------------------------------------------
# Part A: the startup.py background/UI split
# ---------------------------------------------------------------------------


@pytest.fixture
def startup_env(monkeypatch, tmp_path):
    """Stub every startup.py collaborator, exec the real module."""
    FakeBackupManager.instances = []
    FakeCheckFiles.instances = []

    calls = []

    def rec(name, result=None):
        def _f(*args, **kwargs):
            calls.append((name, args, kwargs))
            return result

        return _f

    logger = FakeLogger(calls)
    settings = FakeSettings({"misc.developer_mode": False, "misc.language": 9})
    db = FakeDB()
    enemy = FakeEnemy()
    tracker = FakeTracker(calls)
    main_pokemon = SimpleNamespace(level=32)
    starter_window = FakeStarterWindow([])

    translator = SimpleNamespace(translate=lambda key: key)

    env = SimpleNamespace(
        calls=calls,
        logger=logger,
        settings=settings,
        db=db,
        enemy=enemy,
        tracker=tracker,
        main_pokemon=main_pokemon,
        starter_window=starter_window,
        folders_exist=True,
        run_backup_error=None,
        gen_ok=True,
    )

    def run_backup():
        calls.append(("run_backup", (), {}))
        if env.run_backup_error is not None:
            raise env.run_backup_error

    monkeypatch.setitem(sys.modules, "aqt", _stub_module("aqt", mw=SimpleNamespace()))
    monkeypatch.setitem(
        sys.modules,
        "Ankimon.resources",
        _stub_module(
            "Ankimon.resources",
            pkmnimgfolder=str(tmp_path),
            mypokemon_path="mypokemon",
            mainpokemon_path="mainpokemon",
            itembag_path="itembag",
            badgebag_path="badgebag",
            team_pokemon_path="team",
            pokemon_history_path="history",
            user_path_credentials="credentials",
            rate_path="rate",
        ),
    )
    monkeypatch.setitem(
        sys.modules,
        "Ankimon.functions.learnset_retrieval",
        _stub_module(
            "Ankimon.functions.learnset_retrieval",
            warm_learnset_cache=rec("warm_learnset_cache", 1200),
        ),
    )
    monkeypatch.setitem(
        sys.modules,
        "Ankimon.functions.tm_learnset",
        _stub_module(
            "Ankimon.functions.tm_learnset",
            warm_tm_learnset_cache=rec("warm_tm_learnset_cache", 1500),
        ),
    )
    monkeypatch.setitem(
        sys.modules,
        "Ankimon.utils",
        _stub_module(
            "Ankimon.utils",
            check_folders_exist=lambda parent, folder: env.folders_exist,
            get_main_pokemon_data=rec("get_main_pokemon_data"),
            load_collected_pokemon_ids=rec("load_collected_pokemon_ids", {1, 4, 7}),
            count_items_and_rewrite=rec("count_items_and_rewrite"),
        ),
    )
    monkeypatch.setitem(
        sys.modules,
        "Ankimon.functions.encounter_functions",
        _stub_module(
            "Ankimon.functions.encounter_functions",
            generate_random_pokemon=rec("generate_random_pokemon", ENEMY_INFO),
            check_id_ok=lambda id_num: env.gen_ok,
        ),
    )
    monkeypatch.setitem(
        sys.modules,
        "Ankimon.functions.pokedex_functions",
        _stub_module(
            "Ankimon.functions.pokedex_functions",
            warm_evolution_caches=rec("warm_evolution_caches", 507),
        ),
    )
    monkeypatch.setitem(
        sys.modules,
        "Ankimon.functions.badges_functions",
        _stub_module(
            "Ankimon.functions.badges_functions",
            get_achieved_badges=lambda: env.badges,
        ),
    )
    env.badges = []
    monkeypatch.setitem(
        sys.modules,
        "Ankimon.functions.collection_repair",
        _stub_module(
            "Ankimon.functions.collection_repair",
            repair_collection=rec("repair_collection"),
        ),
    )
    monkeypatch.setitem(
        sys.modules,
        "Ankimon.functions.rate_addon_functions",
        _stub_module(
            "Ankimon.functions.rate_addon_functions",
            rate_this_addon=rec("rate_this_addon"),
        ),
    )
    monkeypatch.setitem(
        sys.modules,
        "Ankimon.gui_entities",
        _stub_module("Ankimon.gui_entities", CheckFiles=FakeCheckFiles),
    )
    monkeypatch.setitem(
        sys.modules,
        "Ankimon.pyobj.download_sprites",
        _stub_module(
            "Ankimon.pyobj.download_sprites",
            show_agreement_and_download_dialog=rec(
                "show_agreement_and_download_dialog"
            ),
        ),
    )
    monkeypatch.setitem(
        sys.modules,
        "Ankimon.pyobj.backup_files",
        _stub_module("Ankimon.pyobj.backup_files", run_backup=run_backup),
    )
    monkeypatch.setitem(
        sys.modules,
        "Ankimon.pyobj.backup_manager",
        _stub_module("Ankimon.pyobj.backup_manager", BackupManager=FakeBackupManager),
    )
    monkeypatch.setitem(
        sys.modules,
        "Ankimon.pyobj.error_handler",
        _stub_module(
            "Ankimon.pyobj.error_handler",
            show_warning_with_traceback=rec("show_warning_with_traceback"),
        ),
    )
    monkeypatch.setitem(
        sys.modules,
        "Ankimon.pyobj.migration_dialog",
        _stub_module(
            "Ankimon.pyobj.migration_dialog",
            show_migration_dialog_if_needed=rec("show_migration_dialog_if_needed"),
        ),
    )
    monkeypatch.setitem(
        sys.modules,
        "Ankimon.singletons",
        _stub_module(
            "Ankimon.singletons",
            logger=logger,
            translator=translator,
            settings_obj=settings,
            ankimon_tracker_obj=tracker,
            main_pokemon=main_pokemon,
            enemy_pokemon=enemy,
            ankimon_db=db,
            get_starter_window=lambda: starter_window,
        ),
    )

    spec = importlib.util.spec_from_file_location(
        "Ankimon.startup", _src / "Ankimon" / "startup.py"
    )
    mod = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "Ankimon.startup", mod)
    spec.loader.exec_module(mod)
    env.main_window_deleted = False
    monkeypatch.setattr(mod, "_main_window_deleted", lambda: env.main_window_deleted)
    env.mod = mod
    return env


def _called(env, name):
    return [c for c in env.calls if c[0] == name]


def test_background_checks_do_no_ui_work_and_return_contract(startup_env):
    env = startup_env
    results = env.mod.run_startup_background_checks()

    assert set(results) == {
        "backup_error",
        "backup_manager",
        "is_migrated",
        "collected_pokemon_ids",
        "database_complete",
        "enemy_info",
        "needs_starter",
        "needs_rating",
    }
    assert results["backup_error"] is None
    assert results["is_migrated"] is True
    assert results["collected_pokemon_ids"] == {1, 4, 7}
    assert results["database_complete"] is True
    assert results["enemy_info"] == ENEMY_INFO
    assert results["needs_starter"] is False  # there is a main Pokemon
    assert results["needs_rating"] is False  # no badges

    # The aqt-free half must not have touched any UI collaborator.
    assert FakeCheckFiles.instances == []
    assert _called(env, "show_agreement_and_download_dialog") == []
    assert _called(env, "show_migration_dialog_if_needed") == []
    assert _called(env, "rate_this_addon") == []
    assert env.starter_window.calls == []
    # ...but the background work did run.
    assert _called(env, "run_backup")
    assert _called(env, "generate_random_pokemon")
    assert _called(env, "count_items_and_rewrite")
    assert _called(env, "warm_evolution_caches")
    assert _called(env, "warm_tm_learnset_cache")
    assert _called(env, "warm_learnset_cache")


def test_background_checks_warm_the_evolution_table(startup_env):
    """``pokemon_evolution.csv`` must be parsed HERE, not by the first level-up.

    Every consumer of the evolution rows (the gender gate, the friendship and
    level-up lookups) runs inside ``on_review_card``, and the lazy loaders let
    whichever caller arrives first pay the ~500-row parse — synchronous disk
    I/O mid-review, which AGENTS.md forbids. Warming on the boot thread is what
    makes that impossible for the session: reviews are gated on
    ``services.startup_finished``, which flips only once this half has
    returned, so no review can precede the warm.
    """
    env = startup_env
    env.mod.run_startup_background_checks()

    assert len(_called(env, "warm_evolution_caches")) == 1


def test_background_checks_warm_the_tm_learnset_table(startup_env):
    """TM JSON is bundled static data and must be parsed off the GUI path."""
    env = startup_env
    env.mod.run_startup_background_checks()

    assert len(_called(env, "warm_tm_learnset_cache")) == 1


def test_background_checks_warm_the_learnset_table(startup_env):
    """Level-up learnset JSON is bundled static data and must warm off the GUI path."""
    env = startup_env
    env.mod.run_startup_background_checks()

    assert len(_called(env, "warm_learnset_cache")) == 1


def test_evolution_table_is_warmed_even_when_assets_are_missing(startup_env):
    """The evolution CSV ships inside the add-on, so it is warmable whether or
    not the player's sprite folders are complete. Hanging the warm off
    ``database_complete`` (as the first-enemy step is) would leave the table
    cold for exactly the players whose next boot step is a download dialog."""
    env = startup_env
    env.folders_exist = False

    results = env.mod.run_startup_background_checks()

    assert results["database_complete"] is False
    assert len(_called(env, "warm_evolution_caches")) == 1


def test_a_failing_warm_cannot_fail_the_boot(startup_env, monkeypatch):
    """The warm rides on a QueryOp with no recovery: a raise here skips
    ``on_startup_complete`` entirely, so ``services.startup_finished`` stays
    False and every answered card is silently dropped for the session. Failing
    to pre-parse a CSV must never cost the player the whole add-on."""
    env = startup_env

    def boom():
        raise OSError("data_files unreadable")

    monkeypatch.setattr(env.mod, "warm_evolution_caches", boom)

    results = env.mod.run_startup_background_checks()

    # The boot completed and the rest of the background work still ran.
    assert results["database_complete"] is True
    assert _called(env, "count_items_and_rewrite")
    assert any(
        call[0] == "log" and call[1] == "error" and "data_files unreadable" in call[2]
        for call in env.calls
    )


def test_a_failing_tm_warm_cannot_fail_the_boot(startup_env, monkeypatch):
    env = startup_env

    def boom():
        raise OSError("TM data unreadable")

    monkeypatch.setattr(env.mod, "warm_tm_learnset_cache", boom)

    results = env.mod.run_startup_background_checks()

    assert results["database_complete"] is True
    assert _called(env, "count_items_and_rewrite")
    assert any(
        call[0] == "log" and call[1] == "error" and "TM data unreadable" in call[2]
        for call in env.calls
    )


def test_a_failing_learnset_warm_cannot_fail_the_boot(startup_env, monkeypatch):
    env = startup_env

    def boom():
        raise OSError("learnset data unreadable")

    monkeypatch.setattr(env.mod, "warm_learnset_cache", boom)

    results = env.mod.run_startup_background_checks()

    assert results["database_complete"] is True
    assert _called(env, "count_items_and_rewrite")
    assert any(
        call[0] == "log"
        and call[1] == "error"
        and "learnset data unreadable" in call[2]
        for call in env.calls
    )


# A caught Pokemon does not become the main one, so a player who closed the
# starter window can own some and still have nobody to battle with (#1316).
@pytest.mark.parametrize("pokemon_count", [0, 3])
def test_background_checks_flag_starter_and_rating(startup_env, pokemon_count):
    env = startup_env
    env.db.pokemon_count = pokemon_count
    env.db.main_pokemon = None
    env.badges = ["boulder", "cascade"]

    results = env.mod.run_startup_background_checks()
    assert results["needs_starter"] is True
    assert results["needs_rating"] is True

    env.mod.run_startup_ui_callbacks(results)
    assert env.starter_window.calls == [("display_starter_pokemon",)]
    assert len(_called(env, "rate_this_addon")) == 1


def test_rating_not_needed_when_already_rated(startup_env):
    env = startup_env
    env.badges = ["boulder", "cascade"]
    env.db.user_data["rate_this"] = True

    results = env.mod.run_startup_background_checks()
    assert results["needs_rating"] is False


def test_ui_callbacks_apply_first_enemy_and_reset_tracker(startup_env):
    env = startup_env
    results = env.mod.run_startup_background_checks()
    returned = env.mod.run_startup_ui_callbacks(results)

    assert returned is True
    assert env.enemy.update_kwargs["name"] == "Pikachu"
    assert env.enemy.update_kwargs["id"] == 25
    assert env.enemy.update_kwargs["attacks"] == ["thunder-shock"]
    assert env.enemy.update_kwargs["nature"] == "hardy"
    assert env.enemy.current_hp == env.enemy.hp == env.enemy.max_hp == 42
    assert _called(env, "randomize_battle_scene")
    assert env.tracker.pokemon_encounter == 0
    assert not any(env.tracker.multiplier_card_ratings_count.values())


SAVED_ENCOUNTER = {
    "name": "Snorlax",
    "id": 143,
    "level": 40,
    "ability": "thick-fat",
    "type": ["Normal"],
    "base_stats": {"hp": 160, "atk": 110, "def": 65, "spa": 65, "spd": 110, "spe": 30},
    "attacks": ["body-slam"],
    "iv": {"hp": 31},
    "ev": {"hp": 0},
    "nature": "adamant",
    "shiny": True,
    "current_hp": 77,
}


def test_fresh_first_enemy_is_saved(startup_env):
    env = startup_env
    env.mod.run_startup_ui_callbacks(env.mod.run_startup_background_checks())

    saved = env.db.user_data["current_encounter"]
    assert saved["name"] == "Pikachu"
    assert saved["id"] == 25
    assert saved["current_hp"] == 42


def test_saved_encounter_is_resumed_instead_of_rerolled(startup_env):
    env = startup_env
    env.db.user_data["current_encounter"] = dict(SAVED_ENCOUNTER)

    results = env.mod.run_startup_background_checks()
    assert not _called(env, "generate_random_pokemon")
    env.mod.run_startup_ui_callbacks(results)

    assert env.enemy.update_kwargs["name"] == "Snorlax"
    assert env.enemy.update_kwargs["shiny"] is True
    assert env.enemy.update_kwargs["current_hp"] == 77
    assert env.enemy.update_kwargs["volatile_status"] == set()
    assert _called(env, "randomize_battle_scene")
    # A card answered before the boot finished is not part of the first round.
    assert env.tracker.multiplier_card_ratings_count == {
        "again": 0,
        "hard": 0,
        "good": 0,
        "easy": 0,
    }


def test_saved_encounter_from_disabled_generation_is_rerolled(startup_env):
    env = startup_env
    env.db.user_data["current_encounter"] = dict(SAVED_ENCOUNTER)
    env.gen_ok = False

    env.mod.run_startup_ui_callbacks(env.mod.run_startup_background_checks())

    assert _called(env, "generate_random_pokemon")
    assert env.enemy.update_kwargs["name"] == "Pikachu"


def test_ui_callbacks_show_downloader_and_keep_checker_alive(startup_env):
    env = startup_env
    env.folders_exist = False
    env.db.main_pokemon = None
    env.badges = ["boulder", "cascade"]

    results = env.mod.run_startup_background_checks()
    assert results["database_complete"] is False
    assert results["enemy_info"] is None

    returned = env.mod.run_startup_ui_callbacks(results)
    assert returned is False
    assert results["database_complete"] is False

    dialog_calls = _called(env, "show_agreement_and_download_dialog")
    assert len(dialog_calls) == 1
    assert dialog_calls[0][2] == {"force_download": True}
    assert len(FakeCheckFiles.instances) == 1
    assert FakeCheckFiles.instances[0].shown is True
    # The dialog is anchored on the module so it cannot be garbage-collected.
    assert env.mod._file_check_dialog is FakeCheckFiles.instances[0]
    # No enemy, starter, or rating prompt ran on the incomplete path.
    assert env.enemy.update_kwargs is None
    assert _called(env, "generate_random_pokemon") == []
    assert env.starter_window.calls == []
    assert _called(env, "rate_this_addon") == []


def test_ui_callbacks_recheck_assets_after_successful_first_download(
    startup_env, monkeypatch
):
    """After the first sprite download completes, startup must re-check the
    folders instead of reusing the stale pre-download result (#1330)."""
    env = startup_env
    env.folders_exist = False
    env.db.main_pokemon = None
    env.badges = ["boulder", "cascade"]

    def install_sprites(**kwargs):
        env.calls.append(("show_agreement_and_download_dialog", (), kwargs))
        env.folders_exist = True
        return True

    monkeypatch.setattr(env.mod, "show_agreement_and_download_dialog", install_sprites)

    results = env.mod.run_startup_background_checks()
    assert results["database_complete"] is False
    assert results["enemy_info"] is None
    assert results["needs_starter"] is False
    assert results["needs_rating"] is False

    returned = env.mod.run_startup_ui_callbacks(results)

    assert returned is True
    assert results["database_complete"] is True
    assert len(_called(env, "show_agreement_and_download_dialog")) == 1
    assert FakeCheckFiles.instances == []
    assert env.mod._file_check_dialog is None
    # Step 6 (first enemy, starter, rating) ran once assets were in place.
    assert _called(env, "generate_random_pokemon")
    assert env.enemy.update_kwargs["name"] == "Pikachu"
    assert env.starter_window.calls == [("display_starter_pokemon",)]
    assert len(_called(env, "rate_this_addon")) == 1


def test_ui_callbacks_keep_checker_when_download_incomplete_despite_folders(
    startup_env, monkeypatch
):
    """If extraction is cancelled after sprite folders are created, startup
    must not treat the folder-only check as a finished download (#1482)."""
    env = startup_env
    env.folders_exist = False
    env.db.main_pokemon = None
    env.badges = ["boulder", "cascade"]

    def partial_download(**kwargs):
        env.calls.append(("show_agreement_and_download_dialog", (), kwargs))
        env.folders_exist = True
        return False

    monkeypatch.setattr(env.mod, "show_agreement_and_download_dialog", partial_download)

    results = env.mod.run_startup_background_checks()
    returned = env.mod.run_startup_ui_callbacks(results)

    assert returned is False
    assert results["database_complete"] is False
    assert len(_called(env, "show_agreement_and_download_dialog")) == 1
    assert len(FakeCheckFiles.instances) == 1
    assert FakeCheckFiles.instances[0].shown is True
    assert env.mod._file_check_dialog is FakeCheckFiles.instances[0]
    assert env.enemy.update_kwargs is None
    assert _called(env, "generate_random_pokemon") == []
    assert env.starter_window.calls == []
    assert _called(env, "rate_this_addon") == []


def test_ui_callbacks_do_not_recheck_assets_when_already_complete(
    startup_env, monkeypatch
):
    env = startup_env
    asset_checks = 0
    real_check = env.mod._check_assets_background

    def counted_check():
        nonlocal asset_checks
        asset_checks += 1
        return real_check()

    monkeypatch.setattr(env.mod, "_check_assets_background", counted_check)

    results = env.mod.run_startup_background_checks()
    assert asset_checks == 1

    returned = env.mod.run_startup_ui_callbacks(results)
    assert returned is True
    assert asset_checks == 1
    assert _called(env, "show_agreement_and_download_dialog") == []


def test_closing_anki_during_agreement_stops_startup(startup_env, monkeypatch):
    env = startup_env
    env.folders_exist = False

    def close_anki(**kwargs):
        env.main_window_deleted = True

    monkeypatch.setattr(env.mod, "show_agreement_and_download_dialog", close_anki)
    results = env.mod.run_startup_background_checks()
    assert env.mod.run_startup_ui_callbacks(results) is None
    assert FakeCheckFiles.instances == []


def test_backup_error_is_reported_on_the_ui_side(startup_env):
    env = startup_env
    boom = RuntimeError("backup boom")
    env.run_backup_error = boom

    results = env.mod.run_startup_background_checks()
    assert results["backup_error"] is boom
    # Not reported from the background thread...
    assert _called(env, "show_warning_with_traceback") == []

    env.mod.run_startup_ui_callbacks(results)
    warn_calls = _called(env, "show_warning_with_traceback")
    assert len(warn_calls) == 1
    assert warn_calls[0][2]["exception"] is boom


def test_unreadable_settings_are_reported_on_the_ui_side(startup_env, monkeypatch):
    """The player sees 0 cash then, and has to know that it is not gone."""
    env = startup_env
    boom = RuntimeError("database is locked")
    monkeypatch.setattr(env.mod.settings_obj, "load_error", boom)

    env.mod.run_startup_ui_callbacks(env.mod.run_startup_background_checks())

    (warning,) = _called(env, "show_warning_with_traceback")
    assert warning[2]["exception"] is boom
    assert "still in your save" in warning[2]["message"]


def test_unreadable_settings_hold_the_migration_back(startup_env, monkeypatch):
    """It puts config.obf and mypokemon.json away, and the next start needs them to
    find the old settings."""
    env = startup_env
    env.db.migrated = False
    monkeypatch.setattr(env.mod.settings_obj, "load_error", RuntimeError("locked"))

    results = env.mod.run_startup_background_checks()
    assert env.mod.run_startup_ui_callbacks(results) is None

    assert _called(env, "show_migration_dialog_if_needed") == []
    (warning,) = _called(env, "show_warning_with_traceback")
    assert "did not import your old save yet" in warning[2]["message"]


def test_migration_dialog_shown_only_when_not_migrated(startup_env):
    env = startup_env
    env.db.migrated = False

    results = env.mod.run_startup_background_checks()
    assert results["is_migrated"] is False
    env.mod.run_startup_ui_callbacks(results)
    assert len(_called(env, "show_migration_dialog_if_needed")) == 1


@pytest.mark.parametrize("released", [False, True])
def test_successful_migration_refreshes_the_shared_main(
    startup_env, monkeypatch, released
):
    env = startup_env
    env.db.migrated = False
    env.db.pokemon_count, env.db.main_pokemon = 0, None
    results = env.mod.run_startup_background_checks()

    def migrate(*args):
        env.db.pokemon_count = 3
        env.db.main_pokemon = None if released else {"name": "Pikachu"}
        return True

    dialog = sys.modules["Ankimon.pyobj.migration_dialog"]
    monkeypatch.setattr(dialog, "show_migration_dialog_if_needed", migrate)
    refreshed = []
    placeholder = SimpleNamespace(to_dict=lambda: {"level": 5})
    env.main_pokemon.update_stats = lambda **fields: vars(env.main_pokemon).update(
        fields
    )

    def refresh(main):
        refreshed.append(main)
        return (placeholder if released else main), released

    monkeypatch.setitem(
        sys.modules,
        "Ankimon.functions.update_main_pokemon",
        _stub_module(
            "Ankimon.functions.update_main_pokemon",
            update_main_pokemon=refresh,
        ),
    )
    env.mod.run_startup_ui_callbacks(results)
    assert refreshed == [env.main_pokemon]
    assert env.main_pokemon.level == (5 if released else 32)
    assert bool(env.starter_window.calls) is released


@pytest.mark.parametrize("problem", [None, OSError("disk full")])
def test_saved_pokemon_are_repaired_after_the_migration(
    startup_env, monkeypatch, problem
):
    """Building the old PC window did this. Without it Team shows CP from old formulas."""
    env = startup_env
    env.db.migrated = False
    done = []

    def repair():
        done.append("repair")
        if problem:
            raise problem

    monkeypatch.setattr(env.mod, "repair_collection", repair)
    dialog = sys.modules["Ankimon.pyobj.migration_dialog"]
    monkeypatch.setattr(
        dialog,
        "show_migration_dialog_if_needed",
        lambda *args: done.append("migration") or True,
    )
    monkeypatch.setitem(
        sys.modules,
        "Ankimon.functions.update_main_pokemon",
        _stub_module(
            "Ankimon.functions.update_main_pokemon",
            update_main_pokemon=lambda main: (main, False),
        ),
    )
    results = env.mod.run_startup_background_checks()
    assert done == [], "it belongs on the GUI thread"
    # A failure must not cost the player the rest of the boot.
    assert env.mod.run_startup_ui_callbacks(results) is True
    assert done == ["migration", "repair"]
    logged = [call for call in env.calls if "disk full" in str(call)]
    assert bool(logged) == bool(problem)


def test_cancelled_migration_does_not_start_a_new_save(startup_env, monkeypatch):
    env = startup_env
    env.db.migrated = False
    env.db.pokemon_count = 0
    env.db.main_pokemon = None
    results = env.mod.run_startup_background_checks()
    dialog = sys.modules["Ankimon.pyobj.migration_dialog"]
    monkeypatch.setattr(dialog, "show_migration_dialog_if_needed", lambda *args: False)
    assert env.mod.run_startup_ui_callbacks(results) is None
    assert not env.starter_window.calls


def test_developer_archive_backup_is_deferred_until_after_readiness(startup_env):
    env = startup_env
    env.settings.config["misc.developer_mode"] = True

    manager = FakeBackupManager(env.logger, env.settings)
    results = env.mod.run_startup_background_checks(manager)

    assert results["backup_manager"] is manager
    assert manager.create_calls == []
    # No second manager was constructed inside the background half.
    assert FakeBackupManager.instances == [manager]


def test_legacy_archive_migration_does_not_hold_up_startup(startup_env):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event, Lock

    env = startup_env
    migration_started = Event()
    release_migration = Event()
    work_lock = Lock()

    def migrate_archives():
        # The profile-open worker owns this same lock while copying archives.
        with work_lock:
            migration_started.set()
            assert release_migration.wait(5)

    manager = SimpleNamespace(run_profile_backup_tasks=migrate_archives)
    with ThreadPoolExecutor(max_workers=2) as pool:
        migration = pool.submit(manager.run_profile_backup_tasks)
        try:
            assert migration_started.wait(2)
            startup = pool.submit(env.mod.run_startup_background_checks, manager)
            results = startup.result(timeout=2)
            assert results["database_complete"] is True
            assert results["backup_manager"] is manager
            assert not migration.done()
        finally:
            release_migration.set()
            migration.result(timeout=2)


def test_rolling_safety_backup_still_precedes_save_migration(startup_env):
    env = startup_env
    env.db.migrated = False

    results = env.mod.run_startup_background_checks()
    env.mod.run_startup_ui_callbacks(results)

    names = [call[0] for call in env.calls]
    assert names.index("run_backup") < names.index("show_migration_dialog_if_needed")


def test_hot_reload_skips_both_background_backups(startup_env, monkeypatch):
    env = startup_env
    env.settings.config["misc.developer_mode"] = True
    services = sys.modules["Ankimon.services"].services
    monkeypatch.setattr(services, "_is_reloading", True, raising=False)

    manager = FakeBackupManager(env.logger, env.settings)
    results = env.mod.run_startup_background_checks(manager)

    assert results["backup_manager"] is manager
    assert _called(env, "run_backup") == []
    assert manager.create_calls == []
    assert (
        "log",
        "info",
        "Skipping background backups during hot-reload.",
    ) in env.calls
    # The remainder of startup still runs normally.
    assert _called(env, "generate_random_pokemon")
    assert _called(env, "count_items_and_rewrite")


def test_auto_catch_migration_folds_legacy_key_once(startup_env):
    env = startup_env
    env.settings.config["battle.automatic_catch_special"] = False
    # F28's load_config seeds the new keys with defaults before startup runs.
    for key in AUTO_CATCH_KEYS:
        env.settings.config[key] = True

    env.mod.run_startup_background_checks()

    for key in AUTO_CATCH_KEYS:
        assert env.settings.config[key] is False, key
    # Tombstoned: the legacy key is neutralized...
    assert env.settings.config["battle.automatic_catch_special"] is None

    # ...so a second boot (where the DB round-trips None as "None") is a no-op.
    env.settings.config["battle.automatic_catch_special"] = "None"
    env.settings.set_calls.clear()
    env.mod.run_startup_background_checks()
    assert env.settings.set_calls == []


def test_auto_catch_migration_noop_without_legacy_key(startup_env):
    env = startup_env
    for key in AUTO_CATCH_KEYS:
        env.settings.config[key] = True

    env.mod.run_startup_background_checks()
    assert env.settings.set_calls == []
    for key in AUTO_CATCH_KEYS:
        assert env.settings.config[key] is True


def test_auto_catch_migration_coerces_string_toggle(startup_env):
    # A legacy value that survives the config DB layer's str() fallback comes
    # back as the string "True"/"False" — bool("False") is truthy, so the
    # migration must normalize the string form, not fold it verbatim.
    env = startup_env
    for legacy, expected in (
        ("False", False),
        ("True", True),
        ("1", True),
        ("0", False),
    ):
        env.settings.config.clear()
        env.settings.config["battle.automatic_catch_special"] = legacy
        for key in AUTO_CATCH_KEYS:
            env.settings.config[key] = not expected

        env.mod.run_startup_background_checks()

        for key in AUTO_CATCH_KEYS:
            assert env.settings.config[key] is expected, (legacy, key)
        # Every migrated key is a real bool, never the raw string.
        for key in AUTO_CATCH_KEYS:
            assert isinstance(env.settings.config[key], bool), (legacy, key)
        assert env.settings.config["battle.automatic_catch_special"] is None


# ---------------------------------------------------------------------------
# Part B: __init__.py boot ordering + reload-safe review hook (NR-21)
# ---------------------------------------------------------------------------


class SyncQueryOp:
    """The harness QueryOp contract: op off-thread, success on the GUI thread
    — here synchronous, so a test observes the full boot deterministically."""

    instances = []

    def __init__(self, *, parent=None, op=None, success=None):
        type(self).instances.append(self)
        self._op = op
        self._success = success
        self._failure = None
        self.without_collection_called = False

    def failure(self, cb):
        # Model aqt.operations.QueryOp.failure: on-op-exception callback.
        self._failure = cb
        return self

    def without_collection(self):
        self.without_collection_called = True
        return self

    def run_in_background(self):
        try:
            result = self._op(None) if self._op else None
        except Exception as exc:
            if self._failure:
                self._failure(exc)
            return None
        if self._success:
            self._success(result)
        return result


def _fresh_services(monkeypatch):
    spec = importlib.util.spec_from_file_location(
        "Ankimon.services", _src / "Ankimon" / "services.py"
    )
    mod = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "Ankimon.services", mod)
    spec.loader.exec_module(mod)
    return mod.services


@pytest.fixture
def boot_env(monkeypatch):
    """Stub every __init__.py collaborator; exec_init() runs the real boot."""
    SyncQueryOp.instances = []
    calls = []
    timers = []

    def rec(name, result=None):
        def _f(*args, **kwargs):
            calls.append((name, args, kwargs))
            return result

        return _f

    FakeBackupManager.instances = []

    services = _fresh_services(monkeypatch)

    settings = FakeSettings(
        {
            "misc.YouShallNotPass_Ankimon_News": False,
            "misc.ssh": True,
            "controls.key_for_opening_closing_ankimon": "Ctrl+Shift+P",
            "controls.catch_key": "6",
            "controls.defeat_key": "5",
            "controls.pokemon_buttons": True,
        }
    )
    logger = FakeLogger(calls)
    tracker = FakeTracker(calls)

    hooks = SimpleNamespace(reviewer_did_answer_card=[])
    mw = SimpleNamespace(
        col=object(),
        progress=SimpleNamespace(busy=lambda: False),
        addonManager=SimpleNamespace(
            setWebExports=rec("setWebExports"),
            addonFromModule=lambda name: "ankimon",
        ),
    )
    aqt_stub = _stub_module(
        "aqt",
        mw=mw,
        gui_hooks=hooks,
        reviewer=SimpleNamespace(Reviewer=type("Reviewer", (), {})),
    )
    monkeypatch.setitem(sys.modules, "aqt", aqt_stub)
    # Whatever Anki is installed. What older ones need is in test_older_anki.py.
    monkeypatch.setitem(
        sys.modules, "anki.buildinfo", _stub_module("anki.buildinfo", version="26.11")
    )
    monkeypatch.setitem(
        sys.modules,
        "aqt.qt",
        _stub_module(
            "aqt.qt",
            QApplication=SimpleNamespace(activeModalWidget=lambda: None),
            QTimer=SimpleNamespace(singleShot=lambda ms, cb: timers.append(cb)),
        ),
    )
    monkeypatch.setattr(
        FakeBackupManager,
        "schedule_profile_backup_tasks",
        lambda self: calls.append(("schedule_profile_backup_tasks", (), {})),
        raising=False,
    )

    webview_hook = []
    monkeypatch.setitem(
        sys.modules,
        "aqt.gui_hooks",
        _stub_module("aqt.gui_hooks", webview_will_set_content=webview_hook),
    )
    monkeypatch.setitem(
        sys.modules,
        "aqt.webview",
        _stub_module("aqt.webview", WebContent=type("WebContent", (), {})),
    )
    monkeypatch.setitem(
        sys.modules,
        "aqt.operations",
        _stub_module("aqt.operations", QueryOp=SyncQueryOp),
    )

    background_results = {
        "backup_error": None,
        "backup_manager": None,
        "is_migrated": True,
        "collected_pokemon_ids": {10, 20},
        "database_complete": True,
        "enemy_info": ENEMY_INFO,
        "needs_starter": False,
        "needs_rating": False,
    }

    def run_startup_background_checks(backup_manager=None):
        calls.append(("run_startup_background_checks", (backup_manager,), {}))
        results = dict(background_results)
        results["backup_manager"] = backup_manager
        return results

    def run_startup_ui_callbacks(results):
        calls.append(("run_startup_ui_callbacks", (results,), {}))
        return results["database_complete"]

    singletons = _stub_module(
        "Ankimon.singletons",
        settings_obj=settings,
        logger=logger,
        translator=SimpleNamespace(translate=lambda key: key),
        ankimon_tracker_obj=tracker,
        shop_manager=SimpleNamespace(),
        trainer_card=SimpleNamespace(),
        settings_window=object(),
        test_window=object(),
        achievement_bag=object(),
        ankimon_tracker_window=object(),
        pokedex_window=object(),
        eff_chart=object(),
        gen_id_chart=object(),
        license=object(),
        credits=object(),
        item_window=object(),
        version_dialog=object(),
        nature_chart=object(),
    )

    stubs = {
        "Ankimon.resources": _stub_module(
            "Ankimon.resources",
            ensure_ankimon_infrastructure=rec("ensure_ankimon_infrastructure"),
            user_path="user_path",
            addon_dir=_src / "Ankimon",
        ),
        "Ankimon.singletons": singletons,
        "Ankimon.functions.url_functions": _stub_module(
            "Ankimon.functions.url_functions",
            open_team_builder=rec("open_team_builder"),
            rate_addon_url=rec("rate_addon_url"),
            report_bug=rec("report_bug"),
            join_discord_url=rec("join_discord_url"),
            open_leaderboard_url=rec("open_leaderboard_url"),
        ),
        "Ankimon.functions.pokemon_showdown_functions": _stub_module(
            "Ankimon.functions.pokemon_showdown_functions",
            export_to_pkmn_showdown=rec("export_to_pkmn_showdown"),
            export_all_pkmn_showdown=rec("export_all_pkmn_showdown"),
            flex_pokemon_collection=rec("flex_pokemon_collection"),
        ),
        "Ankimon.utils": _stub_module(
            "Ankimon.utils",
            test_online_connectivity=rec("test_online_connectivity", True),
            is_dev_mode=rec("is_dev_mode", False),
        ),
        "PyQt6.QtGui": _stub_module(
            "PyQt6.QtGui",
            QKeySequence=lambda *args: None,
            QShortcut=lambda *args, **kwargs: SimpleNamespace(
                activated=SimpleNamespace(connect=rec("QShortcut.activated.connect")),
                setEnabled=rec("QShortcut.setEnabled"),
            ),
        ),
        "Ankimon.menu_buttons": _stub_module(
            "Ankimon.menu_buttons",
            create_menu_actions=rec("create_menu_actions"),
        ),
        "Ankimon.hooks": _stub_module("Ankimon.hooks", setupHooks=rec("setupHooks")),
        "Ankimon.pyobj.error_handler": _stub_module(
            "Ankimon.pyobj.error_handler",
            show_warning_with_traceback=rec("show_warning_with_traceback"),
        ),
        "Ankimon.pyobj.backup_manager": _stub_module(
            "Ankimon.pyobj.backup_manager", BackupManager=FakeBackupManager
        ),
        "Ankimon.events": _stub_module(
            "Ankimon.events", events=SimpleNamespace(emit=rec("events.emit"))
        ),
        "Ankimon.gui_classes.overview_team": _stub_module(
            "Ankimon.gui_classes.overview_team",
            register_overview_hooks=rec("register_overview_hooks"),
        ),
        "Ankimon.card_hooks": _stub_module(
            "Ankimon.card_hooks",
            register_card_hooks=rec("register_card_hooks"),
        ),
        "Ankimon.changelog": _stub_module(
            "Ankimon.changelog",
            check_and_show_changelog=rec("check_and_show_changelog"),
            open_help_window=rec("open_help_window"),
            schedule_branch_update_check=rec("schedule_branch_update_check"),
        ),
        "Ankimon.hook_registry": _stub_module(
            "Ankimon.hook_registry",
            CatchPokemonHook=rec("CatchPokemonHook"),
            DefeatPokemonHook=rec("DefeatPokemonHook"),
            add_catch_pokemon_hook=rec("add_catch_pokemon_hook"),
            add_defeat_pokemon_hook=rec("add_defeat_pokemon_hook"),
        ),
        "Ankimon.profile_hooks": _stub_module(
            "Ankimon.profile_hooks",
            register_profile_hooks=rec("register_profile_hooks"),
        ),
        "Ankimon.reviewer_ui": _stub_module(
            "Ankimon.reviewer_ui",
            setup_reviewer_ui=rec("setup_reviewer_ui"),
            set_collected_ids=rec("set_collected_ids"),
        ),
        "Ankimon.discord_integration": _stub_module(
            "Ankimon.discord_integration",
            setup_discord_hooks=rec("setup_discord_hooks"),
        ),
        "Ankimon.startup": _stub_module(
            "Ankimon.startup",
            run_startup_background_checks=run_startup_background_checks,
            run_startup_ui_callbacks=run_startup_ui_callbacks,
        ),
    }
    for name, mod in stubs.items():
        monkeypatch.setitem(sys.modules, name, mod)

    # `from .battle_loop import on_review_card` needs a real-looking module.
    def on_review_card(*args, **kwargs):
        calls.append(("on_review_card", args, kwargs))

    monkeypatch.setitem(
        sys.modules,
        "Ankimon.battle_loop",
        _stub_module(
            "Ankimon.battle_loop",
            on_review_card=on_review_card,
            init_battle_state=rec("init_battle_state"),
        ),
    )

    # `from .gui_classes.overview_team import register_overview_hooks` resolves
    # the submodule (stubbed above) via this parent package.
    gui_classes_pkg = _stub_module("Ankimon.gui_classes")
    gui_classes_pkg.overview_team = stubs["Ankimon.gui_classes.overview_team"]
    monkeypatch.setitem(sys.modules, "Ankimon.gui_classes", gui_classes_pkg)

    def exec_init(drain=True):
        sys.modules.pop("Ankimon", None)
        spec = importlib.util.spec_from_file_location(
            "Ankimon",
            _src / "Ankimon" / "__init__.py",
            submodule_search_locations=[str(_src / "Ankimon")],
        )
        mod = importlib.util.module_from_spec(spec)
        sys.modules["Ankimon"] = mod
        spec.loader.exec_module(mod)
        if drain:
            while timers:
                timers.pop(0)()
        return mod

    return SimpleNamespace(
        calls=calls,
        services=services,
        settings=settings,
        hooks=hooks,
        singletons=singletons,
        exec_init=exec_init,
        mw=mw,
        timers=timers,
    )


def _names(env):
    return [c[0] for c in env.calls]


def _first(env, name):
    for c in env.calls:
        if c[0] == name:
            return c
    raise AssertionError(f"{name} was never called")


def test_boot_fills_the_gaps_of_an_older_anki_first(boot_env, monkeypatch):
    """Without them, the boot ends at its first QueryOp in Anki 2.1.66."""
    version = _stub_module("anki.buildinfo", version="2.1.66")
    monkeypatch.setitem(sys.modules, "anki.buildinfo", version)
    monkeypatch.delattr(SyncQueryOp, "without_collection")
    log = logging.getLogger("Ankimon")
    monkeypatch.setattr(log, "handlers", log.handlers[:])
    monkeypatch.setattr(log, "propagate", log.propagate)
    boot_env.exec_init()
    assert "create_menu_actions" in _names(boot_env)


def test_boot_ordering_background_then_ui_then_menu(boot_env):
    boot_env.exec_init()
    names = _names(boot_env)

    # Module-scope registrations happen BEFORE the async boot starts, so a
    # profileLoaded/profile_did_open fired mid-boot can never be missed.
    assert names.index("register_profile_hooks") < names.index(
        "run_startup_background_checks"
    )
    assert names.index("register_card_hooks") < names.index(
        "run_startup_background_checks"
    )
    # Background half -> UI half -> menu, in order.
    assert (
        names.index("run_startup_background_checks")
        < names.index("run_startup_ui_callbacks")
        < names.index("create_menu_actions")
    )
    # The QueryOp ran collection-free.
    assert len(SyncQueryOp.instances) == 1
    assert SyncQueryOp.instances[0].without_collection_called is True
    assert boot_env.services._startup_in_progress is False
    assert boot_env.services._is_reloading is False


def test_startup_failure_clears_reload_lifecycle_flags(boot_env):
    observed_startup_flags = []

    def fail_background_startup(backup_manager=None):
        observed_startup_flags.append(boot_env.services._startup_in_progress)
        raise RuntimeError("startup boom")

    sys.modules[
        "Ankimon.startup"
    ].run_startup_background_checks = fail_background_startup
    boot_env.services._is_reloading = True

    boot_env.exec_init()

    assert observed_startup_flags == [True]
    assert boot_env.services._startup_in_progress is False
    assert boot_env.services._is_reloading is False


def test_startup_ui_waits_for_anki_sync_without_opening_review_gate(boot_env):
    boot_env.mw.progress.busy = lambda: True
    boot_env.exec_init(drain=False)
    boot_env.timers.pop(0)()
    assert "run_startup_background_checks" in _names(boot_env)
    assert "run_startup_ui_callbacks" not in _names(boot_env)
    assert boot_env.services.startup_finished is False
    assert boot_env.services._startup_ui_pending is True
    boot_env.mw.progress.busy = lambda: False
    boot_env.timers.pop(0)()
    assert _names(boot_env).count("run_startup_ui_callbacks") == 1
    assert boot_env.services.startup_finished is True
    assert boot_env.services._startup_in_progress is False
    assert boot_env.services._startup_ui_pending is False


def test_teardown_drops_pending_startup_ui_and_clears_flags(boot_env):
    boot_env.exec_init(drain=False)
    from Ankimon.background_ops import cancel_pending_callbacks

    cancel_pending_callbacks()
    boot_env.timers.pop(0)()
    assert "run_startup_ui_callbacks" not in _names(boot_env)
    assert boot_env.services._startup_in_progress is False
    assert boot_env.services._startup_ui_pending is False
    assert boot_env.services.startup_finished is False


def test_addon_startup_survives_profile_close_while_waiting_for_idle(boot_env):
    boot_env.exec_init(drain=False)
    boot_env.mw.col = None
    boot_env.timers.pop(0)()
    assert boot_env.services.startup_finished is False
    assert boot_env.services._startup_ui_pending is True
    boot_env.mw.col = object()
    boot_env.timers.pop(0)()
    assert boot_env.services.startup_finished is True
    assert boot_env.services._startup_in_progress is False


def test_startup_on_anki_2166_submits_once_and_finishes(boot_env, monkeypatch):
    from concurrent.futures import Future

    submissions = []

    class LegacyTaskman:
        def run_in_background(self, task, on_done=None, args=None):
            submissions.append(task)
            future = Future()
            future.set_result(task())
            on_done(future)

    monkeypatch.setattr(
        sys.modules["aqt.operations"], "QueryOp", type("QueryOp", (), {})
    )
    boot_env.mw.taskman = LegacyTaskman()
    boot_env.exec_init()
    assert len(submissions) == 1
    assert boot_env.services.startup_finished is True


def test_success_callback_failure_clears_reload_lifecycle_flags(boot_env):
    """QueryOp routes only *op* exceptions to .failure(); a raising success
    callback propagates instead, so the flag reset has to be a finally."""

    observed = []

    def fail_ui_startup(results):
        observed.append(
            (
                boot_env.services._startup_in_progress,
                boot_env.services._is_reloading,
            )
        )
        raise RuntimeError("qt half boom")

    sys.modules["Ankimon.startup"].run_startup_ui_callbacks = fail_ui_startup
    boot_env.services._is_reloading = True

    with pytest.raises(RuntimeError, match="qt half boom"):
        boot_env.exec_init()

    # Pin the *transition*: both flags were still set when the callback blew
    # up, so the final False below can only come from the finally.
    assert observed == [(True, True)]
    # Left set, restart_ankimon() would block on _startup_in_progress until its
    # timeout on every later Ctrl+Shift+R, and backups would stay suppressed.
    assert boot_env.services._startup_in_progress is False
    assert boot_env.services._is_reloading is False


def test_unschedulable_queryop_clears_reload_lifecycle_flags(boot_env):
    """If run_in_background() raises, neither callback ever runs."""
    real_run_in_background = SyncQueryOp.run_in_background
    observed = []

    def fail_to_schedule(self):
        observed.append(
            (
                boot_env.services._startup_in_progress,
                boot_env.services._is_reloading,
            )
        )
        raise RuntimeError("taskman gone")

    SyncQueryOp.run_in_background = fail_to_schedule
    boot_env.services._is_reloading = True
    try:
        with pytest.raises(RuntimeError, match="taskman gone"):
            boot_env.exec_init()
    finally:
        SyncQueryOp.run_in_background = real_run_in_background

    assert observed == [(True, True)]
    assert boot_env.services._startup_in_progress is False
    assert boot_env.services._is_reloading is False


def test_services_declares_and_resets_the_hot_reload_flags(boot_env):
    """The registry is what survives _purge_addon_modules, so the hot-reload
    flags have to live there and come back false on a profile-level reset."""
    services = boot_env.services
    for attr in ("_startup_in_progress", "_is_reloading", "_reload_in_progress"):
        assert getattr(services, attr) is False
        setattr(services, attr, True)

    services.reset()

    for attr in ("_startup_in_progress", "_is_reloading", "_reload_in_progress"):
        assert getattr(services, attr) is False


def test_changelog_keeps_real_connectivity(boot_env):
    """exp stubbed online_connectivity=False and dropped the changelog call;
    the port must keep both on the REAL connectivity result."""
    boot_env.exec_init()

    changelog = _first(boot_env, "check_and_show_changelog")
    # (online_connectivity, ssh, no_more_news) — connectivity is the real
    # test_online_connectivity() result (stubbed True), NOT a False stub.
    assert changelog[1] == (True, True, False)

    branch_check = _first(boot_env, "schedule_branch_update_check")
    assert branch_check[1] == (True, True)


def test_menu_gets_base_call_shape_no_none_placeholders(boot_env):
    mod = boot_env.exec_init()

    menu = _first(boot_env, "create_menu_actions")
    args = menu[1]
    assert len(args) == 29
    # exp passed 11 None placeholders; the port passes base's real objects.
    assert not any(arg is None for arg in args)
    assert args[0] is True  # database_complete
    assert args[1] is boot_env.singletons.item_window
    assert args[2] is boot_env.singletons.test_window
    assert args[-1] is mod.backup_manager


def test_reviewer_ui_called_with_base_three_arg_signature(boot_env):
    boot_env.exec_init()

    setup = _first(boot_env, "setup_reviewer_ui")
    assert setup[1] == ("6", "5", True)
    assert setup[2] == {}


def test_collected_ids_shared_by_identity_across_consumers(boot_env):
    mod = boot_env.exec_init()

    profile = _first(boot_env, "register_profile_hooks")
    battle = _first(boot_env, "init_battle_state")
    reviewer = _first(boot_env, "set_collected_ids")

    # One live set object everywhere...
    assert profile[1][6] is mod.collected_pokemon_ids
    assert battle[1][0] is mod.collected_pokemon_ids
    assert reviewer[1][0] is mod.collected_pokemon_ids
    # ...filled in place by the async boot's results.
    assert mod.collected_pokemon_ids == {10, 20}

    # The background half received the module's own BackupManager.
    background = _first(boot_env, "run_startup_background_checks")
    assert background[1][0] is mod.backup_manager


def test_startup_finished_flag_gates_the_review_hook(boot_env):
    boot_env.exec_init()

    # The synchronous QueryOp completed the boot during exec.
    assert getattr(boot_env.services, "startup_finished") is True

    handlers = boot_env.hooks.reviewer_did_answer_card
    assert len(handlers) == 1
    handler = handlers[0]

    # Gate closed: the review is dropped before the boot finishes.
    setattr(boot_env.services, "startup_finished", False)
    handler("reviewer", "card", 3)
    assert [c for c in boot_env.calls if c[0] == "on_review_card"] == []

    # Gate open: the review reaches the battle loop.
    setattr(boot_env.services, "startup_finished", True)
    handler("reviewer", "card", 3)
    forwarded = [c for c in boot_env.calls if c[0] == "on_review_card"]
    assert len(forwarded) == 1
    assert forwarded[0][1] == ("reviewer", "card", 3)


def test_double_boot_does_not_stack_review_handlers(boot_env):
    """NR-21: a re-execution of __init__ (add-on reload) must swap the
    reviewer_did_answer_card handler, not append a second one."""
    boot_env.exec_init()
    assert len(boot_env.hooks.reviewer_did_answer_card) == 1
    first_handler = boot_env.hooks.reviewer_did_answer_card[0]

    mod2 = boot_env.exec_init()

    handlers = boot_env.hooks.reviewer_did_answer_card
    assert len(handlers) == 1, "reload must not stack review handlers"
    assert handlers[0] is not first_handler
    assert handlers[0] is mod2._on_review_card_gated


def _anki_offers(env):
    """Boot with an add-on manager that finds an update for every add-on."""
    env.mw.addonManager.get_updated_addons = list
    env.mw.pm = SimpleNamespace(set_last_addon_update_check=lambda secs: None)
    env.mw.maybe_check_for_addon_updates = lambda: env.calls.append(
        ("anki_checks_again", (), {})
    )
    return lambda *names: [
        update.id
        for update in env.mw.addonManager.get_updated_addons(
            [SimpleNamespace(id=name) for name in names]
        )
    ]


def _delayed_boot(env, monkeypatch):
    """Boot as with AnkiSync: the import only returns what starts Ankimon later."""
    waiting = []
    monkeypatch.setitem(
        sys.modules,
        "Ankimon.pyobj.sync_startup",
        _stub_module(
            "Ankimon.pyobj.sync_startup",
            start_after_sync=lambda mw, hooks, folder, start: waiting.append(start),
        ),
    )
    monkeypatch.setattr(
        sys.modules["Ankimon.changelog"],
        "schedule_branch_update_check",
        lambda *args: lambda: None,
    )
    monkeypatch.setattr(
        sys.modules["Ankimon.profile_hooks"], "register_profile_hooks", lambda *args: []
    )
    env.exec_init()
    return waiting[0]


def test_boot_leaves_ankimon_out_of_anki_updates(boot_env):
    offered = _anki_offers(boot_env)
    boot_env.services.settings = boot_env.settings
    boot_env.exec_init()
    assert offered("ankimon", "other") == ["other"]


def test_delayed_boot_repeats_the_check_that_anki_did_before_it(boot_env, monkeypatch):
    offered = _anki_offers(boot_env)
    start = _delayed_boot(boot_env, monkeypatch)
    assert offered("ankimon") == []

    boot_env.settings.config["misc.ankiweb_updates"] = True
    boot_env.services.settings = boot_env.settings
    start(profile_open=True)
    assert _names(boot_env).count("anki_checks_again") == 1
    assert offered("ankimon") == ["ankimon"]


# Where a version can break: at once, in the background, or in the windows.
BROKEN = [
    ("Ankimon.card_hooks", "register_card_hooks"),
    ("Ankimon.startup", "run_startup_background_checks"),
    ("Ankimon.startup", "run_startup_ui_callbacks"),
]


@pytest.mark.parametrize("module, function", BROKEN)
def test_anki_still_offers_a_fix_when_ankimon_cannot_start(
    boot_env, monkeypatch, module, function
):
    offered = _anki_offers(boot_env)
    monkeypatch.setattr(sys.modules[module], function, lambda *args: 1 / 0)
    try:
        boot_env.exec_init()
    except ZeroDivisionError:
        pass
    assert offered("ankimon", "other") == ["ankimon", "other"]


@pytest.mark.parametrize("module, function", BROKEN)
def test_anki_still_offers_a_fix_when_a_delayed_start_fails(
    boot_env, monkeypatch, module, function
):
    offered = _anki_offers(boot_env)
    monkeypatch.setattr(sys.modules[module], function, lambda *args: 1 / 0)
    start = _delayed_boot(boot_env, monkeypatch)
    assert offered("ankimon") == []
    try:
        start(profile_open=True)
        while boot_env.timers:
            boot_env.timers.pop(0)()
    except ZeroDivisionError:
        pass
    assert _names(boot_env).count("anki_checks_again") == 1
    assert offered("ankimon") == ["ankimon"]


def test_anki_still_offers_a_fix_when_a_delayed_start_cannot_open_the_save(
    boot_env, monkeypatch
):
    from Ankimon.save_import import ImportUnsafeToOpenError

    def refuse(name):
        raise ImportUnsafeToOpenError("not safe to open")

    singletons = _stub_module("Ankimon.singletons")
    singletons.__getattr__ = refuse
    monkeypatch.setitem(sys.modules, "Ankimon.singletons", singletons)
    monkeypatch.setitem(
        sys.modules,
        "aqt.addons",
        _stub_module("aqt.addons", AbortAddonImport=Exception),
    )
    offered = _anki_offers(boot_env)
    start = _delayed_boot(boot_env, monkeypatch)
    assert offered("ankimon") == []
    start(profile_open=True)
    assert _names(boot_env).count("anki_checks_again") == 1
    assert offered("ankimon") == ["ankimon"]


@pytest.mark.parametrize("delayed", [False, True])
def test_missing_engine_offers_repair_before_game_initialization(
    boot_env, tmp_path, monkeypatch, delayed
):
    class AbortAddonImport(Exception):
        pass

    warnings = []
    monkeypatch.setattr(sys.modules["Ankimon.resources"], "addon_dir", tmp_path)
    monkeypatch.setitem(
        sys.modules,
        "aqt.addons",
        _stub_module("aqt.addons", AbortAddonImport=AbortAddonImport),
    )
    monkeypatch.setattr(
        sys.modules["aqt"],
        "utils",
        SimpleNamespace(showWarning=warnings.append),
        raising=False,
    )
    offered = _anki_offers(boot_env)
    if delayed:
        start = _delayed_boot(boot_env, monkeypatch)
        start(profile_open=True)
    else:
        with pytest.raises(AbortAddonImport):
            boot_env.exec_init()
    while boot_env.timers:
        boot_env.timers.pop(0)()
    assert len(warnings) == 1
    assert "Ankimon.ankiaddon" in warnings[0] and "Install from file" in warnings[0]
    assert "register_card_hooks" not in _names(boot_env)
    assert "run_startup_background_checks" not in _names(boot_env)
    assert offered("ankimon") == ["ankimon"]
