"""The pixel UI's colors for the parts that can't link ``web/pixel-ui.css``.

The reviewer HUD lives in a closed shadow root, and the battle messages and pickers are
Qt widgets. They take their colors from here, so the stylesheet stays the only place that
defines one.
"""

import re
from functools import lru_cache
from pathlib import Path

_SHEET = Path(__file__).parent / "web" / "pixel-ui.css"
_COLOR = r"#[0-9a-fA-F]{3,8}|rgba?\([^)]*\)|white|black"

# Outfit under a name of its own, so that it can't change a card that asks for
# its own copy of the font. ``pixel_qt`` registers the same family for Qt.
FONT = "Ankimon Outfit"
FONT_STACK = (
    f'"{FONT}", -apple-system, BlinkMacSystemFont, "Segoe UI", system-ui, sans-serif'
)

TYPES = (
    *("normal", "fire", "water", "electric", "grass", "ice", "fighting", "poison"),
    *("ground", "flying", "psychic", "bug", "rock", "ghost", "dragon", "dark"),
    *("steel", "fairy"),
)

# The stepped corners of ``px-notch``. Set --step for larger steps.
NOTCH = (
    "polygon(0 var(--step), var(--step) var(--step), var(--step) 0,"
    " calc(100% - var(--step)) 0, calc(100% - var(--step)) var(--step),"
    " 100% var(--step), 100% calc(100% - var(--step)),"
    " calc(100% - var(--step)) calc(100% - var(--step)),"
    " calc(100% - var(--step)) 100%, var(--step) 100%,"
    " var(--step) calc(100% - var(--step)), 0 calc(100% - var(--step)))"
)


def _mix(color, other, share):
    """``color`` with a ``share`` of ``other`` in it."""
    pairs = ((int(c[i : i + 2], 16) for c in (color, other)) for i in (1, 3, 5))
    return "#" + "".join(f"{round(a + (b - a) * share):02x}" for a, b in pairs)


@lru_cache(maxsize=1)
def _palettes():
    text = re.sub(r"/\*.*?\*/", "", _SHEET.read_text(encoding="utf-8"), flags=re.S)

    def block(selector):
        body = re.search(rf"^{re.escape(selector)} \{{(.*?)^\}}", text, re.S | re.M)[1]
        return dict(re.findall(rf"--([\w-]+):\s*({_COLOR})\s*;", body))

    # Some parts write their dark value in place, as var(--name, <dark value>).
    dark = dict(re.findall(rf"var\(--([\w-]+),\s*({_COLOR})\)", text))
    dark.update(block(":root"))
    light = {**dark, **block(':root[data-theme="light"]')}
    # A type's name as plain text, --word-fire. The shade that a px-type has in the other
    # theme stands out from this one. Anki's cards are gray, so it needs a little more.
    pale = {**light, **block(':root[data-theme="light"] .px-type')}
    deep = {**dark, **block(':root:not([data-theme="light"]) .px-type')}
    for name in TYPES:
        dark[f"word-{name}"] = _mix(pale[f"type-{name}"], "#ffffff", 0.15)
        light[f"word-{name}"] = _mix(deep[f"type-{name}"], "#000000", 0.05)
    return {True: dark, False: light}


def colors(dark):
    """Every color of one palette by its variable's name: ``colors(True)["cursor"]``."""
    return _palettes()[bool(dark)]


def css_variables(dark, names):
    """The named colors as CSS declarations, for a rule that sets the palette."""
    palette = colors(dark)
    return " ".join(f"--{name}: {palette[name]};" for name in names)


_palettes()  # Read the file at startup, not during the first review.
