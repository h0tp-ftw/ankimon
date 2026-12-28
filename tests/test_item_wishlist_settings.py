"""The Settings screen's side of the Item Wishlist, in the web shell.

``shop_obj.AnkimonItemsWeb`` serializes the setting for the page, answers the
picker's bridge calls, and decides what an edit saves. The module is the
genuine one over the shipped data; only its Qt import surface is stubbed,
because Anki is absent headlessly (see ``test_web_bag_trade_evolutions``).
"""

import importlib
import sys
import types
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from conftest import isolated_modules

_SRC = Path(__file__).parent.parent / "src"
_KEY = "gui.item_wishlist"


@pytest.fixture(scope="module")
def shop_obj():
    """Import the real web-shell host once, headlessly."""
    for pkg in ("Ankimon", "Ankimon.ankimon_items_web"):
        mod = sys.modules.get(pkg)
        if mod is None or not hasattr(mod, "__path__"):
            mod = types.ModuleType(pkg)
            mod.__path__ = [str(_SRC / pkg.replace(".", "/"))]
            mod.__package__ = pkg
            sys.modules[pkg] = mod

    aqt = types.ModuleType("aqt")
    aqt.__path__ = []
    for name in ("QDialog", "QVBoxLayout", "QWebEngineView", "QWebEnginePage"):
        setattr(aqt, name, type(name, (), {"__init__": lambda self, *a, **k: None}))
    aqt.mw = MagicMock()
    aqt.gui_hooks = MagicMock()
    aqt_qt = types.ModuleType("aqt.qt")
    for name in ("Qt", "QUrl", "QFrame", "QWebEngineProfile", "QWebEngineScript"):
        setattr(aqt_qt, name, MagicMock())
    aqt_theme = types.ModuleType("aqt.theme")
    aqt_theme.theme_manager = MagicMock()

    with isolated_modules("PyQt6", "aqt", extra=("Ankimon.ankimon_items_web.shop_obj",)):
        sys.modules["aqt"] = aqt
        sys.modules["aqt.qt"] = aqt_qt
        sys.modules["aqt.theme"] = aqt_theme
        yield importlib.import_module("Ankimon.ankimon_items_web.shop_obj")


def test_a_wish_reaches_the_page_as_a_wishlist_of_named_items(shop_obj):
    entry = shop_obj.AnkimonItemsWeb._serialize_setting(
        _KEY, "Item Wishlist", {}, {}, ["linking-cord", "not-an-item"]
    )

    assert entry["type"] == "wishlist"
    assert [item["id"] for item in entry["items"]] == ["linking-cord", "not-an-item"]
    # The page names and draws each one the way the Items screen does.
    assert entry["items"][0]["name"] == "Linking Cord"
    assert entry["items"][0]["image_url"].endswith("/linking-cord.png")
    assert entry["items"][1]["name"] == "Not An Item"


def test_an_edit_saves_only_what_the_wishlist_can_hold(shop_obj):
    coerce = shop_obj.AnkimonItemsWeb._coerce_incoming

    # No sprites are installed here, so the pool holds the bundled items only:
    # "potion" cannot be wished for yet, "linking-cord" can.
    assert coerce(None, _KEY, [], ["linking-cord", "potion", 3, "linking-cord", None]) == [
        "linking-cord"
    ]
    # Something saved by an older version is not dropped by an unrelated save.
    assert coerce(None, _KEY, ["gone-item"], ["gone-item", "linking-cord"]) == [
        "gone-item",
        "linking-cord",
    ]
    assert coerce(None, _KEY, ["linking-cord"], "potion") == []


def test_the_catch_wishlist_still_takes_numbers_only(shop_obj):
    coerce = shop_obj.AnkimonItemsWeb._coerce_incoming

    assert coerce(None, "battle.auto_catch_wishlist", [25], ["25", "133", "Eevee"]) == [25, 133]


