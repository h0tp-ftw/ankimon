"""What the Pokémon PC shows and saves (#1359), on a real database and without Qt."""

import json
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from Ankimon.ankimon_pc_web import pc_data
from Ankimon.business import calculate_cp_from_dict
from Ankimon.events import events
from Ankimon.functions import friendship_evolution
from Ankimon.functions.pokedex_functions import search_pokedex
from Ankimon.pyobj.database_manager import AnkimonDB
from Ankimon.services import services

NO_ANIMATIONS = "gui.pc_disable_animations"
SIX = ("hp", "atk", "def", "spa", "spd", "spe")
EMBER = ["flamethrower", "airslash", "slash", "dragonbreath"]


class PC(pc_data.PcData):
    """PcData with short ways to fill the save and to ask."""

    def __init__(self):
        super().__init__(describe_item={"leftovers": "Restores HP."}.get)
        self.whole_reads = 0

    def _saved_texts(self, ids=None):
        self.whole_reads += ids is None
        return super()._saved_texts(ids)

    def add(self, species, key=None, main=False, **fields):
        """Save a Pokémon as a catch does, and return its id."""
        key = key or species
        record = {
            "individual_id": key,
            "id": search_pokedex(species, "actual_id")
            or search_pokedex(species, "num"),
            "name": species,
            "level": 20,
            "type": search_pokedex(species, "types"),
            "base_stats": search_pokedex(species, "baseStats"),
            "ability": search_pokedex(species, "abilities")["0"],
            "iv": dict.fromkeys(SIX, 15),
            "ev": dict.fromkeys(SIX, 0),
            "attacks": ["tackle"],
            "nature": "hardy",
            "gender": "M",
            "shiny": False,
            "growth_rate": "medium",
            "captured_date": "2026-01-01 10:00:00",
            "tier": "Normal",
            **fields,
        }
        (services.db.save_main_pokemon if main else services.db.save_pokemon)(record)
        return key

    def ask(self, **query):
        answer = self.box(json.dumps(query))
        assert answer["ok"], answer
        return answer

    def ids(self, **query):
        return [mon["id"] for mon in self.ask(**query)["pokemon"]]

    def tile(self, key):
        return next(mon for mon in self.ask()["pokemon"] if mon["id"] == key)


def saved(key):
    return services.db.get_pokemon(key)


@pytest.fixture
def settings(monkeypatch):
    values = {"battle.auto_move_replacement": True, "misc.language": 9}
    fake = SimpleNamespace(
        get=lambda key, default=None: values.get(key, default),
        set=values.__setitem__,
        values=values,
    )
    monkeypatch.setattr(services, "settings", fake)
    return values


@pytest.fixture
def pc(tmp_path, monkeypatch, settings):
    db = AnkimonDB(db_path=tmp_path / "pc.db")
    translator = SimpleNamespace(translate=lambda key, **_values: f"<{key}>")
    log = SimpleNamespace(
        lines=[], log=lambda level, text: log.lines.append((level, text))
    )
    monkeypatch.setattr(services, "db", db)
    monkeypatch.setattr(services, "main_pokemon", None)
    monkeypatch.setattr(services, "translator", translator)
    monkeypatch.setattr(services, "logger", log)
    yield PC()
    db.close()


@pytest.fixture
def at(monkeypatch):
    """Set the clock that decides evolutions."""

    def set_hour(hour):
        now = datetime(2026, 12, 24, hour, 22)
        monkeypatch.setattr(friendship_evolution, "_now_in_configured_tz", lambda: now)
        monkeypatch.setattr(pc_data, "_now_in_configured_tz", lambda: now)

    return set_hour


# ---------------- Boxes ----------------
def test_boxes_are_sorted_by_cp_and_equal_ones_by_date(pc):
    pc.add("pidgey", "old", captured_date="2026-01-01 10:00:00")
    pc.add("pidgey", "new", captured_date="2026-02-01 10:00:00")
    pc.add("pidgey", "same-second", captured_date="2026-02-01 10:00:00")
    pc.add("mewtwo", level=100)

    page = pc.ask(size=3)
    assert [mon["id"] for mon in page["pokemon"]] == ["mewtwo", "same-second", "new"]
    assert (page["total"], page["shown"], page["box"], page["boxes"]) == (4, 4, 0, 2)
    cp = calculate_cp_from_dict(saved("mewtwo"))
    assert page["pokemon"][0]["v"] == f"{cp:,}" and cp > 1000
    # A box that is gone after a filter becomes the last one, and none is one empty box.
    assert pc.ask(size=3, box=9)["box"] == 1
    assert pc.ask(search="nobody")["boxes"] == 1
    assert pc.ids(size=3, show="old") == ["old"]
    assert pc.ids(size=3, search="mew", show="old") == ["mewtwo"]


@pytest.mark.parametrize(
    "sort, highest, value",
    [
        ("date", "b", None),
        ("level", "a", None),
        ("name", "a", None),  # Pidgey after Eevee
        ("id", "b", None),
        ("friendship", "b", "1,200"),
        ("iv", "a", "186"),
        ("ev", "b", "510"),
        ("hp", "b", "96"),
        ("atk", "a", "53"),
        ("def", "a", "49"),
        ("spa", "a", "45"),
        ("spd", "b", "67"),
        ("spe", "a", "62"),
    ],
)
def test_every_order(pc, sort, highest, value):
    pc.add("pidgey", "a", level=40, iv=dict.fromkeys(SIX, 31), friendship=70)
    evs = dict(zip(SIX, (252, 0, 0, 6, 252, 0)))
    later = "2026-03-01 10:00:00"
    pc.add("eevee", "b", level=30, ev=evs, friendship=1200, captured_date=later)

    lowest = {"a": "b", "b": "a"}[highest]
    page = pc.ask(sort=sort)
    assert [mon["id"] for mon in page["pokemon"]] == [highest, lowest]
    assert page["pokemon"][0]["v"] == value
    assert pc.ids(sort=sort, descending=False) == [lowest, highest]


@pytest.mark.parametrize(
    "language, text, found",
    [
        (9, "emb", ["ember"]),  # Nickname
        (9, "charizard", ["ember"]),
        (6, "glurak", ["ember"]),  # German
        (6, "charizard", ["ember"]),
        (9, "006", ["ember"]),
        (9, "#6", ["ember"]),
        (9, "60", []),
        (9, "flabebe", ["flabebe"]),
        (9, "FLABÉBÉ", ["flabebe"]),
        (9, "mr mime", ["mrmime"]),
        (9, "%", []),
        (9, "_", []),
        (9, "  ", ["ember", "mrmime", "flabebe"]),
    ],
)
def test_search(pc, settings, language, text, found):
    settings["misc.language"] = language
    pc.add("charizard", "ember", nickname="Ember")
    pc.add("mrmime")
    pc.add("flabebe")
    assert pc.ids(search=text) == found


def test_a_form_counts_for_the_generation_of_its_species(pc):
    for species in (
        "charizardmegax",
        "raichualola",
        "meowthgalar",
        "taurospaldeablaze",
    ):
        pc.add(species)
    pc.add("wooper")
    assert len(pc.ids(gen=1)) == 4 and pc.ids(gen=2) == ["wooper"]
    assert pc.ids(gen=7) == pc.ids(gen=8) == pc.ids(gen=9) == []


