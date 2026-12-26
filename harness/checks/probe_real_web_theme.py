"""Tier-2 WebEngine probe: Color Theme on every screen of the real web shell.

Starts on the default, Match Anki, with Anki in dark mode. Then it picks Light in
the real Settings page, saves, and checks that:

* screens that are already open change at once, without a reload;
* a screen opened later starts in the saved theme;
* Match Anki follows Anki's ``theme_did_change`` hook in both directions;
* saving from the native settings window reaches the open web shell;
* reopening the window applies a choice that changed while it was hidden;
* the native title bar is painted in the same theme each time, also after a close
  and after Qt resets it. On X11 the window's own properties are read back;
* message boxes opened from the window keep Anki's colors.

Run (Tier-2 environment; xvfb-run on Linux):
    python -m harness.checks.probe_real_web_theme
"""

from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys

# WebEngine must be configured and imported before QApplication is constructed.
os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")
os.environ.setdefault(
    "QTWEBENGINE_CHROMIUM_FLAGS",
    "--no-sandbox --disable-gpu --disable-dev-shm-usage",
)

from PyQt6.QtWebEngineCore import qWebEngineChromiumVersion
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


def _x11_theme(window):
    """The theme that the window managers read from the real window."""
    text = subprocess.run(
        ["xprop", "-id", str(int(window.winId()))]
        + ["_KDE_NET_WM_COLOR_SCHEME", "_GTK_THEME_VARIANT"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    values = [line.partition(" = ")[2].strip('"') for line in text.splitlines()]
    assert len(values) == 2 and all(values), text
    scheme, variant = values
    scheme = pathlib.Path(scheme)
    assert scheme.is_file(), scheme
    assert scheme.name == f"title-bar-{variant}.colors", text
    return variant


def main() -> int:
    session = start_real_session(first_run=True, webengine=True, require_webengine=True)
    from aqt.theme import theme_manager
    from PyQt6.QtCore import QEvent
    from PyQt6.QtGui import QGuiApplication
    from PyQt6.QtWidgets import QApplication, QMessageBox

    from Ankimon.ankimon_items_web import shop_obj
    from Ankimon.singletons import get_items_window, get_settings_window

    settings = session.services.settings
    painted = []
    paint = shop_obj.paint_title_bar

    def record(target, theme):
        painted.append(theme)
        paint(target, theme)

    shop_obj.paint_title_bar = record
    window = get_items_window()
    assert not painted, "the title bar was painted before the window existed"
    window.show()

    def open_screen(screen):
        window.load_screen(screen)
        assert _wait_until(lambda: screen in window.ready_screens), screen
        # Only older browsers get the styles for them. The newest Anki has to stay as it is.
        extra = _run_javascript(
            window._views[screen].page(),
            "document.querySelectorAll('#older-anki').length",
        )
        older = int(qWebEngineChromiumVersion().split(".")[0]) < 134
        assert extra == older, (screen, "styles for older versions", extra)
        # An @supports that never holds would leave these out without a sign.
        drawn = _run_javascript(
            window._views[screen].page(),
            """(() => {
                const link = document.body.appendChild(document.createElement('a'));
                link.className = 'px-link out';
                const {webkitMaskImage} = getComputedStyle(link, '::after');
                link.remove();
                return webkitMaskImage.startsWith('url');
            })()""",
        )
        assert drawn, (screen, "the arrow of a link is a square")

    def check(theme, screens):
        for screen in screens:
            page = window._views[screen].page()
            state = _run_javascript(page, STATE)
            assert state == EXPECTED[theme], (screen, theme, state)
        assert painted[-1:] == [theme], f"title bar painted: {painted}"
        if QGuiApplication.platformName() == "xcb":
            assert _x11_theme(window) == theme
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

    # Closing drops the native window, and the next one starts with a plain bar.
    # Windows also resets the bar when Anki's palette changes.
    for reset in (
        lambda: (window.close(), window.show()),
        lambda: QApplication.sendEvent(
            window, QEvent(QEvent.Type.ApplicationPaletteChange)
        ),
    ):
        painted.clear()
        reset()
        check("light", ["items"])

    # KDE's Qt plugin clears the color in the same event, sometimes after us.
    painted.clear()
    if QGuiApplication.platformName() == "xcb":
        subprocess.run(
            ["xprop", "-id", str(int(window.winId()))]
            + ["-remove", "_KDE_NET_WM_COLOR_SCHEME"],
            check=True,
        )
    assert _wait_until(lambda: painted), "the title bar was not painted again"
    check("light", ["items"])

    # A message box is a QDialog too. The page color must not reach it, because
    # its text keeps Anki's color.
    def corner(parent):
        box = QMessageBox(parent)
        box.setText("Ankimon")
        return box.grab().toImage().pixelColor(2, 2).name()

    for theme in ("dark", "light"):
        settings.set(KEY, theme)
        window.apply_theme()
        assert corner(window) == corner(None), theme

    print(f"probe_real_web_theme: OK ({len(screens)} screens in both themes)")
    window.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
