"""Structural guard for the reviewer HUD's stylesheet.

The stylesheet goes into the HUD's shadow root. A malformed rule in there raises
nothing, breaks no import and trips no linter: the browser just drops what it
cannot parse. An unclosed block is worse than that — it swallows every rule
written after it. These read the stylesheet that the add-on really emits and
check its shape. ``harness/checks/probe_real_hud_css.py`` renders it.
"""

import importlib
import re
import sys
import types
from pathlib import Path

import pytest

SRC = Path(__file__).parent.parent / "src" / "Ankimon"

# A package of its own, so that the mocks of other tests can't reach it.
_package = types.ModuleType("_hud_css")
_package.__path__ = [str(SRC)]
sys.modules["_hud_css"] = _package
create_css = importlib.import_module(
    "_hud_css.functions.create_css_for_reviewer"
).create_css_for_reviewer
markup = importlib.import_module("_hud_css.functions.create_gui_functions")

STYLED = create_css(True, False)
PLAIN_DARK = create_css(False, True)
SHEETS = pytest.mark.parametrize("css", [STYLED, PLAIN_DARK], ids=["styled", "plain"])


def _rules(css):
    """Every (selector, body) pair, also of the rules inside an @media block."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    css = re.sub(r"@keyframes [\w-]+ \{(?:[^{}]*\{[^{}]*\})*\s*\}", "", css)
    return [
        (" ".join(selector.split()), body)
        for selector, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css)
    ]


def _split(selector):
    """The parts of a selector list. A comma inside :is() doesn't separate them."""
    return [part.strip() for part in re.split(r",(?![^(]*\))", selector)]


def _colors_of(selector):
    body = next(body for name, body in _rules(STYLED) if name == selector)
    return dict(re.findall(r"--([\w-]+):\s*([^;]+);", body))


@SHEETS
def test_hud_css_braces_are_balanced(css):
    assert css.count("{") == css.count("}"), (
        "unbalanced braces in the HUD stylesheet — an unclosed rule silently "
        "swallows every rule that follows it"
    )


@SHEETS
def test_no_selector_opens_a_block_it_never_fills(css):
    """Two selector lines stacked back to back mean the first block is never
    closed (or, worse, parses as CSS nesting and quietly matches nothing).
    An at-rule such as ``@media`` legitimately wraps a selector, so it is the
    one opener allowed to be followed by another."""
    lines = [line.strip() for line in css.splitlines() if line.strip()]
    for first, second in zip(lines, lines[1:]):
        if not first.endswith("{") or first.startswith("@"):
            continue
        assert not second.endswith("{"), (
            f"selector {first!r} opens a block whose next line {second!r} "
            "opens another — the first block is never filled or closed"
        )


@SHEETS
def test_every_rule_hangs_off_the_hud_itself(css):
    """The stylesheet is injected into a closed shadow root whose host is
    appended to <html>. A selector that leans on Anki's page (``.night_mode x``,
    ``body.dark x``) can't cross the shadow boundary, and <body> is not even an
    ancestor of the host, so it would never match. Anki's theme reaches the HUD
    as a class on #ankimon-hud instead."""
    rules = _rules(css)
    assert rules
    for selector, _ in rules:
        for part in _split(selector.split("{")[-1]):
            assert re.match(r"#ankimon-hud(\.night_mode)?($|[ .])", part), part


def test_hud_markup_carries_ankis_theme_as_a_class():
    """The night-mode class must be on #ankimon-hud itself — that is the only
    theme signal that survives the shadow boundary."""
    source = (SRC / "pyobj" / "reviewer_obj.py").read_text(encoding="utf-8")
    assert '<div id="ankimon-hud" class="night_mode">' in source, (
        "the HUD no longer emits Anki's theme as a class on #ankimon-hud"
    )
    for css in (STYLED, PLAIN_DARK):
        assert "#ankimon-hud.night_mode" in css, (
            "no rule consumes the night_mode class, so dark mode styles nothing"
        )


@SHEETS
def test_no_hud_rule_keys_off_the_operating_system_theme(css):
    """``prefers-color-scheme`` reports the OS, never Anki. The HUD takes its
    theme from ``theme_manager.night_mode`` (the resolved flag, which already
    folds in the OS for Anki's "Automatic"), so a media query would be a second,
    contradicting source of truth: it darkened the HUD for a user who
    deliberately ran Anki light on a dark desktop."""
    assert "prefers-color-scheme" not in css


def test_both_themes_give_every_color_the_hud_uses():
    """A color that only one theme sets would keep the other theme's value, as
    the outline of the old pills once did."""
    light, dark = _colors_of("#ankimon-hud"), _colors_of("#ankimon-hud.night_mode")
    assert light.keys() == dark.keys()
    assert light != dark
    styled = Path(SRC / "functions" / "create_gui_functions.py").read_text("utf-8")
    used = set(re.findall(r"var\(--([\w-]+)", STYLED + styled))
    # These come with a part: from its own rule or from its markup. The page's
    # script sets the card's color. "status-" and "word-" are the start of the colors
    # of a condition and of a type's name.
    parts = {"step", "fill", "level", "bar", "card", "edge", "type"}
    parts |= {"status-", "word-"}
    assert used - light.keys() == parts


