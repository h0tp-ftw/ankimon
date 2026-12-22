"""Keep the pixel UI stylesheet, its guide and its example page in step."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "Ankimon"
CSS = (WEB / "web" / "pixel-ui.css").read_text(encoding="utf-8")
GUIDE = (ROOT / "docs" / "design-system.md").read_text(encoding="utf-8")
EXAMPLES = (ROOT / "docs" / "design-system" / "index.html").read_text(encoding="utf-8")
# Every screen on the pixel UI. Add a screen here when it moves over.
SCREENS = {
    "settings": WEB / "ankimon_items_web",
    "profile": WEB / "ankimon_profile_web",
}


def _screen(name):
    """The page, script and layout stylesheet of a screen."""
    return [
        (SCREENS[name] / f"{name}.{kind}").read_text(encoding="utf-8")
        for kind in ("html", "js", "css")
    ]


def _classes(text):
    return set(re.findall(r"\bpx-[a-z]+\b", text))


def test_every_part_is_documented_and_shown():
    parts = _classes(re.sub(r"/\*.*?\*/", "", CSS, flags=re.S))
    assert parts, "pixel-ui.css defines no parts"
    assert parts == _classes(GUIDE), "update the parts table in docs/design-system.md"
    assert parts == _classes(EXAMPLES), "show the part in docs/design-system/index.html"
    for name in SCREENS:
        used = set().union(*map(_classes, _screen(name)))
        assert used <= parts, f"{name} uses a part that pixel-ui.css does not define"


@pytest.mark.parametrize("name", SCREENS)
def test_screen_uses_the_shared_stylesheets(name):
    page, _script, layout = _screen(name)
    own = page.index(f'href="{name}.css')
    assert page.index("../web/pixel-ui.css") < own
    assert page.index("nav-switcher.css") < own, "the layout adjusts the shell menu"
    assert re.search(r'<body class="[^"]*\bpixel-ui\b', page)
    assert "@font-face" not in layout and "--cursor:" not in layout


@pytest.mark.parametrize("name", SCREENS)
def test_dropdowns_open_the_pixel_menu(name):
    """Without the script, a dropdown opens the system's own menu."""
    page, script, _layout = _screen(name)
    if "<select" in page or "createElement('select')" in script:
        assert "../web/pixel-menu.js" in page
    menu = (WEB / "web" / "pixel-menu.js").read_text(encoding="utf-8")
    assert "innerHTML" not in menu, "a choice can be a name from a save"


def test_shell_menu_needs_no_other_stylesheet():
    """Its colors must exist on a screen that loads only the pixel UI."""
    menu = (WEB / "ankimon_items_web" / "nav-switcher.css").read_text(encoding="utf-8")
    missing = set(re.findall(r"var\((--[\w-]+)\)", menu)) - set(
        re.findall(r"^\s*(--[\w-]+):", CSS, flags=re.M)
    )
    assert not missing, f"add a fallback in nav-switcher.css: {missing}"


def test_corners_are_stepped_and_nothing_loads_from_the_internet():
    sheets = {"pixel-ui.css": CSS} | {f"{n}.css": _screen(n)[2] for n in SCREENS}
    for name, text in sheets.items():
        radii = set(re.findall(r"border-radius:\s*([^;]+);", text)) - {"0"}
        assert not radii, f"{name} rounds a corner: {radii}"
        remote = re.findall(r"url\(\s*[\"']?(?:https?:)?//[^)]*", text)
        assert not remote, f"{name} loads {remote}"


def test_agents_guide_points_to_the_design_system():
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "docs/design-system.md" in agents and "pixel-ui.css" in agents
