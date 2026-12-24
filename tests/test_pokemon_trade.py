"""The trade window reports what really happened to the save (#1318).

These drive the real window, buttons and database. A second connection to the
save makes the writes fail the way they do for players.
"""

import importlib
import sqlite3
import sys
import types
from contextlib import closing

import pytest

pytest.importorskip("PyQt6")

THEIR_CODE = "-200,133,30,0,0,0,0,0,0,0,0,31,31,31,31,31,31,12,33,39,45,98"
SAVED = "Successfully traded for Eevee!"
NOT_SAVED = "The trade was not saved, so nothing changed."


@pytest.fixture
def trade(qtbot, anki_host, tmp_path, monkeypatch):
    """A trade window for Pikachu with Eevee's code and password filled in."""
    from PyQt6.QtWidgets import QDialog, QMessageBox

    messages, refreshed = [], []
    anki_host.utils = types.ModuleType("aqt.utils")
    anki_host.utils.showInfo = anki_host.utils.showWarning = messages.append
    monkeypatch.setitem(sys.modules, "aqt.utils", anki_host.utils)
    database = importlib.import_module("Ankimon.pyobj.database_manager")
    module = importlib.import_module("Ankimon.pyobj.pokemon_trade")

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
    monkeypatch.setattr(QDialog, "exec", lambda self: self.show())
    monkeypatch.setattr(
        QMessageBox, "exec", lambda self: QMessageBox.StandardButton.Yes
    )
    parent = QDialog()
    qtbot.addWidget(parent)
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
        parent_window=parent,
    )
    window.trade_code_input.setText(THEIR_CODE)
    window.trade_button.click()
    window.other_password_input.setText(window._their_password_part)
    yield types.SimpleNamespace(
        db=db, window=window, config=config, messages=messages, refreshed=refreshed
    )
    db.close()


def names_on_disk(db):
    with closing(sqlite3.connect(db.db_path)) as reader:
        return [row[0] for row in reader.execute("SELECT name FROM captured_pokemon")]


def assert_nothing_changed(trade):
    assert names_on_disk(trade.db) == ["Pikachu"]
    assert trade.config["trainer.xp_share"] == "traded"
    assert not trade.refreshed


def test_a_saved_trade_says_so_once_and_closes_the_window(trade):
    trade.window.password_button.click()

    assert trade.messages == [SAVED]
    assert names_on_disk(trade.db) == ["Eevee"]
    (eevee,) = trade.db.get_all_pokemon()
    assert eevee["captured_date"] and "capture_date" not in eevee
    # Without these, switching to it could copy them from the active Pokémon.
    assert eevee["held_item"] is None and eevee["is_favorite"] is False
    assert "gift_id" not in eevee  # A code has no place for the mark of a gift.
    assert trade.config["trainer.xp_share"] is None
    assert trade.refreshed
    assert not trade.window.trade_window.isVisible()


@pytest.mark.parametrize("lock", ["BEGIN IMMEDIATE", "BEGIN"])
def test_a_locked_save_changes_nothing_and_the_trade_can_be_retried(trade, lock):
    # Another writer stops the UPDATE. Another reader only stops the commit.
    with closing(sqlite3.connect(trade.db.db_path)) as other:
        other.execute(lock)
        other.execute("SELECT * FROM captured_pokemon").fetchall()
        trade.window.password_button.click()

    assert trade.messages == [NOT_SAVED]
    assert trade.window.trade_window.isVisible()
    trade.db.set_user_data("unrelated", True)  # must not carry the trade along
    assert_nothing_changed(trade)

    trade.window.password_button.click()
    assert trade.messages == [NOT_SAVED, SAVED]
    assert names_on_disk(trade.db) == ["Eevee"]
    assert not trade.window.trade_window.isVisible()


def test_a_pokemon_that_is_gone_is_not_traded(trade):
    trade.db.save_pokemon({"individual_id": "other", "id": 7, "name": "Squirtle"})
    trade.db.delete_pokemon("traded")
    trade.window.password_button.click()

    assert len(trade.messages) == 1 and trade.messages[0].startswith(NOT_SAVED)
    assert names_on_disk(trade.db) == ["Squirtle"]
    assert not trade.refreshed
    assert trade.window.trade_window.isVisible()


