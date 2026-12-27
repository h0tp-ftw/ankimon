"""The trade mechanism reports what really happened to the save (#1318, #1435).

The trade window is a web page (``dialog_boxes/trading``); these drive the
mechanism behind it — the same steps, from the passwords to the save — on a
real database and without Qt. A second connection to the save makes the writes
fail the way they do for players. The web window itself is Tier-2 material and
stands in here as a plain object that only opens and closes.
"""

import hashlib
import importlib
import sqlite3
import sys
import types
from contextlib import closing
from html import unescape

import pytest

from Ankimon.dialog_boxes.trading import trading as module

THEIR_CODE = "-200,133,30,0,0,0,0,0,0,0,0,31,31,31,31,31,31,12,33,39,45,98"
MY_CODE = "-200,25,20,0,0,0,0,0,0,0,0,31,31,31,31,31,31,12,33"
LOCKED_CODE = MY_CODE.replace("-200,", "-201,50,")
SAVED = "Successfully traded for Eevee!"
NOT_SAVED = "The trade was not saved, so nothing changed."

SIX = ("hp", "atk", "def", "spa", "spd", "spe")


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
def world(tmp_path, monkeypatch):
    """The save, the patched services, and a way to open trade mechanisms.

    Two trades opened here share the one save, like two players trading with
    each other.
    """
    messages, refreshed = [], []
    database = importlib.import_module("Ankimon.pyobj.database_manager")

    db = database.AnkimonDB(db_path=tmp_path / "ankimon.db")
    db.save_pokemon(
        {"individual_id": "traded", "id": 25, "name": "Pikachu", "level": 20}
    )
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

    def open_trade(**fields):
        window = module.PokemonTrade(
            **{
                "name": "Pikachu",
                "id": 25,
                "level": 20,
                "ability": "Static",
                "iv": dict.fromkeys(SIX, 31),
                "ev": dict.fromkeys(SIX, 0),
                "gender": "M",
                "attacks": ["tackle"],
                "individual_id": "traded",
                "shiny": False,
                **fields,
            },
            logger=types.SimpleNamespace(
                log_and_showinfo=lambda level, message: messages.append(message)
            ),
            refresh_callback=lambda: refreshed.append(True),
        )
        return types.SimpleNamespace(
            db=db,
            window=window,
            config=config,
            messages=messages,
            refreshed=refreshed,
        )

    yield types.SimpleNamespace(open=open_trade, db=db, config=config, messages=messages)
    db.close()


@pytest.fixture
def trade(world):
    """A trade of Pikachu for Eevee, with the passwords already generated."""
    opened = world.open()
    opened.window.generate_passwords(THEIR_CODE)
    return opened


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


def save_claim(db, **claim):
    claim = {"individual_id": "gift-claim:one", "gift_pokemon": "traded", **claim}
    db.execute(
        "INSERT INTO pokemon_history (individual_id, data) VALUES (?, ?)",
        (claim["individual_id"], db._obfuscate(claim)),
    )


@pytest.mark.parametrize(
    "name", ["Oura", "Oura & co", "<b>Oura</b> & co", "&lt;3 Oura"]
)
def test_a_gift_is_refused_however_old_the_window_is(trade, name):
    gift = {"gift_id": "one", "gift_from": name}
    trade.db.save_pokemon({**trade.db.get_pokemon("traded"), **gift})
    save_claim(trade.db, gift_tradable=False)
    perform = trade.window.perform_trade(trade.window._their_password_part)
    assert perform["ok"] is True
    assert trade.window.do_trade()["ok"] is False

    (why,) = trade.messages
    # The message box reads it as HTML. Without need for that, the log has no tags.
    assert why.startswith("<p>") is (name != "Oura")
    plain = unescape(why.removeprefix("<p>").removesuffix("</p>"))
    assert plain == f"{name} gave you this one to keep, so it can't be traded."
    assert_nothing_changed(trade)

    trade.window.trade_window.close()
    trade.window.check_and_trade()
    assert trade.messages == [why] * 2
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


# ---------------- A gift that waits for a trainer level (#1435) ----------------


