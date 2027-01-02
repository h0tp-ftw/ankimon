"""The trade view of the Pokémon PC and the swap, on a real database and without Qt.

The rules, the codes and the Pokémon that arrives: test_trading.py.
"""

import sqlite3
from contextlib import closing
from types import SimpleNamespace

import pytest

from Ankimon.ankimon_pc_web.pc_data import GONE, NOT_SAVED, Refused, unfinished_trades
from Ankimon.ankimon_pc_web.trade_data import TradeDesk
from Ankimon.events import events
from Ankimon.functions import drawing_utils, item_wishlist
from Ankimon.functions.mobile_sync import _mobile_sync_lock
from Ankimon.functions.pokedex_functions import _load_pokedex_cache
from Ankimon.functions.trading import passwords, read_code
from Ankimon.pyobj.database_manager import AnkimonDB
from Ankimon.services import services

from test_pc_data import PC, SIX, pc, saved, settings  # noqa: F401

PIKACHU = "-200,25,20,0,0,0,0,0,0,0,0,31,31,31,31,31,31,12,33"
EEVEE = "-200,133,30,0,0,0,0,0,0,0,0,31,31,31,31,31,31,12,33,39,45,98"
SQUIRTLE = "-200,7,30,0,0,0,0,0,0,0,0,31,31,31,31,31,31,12,33"
TRAINED_MEW = "-202,34,0,151,30,2,0,0,0,0,0,0,0,9,8,7,6,5,4,12,33"
LOCKED_MEW = "-201,50,151,30,2,0,0,0,0,0,0,0,31,31,31,31,31,31,12,33"
OLD_PIKACHU = "25,20,0,0,0,0,0,0,0,0,31,31,31,31,31,31,33"
OLD_EEVEE = "133,30,0,0,0,0,0,0,0,0,31,31,31,31,31,31,33,39,45,98"
WRONG = "a" * 32


@pytest.fixture
def desk(pc):  # noqa: F811
    """The trade view of a player with a Pikachu to give away. Snorlax is active."""
    pc.add("snorlax", main=True)
    pc.add("pikachu", iv=dict.fromkeys(SIX, 31), nature="serious")
    services.db._get_connection().execute("PRAGMA busy_timeout = 25").close()
    return TradeDesk(pc)


@pytest.fixture
def restart(monkeypatch):
    """Closes Anki and starts it again. Returns the new trade view."""
    opened = []

    def start():
        services.db.close()
        opened.append(AnkimonDB(db_path=services.db.db_path))
        monkeypatch.setattr(services, "db", opened[-1])
        return TradeDesk(PC())

    yield start
    for db in opened:
        db.close()


def shown(answer):
    assert answer["ok"], answer
    return answer


def why(answer):
    assert answer["ok"] is False
    return answer["message"]


def password_for(view, code):
    """What the Ankimon of the partner shows them for the two codes."""
    return passwords(read_code(code, high_levels=True), read_code(view["code"]))[0]


def agree(desk, code=EEVEE, key="pikachu"):
    """Everything up to the question. Returns what the page shows then."""
    shown(desk.open(key))
    view = shown(desk.paste(key, code))
    assert desk.text(key, "password") == view["password"]
    return shown(desk.paste(key, password_for(view, code)))


def swap(desk, code=EEVEE, key="pikachu"):
    """A whole trade. Returns the answer and the new Pokémon."""
    answer = shown(desk.swap(key, agree(desk, code, key)["offer"]))
    return answer, saved(answer["new"])


def on_disk():
    """The whole save as another program sees it, so without what is still pending."""
    with closing(sqlite3.connect(services.db.db_path)) as other:
        tables = other.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        return {
            name: other.execute(f"SELECT * FROM {name}").fetchall()
            for (name,) in tables.fetchall()
        }


def team():
    return [key for _slot, key in sorted(on_disk()["team"])]


def add_claim(gift_id, **claim):
    claim = {"individual_id": f"gift-claim:{gift_id}", **claim}
    services.db.execute(
        "INSERT INTO pokemon_history (individual_id, data) VALUES (?, ?)",
        (claim["individual_id"], services.db._obfuscate(claim)),
    )
    services.db._get_connection().commit()


# ---------------- A trade ----------------
def test_a_trade_step_by_step(pc, desk):  # noqa: F811
    view = shown(desk.open("pikachu"))
    assert view["code"] == desk.text("pikachu", "code") == PIKACHU
    assert (view["theirs"], view["password"], view["offer"]) == (None, "", "")
    assert (view["old"], view["grown"], view["held"]) == (False, False, None)

    view = shown(desk.paste("pikachu", f"Here: `{EEVEE}`"))
    assert (view["their_code"], view["their_password"]) == (EEVEE, "")
    assert view["mine"]["name"] == "Pikachu" and view["mine"]["level"] == 20
    theirs = view["theirs"]
    assert (theirs["name"], theirs["level"], theirs["shiny"]) == ("Eevee", 30, False)
    assert view["password"] == desk.text("pikachu", "password")
    assert view["password"] == "fb2ebf0cdc12891b7186457a16b2497102"

    view = shown(desk.paste("pikachu", "It is\n41da68396557ac3036cb6a24346382e502"))
    assert view["their_password"] == "41da68396557ac3036cb6a24346382e502"
    answer = desk.swap("pikachu", view["offer"])
    assert answer == {
        "ok": True,
        "new": answer["new"],
        "turn": 0,
        "message": "Eevee is yours now.",
        "returned": "",
    }
    eevee = saved(answer["new"])
    assert (eevee["name"], eevee["level"], eevee["id"]) == ("eevee", 30, 133)
    assert set(eevee["iv"].values()) == {31}
    assert eevee["attacks"] == ["tackle", "tailwhip", "growl", "quickattack"]
    assert saved("pikachu") is None and set(pc.ids()) == {"snorlax", answer["new"]}
    assert 133 in services.db.get_caught_ids()
    assert why(desk.open("pikachu")) == GONE


def test_the_code_and_the_password_can_be_in_one_message(desk):
    view = shown(desk.open("pikachu"))
    password = password_for(view, EEVEE)
    view = shown(desk.paste("pikachu", f"Code: {EEVEE}\nPassword: {password}"))
    assert (view["their_code"], view["their_password"]) == (EEVEE, password)
    # The partner can't finish without the own one, and it is gone after the trade.
    assert view["password_sent"] is False
    assert why(desk.swap("pikachu", view["offer"])).startswith("Send your password")
    assert saved("pikachu")
    desk.text("pikachu", "password")
    view = shown(desk.open("pikachu"))
    assert view["password_sent"] is True
    assert shown(desk.swap("pikachu", view["offer"]))


