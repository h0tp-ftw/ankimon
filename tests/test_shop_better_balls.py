"""The shop has the better Poké Balls more often as the trainer levels up."""

import random
from types import SimpleNamespace

import pytest

from Ankimon.pyobj import ankimon_shop

BALLS = ["poke-ball", "luxury-ball", "ultra-ball", "quick-ball"]
POOL = [{"name": name} for name in BALLS + [f"item-{n}" for n in range(200)]]


@pytest.fixture
def stocks(monkeypatch):
    """Many stocks at one trainer level, as lists of names."""
    monkeypatch.setattr(ankimon_shop, "daily_item_list", lambda: POOL)
    monkeypatch.setattr(ankimon_shop, "_DAILY_ITEMS_POOL", None)

    def roll(level, times=3000):
        settings = SimpleNamespace(get=lambda key, default=None: level)
        shop = ankimon_shop.PokemonShopManager(None, settings, None, None)
        rng = random.Random(1)
        return [[item["name"] for item in shop.pick_items(rng)] for _ in range(times)]

    return roll


def _share(stocks, name):
    return sum(name in stock for stock in stocks) / len(stocks)


def test_better_balls_come_up_more_often_at_higher_levels(stocks):
    shares = [_share(stocks(level), "ultra-ball") for level in (1, 10, 30, 50)]
    assert shares == sorted(shares)
    assert shares[0] < 0.03 and shares[-1] > 0.3


def test_other_items_only_follow_the_number_of_slots(stocks):
    at_50 = stocks(50)
    for name in ("luxury-ball", "item-7"):
        assert _share(at_50, name) < 0.1
    # For sale every day, so it must not take up one of the slots as well.
    assert _share(at_50, "poke-ball") == 0


def test_the_boost_stops_at_level_50(stocks):
    per_slot = [
        _share(stocks(level), "ultra-ball") / (3 + level // 5) for level in (50, 100)
    ]
    assert per_slot[1] <= per_slot[0]


@pytest.mark.parametrize("level, slots", [(1, 3), (30, 9), (5000, len(POOL) - 1)])
def test_a_stock_has_no_repeats(stocks, level, slots):
    for stock in stocks(level, times=20):
        assert len(stock) == len(set(stock)) == slots
