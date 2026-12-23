"""Which wild Pokémon make an entrance in a mobile replay, and the hidden menu."""

import re
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from Ankimon.functions import rare_entrances as rare


@pytest.fixture(autouse=True)
def _real_tiers(monkeypatch):
    # Some test files leave a fake utils behind while tests are collected.
    # conftest.py puts the real one back before each test.
    monkeypatch.setattr(rare, "has_tier", sys.modules["Ankimon.utils"].has_tier)


# The ways to blow the page apart that belong to one kind
OWN = {
    "Legendary": ["meteor", "quake", "vortex", "clockwork"],
    "Shiny": ["cards", "coins", "foil", "mirrorball", "dice"],
    "Mythical": ["origami", "book", "bubbles", "orrery", "ripple"],
}


class _Settings(dict):
    def set(self, key, value):
        self[key] = value


def _wild(tier="Normal", shiny=False, id=1):
    return SimpleNamespace(tier=tier, shiny=shiny, id=id)


def _trainer(level):
    return SimpleNamespace(level=level)


@pytest.mark.parametrize(
    "wild,level,kind",
    [
        (_wild(), 1, ""),
        (_wild("Baby"), 1, ""),
        (_wild(shiny=True), 99, "Shiny"),
        (_wild("Legendary"), 99, "Legendary"),
        # Common rare tiers stop as the trainer levels up.
        (_wild("Ultra"), 19, "Ultra"),
        (_wild("Ultra"), 20, ""),
        (_wild("Gmax"), 29, "Gmax"),
        (_wild("Gmax"), 30, ""),
        (_wild("Paradox"), 40, ""),
        # A second tier or a shiny still counts.
        (_wild("Paradox, Legendary"), 40, "Legendary"),
        (_wild("Ultra", shiny=True), 50, "Shiny"),
        # Diancie comes before everything else, Mega Diancie included.
        (_wild("Mythical", shiny=True, id=719), 99, "Diancie"),
        (_wild("Mega", id=10075), 99, "Diancie"),
    ],
)
def test_entrance_by_tier_and_trainer_level(wild, level, kind):
    assert rare.entrance_for(wild, _trainer(level), _Settings()) == kind


def test_a_kind_that_is_off_falls_back_to_the_next():
    settings = _Settings()
    wild = _wild("Legendary", shiny=True)
    rare.set_entrance(settings, "Shiny", False)
    assert rare.entrance_for(wild, _trainer(5), settings) == "Legendary"
    rare.set_entrance(settings, "Legendary", False)
    assert rare.entrance_for(wild, _trainer(5), settings) == ""
    rare.set_entrance(settings, "Shiny", True)
    assert rare.entrance_for(wild, _trainer(5), settings) == "Shiny"
    with pytest.raises(ValueError):
        rare.set_entrance(settings, "Everything", False)


def test_the_menu_appears_after_the_third_entrance_only():
    settings = _Settings()
    assert [rare.entrance_played(settings) for _ in range(5)] == [
        False,
        False,
        True,
        False,
        False,
    ]
    assert rare.menu_found(settings)
    assert settings[rare.SEEN] == 5


@pytest.mark.parametrize("saved", [None, "3", True, -2, 2.5, []])
def test_saved_values_are_untrusted(saved):
    settings = _Settings({rare.SEEN: saved, rare.OFF: saved})
    assert not rare.menu_found(settings)
    assert rare.entrance_for(_wild("Legendary"), None, settings) == "Legendary"


def test_menu_rows_end_with_diancie_and_say_what_is_outgrown():
    settings = _Settings()
    rare.set_entrance(settings, "Mythical", False)
    rows = rare.entrance_choices(_trainer(35), settings)
    assert rows[-1] == {"kind": "Diancie", "on": True, "until": None}
    by_kind = {row["kind"]: row for row in rows}
    assert by_kind["Mythical"]["on"] is False
    assert (by_kind["Ultra"]["until"], by_kind["Gmax"]["until"]) == (20, 30)
    assert by_kind["Paradox"]["until"] is None


