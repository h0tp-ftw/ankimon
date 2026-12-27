"""Opening a gift, on a real database and against a real server on this computer."""

import http.server
import json
import re
import sqlite3
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from Ankimon.ankidex.ankidex_data import caught_and_seen
from Ankimon.ankimon_pc_web.pc_data import PcData
from Ankimon.business import pokemon_cp_is_stale
from Ankimon.events import events
from Ankimon.functions import gift_codes
from Ankimon.functions.collection_repair import DEFAULT_VALUES
from Ankimon.functions.encounter_data import GMAX
from Ankimon.functions.gift_codes import (
    GiftProblem,
    build_gift_pokemon,
    claim_id,
    giver_name,
    read_code,
    request_gift,
    save_gift,
    why_not_traded,
)
from Ankimon.functions.item_evolution import save_item_evolution
from Ankimon.functions.mobile_sync import mobile_sync_guard
from Ankimon.functions.pokedex_functions import search_pokedex
from Ankimon.functions.update_main_pokemon import (
    save_main_pokemon,
    update_main_pokemon,
)
from Ankimon.pyobj.database_manager import AnkimonDB, ConnectionWrapper
from Ankimon.pyobj.pokemon_obj import PokemonObject
from Ankimon.pyobj.settings import Settings
from Ankimon.save_sync import SyncStore
from Ankimon.services import services
from Ankimon.utils import repair_pokemon_tier

ROOT = Path(__file__).resolve().parents[1]
CODE = "K7QM2XPD9RTA"
CLAIM = "0123456789abcdef" * 2
HISTORY = "SELECT individual_id FROM pokemon_history ORDER BY id"


def gift(species=172, level=5, shiny=False, gift_id="3f2c9a10-0000-4000-8000-000000000001"):
    return {
        "id": gift_id,
        "pokemon": {"id": species, "level": level, "shiny": shiny},
        "note": "Thanks for the sync bug!",
        "from": "Oura",
    }


@pytest.fixture
def open_save(monkeypatch):
    """Start Ankimon on a save, as a restart or another computer does."""
    opened = []

    def start(path):
        for db in opened:
            db.close()
        db = AnkimonDB(db_path=path)
        opened.append(db)
        monkeypatch.setattr(services, "db", db)
        monkeypatch.setattr(services, "settings", Settings())
        return db

    monkeypatch.setattr(services, "main_pokemon", None)
    monkeypatch.setattr(services, "logger", SimpleNamespace(log=lambda *_args: None))
    yield start
    for db in opened:
        db.close()


@pytest.fixture
def db(open_save, tmp_path):
    db = open_save(tmp_path / "ankimon.db")
    db.save_main_pokemon({"individual_id": "abc", "name": "eevee", "id": 133, "level": 5})
    return db


def history(db):
    return [row[0] for row in db.execute(HISTORY).fetchall()]


def reason(function, *args, **kwargs):
    with pytest.raises(GiftProblem) as problem:
        function(*args, **kwargs)
    assert str(problem.value) == gift_codes.PROBLEMS[problem.value.reason]
    return problem.value.reason


# ---------------- Reading a code ----------------
@pytest.mark.parametrize(
    "text",
    [
        "K7QM-2XPD-9RTA",
        "k7qm 2xpd 9rta",
        "K7QM2XPD9RTA",
        "  K7QM - 2XPD - 9RTA\n",
        "K7QM\u20132XPD\u20139RTA",
        "\uff2b\uff17\uff31\uff2d\uff0d\uff12\uff38\uff30\uff24\uff0d\uff19\uff32\uff34\uff21",
        "K7Qm-2xpd-9rta",
        "**K7QM-2XPD-9RTA**",
        "https://gifts.example/redeem#K7QM-2XPD-9RTA",
        "Hey @bob, here is your gift code: `K7QM-2XPD-9RTA`! Open it with Ankimon 2.8.1.",
        "This gift code K7QM 2XPD 9RTA came from Scott",
        "this gift code k7qm 2xpd 9rta came from scott",
        "well-done-team: k7qm-2xpd-9rta",
    ],
)
def test_a_code_is_found_in_whatever_was_pasted(text):
    assert read_code(text) == CODE


