"""Qt regression tests for ``Ankimon.pyobj.ankimon_tracker_window`` (#1346)."""

import importlib
import sys
import types
from pathlib import Path
from unittest.mock import MagicMock

import pytest

pytest.importorskip("PyQt6")

_MODULE_NAME = "Ankimon.pyobj.ankimon_tracker_window"
_SRC = Path(__file__).parent.parent / "src"


class _FakePokemon:
    def __init__(self, name, stats):
        self.name = name
        self._stats = stats

    def get_stats(self):
        return dict(self._stats)


class _FakeTracker:
    def __init__(self):
        self.main_pokemon = _FakePokemon(
            "Charizard",
            {
                "name": "Charizard",
                "level": 50,
                "base_stats": {
                    "hp": 78,
                    "atk": 84,
                    "def": 78,
                    "spa": 109,
                    "spd": 85,
                    "spe": 100,
                },
                "ev_yield": {
                    "hp": 0,
                    "atk": 0,
                    "def": 0,
                    "spa": 3,
                    "spd": 0,
                    "spe": 0,
                },
                "stat_stages": {
                    "atk": 0,
                    "def": 0,
                    "spa": 2,
                    "spd": 0,
                    "spe": 1,
                    "accuracy": 0,
                    "evasion": 0,
                },
                "attacks": [
                    "Flamethrower",
                    "Air Slash",
                    "Dragon Claw",
                    "Solar Beam",
                ],
            },
        )
        self.enemy_pokemon = _FakePokemon(
            "Garchomp",
            {
                "name": "Garchomp",
                "level": 52,
                "base_stats": {
                    "hp": 108,
                    "atk": 130,
                    "def": 95,
                    "spa": 80,
                    "spd": 85,
                    "spe": 102,
                },
                "ev_yield": {
                    "hp": 0,
                    "atk": 3,
                    "def": 0,
                    "spa": 0,
                    "spd": 0,
                    "spe": 0,
                },
                "stat_stages": {
                    "atk": 0,
                    "def": 0,
                    "spa": 0,
                    "spd": 0,
                    "spe": 0,
                    "accuracy": 0,
                    "evasion": 0,
                },
            },
        )
        self.extra_stats = {}

    def get_stats(self):
        return {
            "total_reviews": 42,
            "card_streak": 7,
            "card_ratings_count": {"again": 2, "hard": 5, "good": 25, "easy": 10},
            "multiplier": 1.25,
            "multiplier_card_ratings_count": {
                "again": 0,
                "hard": 0,
                "good": 2,
                "easy": 0,
            },
            "card_time_elapsed": 4,
            "session_time": 320,
            "current_mode": "battle",
            "streak_days": [["2026-12-24", 5]],
            "main_pokemon": self.get_main_pokemon_stats(),
            "enemy_pokemon": self.get_enemy_pokemon_stats(),
            **self.extra_stats,
        }

    def get_main_pokemon_stats(self):
        return self.main_pokemon.get_stats()

    def get_enemy_pokemon_stats(self):
        return self.enemy_pokemon.get_stats()


class _CountingThemeManager:
    def __init__(self, initial=False):
        self._night_mode = initial
        self.reads = 0

    @property
    def night_mode(self):
        self.reads += 1
        return self._night_mode

    @night_mode.setter
    def night_mode(self, value):
        self._night_mode = value


@pytest.fixture(autouse=True)
def _env_guard():
    try:
        from PyQt6.QtWidgets import QWidget
    except ImportError:
        pytest.skip("real PyQt6 not active")

    if not isinstance(QWidget, type):
        pytest.skip("real PyQt6 mocked by another test")

    if str(_SRC) not in sys.path:
        sys.path.insert(0, str(_SRC))
    yield


@pytest.fixture
def tracker_env(qapp):
    stub_names = (
        "Ankimon",
        "Ankimon.pyobj",
        _MODULE_NAME,
        "aqt",
        "aqt.theme",
    )
    saved = {name: sys.modules.get(name) for name in stub_names}

    for pkg in ("Ankimon", "Ankimon.pyobj"):
        mod = types.ModuleType(pkg)
        mod.__path__ = [str(_SRC / pkg.replace(".", "/"))]
        mod.__package__ = pkg
        sys.modules[pkg] = mod

    pm = MagicMock()
    aqt_mod = types.ModuleType("aqt")
    aqt_mod.mw = types.SimpleNamespace(pm=pm)
    theme_mgr = _CountingThemeManager(initial=False)
    aqt_theme = types.ModuleType("aqt.theme")
    aqt_theme.theme_manager = theme_mgr
    aqt_mod.theme = aqt_theme

    sys.modules["aqt"] = aqt_mod
    sys.modules["aqt.theme"] = aqt_theme
    sys.modules.pop(_MODULE_NAME, None)

    module = importlib.import_module(_MODULE_NAME)
    created = []

    def _make_window(tracker=None):
        win = module.AnkimonTrackerWindow(tracker or _FakeTracker())
        created.append(win)
        return win

    yield types.SimpleNamespace(
        module=module,
        make_window=_make_window,
        theme_manager=theme_mgr,
        pm=pm,
    )

    for win in created:
        win.stop_real_time_updates()
        if win.window is not None:
            win.window.close()
            win.window.deleteLater()
    qapp.processEvents()

    for name, mod in saved.items():
        if mod is None:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = mod