def test_a_form_is_another_pokemon_than_its_species(desk):
    gmax = EEVEE.replace("133", "10199")
    _, pokemon = swap(desk, gmax)
    assert pokemon["name"] == "pikachugmax" and pokemon["tier"] == "Gmax"


@pytest.mark.parametrize("trainer_level", [3, 80])
def test_the_lock_goes_to_the_new_owner(pc, desk, trainer_level):  # noqa: F811
    """Both players see it, also if one of them could use the Pokémon already."""
    services.db.set_config_value("trainer.level", trainer_level)
    services.db.save_pokemon({**saved("pikachu"), "unlock_level": 50})
    pc.add("eevee")
    partner = TradeDesk(pc)
    my_code = shown(desk.open("pikachu"))["code"]
    their_code = shown(partner.open("eevee"))["code"]
    assert my_code == PIKACHU.replace("-200,", "-201,50,")
    mine = shown(desk.paste("pikachu", their_code))
    theirs = shown(partner.paste("eevee", my_code))
    assert mine["password"][-2:] == theirs["password"][-2:] == "03"
    assert (mine["mine"]["lock"], mine["theirs"]["lock"]) == (50, 0)
    assert (theirs["mine"]["lock"], theirs["theirs"]["lock"]) == (0, 50)
    assert mine["trainer"] == theirs["trainer"] == trainer_level

    shown(desk.paste("pikachu", theirs["password"]))
    shown(partner.paste("eevee", mine["password"]))
    desk.text("pikachu", "password")
    eevee = saved(shown(desk.swap("pikachu", mine["offer"]))["new"])
    partner.text("eevee", "password")
    pikachu = saved(shown(partner.swap("eevee", theirs["offer"]))["new"])
    assert (eevee["name"], pikachu["name"]) == ("eevee", "pikachu")
    assert "unlock_level" not in eevee and pikachu["unlock_level"] == 50
    assert "gift_id" not in pikachu
    # It can go on to a third player.
    again = shown(desk.open(pikachu["individual_id"]))["code"]
    assert again.startswith("-201,50,25,")


@pytest.mark.parametrize("edited", ["-200,151", "-201,1,151"])
def test_a_lock_that_is_cut_out_of_the_code_stops_the_trade(desk, edited):
    view = shown(desk.open("pikachu"))
    for_me = password_for(view, LOCKED_MEW)
    shown(desk.paste("pikachu", LOCKED_MEW.replace("-201,50,151", edited)))
    before = on_disk()
    assert why(desk.paste("pikachu", for_me)).startswith("This password doesn't fit.")
    assert why(desk.paste("pikachu", for_me[:-2] + "02"))
    assert on_disk() == before


# ---------------- What Bottle Caps trained (#1583) ----------------
@pytest.mark.parametrize("lock", [0, 50])
def test_training_goes_to_the_new_owner(pc, desk, lock):  # noqa: F811
    ivs = dict(zip(SIX, (9, 8, 7, 6, 5, 4)))
    trained = {"iv": ivs, "hyper_trained": ["atk", "spe"]}
    services.db.save_pokemon({**saved("pikachu"), **trained, **({"unlock_level": lock} if lock else {})})
    pc.add("eevee", hyper_trained=list(SIX))
    partner = TradeDesk(pc)
    my_code = shown(desk.open("pikachu"))["code"]
    their_code = shown(partner.open("eevee"))["code"]
    assert my_code.startswith(f"-202,34,{lock},25,") and their_code.startswith("-202,63,0,133,")
    mine = shown(desk.paste("pikachu", their_code))
    theirs = shown(partner.paste("eevee", my_code))
    assert mine["password"][-2:] == theirs["password"][-2:] == "04"
    # Each sees what the other one gives them.
    assert (mine["theirs"]["trained"], theirs["theirs"]["trained"]) == (6, 2)
    assert theirs["theirs"]["cp"] == mine["mine"]["cp"] and theirs["theirs"]["lock"] == lock

    shown(desk.paste("pikachu", theirs["password"]))
    shown(partner.paste("eevee", mine["password"]))
    desk.text("pikachu", "password")
    eevee = saved(shown(desk.swap("pikachu", mine["offer"]))["new"])
    partner.text("eevee", "password")
    pikachu = saved(shown(partner.swap("eevee", theirs["offer"]))["new"])
    assert (pikachu["hyper_trained"], pikachu["iv"]) == (["atk", "spe"], ivs)
    assert eevee["hyper_trained"] == list(SIX) and "unlock_level" not in eevee
    assert pikachu.get("unlock_level", 0) == lock
    # An older Ankimon can drop it from the record, and the next start gives it back.
    del pikachu["hyper_trained"]
    connection = services.db._get_connection()
    connection.execute(
        "UPDATE captured_pokemon SET data = ? WHERE individual_id = ?",
        (services.db._obfuscate(pikachu), pikachu["individual_id"]),
    )
    connection.commit()
    services.db._restore_training()
    assert saved(pikachu["individual_id"])["hyper_trained"] == ["atk", "spe"]


@pytest.mark.parametrize(
    "edited",
    [
        TRAINED_MEW.replace("-202,34,0,", "-200,"),  # Cut out
        TRAINED_MEW.replace("-202,34,", "-202,63,"),  # More
        TRAINED_MEW.replace("-202,34,0,", "-202,34,7,"),  # A lock that isn't there
    ],
)
def test_training_that_is_changed_in_the_code_stops_the_trade(desk, edited):
    for_me = password_for(shown(desk.open("pikachu")), TRAINED_MEW)
    view = shown(desk.paste("pikachu", edited))
    before = on_disk()
    assert why(desk.paste("pikachu", for_me)).startswith("This password doesn't fit.")
    assert why(desk.paste("pikachu", for_me[:-2] + view["password"][-2:]))
    assert on_disk() == before