@pytest.mark.parametrize(
    ("text", "code"),
    [
        ("code 0q14 tkcq ecym", "0Q14TKCQECYM"),
        ("gift code 7sxs 534t aeqr", "7SXS534TAEQR"),
        ("CODE S2R8 DQ6J VBSH", "S2R8DQ6JVBSH"),
        # The note comes before the code, and can quote an older one.
        (
            "You got a gift!\n> replaces AB12-CD34-EF56\nYour code is `K7QM-2XPD-9RTA`.",
            CODE,
        ),
        ("AB12-CD34-EF56 is old. Your code:\n```\nK7QM-2XPD-9RTA\n```", CODE),
    ],
)
def test_the_word_code_shows_where_it_starts(text, code):
    assert read_code(text) == code


def test_misread_characters_become_the_right_ones():
    assert read_code("oIlO-ABCD-7efg") == "0110ABCD7EFG"
    # One code in 90 has no digit.
    assert read_code("Your code is ABCD-EFGH-JKMN.") == "ABCDEFGHJKMN"


@pytest.mark.parametrize(
    "text",
    [
        None,
        7,
        "",
        "this code will open with love from team",
        "THIS CODE WILL OPEN",
        "well-done-team",
        "conversation",
        "december2024",
        "come here 2027",
        "0800 1234 5678",
        "4111-1111-1111-1111",
        "123e4567-e89b-12d3-a456-426614174000",
        "123456789012345678",
        "K7QM-2XPD",
        "K7QM-2XPD-9RT",
        "K7QM-2XPD-9RTAB",
        "K7QM-2XPD-9RTU",
        "K7QM-2XPD-9RTA-K7QM",
    ],
)
def test_other_text_is_not_a_code(text):
    assert read_code(text) is None


def test_a_long_text_is_read_at_once():
    started = time.monotonic()
    assert read_code(("abcd " * 9 + " " * 99) * 5_000 + CODE) == CODE
    assert time.monotonic() - started < 5


# ---------------- Who opens it ----------------
def test_the_claim_stays_the_same_after_a_restart(db, open_save):
    first = claim_id(CODE)
    assert re.fullmatch("[0-9a-f]{32}", first)
    assert claim_id(CODE) == first != claim_id("0" * 12)
    # Saving all settings must not bring the 0 back.
    services.settings.save_config(services.settings.config)
    open_save(db.db_path)
    assert claim_id(CODE) == first
    # The settings page is JavaScript, which has to hold the number.
    assert 10**14 <= services.settings.get("trainer.id") < 2**53


@pytest.mark.parametrize("unusable", [0, 1234, True, "None", -(10**15), 1.5e15])
def test_players_without_an_id_of_their_own_get_different_claims(
    open_save, tmp_path, unusable
):
    claims = set()
    for name in ("a.db", "b.db"):
        open_save(tmp_path / name).set_config_value("trainer.id", unusable)
        claims.add(claim_id(CODE))
    assert len(claims) == 2


def test_no_claim_is_made_that_a_crash_could_lose(db, monkeypatch):
    def locked(*_args):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(db, "set_config_value", locked)
    with pytest.raises(sqlite3.OperationalError):
        claim_id(CODE)
    assert services.settings.get("trainer.id") == 0


def test_a_number_that_was_not_saved_is_not_used_later(db, open_save, monkeypatch):
    def locked(_self):
        raise sqlite3.OperationalError("database is locked")

    with monkeypatch.context() as patch:
        patch.setattr(ConnectionWrapper, "_commit", locked)
        with pytest.raises(sqlite3.OperationalError):
            claim_id(CODE)
    claim = claim_id(CODE)
    with sqlite3.connect(db.db_path) as other:  # Only sees what is saved
        saved = other.execute("SELECT value FROM config WHERE key = 'trainer.id'")
        assert int(saved.fetchone()[0]) == services.settings.get("trainer.id")
    open_save(db.db_path)
    assert claim_id(CODE) == claim