def test_the_picker_finds_items_by_name_and_identifier(shop_obj, monkeypatch):
    host = shop_obj.AnkimonItemsWeb.__new__(shop_obj.AnkimonItemsWeb)
    wishlist = importlib.import_module("Ankimon.functions.item_wishlist")
    # A small pool keeps the answer readable: the real one holds a thousand items.
    monkeypatch.setattr(wishlist, "item_pool", lambda: ["potion", "moon-stone", "firepunch"])
    monkeypatch.setattr(
        wishlist,
        "display_name",
        lambda item: {"potion": "Potion", "moon-stone": "Moon Stone", "firepunch": "Fire Punch"}[item],
    )

    # Like the Pokémon picker, one letter is too short to search on.
    assert host.handle_wishlist_item_search("p") == {"results": []}
    # Two letters search the identifier as well as the name.
    assert [item["id"] for item in host.handle_wishlist_item_search("po")["results"]] == ["potion"]
    found = host.handle_wishlist_item_search("stone")["results"]
    assert [item["id"] for item in found] == ["moon-stone"]
    assert found[0]["name"] == "Moon Stone"
    assert found[0]["is_tm"] is False
    # A TM is found by its move's name, and comes back as a TM.
    tm = host.handle_wishlist_item_search("fire p")["results"][0]
    assert (tm["id"], tm["name"], tm["is_tm"]) == ("firepunch", "Fire Punch", True)


def test_the_picker_opens_on_every_wishable_item(shop_obj, monkeypatch):
    from types import SimpleNamespace

    host = shop_obj.AnkimonItemsWeb.__new__(shop_obj.AnkimonItemsWeb)
    wishlist = importlib.import_module("Ankimon.functions.item_wishlist")

    # A small pool keeps the answer readable: the real one holds a thousand items.
    monkeypatch.setattr(wishlist, "item_pool", lambda: ["firepunch", "linking-cord", "potion"])

    # The picker's first view is the whole pool — bundled sprites, downloaded
    # ones, the shop's stock and its TMs — whether or not the player owns them.
    offered = host.handle_wishlist_items()["results"]
    assert [item["id"] for item in offered] == ["firepunch", "linking-cord", "potion"]
    assert offered[1]["name"] == "Linking Cord"
    assert offered[1]["image_url"].endswith("/linking-cord.png")


class _WishlistSettings:
    """A settings service with just the wishlist key."""

    def __init__(self, values=None):
        self.values = {"gui.item_wishlist": []} | (values or {})

    def get(self, key, default=None):
        return self.values.get(key, default)

    def set(self, key, value, explicit_overrides=None):
        self.values[key] = value
        return True


def test_the_items_screen_toggles_a_wish(shop_obj, monkeypatch):
    """"Add to item wishlist" on an Items row writes the item's identifier;
    a second click takes it off, and a name the wishlist cannot hold stays off."""
    from types import SimpleNamespace

    host = shop_obj.AnkimonItemsWeb.__new__(shop_obj.AnkimonItemsWeb)
    wishlist = importlib.import_module("Ankimon.functions.item_wishlist")
    monkeypatch.setattr(wishlist, "item_pool", lambda: ["Black-Augurite", "potion"])
    settings = _WishlistSettings()
    host.shop_manager = SimpleNamespace(settings_obj=settings)

    # Two items carry capitals in their identifier.
    for item in ("potion", "Black-Augurite"):
        assert host.handle_toggle_wishlist(item) == {"ok": True, "on": True}
        assert settings.values["gui.item_wishlist"] == [item]

        assert host.handle_toggle_wishlist(item) == {"ok": True, "on": False}
        assert settings.values["gui.item_wishlist"] == []

    # A wish the pool does not hold is dropped, and says so.
    refused = host.handle_toggle_wishlist("not-an-item")
    assert refused == {"ok": True, "on": False}
    assert settings.values["gui.item_wishlist"] == []


def test_a_goal_is_higher_than_what_the_bag_holds(shop_obj, monkeypatch):
    host = shop_obj.AnkimonItemsWeb.__new__(shop_obj.AnkimonItemsWeb)
    wishlist = importlib.import_module("Ankimon.functions.item_wishlist")
    saved = {}
    monkeypatch.setattr(wishlist, "is_wished", lambda item: item == "potion")
    monkeypatch.setattr(wishlist, "owned_count", lambda item: 3)
    monkeypatch.setattr(wishlist, "set_goal", saved.__setitem__)

    assert host.handle_wishlist_goal("ether", 10)["ok"] is False  # Not a wish.
    assert host.handle_wishlist_goal("potion", 3)["ok"] is False
    assert saved == {}
    assert host.handle_wishlist_goal("potion", 10) == {"ok": True}
    assert saved == {"potion": 10}
    assert host.handle_wishlist_goal("potion", 0) == {"ok": True}  # No goal.
    assert saved == {"potion": 0}