def test_a_form_that_its_name_leaves_out_is_shown(pc):
    for key, name in (("wash", ""), ("saved", "Rotom"), ("named", "Buzz")):
        pc.add("rotomwash", key, nickname=name)
    shown = {mon["id"]: mon["n"] for mon in pc.ask()["pokemon"]}
    assert shown == {"wash": "Wash Rotom", "saved": "Wash Rotom", "named": "Buzz"}
    named = pc.details("named")
    assert (named["nickname"], named["species"]) == ("Buzz", "Wash Rotom")
    assert len(named["text"]) > 20
    assert set(pc.ids(search="wash")) == set(shown)


def test_the_other_filters(pc):
    pc.add("walkingwake", tier="Paradox, Legendary")
    pc.add("charizard", is_favorite=True, shiny=True)
    pc.add("pidgey", held_item="leftovers")
    assert pc.ids(tier="Paradox") == pc.ids(tier="Legendary") == ["walkingwake"]
    assert pc.ids(type="Flying") == ["charizard", "pidgey"]
    assert pc.ids(type="Flying", holding=True) == ["pidgey"]
    assert pc.ids(favorite=True) == pc.ids(shiny=True) == ["charizard"]
    assert pc.ids(gift=True) == [] and pc.ask()["gifts"] is False
    pc.add("eevee", gift_id="one", is_favorite=True)
    assert pc.ids(gift=True) == pc.ids(gift=True, favorite=True) == ["eevee"]
    # Another filter can hide a gift that the player has.
    answer = pc.ask(gift=True, shiny=True)
    assert (answer["shown"], answer["gifts"]) == (0, True)


def test_a_gift_is_marked_and_kept(pc):
    pc.add("pikachu", gift_id="one", gift_from="Oura")
    for claim in (
        {"individual_id": "gift-claim:one", "gift_note": "<b>Thanks</b>"},
        {"individual_id": "gift-claim:two", "gift_tradable": False},
    ):
        services.db.execute(
            "INSERT INTO pokemon_history (individual_id, data) VALUES (?, ?)",
            (claim["individual_id"], services.db._obfuscate(claim)),
        )
    pc.add("eevee", gift_id="two", shiny=True)
    pc.add("snorlax")
    marks = {mon["id"]: (mon.get("s"), mon.get("g")) for mon in pc.ask()["pokemon"]}
    assert marks == {
        "pikachu": (None, {"from": "Oura", "note": "<b>Thanks</b>"}),
        "eevee": (1, {"from": "", "note": ""}),
        "snorlax": (None, None),
    }
    pikachu, eevee = pc.details("pikachu"), pc.details("eevee")
    assert pikachu["gift"] == {"id": "one", "from": "Oura", "note": "<b>Thanks</b>"}
    assert eevee["gift"] == {"id": "two", "from": "", "note": ""}
    # Only the giver of Eevee said no to trading it.
    assert pikachu["kept"] == "" and pc.tradable("pikachu") and pc.tradable("snorlax")
    assert eevee["kept"] == "You got this gift to keep, so it can't be traded."
    with pytest.raises(pc_data.Refused, match=eevee["kept"]):
        pc.tradable("eevee")
    assert pc.rename("pikachu", "Buzz")["ok"] and pc.release("pikachu")["ok"]


def test_a_note_that_cannot_be_read_does_not_keep_the_box_shut(pc, monkeypatch):
    pc.add("pikachu", gift_id="one", gift_from="Oura")
    pc.add("snorlax")
    broken = MagicMock(side_effect=ValueError)
    monkeypatch.setattr(services.db, "get_gift_note", broken)
    monkeypatch.setattr(services, "logger", MagicMock())
    assert pc.tile("pikachu")["g"] == {"from": "Oura", "note": ""}
    assert pc.details("pikachu")["gift"]["from"] == "Oura"
    assert broken.call_count == 2 and len(pc.ids()) == 2


def test_marks_on_a_tile(pc):
    pc.add("pikachu", friendship=90)
    pc.add("snorlax", friendship=90, is_favorite=True)
    pikachu, snorlax = pc.tile("pikachu"), pc.tile("snorlax")
    # The first of two with the same friendship is the best friend.
    assert pikachu["bff"] == 1 and "bff" not in snorlax
    assert snorlax["fav"] == 1
    assert not {"s", "fav"} & pikachu.keys()


@pytest.mark.parametrize(
    "species, fields, hour, mark",
    [
        ("charmander", {"level": 16}, 12, "ready"),
        ("charmander", {"level": 15}, 12, None),
        ("charmander", {"level": 16, "everstone": True}, 12, None),
        ("golbat", {"friendship": 160}, 12, "ready"),
        ("riolu", {"friendship": 160}, 22, "day"),
        ("riolu", {"friendship": 160, "held_item": "everstone"}, 22, None),
        ("rockruff", {"level": 25, "ability": "Own Tempo"}, 12, "evening"),
        ("rockruff", {"level": 25, "ability": "Own Tempo"}, 17, "ready"),
        # Its nature, which the old window left out, decides what it becomes.
        ("toxel", {"level": 30, "nature": "timid"}, 12, "ready"),
    ],
)
def test_evolution_mark(pc, settings, at, species, fields, hour, mark):
    at(hour)
    pc.add(species, **fields)
    assert pc.tile(species).get("evo") == mark
    settings["evolution.friendship_time_enabled"] = False
    by_level = mark == "ready" and "friendship" not in fields
    assert pc.tile(species).get("evo") == (mark if by_level else None)
    assert pc.ask()["clock"]["time"]  # Evolutions by level can still depend on it.


def test_a_damaged_record_does_not_break_the_box(pc):
    pc.add("pidgey")
    pc.add(
        "charizard",
        "odd",
        level="38",
        iv=None,
        ev=[1, 2],
        nature=None,
        base_stats="none",
        type=None,
        friendship=float("inf"),
        attacks={"a": 1},
        gender=7,
        captured_date=None,
    )
    conn = services.db._get_connection()
    for key, text in (("text", "not json"), ("list", "[]"), ("nameless", '{"id": 6}')):
        # The table can't index text that isn't JSON, so stand in for one of those.
        data = json.dumps(text) if key == "text" else text
        conn.execute("INSERT INTO captured_pokemon VALUES (?, 0, ?)", (key, data))
    conn.commit()

    page = pc.ask()
    assert [mon["id"] for mon in page["pokemon"]] == ["odd", "pidgey"]
    assert page["total"] == 2
    odd = pc.details("odd")
    assert (odd["ok"], odd["level"], odd["moves"], odd["gender"]) == (True, 38, [], "N")
    assert odd["types"][0]["t"] == "Fire" and odd["stats"][0]["iv"] == 0
    assert pc.details("nameless")["ok"] is False


def test_the_collection_is_read_once(pc):
    """A refresh after each gameplay event must stay cheap with 16,000 Pokémon."""
    for level in range(1, 8):
        pc.add("pidgey", f"p{level}", level=level)
    assert pc.ids(sort="level", size=2) == ["p7", "p6"]

    # What the open box shows is read again, and moves to its new place.
    services.db.save_pokemon({**saved("p6"), "level": 50})
    page = pc.ask(sort="level", size=2)
    assert [(mon["id"], mon["l"]) for mon in page["pokemon"]] == [("p6", 50), ("p7", 7)]
    pc.set_favorite("p1", True)
    assert pc.ids(favorite=True) == ["p1"]
    pc.release("p2")
    assert pc.ask()["total"] == 6
    assert pc.whole_reads == 1

    pc.add("mewtwo")  # A catch
    assert "mewtwo" in pc.ids()
    assert pc.whole_reads == 2
    # A trade puts another Pokémon in the same row, so the number stays the same.
    services.db.replace_pokemon({**saved("mewtwo"), "individual_id": "mew"}, "mewtwo")
    assert "mew" in pc.ids() and "mewtwo" not in pc.ids()
    pc.forget()
    pc.ids()
    assert pc.whole_reads == 4


