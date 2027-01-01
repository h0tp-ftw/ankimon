"""Regression tests for lifetime encounter/defeat counter isolation (#1205)."""

import sys
import threading
import types
from pathlib import Path
from unittest.mock import MagicMock

import pytest

_SRC = Path(__file__).resolve().parent.parent / "src"

for _name in (
    "aqt",
    "aqt.qt",
    "aqt.utils",
    "aqt.gui_hooks",
    "aqt.operations",
    "aqt.theme",
    "aqt.sound",
    "aqt.webview",
    "aqt.main",
    "anki",
    "anki.hooks",
    "anki.collection",
    "anki.utils",
    "PyQt6",
    "PyQt6.QtGui",
    "PyQt6.QtWidgets",
    "PyQt6.QtCore",
    "PyQt6.QtWebChannel",
    "PyQt6.QtWebEngineWidgets",
):
    sys.modules.setdefault(_name, MagicMock())

if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from Ankimon import utils  # noqa: E402
from Ankimon.functions import encounter_functions as ef  # noqa: E402
from Ankimon.functions import mobile_sync as ms  # noqa: E402
from Ankimon.pyobj.database_manager import AnkimonDB  # noqa: E402
from Ankimon.services import services  # noqa: E402


class _Logger:
    def log(self, *args, **kwargs):
        pass

    def game_log(self, *args, **kwargs):
        pass

    def log_and_showinfo(self, *args, **kwargs):
        pass


class _Settings:
    def __init__(self, data=None):
        self.data = dict(data or {})

    def get(self, key, default=None):
        return self.data.get(key, default)

    def set(self, key, value):
        self.data[key] = value