def test_every_condition_has_a_box_that_its_name_can_be_read_on():
    def light(color):
        parts = [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
        r, g, b = (
            p / 12.92 if p <= 0.04045 else ((p + 0.055) / 1.055) ** 2.4 for p in parts
        )
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    palette = _colors_of("#ankimon-hud") | {"type-paper": "#ffffff"}
    assert set(markup._DARK_BOXES) < set(markup.status_names)
    for status in markup.status_names:
        ink = "type-paper" if status in markup._DARK_BOXES else "type-ink"
        low, high = sorted(light(palette[key]) for key in (ink, f"status-{status}"))
        assert (high + 0.05) / (low + 0.05) >= 4.5, status


def test_a_shiny_name_has_the_foil_of_the_pixel_ui():
    """The HUD can't link pixel-ui.css, so it repeats ``px-shiny`` and ``px-gift``."""
    sheet = (SRC / "web" / "pixel-ui.css").read_text("utf-8")

    def foil(css):
        gradient = re.search(
            r"linear-gradient\(105deg,(.*?55%, var\(--shiny\) 0)\)", css, re.S
        )
        steps = re.search(r"@keyframes [\w-]*shiny-glint \{(.*?\})\s*\}", css, re.S)
        timing = re.search(r"shiny-glint (5s steps\(\d+\) infinite)", css)
        return [" ".join(part[1].split()) for part in (gradient, steps, timing)]

    assert foil(STYLED) == foil(sheet)
    for part in (
        r"{ (--shiny: var\(--gift\); --shiny-glint: var\(--gift-glint\);) }",
        r"gift-pulse (2\.4s steps\(12\) infinite alternate)",
        r"(brightness\(1\.25\) drop-shadow\(0 0 var\(--gift-blur)",
    ):
        assert re.search(part, STYLED)[1] == re.search(part, sheet)[1]

    def shiny_gift(css):
        found = [
            re.search(part, css, re.S)[1]
            for part in (
                r"(background-image: linear-gradient\([^;]*--gift-gold[^;]*;.*?)\}",
                r"@keyframes [\w-]*gift-flow \{ (.*?\}) \}",
                r"gift-flow (9s steps\(\d+\) infinite)",
                r"gift-glow (2\.4s steps\(12\) infinite alternate)",
            )
        ]
        return [" ".join(part.split()) for part in found]

    assert shiny_gift(STYLED) == shiny_gift(sheet)
    # Brighter, the gold would be white.
    for css in (STYLED, sheet):
        glow = css[css.index("gift-glow {") :].split("@keyframes")[0]
        assert "drop-shadow" in glow and "brightness" not in glow
    for name in ("shiny-glint", "gift-flow"):
        moving = STYLED.index(f"animation: ankimon-{name}")
        before = STYLED[:moving].rindex("@media")
        assert STYLED[before:].startswith(
            "@media (prefers-reduced-motion: no-preference)"
        )


def test_the_stylesheet_adds_no_color_and_no_round_corner_of_its_own():
    palette = {*_colors_of("#ankimon-hud").values()}
    palette |= {*_colors_of("#ankimon-hud.night_mode").values()}
    assert set(re.findall(r"#[0-9a-fA-F]{3,8}\b", STYLED)) <= palette
    assert "border-radius" not in STYLED


def test_the_xp_label_has_one_look():
    """A later rule for #xp_text once overrode its own styling. Nothing styles it
    by its id."""
    assert "#xp_text" not in STYLED
    source = (SRC / "functions" / "create_gui_functions.py").read_text("utf-8")
    assert '<span id="xp_text" class="label">' in source


def test_styling_off_emits_css_only_to_be_readable_in_dark_mode():
    assert create_css(False, False) == ""
    assert "!important" in PLAIN_DARK  # The status has its own inline color.
    assert len(_rules(PLAIN_DARK)) == 1


def test_sprite_shake_respects_reduced_motion():
    """Reduced motion stops inline shake animations in both the stylesheet and
    the portal's base rules."""
    reduced = re.search(
        r"@media \(prefers-reduced-motion: reduce\)\s*\{([^{}]*\{[^{}]*\})\s*\}",
        STYLED,
    )
    assert reduced, "missing prefers-reduced-motion: reduce block in HUD CSS"
    assert "#ankimon-hud .sprite img" in reduced.group(1)
    assert "animation: none !important;" in reduced.group(1)

    portal = (SRC / "web" / "ankimon_hud_portal.js").read_text(encoding="utf-8")
    portal_reduced = re.search(
        r"@media \(prefers-reduced-motion: reduce\)\s*\{([^{}]*\{[^{}]*\})\s*\}",
        portal,
    )
    assert portal_reduced, "missing prefers-reduced-motion: reduce block in HUD portal"
    assert "#PokeImage > img, #MyPokeImage > img" in portal_reduced.group(1)
    assert "animation: none !important;" in portal_reduced.group(1)
