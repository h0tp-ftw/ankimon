"""The trade mechanism reports what really happened to the save (#1318).

The trade window is a web page now (``dialog_boxes/trading``); these drive the
mechanism behind it — the same steps, from the passwords to the save — on a
real database and without Qt. A second connection to the save makes the writes
fail the way they do for players. The web window itself is Tier-2 material and
stands in here as a plain object that only opens and closes.
"""

import importlib
import sqlite3
import sys
import types
from contextlib import closing

import pytest

from Ankimon.dialog_boxes.trading import trading as module

THEIR_CODE = "-200,133,30,0,0,0,0,0,0,0,0,31,31,31,31,31,31,12,33,39,45,98"
SAVED = "Successfully traded for Eevee!"
NOT_SAVED = "The trade was not saved, so nothing changed."


class FakeTradeWindow:
    """What the mechanism needs of the web window: a way to close it."""

    def __init__(self):
        self.visible = True

    def accept(self):
        self.visible = False

    def close(self):
        self.visible = False

    def isVisible(self):
        return self.visible


@pytest.fixture
def trade(tmp_path, monkeypatch):
    """A trade of Pikachu for Eevee, with the passwords already generated."""
    messages, refreshed = [], []
    database = importlib.import_module("Ankimon.pyobj.database_manager")

    db = database.AnkimonDB(db_path=tmp_path / "ankimon.db")
    pikachu = {"individual_id": "traded", "id": 25, "name": "Pikachu", "level": 20}
    db.save_pokemon(pikachu)
    db._get_connection().execute("PRAGMA busy_timeout = 25").close()
    config = {"trainer.xp_share": "traded", "gui.show_sprites_across_ankimon": False}
    settings = types.SimpleNamespace(
        get=lambda key, default=None: config.get(key, default), set=config.__setitem__
    )
    monkeypatch.setattr(module.services, "db", db)
    monkeypatch.setattr(module.services, "settings", settings)
    monkeypatch.setattr(
        module,
        "show_warning_with_traceback",
        lambda parent=None, exception=None, message="": messages.append(message),
    )
    monkeypatch.setattr(
        module.PokemonTrade,
        "open_trade_window",
        lambda self: setattr(self, "trade_window", FakeTradeWindow()),
    )

    window = module.PokemonTrade(
        name="Pikachu",
        id=25,
        level=20,
        ability="Static",
        iv=dict.fromkeys(("hp", "atk", "def", "spa", "spd", "spe"), 31),
        ev=dict.fromkeys(("hp", "atk", "def", "spa", "spd", "spe"), 0),
        gender="M",
        attacks=["tackle"],
        individual_id="traded",
        shiny=False,
        logger=types.SimpleNamespace(
            log_and_showinfo=lambda level, message: messages.append(message)
        ),
        refresh_callback=lambda: refreshed.append(True),
    )
    window.generate_passwords(THEIR_CODE)
    yield types.SimpleNamespace(
        db=db, window=window, config=config, messages=messages, refreshed=refreshed
    )
    db.close()


def confirm(trade):
    """The password step as the page plays it: check, confirm, perform."""
    answer = trade.window.perform_trade(trade.window._their_password_part)
    assert answer["ok"] is True and answer["confirm"].startswith("Are you sure")
    return trade.window.do_trade()


def names_on_disk(db):
    with closing(sqlite3.connect(db.db_path)) as reader:
        return [row[0] for row in reader.execute("SELECT name FROM captured_pokemon")]


def assert_nothing_changed(trade):
    assert names_on_disk(trade.db) == ["Pikachu"]
    assert trade.config["trainer.xp_share"] == "traded"
    assert not trade.refreshed


def test_a_saved_trade_says_so_once_and_closes_the_window(trade):
    assert confirm(trade)["ok"] is True

    assert trade.messages == [SAVED]
    assert names_on_disk(trade.db) == ["Eevee"]
    (eevee,) = trade.db.get_all_pokemon()
    assert eevee["captured_date"] and "capture_date" not in eevee
    # Without these, switching to it could copy them from the active Pokémon.
    assert eevee["held_item"] is None and eevee["is_favorite"] is False
    assert trade.config["trainer.xp_share"] is None
    assert trade.refreshed
    assert not trade.window.trade_window.isVisible()


@pytest.mark.parametrize("lock", ["BEGIN IMMEDIATE", "BEGIN"])
def test_a_locked_save_changes_nothing_and_the_trade_can_be_retried(trade, lock):
    # Another writer stops the UPDATE. Another reader only stops the commit.
    with closing(sqlite3.connect(trade.db.db_path)) as other:
        other.execute(lock)
        other.execute("SELECT * FROM captured_pokemon").fetchall()
        confirm(trade)

    assert trade.messages == [NOT_SAVED]
    assert trade.window.trade_window.isVisible()
    trade.db.set_user_data("unrelated", True)  # must not carry the trade along
    assert_nothing_changed(trade)

    confirm(trade)
    assert trade.messages == [NOT_SAVED, SAVED]
    assert names_on_disk(trade.db) == ["Eevee"]
    assert not trade.window.trade_window.isVisible()


