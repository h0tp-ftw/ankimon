"""Unit tests for Settings-save leaderboard join behavior (#866)."""

import importlib
import json
import sys
import types
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from conftest import isolated_modules

_SRC = Path(__file__).parent.parent / "src"


class FakeSettings:
    def __init__(self, initial):
        self.config = dict(initial)

    def load_config(self):
        return dict(self.config)

    def get(self, key, default=None):
        return self.config.get(key, default)

    def set(self, key, value, _explicit_overrides=None):
        self.config[key] = value
        return True

    def save_config(self, cfg, _explicit_overrides=None):
        self.config = dict(cfg)
        return True


def _make_shell(shop_obj, settings_obj):
    shell = shop_obj.AnkimonItemsWeb.__new__(shop_obj.AnkimonItemsWeb)
    shell.shop_manager = SimpleNamespace(settings_obj=settings_obj)
    shell.apply_theme = lambda: None
    shell._apply_sprite_visibility = lambda _v: None
    shell._refresh_reviewer_hotkeys = lambda _c: None
    shell._refresh_native_windows = lambda: None
    js_calls = []
    page = SimpleNamespace(runJavaScript=lambda script: js_calls.append(script))
    shell.webview_settings = SimpleNamespace(page=lambda: page)
    return shell, js_calls


@pytest.fixture(scope="module")
def shop_obj():
    for pkg in ("Ankimon", "Ankimon.ankimon_items_web"):
        mod = sys.modules.get(pkg)
        if mod is None or not hasattr(mod, "__path__"):
            mod = types.ModuleType(pkg)
            mod.__path__ = [str(_SRC / pkg.replace(".", "/"))]
            mod.__package__ = pkg
            sys.modules[pkg] = mod

    aqt = types.ModuleType("aqt")
    aqt.__path__ = []
    for name in ("QDialog", "QVBoxLayout", "QWebEngineView", "QWebEnginePage"):
        setattr(aqt, name, type(name, (), {"__init__": lambda self, *a, **k: None}))
    aqt.mw = MagicMock()
    aqt.gui_hooks = MagicMock()
    aqt_qt = types.ModuleType("aqt.qt")
    for name in ("Qt", "QUrl", "QFrame", "QWebEngineProfile", "QWebEngineScript"):
        setattr(aqt_qt, name, MagicMock())
    aqt_theme = types.ModuleType("aqt.theme")
    aqt_theme.theme_manager = MagicMock()

    with isolated_modules("PyQt6", "aqt", extra=("Ankimon.ankimon_items_web.shop_obj",)):
        sys.modules["aqt"] = aqt
        sys.modules["aqt.qt"] = aqt_qt
        sys.modules["aqt.theme"] = aqt_theme
        yield importlib.import_module("Ankimon.ankimon_items_web.shop_obj")


def test_join_runs_before_refresh_native_windows_to_avoid_duplicate_request(
    shop_obj, monkeypatch
):
    settings = FakeSettings(
        {
            "misc.leaderboard": False,
            "leaderboard.username": "Ash",
            "leaderboard.api_key": "secret-123",
        }
    )
    shell, js_calls = _make_shell(shop_obj, settings)
    events_seen = []

    def sync_leaderboard(force=False, on_result=None):
        events_seen.append(("sync", force))
        if on_result is not None:
            on_result("ok")
        return True

    shell._refresh_native_windows = lambda: events_seen.append(("refresh", None))
    monkeypatch.setattr(shop_obj, "is_alive", lambda _obj: True)
    monkeypatch.setattr(
        shop_obj.services,
        "trainer_card",
        SimpleNamespace(sync_leaderboard=sync_leaderboard),
    )
    monkeypatch.setattr(
        shop_obj.services,
        "ui",
        SimpleNamespace(run_on_main=lambda fn: fn()),
    )

    result = shell.handle_save_settings({"misc.leaderboard": True})

    assert result["ok"] is True
    assert events_seen == [("sync", True), ("refresh", None)]
    assert len(js_calls) == 1
    assert json.dumps("Connected to the Ankimon leaderboard.") in js_calls[0]
    assert "false" in js_calls[0]


def test_resaving_same_leaderboard_key_retries_sync(shop_obj, monkeypatch):
    settings = FakeSettings(
        {
            "misc.leaderboard": True,
            "leaderboard.username": "Ash",
            "leaderboard.api_key": "secret-123",
        }
    )
    shell, _ = _make_shell(shop_obj, settings)
    sync_calls = []

    monkeypatch.setattr(
        shop_obj.services,
        "trainer_card",
        SimpleNamespace(
            sync_leaderboard=lambda force=False, on_result=None: sync_calls.append(force)
        ),
    )

    result = shell.handle_save_settings({"leaderboard.api_key": "secret-123"})

    assert result["ok"] is True
    assert sync_calls == [True]