# ---------------- Asking the server ----------------
@pytest.fixture
def server(monkeypatch):
    """A gift server that gives the answers in ``server.replies``, the last one forever."""
    fake = SimpleNamespace(replies=[], requests=[])

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            fake.requests.append((self.path, json.loads(body)))
            reply = fake.replies.pop(0) if len(fake.replies) > 1 else fake.replies[0]
            reply(self) if callable(reply) else self.answer(*reply)

        def answer(self, status, body, headers=()):
            body = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(status)
            for name, value in dict(headers).items():
                self.send_header(name, value)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            try:
                self.wfile.write(body)
            except OSError:
                pass  # The add-on stopped reading.

        def log_message(self, *_args):
            pass

    # Nothing here may need the save.
    monkeypatch.setattr(services, "db", None)
    monkeypatch.setattr(services, "settings", None)
    with http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler) as httpd:
        thread = threading.Thread(target=httpd.serve_forever, args=(0.01,))
        thread.start()
        fake.url = f"http://127.0.0.1:{httpd.server_address[1]}"
        monkeypatch.setattr(gift_codes, "GIFT_SERVER_URL", fake.url)
        yield fake
        httpd.shutdown()
        thread.join()


def test_a_gift_arrives(server):
    sent = dict(gift(), to="Bob", code=CODE)
    server.replies = [(200, {"gift": sent})]
    assert request_gift(CODE, CLAIM) == {**gift(), "tradable": True, "unlock_level": 0}
    # The server gives a locked gift only to an Ankimon that says that it knows locks.
    sent = {"code": CODE, "claim_id": CLAIM, "locks": True}
    assert server.requests == [("/claim", sent)]


@pytest.mark.parametrize(
    "status, body, expected",
    [
        (404, {"error": "unknown"}, "unknown"),
        (409, {"error": "used"}, "used"),
        (409, {"error": "choose"}, "choose"),
        (410, {"error": "expired"}, "expired"),
        (410, {"error": "cancelled"}, "cancelled"),
        (400, {"error": "bad_request"}, "server"),
        (404, b"<h1>Not found</h1>", "server"),
        (404, {"error": ["unknown"]}, "server"),
        (404, {"error": "choose"}, "server"),
        (500, {"error": "used"}, "server"),
        (200, b"", "server"),
        (200, b"\xff\xfe", "server"),
        (200, b"[" * 8000, "server"),
        (200, [], "server"),
        (200, {"gift": None}, "server"),
        (200, {"gift": gift(level=101)}, "server"),
        (200, {"gift": dict(gift(), note="x" * 10_000)}, "server"),
    ],
)
def test_every_refusal_has_a_reason(server, status, body, expected):
    server.replies = [(status, body)]
    assert reason(request_gift, CODE, CLAIM) == expected


@pytest.mark.parametrize(
    ("name", "shown"),
    [
        ("Oura", "Oura"),
        ("  Zoë & 小春 <3 ", "Zoë & 小春 <3"),
        ("Ou\u202era\u2066\u200f\n\x1b\u2028", "Oura"),
        ("\u202e" * 40 + "x" * 40, "x" * 32),
        ("\ud800Oura", "Oura"),
        ("\u200b", ""),
        ("\u3164 \u2800\ufe0f", ""),  # Seen as a blank
        ("\u2764\ufe0f", "\u2764\ufe0f"),
        ("", ""),
        (None, ""),
        (["Oura"], ""),
    ],
)
def test_the_name_of_the_giver_is_plain_text(server, name, shown):
    server.replies = [(200, {"gift": dict(gift(), **{"from": name})})]
    assert request_gift(CODE, CLAIM)["from"] == giver_name(name) == shown


def test_a_gift_can_come_without_a_giver(server):
    sent = gift()
    del sent["from"]
    server.replies = [(200, {"gift": sent})]
    assert request_gift(CODE, CLAIM) == {**sent, "from": "", "tradable": True, "unlock_level": 0}


def test_a_redirect_is_not_followed(server):
    there = (307, {}, {"Location": f"{server.url}/elsewhere"})
    server.replies = [there, (200, {"gift": gift()})]
    assert reason(request_gift, CODE, CLAIM) == "server"
    assert [path for path, _body in server.requests] == ["/claim"]


def test_a_lost_reply_can_be_asked_for_again(server):
    def hang_up(handler):
        handler.send_response(200)
        handler.send_header("Content-Length", "500")
        handler.end_headers()
        handler.wfile.write(b'{"gift": ')

    server.replies = [hang_up, (200, {"gift": gift()})]
    assert reason(request_gift, CODE, CLAIM) == "offline"
    assert request_gift(CODE, CLAIM) == {**gift(), "tradable": True, "unlock_level": 0}
    assert server.requests[0] == server.requests[1]


