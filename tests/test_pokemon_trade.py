"""The trade window reports what really happened to the save (#1318).

These drive the real window, buttons and database. A second connection to the
save makes the writes fail the way they do for players.
"""

import hashlib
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
def trade(open_window):
    """A trade window for Pikachu with Eevee's code and password filled in."""
    trade = open_window()
    trade.enter(THEIR_CODE)
    trade.window.other_password_input.setText(trade.window._their_password_part)
    return trade


@pytest.fixture
def open_window(qtbot, anki_host, tmp_path, monkeypatch):
    """Opens the trade window for Pikachu, or for the Pokémon with other ``fields``."""
    from PyQt6.QtWidgets import QDialog, QLineEdit, QMessageBox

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
    questions = []
    monkeypatch.setattr(
        QMessageBox,
        "exec",
        lambda self: questions.append(self.text()) or QMessageBox.StandardButton.Yes,
    )
    parent = QDialog()
    qtbot.addWidget(parent)

    def start(**fields):
        window = module.PokemonTrade(
            **{
                "name": "Pikachu",
                "id": 25,
                "level": 20,
                "ability": "Static",
                "iv": dict.fromkeys(("hp", "atk", "def", "spa", "spd", "spe"), 31),
                "ev": dict.fromkeys(("hp", "atk", "def", "spa", "spd", "spe"), 0),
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
            parent_window=parent,
        )

        def enter(code):
            """Paste the code of the other player. Returns the password for them."""
            window.trade_code_input.setText(code)
            window.trade_button.click()
            if hasattr(window, "password_interface"):
                return window.password_interface.findChild(QLineEdit).text()

        return types.SimpleNamespace(
            db=db,
            window=window,
            config=config,
            messages=messages,
            refreshed=refreshed,
            questions=questions,
            enter=enter,
            code=window.trade_code_display.text,
        )

    yield start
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


def item_quantity_on_disk(db, item_name):
    with closing(sqlite3.connect(db.db_path)) as reader:
        row = reader.execute(
            "SELECT quantity FROM items WHERE item_name = ?", (item_name,)
        ).fetchone()
        return row[0] if row else 0


# --- Held items ---


def test_a_held_item_is_returned_to_the_bag_on_trade(trade):
    trade.db.save_pokemon({**trade.db.get_pokemon("traded"), "held_item": "leftovers"})
    trade.window.password_button.click()

    assert trade.messages == [SAVED]
    assert names_on_disk(trade.db) == ["Eevee"]
    (eevee,) = trade.db.get_all_pokemon()
    assert eevee["held_item"] is None
    assert item_quantity_on_disk(trade.db, "leftovers") == 1


def test_a_held_item_stacks_with_existing_bag_stock(trade):
    trade.db.add_item("leftovers", 2)
    trade.db.save_pokemon({**trade.db.get_pokemon("traded"), "held_item": "leftovers"})
    trade.window.password_button.click()

    assert trade.messages == [SAVED]
    assert item_quantity_on_disk(trade.db, "leftovers") == 3


@pytest.mark.parametrize("lock", ["BEGIN IMMEDIATE", "BEGIN"])
def test_a_locked_save_does_not_duplicate_or_lose_a_held_item(trade, lock):
    trade.db.save_pokemon({**trade.db.get_pokemon("traded"), "held_item": "leftovers"})

    with closing(sqlite3.connect(trade.db.db_path)) as other:
        other.execute(lock)
        other.execute("SELECT * FROM captured_pokemon").fetchall()
        trade.window.password_button.click()

    assert trade.messages == [NOT_SAVED]
    assert_nothing_changed(trade)
    assert trade.db.get_pokemon("traded")["held_item"] == "leftovers"
    assert item_quantity_on_disk(trade.db, "leftovers") == 0

    trade.window.password_button.click()
    assert trade.messages == [NOT_SAVED, SAVED]
    assert item_quantity_on_disk(trade.db, "leftovers") == 1


@pytest.mark.parametrize(
    "step",
    ["INSERT ON items", "DELETE ON team", "DELETE ON pending_mobile_moves"],
)
def test_a_trade_that_fails_halfway_changes_nothing(trade, step):
    """A locked save stops the first write or the only commit, never the steps between."""
    db = trade.db
    db.save_pokemon({**db.get_pokemon("traded"), "held_item": "leftovers"})
    db.save_team([{"individual_id": "traded"}])
    with db._get_connection():
        db.queue_mobile_moves({"individual_id": "traded", "id": 25}, ["thunderbolt"])
    db._get_connection().execute(
        f"CREATE TEMP TRIGGER fail BEFORE {step} "
        "BEGIN SELECT RAISE(ABORT, 'disk full'); END"
    )
    trade.window.password_button.click()

    assert trade.messages == [NOT_SAVED]
    db.set_user_data("unrelated", True)  # must not carry a part of the trade along
    assert_nothing_changed(trade)
    assert db.get_pokemon("traded")["held_item"] == "leftovers"
    assert item_quantity_on_disk(db, "leftovers") == 0
    assert db.get_team() == [{"individual_id": "traded"}]
    assert len(db.get_pending_mobile_moves()) == 1

    db._get_connection().execute("DROP TRIGGER fail")
    trade.window.password_button.click()
    assert trade.messages == [NOT_SAVED, SAVED]
    assert item_quantity_on_disk(db, "leftovers") == 1
    assert db.get_team() == [] and not db.get_pending_mobile_moves()


def test_a_refused_trade_keeps_the_held_item_on_the_pokemon(trade):
    trade.db.save_main_pokemon(
        {**trade.db.get_pokemon("traded"), "held_item": "leftovers"}
    )
    trade.window.password_button.click()

    assert_nothing_changed(trade)
    assert trade.db.get_pokemon("traded")["held_item"] == "leftovers"
    assert item_quantity_on_disk(trade.db, "leftovers") == 0


# --- Team, pending mobile moves, Pokedex & Shiny Charm ---


def test_a_saved_trade_removes_the_traded_pokemon_from_team_and_pending_moves(trade):
    trade.db.save_team([{"individual_id": "traded"}, {"individual_id": "other"}])
    with trade.db._get_connection():
        trade.db.queue_mobile_moves(
            {"individual_id": "traded", "id": 25}, ["thunderbolt"]
        )
        trade.db.queue_mobile_moves({"individual_id": "other", "id": 7}, ["surf"])

    trade.window.password_button.click()

    assert trade.messages == [SAVED]
    assert trade.db.get_team() == [{"individual_id": "other"}]
    pending = [row["individual_id"] for row in trade.db.get_pending_mobile_moves()]
    assert pending == ["other"]


@pytest.mark.parametrize("lock", ["BEGIN IMMEDIATE", "BEGIN"])
def test_a_locked_save_keeps_team_and_pending_moves_intact(trade, lock):
    trade.db.save_team([{"individual_id": "traded"}])
    with trade.db._get_connection():
        trade.db.queue_mobile_moves(
            {"individual_id": "traded", "id": 25}, ["thunderbolt"]
        )

    with closing(sqlite3.connect(trade.db.db_path)) as other:
        other.execute(lock)
        other.execute("SELECT * FROM captured_pokemon").fetchall()
        trade.window.password_button.click()

    assert trade.messages == [NOT_SAVED]
    assert trade.db.get_team() == [{"individual_id": "traded"}]
    pending = [row["individual_id"] for row in trade.db.get_pending_mobile_moves()]
    assert pending == ["traded"]


def test_a_saved_trade_marks_the_received_species_as_caught(trade):
    assert 133 not in trade.db.get_caught_ids()
    trade.window.password_button.click()

    assert 133 in trade.db.get_caught_ids()
    assert 133 in trade.db.get_seen_ids()


def test_a_saved_trade_checks_for_shiny_charm(trade, monkeypatch):
    module = importlib.import_module("Ankimon.pyobj.pokemon_trade")
    checked = []
    monkeypatch.setattr(module, "maybe_grant_shiny_charm", checked.append)

    trade.window.password_button.click()

    assert checked == [trade.db]


# --- Other trade guards ---


def test_xp_share_on_another_pokemon_is_left_alone(trade):
    trade.config["trainer.xp_share"] = "other"
    trade.window.password_button.click()

    assert trade.messages == [SAVED]
    assert trade.config["trainer.xp_share"] == "other"


def test_declining_confirmation_changes_nothing(trade, monkeypatch):
    from PyQt6.QtWidgets import QMessageBox

    trade.db.save_pokemon({**trade.db.get_pokemon("traded"), "held_item": "leftovers"})
    monkeypatch.setattr(QMessageBox, "exec", lambda self: QMessageBox.StandardButton.No)
    trade.window.password_button.click()

    assert trade.messages == []
    assert_nothing_changed(trade)
    assert item_quantity_on_disk(trade.db, "leftovers") == 0
    assert trade.window.trade_window.isVisible()


def test_a_tradable_gift_can_be_traded_and_loses_its_gift_mark(trade):
    gift = {"gift_id": "one", "gift_from": "Oura"}
    trade.db.save_pokemon({**trade.db.get_pokemon("traded"), **gift})
    save_claim(trade.db, gift_tradable=True)
    trade.window.password_button.click()

    assert trade.messages == [SAVED]
    (eevee,) = trade.db.get_all_pokemon()
    assert "gift_id" not in eevee and "gift_from" not in eevee


def test_mobile_sync_busy_leaves_the_trade_unsaved(trade, monkeypatch):
    from contextlib import contextmanager

    module = importlib.import_module("Ankimon.pyobj.pokemon_trade")

    @contextmanager
    def busy_guard():
        raise module.MobileSyncBusy("Mobile sync is running.")
        yield

    monkeypatch.setattr(module, "mobile_sync_guard", busy_guard)
    trade.window.password_button.click()

    assert trade.messages == ["Mobile sync is running."]
    assert_nothing_changed(trade)
    assert trade.window.trade_window.isVisible()


@pytest.mark.parametrize(
    ("bad_password", "expected"),
    [
        ("", "Please enter the password part from the other user."),
        ("short", "Incorrect password format."),
        ("0" * 32 + "99", "Trade incompatible due to Ankimon trade versions."),
        ("0" * 32 + "02", "Incorrect password part."),
    ],
)
def test_bad_passwords_do_not_trade(trade, bad_password, expected):
    trade.window.other_password_input.setText(bad_password)
    trade.window.password_button.click()

    assert len(trade.messages) == 1 and trade.messages[0].startswith(expected)
    assert_nothing_changed(trade)
    assert trade.window.trade_window.isVisible()


def test_same_species_trade_code_is_refused(trade):
    trade.window.trade_code_input.setText(trade.window.trade_code_display.text())
    trade.window.generate_and_show_passwords(trade.window.trade_window)

    assert trade.messages == [
        "You cannot trade with a Pokémon of the same species (ID) as the one you're trading away!"
    ]
    assert_nothing_changed(trade)


# ---------------- A gift that waits for a trainer level (#1435) ----------------
MY_CODE = "-200,25,20,0,0,0,0,0,0,0,0,31,31,31,31,31,31,12,33"
LOCKED_CODE = MY_CODE.replace("-200,", "-201,50,")


@pytest.fixture
def players(open_window):
    """Two players: the first has a locked Pikachu, and the second an Eevee."""
    db = open_window().db
    db.save_pokemon({**db.get_pokemon("traded"), "unlock_level": 50})
    db.save_pokemon({"individual_id": "eevee", "id": 133, "name": "Eevee", "level": 30})
    attacks = ["tackle", "tailwhip", "growl", "swift"]
    eevee = {"name": "Eevee", "id": 133, "level": 30, "individual_id": "eevee"}
    return open_window(), open_window(**eevee, attacks=attacks)


def finish(player, password):
    player.window.other_password_input.setText(password)
    player.window.password_button.click()
    return player.messages.pop()


def test_the_trade_window_opens_alone(open_window, qapp):
    """The checkbox of Legacy Mode was shown before it was in the window."""
    from PyQt6.QtCore import QEvent, QObject
    from PyQt6.QtWidgets import QWidget

    class Watch(QObject):
        shown = []

        def eventFilter(self, thing, event):
            if event.type() == QEvent.Type.Show and isinstance(thing, QWidget):
                if thing.isWindow():
                    self.shown.append(thing.windowTitle())
            return False

    watch = Watch()
    qapp.installEventFilter(watch)
    try:
        open_window()
    finally:
        qapp.removeEventFilter(watch)
    assert watch.shown == ["Trade Pokémon: Pikachu"]


def test_a_trade_without_a_lock_has_the_codes_and_passwords_it_always_had(open_window):
    """Both of 2.9.0 and older, so that it can still trade with this version."""
    trade = open_window()
    assert trade.code() == MY_CODE and not trade.window.legacy_checkbox.isHidden()
    assert trade.enter(THEIR_CODE) == "fb2ebf0cdc12891b7186457a16b2497102"
    assert trade.window._their_password_part == "41da68396557ac3036cb6a24346382e502"


@pytest.mark.parametrize("trainer_level", [3, 80])
def test_the_lock_goes_to_the_new_owner(players, trainer_level):
    """The window says what the Pokémon needs, which is true for both players."""
    from PyQt6.QtWidgets import QLabel

    mine, theirs = players
    mine.db.set_config_value("trainer.level", trainer_level)
    assert mine.code() == LOCKED_CODE and mine.window.legacy_checkbox.isHidden()
    for_them, for_me = mine.enter(theirs.code()), theirs.enter(mine.code())
    assert for_them[-2:] == for_me[-2:] == "03"
    needs = "Pikachu\nIts owner needs trainer\nlevel 50 to use it."
    assert theirs.window.other_pokemon_name_label.text() == needs
    own = mine.window.trade_window.findChildren(QLabel)
    assert needs in [label.text() for label in own]
    assert mine.window.other_pokemon_name_label.text() == "Eevee"

    assert finish(theirs, for_them) == "Successfully traded for Pikachu!"
    question = "Are you sure you want to trade your Eevee for Pikachu?"
    needs = f"To use Pikachu, you need trainer level 50. You are at {trainer_level}."
    assert theirs.questions == [f"{question}\n\n{needs}"]
    (pikachu,) = [mon for mon in theirs.db.get_all_pokemon() if mon["name"] == "Pikachu" and mon["individual_id"] != "traded"]
    assert pikachu["unlock_level"] == 50 and "gift_id" not in pikachu
    assert finish(mine, for_me) == "Successfully traded for Eevee!"
    assert not any(mon.get("unlock_level") for mon in mine.db.get_all_pokemon() if mon["name"] == "Eevee")
    # It can go on to a third player.
    assert "unlock_level" in theirs.db.get_pokemon(pikachu["individual_id"])


@pytest.mark.parametrize("edited", [MY_CODE, LOCKED_CODE.replace("50", "1", 1)])
def test_a_lock_that_is_cut_out_of_the_code_stops_the_trade(players, edited):
    mine, theirs = players
    for_them = mine.enter(theirs.code())
    theirs.enter(edited)
    for password in (for_them, for_them[:-2] + theirs.window.trade_version):
        assert finish(theirs, password).startswith(("Trade incompatible", "Incorrect password"))
    assert sorted(names_on_disk(mine.db)) == ["Eevee", "Pikachu"]


def test_an_older_ankimon_is_told_to_update(players):
    """It takes the code of a locked one for one from before the versions."""
    mine, theirs = players
    for_them = mine.enter(theirs.code())
    codes = sorted([mine.code(), theirs.code()])
    digest = hashlib.sha256("|".join(codes).encode()).hexdigest()
    for half in (digest[:32], digest[32:]):
        assert "get the latest version" in finish(mine, f"{half}02")
        assert half != for_them[:-2]  # And it can't fit there, either.
    assert sorted(names_on_disk(mine.db)) == ["Eevee", "Pikachu"]


def test_legacy_mode_of_the_other_player_does_not_matter(players):
    mine, theirs = players
    theirs.window.legacy_checkbox.setChecked(True)
    for_them, for_me = mine.enter(theirs.code()), theirs.enter(mine.code())
    assert finish(theirs, for_them) == "Successfully traded for Pikachu!"
    assert finish(mine, for_me) == "Successfully traded for Eevee!"


@pytest.mark.parametrize("level", ["0", "1000", "-5", "x", ""])
def test_a_code_with_a_lock_that_cannot_be_is_refused(open_window, level):
    trade = open_window(id=133, name="Eevee")
    assert trade.enter(f"-201,{level},{MY_CODE[5:]}") is None
    assert trade.messages == ["Invalid trade code format. Please check the code."]


# ---------------- What Bottle Caps trained (#1583) ----------------
ATTACK_AND_SPEED = 0b100010
TRAINED_CODE = MY_CODE.replace("-200,", f"-202,{ATTACK_AND_SPEED},0,").replace("31,31,31,31,31,31", "9,8,7,6,5,4")


@pytest.fixture
def trained_players(open_window):
    """Two players: the first has a trained Pikachu, and the second an Eevee."""
    db = open_window().db
    spread = dict(zip(("hp", "atk", "def", "spa", "spd", "spe"), (9, 8, 7, 6, 5, 4)))

    def players(eevee=None, **pikachu):
        record = {**db.get_pokemon("traded"), "iv": spread, "hyper_trained": ["atk", "spe"]}
        db.save_pokemon({**record, **pikachu})
        other = {"individual_id": "eevee", "id": 133, "name": "Eevee", "level": 30}
        db.save_pokemon({**other, **(eevee or {})})
        attacks = ["tackle", "tailwhip", "growl", "swift"]
        return open_window(iv=spread), open_window(**other, attacks=attacks)

    return players


def received(player, name):
    """The newest Pokémon of this name in the save, which both players share here."""
    old = {"traded", "eevee"}
    (mon,) = [m for m in player.db.get_all_pokemon() if m["name"] == name and m["individual_id"] not in old]
    return mon


def test_what_bottle_caps_trained_goes_to_the_new_owner(trained_players):
    from Ankimon.business import calculate_cp_from_dict
    from Ankimon.functions.ivs import training_number

    mine, theirs = trained_players()
    assert mine.code() == TRAINED_CODE and mine.window.legacy_checkbox.isHidden()
    assert theirs.code().startswith("-200,133,")
    for_them, for_me = mine.enter(theirs.code()), theirs.enter(mine.code())
    assert for_them[-2:] == for_me[-2:] == "04"
    assert finish(theirs, for_them) == "Successfully traded for Pikachu!"
    question = "Are you sure you want to trade your Eevee for Pikachu?"
    assert theirs.questions == [f"{question}\n\nPikachu keeps the 2 stats that Bottle Caps trained."]
    pikachu = received(theirs, "Pikachu")
    assert pikachu["hyper_trained"] == ["atk", "spe"]
    # With the IVs that it was caught with, as for its first owner
    assert list(pikachu["iv"].values()) == [9, 8, 7, 6, 5, 4]
    caught_so = {**pikachu, "iv": {**pikachu["iv"], "atk": 31, "spe": 31}}
    del caught_so["hyper_trained"]
    assert calculate_cp_from_dict(pikachu) == calculate_cp_from_dict(caught_so)
    assert finish(mine, for_me) == "Successfully traded for Eevee!"
    assert "hyper_trained" not in received(mine, "Eevee")
    # It can go on to a third player.
    assert training_number(pikachu) == ATTACK_AND_SPEED


def test_trained_hp_arrives_full(trained_players):
    from Ankimon.functions.battle_functions import calculate_hp

    mine, theirs = trained_players(hyper_trained=["hp"])
    theirs.enter(mine.code())
    assert finish(theirs, mine.enter(theirs.code())) == "Successfully traded for Pikachu!"
    pikachu = received(theirs, "Pikachu")
    full = calculate_hp(pikachu["stats"]["hp"], 20, pikachu["ev"], {"hp": 31})
    assert pikachu["current_hp"] == full > calculate_hp(pikachu["stats"]["hp"], 20, pikachu["ev"], pikachu["iv"])


def test_both_can_be_trained_and_one_can_be_locked(trained_players):
    mine, theirs = trained_players(
        unlock_level=50, eevee={"hyper_trained": ["hp", "atk", "def", "spa", "spd", "spe"]}
    )
    assert mine.code().startswith(f"-202,{ATTACK_AND_SPEED},50,25,")
    assert theirs.code().startswith("-202,63,0,133,")
    for_them, for_me = mine.enter(theirs.code()), theirs.enter(mine.code())
    assert theirs.window.other_pokemon_name_label.text().endswith("level 50 to use it.")
    assert finish(theirs, for_them) == "Successfully traded for Pikachu!"
    pikachu = received(theirs, "Pikachu")
    assert (pikachu["unlock_level"], pikachu["hyper_trained"]) == (50, ["atk", "spe"])
    assert finish(mine, for_me) == "Successfully traded for Eevee!"
    assert len(received(mine, "Eevee")["hyper_trained"]) == 6


@pytest.mark.parametrize(
    "edited",
    [
        TRAINED_CODE.replace(f"-202,{ATTACK_AND_SPEED},0,", "-200,"),  # Cut out
        TRAINED_CODE.replace(f"-202,{ATTACK_AND_SPEED},", "-202,63,"),  # More
        TRAINED_CODE.replace(",0,25,", ",7,25,", 1),  # A lock that isn't there
    ],
)
def test_training_that_is_changed_in_the_code_stops_the_trade(trained_players, edited):
    mine, theirs = trained_players()
    for_them = mine.enter(theirs.code())
    theirs.enter(edited)
    for password in (for_them, for_them[:-2] + theirs.window.trade_version):
        assert finish(theirs, password).startswith(("Trade incompatible", "Incorrect password"))
    assert sorted(names_on_disk(mine.db)) == ["Eevee", "Pikachu"]


def test_a_version_without_bottle_caps_is_told_to_update(trained_players):
    """2.9.2 and older take the code for one from before the versions, or refuse it."""
    mine, theirs = trained_players()
    for_them = mine.enter(theirs.code())
    codes = sorted([mine.code(), theirs.code()])
    digest = hashlib.sha256("|".join(codes).encode()).hexdigest()
    for half in (digest[:32], digest[32:]):
        for version in ("02", "03"):
            assert "get the latest version" in finish(mine, half + version)
        assert half != for_them[:-2]
    assert sorted(names_on_disk(mine.db)) == ["Eevee", "Pikachu"]


@pytest.mark.parametrize("start", ["0,0", "64,0", "-1,0", "x,0", ",0", "34,1000", "34,-1", "34,x", "34,"])
def test_a_code_with_training_that_cannot_be_is_refused(open_window, start):
    trade = open_window(id=133, name="Eevee")
    assert trade.enter(f"-202,{start},{MY_CODE[5:]}") is None
    assert trade.messages == ["Invalid trade code format. Please check the code."]


@pytest.mark.parametrize("end", [",", " , ", ",,"])
@pytest.mark.parametrize("training", [["atk"], []])
def test_a_comma_at_the_end_of_a_code_does_not_stop_one_side(trained_players, end, training):
    """The password fitted, so the partner could finish and this player could not."""
    mine, theirs = trained_players(hyper_trained=training)
    for_them, for_me = mine.enter(theirs.code()), theirs.enter(mine.code() + end)
    assert finish(mine, for_me) == "Successfully traded for Eevee!"
    assert finish(theirs, for_them) == "Successfully traded for Pikachu!"
    assert received(theirs, "Pikachu").get("hyper_trained", []) == training


def test_training_after_the_code_was_sent_says_that_it_changed(trained_players, open_window):
    """Both are up to date then, so asking for an update alone would lead nowhere."""
    mine, theirs = trained_players(hyper_trained=[])
    for_me = theirs.enter(mine.code())
    mine.db.save_pokemon({**mine.db.get_pokemon("traded"), "hyper_trained": ["atk"]})
    later = open_window(iv=mine.window.iv)
    later.enter(theirs.code())
    assert "changed after its code was sent" in finish(later, for_me)