@pytest.mark.parametrize("version", ["02", "03"])
def test_a_partner_before_bottle_caps_is_told_to_update(desk, version):
    """2.9.2 and older take the code for one from before the versions, or refuse it."""
    services.db.save_pokemon({**saved("pikachu"), "hyper_trained": ["atk"]})
    shown(desk.open("pikachu"))
    shown(desk.paste("pikachu", EEVEE))
    answer = desk.paste("pikachu", WRONG + version)
    assert why(answer) == "Your partner needs a newer Ankimon for this trade."


def test_a_partner_who_trained_theirs_since_is_not_told_to_update(desk):
    """Their Ankimon knows training, or their code would have none."""
    before = password_for(shown(desk.open("pikachu")), TRAINED_MEW.replace("-202,34,0,", "-200,"))
    assert before.endswith("02")
    shown(desk.paste("pikachu", TRAINED_MEW))
    assert why(desk.paste("pikachu", before)).startswith("This password doesn't fit.")


@pytest.mark.parametrize("theirs, code", [(EEVEE, PIKACHU), (OLD_EEVEE, OLD_PIKACHU)])
def test_training_after_the_code_was_copied_stays_out_of_the_trade(desk, restart, theirs, code):
    """The partner has the code from before, so the trade goes on, and the page says so."""
    services.db.save_pokemon({**saved("pikachu"), "iv": dict.fromkeys(SIX, 9)})
    code = code.replace(",31", ",9")
    shown(desk.open("pikachu"))
    view = shown(desk.paste("pikachu", theirs))
    assert (desk.text("pikachu", "code"), view["grown"]) == (code, False)
    services.db.save_pokemon({**saved("pikachu"), "hyper_trained": list(SIX)})
    desk = restart()
    now = shown(desk.open("pikachu"))
    assert (now["code"], now["grown"], now["mine"]["trained"]) == (code, True, 0)
    assert now["mine"]["cp"] == view["mine"]["cp"], "The partner gets it without training."
    now = shown(desk.paste("pikachu", password_for(now, theirs)))
    desk.text("pikachu", "password")
    # The question is about the Pokémon as it is now, so a yes to the one before is none.
    assert why(desk.swap("pikachu", view["offer"])).startswith("The trade has changed.")
    assert saved(shown(desk.swap("pikachu", now["offer"]))["new"])["name"] == "eevee"


# ---------------- A partner with Ankimon 2.03 or older ----------------
def test_an_old_partner_needs_another_code(desk):
    """They can't read the normal one: this player's Pokémon would be lost."""
    assert shown(desk.open("pikachu"))["code"] == desk.text("pikachu", "code") == PIKACHU
    view = shown(desk.paste("pikachu", OLD_EEVEE))
    assert view["old"] is True
    assert view["code"] == desk.text("pikachu", "code") == OLD_PIKACHU
    assert view["password"] == "e170cd89d9c1b5ad84ff0f4c8472d46402"
    # Another partner gets the normal one again.
    view = shown(desk.paste("pikachu", EEVEE))
    assert view["old"] is False and view["code"] == PIKACHU

    _, eevee = swap(desk, OLD_EEVEE)
    assert eevee["name"] == "eevee" and eevee["nature"] == "serious"


@pytest.mark.parametrize(
    "fields, what, way",
    [
        ({"unlock_level": 50}, "a locked Pokémon", ", or to turn off Legacy Mode"),
        ({"hyper_trained": ["atk"]}, "a Pokémon with Bottle Cap training", ""),
        ({"id": 10199, "name": "pikachugmax"}, "Gigantamax Pikachu", ", or to turn off Legacy Mode"),
        ({"id": 10199, "name": "pikachugmax", "nickname": "Buzz"}, "Buzz", ", or to turn off Legacy Mode"),
    ],
)
def test_an_old_partner_can_not_get_every_pokemon(desk, fields, what, way):
    services.db.save_pokemon({**saved("pikachu"), **fields})
    code = shown(desk.open("pikachu"))["code"]
    before = on_disk()
    answer = desk.paste("pikachu", OLD_EEVEE)
    assert why(answer) == f"Your partner's code is too old for {what}. Ask them to update{way}."
    assert on_disk() == before
    # A newer one can still get it.
    assert shown(desk.paste("pikachu", EEVEE))["code"] == code


# ---------------- Refusals ----------------
@pytest.mark.parametrize(
    "text, reason",
    [
        ("", "That isn't a trade code."),
        ("hello, are you there?", "That isn't a trade code."),
        (PIKACHU, "This is your own code. Paste the one from your partner."),
        (WRONG + "02", "This is a password. You need the code of your partner first."),
        (
            PIKACHU.replace("25,20", "25,99"),
            "Both are Pikachu. Trade two different Pokémon.",
        ),
        (
            EEVEE.replace("133,30", "133,101"),
            "This Pokémon is Lv 101. To get it, turn on Remove Level Cap in Settings.",
        ),
        (
            EEVEE.replace("133,30", "133,0"),
            "No Pokémon can be like the one in this code.",
        ),
        (f"{EEVEE},14", "No Pokémon can be like the one in this code."),
        (
            LOCKED_MEW.replace("-201,50", "-201,1000"),
            "No Pokémon can be like the one in this code.",
        ),
        (
            EEVEE.replace("133", "99999"),
            "Your Ankimon doesn't know this Pokémon. Update it first.",
        ),
        (
            EEVEE.rsplit(",", 5)[0],
            "Some of this code is missing. Copy all of it.",
        ),
    ],
)
def test_a_text_that_is_no_code_for_this_trade(desk, text, reason):
    """It is refused before there is a password: the partner could be done by then."""
    shown(desk.open("pikachu"))
    before = on_disk()
    assert why(desk.paste("pikachu", text)) == reason
    with pytest.raises(Refused, match="You need the code of your partner first."):
        desk.text("pikachu", "password")
    assert why(desk.swap("pikachu", "")).startswith("You need the password")
    assert on_disk() == before


@pytest.mark.parametrize(
    "text, reason",
    [
        ("hello", "That isn't a password."),
        (PIKACHU, "This is your own code. Paste the one from your partner."),
        (
            "fb2ebf0cdc12891b7186457a16b2497102",
            "This is your own password. Paste the one from your partner.",
        ),
        (
            WRONG + "02",
            "This password doesn't fit. Check that you both have the other's latest code.",
        ),
        (
            WRONG + "04",
            "This password doesn't fit. Check that you both have the other's latest code.",
        ),
        (WRONG + "05", "You need a newer Ankimon for this trade."),
    ],
)
def test_a_text_that_is_no_password_for_this_trade(desk, text, reason):
    shown(desk.open("pikachu"))
    view = shown(desk.paste("pikachu", EEVEE))
    before = on_disk()
    assert why(desk.paste("pikachu", text)) == reason
    assert why(desk.swap("pikachu", view["offer"])).startswith("You need the password")
    assert on_disk() == before