def test_a_pokemon_that_is_gone_is_not_traded(trade):
    trade.db.save_pokemon({"individual_id": "other", "id": 7, "name": "Squirtle"})
    trade.db.delete_pokemon("traded")
    confirm(trade)

    assert len(trade.messages) == 1 and trade.messages[0].startswith(NOT_SAVED)
    assert names_on_disk(trade.db) == ["Squirtle"]
    assert not trade.refreshed
    assert trade.window.trade_window.isVisible()


def test_an_error_after_the_save_still_closes_the_window(trade):
    def fail():
        raise RuntimeError("the PC is gone")

    trade.window.refresh_callback = fail
    confirm(trade)

    assert trade.messages == [
        SAVED,
        "The trade was saved, but an error occurred afterwards.",
    ]
    assert names_on_disk(trade.db) == ["Eevee"]
    assert not trade.window.trade_window.isVisible()


def test_an_unconfirmed_trade_cannot_be_committed(trade):
    """A commit without a confirmation trades nothing."""
    answer = trade.window.do_trade()

    assert answer["ok"] is False and answer["message"]
    assert_nothing_changed(trade)


def test_only_the_confirmed_offer_can_be_committed(trade):
    """The save commits the offer the confirm question showed, exactly."""
    answer = trade.window.perform_trade(trade.window._their_password_part)
    assert answer["ok"] is True

    # Whatever the page holds afterwards, the commit uses the approved offer.
    trade.window.their_code = (
        "-200,7,30,0,0,0,0,0,0,0,0,31,31,31,31,31,31,12,33,39,45,98"
    )
    assert trade.window.do_trade()["ok"] is True
    assert names_on_disk(trade.db) == ["Eevee"]

    # The approval is spent: committing again needs its own confirmation.
    assert trade.window.do_trade()["ok"] is False
    assert [p["name"] for p in trade.db.get_all_pokemon()] == ["Eevee"]


def test_the_main_pokemon_cannot_be_traded_after_a_battle_changed_it(
    trade, monkeypatch
):
    """The PC still has the level and EVs from before the battle (#1312)."""
    opened = []
    monkeypatch.setattr(
        trade.window, "open_trade_window", lambda: opened.append("trade")
    )
    stale = {
        key: getattr(trade.window, key)
        for key in ("name", "id", "ability", "iv", "ev", "gender", "attacks", "shiny")
    }
    trade.db.save_main_pokemon({**stale, "individual_id": "traded", "level": 21})
    trade.window.check_and_trade()

    assert not opened
    assert len(trade.messages) == 1
    assert trade.messages[0].startswith("You can't trade your Main Pokémon!")

    # Another Pokémon that is the same in every way is not the main one.
    trade.db.save_main_pokemon({**stale, "individual_id": "twin", "level": 20})
    trade.window.check_and_trade()
    assert opened == ["trade"]


def test_the_main_pokemon_is_refused_however_old_the_window_is(trade):
    """The window compared level, EVs and moves, which every defeat changes (#1312)."""
    trade.db.save_main_pokemon(
        {"individual_id": "traded", "id": 25, "name": "Pikachu", "level": 21}
    )
    confirm(trade)

    (message,) = trade.messages
    assert message.startswith("You can't trade your Main Pokémon!")
    assert_nothing_changed(trade)

    trade.messages.clear()
    trade.window.trade_window.close()
    trade.window.check_and_trade()
    assert trade.messages == [message]
    assert not trade.window.trade_window.isVisible()


@pytest.mark.parametrize("window_open", [True, False])
def test_a_gift_shows_up_in_an_open_pc(trade, anki_host, monkeypatch, window_open):
    anki_host.utils = types.ModuleType("aqt.utils")
    monkeypatch.setitem(sys.modules, "aqt.utils", anki_host.utils)
    monthly = importlib.import_module("Ankimon.pyobj.pokemon_trade")
    told = []
    singletons = types.ModuleType("Ankimon.singletons")
    if window_open:
        singletons.notify_stats_changed = lambda: told.append(True)
    monkeypatch.setitem(sys.modules, "Ankimon.singletons", singletons)
    monthly._refresh_collection(lambda: told.append("callback"))
    assert told == (["callback", True] if window_open else ["callback"])
    # The gift is saved, so a screen that can't refresh is not worth a message.
    assert trade.messages == []