def test_a_server_that_answers_slowly_is_given_up(server, monkeypatch):
    monkeypatch.setattr(gift_codes, "_MAX_SECONDS", 0.2)
    done = threading.Event()

    def drip(handler):
        handler.send_response(200)
        handler.send_header("Content-Length", "2000")
        handler.end_headers()
        try:
            while not done.wait(0.02):
                handler.wfile.write(b" ")
                handler.wfile.flush()
        except OSError:
            pass

    server.replies = [drip]
    started = time.monotonic()
    assert reason(request_gift, CODE, CLAIM) == "server"
    done.set()
    assert time.monotonic() - started < 3


def test_without_a_server_there_are_no_gifts(monkeypatch):
    for url in ("", "http://gifts.example", "http://127.0.0.1.example", "ftp://127.0.0.1"):
        monkeypatch.setattr(gift_codes, "GIFT_SERVER_URL", url)
        assert reason(request_gift, CODE, CLAIM) == "not_set_up"


def test_offline(monkeypatch):
    monkeypatch.setattr(gift_codes, "GIFT_SERVER_URL", "http://127.0.0.1:9")
    assert reason(request_gift, CODE, CLAIM) == "offline"


# ---------------- The Pokémon ----------------
def test_every_species_is_like_a_caught_one():
    """1025 species and the Gigantamax forms, at both ends of the levels."""
    stats = {"hp", "atk", "def", "spa", "spd", "spe"}
    for species in (*range(1, 1026), *GMAX):
        level, shiny = (1, True) if species % 2 else (100, False)
        mon = build_gift_pokemon(gift(species, level, shiny))
        name = mon["name"]
        assert (mon["id"], mon["level"], mon["shiny"]) == (species, level, shiny)
        assert 1 <= len(mon["attacks"]) <= 4, name
        abilities = search_pokedex(name, "abilities")
        assert mon["ability"] in [abilities[k] for k in abilities if k != "H"], name
        assert set(mon["iv"]) == set(mon["ev"]) == set(mon["base_stats"]) == stats
        assert set(mon["ev"].values()) == {0} and max(mon["iv"].values()) <= 31
        assert mon["gender"] in ("M", "F", "N"), name
        assert (mon["xp"], mon["friendship"], mon["held_item"]) == (0, 0, None)
        # The sweep at the next start has nothing to repair.
        assert not DEFAULT_VALUES.keys() - mon.keys() and not pokemon_cp_is_stale(mon)
        assert repair_pokemon_tier(mon) is None, name
        assert (mon["tier"] == "Gmax") == (species in GMAX), name
        assert mon["current_hp"] == PokemonObject.from_dict(mon).max_hp, name
        json.dumps(mon)


def test_a_gift_has_the_fields_of_a_caught_pokemon(db):
    from Ankimon.functions import encounter_functions

    wild = PokemonObject.from_dict(build_gift_pokemon(gift()))
    encounter_functions.save_caught_pokemon(wild)
    caught = next(mon for mon in db.get_all_pokemon() if mon["id"] == 172)
    opened = save_gift(gift())
    saved = db.get_pokemon(opened["individual_id"])
    assert saved == opened and saved["individual_id"] != caught["individual_id"]
    assert saved.keys() - caught.keys() == {"gift_id", "gift_from"}
    assert caught.keys() - saved.keys() <= {"captured_by"}
    for key in caught.keys() & saved.keys():
        assert type(saved[key]) is type(caught[key]), key


@pytest.mark.parametrize(
    "change",
    [
        {"id": 7},
        {"id": ""},
        {"id": "a b"},
        {"id": "a" * 65},
        {"pokemon": None},
        {"pokemon": {"id": 0, "level": 5, "shiny": False}},
        {"pokemon": {"id": 1026, "level": 5, "shiny": False}},
        {"pokemon": {"id": 10033, "level": 5, "shiny": False}},  # A Mega Evolution
        {"pokemon": {"id": 10033, "level": 5, "shiny": False}},
        {"pokemon": {"id": True, "level": 5, "shiny": False}},
        {"pokemon": {"id": "25", "level": 5, "shiny": False}},
        {"pokemon": {"id": 25, "level": 0, "shiny": False}},
        {"pokemon": {"id": 25, "level": True, "shiny": False}},
        {"pokemon": {"id": 25, "level": 5.0, "shiny": False}},
        {"pokemon": {"id": 25, "level": 5, "shiny": 1}},
        {"pokemon": {"id": 25, "level": 5}},
    ],
)
def test_a_wrong_gift_makes_no_pokemon(change):
    with pytest.raises(ValueError):
        build_gift_pokemon({**gift(), **change})