def test_the_rays_never_flash_fast_enough_to_be_unsafe():
    """More than three flashes a second can trigger a photosensitive seizure."""
    page = Path(rare.__file__).parents[1] / "ankimon_mobile_web" / "rare.js"
    code = page.read_text(encoding="utf-8")
    speeds = re.findall(r"const (?:MORE_)?RAYS_PER_SECOND = ([\d.]+);", code)
    assert len(speeds) == 2 and all(float(speed) < 3 for speed in speeds)
    # Anything that moves the light makes its stripes flash.
    style = page.with_name("mobile.css").read_text(encoding="utf-8")
    shaken = re.findall(r"([^{}]+)\{[^{}]*animation: quake", style)
    assert [selector.split("*/")[-1].strip() for selector in shaken] == [
        ".rare-burst .battle-side"
    ]


def test_each_entrance_takes_the_next_way_to_blow_the_page_apart():
    folder = Path(rare.__file__).parents[1] / "ankimon_mobile_web"
    code = (folder / "wreck.js").read_text(encoding="utf-8")
    assert "const ways = {all: [Glass, Shockwave, Pixels]," in code
    page = (folder / "mobile.html").read_text(encoding="utf-8")
    order = ["tools", "3d", "glass", "shock", "pixels", "", *(k.lower() for k in OWN)]
    scripts = [f"wreck-{name}" if name else "wreck" for name in order]
    places = [page.index(f'<script src="{s}.js') for s in [*scripts, "rare", "mobile"]]
    assert places == sorted(places)
    assert {f"{s}.js" for s in scripts} == {p.name for p in folder.glob("wreck*.js")}


@pytest.mark.parametrize("kind", OWN)
def test_a_kind_adds_its_own_ways(kind):
    assert kind in rare.ENTRANCES
    folder = Path(rare.__file__).parents[1] / "ankimon_mobile_web"
    code = (folder / f"wreck-{kind.lower()}.js").read_text(encoding="utf-8")
    assert f"Wreck.ways.{kind}.push(" in code
    names = re.findall(r"\b(?:add|act)\('([a-z]+)'", code)
    assert names == OWN[kind]


def test_the_effects_follow_the_hidden_menu():
    settings = _Settings()
    assert rare.entrance_effects(settings) == {
        "blast": "max",
        "turn": 0,
        "more_lines": False,
    }
    rare.set_effect(settings, "destructive", False)
    rare.set_effect(settings, "more_lines", True)
    rare.entrance_played(settings)
    assert rare.entrance_effects(settings) == {
        "blast": "",
        "turn": 1,
        "more_lines": True,
    }


def test_effects_ignore_broken_saved_values_and_unknown_names():
    settings = _Settings(
        {"mobile.entrances_destructive": "no", "mobile.entrances_more_lines": 1}
    )
    assert rare.effect_choices(settings) == [
        {"effect": "destructive", "on": True},
        {"effect": "more_lines", "on": False},
    ]
    with pytest.raises(ValueError):
        rare.set_effect(settings, "everything", True)


def test_entrances_rebuild_only_the_sections_of_the_page():
    """The title menu's hidden places are px-nav too. Counted in, they would hold
    back the last pieces of the page for seconds."""
    folder = Path(rare.__file__).parents[1] / "ankimon_mobile_web"
    for name in ("wreck-shock.js", "wreck-pixels.js"):
        script = (folder / name).read_text(encoding="utf-8")
        selectors = re.findall(r"'([^'\n]*\.px-nav)'", script)
        assert selectors == [".sidebar-nav .px-nav"], name


def test_entrances_draw_text_in_the_font_of_the_page():
    """A canvas falls back to a system font without a word if the name is wrong."""
    folder = Path(rare.__file__).parents[1] / "ankimon_mobile_web"
    fonts = [
        font
        for script in folder.glob("*.js")
        for font in re.findall(r"\.font = `(.+)`;", script.read_text(encoding="utf-8"))
    ]
    assert len(fonts) == 2 and all(font.endswith(".fontFamily}") for font in fonts)
