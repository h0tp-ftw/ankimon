"""Light theme of the web shell: palettes, page wiring and the saved choice.

``web/pixel-ui.css`` holds the light values of the pixel UI and ``theme.css``
those of the screens that have not moved to it. Screens on the pixel UI load both.
"""

import importlib.util
import re
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "src" / "Ankimon"
SHELL_DIRS = (
    "ankimon_items_web",
    "ankidex",
    "ankimon_mobile_web",
    "ankimon_pc_web",
    "ankimon_profile_web",
    "ankimon_manager_web",
    "dialog_boxes",  # Pop-ups that are a page of their own
)
PAGES = [p for d in SHELL_DIRS for p in sorted((SRC / d).rglob("*.html"))]
SHEETS = [p for d in SHELL_DIRS for p in sorted((SRC / d).rglob("*.css"))]
THEME = SRC / "ankimon_items_web" / "theme.css"
PIXEL = SRC / "web" / "pixel-ui.css"
# These load pixel-ui.css, so its light values reach them too.
PIXEL_FILES = (
    "settings.",
    "items.",
    "shop.html",
    "shop.js",
    "pixel-shell.",
    "ankidex.",
    "nav-switcher.",
    "profile.",
    "backup_manager.",
    "wishlist_popup.",
    "anki_update.",
    "team.",
    "pc.",
    "mobile.",
    "history.",
    "menu.",
    "wreck.",
)
# Fills behind their own text, and the health bar, which is as bright in the reviewer.
SAME_IN_BOTH_THEMES = ("--type-", "--status-", "--hp-bar")

COLOR = r"#[0-9a-fA-F]{3,8}\b|rgba?\(|\bwhite\b|\bblack\b"


def _variables(sheet, selector):
    """The variables that ``selector`` defines in a stylesheet."""
    text = re.sub(r"/\*.*?\*/", "", sheet.read_text("utf-8"), flags=re.DOTALL)
    found = {}
    for block in re.findall(
        rf"^{re.escape(selector)} \{{(.*?)^\}}", text, re.DOTALL | re.MULTILINE
    ):
        found.update(re.findall(r"(--[\w-]+):\s*([^;]+);", block))
    return found


LIGHT = _variables(THEME, ':root[data-theme="light"]')
PIXEL_LIGHT = _variables(PIXEL, ':root[data-theme="light"]')


def _load(name):
    path = SRC / "ankimon_items_web" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"_web_theme_test_{name}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


web_theme = _load("web_theme")


@pytest.mark.parametrize(
    "choice, night_mode, expected",
    [
        ("dark", False, "dark"),
        ("light", True, "light"),
        ("auto", True, "dark"),
        ("auto", False, "light"),
        ("sepia", True, "dark"),
        (None, False, "light"),
    ],
)
def test_saved_choice_resolves_to_a_palette(choice, night_mode, expected):
    assert web_theme.resolve_theme(choice, night_mode) == expected


def test_settings_offer_every_choice():
    options = _load("settings_schema").SELECT_OPTIONS["gui.web_theme"]
    assert [o["value"] for o in options] == [
        web_theme.DARK,
        web_theme.LIGHT,
        web_theme.MATCH_ANKI,
    ]


def test_window_background_matches_the_light_palette():
    assert web_theme.WINDOW_BACKGROUND[web_theme.LIGHT] == LIGHT["--bg-dark"]


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_every_shell_page_loads_the_theme(page):
    assert re.search(r'href="[./\w]*theme\.css', page.read_text("utf-8")), (
        "link ankimon_items_web/theme.css, or the page ignores Color Theme"
    )


def test_every_dark_color_has_a_light_value():
    """A color variable set only for dark would leak into the light theme."""
    missing = [
        f"{sheet.name}: {name}"
        for sheet, light in [(s, LIGHT) for s in SHEETS] + [(PIXEL, PIXEL_LIGHT)]
        for name, value in _variables(sheet, ":root").items()
        if re.match(rf"{COLOR}|url", value)
        and name not in light
        and not name.startswith(SAME_IN_BOTH_THEMES)
    ]
    assert not missing, "add a light value:\n" + "\n".join(missing)