def test_the_server_decides_nothing_else(db):
    sent = gift()
    sent["pokemon"].update(name="mew", iv={"hp": 999}, individual_id="abc", nickname="<b>")
    opened = save_gift(sent)
    assert (opened["name"], opened["nickname"]) == ("pichu", "")
    assert opened["individual_id"] != "abc" and max(opened["iv"].values()) <= 31
    assert db.get_main_pokemon()["name"] == "eevee"


# ---------------- It stays a gift ----------------
MARKS = {"gift_id", "gift_from"}


def _without_mark(record, **fields):
    """The record as code writes it that has never heard of gifts."""
    return {key: record[key] for key in record if key not in MARKS} | fields


def _use_item(db, mon):
    db.set_main_pokemon(mon["individual_id"])
    db.add_item("protein", 1)
    saved = db.get_main_pokemon()
    changed = saved | {"ev": saved["ev"] | {"atk": 10}}
    assert db.consume_item_and_save_main_pokemon("protein", changed)


def _evolve_with_item(db, mon):
    db.add_item("thunder-stone", 1)
    evolved = mon | {"id": 26, "name": "raichu"}
    assert save_item_evolution(db, mon, evolved, "thunder-stone")


def _reward(db, mon):
    with db.pokemon_reward_transaction(mon["individual_id"]) as record:
        record.update(xp=99, level=6)


SAVES = {
    "active": lambda db, mon: db.save_main_pokemon(PokemonObject(**mon).to_dict()),
    "active before a battle": lambda db, mon: db.set_main_pokemon(mon["individual_id"]),
    "battle or level-up": lambda db, mon: db.save_pokemon(_without_mark(mon, level=6)),
    "evolution": lambda db, mon: db.save_pokemon(_without_mark(mon, id=26, name="raichu")),
    "evolution with an item": _evolve_with_item,
    "item": _use_item,
    "moves": lambda db, mon: db.update_pokemon_attacks(mon["individual_id"], mon, ["surf"]),
    "HP": lambda db, mon: db.update_pokemon_current_hp(mon["individual_id"], 1),
    "mobile battle": _reward,
    "name": lambda db, mon: PcData()._rename(mon["individual_id"], "Buzz"),
    "favorite": lambda db, mon: PcData()._favorite(mon["individual_id"], True),
}


@pytest.mark.parametrize("save", SAVES.values(), ids=SAVES)
def test_a_gift_stays_one_whatever_is_saved(db, open_save, save):
    opened = save_gift(gift())
    before = db.get_pokemon(opened["individual_id"])
    save(db, before)
    db = open_save(db.db_path)  # With the repairs of the next start
    after = db.get_pokemon(opened["individual_id"])
    assert (after["gift_id"], after["gift_from"]) == (gift()["id"], "Oura")
    assert after != before or db.get_main_pokemon() == after
    assert not MARKS & db.get_pokemon("abc").keys()


def test_the_note_of_a_gift_is_kept_for_the_pc(db, open_save):
    opened = save_gift(gift())["individual_id"]
    save_gift({**gift(gift_id="another"), "note": None})
    db = open_save(db.db_path)
    details = PcData()._details(opened)["gift"]
    assert details == {"id": gift()["id"], "from": "Oura", "note": gift()["note"]}
    assert db.get_gift_note("another") == db.get_gift_note("unknown") == ""
    # From before notes were saved, or not a text
    for row in ({}, {"gift_note": ["<b>"]}, "nothing"):
        db.execute(
            "UPDATE pokemon_history SET data = ? WHERE individual_id = 'gift-claim:another'",
            (db._obfuscate(row),),
        )
        assert db.get_gift_note("another") == "", row


