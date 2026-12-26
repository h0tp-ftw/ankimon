"""Regression tests for closing the Profile trainer sprite chooser (#1348).

When the Ankimon shell window closes (or is hidden programmatically), the
profile web view stays alive in memory. If the trainer sprite chooser was
open, reopening Profile without an explicit action would show the stale
modal covering the screen. The pop-up for a gift code closes in the same place.
"""

import importlib
import json
import re
import shutil
import subprocess
import sys
import types
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from conftest import isolated_modules

_ROOT = Path(__file__).resolve().parent.parent
_SRC = _ROOT / "src"
_PROFILE_JS = _SRC / "Ankimon" / "ankimon_profile_web" / "profile.js"
_NODE = shutil.which("node")
CLOSE_BOTH = [
    "window.closeChooser && window.closeChooser();"
    "window.closeGift && window.closeGift();"
]


def _install_qt_stubs():
    aqt = types.ModuleType("aqt")
    aqt.__path__ = []
    for cls_name in ("QDialog", "QVBoxLayout", "QWebEngineView", "QWebEnginePage"):
        attrs = {"__init__": lambda self, *a, **k: None}
        if cls_name == "QDialog":
            attrs["closeEvent"] = lambda self, event: None
            attrs["hideEvent"] = lambda self, event: None
        setattr(aqt, cls_name, type(cls_name, (), attrs))
    aqt.mw = MagicMock()
    aqt.gui_hooks = MagicMock()

    aqt_qt = types.ModuleType("aqt.qt")
    for name in ("Qt", "QUrl", "QFrame", "QWebEngineProfile", "QWebEngineScript"):
        setattr(aqt_qt, name, MagicMock())

    aqt_theme = types.ModuleType("aqt.theme")
    aqt_theme.theme_manager = MagicMock()

    aqt_utils = types.ModuleType("aqt.utils")
    aqt_utils.tooltip = lambda *a, **k: None
    aqt_utils.showInfo = lambda *a, **k: None

    sys.modules["aqt"] = aqt
    sys.modules["aqt.qt"] = aqt_qt
    sys.modules["aqt.theme"] = aqt_theme
    sys.modules["aqt.utils"] = aqt_utils


@pytest.fixture(scope="module")
def shop_obj():
    for pkg in (
        "Ankimon",
        "Ankimon.functions",
        "Ankimon.pyobj",
        "Ankimon.ankimon_items_web",
    ):
        mod = sys.modules.get(pkg)
        if mod is None or not hasattr(mod, "__path__"):
            mod = types.ModuleType(pkg)
            mod.__path__ = [str(_SRC / pkg.replace(".", "/"))]
            mod.__package__ = pkg
            sys.modules[pkg] = mod

    with isolated_modules(
        "PyQt6", "aqt", extra=("Ankimon.ankimon_items_web.shop_obj",)
    ):
        _install_qt_stubs()
        yield importlib.import_module("Ankimon.ankimon_items_web.shop_obj")


class _RecordingPage:
    def __init__(self):
        self.scripts = []

    def runJavaScript(self, script):
        self.scripts.append(script)


class _FakeWebView:
    def __init__(self, page):
        self._page = page

    def page(self):
        return self._page


def _make_shell_stub(shop_obj, *, defer_close=False, profile_page=None, has_profile_view=True):
    backup_page = _RecordingPage()
    shell = shop_obj.AnkimonItemsWeb.__new__(shop_obj.AnkimonItemsWeb)
    shell.addon_dir = _SRC / "Ankimon"
    shell.update_bridge = SimpleNamespace(
        defer_close_for_sprite_update=lambda: defer_close,
        forget_prompt=lambda: None,
    )
    shell.webview_backup = _FakeWebView(backup_page)
    shell.webview_profile = _FakeWebView(profile_page) if has_profile_view else None
    shell.webview_items = _FakeWebView(_RecordingPage())
    shell.webview_team = _FakeWebView(_RecordingPage())
    shell.stack = MagicMock()
    shell.loaded_screens = {shop_obj.SCREEN_PROFILE}
    shell.current_screen = shop_obj.SCREEN_PROFILE
    shell._pending_profile_action = None
    shell.push_screen_data = MagicMock()
    shell._save_ankidex_prefs = MagicMock()
    shell._save_geometry = MagicMock()
    return shell, backup_page


def test_profile_js_exposes_close_chooser_and_guards_closed_state():
    source = _PROFILE_JS.read_text(encoding="utf-8")

    assert re.search(r"\bwindow\.closeChooser\s*=\s*closeChooser\s*;", source)
    match = re.search(r"function\s+closeChooser\s*\(\s*\)\s*\{([^}]*)\}", source)
    assert match is not None
    assert "if (!chooserIsOpen()) return;" in match.group(1)


