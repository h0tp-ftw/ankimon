"""Keep the pixel UI stylesheet, its guide and its example page in step."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "Ankimon"
CSS = (WEB / "web" / "pixel-ui.css").read_text(encoding="utf-8")
GUIDE = (ROOT / "docs" / "design-system.md").read_text(encoding="utf-8")
EXAMPLES = (ROOT / "docs" / "design-system" / "index.html").read_text(encoding="utf-8")
# Every page on the pixel UI: its folder and the name its three files share.
PAGES = [("ankimon_items_web", "settings"), ("ankimon_profile_web", "team")]


def _page(folder, name):
    return [
        (WEB / folder / f"{name}.{kind}").read_text(encoding="utf-8")
        for kind in ("html", "js", "css")
    ]


def _classes(text):
    return set(re.findall(r"\bpx-[a-z]+\b", text))


def test_every_part_is_documented_and_shown():
    parts = _classes(re.sub(r"/\*.*?\*/", "", CSS, flags=re.S))
    assert parts, "pixel-ui.css defines no parts"
    assert parts == _classes(GUIDE), "update the parts table in docs/design-system.md"
    assert parts == _classes(EXAMPLES), "show the part in docs/design-system/index.html"
    for folder, name in PAGES:
        used = set().union(*map(_classes, _page(folder, name)))
        assert used <= parts, f"{name} uses a part that pixel-ui.css does not define"


@pytest.mark.parametrize("folder, name", PAGES)
def test_pages_use_the_shared_stylesheet(folder, name):
    page, _script, layout = _page(folder, name)
    assert page.index("../web/pixel-ui.css") < page.index(f'href="{name}.css')
    assert re.search(r'<body class="[^"]*\bpixel-ui\b', page)
    assert "@font-face" not in layout and "--cursor:" not in layout


@pytest.mark.parametrize("folder, name", [(None, "pixel-ui"), *PAGES])
def test_corners_are_stepped_and_nothing_loads_from_the_internet(folder, name):
    text = _page(folder, name)[2] if folder else CSS
    radii = set(re.findall(r"border-radius:\s*([^;]+);", text)) - {"0"}
    assert not radii, f"{name}.css rounds a corner: {radii}"
    remote = re.findall(r"url\(\s*[\"']?(?:https?:)?//[^)]*", text)
    assert not remote, f"{name}.css loads {remote}"


def test_agents_guide_points_to_the_design_system():
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "docs/design-system.md" in agents and "pixel-ui.css" in agents