def test_buying_a_wished_item_says_how_far_its_goal_is(shop_obj, monkeypatch):
    from types import SimpleNamespace

    host = shop_obj.AnkimonItemsWeb.__new__(shop_obj.AnkimonItemsWeb)
    wishlist = importlib.import_module("Ankimon.functions.item_wishlist")
    bag, wishes, goals = {"potion": 3}, ["potion"], {"potion": 5}

    def give_item(name, item_type=None):
        bag[name] += 1
        if bag[name] >= goals.get(name, 999):
            wishes.remove(name)

    monkeypatch.setattr(shop_obj, "give_item", give_item)
    monkeypatch.setattr(wishlist, "goals", lambda: dict(goals))
    monkeypatch.setattr(wishlist, "is_wished", lambda name: name in wishes)
    host.shop_manager = SimpleNamespace(get_callback=lambda key: 9999, set_callback=lambda key, value: None)
    host._find_serialized = lambda name: {
        "in_shop": True, "ui_name": "Potion", "price": 20, "owned_quantity": bag["potion"]}

    assert host.handle_buy("potion", False)["message"] == "Bought Potion for 20¥, you have 4 now out of 5"
    assert host.handle_buy("potion", False)["message"] == "Bought Potion for 20¥, you have reached your goal"
    goals.clear()
    assert host.handle_buy("potion", False)["message"] == "Bought Potion for 20¥"


def test_a_wish_that_the_shop_has_every_day_counts_for_its_goal_and_its_limit(shop_obj, monkeypatch):
    from types import SimpleNamespace

    host = shop_obj.AnkimonItemsWeb.__new__(shop_obj.AnkimonItemsWeb)
    wishlist = importlib.import_module("Ankimon.functions.item_wishlist")
    item = {"in_shop": True, "ui_name": "Antidote", "price": 200, "owned_quantity": 1, "left": 1}
    bought = []
    monkeypatch.setattr(shop_obj, "give_item", lambda name, item_type=None: None)
    monkeypatch.setattr(wishlist, "goals", lambda: {"antidote": 5})
    monkeypatch.setattr(wishlist, "is_wished", lambda name: True)
    host.shop_manager = SimpleNamespace(
        get_callback=lambda key: 9999, set_callback=lambda key, value: None, count_purchase=bought.append)
    host._find_serialized = lambda name: item

    assert host.handle_buy("antidote", False)["message"] == "Bought Antidote for 200¥, you have 2 now out of 5"
    assert bought == ["antidote"]
    item["left"] = 0
    assert host.handle_buy("antidote", False) == {"ok": False, "message": "Antidote is sold out until tomorrow."}
    assert bought == ["antidote"]


def test_the_bridge_exposes_exactly_the_two_picker_calls():
    bridge = (Path(__file__).parent.parent / "src" / "Ankimon" / "ankimon_items_web" / "shop_obj.py").read_text(
        encoding="utf-8"
    )
    settings_bridge = bridge.split("class SettingsBridge(QObject):", 1)[1].split("\nclass ", 1)[0]
    assert "def getWishlistItems(self):" in settings_bridge
    assert "def searchWishlistItems(self, query):" in settings_bridge


def test_handle_buy_aborts_without_stock_or_item_when_cash_write_fails(shop_obj, monkeypatch):
    from types import SimpleNamespace

    host = shop_obj.AnkimonItemsWeb.__new__(shop_obj.AnkimonItemsWeb)
    item = {"in_shop": True, "ui_name": "Antidote", "price": 200, "owned_quantity": 0, "left": 1}
    given = []
    counted = []
    batch_events = []

    class _FakeBatch:
        def __enter__(self):
            batch_events.append("enter")
            return self

        def __exit__(self, exc_type, exc, tb):
            batch_events.append("rollback" if exc_type else "commit")
            return False

    monkeypatch.setattr(shop_obj, "give_item", lambda name, item_type=None: given.append(name))
    monkeypatch.setattr(
        shop_obj.services,
        "db",
        SimpleNamespace(write_batch=lambda: _FakeBatch(), get_user_data=lambda key: None),
    )
    host.shop_manager = SimpleNamespace(
        get_callback=lambda key: 9999,
        set_callback=lambda key, value: False,
        count_purchase=counted.append,
    )
    host._find_serialized = lambda name: item

    res = host.handle_buy("antidote", False)
    assert res["ok"] is False
    assert given == []
    assert batch_events == ["enter", "rollback"]