def test_timer_stops_on_hide_close_toggle_and_restarts_on_show(tracker_env, qapp):
    win = tracker_env.make_window()

    # Safe before timer exists
    win.stop_real_time_updates()
    assert win.timer is None

    # Toggle on -> creates window and starts 1s timer
    win.toggle_window()
    qapp.processEvents()
    assert win.window is not None
    assert win.window.isVisible()
    assert win.timer is not None
    assert win.timer.isActive()
    first_timer = win.timer

    # Toggle off -> hides/closes window and stops timer
    win.toggle_window()
    qapp.processEvents()
    assert not win.window.isVisible()
    assert not win.timer.isActive()

    # Calling stop again when already stopped does not raise
    win.stop_real_time_updates()
    assert not win.timer.isActive()

    # Toggle back on -> shows window and restarts the existing timer
    win.toggle_window()
    qapp.processEvents()
    assert win.window.isVisible()
    assert win.timer is first_timer
    assert win.timer.isActive()

    # Direct hideEvent / showEvent
    win.window.hide()
    qapp.processEvents()
    assert not win.timer.isActive()

    win.window.show()
    qapp.processEvents()
    assert win.timer.isActive()

    # Direct closeEvent
    win.window.close()
    qapp.processEvents()
    assert not win.timer.isActive()


def test_night_mode_read_once_per_refresh_and_deprecated_api_unused(tracker_env):
    win = tracker_env.make_window()
    theme_mgr = tracker_env.theme_manager

    theme_mgr.night_mode = True
    theme_mgr.reads = 0
    win.create_gui()

    assert theme_mgr.reads == 1
    assert tracker_env.pm.night_mode.call_count == 0
    assert "color: white;" in win.title_label.styleSheet()
    assert len(win.stats_labels) > 10

    # Switch to light mode and refresh all labels; night_mode must be read once
    theme_mgr.night_mode = False
    theme_mgr.reads = 0
    win.update_stats()

    assert theme_mgr.reads == 1
    assert tracker_env.pm.night_mode.call_count == 0
    assert "color: black;" in win.title_label.styleSheet()
    for label in win.stats_labels.values():
        assert "color: black;" in label.styleSheet()


def test_night_mode_falls_back_cleanly_when_theme_manager_unavailable(
    tracker_env, monkeypatch
):
    win = tracker_env.make_window()
    monkeypatch.delitem(sys.modules, "aqt.theme", raising=False)
    monkeypatch.delattr(sys.modules["aqt"], "theme", raising=False)

    assert win.get_text_color() == "black"
    assert tracker_env.pm.night_mode.call_count == 0


def test_stat_labels_word_wrap_inside_scroll_area_and_size_capped(
    tracker_env, qapp, monkeypatch
):
    from PyQt6.QtWidgets import QApplication, QLabel, QScrollArea

    tracker = _FakeTracker()
    win = tracker_env.make_window(tracker)
    win.create_gui()
    qapp.processEvents()

    scroll_areas = win.window.findChildren(QScrollArea)
    assert len(scroll_areas) == 1
    scroll_area = scroll_areas[0]
    assert scroll_area.widgetResizable() is True

    content_widget = scroll_area.widget()
    assert content_widget is not None
    content_labels = set(content_widget.findChildren(QLabel))

    assert len(win.stats_labels) > 15
    for label in win.stats_labels.values():
        assert label.wordWrap() is True
        assert label in content_labels

    # Dynamically added stat during update_stats also wraps inside scroll area
    tracker.extra_stats["new_long_stat"] = {"a": 1, "b": 2, "c": 3, "d": 4}
    win.update_stats()
    new_label = win.stats_labels["new_long_stat"]
    assert new_label.wordWrap() is True
    assert new_label in set(content_widget.findChildren(QLabel))

    # Window width stays capped within available screen geometry (not ~1900px)
    screen = win.window.screen() or QApplication.primaryScreen()
    assert screen is not None
    avail = screen.availableGeometry()
    assert win.window.width() <= int(avail.width() * 0.8) + 1
    assert win.window.height() <= int(avail.height() * 0.8) + 1
    assert win.window.width() < 1200

    # Safe fallback when no screen is available (headless environment)
    monkeypatch.setattr(win.window, "screen", lambda: None)
    monkeypatch.setattr(QApplication, "primaryScreen", staticmethod(lambda: None))
    win._apply_initial_size()
    assert win.window.width() <= win._FALLBACK_WIDTH
    assert win.window.height() <= win._FALLBACK_HEIGHT


@pytest.mark.parametrize("use_toggle", [True, False], ids=["toggle", "show"])
def test_reopen_shows_current_stats_before_first_tick(tracker_env, use_toggle):
    tracker = _FakeTracker()
    win = tracker_env.make_window(tracker)
    win.toggle_window()
    timer = win.timer
    label = win.stats_labels["main_pokemon_level"]
    assert label.text() == "Level: 50"

    if use_toggle:
        win.toggle_window()
    else:
        win.window.hide()
    assert not timer.isActive()
    tracker.main_pokemon._stats["level"] = 51
    tracker_env.theme_manager.night_mode = True
    reads = tracker_env.theme_manager.reads

    if use_toggle:
        win.toggle_window()
    else:
        win.window.show()
    assert label.text() == "Level: 51"
    assert "color: white;" in label.styleSheet()
    assert tracker_env.theme_manager.reads == reads + 1
    assert win.timer is timer and timer.isActive()
