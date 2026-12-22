"""Keep the pixel UI stylesheet, its guide and its example page in step."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "Ankimon"
CSS = (WEB / "web" / "pixel-ui.css").read_text(encoding="utf-8")
GUIDE = (ROOT / "docs" / "design-system.md").read_text(encoding="utf-8")
EXAMPLES = (ROOT / "docs" / "design-system" / "index.html").read_text(encoding="utf-8")
SHELL = (WEB / "web" / "pixel-shell.css").read_text(encoding="utf-8")
# Each page on the pixel UI, with its scripts and its own stylesheet.
SCREENS = {
    "settings": ("ankimon_items_web", "settings.html", "settings.css", "settings.js"),
    "mobile": (
        "ankimon_mobile_web",
        "mobile.html",
        "mobile.css",
        "mobile.js",
        "menu.js",
    ),
    "history": (
        "ankimon_mobile_web",
        "history.html",
        "mobile.css",
        "history.js",
        "menu.js",
    ),
}


def _screen(name):
    folder, *files = SCREENS[name]
    return [(WEB / folder / file).read_text(encoding="utf-8") for file in files]


def _classes(text):
    return set(re.findall(r"\bpx-[a-z]+\b", text))


def test_every_part_is_documented_and_shown():
    parts = _classes(re.sub(r"/\*.*?\*/", "", CSS, flags=re.S))
    assert parts, "pixel-ui.css defines no parts"
    assert parts == _classes(GUIDE), "update the parts table in docs/design-system.md"
    assert parts == _classes(EXAMPLES), "show the part in docs/design-system/index.html"
    for name in SCREENS:
        used = _classes(SHELL).union(*map(_classes, _screen(name)))
        assert used <= parts, f"{name} uses a part that pixel-ui.css does not define"


@pytest.mark.parametrize("name", SCREENS)
def test_screens_use_the_shared_stylesheets(name):
    page, layout, *_scripts = _screen(name)
    order = ["../web/pixel-ui.css", "../web/pixel-shell.css", SCREENS[name][2]]
    found = [page.index(f'href="{sheet}') for sheet in order]
    assert found == sorted(found), f"link these in order: {order}"
    assert re.search(r'<body class="[^"]*\bpixel-ui\b', page)
    assert "page-title" in page and "page-help" in page
    assert "@font-face" not in layout and "--cursor:" not in layout


@pytest.mark.parametrize("name", SCREENS)
def test_corners_are_stepped_and_nothing_loads_from_the_internet(name):
    page, layout, *_scripts = _screen(name)
    for text in (CSS, SHELL, layout):
        radii = set(re.findall(r"border-radius:\s*([^;]+);", text)) - {"0"}
        assert not radii, f"a corner is rounded: {radii}"
        remote = re.findall(r"url\(\s*[\"']?(?:https?:)?//[^)]*", text)
        assert not remote, f"a stylesheet loads {remote}"
    assert not re.search(r'(?:href|src)="(?:https?:)?//', page), "Qt can block it"


def test_agents_guide_points_to_the_design_system():
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "docs/design-system.md" in agents and "pixel-ui.css" in agents
