"""The HUD, the battle messages and the pickers take their colors from the stylesheet."""

import importlib.util
import re
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "src" / "Ankimon"
spec = importlib.util.spec_from_file_location(
    "_pixel_theme_test", SRC / "pixel_theme.py"
)
theme = importlib.util.module_from_spec(spec)
spec.loader.exec_module(theme)


def _contrast(one, other):
    def light(color):
        color = {"white": "#ffffff", "black": "#000000"}.get(color, color)
        parts = [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
        r, g, b = (
            p / 12.92 if p <= 0.04045 else ((p + 0.055) / 1.055) ** 2.4 for p in parts
        )
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    low, high = sorted((light(one), light(other)))
    return (high + 0.05) / (low + 0.05)


def test_colors_come_from_the_stylesheet():
    sheet = (SRC / "web" / "pixel-ui.css").read_text(encoding="utf-8")
    light = sheet[sheet.index(':root[data-theme="light"] {') :]
    for dark, text in ((True, sheet), (False, light)):
        expected = re.search(r"--cursor: (#\w+);", text)[1]
        assert theme.colors(dark)["cursor"] == expected


def test_a_dark_value_written_in_place_is_found():
    # The stylesheet names it only for light mode: var(--on-accent, #081422).
    assert theme.colors(True)["on-accent"] == "#081422"
    assert theme.colors(False)["on-accent"] == "#ffffff"


def test_variables_can_go_into_any_rule():
    assert theme.css_variables(True, ["bg-dark", "hp"]) == (
        f"--bg-dark: {theme.colors(True)['bg-dark']}; --hp: {theme.colors(True)['hp']};"
    )


@pytest.mark.parametrize("dark", [True, False], ids=["dark", "light"])
@pytest.mark.parametrize("surface", ["bg-dark", "bg-card"])
@pytest.mark.parametrize("ink", ["text-bright", "text-muted", "value", "hp", "danger"])
def test_text_over_the_card_is_readable(dark, surface, ink):
    palette = theme.colors(dark)
    assert _contrast(palette[ink], palette[surface]) >= 4.5