@pytest.mark.skipif(_NODE is None, reason="Node.js is required for JavaScript execution")
def test_profile_js_window_close_chooser_runtime_behavior():
    source = _PROFILE_JS.read_text(encoding="utf-8")
    probe = r"""
const fs = require('fs');
const vm = require('vm');
const source = fs.readFileSync(0, 'utf8');

function makeClassList(initial = []) {
    const set = new Set(initial);
    return {
        contains: c => set.has(c),
        add: c => set.add(c),
        remove: c => set.delete(c),
        toggle: (c, force) => {
            if (force === undefined) {
                if (set.has(c)) { set.delete(c); return false; }
                set.add(c); return true;
            }
            if (force) set.add(c); else set.delete(c);
            return !!force;
        },
        list: () => Array.from(set),
    };
}

function makeElement(initialClasses = []) {
    return {
        classList: makeClassList(initialClasses),
        inert: false,
        focusCalls: 0,
        isConnected: true,
        focus(opts) { this.focusCalls += 1; this.lastFocusOpts = opts; },
    };
}

const modal = makeElement(['scrim', 'hidden']);
const app = makeElement(['app-container']);
const spriteBtn = makeElement(['px-button']);
const elements = {
    '#sprite-modal': modal,
    '.app-container': app,
    '[data-action="sprite"]': spriteBtn,
};

const windowObj = {
    addEventListener: () => {},
    matchMedia: () => ({ matches: false }),
};
const documentObj = {
    querySelector: sel => elements[sel] || null,
    querySelectorAll: () => [],
    addEventListener: () => {},
    activeElement: spriteBtn,
    fonts: { ready: Promise.resolve() },
};

const ctx = {
    window: windowObj,
    document: documentObj,
    matchMedia: windowObj.matchMedia,
    setTimeout,
    clearTimeout,
    Promise,
};
ctx.globalThis = ctx;

vm.runInNewContext(source, ctx);

// 1. Exposed on window
const exposed = typeof windowObj.closeChooser === 'function';

// 2. Calling while already closed is a safe no-op
windowObj.closeChooser();
const closedStillHidden = modal.classList.contains('hidden');
const closedFocusCalls = spriteBtn.focusCalls;
const closedInert = app.inert;

// 3. Open the chooser, then close via window.closeChooser()
modal.classList.remove('hidden');
app.inert = true;
windowObj.closeChooser();
const afterCloseHidden = modal.classList.contains('hidden');
const afterCloseInert = app.inert;
const afterCloseFocusCalls = spriteBtn.focusCalls;

// 4. Calling again while closed is idempotent
windowObj.closeChooser();
const secondCloseFocusCalls = spriteBtn.focusCalls;

// 5. Closing when opener is disconnected and fallback button is missing does not throw
elements['[data-action="sprite"]'] = null;
spriteBtn.isConnected = false;
modal.classList.remove('hidden');
app.inert = true;
windowObj.closeChooser();
const missingFocusTargetClosed = modal.classList.contains('hidden');
const missingFocusTargetInert = app.inert;

process.stdout.write(JSON.stringify({
    exposed,
    closedStillHidden,
    closedFocusCalls,
    closedInert,
    afterCloseHidden,
    afterCloseInert,
    afterCloseFocusCalls,
    secondCloseFocusCalls,
    missingFocusTargetClosed,
    missingFocusTargetInert,
}));
"""
    result = subprocess.run(
        [_NODE, "-e", probe],
        input=source,
        text=True,
        capture_output=True,
        check=True,
    )
    out = json.loads(result.stdout)
    assert out["exposed"] is True
    assert out["closedStillHidden"] is True
    assert out["closedFocusCalls"] == 0
    assert out["closedInert"] is False
    assert out["afterCloseHidden"] is True
    assert out["afterCloseInert"] is False
    assert out["afterCloseFocusCalls"] == 1
    assert out["secondCloseFocusCalls"] == 1
    assert out["missingFocusTargetClosed"] is True
    assert out["missingFocusTargetInert"] is False


def test_close_profile_pop_ups_guards_missing_view_and_page(shop_obj):
    shell_no_view, _ = _make_shell_stub(shop_obj, has_profile_view=False)
    shell_no_view._close_profile_pop_ups()

    shell_no_page, _ = _make_shell_stub(shop_obj, profile_page=None, has_profile_view=True)
    shell_no_page._close_profile_pop_ups()

    delattr(shell_no_view, "webview_profile")
    shell_no_view._close_profile_pop_ups()