def test_a_partner_before_the_locks_is_told_to_update(desk):
    """2.9.0 takes the code of a locked one for one from before the versions."""
    shown(desk.open("pikachu"))
    shown(desk.paste("pikachu", LOCKED_MEW))
    answer = desk.paste("pikachu", WRONG + "02")
    assert why(answer) == "Your partner needs a newer Ankimon for this trade."


def test_the_level_cap_is_the_one_of_this_player(desk, settings):  # noqa: F811
    settings["misc.remove_level_cap"] = True
    code = EEVEE.replace("133,30", "133,101")
    shown(desk.open("pikachu"))
    assert shown(desk.paste("pikachu", code))["theirs"]["level"] == 101
    # The own one can be higher whatever the setting says now.
    settings["misc.remove_level_cap"] = False
    services.db.save_pokemon({**saved("pikachu"), "level": 120})
    assert shown(desk.renew("pikachu"))["code"].startswith("-200,25,120,")


def test_a_damaged_pokemon_is_not_blamed_on_the_partner(desk):
    services.db.save_pokemon({**saved("pikachu"), "id": "?"})
    reason = "This Pokémon has damaged data, so it can't be traded."
    assert why(desk.open("pikachu")) == reason


def test_the_page_is_about_the_open_trade(pc, desk):  # noqa: F811
    pc.add("eevee")
    assert why(desk.paste("pikachu", EEVEE)) == "Open the trade again."
    shown(desk.open("pikachu"))
    for answer in (
        desk.paste("eevee", SQUIRTLE),
        desk.swap("eevee", ""),
        desk.renew("eevee"),
    ):
        assert why(answer) == "Open the trade again."


@pytest.mark.parametrize("name", ["Oura", "Oura & co", "<b>Oura</b> & co", "&lt;3 Oura"])
def test_a_name_is_text_and_never_html(desk, name):
    """The page shows every message and name as text, so nothing is escaped here."""
    pikachu = saved("pikachu")
    services.db.save_pokemon({**pikachu, "nickname": name, "held_item": "leftovers"})
    assert shown(desk.open("pikachu"))["mine"]["name"] == name

    services.db.save_pokemon({**pikachu, "gift_id": "one", "gift_from": name})
    add_claim("one", gift_tradable=False)
    kept = f"{name} gave you this one to keep, so it can't be traded."
    assert why(desk.open("pikachu")) == kept


# ---------------- What was agreed ----------------
def test_the_swap_is_the_one_in_the_question(desk):
    eevee = agree(desk)
    before = on_disk()
    for offer in ("", "x", None):
        assert why(desk.swap("pikachu", offer)).startswith("The trade has changed.")
    assert on_disk() == before

    # Another Pokémon needs another password, and the old question no longer counts.
    squirtle = shown(desk.paste("pikachu", SQUIRTLE))
    assert squirtle["their_password"] == "" and squirtle["offer"] != eevee["offer"]
    assert why(desk.swap("pikachu", eevee["offer"])).startswith("You need the password")
    assert why(desk.paste("pikachu", eevee["their_password"]))
    shown(desk.paste("pikachu", password_for(squirtle, SQUIRTLE)))
    assert why(desk.swap("pikachu", eevee["offer"])).startswith("The trade has changed.")
    assert saved("pikachu")
    desk.text("pikachu", "password")
    new = shown(desk.swap("pikachu", squirtle["offer"]))["new"]
    assert saved(new)["name"] == "squirtle"


def test_the_same_code_again_keeps_the_password(desk):
    view = agree(desk)
    assert shown(desk.paste("pikachu", EEVEE)) == view


def test_a_refused_message_changes_nothing_in_the_open_trade(desk):
    """The page goes on showing the trade from before it."""
    view = agree(desk)
    assert why(desk.paste("pikachu", f"{EEVEE}\n{WRONG}02"))
    assert why(desk.paste("pikachu", SQUIRTLE.replace("-200,7", "-200,99999")))
    assert shown(desk.swap("pikachu", view["offer"]))


def test_a_new_code_counts_although_its_password_does_not_fit(desk):
    """A partner with an old Ankimon made it from a code that they can't use."""
    shown(desk.open("pikachu"))
    desk.text("pikachu", "code")
    view = shown(desk.paste("pikachu", f"{OLD_EEVEE} {WRONG}02"))
    assert view["fault"].startswith("This password doesn't fit.")
    assert (view["old"], view["sent"], view["code"]) == (True, False, OLD_PIKACHU)
    assert shown(desk.paste("pikachu", password_for(view, OLD_EEVEE)))["fault"] == ""


def test_the_question_is_about_the_pokemon_as_it_is(desk):
    """It can evolve while the question is on the screen, for the PC blocks nothing."""
    view = agree(desk)
    assert view["leaves"] == {"name": "Pikachu", "level": 20}
    services.db.save_pokemon({**saved("pikachu"), "id": 26, "name": "raichu", "level": 36})
    assert why(desk.swap("pikachu", view["offer"])).startswith("The trade has changed.")
    view = shown(desk.open("pikachu"))
    assert view["grown"] is True and view["mine"]["name"] == "Pikachu"
    assert view["leaves"] == {"name": "Raichu", "level": 36}
    assert shown(desk.swap("pikachu", view["offer"]))


def test_their_code_again_is_no_password(desk):
    shown(desk.open("pikachu"))
    shown(desk.paste("pikachu", EEVEE))
    shown(desk.paste("pikachu", EEVEE))  # The own code comes next.
    desk.text("pikachu", "code")
    assert why(desk.paste("pikachu", EEVEE)).startswith("This is their code again.")