def _make_pokemon_dict(individual_id="MAIN-1", level=5):
    return {
        "name": "Pikachu",
        "nickname": None,
        "id": 25,
        "level": level,
        "xp": 0,
        "gender": "M",
        "ability": "static",
        "type": ["Electric"],
        "base_stats": {"hp": 35, "atk": 55, "def": 40, "spa": 50, "spd": 50, "spe": 90},
        "stats": {"hp": 20, "atk": 12, "def": 10, "spa": 11, "spd": 11, "spe": 16},
        "ev": {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
        "iv": {"hp": 15, "atk": 15, "def": 15, "spa": 15, "spd": 15, "spe": 15},
        "attacks": ["thundershock"],
        "base_experience": 112,
        "growth_rate": "medium-fast",
        "current_hp": 20,
        "friendship": 70,
        "pokemon_defeated": 0,
        "shiny": False,
        "captured_date": "2026-01-01",
        "individual_id": individual_id,
        "everstone": False,
        "held_item": None,
    }


def _make_live_main(individual_id="MAIN-1", level=5):
    return types.SimpleNamespace(
        name="Pikachu",
        display_name="Pikachu",
        id=25,
        level=level,
        xp=0,
        growth_rate="medium-fast",
        individual_id=individual_id,
        everstone=False,
        friendship=70,
        stats={"hp": 20, "atk": 12, "def": 10, "spa": 11, "spd": 11, "spe": 16},
        ev={"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
        hp=20,
        current_hp=20,
        max_hp=20,
        held_item=None,
        pokemon_defeated=0,
        attacks=["thundershock"],
        evolution_rejected=False,
        volatile_status=set(),
        invalidate_cp_cache=lambda: None,
        update_stats=lambda: None,
    )


def _make_enemy():
    enemy = types.SimpleNamespace(
        name="Rattata",
        display_name="Rattata",
        id=19,
        level=4,
        tier="Normal",
        shiny=False,
        hp=15,
        current_hp=15,
        max_hp=15,
        ev_yield={"spe": 1},
    )

    def update_stats(**kwargs):
        for k, v in kwargs.items():
            setattr(enemy, k, v)

    enemy.update_stats = update_stats
    enemy.calculate_max_hp = lambda: 15
    return enemy


@pytest.fixture
def counter_env(tmp_path, monkeypatch):
    db = AnkimonDB(_Logger(), db_path=str(tmp_path / "ankimon.db"))
    db.save_main_pokemon(_make_pokemon_dict())
    settings = _Settings(
        {
            "battle.smart_battle": False,
            "gui.pop_up_dialog_message_on_encounter": False,
            "gui.pop_up_dialog_message_on_defeat": False,
        }
    )
    card = types.SimpleNamespace(total_encounters=0, total_defeated=0)
    logger = _Logger()
    main = _make_live_main()
    enemy = _make_enemy()
    tracker = types.SimpleNamespace(
        faint_processed=False,
        caught=0,
        flee_requested=False,
        randomize_battle_scene=lambda: None,
    )

    monkeypatch.setattr(services, "db", db, raising=False)
    monkeypatch.setattr(services, "settings", settings, raising=False)
    monkeypatch.setattr(services, "logger", logger, raising=False)
    monkeypatch.setattr(services, "trainer_card", card, raising=False)
    monkeypatch.setattr(services, "main_pokemon", main, raising=False)

    monkeypatch.setattr(ef, "settings_obj", settings, raising=False)
    monkeypatch.setattr(ef, "trainer_card", card, raising=False)
    monkeypatch.setattr(ef, "main_pokemon", main, raising=False)
    monkeypatch.setattr(
        ef,
        "translator",
        types.SimpleNamespace(translate=lambda key, **kw: key),
        raising=False,
    )
    monkeypatch.setattr(ef, "clear_auto_battle_override", lambda: None)
    monkeypatch.setattr(ef, "save_current_encounter", lambda *a, **k: None)
    monkeypatch.setattr(ef, "check_for_badge", lambda *a, **k: True)
    monkeypatch.setattr(ef, "check_evolution_for_pokemon", lambda *a, **k: None)
    monkeypatch.setattr(ef, "check_friendship_evolution_for_pokemon", lambda *a, **k: None)
    monkeypatch.setattr(ef, "show_message", lambda *a, **k: None)
    monkeypatch.setattr(ef, "show_battle_info", lambda *a, **k: None)
    monkeypatch.setattr(
        ef,
        "generate_random_pokemon",
        lambda *a, **k: (
            "Rattata",
            19,
            4,
            "runaway",
            ["Normal"],
            {"hp": 30, "atk": 56, "def": 35, "spa": 25, "spd": 35, "spe": 72},
            ["tackle"],
            51,
            "medium-fast",
            {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
            {"hp": 10, "atk": 10, "def": 10, "spa": 10, "spd": 10, "spe": 10},
            "M",
            "fighting",
            {"hp": 15, "atk": 10, "def": 10, "spa": 10, "spd": 10, "spe": 10},
            "Normal",
            {"spe": 1},
            False,
            "Hardy",
        ),
    )
    try:
        yield types.SimpleNamespace(
            db=db,
            settings=settings,
            card=card,
            logger=logger,
            main=main,
            enemy=enemy,
            tracker=tracker,
        )
    finally:
        db.close()


def _complete_desktop_battle(env):
    ef.new_pokemon(env.enemy, None, env.tracker, None)
    ef.save_main_pokemon_progress(
        env.main, env.enemy, 10, {}, env.logger, None
    )


def test_desktop_battle_counts_while_mobile_mirror_sync_pending(
    counter_env, monkeypatch
):
    """A desktop encounter and defeat completing while mobile mirror sync runs
    must still increment total_encounters and total_defeated."""
    env = counter_env
    mirror_pending = threading.Event()
    allow_mirror_done = threading.Event()
    worker_errors = []
    orig_flush = env.db.flush_deferred_mirror_sync

    def blocking_flush():
        mirror_pending.set()
        assert allow_mirror_done.wait(5), "desktop battle never finished"
        orig_flush()

    monkeypatch.setattr(env.db, "flush_deferred_mirror_sync", blocking_flush)

    def mobile_worker():
        try:
            with ms.mobile_sync_guard(), ms._mobile_transaction(env.db, kind="bulk") as (
                conn,
                _capture,
            ):
                ms._record_mobile_lifetime_stats(
                    env.db, env.card, encounters=2, defeated=1, after_commit=None, conn=conn
                )
        except BaseException as exc:
            worker_errors.append(exc)

    worker = threading.Thread(target=mobile_worker)
    worker.start()
    try:
        assert mirror_pending.wait(5), "mobile worker never reached mirror sync"
        assert not getattr(utils, "in_bulk_resolve", False)
        _complete_desktop_battle(env)
    finally:
        allow_mirror_done.set()
        worker.join(timeout=5)

    assert not worker_errors
    assert env.db.get_total_encounters() == 3
    assert env.db.get_total_defeated() == 2
    assert env.card.total_encounters == 3
    assert env.card.total_defeated == 2


def test_desktop_battle_ignores_global_in_bulk_resolve_flag(counter_env, monkeypatch):
    """A worker holding utils.in_bulk_resolve must not suppress desktop counters
    on the main thread's connection."""
    env = counter_env
    monkeypatch.setattr(utils, "in_bulk_resolve", True, raising=False)

    _complete_desktop_battle(env)

    assert env.db.get_total_encounters() == 1
    assert env.db.get_total_defeated() == 1
    assert env.card.total_encounters == 1
    assert env.card.total_defeated == 1


def test_mobile_transaction_suppresses_counters_only_inside_primary_txn(
    counter_env, monkeypatch
):
    """Counter suppression applies only while the current connection is inside
    the primary _mobile_transaction block, never during flush_deferred_mirror_sync."""
    env = counter_env
    observed_during_flush = []
    orig_flush = env.db.flush_deferred_mirror_sync

    def flush_with_desktop_battle():
        observed_during_flush.append(ef._in_mobile_transaction(env.db))
        _complete_desktop_battle(env)
        orig_flush()

    monkeypatch.setattr(env.db, "flush_deferred_mirror_sync", flush_with_desktop_battle)

    with ms.mobile_sync_guard(), ms._mobile_transaction(env.db):
        assert ef._in_mobile_transaction(env.db) is True
        # Inside the active mobile transaction, desktop helpers must not increment.
        _complete_desktop_battle(env)
        assert env.db.get_total_encounters() == 0
        assert env.db.get_total_defeated() == 0

    assert observed_during_flush == [False]
    assert ef._in_mobile_transaction(env.db) is False
    assert env.db.get_total_encounters() == 1
    assert env.db.get_total_defeated() == 1
