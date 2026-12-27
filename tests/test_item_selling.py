"""Selling items from the Bag: what the shop pays, and that a sale is saved as one."""

from contextlib import closing
import sqlite3
import threading
from types import SimpleNamespace

import pytest

from Ankimon.functions import item_selling
from Ankimon.functions.item_selling import sell, sell_price
from Ankimon.functions.mobile_sync import mobile_sync_guard
from Ankimon.pyobj.ankimon_shop import tm_move_names
from Ankimon.services import services


@pytest.fixture
def save(tmp_path, monkeypatch):
    """A real save with six Potions and 100¥."""
    from Ankimon.pyobj.database_manager import AnkimonDB

    db = AnkimonDB(db_path=tmp_path / "sell.db")
    db.add_item("potion", 6)
    db.set_config_value("trainer.cash", 100)
    config = {"trainer.cash": 100}
    monkeypatch.setattr(services, "db", db)
    monkeypatch.setattr(
        services, "settings", SimpleNamespace(config=config, get=config.get)
    )
    monkeypatch.setattr(services, "trainer_card", SimpleNamespace(cash=100))
    monkeypatch.setattr(services, "logger", SimpleNamespace(log=lambda *args: None))
    yield db
    db.close()


def _saved(db):
    """The Potions and the cash that another program would find in the save."""
    with closing(sqlite3.connect(db.db_path)) as conn:
        potions = conn.execute("SELECT quantity FROM items WHERE item_name = 'potion'")
        cash = conn.execute("SELECT value FROM config WHERE key = 'trainer.cash'")
        return [row and row[0] for row in (potions.fetchone(), cash.fetchone())]


def _assert_nothing_sold(db):
    # Another save must not bring half of the sale along.
    db.add_item("antidote", 1)
    assert _saved(db) == [6, "100"]
    assert services.settings.config["trainer.cash"] == services.trainer_card.cash == 100


@pytest.mark.parametrize(
    "item, price",
    [("potion", 100), ("Black-Augurite", 1500), ("King's Rock", 2500), ("health-mochi", 62)],
)
def test_the_shop_pays_half(item, price):
    assert sell_price(item) == price


@pytest.mark.parametrize(
    "item",
    ["soul-dew", "no-such-item", "", "shiny-charm", "Shiny Charm", "rotom-catalog", "metronome"],
)
def test_what_the_shop_does_not_take(item):
    assert sell_price(item) == 0


def test_no_tm_can_be_sold():
    """Teaching doesn't use one up, so it would come back for half of its price."""
    assert not [name for name in tm_move_names() if sell_price(name)]


def test_without_prices_nothing_can_be_sold(monkeypatch):
    monkeypatch.setattr(item_selling, "load_items_cost_index", dict)
    assert sell_price("potion") == 0


def test_a_sale_moves_the_items_and_the_cash(save, monkeypatch):
    sold = []
    monkeypatch.setattr(item_selling.events, "emit", lambda kind, **facts: sold.append((kind, facts)))
    assert sell("potion", 3) == {"ok": True, "message": "Sold Potion ×3 for 300¥"}
    assert _saved(save) == [3, "400"]
    assert services.settings.config["trainer.cash"] == services.trainer_card.cash == 400
    assert sold == [("sell", {"item": "potion", "count": 3, "price": 300, "cash": 400})]

    assert sell("potion", 1)["message"] == "Sold Potion for 100¥"
    assert sell("potion", 2)["ok"]
    assert save.get_item("potion") is None and _saved(save) == [None, "700"]


def test_the_cash_in_the_save_counts(save):
    """Another thread can have saved a reward that the settings don't show yet."""
    save.set_config_value("trainer.cash", 900)
    assert sell("potion", 1)["ok"]
    assert _saved(save) == [5, "1000"]
    assert services.settings.config["trainer.cash"] == 1000


def test_the_first_cash_of_a_save(save):
    save.delete_config_value("trainer.cash")
    assert sell("potion", 1)["ok"] and _saved(save) == [5, "100"]


@pytest.mark.parametrize("count", [7, 0, -1])
def test_only_what_is_in_the_bag_can_be_sold(save, count):
    assert not sell("potion", count)["ok"]
    _assert_nothing_sold(save)


def test_an_item_that_is_only_held_can_not_be_sold(save):
    assert sell("leftovers", 1) == {"ok": False, "message": "You don't have that many."}
    _assert_nothing_sold(save)


def test_the_shop_refuses_a_shiny_charm(save):
    save.add_item("shiny-charm", 1)
    assert sell("shiny-charm", 1) == {"ok": False, "message": "Shiny Charm can't be sold."}
    assert save.get_item("shiny-charm")["quantity"] == 1
    _assert_nothing_sold(save)


@pytest.mark.parametrize("last", [False, True])
def test_a_refused_cash_write_keeps_the_items(save, last):
    save.execute(
        "CREATE TEMP TRIGGER no_cash BEFORE INSERT ON config "
        "BEGIN SELECT RAISE(ABORT, 'disk full'); END"
    )
    result = sell("potion", 6 if last else 1)
    save.execute("DROP TRIGGER no_cash")
    assert result == {
        "ok": False,
        "message": "The sale could not be saved. You still have everything.",
    }
    _assert_nothing_sold(save)


def test_a_failed_commit_keeps_the_items(save):
    save._get_connection().execute("PRAGMA busy_timeout = 25").close()
    with closing(sqlite3.connect(save.db_path)) as reader:
        reader.execute("BEGIN")
        reader.execute("SELECT * FROM items").fetchall()
        assert not sell("potion", 2)["ok"]
        reader.rollback()
    _assert_nothing_sold(save)


def test_damaged_cash_keeps_the_items(save):
    save.set_config_value("trainer.cash", "a lot")
    assert not sell("potion", 1)["ok"]
    assert _saved(save) == [6, "a lot"]


def test_a_sale_waits_for_mobile_battles(save):
    """Auto-Resolve All can need the main thread, so a sale must not wait for its end."""
    running, done = threading.Event(), threading.Event()

    def battles():
        with mobile_sync_guard():
            running.set()
            done.wait(10)

    worker = threading.Thread(target=battles)
    worker.start()
    try:
        assert running.wait(10)
        result = sell("potion", 1)
    finally:
        done.set()
        worker.join()
    assert not result["ok"] and "Mobile battles" in result["message"]
    _assert_nothing_sold(save)


def test_nothing_is_sold_while_the_cash_is_not_saved(save):
    """Without readable settings, buying changes only the cash in memory. Selling the same
    item again and again would make money."""
    services.settings.load_error = OSError("database is locked")
    result = sell("potion", 1)
    assert not result["ok"] and "Restart Anki" in result["message"]
    _assert_nothing_sold(save)


def test_a_saved_sale_is_never_reported_as_failed(save, monkeypatch):
    monkeypatch.setattr(services, "settings", None)
    assert sell("potion", 1)["ok"]
    assert _saved(save) == [5, "200"]