def test_a_change_to_a_pokemon_in_another_box_counts(pc, monkeypatch):
    """The Bag, XP Share and battles change Pokémon that aren't on screen."""
    for n in range(4):
        pc.add("pidgey", f"p{n}", level=20 + n)
    first = {"sort": "level", "size": 2}
    assert pc.ids(**first) == ["p3", "p2"] and pc.ids(holding=True) == []
    services.db.save_pokemon({**saved("p0"), "level": 90, "held_item": "leftovers"})
    read = []
    entry = pc._entry
    monkeypatch.setattr(
        pc, "_entry", lambda *args: read.append(args[1]) or entry(*args)
    )
    pc.recheck()
    assert pc.ids(holding=True) == ["p0"]
    assert set(read) == {"p0"}, "Pokémon without a change were worked out again"
    assert pc.ids(**first) == ["p0", "p3"]


def test_a_paused_replay_is_not_waited_for(pc):
    """It keeps the database locked until the player goes on, for which Anki must run."""
    from Ankimon.functions.mobile_sync import _mobile_sync_lock

    pc.add("snorlax")
    with _mobile_sync_lock:
        answer = pc.set_favorite("snorlax", True)
    assert not answer["ok"] and "Mobile battles" in answer["message"]
    assert not saved("snorlax").get("is_favorite")
    assert pc.set_favorite("snorlax", True)["ok"]


def test_the_switch_for_animations_is_refused_while_it_can_not_be_saved(pc, settings):
    from Ankimon.functions.mobile_sync import _mobile_sync_lock

    with _mobile_sync_lock:
        answer = pc.disable_animations(True)
    assert not answer["ok"] and "Mobile battles" in answer["message"]
    assert NO_ANIMATIONS not in settings and pc.ask()["still"] is False
    assert pc.disable_animations(True) == {"ok": True}
    assert settings[NO_ANIMATIONS] is True and pc.ask()["still"] is True


# ---------------- Details ----------------
def test_details(pc, settings, at):
    at(12)
    settings["gui.gif_in_collection"] = False
    pc.add(
        "charizard",
        "ember",
        level=38,
        nickname="Ember",
        nature="adamant",
        ability="Blaze",
        attacks=EMBER,
        locked_moves=["slash"],
        last_auto_moves={"before": ["growl", *EMBER[1:]], "after": EMBER},
        iv=dict.fromkeys(SIX, 31),
        friendship=140,
        xp=120,
        pokemon_defeated=212,
        held_item="leftovers",
        shiny=True,
        main=True,
    )
    mon = pc.details("ember")
    expected = {
        "ok": True,
        "id": "ember",
        "name": "Ember",
        "nickname": "Ember",
        "species": "Charizard",
        "number": "006",
        "shiny": True,
        "gift": None,
        "kept": "",
        "gender": "M",
        "types": [{"t": "Fire", "n": "Fire"}, {"t": "Flying", "n": "Flying"}],
        "level": 38,
        "cp": calculate_cp_from_dict(saved("ember")),
        "cp100": calculate_cp_from_dict({**saved("ember"), "level": 100}),
        "main": True,
        "favorite": False,
        "locks": True,
        "last_change": {"learned": ["Flamethrower"], "forgotten": ["Growl"]},
        "friendship": {"now": 140, "goal": None},
        "ability": {
            "n": "Blaze",
            "text": "Powers up Fire-type moves when HP is low.",
        },
        "nature": {"n": "Adamant"},
        "caught": "2026-01-01 10:00:00",
        "defeated": 212,
        "evolution": None,
    }
    assert {key: mon[key] for key in expected} == expected
    assert mon["xp"]["now"] == 120 and mon["xp"]["need"] > 1000
    assert mon["held"]["n"] == "Leftovers"
    assert mon["sprite"].endswith(".png")
    assert [stat["k"] for stat in mon["stats"]] == list(SIX)
    assert [stat["nature"] for stat in mon["stats"]] == [0, 1, 0, -1, 0, 0]
    hp = {"k": "hp", "n": "HP", "value": 119, "iv": 31, "ev": 0, "nature": 0}
    assert mon["stats"][0] == hp
    assert [move["locked"] for move in mon["moves"]] == [False, False, True, False]
    assert mon["moves"][1] == {
        "m": "airslash",
        "id": "airslash",
        "n": "Air Slash",
        "t": "Flying",
        "tn": "Flying",
        "class": "Special",
        "power": 75,
        "accuracy": 95,
        "pp": 15,
        "text": "30% chance to make the target flinch.",
        "locked": False,
    }
    # Always the same entry, in one line.
    assert mon["text"] == pc.details("ember")["text"] and "\n" not in mon["text"]
    json.dumps(mon)


def test_details_name_what_is_unusual(pc, settings):
    pc.add(
        "raichualola", "old", nickname="Alolan Raichu", attacks=["swordsdance", "nope"]
    )
    pc.add("lycanrocdusk", capture_date="2026-05-01 10:00:00", captured_date=None)
    raichu = pc.details("old")
    # The nickname that every catch gets isn't one.
    assert (raichu["name"], raichu["nickname"]) == ("Alolan Raichu", "")
    assert raichu["number"] == "026" and raichu["text"]
    dance, unknown = raichu["moves"]
    assert (dance["power"], dance["accuracy"]) == (None, None)  # It never misses.
    assert (unknown["n"], unknown["t"], unknown["pp"]) == ("Nope", "Normal", 0)
    assert pc.details("lycanrocdusk")["caught"] == "2026-05-01 10:00:00"  # By trade
    assert pc.details("gone") == {"ok": False, "message": pc_data.GONE}

    settings["misc.language"] = 6  # German
    pc.forget()
    raichu = pc.details("old")
    assert raichu["name"] == "Alola-Raichu"
    assert raichu["moves"][0]["n"] == "Schwerttanz"
    assert raichu["stats"][1]["n"] == "Angriff"
    assert raichu["ability"]["text"] != ""
    settings["misc.language"] = 13  # It has no Pokédex entries, so they are in English.
    assert pc.details("old")["text"]


def test_details_show_the_evolutions(pc, settings, at):
    at(12)
    pc.add("riolu", friendship=160)
    pc.add("golbat", friendship=100, everstone=True, held_item="everstone")
    riolu, golbat = pc.details("riolu"), pc.details("golbat")
    assert riolu["friendship"] == {"now": 160, "goal": 160}
    (route,) = riolu["evolution"]["routes"]
    assert riolu["evolution"]["ready_id"] == route["id"] and route["n"] == "Lucario"
    assert route["ready"] and route["now"] and route["sprite"]
    assert [need["met"] for need in route["needs"]] == [True, True]
    assert golbat["evolution"]["ready_id"] is None
    assert "Everstone" in golbat["evolution"]["status"]
    assert pc.possible_evolution("riolu", 448) == (447, None)
    with pytest.raises(pc_data.Refused, match="can't evolve right now"):
        pc.possible_evolution("riolu", 169)
    with pytest.raises(pc_data.Refused, match="Everstone"):
        pc.possible_evolution("golbat", 169)
    settings["evolution.friendship_time_enabled"] = False
    assert pc.details("riolu")["friendship"]["goal"] is None