def test_both_light_palettes_agree():
    """Settings loads both, so a shared name must not depend on their order."""
    shared = LIGHT.keys() & PIXEL_LIGHT.keys()
    assert "--accent-blue" in shared
    assert {n: LIGHT[n] for n in shared} == {n: PIXEL_LIGHT[n] for n in shared}


def test_fallback_variables_exist():
    """`var(--name, <dark value>)` with a mistyped name stays dark in light mode."""
    unknown = []
    for path in [PIXEL, *(p for d in SHELL_DIRS for p in sorted((SRC / d).rglob("*")))]:
        if path.suffix not in (".css", ".html", ".js"):
            continue
        defined = set(PIXEL_LIGHT) if path == PIXEL else set(LIGHT)
        if path.name.startswith(PIXEL_FILES) or "update_manager" in path.parts:
            defined |= PIXEL_LIGHT.keys()
        for sheet in SHEETS:
            defined |= _variables(sheet, ":root").keys()
        text = path.read_text("utf-8")
        # Only colors: lengths such as --menu-height are set from JavaScript.
        for name in re.findall(rf"var\((--[\w-]+),\s*(?:{COLOR}|\d+, )", text):
            if name not in defined:
                unknown.append(f"{path.name}: {name}")
    assert not unknown, "no light value for:\n" + "\n".join(unknown)


@pytest.mark.parametrize(
    "sheet, same_in_both_themes",
    [
        # The gold badge, the type labels, and their shading.
        (
            PIXEL,
            {"#2b1c04", "#a9721c", "#ffe0a0"}
            | {"#0c1118", "#fff", "rgba(0, 0, 0, 0.28)"},
        ),
        (SRC / "ankidex" / "ankidex.css", set()),
        # The shade over an element that is off in the HUD picture, and the
        # orange notice about HP bars. The plain HUD preview keeps the
        # reviewer's dark card, its text and its outline shadows in both page
        # themes, as the styled screenshots do.
        (
            SRC / "ankimon_items_web" / "settings.css",
            {
                "#2c2c2ce0",
                "#ff9d32",
                "rgba(255, 157, 50, 0.25)",
                "#2c2c2c",
                "#f1f5fb",
                "#000",
            },
        ),
        (SRC / "ankimon_items_web" / "items.css", set()),
        (SRC / "ankimon_items_web" / "pixel-shell.css", set()),
        (SRC / "ankimon_profile_web" / "profile.css", set()),
        (SRC / "ankimon_profile_web" / "gift.css", set()),
        (
            SRC / "ankimon_manager_web" / "backup_manager" / "backup_manager.css",
            set(),
        ),
        (
            SRC / "dialog_boxes" / "item_wishlist" / "wishlist_popup.css",
            set(),
        ),
        (SRC / "ankimon_profile_web" / "team.css", set()),
        (SRC / "ankimon_pc_web" / "pc.css", set()),
        (SRC / "ankimon_mobile_web" / "mobile.css", set()),
        # Eyes, highlights and shading of the little figures in the animations.
        *(
            (path, {"black", "white"} if "animations" in path.parts else set())
            for path in sorted(
                (SRC / "ankimon_manager_web/update_manager").rglob("*.css")
            )
        ),
    ],
    ids=lambda value: value.name if isinstance(value, Path) else "",
)
def test_pixel_ui_colors_have_names(sheet, same_in_both_themes):
    """A bare color in the pixel UI looks the same in both themes."""
    text = re.sub(r"/\*.*?\*/", "", sheet.read_text("utf-8"), flags=re.DOTALL)
    text = re.sub(r"^:root.*?^\}", "", text, flags=re.DOTALL | re.MULTILINE)
    text = re.sub(r"var\(--[\w-]+, (?:rgba?\([^)]*\)|[^()]*)\)", "", text)
    values = " ".join(re.findall(r":\s([^;{}]+);", text)).replace("white-space", "")
    bare = set(re.findall(rf"rgba?\([^)]*\)|{COLOR}", values)) - same_in_both_themes
    assert not bare, "write var(--name, <dark value>) for: " + ", ".join(sorted(bare))