@pytest.mark.parametrize("theirs", [EEVEE, OLD_EEVEE])
def test_a_partner_can_be_done_with_an_earlier_code(desk, restart, theirs):
    """Or they have the Pikachu, and this player gets nothing for it."""
    shown(desk.open("pikachu"))
    desk.text("pikachu", "code")
    view = shown(desk.paste("pikachu", theirs))
    desk.text("pikachu", "code")
    password = password_for(view, theirs)
    for level in (21, 22):
        services.db.save_pokemon({**saved("pikachu"), "level": level})
        shown(desk.renew("pikachu"))
        desk.text("pikachu", "code")
    # Even another partner in between doesn't change that.
    shown(desk.paste("pikachu", SQUIRTLE))
    desk = restart()
    shown(desk.open("pikachu"))
    shown(desk.paste("pikachu", theirs))
    view = shown(desk.paste("pikachu", password))
    assert (view["mine"]["level"], view["grown"]) == (20, True)
    desk.text("pikachu", "password")
    assert saved(shown(desk.swap("pikachu", view["offer"]))["new"])["name"] == "eevee"


@pytest.mark.parametrize("renewed", [False, True])
def test_a_partner_can_be_done_with_their_own_earlier_code(desk, restart, renewed):
    """Messages can cross: they send a new code, and then get the answer to the first."""
    shown(desk.open("pikachu"))
    own = desk.text("pikachu", "code")
    view = shown(desk.paste("pikachu", EEVEE))
    desk.text("pikachu", "password")  # With this one, the partner finishes the trade.
    password = password_for(view, EEVEE)
    newer = EEVEE.replace("133,30", "133,31")
    if renewed:
        services.db.save_pokemon({**saved("pikachu"), "level": 21})
        shown(desk.renew("pikachu"))
        desk.text("pikachu", "code")
    assert shown(desk.paste("pikachu", newer))["theirs"]["level"] == 31
    assert why(desk.paste("pikachu", f"{WRONG}02")).startswith("This password doesn't fit.")
    desk = restart()
    shown(desk.open("pikachu"))
    view = shown(desk.paste("pikachu", password))
    assert (view["code"], view["their_code"], view["theirs"]["level"]) == (own, EEVEE, 30)
    assert view == shown(restart().open("pikachu")), "It was not saved."
    desk.text("pikachu", "password")
    assert saved(shown(desk.swap("pikachu", view["offer"]))["new"])["level"] == 30


@pytest.mark.parametrize(
    "change", [{"hyper_trained": ["atk"]}, {"id": 10199, "name": "pikachugmax"}], ids=["cap", "form"]
)
def test_an_old_partner_can_be_done_before_the_own_one_changed(desk, restart, change):
    """They can't get it as it is now, but they already have it as it was."""
    shown(desk.open("pikachu"))
    view = shown(desk.paste("pikachu", OLD_EEVEE))
    own = desk.text("pikachu", "code")
    desk.text("pikachu", "password")  # With this one, the partner finishes the trade.
    password = password_for(view, OLD_EEVEE)
    shown(desk.renew("pikachu"))
    shown(desk.paste("pikachu", OLD_EEVEE))
    services.db.save_pokemon({**saved("pikachu"), **change})
    desk = restart()
    view = shown(desk.open("pikachu"))
    assert view["theirs"] is None and "too old for" in view["fault"]
    view = shown(desk.paste("pikachu", password))
    assert (view["code"], view["grown"]) == (own, True)
    desk.text("pikachu", "password")
    assert saved(shown(desk.swap("pikachu", view["offer"]))["new"])["name"] == "eevee"


VAPOREON = EEVEE.replace("-200,133", "-200,134")


@pytest.mark.parametrize("messages", [["{password}"], ["{code} {password}"], ["{code}", "{password}"]])
def test_a_partner_can_be_done_before_the_own_one_became_the_same(desk, restart, messages):
    """The own Eevee evolves into a Vaporeon after the trade for one, and the player starts over."""
    services.db.save_pokemon({**saved("pikachu"), "id": 133, "name": "eevee"})
    shown(desk.open("pikachu"))
    own = desk.text("pikachu", "code")
    view = shown(desk.paste("pikachu", VAPOREON))
    desk.text("pikachu", "password")
    password = password_for(view, VAPOREON)
    services.db.save_pokemon({**saved("pikachu"), "id": 134, "name": "vaporeon"})
    shown(desk.renew("pikachu"))
    desk = restart()
    shown(desk.open("pikachu"))
    for message in messages:
        view = shown(desk.paste("pikachu", message.format(code=VAPOREON, password=password)))
    assert (view["code"], view["their_code"], view["their_password"]) == (own, VAPOREON, password)
    assert view["leaves"]["name"] == "Vaporeon" and view["grown"] is True
    assert view == shown(restart().open("pikachu")), "It was not saved."
    desk.text("pikachu", "password")
    assert saved(shown(desk.swap("pikachu", view["offer"]))["new"])["id"] == 134


def test_two_of_the_same_are_still_refused(desk):
    """Only a trade that both began before that can go on."""
    services.db.save_pokemon({**saved("pikachu"), "id": 133, "name": "eevee"})
    shown(desk.open("pikachu"))
    desk.text("pikachu", "code")
    services.db.save_pokemon({**saved("pikachu"), "id": 134, "name": "vaporeon"})
    shown(desk.renew("pikachu"))
    assert why(desk.paste("pikachu", VAPOREON)) == "Both are Vaporeon. Trade two different Pokémon."
    assert why(desk.paste("pikachu", f"{WRONG}02")).startswith("This is a password.")


def test_the_earlier_codes_of_a_partner_can_be_damaged(desk, restart):
    shown(desk.open("pikachu"))
    desk.text("pikachu", "code")
    shown(desk.paste("pikachu", EEVEE))
    for codes in (None, 7, "abc", [None, {}, "1,2", f"{EEVEE},x", SQUIRTLE]):
        trades = unfinished_trades()
        trades["pikachu"]["their_codes"] = codes
        services.db.set_user_data("unfinished_trades", trades)
        desk = restart()
        assert shown(desk.open("pikachu"))["their_code"] == EEVEE
        assert why(desk.paste("pikachu", f"{WRONG}02")).startswith("This password doesn't fit.")


def test_an_old_partner_who_was_not_done_keeps_the_same_code(desk):
    shown(desk.open("pikachu"))
    shown(desk.paste("pikachu", OLD_EEVEE))
    assert desk.text("pikachu", "code") == OLD_PIKACHU
    services.db.save_pokemon({**saved("pikachu"), "level": 21})
    assert shown(desk.paste("pikachu", SQUIRTLE))["old"] is False
    view = shown(desk.paste("pikachu", OLD_EEVEE))
    assert (view["code"], view["sent"], view["grown"]) == (OLD_PIKACHU, True, True)