def test_every_earlier_stage_is_found():
    """A name such as Flabébé has an accent, and its key has none."""
    dex = pc_data._load_pokedex_cache()
    lost = [
        name
        for name, entry in dex.items()
        if entry.get("prevo") and pc_data._letters(entry["prevo"]) not in dex
    ]
    assert lost == []


def test_the_tree_hides_what_the_ankidex_hides(pc, settings):
    """2 for caught, 1 for met and 0 for neither, for later and for earlier stages."""
    pc.add("dartrix")
    services.db.mark_as_caught(722)  # Rowlet, which was released since
    services.db._append_pokedex_ids({"pokedex_seen": (724,)})

    def tree():
        evolution = pc.details("dartrix")["evolution"]
        return (
            [(stage["n"], stage["type"], stage["dex"]) for stage in evolution["line"]],
            [(route["n"], route["dex"]) for route in evolution["routes"]],
            evolution["colors"],
        )

    rowlet = [("Rowlet", "Grass", 2)]
    assert tree() == (rowlet, [("Decidueye", 1), ("Hisuian Decidueye", 0)], True)
    pc.add("decidueyehisui")
    settings["gui.ankidex_type_colors"] = False
    pc.recheck()
    assert tree() == (rowlet, [("Decidueye", 1), ("Hisuian Decidueye", 2)], False)
    pc.add("raichu")
    assert pc.details("raichu")["evolution"] is None


@pytest.mark.parametrize("nature", [{}, {"nature": "serious"}])
def test_the_evolution_that_is_shown_is_the_one_that_happens(pc, nature):
    """A Toxel without a nature must not count as a Serious one in only one place."""
    pc.add("toxel", level=30)
    record = saved("toxel")
    del record["nature"]
    services.db.save_pokemon({**record, **nature})
    shown = pc.details("toxel")["evolution"]
    ready = next(route for route in shown["routes"] if route["ready"])
    assert ready["n"].startswith("Toxtricity") and ready["id"] == shown["ready_id"]
    assert pc.possible_evolution("toxel", ready["id"]) == (848, None)


def test_an_item_in_the_bag_makes_its_evolution_possible(pc, at):
    at(23)
    pc.add("eevee", friendship=160)
    pc.add("feebas")

    def possible(key):
        routes = pc.details(key)["evolution"]["routes"]
        return {route["id"]: route["item"] for route in routes if route["now"]}

    def refused(key, target):
        with pytest.raises(pc_data.Refused) as reason:
            pc.possible_evolution(key, target)
        return str(reason.value)

    assert possible("eevee") == {197: None} and possible("feebas") == {}
    assert refused("feebas", 350) == "Feebas can't evolve right now."
    for item in ("prism-scale", "fire-stone"):
        services.db.add_item(item, 1)
    assert possible("eevee") == {197: None, 136: "fire-stone"}
    assert possible("feebas") == {350: "prism-scale"}
    assert pc.possible_evolution("eevee", 136) == (133, "fire-stone")
    assert pc.possible_evolution("feebas", 350) == (349, "prism-scale")
    # The one that was clicked, or none: at noon this Umbreon is an Espeon.
    at(12)
    assert refused("eevee", 197) == "Eevee can't evolve right now."
    services.db.update_item_quantity("prism-scale", -1)
    assert refused("feebas", 350) == "Feebas can't evolve right now."


def test_a_sprite_is_drawn_from_the_whole_record(pc, monkeypatch):
    """The IVs, gender and nature decide where the spots of a Spinda go."""
    drawn = []

    def sprite(_side, _kind, _species, _shiny, _gender, _name, pokemon=None):
        drawn.append(pokemon)
        return "user_files/sprites/spinda.png"

    monkeypatch.setattr(pc_data, "get_sprite_path", sprite)
    pc.add("spinda", nature="hardy", gender="F")
    pc.ask()
    pc.details("spinda")
    assert drawn == [saved("spinda")] * 2


@pytest.mark.parametrize(
    "everywhere, still, kind",
    [(True, None, "gif"), (True, False, "gif"), (True, True, "png"), (False, None, "png")],
)  # fmt: skip
def test_disabled_animations_leave_only_still_sprites(
    pc, settings, monkeypatch, everywhere, still, kind
):
    """In the box, the details and the evolution tree. Other windows keep theirs."""
    settings["gui.gif_in_collection"] = everywhere
    if still is not None:
        settings[NO_ANIMATIONS] = still
    drawn = []

    def sprite(_side, kind, species, *_rest):
        drawn.append((kind, species))
        return "user_files/sprites/any"

    monkeypatch.setattr(pc_data, "get_sprite_path", sprite)
    pc.add("ivysaur")
    pc.ask()
    pc.details("ivysaur")
    assert drawn == [(kind, 2), (kind, 2), (kind, 3), (kind, 1)]
    assert settings["gui.gif_in_collection"] is everywhere


def test_shedinja_has_one_hp(pc):
    pc.add("shedinja", level=50)
    pc.add("sunkern", level=5)
    assert pc.details("shedinja")["stats"][0]["value"] == 1
    assert pc.ids(sort="hp") == ["sunkern", "shedinja"]


# ---------------- Moves ----------------
def test_move_choices(pc):
    pc.add("charmeleon", attacks=["ember", "celebrate"])
    choices = pc.move_choices("charmeleon")
    names = [move["n"] for move in choices["level"]]
    assert names == sorted(names) and {"Celebrate", "Dragon Breath", "Ember"} <= {
        *names
    }
    assert choices["tms"] == [] and "from any TM you own" in choices["tm_note"]

    services.db.add_item("swordsdance", 1, {"type": "TM"})
    services.db.add_item("surf", 1, {"type": "TM"})  # Not for Charmeleon
    choices = pc.move_choices("charmeleon")
    assert [move["id"] for move in choices["tms"]] == ["swordsdance"]
    assert choices["tm_note"] == ""
    pc.add("magikarp", "ditto", id=132, name="ditto")
    assert (
        pc.move_choices("ditto")["tm_note"] == "Ditto can't learn any moves from TMs."
    )
    # Older versions saved the list with a Pokémon that the bundled data doesn't have.
    pc.add("pidgey", "old", name="unknown", all_attacks=["surf"], attacks=["growl"])
    assert [m["id"] for m in pc.move_choices("old")["level"]] == ["growl", "surf"]


def test_a_taught_move_is_locked_and_keeps_newer_progress(pc):
    pc.add("charmeleon", attacks=["ember", "growl"], main=True)
    live = services.main_pokemon = SimpleNamespace(
        individual_id="charmeleon", attacks=["ember", "growl"]
    )
    pc.ids()
    # A review earned a level while the page was open.
    services.db.save_pokemon({**saved("charmeleon"), "level": 26, "xp": 7})

    events.enable()
    try:
        answer = pc.teach_move("charmeleon", 1, "dragonbreath", '["ember", "growl"]')
        emitted = [event["type"] for event in events.drain()]
    finally:
        events.disable()

    assert answer["message"] == "Charmeleon forgot Growl and learned Dragon Breath."
    shown = [(m["m"], m["locked"]) for m in answer["details"]["moves"]]
    assert shown == [("ember", False), ("dragonbreath", True)]
    record = saved("charmeleon")
    assert record["attacks"] == live.attacks == ["ember", "dragonbreath"]
    assert record["locked_moves"] == ["dragonbreath"]
    assert (record["level"], record["xp"]) == (26, 7)
    assert "moves_changed" in emitted

    # Any slot beyond the known moves is a free one.
    answer = pc.teach_move("charmeleon", -1, "scratch", json.dumps(live.attacks))
    assert answer["message"] == "Charmeleon learned Scratch."
    services.db.add_item("swordsdance", 1, {"type": "TM"})
    pc.teach_move("charmeleon", 7, "swordsdance", json.dumps(live.attacks))
    locked = saved("charmeleon")["locked_moves"]
    assert locked == ["dragonbreath", "scratch", "swordsdance"]
    assert services.db.get_item("swordsdance")["quantity"] == 1  # TMs are kept.


