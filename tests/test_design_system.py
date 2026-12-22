"""Keep the pixel UI stylesheet, its guide and its example page in step."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "Ankimon"
CSS = (WEB / "web" / "pixel-ui.css").read_text(encoding="utf-8")
GUIDE = (ROOT / "docs" / "design-system.md").read_text(encoding="utf-8")
EXAMPLES = (ROOT / "docs" / "design-system" / "index.html").read_text(encoding="utf-8")
SCREENS = {
    name: [
        (WEB / folder / f"{name}.{kind}").read_text(encoding="utf-8")
        for kind in ("html", "js", "css")
    ]
    for name, folder in (
        ("settings", "ankimon_items_web"),
        ("update_manager", "ankimon_manager_web/update_manager"),
    )
}


def _classes(text):
    return set(re.findall(r"\bpx-[a-z]+\b", text))


def test_every_part_is_documented_and_shown():
    parts = _classes(re.sub(r"/\*.*?\*/", "", CSS, flags=re.S))
    assert parts, "pixel-ui.css defines no parts"
    assert parts == _classes(GUIDE), "update the parts table in docs/design-system.md"
    assert parts == _classes(EXAMPLES), "show the part in docs/design-system/index.html"
    for name, files in SCREENS.items():
        unknown = set().union(*map(_classes, files)) - parts
        assert not unknown, f"{name} uses parts that pixel-ui.css does not define"


@pytest.mark.parametrize("name", SCREENS)
def test_screens_use_the_shared_stylesheet(name):
    page, _script, layout = SCREENS[name]
    assert page.index("web/pixel-ui.css") < page.index(f'href="{name}.css')
    assert re.search(r'<body class="[^"]*\bpixel-ui\b', page)
    assert "@font-face" not in layout and "--cursor:" not in layout


def test_corners_are_stepped_and_nothing_loads_from_the_internet():
    layouts = {f"{name}.css": files[2] for name, files in SCREENS.items()}
    parts = (WEB / "ankimon_manager_web" / "update_manager").rglob("*.css")
    layouts.update({path.name: path.read_text(encoding="utf-8") for path in parts})
    for name, text in {"pixel-ui.css": CSS, **layouts}.items():
        radii = set(re.findall(r"border-radius:\s*([^;]+);", text)) - {"0"}
        assert not radii, f"{name} rounds a corner: {radii}"
        remote = re.findall(r"url\(\s*[\"']?(?:https?:)?//[^)]*", text)
        assert not remote, f"{name} loads {remote}"


def test_agents_guide_points_to_the_design_system():
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "docs/design-system.md" in agents and "pixel-ui.css" in agents
