"""The title menu of the web shell: one list of places for every screen (#1216).

harness/checks/probe_real_menu_selector.py checks how it behaves in a browser.
"""

import re
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "src" / "Ankimon"
SCRIPT = (SRC / "ankimon_items_web" / "nav-switcher.js").read_text("utf-8")
SHELL = (SRC / "ankimon_items_web" / "shop_obj.py").read_text("utf-8")
PAGES = {
    "items": "ankimon_items_web/shop.html",
    "ankidex": "ankidex/ankidex.html",
    "team": "ankimon_profile_web/team.html",
    "pc": "ankimon_pc_web/pc.html",
    "leaderboard": "ankimon_leaderboard_web/leaderboard.html",
    "profile": "ankimon_profile_web/profile.html",
    "settings": "ankimon_items_web/settings.html",
    "mobile": "ankimon_mobile_web/mobile.html",
    "history": "ankimon_mobile_web/history.html",
    "update_manager": "ankimon_manager_web/update_manager/update_manager.html",
    "backup_manager": "ankimon_manager_web/backup_manager/backup_manager.html",
}
PLACES = dict(re.findall(r"\{id: '(\w+)', name: '[^']+', icon: '([\w-]+)'\}", SCRIPT))


def test_menu_lists_every_screen_but_battle_history():
    assert set(PLACES) == set(PAGES) - {"history"}
    assert set(PAGES) == set(re.findall(r'^SCREEN_\w+ = "(\w+)"', SHELL, re.MULTILINE))
    order = list(PLACES)
    assert order.index("update_manager") < order.index("backup_manager")


@pytest.mark.parametrize("place", PLACES)
def test_every_place_has_a_bridge_slot(place):
    slot = "open" + "".join(part.capitalize() for part in place.split("_"))
    assert re.search(rf"@pyqtSlot\(\)\n    def {slot}\(self\):", SHELL), slot


@pytest.mark.parametrize("screen, path", PAGES.items(), ids=PAGES)
def test_page_holds_the_title_and_leaves_the_menu_to_the_script(screen, path):
    page = (SRC / path).read_text("utf-8")
    assert f'class="nav-switcher pixel-ui" data-screen="{screen}"' in page
    assert 'role="menuitem"' not in page, "add places to nav-switcher.js"
    assert re.search(r'<script src="[./\w]*nav-switcher\.js\?v=', page)

    title = re.search(
        r'<button id="nav-trigger" class="nav-trigger px-name".*?</button>',
        page,
        re.DOTALL,
    )
    icon = PLACES["mobile" if screen == "history" else screen]
    assert f"/{icon}.png" in title[0], "the title and its place show different items"


@pytest.mark.parametrize("screen, path", PAGES.items(), ids=PAGES)
def test_older_pages_keep_their_own_colors(screen, path):
    """pixel-ui.css comes first there, so that it restyles only the menu."""
    page = (SRC / path).read_text("utf-8")
    sheets = re.findall(r'<link rel="stylesheet" href="([^"?]+)', page)
    names = [
        sheet.rsplit("/", 1)[-1] for sheet in sheets if not sheet.startswith("http")
    ]
    assert "nav-switcher.css" in names
    if not re.search(r'<body class="[^"]*\bpixel-ui\b', page):
        assert names[0] == "pixel-ui.css"


def test_pixel_font_does_not_replace_the_font_of_older_pages():
    pixel = (SRC / "web" / "pixel-ui.css").read_text("utf-8")
    faces = re.findall(r"@font-face \{[^}]*font-family: ([^;]+);", pixel)
    assert faces == ['"Pixel UI"', '"Pixel UI Book"', '"Pokemon GB"']
    # The last one is for an easter egg in Updates, and for nothing else.
    users = {
        sheet.name
        for sheet in SRC.rglob("*.css")
        if '"Pokemon GB"' in sheet.read_text("utf-8")
    }
    assert users == {"pixel-ui.css", "update_manager.css"}