def test_the_own_password_can_be_copied_after_the_trade(desk):
    """The one of the partner can have taken its place in the clipboard."""
    view = agree(desk)
    shown(desk.swap("pikachu", view["offer"]))
    assert desk.text("pikachu", "password") == view["password"]
    with pytest.raises(Refused):
        desk.text("pikachu", "code")


def test_a_newer_partner_can_use_the_code_for_an_older_one(desk, restart):
    shown(desk.open("pikachu"))
    shown(desk.paste("pikachu", OLD_EEVEE))
    old = desk.text("pikachu", "code")
    password = passwords(read_code(SQUIRTLE), read_code(old))[0]
    view = shown(desk.paste("pikachu", f"{SQUIRTLE}\n{password}"))
    assert view["code"] == old and view["their_password"] == password
    desk.text("pikachu", "password")
    view = shown(restart().open("pikachu"))
    assert (view["code"], view["their_password"]) == (old, password)
    assert view["password_sent"] is True


def test_an_old_partner_gets_a_new_code_too(desk):
    shown(desk.open("pikachu"))
    shown(desk.paste("pikachu", OLD_EEVEE))
    desk.text("pikachu", "code")
    services.db.save_pokemon({**saved("pikachu"), "level": 21})
    shown(desk.renew("pikachu"))
    view = shown(desk.paste("pikachu", OLD_EEVEE))
    assert view["code"] == OLD_PIKACHU.replace("25,20", "25,21")
    assert (view["sent"], view["grown"]) == (False, False)


def test_a_copy_that_failed_was_not_sent(pc, desk):  # noqa: F811
    shown(desk.open("pikachu"))
    with _mobile_sync_lock:
        assert why(pc.answer(lambda: {"code": desk.text("pikachu", "code")}))
    assert shown(desk.paste("pikachu", EEVEE))["sent"] is False


def test_the_level_cap_does_not_erase_a_trade(desk, restart, settings):  # noqa: F811
    settings["misc.remove_level_cap"] = True
    view = agree(desk, EEVEE.replace("133,30", "133,150"))
    settings["misc.remove_level_cap"] = False
    desk = restart()
    closed = shown(desk.open("pikachu"))
    assert closed["theirs"] is None and "Remove Level Cap" in closed["fault"]
    settings["misc.remove_level_cap"] = True
    assert shown(restart().open("pikachu")) == view


# ---------------- Trades that wait ----------------
def test_a_trade_waits_from_the_first_copy(pc, desk):  # noqa: F811
    shown(desk.open("pikachu"))
    assert unfinished_trades() == {}, "The partner can't have the code yet."
    desk.text("pikachu", "code")
    waiting = unfinished_trades()["pikachu"]
    assert (waiting["mine"], waiting["theirs"], waiting["password"]) == (PIKACHU, "", "")
    assert pc.details("pikachu")["trading"] is False
    shown(desk.paste("pikachu", EEVEE))
    assert pc.details("pikachu")["trading"] is True
    assert pc.details("snorlax")["trading"] is False
    assert shown(desk.renew("pikachu"))["sent"] is False
    assert unfinished_trades()["pikachu"]["earlier"] == [PIKACHU]
    assert pc.details("pikachu")["trading"] is False


def test_a_trade_goes_on_after_another_one_was_open(pc, desk):  # noqa: F811
    view = agree(desk)
    pc.add("eevee")
    agree(desk, SQUIRTLE, "eevee")
    assert shown(desk.open("pikachu")) == view
    assert shown(desk.swap("pikachu", view["offer"]))
    assert set(unfinished_trades()) == {"eevee"}


def test_a_trade_goes_on_after_a_restart_and_a_level(desk, restart):
    """The partner has the code from before, so the passwords stay the same, too."""
    shown(desk.open("pikachu"))
    desk.text("pikachu", "code")
    services.db.save_pokemon({**saved("pikachu"), "level": 21, "nickname": "Buzz"})

    desk = restart()
    view = shown(desk.open("pikachu"))
    assert view["code"] == PIKACHU and view["grown"] is True
    # The partner gets it at the old level.
    assert (view["mine"]["name"], view["mine"]["level"]) == ("Buzz", 20)
    view = shown(desk.paste("pikachu", EEVEE))
    view = shown(desk.paste("pikachu", password_for(view, EEVEE)))
    services.db.save_pokemon({**saved("pikachu"), "level": 22})

    desk = restart()
    assert why(desk.swap("pikachu", view["offer"])) == "Open the trade again."
    view = shown(desk.open("pikachu"))
    assert view["their_password"] and view["leaves"]["level"] == 22
    desk.text("pikachu", "password")
    assert saved(shown(desk.swap("pikachu", view["offer"]))["new"])["name"] == "eevee"


def test_an_old_partner_goes_on_after_a_restart(desk, restart):
    view = agree(desk, OLD_EEVEE)
    desk = restart()
    assert shown(desk.open("pikachu")) == view and view["old"] is True


def test_a_new_code_starts_the_trade_again(desk):
    agree(desk)
    services.db.save_pokemon({**saved("pikachu"), "level": 21})
    view = shown(desk.renew("pikachu"))
    assert view["code"] == PIKACHU.replace("25,20", "25,21")
    assert (view["grown"], view["theirs"], view["their_password"]) == (False, None, "")
    assert unfinished_trades() == {}


def test_a_finished_or_released_one_is_forgotten(pc, desk):  # noqa: F811
    for key in ("eevee", "squirtle"):
        pc.add(key)
        shown(desk.open(key))
        desk.text(key, "code")
    swap(desk)
    assert set(unfinished_trades()) == {"eevee", "squirtle"}
    assert pc.release("eevee")["ok"]
    # The next one that is saved takes it out.
    shown(desk.open("squirtle"))
    desk.text("squirtle", "code")
    assert set(unfinished_trades()) == {"squirtle"}


@pytest.mark.parametrize(
    "damaged",
    [
        [],
        "x",
        {"pikachu": []},
        {"pikachu": {}},
        {"pikachu": {"mine": None, "theirs": 3, "password": 4}},
        {"pikachu": {"mine": PIKACHU, "theirs": "x", "password": WRONG + "02"}},
        {"pikachu": {"mine": PIKACHU, "theirs": SQUIRTLE[:-9]}},
        {"pikachu": {"mine": PIKACHU, "theirs": PIKACHU}},
    ],
    ids=str,
)
def test_a_damaged_trade_starts_again(desk, damaged):
    services.db.set_user_data("unfinished_trades", damaged)
    view = shown(desk.open("pikachu"))
    assert view["code"] == PIKACHU and view["theirs"] is None
    assert view["password"] == view["their_password"] == view["offer"] == ""
    assert swap(desk)[1]["name"] == "eevee"


