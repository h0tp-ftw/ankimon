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
    assert settings[rare.SEEN] == rare.ENTRANCES_BEFORE_MENU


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
    rays = int(re.search(r"const RAYS = (\d+);", code)[1])
    turns_per_ms = float(re.search(r"const spin = time \* ([\d.]+);", code)[1])
    assert rays * turns_per_ms * 1000 < 3
