"""Tier-2 WebEngine probe: Color Theme on every screen of the real web shell.

Starts on the default, Match Anki, with Anki in dark mode. Then it picks Light in
the real Settings page, saves, and checks that:

* screens that are already open change at once, without a reload;
* a screen opened later starts in the saved theme;
* Match Anki follows Anki's ``theme_did_change`` hook in both directions;
* saving from the native settings window reaches the open web shell;
* reopening the window applies a choice that changed while it was hidden.

Run (Tier-2 environment; xvfb-run on Linux):
    python -m harness.checks.probe_real_web_theme
"""

from __future__ import annotations

import json
import os
import pathlib
import sys

# WebEngine must be configured and imported before QApplication is constructed.
os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")
os.environ.setdefault(
    "QTWEBENGINE_CHROMIUM_FLAGS",
    "--no-sandbox --disable-gpu --disable-dev-shm-usage",
)

from PyQt6.QtWebEngineWidgets import QWebEngineView  # noqa: F401

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from harness.checks.probe_real_webengine import _run_javascript, _wait_until
from harness.real_env import start_real_session

KEY = "gui.web_theme"
# <html> attribute, page background and body text for each theme.
EXPECTED = {
    "dark": ["dark", "rgb(13, 17, 23)", "rgb(201, 209, 217)"],
    "light": ["light", "rgb(246, 248, 250)", "rgb(31, 35, 40)"],
}
STATE = """
    (() => {
        const probe = document.createElement('div');
        probe.style.cssText = 'background: var(--bg-dark); color: var(--text-main)';
        document.body.appendChild(probe);
        const style = getComputedStyle(probe);
        const state = [
            document.documentElement.dataset.theme, style.backgroundColor, style.color,
        ];
        probe.remove();
        return state;
    })()
"""


def main() -> int:
    session = start_real_session(first_run=True, webengine=True, require_webengine=True)
    from aqt.theme import theme_manager

    from Ankimon.singletons import get_items_window, get_settings_window

    settings = session.services.settings
    window = get_items_window()
    window.show()

    def open_screen(screen):
        window.load_screen(screen)
        assert _wait_until(lambda: screen in window.ready_screens), screen

    def check(theme, screens):
        for screen in screens:
            page = window._views[screen].page()
            state = _run_javascript(page, STATE)
            assert state == EXPECTED[theme], (screen, theme, state)
        background = window._views["items"].page().backgroundColor().name()
        assert background in window.styleSheet(), (background, window.styleSheet())

    # Match Anki is the default, so the first screen opens in Anki's theme.
    assert settings.get(KEY) == "auto", "Match Anki must stay the default"
    theme_manager.night_mode = True
    session.gui_hooks.theme_did_change()
    open_screen("items")
    open_screen("settings")
    check("dark", ["items", "settings"])

    # Save Light from the real page. Both open screens follow without a reload.
    page = window.webview_settings.page()
    row = json.dumps(f'[data-key="{KEY}"] select')
    assert _wait_until(
        lambda: _run_javascript(page, f"Boolean(document.querySelector({row}))")
    ), "Color Theme is missing from Settings"
    _run_javascript(window.webview_items.page(), "window.notReloaded = true")
    _run_javascript(
        page,
        f"""
        (() => {{
            const select = document.querySelector({row});
            select.value = 'light';
            select.dispatchEvent(new Event('change', {{bubbles: true}}));
            document.getElementById('save-btn').click();
        }})()
        """,
    )
    assert _wait_until(lambda: settings.get(KEY) == "light"), "Light was not saved"
    check("light", ["items", "settings"])
    assert _run_javascript(window.webview_items.page(), "window.notReloaded") is True

    # Every other screen opens in the saved theme.
    screens = list(window._views)
    for screen in screens:
        open_screen(screen)
    check("light", screens)

    # Match Anki follows Anki's own theme while the window stays open.
    settings.set(KEY, "auto")
    for night_mode in (True, False):
        theme_manager.night_mode = night_mode
        session.gui_hooks.theme_did_change()
        check("dark" if night_mode else "light", screens)

    # The native settings window reaches the open shell too.
    native = get_settings_window()
    native.show_window()
    combo = native.input_widgets[KEY]
    assert combo.currentData() == "auto"
    combo.setCurrentIndex(combo.findData("dark"))
    native.on_save()
    assert settings.get(KEY) == "dark"
    check("dark", screens)

    # A window reopened after the save changed picks up the new choice.
    window.hide()
    settings.set(KEY, "light")
    window.show()
    check("light", screens)

    print(f"probe_real_web_theme: OK ({len(screens)} screens in both themes)")
    window.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