def _luminance(color):
    channels = [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (
        c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels
    )
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast(a, b):
    low, high = sorted((_luminance(a), _luminance(b)))
    return (high + 0.05) / (low + 0.05)


@pytest.mark.parametrize(
    "text",
    ["text-main", "text-muted", "text-bright"]
    + [f"accent-{c}" for c in ("blue", "red", "gold", "green", "orange")],
)
@pytest.mark.parametrize(
    "surface", ["bg-darker", "bg-dark", "bg-card", "bg-card-hover"]
)
def test_light_text_is_readable_on_every_surface(text, surface):
    assert _contrast(LIGHT[f"--{text}"], LIGHT[f"--{surface}"]) >= 4.5


@pytest.mark.parametrize("color", ["blue", "red", "green"])
def test_button_text_is_readable_on_accent_fills(color):
    for fill in (f"--accent-{color}", f"--accent-{color}-hover"):
        assert _contrast(LIGHT["--on-accent"], LIGHT[fill]) >= 4.5


@pytest.mark.parametrize(
    "theme, text",
    [(':root:not([data-theme="light"])', "#ffffff"), (':root[data-theme="light"]', "")],
    ids=["dark", "light"],
)
def test_every_type_is_readable_on_its_own_color(theme, text):
    """White on dark and black on light, on the shades that a px-type has there."""
    shared = _variables(PIXEL, ":root")
    own = _variables(PIXEL, f"{theme} .px-type")
    types = {n: c for n, c in shared.items() if re.match("--type-(?!ink|paper)", n)}
    assert len(types) == 18 and own and set(own) < set(types)
    for name, color in {**types, **own}.items():
        assert _contrast(text or shared["--type-ink"], color) >= 4.5, name


def _at_the_peak(color):
    """The name of a gift when its pulse is brightest."""
    return "#" + "".join(
        f"{min(255, round(int(color[i : i + 2], 16) * 1.25)):02x}" for i in (1, 3, 5)
    )


def _card_colors(theme):
    """In the Pokémon PC. Its stylesheet has the dark ones, as the page falls back to them."""
    pc = (SRC / "ankimon_pc_web" / "pc.css").read_text("utf-8")
    colors = _variables(PIXEL, ":root")
    colors.update(re.findall(r"var\((--(?:favorite|friend|gift)-[\w-]+), (#\w{6,8})\)", pc))
    if theme == "light":
        colors.update(PIXEL_LIGHT)
    return colors


def _over(color, under):
    """The solid color that a translucent one makes on another."""
    red, green, blue, alpha = bytes.fromhex(color[1:].ljust(8, "f"))
    mixed = (
        round((top * alpha + below * (255 - alpha)) / 255)
        for top, below in zip((red, green, blue), bytes.fromhex(under[1:]))
    )
    return "#" + bytes(mixed).hex()


def _behind_words(colors, card):
    """The lower half of a card, as words are never higher up."""
    deep = colors[f"--{card}-deep"]
    half = _over(colors[f"--{card}-top"] + "80", deep)
    heart = colors.get(f"--{card}-heart", deep)
    return {deep, half, _over(heart, deep), _over(heart, half)}


@pytest.mark.parametrize("theme", ["dark", "light"])
def test_a_favorite_is_readable_on_its_card(theme):
    """Also while the light crosses the card."""
    colors = _card_colors(theme)
    light = colors["--favorite-light"]
    words = ("text-bright", "text-main", "text-muted", "shiny")
    # The gray words are the lower ones, which are on the deeper color.
    for text, surfaces in (
        *(
            (text, _behind_words(colors, "favorite"))
            for text in words
            if text != "text-muted"
        ),
        ("text-muted", {colors["--favorite-deep"]}),
    ):
        for surface in {*surfaces, *(_over(light, surface) for surface in surfaces)}:
            found = _contrast(colors[f"--{text}"], surface)
            assert found >= 4.5, f"{text} on {surface}: {found:.2f}"
    assert _contrast(colors["--favorite-line"], colors["--bg-dark"]) >= 3
    assert _contrast(colors["--favorite"], colors["--bg-side"]) >= 3


@pytest.mark.parametrize("theme", ["dark", "light"])
def test_the_best_friend_is_readable_on_its_card(theme):
    """``gold`` is the name of a shiny one. The pink light crosses it in a moment, but the
    teal one of a favorite can stand still."""
    colors = _card_colors(theme)
    plain = _behind_words(colors, "friend")
    crossed = {_over(colors["--friend-light"], surface) for surface in plain}
    for surfaces, text, least in (
        ({*plain, *crossed, colors["--friend-favorite"]}, "ink", 4.5),
        ({*plain, colors["--friend-favorite"]}, "gold", 4.5),
        (crossed, "gold", 4),
        # The mark of an evolution, in the upper corner
        ({colors["--friend-top"]}, "gold", 3),
    ):
        for surface in surfaces:
            found = _contrast(colors[f"--friend-{text}"], surface)
            assert found >= least, f"{text} on {surface}: {found:.2f}"
    assert _contrast(colors["--friend-line"], colors["--bg-dark"]) >= 3


@pytest.mark.parametrize("theme", ["dark", "light"])
def test_a_gift_is_readable_on_its_card(theme):
    """Also under its light, and under the stripes of a favorite and the best friend, which
    can stand still. ``mark`` is an evolution that is ready."""
    colors = _card_colors(theme)
    purple = _behind_words(colors, "gift")
    crossed = {_over(colors["--gift-light"], surface) for surface in purple}
    stripes = {colors["--gift-favorite"], colors["--gift-friend"]}
    for surface in {*purple, *crossed, *stripes}:
        for text in ("ink", "mark", "name", "gold", "glint"):
            found = _contrast(colors[f"--gift-{text}"], surface)
            assert found >= 4.5, f"{text} on {surface}: {found:.2f}"
        # A narrow strip between the purple and the gold
        assert _contrast(colors["--gift-rim"], surface) >= 3, surface
    # The mark of an evolution is in the upper corner.
    assert _contrast(colors["--gift-mark"], colors["--gift-top"]) >= 3
    # The pulse at its brightest. A glint passes in a moment, so it has to be read then
    # only on the purple.
    for text, surfaces in (
        ("name", {*purple, *crossed, *stripes}),
        ("glint", purple),
    ):
        for surface in surfaces:
            peak = _at_the_peak(colors[f"--gift-{text}"])
            found = _contrast(peak, surface)
            assert found >= 4.5, f"{text} on {surface}: {found:.2f}"
    assert _contrast(colors["--gift-line"], colors["--bg-dark"]) >= 3


@pytest.mark.parametrize("theme", ["dark", "light"])
def test_the_name_of_a_gift_is_readable_on_the_page(theme):
    colors = _variables(PIXEL, ":root") | (PIXEL_LIGHT if theme == "light" else {})
    for surface in ("bg-darker", "bg-dark", "bg-side", "bg-card", "selection"):
        for name in ("gift", "gift-glint", "gift-gold", "gift-rim"):
            assert _contrast(colors[f"--{name}"], colors[f"--{surface}"]) >= 4.5, surface


@pytest.mark.parametrize("theme", ["dark", "light"])
def test_the_name_of_a_gift_is_readable_on_a_chosen_tile(theme):
    (rule,) = re.findall(r"\.px-tile\.chosen {([^}]*)}", PIXEL.read_text("utf-8"))
    colors = dict(re.findall(r"var\((--[\w-]+), (#\w{6})\)", rule))
    assert set(colors) == {"--tile-on", "--gift-on"}
    if theme == "light":
        colors = {name: PIXEL_LIGHT[name] for name in colors}
    gold = _variables(PIXEL, ":root") | (PIXEL_LIGHT if theme == "light" else {})
    for color in (colors["--gift-on"], gold["--gift-gold"]):
        assert _contrast(color, colors["--tile-on"]) >= 4.5


def test_a_name_in_foil_is_as_wide_as_its_text():
    """The gold of a shiny gift is half of the box. In a wider one, a short name could be
    all gold, as if it was no gift."""
    blocks = 0
    for sheet in SRC.rglob("*.css"):
        # Without comments, and without the names that a rule leaves out
        css = re.sub(r"/\*.*?\*/|:not\([^)]*\)", "", sheet.read_text("utf-8"), flags=re.S)
        for selector, body in re.findall(r"([^{}]*\.px-gift[^{}]*){([^{}]*)}", css):
            if re.search(r"display: *(block|flex|grid)", body):
                blocks += 1
                assert "width: fit-content" in body, (sheet.name, selector.strip())
    assert blocks >= 2


@pytest.mark.parametrize("theme", ["dark", "light"])
def test_the_name_of_a_gift_is_readable_in_matchups(theme):
    """The names are on the ground, which has some of the color of the wild type."""
    team = (SRC / "ankimon_profile_web" / "team.css").read_text("utf-8")
    share = int(re.search(r"#stage:has\(\.px-gift\) { --deep: (\d+)%; }", team)[1]) / 100
    shared = _variables(PIXEL, ":root")
    colors = shared | (PIXEL_LIGHT if theme == "light" else {})
    types = {n: c for n, c in shared.items() if re.match("--type-(?!ink|paper)", n)}
    assert len(types) == 18
    for name, color in types.items():
        ground = "#" + "".join(
            f"{round(int(color[i : i + 2], 16) * share + int(colors['--bg-dark'][i : i + 2], 16) * (1 - share)):02x}"
            for i in (1, 3, 5)
        )
        for gift in (
            colors["--gift"],
            _at_the_peak(colors["--gift"]),
            colors["--gift-gold"],
        ):
            assert _contrast(gift, ground) >= 4.5, name


@pytest.mark.parametrize("surface", ["bg-darker", "bg-dark", "bg-side", "bg-card"])
def test_pixel_ui_is_readable_in_light_mode(surface):
    background = PIXEL_LIGHT[f"--{surface}"]
    for text in ("main", "muted", "bright", "off", "nav", "detail", "hint"):
        assert _contrast(PIXEL_LIGHT[f"--text-{text}"], background) >= 4.5, text
    for name in ("value", "value-hover", "danger"):
        assert _contrast(PIXEL_LIGHT[f"--{name}"], background) >= 4.5, name
    for shade in ("band", "table-head"):
        for text in (
            "text-main",
            "text-muted",
            "text-bright",
            "value",
            "danger",
            "shiny",
            "shiny-glint",
        ):
            assert _contrast(PIXEL_LIGHT[f"--{text}"], PIXEL_LIGHT[f"--{shade}"]) >= 4.5
    # These sit on highlights rather than on the page.
    assert _contrast(PIXEL_LIGHT["--text-hint"], PIXEL_LIGHT["--key-hot"]) >= 4.5
    for text in ("bright", "main", "muted"):
        assert _contrast(PIXEL_LIGHT[f"--text-{text}"], PIXEL_LIGHT["--tile-on"]) >= 4.5
    assert _contrast(PIXEL_LIGHT["--value"], PIXEL_LIGHT["--menu-current-from"]) >= 4.5
    # The cursor, the alert, health bars and a switch that is off are shapes, not text.
    for name in ("cursor", "reward", "switch-off", "hp", "hp-half"):
        assert _contrast(PIXEL_LIGHT[f"--{name}"], background) >= 3, name