def test_an_older_ankimon_does_not_take_the_mark_away(db, open_save):
    """It drops what it doesn't know from the active Pokémon."""
    opened = save_gift(gift())["individual_id"]
    released = save_gift(gift(gift_id="another"))["individual_id"]
    before = db.get_pokemon(opened)
    PcData()._release(released)
    db.execute(
        "UPDATE captured_pokemon SET data = ? WHERE individual_id = ?",
        (db._obfuscate(_without_mark(before)), opened),
    )
    db._get_connection().commit()
    assert not MARKS & db.get_pokemon(opened).keys()
    db = open_save(db.db_path)
    assert db.get_pokemon(opened) == before
    assert not MARKS & db.get_pokemon("abc").keys() and db.get_pokemon_count() == 2


def test_the_active_pokemon_does_not_pass_the_mark_on(db, monkeypatch):
    """One object stands for whichever Pokémon is active."""
    monkeypatch.setattr(db, "is_migrated", lambda: True)
    opened, mark = save_gift(gift())["individual_id"], (gift()["id"], "Oura")
    active, _empty = update_main_pokemon()
    for individual_id, mark in ((opened, mark), ("abc", (None, None)), (opened, mark)):
        db.set_main_pokemon(individual_id)
        update_main_pokemon(active)
        assert (active.gift_id, active.gift_from) == mark
        active.update_stats(xp=3)  # A battle changes the same Pokémon.
        active.update_stats(**active.to_dict())  # So does a vitamin.
        assert (active.gift_id, active.gift_from) == mark
        save_main_pokemon(active)
    assert not MARKS & db.get_pokemon("abc").keys()


@pytest.mark.parametrize(
    ("giver", "why"),
    [
        ("Oura\u202e", "Oura gave you this one to keep, so it can't be traded."),
        ("", "You got this gift to keep, so it can't be traded."),
        ({}, "You got this gift to keep, so it can't be traded."),
    ],
)
def test_the_giver_decides_whether_a_gift_can_be_traded(db, open_save, giver, why):
    given = {
        said: save_gift({**gift(gift_id=f"gift-{n}"), "from": giver, "tradable": said})
        for n, said in enumerate((True, None, "no", False))
    }
    assert "tradable" not in gift()  # An older server says nothing about it.
    given["nothing"] = save_gift({**gift(gift_id="older"), "from": giver})
    db = open_save(db.db_path)
    for said, pokemon in given.items():
        record = db.get_pokemon(pokemon["individual_id"])
        assert why_not_traded(record) == (why if said is False else ""), said
    # A Pokémon that was never a gift, and a gift whose row is gone or can't be read
    assert why_not_traded({}) == why_not_traded({"gift_from": "Oura"}) == ""
    assert why_not_traded({"gift_id": "unknown"}) == ""
    db.execute("UPDATE pokemon_history SET data = ?", (db._obfuscate("nothing"),))
    assert why_not_traded({"gift_id": "gift-3"}) == ""


# ---------------- Saving it once ----------------
def test_a_gift_is_opened_once(db, open_save):
    events.enable()
    try:
        opened = save_gift(gift(shiny=True))
        assert [e["type"] for e in events.drain()].count("gift") == 1
        assert reason(save_gift, gift()) == "opened"
        assert "gift" not in [e["type"] for e in events.drain()]
    finally:
        events.disable()
    assert 172 in db.get_caught_ids()
    db = open_save(db.db_path)
    assert reason(save_gift, gift()) == "opened"
    assert db.get_pokemon_count() == 2 and db.get_pokemon(opened["individual_id"])
    # Another gift is a different one, even with the same Pokémon.
    save_gift(gift(gift_id="another"))
    assert db.get_pokemon_count() == 3


def test_a_released_or_traded_gift_does_not_come_back(db):
    released = save_gift(gift())["individual_id"]
    traded = save_gift(gift(gift_id="another"))["individual_id"]
    PcData()._release(released)
    db.replace_pokemon({"individual_id": "new", "name": "mew", "id": 151}, traded)
    for gift_id in (gift()["id"], "another"):
        assert reason(save_gift, gift(gift_id=gift_id)) == "opened"
    assert {mon["individual_id"] for mon in db.get_all_pokemon()} == {"abc", "new"}
    # The release still has its own row.
    assert history(db) == [f"gift-claim:{gift()['id']}", "gift-claim:another", released]


