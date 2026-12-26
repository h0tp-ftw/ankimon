"""Keep the pixel UI stylesheet, its guide and its example page in step."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "Ankimon"
CSS = (WEB / "web" / "pixel-ui.css").read_text(encoding="utf-8")
GUIDE = (ROOT / "docs" / "design-system.md").read_text(encoding="utf-8")
EXAMPLES = (ROOT / "docs" / "design-system" / "index.html").read_text(encoding="utf-8")
MENU_CSS = (WEB / "ankimon_items_web" / "nav-switcher.css").read_text(encoding="utf-8")
SHELL_CSS = (WEB / "ankimon_items_web" / "pixel-shell.css").read_text(encoding="utf-8")
# Page, scripts and layout of every screen on the pixel UI. Add a screen here when
# it moves to it.
SCREENS = {
    name: [
        "\n".join(
            (WEB / folder / file).read_text(encoding="utf-8") for file in part.split()
        )
        for part in parts
    ]
    for name, folder, *parts in (
        (
            "settings",
            "ankimon_items_web",
            "settings.html",
            "settings.js",
            "settings.css",
        ),
        ("items", "ankimon_items_web", "shop.html", "shop.js", "items.css"),
        ("ankidex", "ankidex", "ankidex.html", "ankidex.js", "ankidex.css"),
        (
            "profile",
            "ankimon_profile_web",
            "profile.html",
            "profile.js gift.js",
            "profile.css gift.css",
        ),
        (
            "backup_manager",
            "ankimon_manager_web/backup_manager",
            "backup_manager.html",
            "backup_manager.js",
            "backup_manager.css",
        ),
        (
            "wishlist_popup",
            "dialog_boxes/item_wishlist",
            "wishlist_popup.html",
            "wishlist_popup.js",
            "wishlist_popup.css",
        ),
        (
            "anki_update",
            "dialog_boxes/anki_update",
            "anki_update.html",
            "anki_update.js",
            "anki_update.css",
        ),
        (
            "update_manager",
            "ankimon_manager_web/update_manager",
            "update_manager.html",
            "update_manager.js",
            "update_manager.css",
        ),
        (
            "ankisync",
            "ankisync_web",
            "ankisync.html",
            "ankisync.js",
            "ankisync.css",
        ),
        ("team", "ankimon_profile_web", "team.html", "team.js", "team.css"),
        ("pc", "ankimon_pc_web", "pc.html", "pc.js evolution.js", "pc.css"),
        (
            "mobile",
            "ankimon_mobile_web",
            "mobile.html",
            "mobile.js menu.js entrances.js",
            "mobile.css wreck.css",
        ),
        (
            "history",
            "ankimon_mobile_web",
            "history.html",
            "history.js menu.js",
            "mobile.css",
        ),
    )
}
# The two pages of Mobile & Web Reviews share one layout.
LAYOUTS = {name: f"{name}.css" for name in SCREENS} | {"history": "mobile.css"}


def _classes(text):
    return set(re.findall(r"\bpx-[a-z]+\b", text))


def test_every_part_is_documented_and_shown():
    parts = _classes(re.sub(r"/\*.*?\*/", "", CSS, flags=re.S))
    assert parts, "pixel-ui.css defines no parts"
    assert parts == _classes(GUIDE), "update the parts table in docs/design-system.md"
    assert parts == _classes(EXAMPLES), "show the part in docs/design-system/index.html"
    for name, files in {**SCREENS, "pixel-shell.css": [SHELL_CSS]}.items():
        unknown = set().union(*map(_classes, files)) - parts
        assert not unknown, f"{name} uses parts that pixel-ui.css lacks: {unknown}"


def test_every_modifier_is_documented_and_shown():
    css = re.sub(r"/\*.*?\*/", "", CSS, flags=re.S)
    modifiers = set(re.findall(r"\.px-[a-z]+(?::is\()?\.(?!px)([a-z]+)", css))
    assert {"primary", "chosen", "framed", "used"} <= modifiers
    for name in modifiers - {"over"}:  # pixel-menu.js adds that one by itself.
        assert f"`{name}`" in GUIDE, f"describe {name} in docs/design-system.md"
        assert re.search(rf'class="px-[^"]*\b{name}\b', EXAMPLES), (
            f"show {name} in docs/design-system/index.html"
        )


@pytest.mark.parametrize("name", [*SCREENS, "pixel-shell"])
def test_a_line_follows_its_corners(name):
    """Stepped corners cut an inset shadow open. ``--box`` draws a line that is whole."""
    sheet = LAYOUTS.get(name, f"{name}.css")
    layout = next(WEB.rglob(sheet)).read_text(encoding="utf-8")
    broken = re.findall(r"box-shadow:\s*inset 0 0 0 \d+px[^;]*", layout)
    assert not broken, f"use background: var(--box) in {name}: {broken}"


@pytest.mark.parametrize("name", SCREENS)
def test_screens_use_the_shared_stylesheet(name):
    page, _script, layout = SCREENS[name]
    assert page.index("../web/pixel-ui.css") < page.index(f'href="{LAYOUTS[name]}')
    assert re.search(r'<body class="[^"]*\bpixel-ui\b', page)
    assert "@font-face" not in layout and "--cursor:" not in layout
    assert not re.search(r'(?:href|src)="(?:https?:)?//', page), "Qt can block it"


@pytest.mark.parametrize("name", ["settings", "items", "pc", "mobile", "history"])
def test_shared_layout_loads_between_the_parts_and_the_page(name):
    page = SCREENS[name][0]
    sheets = re.findall(r'<link rel="stylesheet" href="([^"?]+)', page)
    pixel = sheets.index("../web/pixel-ui.css")
    shell, layout = sheets[pixel + 1 : pixel + 3]
    assert shell.split("/")[-1] == "pixel-shell.css" and layout == LAYOUTS[name]
    assert "page-title" in page
    # Items and the PC explain things in a panel instead of the dialogue box.
    assert ("page-panel" if name in ("items", "pc") else "page-help") in page


@pytest.mark.parametrize("name", SCREENS)
def test_dropdowns_open_the_pixel_menu(name):
    """Without the script, a dropdown opens the system's own menu."""
    page, script, _layout = SCREENS[name]
    # A stepper goes through its choices and has no menu.
    page = re.sub(r'px-stepper">.*?</select>', "", page, flags=re.DOTALL)
    if "<select" in page or "createElement('select')" in script:
        # Team opens its lists with the menu that holds a Pokémon's commands.
        assert "../web/pixel-menu.js" in page or "function openMenu(" in script
    menu = (WEB / "web" / "pixel-menu.js").read_text(encoding="utf-8")
    assert "innerHTML" not in menu, "a choice can be a name from a save"


