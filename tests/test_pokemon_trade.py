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


@pytest.mark.parametrize(
    "name", ["Oura", "Oura & co", "<b>Oura</b> & co", "&lt;3 Oura"]
)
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


def _make_code(
    *,
    legacy=False,
    species_id=133,
    level=30,
    gender=0,
    shiny=0,
    evs=(0, 0, 0, 0, 0, 0),
    ivs=(31, 31, 31, 31, 31, 31),
    nature=12,
    moves=(33, 39, 45, 98),
):
    fields = [species_id, level, gender, shiny, *evs, *ivs]
    if not legacy:
        fields = [-200, *fields, nature]
    return [*fields, *moves]


@pytest.mark.parametrize("legacy", [False, True])
def test_validate_trade_numbers_accepts_normal_limits(trade, legacy):
    module = importlib.import_module("Ankimon.pyobj.pokemon_trade")
    valid = _make_code(
        legacy=legacy,
        level=100,
        gender=2,
        shiny=1,
        evs=(252, 252, 6, 0, 0, 0),
        ivs=(0, 15, 31, 31, 31, 31),
        nature=24,
        moves=(33, 39, 45, 98),
    )
    assert module.validate_trade_numbers(valid, remove_level_cap=False) is None
    over_cap = _make_code(legacy=legacy, level=150)
    assert module.validate_trade_numbers(over_cap, remove_level_cap=False)
    assert module.validate_trade_numbers(over_cap, remove_level_cap=True) is None


@pytest.mark.parametrize(
    ("overrides", "expected"),
    [
        ({"species_id": 0}, "species ID"),
        ({"species_id": -5}, "species ID"),
        ({"level": 0}, "level"),
        ({"level": -5}, "level"),
        ({"level": 250}, "level"),
        ({"gender": 3}, "gender"),
        ({"gender": -1}, "gender"),
        ({"shiny": 2}, "shiny"),
        ({"evs": (999, 0, 0, 0, 0, 0)}, "EV"),
        ({"evs": (256, 0, 0, 0, 0, 0)}, "EV"),
        ({"evs": (-1, 0, 0, 0, 0, 0)}, "EV"),
        ({"ivs": (999, 31, 31, 31, 31, 31)}, "IV"),
        ({"ivs": (33, 31, 31, 31, 31, 31)}, "IV"),
        ({"ivs": (-1, 31, 31, 31, 31, 31)}, "IV"),
        ({"nature": 25}, "nature"),
        ({"nature": -1}, "nature"),
        ({"moves": (33, 39, 45, 98, 53)}, "4 moves"),
    ],
)
def test_validate_trade_numbers_rejects_out_of_range_and_absurd_values(
    trade, overrides, expected
):
    module = importlib.import_module("Ankimon.pyobj.pokemon_trade")
    numbers = _make_code(**overrides)
    error = module.validate_trade_numbers(numbers, remove_level_cap=False)
    assert error is not None
    assert error.startswith("Invalid trade code:")
    assert expected in error


@pytest.mark.parametrize("legacy", [False, True])
def test_legacy_iv_32_and_over_cap_evs_are_accepted_and_clamped_on_trade(trade, legacy):
    module = importlib.import_module("Ankimon.pyobj.pokemon_trade")
    numbers = _make_code(
        legacy=legacy,
        evs=(255, 255, 10, 0, 0, 0),
        ivs=(32, 31, 32, 0, 15, 32),
    )
    code = ",".join(map(str, numbers))
    assert module.validate_trade_numbers(numbers) is None
    # parse_to_canonical keeps legacy numbers so hashes stay compatible with older clients.
    canonical = module.parse_to_canonical(code)
    assert canonical is not None
    canonical_parts = [int(part) for part in canonical.split(",")]
    assert canonical_parts[4:10] == [255, 255, 10, 0, 0, 0]
    assert canonical_parts[10:16] == [32, 31, 32, 0, 15, 32]

    trade.window.trade_code_input.setText(code)
    trade.window.generate_and_show_passwords(trade.window.trade_window)
    trade.window.other_password_input.setText(trade.window._their_password_part)
    trade.window.password_button.click()

    assert trade.messages == [SAVED]
    (eevee,) = trade.db.get_all_pokemon()
    assert eevee["iv"] == {
        "hp": 31,
        "atk": 31,
        "def": 31,
        "spa": 0,
        "spd": 15,
        "spe": 31,
    }
    assert eevee["ev"] == {
        "hp": 252,
        "atk": 252,
        "def": 6,
        "spa": 0,
        "spd": 0,
        "spe": 0,
    }
    assert sum(eevee["ev"].values()) == 510


def test_ev_sum_511_is_accepted_and_clamped_to_510(trade):
    numbers = _make_code(evs=(252, 252, 4, 1, 1, 1), ivs=(31, 31, 31, 31, 31, 31))
    trade.window.trade_code_input.setText(",".join(map(str, numbers)))
    trade.window.generate_and_show_passwords(trade.window.trade_window)
    trade.window.other_password_input.setText(trade.window._their_password_part)
    trade.window.password_button.click()

    assert trade.messages == [SAVED]
    (eevee,) = trade.db.get_all_pokemon()
    assert eevee["ev"] == {
        "hp": 252,
        "atk": 252,
        "def": 4,
        "spa": 1,
        "spd": 1,
        "spe": 0,
    }


def test_own_pokemon_error_is_distinct_from_partner_trade_code_error(trade):
    module = importlib.import_module("Ankimon.pyobj.pokemon_trade")
    bad_numbers = _make_code(evs=(999, 0, 0, 0, 0, 0))
    own_error = module.validate_trade_numbers(bad_numbers, is_own_pokemon=True)
    partner_error = module.validate_trade_numbers(bad_numbers, is_own_pokemon=False)
    assert own_error.startswith("Cannot trade your Pokémon:")
    assert "Invalid trade code" not in own_error
    assert partner_error.startswith("Invalid trade code:")

    # Drive the real window: invalid own code vs invalid partner code.
    bad_code = ",".join(map(str, bad_numbers))
    trade.window.trade_code_display.setText(bad_code)
    trade.window.trade_code_input.setText(THEIR_CODE)
    trade.window.generate_and_show_passwords(trade.window.trade_window)
    assert trade.messages[-1].startswith("Cannot trade your Pokémon:")
    assert "Invalid trade code" not in trade.messages[-1]

    trade.window.trade_code_display.setText("not-a-code")
    trade.window.generate_and_show_passwords(trade.window.trade_window)
    assert trade.messages[-1].startswith("Your Pokémon's data")
    assert "Invalid trade code" not in trade.messages[-1]

    good_own_code = ",".join(map(str, _make_code(species_id=25)))
    trade.window.trade_code_display.setText(good_own_code)
    trade.window.trade_code_input.setText(bad_code)
    trade.window.generate_and_show_passwords(trade.window.trade_window)
    assert trade.messages[-1].startswith("Invalid trade code:")


def test_own_legacy_pokemon_with_iv_32_can_generate_password(trade):
    own_legacy = ",".join(
        map(str, _make_code(species_id=25, ivs=(32, 31, 31, 31, 31, 31)))
    )
    trade.window.trade_code_display.setText(own_legacy)
    trade.window.trade_code_input.setText(THEIR_CODE)
    trade.window.generate_and_show_passwords(trade.window.trade_window)
    assert trade.messages == []
    assert hasattr(trade.window, "password_button")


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
