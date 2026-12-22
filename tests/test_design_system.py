"""Keep the pixel UI stylesheet, its guide, its example page and its screens in step."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "Ankimon"
CSS = (WEB / "web" / "pixel-ui.css").read_text(encoding="utf-8")
GUIDE = (ROOT / "docs" / "design-system.md").read_text(encoding="utf-8")
EXAMPLES = (ROOT / "docs" / "design-system" / "index.html").read_text(encoding="utf-8")
ITEMS_WEB = WEB / "ankimon_items_web"
# Screens on the pixel UI: page, script and layout.
SCREENS = {
    "settings": ("settings.html", "settings.js", "settings.css"),
    "items": ("shop.html", "shop.js", "items.css"),
}


@pytest.fixture(params=SCREENS)
def screen(request):
    return [(ITEMS_WEB / name).read_text(encoding="utf-8") for name in SCREENS[request.param]]


def _classes(text):
    return set(re.findall(r"\bpx-[a-z]+\b", text))


def test_every_part_is_documented_and_shown():
    parts = _classes(re.sub(r"/\*.*?\*/", "", CSS, flags=re.S))
    assert parts, "pixel-ui.css defines no parts"
    assert parts == _classes(GUIDE), "update the parts table in docs/design-system.md"
    assert parts == _classes(EXAMPLES), "show the part in docs/design-system/index.html"


def test_screens_use_only_shared_parts(screen):
    used = set().union(*map(_classes, screen))
    assert used <= _classes(CSS), "uses a part that pixel-ui.css does not define"


def test_screens_load_the_shared_stylesheets_first(screen):
    page, _script, layout = screen
    sheets = re.findall(r'<link rel="stylesheet" href="([^"?]+)', page)
    pixel = sheets.index("../web/pixel-ui.css")
    assert sheets[pixel + 1] == "pixel-shell.css"
    assert sheets[pixel + 2] in {"settings.css", "items.css"}
    assert re.search(r'<body class="[^"]*\bpixel-ui\b', page)
    assert "@font-face" not in layout and "--cursor:" not in layout


def test_corners_are_stepped_and_nothing_loads_from_the_internet():
    sheets = ("pixel-shell.css", *(layout for _, _, layout in SCREENS.values()))
    texts = {name: (ITEMS_WEB / name).read_text(encoding="utf-8") for name in sheets}
    for name, text in {"pixel-ui.css": CSS, **texts}.items():
        radii = set(re.findall(r"border-radius:\s*([^;]+);", text)) - {"0"}
        assert not radii, f"{name} rounds a corner: {radii}"
        remote = re.findall(r"url\(\s*[\"']?(?:https?:)?//[^)]*", text)
        assert not remote, f"{name} loads {remote}"


def test_agents_guide_points_to_the_design_system():
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "docs/design-system.md" in agents and "pixel-ui.css" in agents