@pytest.fixture
def players(world):
    """Two players: the first has a locked Pikachu, and the second an Eevee."""
    world.db.save_pokemon({**world.db.get_pokemon("traded"), "unlock_level": 50})
    world.db.save_pokemon(
        {"individual_id": "eevee", "id": 133, "name": "Eevee", "level": 30}
    )
    mine = world.open()
    theirs = world.open(
        **{
            "individual_id": "eevee",
            "id": 133,
            "name": "Eevee",
            "level": 30,
            "attacks": ["tackle", "tailwhip", "growl", "swift"],
        }
    )
    return types.SimpleNamespace(
        mine=mine, theirs=theirs, db=world.db, messages=world.messages
    )


def test_a_trade_without_a_lock_has_the_codes_and_passwords_it_always_had(world):
    """Both of 2.9.0 and older, so that it can still trade with this version."""
    trade = world.open()
    assert trade.window.trade_code() == MY_CODE and trade.window.unlock_level == 0
    answer = trade.window.generate_passwords(THEIR_CODE)
    assert answer["my_part"] == "fb2ebf0cdc12891b7186457a16b2497102"
    assert trade.window._their_password_part == "41da68396557ac3036cb6a24346382e502"


@pytest.mark.parametrize("trainer_level", [3, 80])
def test_the_lock_goes_to_the_new_owner(players, trainer_level):
    """The window says what the Pokémon needs, which is true for both players."""
    mine, theirs = players.mine, players.theirs
    mine.db.set_config_value("trainer.level", trainer_level)
    assert mine.window.trade_code() == LOCKED_CODE and mine.window.unlock_level == 50
    for_them = mine.window.generate_passwords(theirs.window.trade_code())["my_part"]
    for_me = theirs.window.generate_passwords(mine.window.trade_code())["my_part"]
    assert for_them[-2:] == for_me[-2:] == "03"
    needs = "Pikachu\nIts owner needs trainer\nlevel 50 to use it."
    assert (
        theirs.window.preview_other(mine.window.trade_code())["display_name"] == needs
    )
    assert mine.window.own_name() == needs
    assert (
        mine.window.preview_other(theirs.window.trade_code())["display_name"]
        == "Eevee"
    )

    confirmed = theirs.window.perform_trade(for_them)
    assert confirmed["ok"] is True
    question = "Are you sure you want to trade your Eevee for Pikachu?"
    needs = f"To use Pikachu, you need trainer level 50. You are at {trainer_level}."
    assert confirmed["confirm"] == f"{question}\n\n{needs}"
    assert theirs.window.do_trade()["ok"] is True
    assert theirs.messages[-1] == "Successfully traded for Pikachu!"
    (pikachu,) = [
        mon
        for mon in theirs.db.get_all_pokemon()
        if mon["name"] == "Pikachu" and mon["individual_id"] != "traded"
    ]
    assert pikachu["unlock_level"] == 50 and "gift_id" not in pikachu

    assert mine.window.perform_trade(for_me)["ok"] is True
    assert mine.window.do_trade()["ok"] is True
    assert mine.messages[-1] == "Successfully traded for Eevee!"
    assert not any(
        mon.get("unlock_level")
        for mon in mine.db.get_all_pokemon()
        if mon["name"] == "Eevee"
    )
    # It can go on to a third player.
    assert "unlock_level" in theirs.db.get_pokemon(pikachu["individual_id"])


@pytest.mark.parametrize("edited", [MY_CODE, LOCKED_CODE.replace("50", "1", 1)])
def test_a_lock_that_is_cut_out_of_the_code_stops_the_trade(players, edited):
    mine, theirs = players.mine, players.theirs
    for_them = mine.window.generate_passwords(theirs.window.trade_code())["my_part"]
    theirs.window.generate_passwords(edited)
    for password in (for_them, for_them[:-2] + theirs.window.trade_version):
        answer = theirs.window.perform_trade(password)
        assert answer["ok"] is False
        assert answer["message"].startswith(
            ("Trade incompatible", "Incorrect password")
        )
    assert sorted(names_on_disk(mine.db)) == ["Eevee", "Pikachu"]


def test_an_older_ankimon_is_told_to_update(players):
    """It takes the code of a locked one for one from before the versions."""
    mine, theirs = players.mine, players.theirs
    for_them = mine.window.generate_passwords(theirs.window.trade_code())["my_part"]
    codes = sorted([mine.window.trade_code(), theirs.window.trade_code()])
    digest = hashlib.sha256("|".join(codes).encode()).hexdigest()
    for half in (digest[:32], digest[32:]):
        answer = mine.window.perform_trade(f"{half}02")
        assert answer["ok"] is False
        assert "get the latest version" in answer["message"]
        assert half != for_them[:-2]  # And it can't fit there, either.
    assert sorted(names_on_disk(mine.db)) == ["Eevee", "Pikachu"]