@pytest.mark.parametrize(
    "slot, move, expected, reason",
    [
        (0, "airslash", EMBER, "already knows Air Slash"),
        (0, "Air Slash", EMBER, "already knows Air Slash"),
        (-1, "growl", EMBER, "already knows four moves"),
        (0, "surf", EMBER, "can't learn Surf"),
        (0, "swordsdance", EMBER, "don't own a TM"),
        (0, "growl", EMBER[::-1], "have changed in the meantime"),
    ],
)
def test_moves_that_cannot_be_taught(pc, slot, move, expected, reason):
    pc.add("charizard", level=60, attacks=EMBER)
    before = saved("charizard")
    answer = pc.teach_move("charizard", slot, move, json.dumps(expected))
    assert answer["ok"] is False and reason in answer["message"]
    # The page gets what is saved, so that it can show that instead.
    assert [m["m"] for m in answer["details"]["moves"]] == EMBER
    assert saved("charizard") == before


def test_a_released_pokemon_does_not_come_back(pc):
    pc.add("charizard", attacks=EMBER)
    pc.ids()
    services.db.delete_pokemon("charizard")
    for answer in (
        pc.teach_move("charizard", 0, "growl", json.dumps(EMBER)),
        pc.rename("charizard", "Ember"),
        pc.take_item("charizard"),
        pc.release("charizard"),
    ):
        assert answer == {"ok": False, "message": pc_data.GONE, "details": None}
    assert saved("charizard") is None


def test_teaching_keeps_the_moves_beside_a_broken_one(pc):
    pc.add("snorlax", level=60, attacks=["bodyslam", None, "rest", "crunch"])
    shown = [move["m"] for move in pc.details("snorlax")["moves"]]
    assert shown == ["bodyslam", "rest", "crunch"]
    assert pc.teach_move("snorlax", -1, "tackle", json.dumps(shown))["ok"]
    assert saved("snorlax")["attacks"] == [*shown, "tackle"]


def test_forget_and_lock(pc):
    pc.add("charizard", attacks=["slash", "growl"], locked_moves=["growl"])
    answer = pc.lock_move("charizard", "slash", True)
    assert answer["ok"] and saved("charizard")["locked_moves"] == ["growl", "slash"]
    answer = pc.forget_move("charizard", 1, '["slash", "growl"]')
    assert answer["message"] == "Charizard forgot Growl."
    assert saved("charizard")["attacks"] == saved("charizard")["locked_moves"]
    answer = pc.forget_move("charizard", 0, '["slash"]')
    assert answer["message"] == "Charizard can't forget its only move."
    assert pc.lock_move("charizard", "growl", True)["ok"] is False
    pc.lock_move("charizard", "slash", False)
    assert saved("charizard")["locked_moves"] == []


def test_take_back(pc):
    before = ["sleeppowder", "slash"]
    after = ["growl", "slash"]
    change = {"before": before, "after": after}
    pc.add("ivysaur", attacks=after, last_auto_moves=change, main=True)
    live = SimpleNamespace(individual_id="ivysaur", attacks=after)
    services.main_pokemon = live
    # The page can show an older change than the one that would be taken back.
    answer = pc.take_back("ivysaur", '["tackle", "slash"]')
    assert not answer["ok"] and answer["details"]["last_change"]
    assert saved("ivysaur")["attacks"] == after
    answer = pc.take_back("ivysaur", json.dumps(after))
    assert answer["message"] == "Ivysaur knows Sleep Powder again."
    assert answer["details"]["last_change"] is None
    assert saved("ivysaur")["attacks"] == live.attacks == before
    assert saved("ivysaur")["locked_moves"] == ["sleeppowder"]
    again = pc.take_back("ivysaur", json.dumps(before))
    assert "can't be taken back" in again["message"]

    # A move that came by itself into a free place
    change = {"before": ["slash"], "after": after}
    pc.add("ivysaur", "two", attacks=after, last_auto_moves=change)
    answer = pc.take_back("two", json.dumps(after))
    assert answer["message"] == "Ivysaur no longer knows Growl."


# ---------------- Name, favorite and item ----------------
def test_rename_and_favorite_reach_the_pokemon_in_battle(pc):
    pc.add("charizard", main=True)
    live = services.main_pokemon = SimpleNamespace(
        individual_id="charizard", nickname="", is_favorite=False
    )
    answer = pc.rename("charizard", "  Ember \n One ")
    assert answer["message"] == "Charizard is now called Ember One."
    assert saved("charizard")["nickname"] == live.nickname == "Ember One"
    assert pc.ids(search="ember") == ["charizard"]
    assert pc.rename("charizard", "Ember One")["message"] == ""
    answer = pc.rename("charizard", "  ")
    assert answer["message"] == "Ember One is now called Charizard."
    assert saved("charizard")["nickname"] == live.nickname == ""
    assert pc.set_favorite("charizard", True)["details"]["favorite"] is True
    assert saved("charizard")["is_favorite"] is live.is_favorite is True


def test_only_items_that_can_be_held_are_offered(pc):
    db = services.db
    held = ["flame-plate", "leftovers", "light-ball", "metal-coat", "x-attack"]
    not_yet = ["focus-sash", "oran-berry"]
    used = ["potion", "poke-ball", "dome-fossil", "fire-stone", "revive", "calcium"]
    others = ["smoke-ball", "shiny-charm", "ability-capsule", "escape-rope"]
    for name in others + used + not_yet + held:
        db.add_item(name, 2)
    db.add_item("thunderbolt", 1, {"type": "TM"})
    items = pc.item_choices()["items"]
    assert [item["item"] for item in items if not item["blocked"]] == held
    assert [item["item"] for item in items if item["blocked"]] == not_yet
    leftovers = next(item for item in items if item["item"] == "leftovers")
    assert (leftovers["n"], leftovers["count"]) == ("Leftovers", 2)
    assert leftovers["text"] == "Restores HP."
    assert items[-1]["blocked"] == "<item_effect_unavailable>"


def test_an_item_counts_in_the_battle_that_is_on(pc, monkeypatch):
    from Ankimon import battle_loop

    pc.add("snorlax", main=True)
    services.db.add_item("leftovers", 1)
    services.main_pokemon = SimpleNamespace(individual_id="snorlax", held_item=None)
    active = SimpleNamespace(item=None)
    state = SimpleNamespace(
        _ankimon_main_individual_id="snorlax", user=SimpleNamespace(active=active)
    )
    monkeypatch.setattr(battle_loop, "_state", SimpleNamespace(new_state=state))
    hud = []
    services.reviewer = SimpleNamespace(refresh_hud=lambda: hud.append(active.item))
    assert pc.give_item("snorlax", "leftovers")["ok"]
    assert active.item == "leftovers"
    assert pc.take_item("snorlax")["ok"]
    assert active.item is None and hud == ["leftovers", None]


