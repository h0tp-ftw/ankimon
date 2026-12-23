"""The web shell's title bar (#1195): what each system is asked to paint.

Real windows are covered by harness/checks/probe_real_web_theme.py.
"""

import configparser
import ctypes
import sys
from types import SimpleNamespace

import pytest

from Ankimon.ankimon_items_web import title_bar, web_theme
from test_web_theme import _contrast

THEMES = (web_theme.DARK, web_theme.LIGHT)


def _on(monkeypatch, platform, scheme="light"):
    """Pretend that Qt runs on ``platform``.

    The modules are replaced as a whole, because other tests leave stubs behind.
    """
    app = SimpleNamespace(
        platformName=lambda: platform,
        styleHints=lambda: SimpleNamespace(colorScheme=lambda: scheme),
    )
    qt = SimpleNamespace(ColorScheme=SimpleNamespace(Unknown="unknown"))
    for name, module in (
        ("PyQt6", SimpleNamespace()),
        ("PyQt6.QtCore", SimpleNamespace(Qt=qt)),
        ("PyQt6.QtGui", SimpleNamespace(QGuiApplication=app)),
    ):
        monkeypatch.setitem(sys.modules, name, module)


@pytest.mark.parametrize("platform", ["offscreen", "minimal", "wayland"])
def test_other_platforms_never_use_the_window_id(monkeypatch, platform):
    """There it is not a system handle, and using it as one can crash Anki."""
    _on(monkeypatch, platform)
    title_bar.paint_title_bar(object(), web_theme.DARK)  # has no winId()


@pytest.mark.parametrize("platform", ["cocoa", "windows", "xcb"])
def test_a_missing_system_library_is_harmless(monkeypatch, capsys, platform):
    def missing(*args):
        raise OSError("not found")

    _on(monkeypatch, platform)
    monkeypatch.setattr(ctypes, "CDLL", missing)
    monkeypatch.setattr(ctypes, "WinDLL", missing, raising=False)
    title_bar.paint_title_bar(SimpleNamespace(winId=lambda: 1), web_theme.DARK)
    assert "could not color the title bar" in capsys.readouterr().err


class _Dwm:
    """Stands in for DwmSetWindowAttribute and refuses what an old Windows would."""

    def __init__(self, refuses=()):
        self.refuses = refuses
        self.values = {}

    def __call__(self, hwnd, attribute, value, size):
        assert (hwnd, size) == (7, 4)
        if attribute in self.refuses:
            return -2147024809  # E_INVALIDARG
        self.values[attribute] = value._obj.value
        return 0


def _paint_windows(monkeypatch, theme, scheme="light", refuses=()):
    dwm = _Dwm(refuses)
    monkeypatch.setattr(
        ctypes,
        "WinDLL",
        lambda name: SimpleNamespace(DwmSetWindowAttribute=dwm),
        raising=False,
    )
    _on(monkeypatch, "windows", scheme)
    title_bar.paint_title_bar(SimpleNamespace(winId=lambda: 7), theme)
    return dwm.values


@pytest.mark.parametrize(
    "theme, expected",
    [
        # Windows wants 0x00bbggrr: #0d1117 and #f6f8fa backwards.
        (web_theme.DARK, {20: 1, 35: 0x0017110D}),
        (web_theme.LIGHT, {20: 0, 35: 0x00FAF8F6}),
    ],
)
def test_windows_11_gets_the_page_color(monkeypatch, theme, expected):
    assert _paint_windows(monkeypatch, theme) == expected


def test_windows_10_gets_a_dark_bar(monkeypatch):
    assert _paint_windows(monkeypatch, web_theme.DARK, refuses=(35,)) == {20: 1}
    assert _paint_windows(monkeypatch, web_theme.DARK, refuses=(20, 35)) == {19: 1}


def test_a_windows_contrast_theme_keeps_its_own_bar(monkeypatch):
    values = _paint_windows(monkeypatch, web_theme.DARK, "unknown")
    assert values[35] == 0xFFFFFFFF


@pytest.mark.parametrize("theme", THEMES)
def test_kde_scheme_matches_the_page_and_is_readable(theme):
    scheme = configparser.ConfigParser()
    path = web_theme.__file__.replace("web_theme.py", f"title-bar-{theme}.colors")
    assert scheme.read(path), "KWin is given this file's path"

    def color(name):
        return "#{:02x}{:02x}{:02x}".format(*map(int, scheme["WM"][name].split(",")))

    page = web_theme.WINDOW_BACKGROUND[theme]
    for state in ("active", "inactive"):
        assert color(f"{state}Background") == page
        assert _contrast(color(f"{state}Foreground"), page) >= 4.5
    assert color("frame") == color("inactiveFrame") == page