def test_non_leaderboard_save_does_not_trigger_sync(shop_obj, monkeypatch):
    settings = FakeSettings(
        {
            "misc.leaderboard": True,
            "leaderboard.username": "Ash",
            "leaderboard.api_key": "secret-123",
            "trainer.name": "Ash",
        }
    )
    shell, _ = _make_shell(shop_obj, settings)
    sync_calls = []

    monkeypatch.setattr(
        shop_obj.services,
        "trainer_card",
        SimpleNamespace(
            sync_leaderboard=lambda force=False, on_result=None: sync_calls.append(force)
        ),
    )

    result = shell.handle_save_settings({"trainer.name": "Red"})

    assert result["ok"] is True
    assert sync_calls == []


def test_placeholder_api_key_ignored_when_no_key_stored(shop_obj, monkeypatch):
    settings = FakeSettings(
        {
            "misc.leaderboard": True,
            "leaderboard.username": "Ash",
            "leaderboard.api_key": "",
        }
    )
    shell, _ = _make_shell(shop_obj, settings)
    sync_calls = []

    monkeypatch.setattr(
        shop_obj.services,
        "trainer_card",
        SimpleNamespace(
            sync_leaderboard=lambda force=False, on_result=None: sync_calls.append(force)
        ),
    )

    result = shell.handle_save_settings({"leaderboard.api_key": "********"})

    assert result["ok"] is True
    assert settings.config["leaderboard.api_key"] == ""
    assert sync_calls == []
    assert result["leaderboard_toast"] == {
        "message": "Add your username and API key to join the leaderboard.",
        "is_error": True,
    }


def test_whitespace_stripped_on_credentials_in_save(shop_obj, monkeypatch):
    settings = FakeSettings(
        {
            "misc.leaderboard": True,
            "leaderboard.username": "",
            "leaderboard.api_key": "",
        }
    )
    shell, _ = _make_shell(shop_obj, settings)
    sync_calls = []

    monkeypatch.setattr(
        shop_obj.services,
        "trainer_card",
        SimpleNamespace(
            sync_leaderboard=lambda force=False, on_result=None: sync_calls.append(force)
        ),
    )

    result = shell.handle_save_settings(
        {
            "leaderboard.username": "  Ash  ",
            "leaderboard.api_key": "  secret-123 \n",
        }
    )

    assert result["ok"] is True
    assert settings.config["leaderboard.username"] == "Ash"
    assert settings.config["leaderboard.api_key"] == "secret-123"
    assert sync_calls == [True]


def test_stale_async_callback_is_ignored_after_newer_save(shop_obj, monkeypatch):
    settings = FakeSettings(
        {
            "misc.leaderboard": True,
            "leaderboard.username": "Ash",
            "leaderboard.api_key": "wrong-key",
        }
    )
    shell, js_calls = _make_shell(shop_obj, settings)
    callbacks = []

    monkeypatch.setattr(shop_obj, "is_alive", lambda _obj: True)
    monkeypatch.setattr(
        shop_obj.services,
        "trainer_card",
        SimpleNamespace(
            sync_leaderboard=lambda force=False, on_result=None: callbacks.append(
                on_result
            )
        ),
    )
    monkeypatch.setattr(
        shop_obj.services,
        "ui",
        SimpleNamespace(run_on_main=lambda fn: fn()),
    )

    shell.handle_save_settings({"leaderboard.api_key": "wrong-key"})
    shell.handle_save_settings({"leaderboard.api_key": "right-key"})
    assert len(callbacks) == 2

    # Second (newer) save responds first with success; first (stale) responds later.
    callbacks[1]("ok")
    callbacks[0]("http:401")

    assert len(js_calls) == 1
    assert json.dumps("Connected to the Ankimon leaderboard.") in js_calls[0]


@pytest.mark.parametrize(
    ("outcome", "expected_msg", "expected_is_error"),
    [
        ("ok", "Connected to the Ankimon leaderboard.", False),
        (
            "credentials_missing",
            "Add your username and API key to join the leaderboard.",
            True,
        ),
        (
            "http:401",
            "Leaderboard sync failed (server responded 401). Check your username and API key.",
            True,
        ),
        (
            "http:403",
            "Leaderboard sync failed (server responded 403). Check your username and API key.",
            True,
        ),
        ("http:500", "Leaderboard sync failed (server responded 500).", True),
        ("network", "Leaderboard sync failed: could not reach the server.", True),
        ("error", "Leaderboard sync failed.", True),
        ("unexpected", "Leaderboard sync failed.", True),
    ],
)
def test_leaderboard_join_message_mapping(
    shop_obj, outcome, expected_msg, expected_is_error
):
    assert shop_obj.AnkimonItemsWeb._leaderboard_join_message(outcome) == (
        expected_msg,
        expected_is_error,
    )