def test_handle_buy_refuses_when_settings_have_load_error(shop_obj, monkeypatch):
    from types import SimpleNamespace

    host = shop_obj.AnkimonItemsWeb.__new__(shop_obj.AnkimonItemsWeb)
    item = {"in_shop": True, "ui_name": "Antidote", "price": 200, "owned_quantity": 0, "left": 1}
    calls = []
    monkeypatch.setattr(shop_obj, "give_item", lambda *a, **kw: calls.append("give"))
    host.shop_manager = SimpleNamespace(
        settings_obj=SimpleNamespace(load_error=OSError("database is locked")),
        get_callback=lambda key: 9999,
        set_callback=lambda key, value: calls.append("cash") or False,
        count_purchase=lambda name: calls.append("stock"),
    )
    host._find_serialized = lambda name: item

    res = host.handle_buy("antidote", False)
    assert res["ok"] is False
    assert "Restart Anki" in res["message"]
    assert calls == []


def test_handle_buy_debits_after_stock_and_reports_failed_refund_when_give_item_raises(
    shop_obj, monkeypatch
):
    from types import SimpleNamespace

    def _run(refund_mode):
        host = shop_obj.AnkimonItemsWeb.__new__(shop_obj.AnkimonItemsWeb)
        item = {"in_shop": True, "ui_name": "Antidote", "price": 200, "owned_quantity": 0, "left": 1}
        order = []
        calls = []

        def count_stock(name):
            order.append("stock")

        def set_cash(key, value):
            order.append("cash")
            calls.append(value)
            if len(calls) == 1:
                return True
            if refund_mode == "false":
                return False
            raise RuntimeError("refund db locked")

        def fail_give(*a, **kw):
            order.append("give")
            raise RuntimeError("items db locked")

        monkeypatch.setattr(shop_obj, "give_item", fail_give)
        host.shop_manager = SimpleNamespace(
            get_callback=lambda key: 9999,
            set_callback=set_cash,
            count_purchase=count_stock,
        )
        host._find_serialized = lambda name: item
        return host.handle_buy("antidote", False), calls, order

    res_false, calls_false, order_false = _run("false")
    assert res_false["ok"] is False
    assert order_false[:3] == ["stock", "cash", "give"]
    assert "could not be refunded" in res_false["message"]
    assert "200¥" in res_false["message"]
    assert calls_false == [9799, 9999]

    res_exc, calls_exc, order_exc = _run("raise")
    assert res_exc["ok"] is False
    assert order_exc[:3] == ["stock", "cash", "give"]
    assert "items db locked" in res_exc["message"]
    assert "could not be refunded" in res_exc["message"]
    assert calls_exc == [9799, 9999]


def test_battle_loop_cash_reward_writes_cash_before_daily_cap():
    from pathlib import Path

    src = Path(__file__).resolve().parent.parent / "src/Ankimon/battle_loop.py"
    text = src.read_text(encoding="utf-8")
    reward_block = text.split("if allowed_amount > 0:", 1)[1].split(
        "if (\n            battle_sounds == True", 1
    )[0]
    cash_pos = reward_block.index('"trainer.cash"')
    earned_pos = reward_block.index('"trainer.cash_earned_today"')
    assert "write_batch" in reward_block
    assert cash_pos < earned_pos


def test_handle_save_settings_commits_atomically_via_save_config(shop_obj):
    from types import SimpleNamespace

    host = shop_obj.AnkimonItemsWeb.__new__(shop_obj.AnkimonItemsWeb)
    saved_full = []
    set_calls = []
    config = {"audio.volume": 50, "battle.cards_per_round": 1}
    fake_settings = SimpleNamespace(
        config=config,
        load_config=lambda: dict(config),
        set=lambda *args, **kwargs: set_calls.append(args),
        save_config=lambda cfg, explicit_overrides=None: saved_full.append(dict(cfg)) or False,
    )
    host.shop_manager = SimpleNamespace(settings_obj=fake_settings)

    res = host.handle_save_settings({"audio.volume": 75, "battle.cards_per_round": 2})
    assert res["ok"] is False
    assert set_calls == []
    assert len(saved_full) == 1
    assert saved_full[0]["audio.volume"] == 75
    assert saved_full[0]["battle.cards_per_round"] == 2