@pytest.mark.parametrize("step", ["_carry_locks_and_gift", "_carry_rest_clock"])
def test_a_failed_save_leaves_neither_half(db, monkeypatch, step):
    def fail(*_args):
        raise RuntimeError("power cut")

    with monkeypatch.context() as patch:
        patch.setattr(db, step, fail)
        with pytest.raises(RuntimeError):
            save_gift(gift())
    assert history(db) == [] and db.get_pokemon_count() == 1
    db.set_user_data("rate_this", True)  # The next commit must not save a leftover.
    assert history(db) == []
    save_gift(gift())
    assert len(history(db)) == 1 and db.get_pokemon_count() == 2


def test_a_crash_before_the_commit_leaves_neither_half(db):
    """Another connection sees nothing until both halves are there."""
    seen = []
    write = db._carry_rest_clock

    def look(cursor, pokemon):
        with sqlite3.connect(db.db_path) as other:
            seen.append(other.execute(HISTORY).fetchall())
        return write(cursor, pokemon)

    db._carry_rest_clock = look
    save_gift(gift())
    assert seen == [[]] and len(history(db)) == 1


def test_a_running_replay_or_another_save_stops_it(db, open_save, tmp_path):
    before = db.identity_token()
    with mobile_sync_guard():
        assert reason(claim_id, CODE) == "busy"
        assert reason(save_gift, gift()) == "busy"
    other = open_save(tmp_path / "other.db")
    assert reason(save_gift, gift(), expected_db_identity=before) == "save_changed"
    assert history(other) == []
    save_gift(gift(), expected_db_identity=other.identity_token())


def test_nothing_takes_the_claim_for_a_pokemon(db, open_save):
    """What reads pokemon_history, after the gift itself was traded away."""
    traded = save_gift(gift())["individual_id"]
    db.replace_pokemon({"individual_id": "new", "name": "mew", "id": 151}, traded)
    before = db.get_caught_ids(), db.get_seen_ids()
    db = open_save(db.db_path)  # Reconciles the lists with the history.
    assert (db.get_caught_ids(), db.get_seen_ids()) == before
    caught, _seen = caught_and_seen(db)
    assert caught == {133, 151, 172}
    defeated = db.execute(
        "SELECT SUM(CAST(json_extract(data, '$.pokemon_defeated') AS INTEGER)) "
        "FROM pokemon_history"
    )
    assert defeated.fetchone()[0] is None


def test_a_second_computer_with_the_same_save(open_save, tmp_path):
    """AnkiSync takes both the claim and who made it along."""
    media = tmp_path / "collection.media"
    media.mkdir()
    peers = []
    for name in ("one", "two"):
        (tmp_path / name).mkdir()
        peers.append(
            SyncStore(
                tmp_path / name / "ankimon.db",
                media,
                name,
                pairing_seed=lambda *, create: bytes(32),
            )
        )
        db = open_save(peers[-1].target)
        db.save_main_pokemon(
            {"individual_id": "abc", "name": "eevee", "id": 133, "level": 5}
        )
        db.close()
    one, two = peers
    two.join(one.create())
    view = two.inspect()
    two.choose(view, view.heads[0].id)
    boot(two)

    db = open_save(one.target)
    claim = claim_id(CODE)
    opened = save_gift(gift())
    db.close()
    assert one.publish()

    assert two.receive_at_startup().caught == 2
    db = open_save(two.target)
    assert claim_id(CODE) == claim
    assert reason(save_gift, gift()) == "opened"
    assert db.get_pokemon(opened["individual_id"]) == opened


def boot(peer):
    """Install the save that was chosen, which happens at the next start."""
    run_headless(
        "from Ankimon.save_import import commit_pending_import\n"
        "assert commit_pending_import(Path(sys.argv[1]))",
        peer.target,
    )


def run_headless(code, *args):
    setup = (
        "import sys\nfrom pathlib import Path\n"
        "sys.modules.update(aqt=None, PyQt6=None)\n"
        "from harness.bootstrap import bootstrap\nbootstrap(sys.argv[2])\n"
    )
    folder = args[0].parent if args else ""
    done = subprocess.run(
        [sys.executable, "-c", setup + code, *map(str, args), str(folder)],
        cwd=ROOT,
        text=True,
        capture_output=True,
        timeout=60,
    )
    assert done.returncode == 0, done.stderr


def test_it_needs_no_anki_and_no_qt(tmp_path):
    run_headless(
        "from Ankimon.functions.gift_codes import read_code\n"
        f"assert read_code('K7QM-2XPD-9RTA') == '{CODE}'",
        tmp_path / "ankimon.db",
    )
