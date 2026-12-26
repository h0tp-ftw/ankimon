"""Which conditions each item cures, and where such items are offered."""

import csv
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from Ankimon.functions.item_usage import (  # noqa: E402
    is_non_holdable,
    is_unavailable_berry_or_gem,
    is_unavailable_in_picker,
)
from Ankimon.functions.status_cures import (  # noqa: E402
    STATUS_CURE_ITEMS,
    curable_statuses,
    status_cure_summary,
)
from Ankimon.services import services  # noqa: E402


def _pokemon(status="fighting", *volatile):
    return SimpleNamespace(battle_status=status, volatile_status=set(volatile))


@pytest.mark.parametrize(
    "status, items",
    [
        ("psn", ("antidote", "pecha-berry")),
        ("tox", ("antidote", "pecha-berry")),
        ("brn", ("burn-heal", "rawst-berry")),
        ("frz", ("ice-heal", "aspear-berry")),
        ("slp", ("awakening", "chesto-berry")),
        ("par", ("paralyze-heal", "cheri-berry")),
    ],
)
def test_each_item_cures_only_its_own_status(status, items):
    general = {name for name, cured in STATUS_CURE_ITEMS.items() if len(cured) > 2}
    cures = {n for n in STATUS_CURE_ITEMS if curable_statuses(n, _pokemon(status))}
    assert cures == general | set(items)
    assert {"full-restore", "full-heal", "lum-berry"} <= general


def test_confusion_is_cured_beside_a_lasting_status():
    both = _pokemon("brn", "confusion", "leechseed")
    assert curable_statuses("persim-berry", both) == ["confusion"]
    assert curable_statuses("Lum Berry", both) == ["brn", "confusion"]
    assert curable_statuses("potion", both) == []
    assert curable_statuses("full-heal", _pokemon("fainted")) == []
    assert curable_statuses("full-heal", _pokemon(None)) == []


def test_every_cure_is_in_the_catalogue_with_a_price():
    path = ROOT / "src" / "Ankimon" / "data_files" / "items.csv"
    with open(path, newline="", encoding="utf-8") as file:
        cost = {row["identifier"]: int(row["cost"]) for row in csv.DictReader(file)}
    assert all(cost[name] > 0 for name in STATUS_CURE_ITEMS)
    # Every item is equally likely in the shop, so only the price sets a berry that
    # cures anything apart from one that cures a single condition.
    assert cost["pecha-berry"] < cost["antidote"] < cost["lum-berry"]
    assert cost["lum-berry"] < cost["full-heal"]


def test_cures_can_be_bought_and_found(monkeypatch, tmp_path):
    import Ankimon.utils as utils

    # What the downloaded sprite pack has. It lacks the five bundled treats.
    for name in STATUS_CURE_ITEMS.keys() - set(utils._BUNDLED_TREATS):
        (tmp_path / f"{name}.png").touch()
    (tmp_path / "oran-berry.png").touch()
    monkeypatch.setattr(utils, "items_path", tmp_path)
    monkeypatch.setattr(utils, "_random_item_cache", None)
    monkeypatch.setattr(utils, "give_item", lambda name: None)

    sold = {item["name"] for item in utils.daily_item_list()}
    assert STATUS_CURE_ITEMS.keys() <= sold and "oran-berry" not in sold
    utils.random_item()
    assert STATUS_CURE_ITEMS.keys() <= set(utils._random_item_cache)


def test_the_shop_has_balls_and_a_cure_for_each_lasting_condition_every_day(monkeypatch):
    from Ankimon.pyobj import ankimon_shop

    saved, today = {}, ["2026-12-26"]
    db = SimpleNamespace(get_user_data=saved.get, set_user_data=saved.__setitem__)
    monkeypatch.setattr(services, "db", db)
    monkeypatch.setattr(ankimon_shop, "study_day_key", lambda: today[0])
    limits = ankimon_shop.DAILY_LIMITS
    cures = [name for name in limits if name != "poke-ball"]
    pool = [{"name": name} for name in [*limits, "full-heal", "potion", "leftovers"]]
    monkeypatch.setattr(ankimon_shop, "daily_item_list", lambda: pool)
    monkeypatch.setattr(ankimon_shop, "_DAILY_ITEMS_POOL", None)
    settings = SimpleNamespace(get=lambda key, default=None: 1)
    shop = ankimon_shop.PokemonShopManager(None, settings, None, None)

    lasting = {"psn", "brn", "frz", "slp", "par"}
    assert limits == {"poke-ball": 10, **dict.fromkeys(cures, 3)}
    assert lasting <= set().union(*(STATUS_CURE_ITEMS[name] for name in cures))
    # They don't take up the random stock as well.
    stock = shop.get_daily_items()
    assert {item["name"] for item in stock} == {"full-heal", "potion", "leftovers"}

    for left in (2, 1, 0, 0):
        shop.count_purchase("antidote")
        assert shop.stock_left(today[0]) == {**limits, "antidote": left}
    # Buying one leaves the stock of the day alone, also after a reroll.
    assert shop.get_daily_items() == stock
    saved["todays_shop"]["items"] = [{"name": "potion"}]
    shop.count_purchase("awakening")
    assert shop.get_daily_items() == [{"name": "potion"}]

    today[0] = "2026-12-27"
    assert shop.stock_left(today[0]) == limits
    shop.count_purchase("awakening")
    assert saved["todays_shop"] == {"date": today[0], "bought": {"awakening": 1}}
    for damaged in ("x", 5, [1], {"awakening": "2"}, {"awakening": None}, {"awakening": -5}):
        saved["todays_shop"]["bought"] = damaged
        assert shop.stock_left(today[0]) == limits


def test_cures_work_from_the_bag_and_other_berries_stay_unavailable():
    for name in ("lum-berry", "Lum Berry", "antidote"):
        assert not is_unavailable_in_picker(name)
        assert is_non_holdable(name)
    assert not is_non_holdable("full-restore")
    for name in ("oran-berry", "Rowap Berry", "fire-gem"):
        assert is_unavailable_berry_or_gem(name) and is_non_holdable(name)


def test_every_language_says_what_a_cure_does(monkeypatch):
    from Ankimon.pyobj.translator import LANG_NUMBERS, Translator

    def texts(language):
        monkeypatch.setattr(services, "translator", Translator(language))
        return {name: status_cure_summary(name) for name in STATUS_CURE_ITEMS}

    english = texts(9)
    assert english["antidote"] == english["pecha-berry"] == "Cures poison."
    assert english["lum-berry"] == "Cures any status condition."
    assert (
        english["full-restore"]
        == status_cure_summary("Full Restore")
        == "Restores all HP and cures any status condition."
    )
    assert status_cure_summary("potion") == ""
    for number, code in LANG_NUMBERS.items():
        if code != "en":
            translated = texts(number)
            assert not set(translated.values()) & set(english.values()), code
            assert len(set(translated.values())) == len(set(english.values())), code