def test_an_error_after_the_save_still_closes_the_window(trade):
    def fail():
        raise RuntimeError("the PC is gone")

    trade.window.refresh_callback = fail
    trade.window.password_button.click()

    assert trade.messages == [
        SAVED,
        "The trade was saved, but an error occurred afterwards.",
    ]
    assert names_on_disk(trade.db) == ["Eevee"]
    assert not trade.window.trade_window.isVisible()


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
    trade.window.password_button.click()

    (message,) = trade.messages
    assert message.startswith("You can't trade your Main Pokémon!")
    assert_nothing_changed(trade)

    trade.messages.clear()
    trade.window.trade_window.close()
    trade.window.check_and_trade()
    assert trade.messages == [message]
    assert not trade.window.trade_window.isVisible()


def save_claim(db, **claim):
    claim = {"individual_id": "gift-claim:one", "gift_pokemon": "traded", **claim}
    db.execute(
        "INSERT INTO pokemon_history (individual_id, data) VALUES (?, ?)",
        (claim["individual_id"], db._obfuscate(claim)),
    )


@pytest.mark.parametrize("name", ["Oura", "Oura & co", "<b>Oura</b> & co", "&lt;3 Oura"])
def test_a_gift_is_refused_however_old_the_window_is(trade, name):
    from PyQt6.QtGui import QTextDocumentFragment

    gift = {"gift_id": "one", "gift_from": name}
    trade.db.save_pokemon({**trade.db.get_pokemon("traded"), **gift})
    save_claim(trade.db, gift_tradable=False)
    trade.window.password_button.click()
    (why,) = trade.messages
    # The message box reads it as HTML. Without need for that, the log has no tags.
    assert why.startswith("<p>") is (name != "Oura")
    shown = QTextDocumentFragment.fromHtml(why).toPlainText()
    assert shown == f"{name} gave you this one to keep, so it can't be traded."
    assert_nothing_changed(trade)

    trade.window.trade_window.close()
    trade.window.check_and_trade()
    assert trade.messages == [why] * 2
    assert not trade.window.trade_window.isVisible()


@pytest.mark.parametrize("window_open", [True, False])
def test_a_gift_shows_up_in_an_open_pc(trade, monkeypatch, window_open):
    module = importlib.import_module("Ankimon.pyobj.pokemon_trade")
    told = []
    singletons = types.ModuleType("Ankimon.singletons")
    if window_open:
        singletons.notify_stats_changed = lambda: told.append(True)
    monkeypatch.setitem(sys.modules, "Ankimon.singletons", singletons)
    module._refresh_collection(lambda: told.append("callback"))
    assert told == (["callback", True] if window_open else ["callback"])
    # The gift is saved, so a screen that can't refresh is not worth a message.
    assert trade.messages == []


def test_the_trade_window_shows_sprites_only_when_they_are_on(trade, monkeypatch):
    from PyQt6.QtGui import QColor, QImage

    red = trade.db.db_path.parent / "red.png"
    image = QImage(32, 16, QImage.Format.Format_ARGB32)
    image.fill(QColor(200, 0, 0))
    image.save(str(red))
    module = importlib.import_module("Ankimon.pyobj.pokemon_trade")
    asked = []
    monkeypatch.setattr(
        module, "get_sprite_path", lambda **kwargs: asked.append(kwargs) or str(red)
    )
    shown = trade.window.other_pokemon_sprite_label
    code = trade.window.trade_code_input.text()

    # Hidden sprites leave an empty picture, so nothing moves in the window.
    assert (shown.pixmap().width(), shown.pixmap().height()) == (64, 64)
    assert shown.pixmap().toImage().pixelColor(32, 32).alpha() == 0

    trade.config["gui.show_sprites_across_ankimon"] = True
    trade.config["gui.gif_in_collection"] = False
    trade.window.update_other_pokemon_sprite(code)
    assert (shown.pixmap().width(), shown.pixmap().height()) == (64, 32)
    assert shown.pixmap().toImage().pixelColor(32, 16) == QColor(200, 0, 0)

    trade.window.open_trade_window()
    [yours] = [
        label.pixmap().toImage().pixelColor(32, 16)
        for label in trade.window.trade_window.findChildren(type(shown))
        if label.pixmap().width() == 64
    ]
    assert yours.red() == yours.green() == yours.blue() == 59

    # A Spinda's spots need the Pokémon, painted before the window opens.
    assert [ask["sprite_type"] for ask in asked] == ["png", "png"]
    assert asked[0]["individual"]["iv"] and asked[1]["individual"] is trade.window
    assert all(ask["wait"] for ask in asked)