@pytest.mark.parametrize("name", SCREENS)
def test_charts_load_their_script(name):
    page, script, _layout = SCREENS[name]
    if "px-chart" in page + script:
        scripts = re.findall(r'<script src="([^"?]+)', page)
        assert scripts.index("../web/pixel-chart.js") < len(scripts) - 1
        assert "pixelChart(" in script


def test_shell_menu_needs_no_other_stylesheet():
    """Its colors must exist on a screen that loads only the pixel UI."""
    missing = set(re.findall(r"var\((--[\w-]+)\)", MENU_CSS)) - set(
        re.findall(r"^\s*(--[\w-]+):", CSS, flags=re.M)
    )
    assert not missing, f"add a fallback in nav-switcher.css: {missing}"


@pytest.mark.parametrize("name", SCREENS)
def test_buttons_look_the_same_on_every_screen(name):
    """A page may size and place a px-button, but not draw it."""
    layout = re.sub(r"/\*.*?\*/", "", SCREENS[name][2], flags=re.S)
    for selector, rules in re.findall(r"([^{}]*\.px-button[^{}]*)\{([^}]*)\}", layout):
        drawn = re.findall(r"(?:^|;)\s*(background|box-shadow|clip-path|--step)", rules)
        assert not drawn, f"{selector.strip()} sets {drawn}"


def test_corners_are_stepped_and_nothing_loads_from_the_internet():
    layouts = {f"{name}.css": files[2] for name, files in SCREENS.items()}
    parts = (WEB / "ankimon_manager_web" / "update_manager").rglob("*.css")
    layouts.update({path.name: path.read_text(encoding="utf-8") for path in parts})
    layouts |= {"nav-switcher.css": MENU_CSS, "pixel-shell.css": SHELL_CSS}
    layouts |= {f"{name}.html": files[0] for name, files in SCREENS.items()}
    for name, text in {"pixel-ui.css": CSS, **layouts}.items():
        radii = set(re.findall(r"border-radius:\s*([^;]+);", text)) - {"0"}
        assert not radii, f"{name} rounds a corner: {radii}"
        remote = re.findall(r"url\(\s*[\"']?(?:https?:)?//[^)]*", text)
        assert not remote, f"{name} loads {remote}"


def test_fonts_ship_with_their_license():
    files = re.findall(r'url\("((?:fonts|assetts)/[^"]+)"\)', CSS)
    assert {"fonts/outfit-latin.woff2", "fonts/alegreya-italic.woff2"} < set(files)
    for file in files:
        assert (WEB / "web" / file).stat().st_size > 1_000, file
    licenses = [path.read_text("utf-8") for path in (WEB / "web/fonts").glob("OFL*")]
    for font in ("Outfit", "Alegreya"):
        assert any(f"The {font} Project Authors" in text for text in licenses), font


def test_exported_card_uses_the_font_that_ships():
    """A canvas falls back to a system font without a word if the name is wrong."""
    card = (WEB / "ankimon_profile_web" / "trainer-card.js").read_text(encoding="utf-8")
    family = re.findall(r'@font-face \{\s*font-family: "([^"]+)"', CSS)[0]
    fonts = re.findall(r"px (?:\"([^\"]+)\"|(\w+))[^`]*`", card)
    assert len(fonts) == 2 and {quoted for quoted, _bare in fonts} == {family}, fonts