def test_give_and_take(pc):
    pc.add("snorlax", locked_moves=["tackle"])
    db = services.db
    for name in ("leftovers", "everstone", "oran-berry"):
        db.add_item(name, 1)
    answer = pc.give_item("snorlax", "leftovers")
    assert answer["message"] == "Snorlax now holds Leftovers."
    assert answer["details"]["held"]["n"] == "Leftovers"
    assert db.get_item("leftovers") is None and pc.ids(holding=True) == ["snorlax"]
    answer = pc.give_item("snorlax", "everstone")
    assert answer["message"] == (
        "Snorlax now holds Everstone. Leftovers is back in your bag."
    )
    assert db.get_item("leftovers")["quantity"] == 1 and saved("snorlax")["everstone"]
    for item, reason in (
        ("oran-berry", "<item_effect_unavailable>"),
        ("eviolite", "There is no Eviolite to give in your bag."),
    ):
        assert pc.give_item("snorlax", item)["message"] == reason
    assert pc.take_item("snorlax")["message"] == "Everstone is back in your bag."
    assert pc.take_item("snorlax")["message"] == "Snorlax doesn't hold an item."
    assert saved("snorlax")["held_item"] is None
    assert saved("snorlax")["locked_moves"] == ["tackle"]


# ---------------- Goodbyes ----------------
def test_release(pc, settings):
    db = services.db
    pc.add("pikachu", main=True)
    pc.add("snorlax", held_item="leftovers", nickname="Naps", pokemon_defeated=3)
    db.save_team([{"individual_id": "pikachu"}, {"individual_id": "snorlax"}])
    settings["trainer.xp_share"] = "snorlax"
    answer = pc.release("snorlax")
    assert answer == {
        "ok": True,
        "message": "Naps was released. Leftovers is back in your bag.",
        "details": None,
    }
    assert saved("snorlax") is None and pc.ids() == []
    assert db.get_item("leftovers")["quantity"] == 1
    assert db.get_team() == [{"individual_id": "pikachu"}]
    assert settings["trainer.xp_share"] is None
    (history,) = db.get_history()
    assert history["name"] == "snorlax" and history["pokemon_defeated"] == 3
    assert history["released_date"]

    answer = pc.release("pikachu")
    assert answer["ok"] is False and "is in battle" in answer["message"]
    assert saved("pikachu") and len(db.get_history()) == 1

    pc.add("eevee")
    settings["trainer.xp_share"] = "pikachu"
    assert pc.release("eevee")["ok"] and settings["trainer.xp_share"] == "pikachu"


def test_a_release_can_reach_the_goal_of_a_wish(pc, settings):
    from Ankimon.functions import item_wishlist

    settings["gui.item_wishlist"] = ["leftovers", "potion"]
    services.db.add_item("leftovers", 1)
    item_wishlist.set_goal("leftovers", 2)
    pc.add("snorlax", held_item="leftovers")
    assert pc.release("snorlax")["ok"]
    assert settings["gui.item_wishlist"] == ["potion"] and item_wishlist.goals() == {}


def test_a_release_that_fails_halfway_changes_nothing(pc, settings, monkeypatch):
    db = services.db
    pc.add("pikachu", main=True)
    pc.add("snorlax", held_item="leftovers")
    db.save_team([{"individual_id": "snorlax"}])
    settings["trainer.xp_share"] = "snorlax"

    def full_disk(*_args, **_kwargs):
        raise OSError("disk full")

    with monkeypatch.context() as patched:
        patched.setattr(db, "add_item", full_disk)
        answer = pc.release("snorlax")
    assert answer["ok"] is False and "disk full" not in answer["message"]
    assert any("disk full" in text for _level, text in services.logger.lines)
    # Nothing is waiting for the next commit either.
    db.add_item("potion", 1)
    assert saved("snorlax")["held_item"] == "leftovers"
    assert db.get_item("leftovers") is None and db.get_history() == []
    assert db.get_team() == [{"individual_id": "snorlax"}]
    assert settings["trainer.xp_share"] == "snorlax"
    assert pc.release("snorlax")["ok"] is True


def test_a_former_active_pokemon_is_found_after_a_trade(pc):
    """Saving the active Pokémon gives it another row."""
    pc.add("snorlax", main=True)
    pc.add("pikachu")
    pc.ids()
    services.db.save_main_pokemon({**saved("snorlax"), "xp": 5})
    services.db.set_main_pokemon("pikachu")
    record, row = pc.tradable("snorlax")
    services.db.replace_pokemon({**record, "individual_id": "new"}, "snorlax")
    assert pc.traded(record, row) == "new"


def test_after_a_trade(pc):
    db = services.db
    pc.add("pikachu", main=True)
    pc.add("snorlax", held_item="leftovers")
    db.save_team([{"individual_id": "pikachu"}, {"individual_id": "snorlax"}])
    record, row = pc.tradable("snorlax")
    assert pc.traded(record, row) is None, "nothing was traded"
    assert db.get_item("leftovers") is None
    db.replace_pokemon({**record, "individual_id": "new", "held_item": None}, "snorlax")
    assert pc.traded(record, row) == "new"
    assert db.get_item("leftovers")["quantity"] == 1
    assert db.get_team() == [{"individual_id": "pikachu"}]
    with pytest.raises(pc_data.Refused, match="can't trade it"):
        pc.tradable("pikachu")


def test_the_pokedex_text_is_the_one_of_the_ankidex(pc, settings):
    pc.add("dragonite")
    path = Path(pc_data.__file__).parents[1] / "ankidex" / "pokedex_flavor.json"
    entries = json.loads(path.read_text(encoding="utf-8"))
    assert pc.details("dragonite")["text"] == entries["149"]
    for number in range(1, 1026):
        text = pc_data._pokedex_text(number, number, 9)
        assert len(text) > 20 and "POK" not in text, (number, text)
    settings["misc.language"] = 6
    german = pc.details("dragonite")["text"]
    assert german and german != entries["149"]
    settings["misc.language"] = 9
    # The Ankidex says something else about these forms.
    dex = (path.parent / "ankidex.js").read_text(encoding="utf-8")
    for form, words in (
        ("charizardmegax", "Mega Evo"),
        ("charizardgmax", "Gigantamaxing"),
    ):
        pc.add(form)
        text = pc.details(form)["text"]
        assert text.startswith(words) and text in dex


def test_without_the_file_of_the_ankidex_the_details_still_open(pc, monkeypatch):
    def missing():
        raise FileNotFoundError("pokedex_flavor.json")

    pc.add("dragonite")
    monkeypatch.setattr(pc_data, "_english_entries", missing)
    details = pc.details("dragonite")
    assert (details["ok"], details["species"], details["text"]) == (
        True,
        "Dragonite",
        "",
    )


# ---------------- Trouble ----------------
def test_another_save_is_left_alone(pc, monkeypatch):
    """Both saves can have the same Pokémon, such as a copy of an older save."""
    pc.add("charizard")
    pc.ids()
    monkeypatch.setattr(services.db, "identity_token", lambda: ("other.db", 2))
    answer = pc.rename("charizard", "Ember")
    assert answer["ok"] is False and "Another save" in answer["message"]
    assert not saved("charizard").get("nickname")
    assert pc.rename("charizard", "Ember")["ok"] is True  # The page shows it now.