def test_legacy_mode_of_the_other_player_does_not_matter(players):
    mine, theirs = players.mine, players.theirs
    for_them = mine.window.generate_passwords(
        theirs.window.trade_code(legacy=True)
    )["my_part"]
    for_me = theirs.window.generate_passwords(
        mine.window.trade_code(), legacy=True
    )["my_part"]
    assert theirs.window.perform_trade(for_them)["ok"] is True
    assert theirs.window.do_trade()["ok"] is True
    assert mine.window.perform_trade(for_me)["ok"] is True
    assert mine.window.do_trade()["ok"] is True
    assert "Successfully traded for Pikachu!" in players.messages
    assert "Successfully traded for Eevee!" in players.messages


@pytest.mark.parametrize("level", ["0", "1000", "-5", "x", ""])
def test_a_code_with_a_lock_that_cannot_be_is_refused(world, level):
    trade = world.open(id=133, name="Eevee", individual_id="eevee")
    answer = trade.window.generate_passwords(f"-201,{level},{MY_CODE[5:]}")
    assert answer["ok"] is False
    assert answer["message"] == "Invalid trade code format. Please check the code."


# ---------------- A trade that stopped halfway stays in the save ----------------


def test_generating_remembers_the_exchange(trade):
    """The save holds what was offered, and nothing of a partner password yet."""
    row = trade.db.get_pending_trade("traded")
    assert row["to_receive"] == THEIR_CODE
    assert not row["partner_password"]
    assert trade.window.pending_trade()["partner_name"] == "Eevee"


def test_saving_keeps_the_partner_password_for_later(trade):
    trade.window.save_trade("9e7b3d1f5a8c2064bd1e4f9a3c7d5b8e2f6a019d")
    row = trade.db.get_pending_trade("traded")
    assert row["partner_password"] == "9e7b3d1f5a8c2064bd1e4f9a3c7d5b8e2f6a019d"

    # Saving again without a password leaves what the save holds as it is.
    trade.window.save_trade("")
    assert trade.db.get_pending_trade("traded")["partner_password"] == (
        "9e7b3d1f5a8c2064bd1e4f9a3c7d5b8e2f6a019d"
    )


def test_a_completed_trade_forgets_the_exchange(trade):
    assert trade.db.get_pending_trade("traded") is not None
    assert confirm(trade)["ok"] is True
    assert trade.db.get_pending_trade("traded") is None


def test_a_stopped_trade_stays_in_the_save(trade):
    trade.db.save_pokemon({"individual_id": "other", "id": 7, "name": "Squirtle"})
    trade.db.delete_pokemon("traded")
    confirm(trade)  # Fails: the Pokémon is gone; the exchange waits.

    assert trade.messages[0].startswith(NOT_SAVED)
    assert trade.db.get_pending_trade("traded") is not None


def test_resuming_fills_the_password_in_and_can_perform(trade):
    trade.window.save_trade("9e7b3d1f5a8c2064bd1e4f9a3c7d5b8e2f6a019d")

    answer = trade.window.resume_trade()
    assert answer["ok"] is True
    assert len(answer["my_part"]) == 34 and answer["my_part"].endswith(
        trade.window.trade_version
    )
    assert answer["partner_password"] == "9e7b3d1f5a8c2064bd1e4f9a3c7d5b8e2f6a019d"
    assert answer["their_code"] == THEIR_CODE

    # The page can perform right away, without generating again.
    confirmed = trade.window.perform_trade(trade.window._their_password_part)
    assert confirmed["ok"] is True and confirmed["confirm"].startswith("Are you sure")
    assert trade.window.do_trade()["ok"] is True
    assert trade.db.get_pending_trade("traded") is None


def test_resuming_without_a_saved_password_inputs_nothing(trade):
    trade.db.set_pending_trade_password("traded", None)

    answer = trade.window.resume_trade()
    assert answer["ok"] is True and answer["partner_password"] == ""


def test_resuming_with_nothing_saved_says_so(world):
    trade = world.open()
    assert trade.window.resume_trade()["ok"] is False
