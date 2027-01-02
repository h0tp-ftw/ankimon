"""Unit tests for Settings-save leaderboard join behavior (#866)."""

import importlib
import json
import shutil
import subprocess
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
            "The leaderboard didn't accept your username and API key.",
            True,
        ),
        (
            "http:403",
            "The leaderboard didn't accept your username and API key.",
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


def test_notify_leaderboard_join_from_thread_uses_services_ui(shop_obj, monkeypatch):
    settings = FakeSettings({"misc.leaderboard": True})
    shell, js_calls = _make_shell(shop_obj, settings)
    dispatched = []

    monkeypatch.setattr(shop_obj, "is_alive", lambda _obj: True)
    monkeypatch.setattr(
        shop_obj.services,
        "ui",
        SimpleNamespace(run_on_main=lambda fn: dispatched.append(fn)),
    )

    shell._notify_leaderboard_join_from_thread("network", seq=None)

    assert len(dispatched) == 1
    assert js_calls == []
    dispatched[0]()
    assert len(js_calls) == 1
    assert json.dumps("Leaderboard sync failed: could not reach the server.") in js_calls[0]


def _run_settings_js_scenario(scenario_js):
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is unavailable")
    settings_js = (
        _SRC / "Ankimon" / "ankimon_items_web" / "settings.js"
    ).read_text(encoding="utf-8")
    hook = """
    window.__test = {
        state,
        setBridge(b) { bridge = b; },
        onSave,
        onDiscard,
        confirmAction,
        showToast,
    };
})();
"""
    assert settings_js.rstrip().endswith("})();")
    instrumented = settings_js.rstrip()[: -len("})();")] + hook
    runner = f"""
const fs = require('fs');
const vm = require('vm');
const source = fs.readFileSync(0, 'utf8');

function makeClassList(initial = []) {{
    const set = new Set(initial);
    return {{
        contains: c => set.has(c),
        add: c => set.add(c),
        remove: c => set.delete(c),
        toggle: (c, force) => {{
            if (force === undefined) {{
                if (set.has(c)) {{ set.delete(c); return false; }}
                set.add(c); return true;
            }}
            if (force) set.add(c); else set.delete(c);
            return !!force;
        }},
    }};
}}

const toast = {{
    textContent: '',
    classList: makeClassList(),
    _timer: null,
}};
const saveBtn = {{
    disabled: false,
    textContent: 'Save (1)',
    _timer: null,
}};
const elements = {{
    '#toast': toast,
    '#save-btn': saveBtn,
}};
const timers = [];
const sandbox = {{
    console,
    JSON,
    Set,
    Map,
    Array,
    Object,
    setTimeout(fn, ms) {{
        const id = timers.length + 1;
        timers.push({{ id, fn, ms, cleared: false }});
        return id;
    }},
    clearTimeout(id) {{
        const t = timers.find(item => item.id === id);
        if (t) t.cleared = true;
    }},
    window: {{}},
    document: {{
        getElementById(id) {{ return elements['#' + id] || null; }},
        querySelector() {{ return null; }},
        addEventListener() {{}},
    }},
}};
sandbox.window = sandbox;
vm.createContext(sandbox);
vm.runInContext(source, sandbox, {{ filename: 'settings.js' }});
sandbox.window.initializeSettings = () => {{
    sandbox.window.__test.state.edits = {{}};
    saveBtn.disabled = true;
    saveBtn.textContent = 'Save changes';
}};
const window = sandbox.window;
const document = sandbox.document;
{scenario_js}
"""
    proc = subprocess.run(
        [node, "-e", runner],
        input=instrumented,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"node failed:\n{proc.stderr}"
    return json.loads(proc.stdout)


def test_fast_async_network_error_toast_survives_save_confirmation():
    result = _run_settings_js_scenario(
        """
toast.textContent = 'Previous notice';
toast.classList.add('visible');
const events = [];
const t = window.__test;
t.state.edits = { 'misc.leaderboard': true };
t.setBridge({
    saveSettings(_payload, cb) {
        events.push({ step: 'before_save_visible', visible: toast.classList.contains('visible') });
        // Fast offline failure arrives before getSettings returns.
        window.showSettingsToast('Leaderboard sync failed: could not reach the server.', true);
        cb({ ok: true, message: 'Settings saved.' });
    },
    getSettings(cb) {
        cb({ groups: [] });
    },
});
t.onSave();
console.log(JSON.stringify({
    events,
    toastVisible: toast.classList.contains('visible'),
    toastError: toast.classList.contains('error'),
    toastText: toast.textContent,
    saveText: saveBtn.textContent,
    toastTimerCleared: !!(timers.find(item => item.id === toast._timer) || {}).cleared,
}));
"""
    )

    assert result == {
        "events": [{"step": "before_save_visible", "visible": False}],
        "toastVisible": True,
        "toastError": True,
        "toastText": "Leaderboard sync failed: could not reach the server.",
        "saveText": "Saved",
        "toastTimerCleared": False,
    }


def test_missing_credentials_toast_still_shows_saved_on_button():
    result = _run_settings_js_scenario(
        """
const t = window.__test;
t.state.edits = { 'misc.leaderboard': true };
t.setBridge({
    saveSettings(_payload, cb) {
        cb({
            ok: true,
            message: 'Settings saved.',
            leaderboard_toast: {
                message: 'Add your username and API key to join the leaderboard.',
                is_error: true,
            },
        });
    },
    getSettings(cb) {
        cb({ groups: [] });
    },
});
t.onSave();
console.log(JSON.stringify({
    toastVisible: toast.classList.contains('visible'),
    toastError: toast.classList.contains('error'),
    toastText: toast.textContent,
    saveText: saveBtn.textContent,
}));
"""
    )

    assert result == {
        "toastVisible": True,
        "toastError": True,
        "toastText": "Add your username and API key to join the leaderboard.",
        "saveText": "Saved",
    }


def test_discard_clears_old_toast_and_confirms_discarded():
    result = _run_settings_js_scenario(
        """
toast.textContent = 'Previous notice';
toast.classList.add('visible');
const t = window.__test;
t.state.edits = { 'misc.leaderboard': true };
// Stub renderAll dependencies minimally by running confirmAction via discard.
t.state.rows = new Map();
const emptyEl = () => ({
    classList: makeClassList(),
    style: {},
    dataset: {},
    textContent: '',
    innerHTML: '',
    replaceChildren() {},
    setAttribute() {},
    getAttribute() { return null; },
    addEventListener() {},
    append() {},
    appendChild(c) { return c; },
    querySelector() { return emptyEl(); },
    querySelectorAll() { return []; },
    closest() { return null; },
});
document.getElementById = (id) => {
    if (id === 'toast') return toast;
    if (id === 'save-btn') return saveBtn;
    if (id === 'settings-empty') return emptyEl();
    if (id === 'setting-help') return emptyEl();
    return emptyEl();
};
document.createElement = emptyEl;
document.createDocumentFragment = emptyEl;
document.querySelectorAll = () => [];
t.state.data = { groups: [] };
t.onDiscard();
console.log(JSON.stringify({
    toastVisible: toast.classList.contains('visible'),
    saveText: saveBtn.textContent,
}));
"""
    )

    assert result == {
        "toastVisible": False,
        "saveText": "Discarded",
    }


def test_adjustment_and_async_leaderboard_toast_combine():
    result = _run_settings_js_scenario(
        """
const t = window.__test;
t.state.edits = { 'trainer.cash_reward_interval': 1, 'misc.leaderboard': true };
t.setBridge({
    saveSettings(_payload, cb) {
        cb({
            ok: true,
            message: 'Saved (with adjustments).',
            adjustments: ['Reward Interval adjusted to 5 (range 5–250).'],
        });
    },
    getSettings(cb) {
        cb({ groups: [] });
    },
});
t.onSave();
window.showSettingsToast('Connected to the Ankimon leaderboard.', false);
console.log(JSON.stringify({
    toastVisible: toast.classList.contains('visible'),
    toastError: toast.classList.contains('error'),
    toastText: toast.textContent,
    toastTimerCleared: !!(timers.find(item => item.id === toast._timer) || {}).cleared,
}));
"""
    )

    assert result == {
        "toastVisible": True,
        "toastError": False,
        "toastText": (
            "Saved (with adjustments).\n"
            "Reward Interval adjusted to 5 (range 5–250).\n"
            "Connected to the Ankimon leaderboard."
        ),
        "toastTimerCleared": False,
    }


def test_adjustment_and_early_async_error_toast_combine():
    result = _run_settings_js_scenario(
        """
const t = window.__test;
t.state.edits = { 'trainer.cash_reward_interval': 1, 'misc.leaderboard': true };
t.setBridge({
    saveSettings(_payload, cb) {
        window.showSettingsToast('Leaderboard sync failed: could not reach the server.', true);
        cb({
            ok: true,
            message: 'Saved (with adjustments).',
            adjustments: ['Reward Interval adjusted to 5 (range 5–250).'],
        });
    },
    getSettings(cb) {
        cb({ groups: [] });
    },
});
t.onSave();
console.log(JSON.stringify({
    toastVisible: toast.classList.contains('visible'),
    toastError: toast.classList.contains('error'),
    toastText: toast.textContent,
}));
"""
    )

    assert result == {
        "toastVisible": True,
        "toastError": True,
        "toastText": (
            "Saved (with adjustments).\n"
            "Reward Interval adjusted to 5 (range 5–250).\n"
            "Leaderboard sync failed: could not reach the server."
        ),
    }


def test_adjustment_and_sync_missing_credentials_toast_combine():
    result = _run_settings_js_scenario(
        """
const t = window.__test;
t.state.edits = { 'trainer.cash_reward_interval': 1, 'misc.leaderboard': true };
t.setBridge({
    saveSettings(_payload, cb) {
        cb({
            ok: true,
            message: 'Saved (with adjustments).',
            adjustments: ['Reward Interval adjusted to 5 (range 5–250).'],
            leaderboard_toast: {
                message: 'Add your username and API key to join the leaderboard.',
                is_error: true,
            },
        });
    },
    getSettings(cb) {
        cb({ groups: [] });
    },
});
t.onSave();
console.log(JSON.stringify({
    toastVisible: toast.classList.contains('visible'),
    toastError: toast.classList.contains('error'),
    toastText: toast.textContent,
}));
"""
    )

    assert result == {
        "toastVisible": True,
        "toastError": True,
        "toastText": (
            "Saved (with adjustments).\n"
            "Reward Interval adjusted to 5 (range 5–250).\n"
            "Add your username and API key to join the leaderboard."
        ),
    }


def test_expired_adjustment_toast_not_revived_by_late_leaderboard_toast():
    result = _run_settings_js_scenario(
        """
const t = window.__test;
t.state.edits = { 'trainer.cash_reward_interval': 1, 'misc.leaderboard': true };
t.setBridge({
    saveSettings(_payload, cb) {
        cb({
            ok: true,
            message: 'Saved (with adjustments).',
            adjustments: ['Reward Interval adjusted to 5 (range 5–250).'],
        });
    },
    getSettings(cb) {
        cb({ groups: [] });
    },
});
t.onSave();
const expireTimer = timers.find(item => item.id === toast._timer);
expireTimer.fn();
window.showSettingsToast('Connected to the Ankimon leaderboard.', false);
console.log(JSON.stringify({
    toastVisible: toast.classList.contains('visible'),
    toastText: toast.textContent,
}));
"""
    )

    assert result == {
        "toastVisible": True,
        "toastText": "Connected to the Ankimon leaderboard.",
    }


def test_save_while_leaving_forwards_sync_toast_to_shell():
    result = _run_settings_js_scenario(
        """
const order = [];
const t = window.__test;
t.state.edits = { 'misc.leaderboard': true };
t.setBridge({
    saveSettings(_payload, cb) {
        cb({
            ok: true,
            message: 'Settings saved.',
            leaderboard_toast: {
                message: 'Add your username and API key to join the leaderboard.',
                is_error: true,
            },
        });
    },
    getSettings(cb) {
        cb({ groups: [] });
    },
    queueShellToast(message, isError) {
        order.push({ kind: 'queue', message, isError });
    },
});
t.onSave(() => order.push({ kind: 'navigate' }));
console.log(JSON.stringify({
    order,
    settingsToastVisible: toast.classList.contains('visible'),
}));
"""
    )

    assert result == {
        "order": [
            {
                "kind": "queue",
                "message": "Add your username and API key to join the leaderboard.",
                "isError": True,
            },
            {"kind": "navigate"},
        ],
        "settingsToastVisible": False,
    }


def test_save_while_leaving_forwards_adjustment_and_early_async_toast():
    result = _run_settings_js_scenario(
        """
const order = [];
const t = window.__test;
t.state.edits = { 'trainer.cash_reward_interval': 1, 'misc.leaderboard': true };
t.setBridge({
    saveSettings(_payload, cb) {
        cb({
            ok: true,
            message: 'Saved (with adjustments).',
            adjustments: ['Reward Interval adjusted to 5 (range 5–250).'],
        });
    },
    getSettings(cb) {
        // Async failure arrives between saveSettings and getSettings callbacks.
        window.showSettingsToast('Leaderboard sync failed: could not reach the server.', true);
        cb({ groups: [] });
    },
    queueShellToast(message, isError) {
        order.push({ kind: 'queue', message, isError });
    },
});
t.onSave(() => order.push({ kind: 'navigate' }));
console.log(JSON.stringify({
    order,
    settingsToastVisible: toast.classList.contains('visible'),
}));
"""
    )

    assert result == {
        "order": [
            {
                "kind": "queue",
                "message": (
                    "Saved (with adjustments).\n"
                    "Reward Interval adjusted to 5 (range 5–250).\n"
                    "Leaderboard sync failed: could not reach the server."
                ),
                "isError": True,
            },
            {"kind": "navigate"},
        ],
        "settingsToastVisible": False,
    }


def test_async_leaderboard_toast_routes_to_active_screen_after_leaving(
    shop_obj, monkeypatch
):
    settings = FakeSettings(
        {
            "misc.leaderboard": True,
            "leaderboard.username": "Ash",
            "leaderboard.api_key": "bad-key",
        }
    )
    shell, settings_js_calls = _make_shell(shop_obj, settings)
    items_js_calls = []
    items_page = SimpleNamespace(
        runJavaScript=lambda script: items_js_calls.append(script)
    )
    items_view = SimpleNamespace(page=lambda: items_page)
    shell._views = {
        shop_obj.SCREEN_SETTINGS: shell.webview_settings,
        shop_obj.SCREEN_ITEMS: items_view,
    }
    shell.current_screen = shop_obj.SCREEN_SETTINGS
    shell.ready_screens = {shop_obj.SCREEN_SETTINGS, shop_obj.SCREEN_ITEMS}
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

    shell.handle_save_settings({"leaderboard.api_key": "bad-key"})
    shell.current_screen = shop_obj.SCREEN_ITEMS
    callbacks[0]("http:401")

    assert settings_js_calls == []
    assert len(items_js_calls) == 1
    assert "ankimon-shell-toast" in items_js_calls[0]
    assert (
        json.dumps("The leaderboard didn't accept your username and API key.")
        in items_js_calls[0]
    )
    assert "const isError = true;" in items_js_calls[0]


def test_async_leaderboard_toast_waits_for_unloaded_destination_screen(
    shop_obj, monkeypatch
):
    settings = FakeSettings(
        {
            "misc.leaderboard": True,
            "leaderboard.username": "Ash",
            "leaderboard.api_key": "secret-123",
        }
    )
    shell, settings_js_calls = _make_shell(shop_obj, settings)
    pc_js_calls = []
    pc_page = SimpleNamespace(runJavaScript=lambda script: pc_js_calls.append(script))
    pc_view = SimpleNamespace(page=lambda: pc_page)
    shell._views = {
        shop_obj.SCREEN_SETTINGS: shell.webview_settings,
        shop_obj.SCREEN_PC: pc_view,
    }
    shell.current_screen = shop_obj.SCREEN_PC
    shell.ready_screens = {shop_obj.SCREEN_SETTINGS}

    monkeypatch.setattr(shop_obj, "is_alive", lambda _obj: True)

    shell._notify_leaderboard_join("network", seq=None)
    assert settings_js_calls == []
    assert pc_js_calls == []
    assert shell._pending_shell_toast == (
        "Leaderboard sync failed: could not reach the server.",
        True,
    )

    shell.ready_screens.add(shop_obj.SCREEN_PC)
    shell._push_shell_toast()
    assert shell._pending_shell_toast is None
    assert len(pc_js_calls) == 1
    assert (
        json.dumps("Leaderboard sync failed: could not reach the server.")
        in pc_js_calls[0]
    )


def test_adjustment_and_async_leaderboard_toast_combine_on_destination_screen(
    shop_obj, monkeypatch
):
    settings = FakeSettings(
        {
            "misc.leaderboard": True,
            "leaderboard.username": "Ash",
            "leaderboard.api_key": "secret-123",
            "trainer.cash_reward_interval": 10,
        }
    )
    shell, settings_js_calls = _make_shell(shop_obj, settings)
    items_js_calls = []
    items_page = SimpleNamespace(
        runJavaScript=lambda script: items_js_calls.append(script)
    )
    items_view = SimpleNamespace(page=lambda: items_page)
    shell._views = {
        shop_obj.SCREEN_SETTINGS: shell.webview_settings,
        shop_obj.SCREEN_ITEMS: items_view,
    }
    shell.current_screen = shop_obj.SCREEN_SETTINGS
    shell.ready_screens = {shop_obj.SCREEN_SETTINGS, shop_obj.SCREEN_ITEMS}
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

    result = shell.handle_save_settings(
        {"trainer.cash_reward_interval": 1, "leaderboard.api_key": "secret-123"}
    )
    assert result["adjustments"] == ["Reward Interval adjusted to 5 (range 5–250)."]

    shell.current_screen = shop_obj.SCREEN_ITEMS
    callbacks[0]("ok")

    assert settings_js_calls == []
    assert len(items_js_calls) == 1
    expected = (
        "Saved (with adjustments).\n"
        "Reward Interval adjusted to 5 (range 5–250).\n"
        "Connected to the Ankimon leaderboard."
    )
    assert json.dumps(expected) in items_js_calls[0]
    assert "const isError = false;" in items_js_calls[0]