def test_battle_loop_cash_reward_batches_date_and_recovers_on_commit_error():
    from pathlib import Path

    src = Path(__file__).resolve().parent.parent / "src/Ankimon/battle_loop.py"
    text = src.read_text(encoding="utf-8")
    reward_block = text.split("if cash_interval > 0 and total_reviews % cash_interval == 0:", 1)[1].split(
        "if (\n            battle_sounds == True", 1
    )[0]
    assert 'settings_obj.set(\n                                        "trainer.last_cash_reward_date", today_str' in reward_block
    assert "except Exception as reward_err:" in reward_block
    assert 'cfg["trainer.last_cash_reward_date"] = old_date' in reward_block
    assert 'cfg["trainer.cash_earned_today"] = old_earned' in reward_block
    assert 'cfg["trainer.cash"] = old_cash' in reward_block


def test_handle_buy_defers_wishlist_drop_until_after_batch_commit(shop_obj, monkeypatch):
    from types import SimpleNamespace

    host = shop_obj.AnkimonItemsWeb.__new__(shop_obj.AnkimonItemsWeb)
    item = {"in_shop": True, "ui_name": "Antidote", "price": 200, "owned_quantity": 0, "left": 1}
    events_order = []

    class _FakeBatch:
        def __enter__(self):
            events_order.append("enter")
            return self

        def __exit__(self, exc_type, exc, tb):
            events_order.append("rollback" if exc_type else "commit")
            return False

    def _give(name, item_type=None, *, check_wishlist=True):
        events_order.append(f"give:{check_wishlist}")

    _give._supports_deferred_wishlist = True
    monkeypatch.setattr(shop_obj, "give_item", _give)
    monkeypatch.setattr(
        shop_obj.services,
        "db",
        SimpleNamespace(write_batch=lambda: _FakeBatch(), get_user_data=lambda key: None),
    )
    import Ankimon.functions.item_wishlist as item_wishlist

    monkeypatch.setattr(
        item_wishlist, "drop_reached_goal", lambda name: events_order.append(f"drop:{name}")
    )
    host.shop_manager = SimpleNamespace(
        settings_obj=SimpleNamespace(config={"trainer.cash": 9999}),
        get_callback=lambda key: 9999,
        set_callback=lambda key, value: True,
        count_purchase=lambda name: events_order.append("stock"),
    )
    host._find_serialized = lambda name: item

    res = host.handle_buy("antidote", False)
    assert res["ok"] is True
    assert events_order == ["enter", "stock", "give:False", "commit", "drop:antidote"]


def test_handle_reroll_rolls_back_and_keeps_stock_when_cash_write_fails(shop_obj, monkeypatch):
    from types import SimpleNamespace

    host = shop_obj.AnkimonItemsWeb.__new__(shop_obj.AnkimonItemsWeb)
    batch_events = []

    class _FakeBatch:
        def __enter__(self):
            batch_events.append("enter")
            return self

        def __exit__(self, exc_type, exc, tb):
            batch_events.append("rollback" if exc_type else "commit")
            return False

    fake_settings = SimpleNamespace(
        config={"trainer.cash": 1000}, compute_gui_config=lambda: None, load_error=None
    )
    sm = SimpleNamespace(
        settings_obj=fake_settings,
        daily_items_reroll_cost=500,
        todays_daily_items=["potion"],
        todays_daily_tms=["tm01"],
        get_callback=lambda key: 1000,
        set_callback=lambda key, val: False,
        pick_items=lambda rng: ["ultra-ball"],
        get_tm_pool=lambda: ["tm02"],
        number_of_daily_items=1,
        bought_today=lambda today: {},
    )
    monkeypatch.setattr(
        shop_obj.services,
        "db",
        SimpleNamespace(write_batch=lambda: _FakeBatch(), set_user_data=lambda *a, **kw: None),
    )
    host.shop_manager = sm

    res = host.handle_reroll()
    assert res["ok"] is False
    assert batch_events == ["enter", "rollback"]
    assert sm.todays_daily_items == ["potion"]
    assert sm.todays_daily_tms == ["tm01"]
    assert fake_settings.config["trainer.cash"] == 1000