def test_a_damaged_own_code_is_made_again(desk):
    damaged = {"pikachu": {"mine": "1,2", "sent": True, "codes": ["x"], "theirs": EEVEE}}
    services.db.set_user_data("unfinished_trades", damaged)
    view = shown(desk.open("pikachu"))
    assert (view["code"], view["sent"], view["their_code"]) == (PIKACHU, False, EEVEE)


def test_a_saved_password_has_to_fit(desk):
    waiting = {"mine": PIKACHU, "theirs": EEVEE, "password": WRONG + "02"}
    services.db.set_user_data("unfinished_trades", {"pikachu": waiting})
    view = shown(desk.open("pikachu"))
    assert view["theirs"]["name"] == "Eevee" and view["their_password"] == ""
    assert why(desk.swap("pikachu", view["offer"])).startswith("You need the password")


def test_a_damaged_trade_no_longer_waits(pc, desk):  # noqa: F811
    waiting = {"pikachu": {"mine": PIKACHU, "theirs": "x"}}
    services.db.set_user_data("unfinished_trades", waiting)
    assert shown(desk.open("pikachu"))["theirs"] is None
    assert pc.details("pikachu")["trading"] is False


# ---------------- The swap ----------------
def test_the_swap_settles_everything(pc, desk, settings):  # noqa: F811
    db = services.db
    db.set_config_value("trainer.level", 12)
    pc.add("mew", unlock_level=50)
    db.save_pokemon({**saved("pikachu"), "held_item": "leftovers"})
    db.save_team([{"individual_id": key} for key in ("snorlax", "pikachu", "mew")])
    with db.lease_connection() as conn:
        db.queue_mobile_moves({"individual_id": "pikachu", "id": 25}, ["thunder"])
        db.queue_mobile_moves({"individual_id": "snorlax", "id": 143}, ["rest"])
        conn.commit()
    settings["trainer.xp_share"] = "pikachu"
    settings["gui.item_wishlist"] = ["leftovers", "potion"]
    db.add_item("leftovers", 1)
    item_wishlist.set_goal("leftovers", 2)
    pc.ids()
    held = shown(desk.open("pikachu"))["held"]
    assert held["n"] == "Leftovers" and set(held) == {"n", "sprite"}

    events.enable()
    try:
        answer, eevee = swap(desk)
        (trade,) = [event for event in events.drain() if event["type"] == "trade"]
    finally:
        events.disable()
    assert (trade["pokemon"], trade["gave"], trade["gave_id"]) == ("eevee", "pikachu", 25)
    assert answer["returned"] == "Leftovers is back in your bag."
    assert db.get_item("leftovers")["quantity"] == 2 and eevee["held_item"] is None
    # A locked member doesn't fight, but it keeps its place.
    assert team() == ["snorlax", "mew"]
    assert [row["individual_id"] for row in db.get_pending_mobile_moves()] == ["snorlax"]
    assert settings["trainer.xp_share"] is None
    assert settings["gui.item_wishlist"] == ["potion"] and item_wishlist.goals() == {}
    assert db.get_main_pokemon()["individual_id"] == "snorlax"
    assert set(pc.ids()) == {"snorlax", "mew", answer["new"]}


def test_the_new_pokemon_works_at_once(pc, desk):  # noqa: F811
    """It had to wait for a restart before it could hold an item (#1320)."""
    services.db.add_item("leftovers", 1)
    _, eevee = swap(desk)
    assert pc.details(eevee["individual_id"])["caught"]
    assert pc.give_item(eevee["individual_id"], "leftovers")["ok"]
    assert saved(eevee["individual_id"])["held_item"] == "leftovers"


def test_a_held_item_goes_back_once(pc, desk):  # noqa: F811
    """The player can take it while the trade is open."""
    pikachu = {**saved("pikachu"), "held_item": "leftovers"}
    services.db.save_pokemon(pikachu)
    view = agree(desk)
    assert view["held"]["n"] == "Leftovers" and services.db.get_item("leftovers") is None
    assert pc.take_item("pikachu")["ok"]
    assert shown(desk.swap("pikachu", view["offer"]))["returned"] == ""
    assert services.db.get_item("leftovers")["quantity"] == 1


def test_xp_share_of_another_pokemon_stays(desk, settings):  # noqa: F811
    settings["trainer.xp_share"] = "snorlax"
    swap(desk)
    assert settings["trainer.xp_share"] == "snorlax"


def test_a_trade_can_complete_the_pokedex(desk, monkeypatch):
    monkeypatch.setattr(drawing_utils, "show_message", lambda *_args: None)
    species = {data["species_id"] for data in _load_pokedex_cache().values()}
    services.db.set_user_data("pokedex_caught", sorted(species - {7, 133}))
    _, eevee = swap(desk)
    assert services.db.get_item("shiny-charm") is None
    swap(desk, SQUIRTLE, eevee["individual_id"])
    assert services.db.get_item("shiny-charm")["quantity"] == 1


def test_an_error_after_the_save_is_not_a_failed_trade(desk, monkeypatch):
    services.db.save_pokemon({**saved("pikachu"), "held_item": "leftovers"})
    settings = SimpleNamespace(
        get={"trainer.xp_share": "pikachu"}.get, set=lambda key, value: 1 / 0
    )
    monkeypatch.setattr(services, "settings", settings)
    answer, eevee = swap(desk)
    assert eevee["name"] == "eevee" and answer["returned"]
    assert services.db.get_item("leftovers")["quantity"] == 1
    assert any("ZeroDivisionError" in text for _level, text in services.logger.lines)
    assert unfinished_trades() == {}


@pytest.mark.parametrize("before", [None, 1, 20, "damaged", -3, True])
def test_the_endings_take_turns(pc, desk, restart, before):  # noqa: F811
    pc.add("mew")
    if before is not None:
        services.db.set_user_data("finished_trades", before)
    first = before if type(before) is int and before > 0 else 0
    answer, _eevee = swap(desk)
    assert answer["turn"] == first
    # Also after a restart, and in the next trade
    answer, _eevee = swap(restart(), key="mew")
    assert answer["turn"] == first + 1