def test_problems_are_answers_and_not_errors(pc, monkeypatch):
    assert pc.box("{")["ok"] is False
    assert pc.box('{"sort": "nonsense"}')["ok"] is True  # Nothing to sort yet
    monkeypatch.setattr(services, "db", None)
    for answer in (
        pc.box("{}"),
        pc.details("a"),
        pc.move_choices("a"),
        pc.item_choices(),
        pc.teach_move("a", 0, "b", "[]"),
        pc.set_favorite("a", True),
    ):
        assert answer["ok"] is False and "Ankimon log" in answer["message"]
    assert services.logger.lines[-1][0] == "error"


def test_clock(pc, settings, at, monkeypatch):
    for hour, period in ((12, "day"), (17, "evening"), (22, "night")):
        at(hour)
        assert pc.clock() == {
            "period": period, "time": f"{hour}:22", "zone": "", "sunrise": 6, "sunset": 18
        }  # fmt: skip
    settings["evolution.night_start_hour"] = 21
    at(20)
    late = pc.clock()
    assert (late["period"], late["sunset"]) == ("evening", 21)
    del settings["evolution.night_start_hour"]
    monkeypatch.undo()
    monkeypatch.setattr(services, "settings", SimpleNamespace(get=settings.get))
    settings.update(
        {"evolution.timezone_auto": False, "evolution.timezone_offset": -5.0}
    )
    assert pc.clock()["zone"] == "UTC-5"
    settings["evolution.timezone_offset"] = "not-a-number"
    assert pc.clock()["period"] in ("day", "evening", "night")


# ---------------- Team ----------------
def team():
    """The saved team, in order."""
    return [
        member["individual_id"] for member in services.db.get_team(with_locked=True)
    ]


def make_team(*keys):
    """Save a team behind the back of the PC."""
    services.db.save_team([{"individual_id": key} for key in keys])


@pytest.fixture
def seven(pc):
    """Seven Pokémon, of which none is on the team."""
    names = ("pikachu", "charizard", "snorlax", "eevee", "lapras", "mew", "riolu")
    return [pc.add(name) for name in names]


def test_a_pokemon_joins_and_leaves_the_team(pc, seven):
    """Both are saved, told to the player, and shown in the details and the slots."""
    make_team("pikachu", "charizard")
    answer = pc.add_to_team("eevee")
    assert answer["ok"] and answer["message"] == "Eevee joined your team."
    assert answer["details"]["team"] is True
    assert team() == ["pikachu", "charizard", "eevee"]
    assert [mon["id"] for mon in pc.ask()["team"]] == team()

    answer = pc.remove_from_team("pikachu")
    assert answer["ok"] and answer["message"] == "Pikachu left your team."
    assert answer["details"]["team"] is False
    assert team() == ["charizard", "eevee"]


def test_what_the_team_refuses(pc, seven):
    """A full team, a member twice, a stranger and a Pokémon that is gone."""
    make_team(*seven[:6])
    for change, key, reason in (
        (pc.add_to_team, "riolu", "Your team is full. Remove a Pokémon from it first."),
        (pc.add_to_team, "mew", "Mew is already on your team."),
        (pc.add_to_team, "nobody", pc_data.GONE),
        (pc.remove_from_team, "riolu", "Riolu isn't on your team."),
        (pc.remove_from_team, "nobody", pc_data.GONE),
    ):
        answer = change(key)
        assert (answer["ok"], answer["message"]) == (False, reason)
        assert team() == seven[:6]


def test_a_larger_team_only_gets_smaller(pc, seven):
    """An old save can have seven members. None is lost by looking or by one leaving."""
    eighth = pc.add("golbat")
    make_team(*seven)
    assert len(pc.ask()["team"]) == 6
    assert not pc.add_to_team(eighth)["ok"] and team() == seven
    assert pc.remove_from_team("mew")["ok"]
    assert team() == [key for key in seven if key != "mew"]
    # An id without a Pokémon takes no slot from one that has it.
    make_team("gone", *seven[:6])
    assert [mon["id"] for mon in pc.ask()["team"]] == seven[:6]


def test_the_slots_show_the_member_in_battle(pc):
    """And no slot is kept for an id without a Pokémon, which the next change drops."""
    pc.add("pikachu", main=True)
    pc.add("eevee", nickname="Fluffy", shiny=True, level=7)
    make_team("eevee", "gone", "pikachu")
    first, second = pc.ask()["team"]
    assert (first["n"], first["l"], first["s"], first.get("main")) == (
        "Fluffy",
        7,
        1,
        None,
    )
    assert (second["id"], second["main"]) == ("pikachu", 1)
    assert team() == ["eevee", "gone", "pikachu"], "looking changed the team"
    pc.add("mew")
    assert pc.add_to_team("mew")["ok"] and team() == ["eevee", "pikachu", "mew"]


@pytest.mark.parametrize("data", ["{}", '{"name": ""}', "[1]", '"text"'])
def test_a_damaged_member_keeps_its_place_and_can_leave(pc, data):
    """Its data stays as it is, so a repair can still find it."""
    for name in ("pikachu", "eevee", "mew"):
        pc.add(name)
    make_team("pikachu", "eevee")
    services.db.execute(
        "UPDATE captured_pokemon SET data = ? WHERE individual_id = 'eevee'", (data,)
    )
    services.db._get_connection().commit()
    assert pc.ask()["team"][1] == {"id": "eevee", "n": "Unreadable", "damaged": 1}
    assert pc.add_to_team("mew")["ok"] and team() == ["pikachu", "eevee", "mew"]
    answer = pc.remove_from_team("eevee")
    assert answer["ok"] and answer["details"] is None
    assert team() == ["pikachu", "mew"]
    row = services.db.execute(
        "SELECT data FROM captured_pokemon WHERE individual_id = 'eevee'"
    ).fetchone()
    assert row["data"] == data


def test_a_team_that_cannot_be_read_is_never_saved(pc, seven, monkeypatch):
    """The boxes still work, and the page says that there is no team to show."""
    make_team("pikachu", "eevee")

    def broken(read=None):
        raise RuntimeError("disk I/O error")

    with monkeypatch.context() as patch:
        patch.setattr(pc, "_team_ids", broken)
        answer = pc.ask()
        assert answer["team"] is None and len(answer["pokemon"]) == 7
        assert pc.details("pikachu")["team"] is None
        assert not pc.add_to_team("mew")["ok"]
        assert not pc.remove_from_team("eevee")["ok"]
    assert team() == ["pikachu", "eevee"]
    assert not services.db._get_connection().in_transaction


def test_a_team_change_that_fails_halfway_changes_nothing(pc, seven):
    """And it is not saved later by something else."""
    make_team("pikachu", "eevee")
    services.db.execute(
        "CREATE TEMP TRIGGER broken BEFORE INSERT ON team WHEN NEW.slot_position = 2 "
        "BEGIN SELECT RAISE(ABORT, 'disk is full'); END"
    )
    assert not pc.add_to_team("mew")["ok"]
    services.db.set_user_data("anything", "else")
    assert team() == ["pikachu", "eevee"]
    services.db.execute("DROP TRIGGER broken")
    assert pc.add_to_team("mew")["ok"] and team() == ["pikachu", "eevee", "mew"]


def test_the_trainer_card_follows_and_can_not_stop_a_change(pc, seven, monkeypatch):
    """The team is saved by then."""
    calls = []

    def reload_team():
        calls.append(team())
        raise RuntimeError("closed")

    card = SimpleNamespace(reload_team=reload_team)
    monkeypatch.setattr(services, "trainer_card", card)
    assert pc.add_to_team("mew")["ok"]
    assert calls == [["mew"]]