def test_close_event_closes_profile_sprite_chooser(shop_obj):
    profile_page = _RecordingPage()
    shell, backup_page = _make_shell_stub(shop_obj, profile_page=profile_page)
    event = MagicMock()

    shop_obj.AnkimonItemsWeb.closeEvent(shell, event)

    assert backup_page.scripts == [
        "if (window.retireBackupConfirmation) window.retireBackupConfirmation();"
    ]
    assert profile_page.scripts == CLOSE_BOTH
    shell._save_geometry.assert_called_once_with()
    event.ignore.assert_not_called()


def test_close_event_deferred_for_sprite_update_does_not_close_chooser(shop_obj):
    profile_page = _RecordingPage()
    shell, backup_page = _make_shell_stub(
        shop_obj, defer_close=True, profile_page=profile_page
    )
    event = MagicMock()

    shop_obj.AnkimonItemsWeb.closeEvent(shell, event)

    event.ignore.assert_called_once_with()
    assert backup_page.scripts == []
    assert profile_page.scripts == []


def test_hide_event_closes_chooser_only_when_not_spontaneous(shop_obj):
    profile_page = _RecordingPage()
    shell, backup_page = _make_shell_stub(shop_obj, profile_page=profile_page)

    non_spontaneous = MagicMock()
    non_spontaneous.spontaneous.return_value = False
    shop_obj.AnkimonItemsWeb.hideEvent(shell, non_spontaneous)

    assert profile_page.scripts == CLOSE_BOTH
    assert len(backup_page.scripts) == 1

    profile_page.scripts.clear()
    backup_page.scripts.clear()

    spontaneous = MagicMock()
    spontaneous.spontaneous.return_value = True
    shop_obj.AnkimonItemsWeb.hideEvent(shell, spontaneous)

    assert profile_page.scripts == []
    assert len(backup_page.scripts) == 1


def test_load_screen_closes_profile_sprite_chooser_when_leaving_profile(shop_obj):
    profile_page = _RecordingPage()
    shell, _ = _make_shell_stub(shop_obj, profile_page=profile_page)
    shell.loaded_screens = {shop_obj.SCREEN_PROFILE, shop_obj.SCREEN_ITEMS, shop_obj.SCREEN_TEAM}

    # Re-loading SCREEN_PROFILE stays on Profile and does not dismiss the chooser.
    shop_obj.AnkimonItemsWeb.load_screen(shell, shop_obj.SCREEN_PROFILE)
    assert profile_page.scripts == []

    # Switching away from SCREEN_PROFILE closes the chooser.
    shop_obj.AnkimonItemsWeb.load_screen(shell, shop_obj.SCREEN_ITEMS)
    assert profile_page.scripts == CLOSE_BOTH
    assert shell.current_screen == shop_obj.SCREEN_ITEMS

    profile_page.scripts.clear()

    # Switching between non-Profile screens does not touch the chooser.
    shop_obj.AnkimonItemsWeb.load_screen(shell, shop_obj.SCREEN_TEAM)
    assert profile_page.scripts == []


def test_closing_items_does_not_start_an_unused_profile_page(shop_obj):
    profile_page = _RecordingPage()
    shell, _ = _make_shell_stub(shop_obj, profile_page=profile_page)
    shell.current_screen = shop_obj.SCREEN_ITEMS
    shell.loaded_screens = {shop_obj.SCREEN_ITEMS}
    event = MagicMock()
    event.spontaneous.return_value = False

    shell.closeEvent(event)
    shell.hideEvent(event)

    assert profile_page.scripts == []


@pytest.mark.parametrize("asked_for", ["sprite", "gift"])
@pytest.mark.parametrize("exit_kind", ["close", "hide", "switch", "minimize", "defer"])
def test_sprite_request_during_initial_profile_load(shop_obj, exit_kind, asked_for):
    shell, _ = _make_shell_stub(shop_obj, defer_close=exit_kind == "defer")
    shell._pending_profile_action = asked_for
    shell.loaded_screens = {shop_obj.SCREEN_PROFILE, shop_obj.SCREEN_ITEMS}
    shell.ready_screens = {shop_obj.SCREEN_ITEMS}
    event = MagicMock()
    event.spontaneous.return_value = exit_kind == "minimize"

    if exit_kind == "switch":
        shell.load_screen(shop_obj.SCREEN_ITEMS)
    elif exit_kind in ("close", "defer"):
        shell.closeEvent(event)
    else:
        shell.hideEvent(event)

    # Simulate the initial WebChannel request arriving after the window event.
    shell.profile_data = SimpleNamespace(get_profile_data=lambda: {})
    action = shop_obj.TrainerBridge(shell).getProfile()["action"]
    assert action == (asked_for if exit_kind in ("minimize", "defer") else None)