# ---------------- What can happen in between ----------------
def test_the_active_pokemon_is_not_traded(desk, monkeypatch):
    """Its battles go on while the trade is open (#1312)."""
    in_battle = "Pikachu is in battle, so you can't trade it. Make another Pokémon"
    view = agree(desk)
    assert services.db.set_main_pokemon("pikachu")
    before = on_disk()
    assert why(desk.swap("pikachu", view["offer"])).startswith(in_battle)
    assert why(desk.open("pikachu")).startswith(in_battle)
    # The save and the running game can disagree.
    active = SimpleNamespace(individual_id="snorlax")
    monkeypatch.setattr(services, "main_pokemon", active)
    assert why(desk.swap("pikachu", view["offer"])) == NOT_SAVED
    assert on_disk() == before

    # Another Pokémon that is the same in every way is not the active one.
    services.db.save_main_pokemon({**saved("pikachu"), "individual_id": "twin"})
    active.individual_id = "twin"
    assert shown(desk.open("pikachu")) == view
    assert shown(desk.swap("pikachu", view["offer"]))
    assert services.db.get_main_pokemon()["individual_id"] == "twin"


def test_a_pokemon_that_is_gone_is_not_traded(pc, desk):  # noqa: F811
    view = agree(desk)
    assert pc.release("pikachu")["ok"]
    before = on_disk()
    assert why(desk.swap("pikachu", view["offer"])) == GONE
    assert on_disk() == before


def test_a_gift_to_keep_is_refused_however_old_the_trade_is(desk):
    view = agree(desk)
    services.db.save_pokemon({**saved("pikachu"), "gift_id": "one"})
    add_claim("one", gift_tradable=False)
    before = on_disk()
    kept = "You got this gift to keep, so it can't be traded."
    assert why(desk.swap("pikachu", view["offer"])) == kept
    assert on_disk() == before


def test_a_trade_stays_in_its_own_save(desk, tmp_path, monkeypatch):
    """Both saves can have the same Pokémon, such as a copy of an older save."""
    view, first = agree(desk), services.db
    with closing(AnkimonDB(db_path=tmp_path / "other.db")) as other:
        other.save_pokemon(saved("pikachu"))
        monkeypatch.setattr(services, "db", other)
        before = on_disk()
        assert why(desk.swap("pikachu", view["offer"])) == (
            "Another save was opened in the meantime. Nothing changed."
        )
        assert on_disk() == before
        assert shown(desk.open("pikachu"))["theirs"] is None
        monkeypatch.setattr(services, "db", first)
    assert why(desk.swap("pikachu", view["offer"])).startswith("Another save")
    assert shown(desk.open("pikachu")) == view and saved("pikachu")


# ---------------- A save that fails ----------------
@pytest.mark.parametrize("lock", ["BEGIN IMMEDIATE", "BEGIN"])
def test_a_locked_save_changes_nothing_and_the_trade_can_be_retried(desk, lock):
    services.db.save_pokemon({**saved("pikachu"), "held_item": "leftovers"})
    services.db.save_team([{"individual_id": "pikachu"}])
    view = agree(desk)
    before = on_disk()
    # Another writer stops the UPDATE. Another reader only stops the commit.
    with closing(sqlite3.connect(services.db.db_path)) as other:
        other.execute(lock)
        other.execute("SELECT * FROM captured_pokemon").fetchall()
        assert why(desk.swap("pikachu", view["offer"])) == NOT_SAVED
    assert on_disk() == before
    services.db.set_user_data("unrelated", True)  # must not carry the trade along
    after = on_disk()
    assert after.pop("user_data") != before.pop("user_data") and after == before

    answer = shown(desk.swap("pikachu", view["offer"]))
    assert answer["message"] == "Eevee is yours now." and team() == []
    assert services.db.get_item("leftovers")["quantity"] == 1


@pytest.mark.parametrize(
    "step",
    ["INSERT ON items", "DELETE ON team", "DELETE ON pending_mobile_moves", "INSERT ON pokemon_history"],
)
def test_a_swap_that_fails_halfway_changes_nothing(desk, step):
    """A locked save stops the first write or the only commit, never the steps between."""
    db = services.db
    db.save_pokemon({**saved("pikachu"), "held_item": "leftovers"})
    db.save_team([{"individual_id": "pikachu"}])
    with db.lease_connection() as conn:
        db.queue_mobile_moves({"individual_id": "pikachu", "id": 25}, ["thunder"])
        conn.commit()
    view = agree(desk, TRAINED_MEW)
    before = on_disk()
    connection = db._get_connection()
    connection.execute(
        f"CREATE TEMP TRIGGER fail BEFORE {step} BEGIN SELECT RAISE(ABORT, 'disk full'); END"
    )
    assert why(desk.swap("pikachu", view["offer"])) == NOT_SAVED
    assert any("disk full" in text for _level, text in services.logger.lines)
    db.set_user_data("unrelated", True)  # must not carry a part of the trade along
    after = on_disk()
    assert after.pop("user_data") != before.pop("user_data") and after == before

    connection.execute("DROP TRIGGER fail")
    assert shown(desk.swap("pikachu", view["offer"]))["returned"]
    assert team() == [] and not db.get_pending_mobile_moves()
    assert db.get_item("leftovers")["quantity"] == 1


def test_a_paused_replay_is_not_waited_for(desk):
    """It keeps the database locked until the player goes on, for which Anki must run."""
    view = agree(desk)
    before = on_disk()
    with _mobile_sync_lock:
        answer = desk.swap("pikachu", view["offer"])
    assert why(answer).startswith("Mobile battles are being resolved.")
    assert on_disk() == before
    assert shown(desk.swap("pikachu", view["offer"]))


@pytest.mark.parametrize("step", ["copy", "paste", "renew"])
def test_a_paused_replay_does_not_freeze_the_other_steps(pc, desk, step):  # noqa: F811
    agree(desk)
    with _mobile_sync_lock:
        if step == "copy":
            answer = pc.answer(lambda: {"code": desk.text("pikachu", "code")})
        elif step == "paste":
            answer = desk.paste("pikachu", SQUIRTLE)
        else:
            answer = getattr(desk, step)("pikachu")
    assert why(answer).startswith("Mobile battles are being resolved.")