def test_a_team_member_is_not_in_a_box(pc, seven):
    """It is in one place at a time, and comes back when it leaves the team."""
    assert pc.add_to_team("mew")["ok"]
    page = pc.ask(size=6)
    assert sorted(mon["id"] for mon in page["pokemon"]) == sorted(set(seven) - {"mew"})
    assert (page["total"], page["stored"], page["shown"], page["boxes"]) == (7, 6, 6, 1)
    assert pc.remove_from_team("mew")["ok"]
    assert sorted(pc.ids()) == sorted(seven)


def test_the_best_friend_can_be_on_the_team(pc, seven):
    """Its slot says so, and no Pokémon in the box takes its place."""
    pc.add("gengar", friendship=250)
    make_team("pikachu", "gengar")
    page = pc.ask()
    assert [mon.get("bff") for mon in page["team"]] == [None, 1]
    assert not any(mon.get("bff") for mon in page["pokemon"])


def test_the_page_hears_of_matches_on_the_team(pc, seven):
    """So that a search for a member doesn't look as if it was gone."""
    make_team("mew")
    page = pc.ask(search="mew")
    assert (page["shown"], page["on_team"], page["pokemon"]) == (0, 1, [])
    assert pc.ask(search="nobody")["on_team"] == 0


def test_no_pokemon_is_hidden_without_a_slot(pc, seven, monkeypatch):
    """A seventh member and a team that can't be read stay in reach in the box."""
    make_team(*seven)
    assert pc.ids() == [seven[6]]
    monkeypatch.setattr(pc, "_team_ids", lambda read=None: 1 / 0)
    assert sorted(pc.ids()) == sorted(seven)


def test_a_locked_gift_cannot_join_but_keeps_its_place(pc, seven):
    """An older Ankimon let it join. Other changes must not drop it (#1435)."""
    pc.add("gengar", unlock_level=999)
    make_team("pikachu")
    answer = pc.add_to_team("gengar")
    assert (
        not answer["ok"]
        and "locked until your trainer level is 999" in answer["message"]
    )
    assert team() == ["pikachu"]

    make_team("pikachu", "gengar")
    assert [bool(mon.get("unusable")) for mon in pc.ask()["team"]] == [False, True]
    assert pc.add_to_team("mew")["ok"]
    assert team() == ["pikachu", "gengar", "mew"]
    assert pc.remove_from_team("gengar")["ok"]
    assert team() == ["pikachu", "mew"]


@pytest.mark.parametrize(
    ("key", "place", "after", "message"),
    [
        ("mew", 1, ["pikachu", "mew", "eevee"], "Mew took the place of Charizard."),
        ("mew", 4, ["pikachu", "charizard", "eevee", "mew"], "Mew joined your team."),
        (
            "eevee",
            0,
            ["eevee", "charizard", "pikachu"],
            "Eevee and Pikachu changed places.",
        ),
        (
            "pikachu",
            5,
            ["charizard", "eevee", "pikachu"],
            "Pikachu is last on your team now.",
        ),
        ("eevee", 2, ["pikachu", "charizard", "eevee"], ""),
    ],
)
def test_a_pokemon_takes_a_place_in_the_team(pc, seven, key, place, after, message):
    """From a box it replaces a member, and in the team the two change places."""
    before = ["pikachu", "charizard", "eevee"]
    make_team(*before)
    answer = pc.place_in_team(key, place, json.dumps(before))
    assert answer["ok"] and (answer.get("message") or "") == message
    assert team() == after
    assert sorted(pc.ids() + after) == sorted(seven)


def test_a_place_is_refused_when_the_page_is_not_up_to_date(pc, seven):
    """Or a Pokémon that the player didn't mean would lose its place."""
    make_team("pikachu", "charizard")
    pc.add("gengar", unlock_level=999)
    now = json.dumps(["pikachu", "charizard"])
    for key, place, shown in (
        ("mew", 0, json.dumps(["charizard", "pikachu"])),
        ("mew", 6, now),
        ("mew", -1, now),
        ("gengar", 0, now),
        ("nobody", 0, now),
    ):
        answer = pc.place_in_team(key, place, shown)
        assert not answer["ok"] and answer["message"], (key, place)
        assert team() == ["pikachu", "charizard"]


def test_a_full_or_larger_team_keeps_its_size(pc, seven):
    """A replacement leaves the number of members as it is, also with a seventh."""
    make_team(*seven)
    pc.add("gengar")
    assert pc.place_in_team("gengar", 5, json.dumps(seven[:6]))["ok"]
    assert team() == [*seven[:5], "gengar", seven[6]]


def test_a_seventh_member_takes_a_place(pc, seven):
    """It is in a box on the page. Nobody is lost when it changes places."""
    make_team(*seven)
    answer = pc.place_in_team("riolu", 0, json.dumps(seven[:6]))
    assert answer["message"] == "Riolu took the place of Pikachu."
    assert team() == ["riolu", *seven[1:6], "pikachu"]


def test_damaged_and_locked_members_can_be_moved(pc, seven):
    """A gift that waits for a level can't join, but it keeps a place that it has."""
    pc.add("gengar", unlock_level=999)
    make_team("pikachu", "gengar", "eevee")
    with services.db.lease_connection() as conn:
        conn.execute(
            "UPDATE captured_pokemon SET data = '{}' WHERE individual_id = 'eevee'"
        )
        conn.commit()
    now = ["pikachu", "gengar", "eevee"]
    assert pc.place_in_team("gengar", 0, json.dumps(now))["ok"]
    assert pc.place_in_team("eevee", 0, json.dumps(["gengar", "pikachu", "eevee"]))[
        "ok"
    ]
    assert team() == ["eevee", "pikachu", "gengar"]
    answer = pc.place_in_team("mew", 0, json.dumps(team()))
    assert answer["message"] == "Mew took the place of The unreadable Pokémon."
    assert team() == ["mew", "pikachu", "gengar"]


def test_a_place_that_cannot_be_saved_changes_nothing(pc, seven, monkeypatch):
    """The old team is still there after a failure halfway."""
    make_team("pikachu", "eevee")
    save = services.db.save_team

    def fail(*args, **kwargs):
        """Save, and then break."""
        save(*args, **kwargs)
        raise OSError("disk full")

    with monkeypatch.context() as patch:
        patch.setattr(services.db, "save_team", fail)
        assert not pc.place_in_team("mew", 0, json.dumps(["pikachu", "eevee"]))["ok"]
    assert team() == ["pikachu", "eevee"]


def test_the_team_of_another_save_stays_as_it_is(pc, seven, monkeypatch):
    """The page can still show the save that was open before."""
    make_team("pikachu")
    pc.ask()
    monkeypatch.setattr(services.db, "identity_token", lambda: "another save")
    answer = pc.add_to_team("mew")
    assert not answer["ok"] and "Another save" in answer["message"]
    assert team() == ["pikachu"]


def test_a_paused_replay_refuses_a_team_change(pc, seven):
    """As for every other change in the PC."""
    from Ankimon.functions.mobile_sync import mobile_sync_guard
    import threading

    held, done = threading.Event(), threading.Event()

    def replay():
        with mobile_sync_guard():
            held.set()
            done.wait(5)

    thread = threading.Thread(target=replay)
    thread.start()
    held.wait(5)
    try:
        answer = pc.add_to_team("mew")
    finally:
        done.set()
        thread.join()
    assert not answer["ok"] and "Mobile battles" in answer["message"]
    assert team() == []