def test_menu_and_dialogue_box_share_one_frame():
    """The menu's frame only adds a gradient, so both keep one outline and color."""
    outlines = {
        name: [
            (
                re.search(r"fill='(%23\w{6})'", image)[1],
                re.findall(r" d='([^']+)'", image),
            )
            for image in re.findall(rf"^    {name}: url\((.+)\);$", CSS, re.MULTILINE)
        ]
        for name in ("--frame", "--menu-frame")
    }
    assert len(outlines["--frame"]) == 2, "one frame for dark and one for light"
    assert outlines["--frame"] == outlines["--menu-frame"]
    assert ".px-box.px-box, .px-places::after {" in CSS


def test_shared_parts_hold_still_for_players_who_reduce_motion():
    allowed = r"@media \(prefers-reduced-motion: no-preference\) \{.*?^\}"
    moving = re.sub(allowed, "", CSS, flags=re.DOTALL | re.MULTILINE)
    assert "animation:" not in moving and "transition:" not in moving


def test_agents_guide_points_to_the_design_system():
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "docs/design-system.md" in agents and "pixel-ui.css" in agents


@pytest.mark.parametrize("name", ["items", "settings", "pc", "ankidex"])
def test_search_boxes_and_clear_buttons_are_easy_to_click(name):
    """Search boxes focus via a sibling <label> and clear buttons are valid 24x24px buttons."""
    page, _script, layout = SCREENS[name]
    container = re.search(
        r'<div\b[^>]*\bclass="[^"]*\bsearch-container\b[^"]*"[^>]*>(.*?)</div>',
        page,
        flags=re.S,
    )
    assert container, f"{name}: .search-container should be a <div>"
    container_body = container[1]
    label = re.search(
        r'<label\b([^>]*\bclass="[^"]*\bsearch-label\b[^"]*"[^>]*)>(.*?)</label>',
        container_body,
        flags=re.S,
    )
    assert label, (
        f'{name}: .search-container should contain a <label class="search-label">'
    )
    attrs, label_body = label.groups()
    target = re.search(r'\bfor="([^"]+)"', attrs)
    field = re.search(r'<input\b[^>]*\bid="([^"]+)"', label_body)
    assert target and field and target[1] == field[1], (
        f"{name}: search <label> for= must match its <input> id"
    )
    assert re.search(r"<svg\b", label_body), (
        f"{name}: search <svg> should be inside <label>"
    )
    assert 'id="clear-search"' not in label_body, (
        f'{name}: <button id="clear-search"> must not be nested inside <label>'
    )
    clear_btn = re.search(r'<button\b([^>]*\bid="clear-search"[^>]*)>', container_body)
    assert clear_btn, (
        f'{name}: missing <button id="clear-search"> inside .search-container'
    )
    assert re.search(r'\btype="button"', clear_btn[1]), (
        f'{name}: <button id="clear-search"> must have type="button"'
    )

    css = re.sub(
        r"/\*.*?\*/", "", layout if name == "ankidex" else SHELL_CSS, flags=re.S
    )
    label_rule = re.search(r"\.search-label\s*\{([^}]*)\}", css)
    assert label_rule and re.search(r"align-self:\s*stretch\b", label_rule[1]), (
        f"{name}: .search-label should stretch to the full box height"
    )
    assert re.search(r"cursor:\s*text\b", label_rule[1]), (
        f"{name}: .search-label should use cursor: text"
    )
    input_sel = (
        r"#pokemon-search" if name == "ankidex" else r"\.search-container\s+input"
    )
    btn_sel = r"#clear-search" if name == "ankidex" else r"\.search-container\s+button"
    input_rule = re.search(rf"{input_sel}\s*\{{([^}}]*)\}}", css)
    btn_rule = re.search(rf"{btn_sel}\s*\{{([^}}]*)\}}", css)
    assert input_rule and re.search(r"align-self:\s*stretch\b", input_rule[1]), (
        f"{name}: search input should stretch to the full box height"
    )
    assert btn_rule, f"{name}: missing clear button rule"
    min_w = re.search(r"min-width:\s*(\d+)px", btn_rule[1])
    min_h = re.search(r"min-height:\s*(\d+)px", btn_rule[1])
    assert min_w and int(min_w[1]) >= 24, f"{name}: clear button min-width < 24px"
    assert min_h and int(min_h[1]) >= 24, f"{name}: clear button min-height < 24px"
    assert not re.search(r"(?:^|;)\s*(?:width|height)\s*:", btn_rule[1]), (
        f"{name}: clear button should use min-width/min-height, not fixed size"
    )


def test_wishlist_picker_close_uses_px_button():
    """The wishlist picker Close control uses a full px-button, not a tiny x."""
    script = SCREENS["settings"][1]
    assert "wishlist-modal-close" not in script
    assert "wishlist-modal-close" not in SCREENS["settings"][2]
    assert "button('px-button', 'Close', close)" in script
