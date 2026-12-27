"""The PC's evolution rows never contradict what the game does (#1359)."""

import csv
import itertools
import json
import re
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from Ankimon.functions import friendship_evolution as fe
from Ankimon.functions import pokedex_functions as pf
from Ankimon.functions.evolution_requirements import individual_evolution
from Ankimon.functions.evolution_routes import evolution_routes
from Ankimon.services import services

DATA = Path(__file__).resolve().parents[1] / "src" / "Ankimon" / "data_files"
DEX = json.loads((DATA / "pokedex.json").read_text(encoding="utf-8"))
with open(DATA / "items.csv", encoding="utf-8") as _file:
    ITEMS = {row["identifier"]: int(row["id"]) for row in csv.DictReader(_file)}
DAY, NIGHT = datetime(2026, 1, 1, 12), datetime(2026, 1, 1, 23)
EVENING = datetime(2026, 1, 1, 17, 30)
STATS = ("hp", "atk", "def", "spa", "spd", "spe")


def _id(name):
    return DEX[name].get("actual_id") or DEX[name]["species_id"]


def _pokemon(species, **changes):
    return {
        "individual_id": "me",
        "id": species if isinstance(species, int) else _id(species),
        "level": 10,
        "gender": "M",
        "nature": "Hardy",
        "iv": dict.fromkeys(STATS, 15),
        "ev": dict.fromkeys(STATS, 0),
        "attacks": ["tackle"],
        "friendship": 0,
        **changes,
    }


@pytest.fixture
def game(monkeypatch):
    """The region, hour, language, team and bag to play with."""
    state = SimpleNamespace(region=None, now=DAY, language=9, team=[], bag=[])
    settings = {
        "misc.active_region": lambda: state.region,
        "misc.language": lambda: state.language,
    }
    db = SimpleNamespace(
        get_team=lambda: [{"individual_id": n} for n in range(len(state.team))],
        get_pokemons_by_individual_ids=lambda keys: [state.team[key] for key in keys],
        get_all_items=lambda: [
            {"item_name": item, "quantity": 1} for item in state.bag
        ],
    )
    monkeypatch.setattr(services, "db", db)
    monkeypatch.setattr(
        services,
        "settings",
        SimpleNamespace(
            get=lambda key, default=None: settings.get(key, lambda: default)()
        ),
    )
    monkeypatch.setattr(pf, "get_time_of_day", lambda: fe.get_time_of_day(state.now))
    monkeypatch.setattr(fe, "_now_in_configured_tz", lambda: state.now)
    names = {number: name for name, number in ITEMS.items()}
    monkeypatch.setattr(pf, "return_identifier_for_item_id", names.get)
    return state


def _rows(pokemon, **options):
    """``(name, needs)`` for each row; a "*" marks the ready one and a "+" what is met."""
    result = evolution_routes(pokemon, **options)
    ready = [row["id"] for row in result["routes"] if row["ready"]]
    assert ready == ([] if result["ready_id"] is None else [result["ready_id"]])
    return [
        (
            "*" * row["ready"] + pf.search_pokedex_by_id(row["id"]),
            ", ".join("+" * need["met"] + need["text"] for need in row["needs"]),
        )
        for row in result["routes"]
    ]


EEVEE_ITEMS = [
    ("vaporeon", "Water Stone"),
    ("jolteon", "Thunder Stone"),
    ("flareon", "Fire Stone"),
    ("leafeon", "Leaf Stone"),
    ("glaceon", "Ice Stone"),
]


@pytest.mark.parametrize(
    "changes, now, friendship_rows",
    [
        (
            {"friendship": 159},
            DAY,
            [
                ("espeon", "160 friendship, +During the day"),
                ("umbreon", "160 friendship, At night"),
                ("sylveon", "160 friendship, A Fairy-type move"),
            ],
        ),
        (
            {"friendship": 160},
            NIGHT,
            [
                ("*umbreon", "+160 friendship, +At night"),
                ("espeon", "+160 friendship, During the day"),
                ("sylveon", "+160 friendship, A Fairy-type move"),
            ],
        ),
        (
            {"friendship": 160, "attacks": ["babydolleyes"]},
            DAY,
            [
                ("*sylveon", "+160 friendship, +A Fairy-type move"),
                (
                    "espeon",
                    "+160 friendship, Without a Fairy-type move, +During the day",
                ),
                ("umbreon", "+160 friendship, Without a Fairy-type move, At night"),
            ],
        ),
    ],
)
def test_eevee(game, changes, now, friendship_rows):
    assert _rows(_pokemon("eevee", **changes), now=now) == friendship_rows + EEVEE_ITEMS


@pytest.mark.parametrize(
    "species, changes, rows",
    [
        ("charmander", {}, [("charmeleon", "Lv 16")]),
        ("golbat", {}, [("crobat", "160 friendship")]),
        ("inkay", {}, [("malamar", "Lv 30")]),
        ("mantyke", {}, [("mantine", "A Remoraid on your team")]),
        (
            "pancham",
            {},
            [("pangoro", "Lv 32, A Dark-type Pokémon on your team")],
        ),
        ("sneasel", {}, [("weavile", "Razor Claw, At night")]),
        ("happiny", {}, [("chansey", "Oval Stone, +During the day")]),
        ("machoke", {}, [("machamp", "Linking Cord")]),
        ("milcery", {}, [("alcremie", "Any Sweet")]),
        ("pawmo", {}, [("pawmot", "Defeated Pokémon: 0/100")]),
        (
            "yamaskgalar",
            {},
            [("runerigus", "49 HP lost in one battle, without fainting")],
        ),
        (
            "stantler",
            {"evo_condition": 3},
            [("wyrdeer", "Psyshield Bash hits: 3/20, Switch Active region to Hisui")],
        ),
        (
            "stantler",
            {"evo_condition": 20},
            [("wyrdeer", "+Psyshield Bash hits: 20/20, Switch Active region to Hisui")],
        ),
        ("bonsly", {}, [("sudowoodo", "Knows Mimic")]),
        ("bonsly", {"attacks": ["Mimic"]}, [("*sudowoodo", "+Knows Mimic")]),
        # Something this individual can't change.
        (
            "kirlia",
            {"gender": "M"},
            [("gardevoir", "Lv 30"), ("gallade", "Dawn Stone")],
        ),
        (
            "kirlia",
            {"gender": "F", "level": 30},
            [("*gardevoir", "+Lv 30"), ("gallade", "Dawn Stone, Male only")],
        ),
        ("combee", {"level": 50}, [("vespiquen", "+Lv 21, Female only")]),
        ("burmy", {"gender": "M"}, [("mothim", "Lv 20")]),
        ("burmy", {"gender": "F"}, [("wormadam", "Lv 20")]),
        ("espurr", {"gender": "F"}, [("meowsticf", "Lv 25")]),
        ("toxel", {"nature": "Modest"}, [("toxtricitylowkey", "Lv 30")]),
        ("nincada", {}, [("ninjask", "Lv 20")]),
        (
            "rockruff",
            {"ability": "Own Tempo"},
            [("lycanrocdusk", "Lv 25, In the evening")],
        ),
        (
            "rockruff",
            {"ability": "Keen Eye"},
            [
                ("lycanroc", "Lv 25, +During the day"),
                ("lycanrocmidnight", "Lv 25, At night"),
            ],
        ),
        # Its stats can change, and one of these is always true.
        (
            "tyrogue",
            {"ev": {"def": 252}},
            [
                ("hitmonchan", "Lv 20, +Defense above Attack"),
                ("hitmonlee", "Lv 20, Attack above Defense"),
                ("hitmontop", "Lv 20, Attack equals Defense"),
            ],
        ),
        ("charizard", {}, []),
    ],
)
def test_rows(game, species, changes, rows):
    assert _rows(_pokemon(species, **changes)) == rows


def test_wurmple_only_shows_what_it_becomes(game):
    seen = set()
    for hp in range(32):
        wurmple = _pokemon("wurmple", level=6, iv=dict.fromkeys(STATS, 15) | {"hp": hp})
        ((name, how),) = _rows(wurmple)
        assert how == "Lv 7" and _id(name) == individual_evolution(265, wurmple)
        seen.add(name)
    assert seen == {"silcoon", "cascoon"}


def test_the_active_region(game):
    game.bag = ["thunder-stone"]
    raichu, alolan = "+Thunder Stone", "+Thunder Stone, Switch Active region to Alola"
    assert _rows(_pokemon("pikachu")) == [("raichu", raichu), ("raichualola", alolan)]
    cubone = _pokemon("cubone", level=28)
    assert _rows(cubone) == [
        ("*marowak", "+Lv 28"),
        ("marowakalola", "+Lv 28, At night, Switch Active region to Alola"),
    ]
    game.region = "alola"
    assert _rows(_pokemon("pikachu")) == [
        ("raichualola", "+Thunder Stone, +Active region: Alola"),
        ("raichu", "+Thunder Stone, Switch Active region away from Alola"),
    ]
    assert _rows(cubone) == [
        ("marowakalola", "+Lv 28, At night, +Active region: Alola"),
        ("marowak", "+Lv 28, Switch Active region away from Alola"),
    ]


def test_only_the_region_is_left(game):
    """Its row gets a button to the setting (#1405)."""

    def sends_to_the_setting(species="stantler", **changes):
        routes = evolution_routes(_pokemon(species, **changes))["routes"]
        return [row["set_region"] for row in routes]

    assert sends_to_the_setting(evo_condition=19) == [False]
    assert sends_to_the_setting(evo_condition=20) == [True]
    assert sends_to_the_setting(evo_condition=20, everstone=True) == [False]
    assert sends_to_the_setting("cubone", level=28) == [False, False]
    game.region = "johto"
    assert sends_to_the_setting(evo_condition=20) == [True]
    game.region = "hisui"
    assert sends_to_the_setting(evo_condition=20) == [False]
    assert _rows(_pokemon("stantler", evo_condition=20)) == [
        ("*wyrdeer", "+Psyshield Bash hits: 20/20, +Active region: Hisui")
    ]


def test_what_can_happen_now(game):
    """Its link is solid: the ready one, and an item that is in the bag."""

    def now(pokemon):
        return [
            pf.search_pokedex_by_id(row["id"])
            for row in evolution_routes(pokemon)["routes"]
            if row["now"]
        ]

    eevee = _pokemon("eevee", friendship=160)
    assert now(eevee) == ["espeon"]
    game.bag = ["fire-stone", "kings-rock"]
    assert now(eevee) == ["espeon", "flareon"]
    # And it comes first, as Eevee has more than a low window shows.
    order = [row["now"] for row in evolution_routes(eevee)["routes"]]
    assert order == [True, True] + [False] * 6
    # The Bag doesn't ask about an Everstone.
    assert now({**eevee, "everstone": True}) == ["flareon"]
    assert now(_pokemon("slowpoke")) == ["slowking"]
    assert now(_pokemon("slowpoke", level=37)) == ["slowbro", "slowking"]
    assert now(_pokemon("milcery")) == []
    game.bag = ["love-sweet"]
    assert now(_pokemon("milcery")) == ["alcremie"]


def test_the_item_that_an_evolution_uses_up(game):
    """By its name in the bag, as that is the one to take away."""

    def items(species):
        rows = evolution_routes(_pokemon(species, friendship=160))["routes"]
        return {pf.search_pokedex_by_id(row["id"]): row["item"] for row in rows}

    assert items("scyther") == {"scizor": None, "kleavor": None}
    game.bag = ["Black-Augurite", "fire-stone", "star-sweet", "love-sweet"]
    assert items("scyther") == {"scizor": None, "kleavor": "Black-Augurite"}
    assert items("milcery") == {"alcremie": "star-sweet"}
    eevee = items("eevee")
    assert eevee.pop("flareon") == "fire-stone" and set(eevee.values()) == {None}


def test_the_note_says_what_it_uses_or_what_is_missing(game):
    """The button in the PC has room for one sentence."""

    def notes(species, **changes):
        rows = evolution_routes(_pokemon(species, **changes))["routes"]
        return {pf.search_pokedex_by_id(row["id"]): row["note"] for row in rows}

    game.bag = ["star-sweet", "love-sweet", "fire-stone"]
    assert notes("milcery") == {"alcremie": "Uses your Star Sweet"}
    assert notes("feebas") == {"milotic": "You have no Prism Scale"}
    eevee = notes("eevee", friendship=160, attacks=["moonblast"])
    assert eevee["sylveon"] == "Ready to evolve"
    assert eevee["flareon"] == "Uses your Fire Stone"
    assert eevee["espeon"] == "Only without a Fairy-type move"
    assert eevee["jolteon"] == "You have no Thunder Stone"
    assert notes("eevee")["umbreon"] == "Needs 160 friendship"
    assert notes("riolu", friendship=160) == {"lucario": "Ready to evolve"}
    game.now = NIGHT
    assert notes("riolu", friendship=160) == {"lucario": "Only during the day"}
    assert notes("charmander") == {"charmeleon": "Needs Lv 16"}
    held = notes("charmander", level=16, everstone=True)
    assert held == {"charmeleon": "It holds an Everstone"}
    assert notes("mantyke") == {"mantine": "Needs a Remoraid on your team"}
    stantler = notes("stantler", evo_condition=20)
    assert stantler == {"wyrdeer": "Switch Active region to Hisui"}
    assert notes("stantler") == {"wyrdeer": "Psyshield Bash hits: 0/20"}
    tyrogue = notes("tyrogue", level=20)
    assert tyrogue["hitmontop"] == "Ready to evolve"
    assert tyrogue["hitmonlee"] == "Its Attack must be above its Defense"
    # What rules it out comes first: neither the stone nor the level would help.
    snorunt = notes("snorunt", level=42, gender="F")
    assert snorunt["froslass"] == "You have no Dawn Stone"
    assert notes("snorunt", level=42)["froslass"] == "Only for females"
    assert notes("combee", level=5) == {"vespiquen": "Only for females"}
    eevee = notes("eevee", attacks=["moonblast"])
    assert eevee["espeon"] == "Only without a Fairy-type move"
    assert eevee["sylveon"] == "Needs 160 friendship"


def test_every_item_evolution_happens_with_its_item(game):
    """The PC evolves with what a row names, without asking the Bag."""
    checked = 0
    for species, entry in DEX.items():
        targets = [pf.evolution_target(DEX, name) for name in entry.get("evos") or ()]
        # The Bag has nothing for a trade without an item but the Linking Cord.
        wanted = {target.get("evoItem") or "Linking Cord" for target in targets}
        regions = {target.get("evoRegion") for target in targets}
        for item, game.region, gender, game.now in itertools.product(
            [
                name
                for name in ITEMS
                if any(
                    pf.evolution_item_matches({"evoItem": want}, name)
                    for want in wanted
                )
            ],
            {None, "Kanto", *regions},
            ("M", "F"),
            (DAY, NIGHT),
        ):
            game.bag = [item]
            pokemon = _pokemon(_id(species), gender=gender)
            rows = evolution_routes(pokemon)["routes"]
            gives = [row["id"] for row in rows if row["now"] and row["item"]]
            expected = pf.check_evolution_by_item(pokemon["id"], ITEMS[item], gender)
            assert gives == ([expected] if expected else []), (species, item, game)
            checked += bool(expected)
    assert checked > 500


def test_the_other_rule_counts_every_use(game, monkeypatch):
    monkeypatch.setattr("Ankimon.functions.evolution_routes.misses_count", lambda: True)
    ((_, needs),) = _rows(_pokemon("stantler", evo_condition=30))
    assert needs.startswith("+Psyshield Bash uses: 20/20, ")


def test_names_are_in_the_players_language(game):
    game.language = 6  # German
    needs = [needs for _, needs in _rows(_pokemon("eevee"))]
    assert needs[2:4] == ["160 friendship, A Fee-type move", "Wasserstein"]
    assert _rows(_pokemon("bonsly")) == [("sudowoodo", "Knows Mimikry")]


@pytest.mark.parametrize(
    "species, changes, options, status",
    [
        ("golbat", {}, {}, ""),
        (
            "golbat",
            {"friendship": 160, "everstone": True},
            {},
            "It holds an Everstone, so it won't evolve.",
        ),
        # The Bag evolves a Pokémon with an Everstone too.
        (
            "eevee",
            {"friendship": 160, "everstone": True},
            {},
            "It holds an Everstone, so only an item can evolve it.",
        ),
        (
            "kirlia",
            {"gender": "F", "everstone": True},
            {},
            "It holds an Everstone, so it won't evolve.",
        ),
        ("charizard", {"everstone": True, "evolution_rejected": True}, {}, ""),
        (
            "charmander",
            {"level": 16, "evolution_rejected": True},
            {},
            "You stopped it from evolving earlier. You can still evolve it.",
        ),
        ("charmander", {"level": 15, "evolution_rejected": True}, {}, ""),
        (
            "golbat",
            {"friendship": 160},
            {"friendship_time_enabled": False},
            "Friendship evolutions are turned off in Settings, so it won't evolve.",
        ),
    ],
)
def test_status(game, species, changes, options, status):
    result = evolution_routes(_pokemon(species, **changes), **options)
    assert result["status"] == status
    if "everstone" in changes or options:
        assert result["ready_id"] is None


def test_without_friendship_evolutions_only_those_disappear(game):
    eevee = _pokemon("eevee", friendship=160)
    assert _rows(eevee, friendship_time_enabled=False) == EEVEE_ITEMS
    charmander = _pokemon("charmander", level=16)
    assert _rows(charmander, friendship_time_enabled=False) == [
        ("*charmeleon", "+Lv 16")
    ]


def test_nothing_known_is_no_error(monkeypatch):
    monkeypatch.setattr(services, "settings", None)
    for pokemon in (None, {}, {"id": "junk"}, {"id": 0}):
        assert evolution_routes(pokemon) == {
            "status": "",
            "ready_id": None,
            "routes": [],
        }
    (row,) = evolution_routes({"id": 4})["routes"]
    assert (row["id"], row["ready"], row["now"], row["set_region"]) == (
        5,
        False,
        False,
        False,
    )
    assert row["needs"] == [{"text": "Lv 16", "met": False, "is_region": False}]


def _holds(need, pokemon, game):
    """Whether one part of a row is true for this Pokémon at this moment."""
    need = need.lower()
    number = int((re.search(r"\d+", need.rpartition("/")[2]) or [0])[0])
    moves = set(pokemon["attacks"])
    if need.startswith("lv "):
        return pokemon["level"] >= number
    if need.endswith(" friendship"):
        return pokemon["friendship"] >= number
    if "active region" in need:
        chosen = (game.region or "").lower() == need.split()[-1]
        return chosen != (" away from " in need)
    if need.startswith("knows "):
        return need[6:].replace(" ", "") in moves
    if " hits: " in need:
        return pokemon["evo_condition"] >= number
    if " above " in need or " equals " in need:
        difference = pokemon["iv"]["atk"] - pokemon["iv"]["def"]
        wanted = {"attack above defense": 1, "defense above attack": -1}
        return (difference > 0) - (difference < 0) == wanted.get(need, 0)
    if need.startswith("defeated pokémon: "):
        return pokemon["pokemon_defeated"] >= number
    return {
        "during the day": game.now != NIGHT,
        "at night": game.now == NIGHT,
        "in the evening": game.now == EVENING,
        "male only": pokemon["gender"] != "F",
        "female only": pokemon["gender"] != "M",
        "a fairy-type move": "moonblast" in moves,
        "without a fairy-type move": "moonblast" not in moves,
        "a remoraid on your team": bool(game.team),
        "a dark-type pokémon on your team": bool(game.team),
        "49 hp lost in one battle, without fainting": pokemon["evo_condition"] >= 1,
    }[need]


def _states(species, entry):
    """Every situation that could matter for this species, and no others."""
    targets = [pf.evolution_target(DEX, name) for name in entry["evos"]]

    def values(field):
        return {target[field] for target in targets if target.get(field)}

    levels, regions = values("evoLevel"), values("evoRegion")
    moves = {move.replace(" ", "").lower() for move in values("evoMove")}
    if species == "eevee":
        moves = {"moonblast"}
    counts = any(values(f) for f in ("evoDefeated", "evoMoveUses", "evoHpLost"))
    return itertools.product(
        {1, 100, *levels, *(level - 1 for level in levels)},
        (0, 159, 160, 220) if "levelFriendship" in values("evoType") else (0,),
        ("M", "F", None),
        (DAY, EVENING, NIGHT),
        (None, "Kanto", *regions) if regions else (None,),
        (["tackle"], *([move] for move in moves)),
        (0, 1, 19, 20, 100) if counts else (0,),
    )


def test_a_row_is_true_exactly_when_the_game_agrees(game):
    """Every evolving species, in every situation that matters for it."""
    remoraid = {"id": 223, "type": ["Water"]}
    dark = {"id": 197, "type": ["Dark"]}
    checked = 0
    for species, entry in DEX.items():
        if not entry.get("evos"):
            continue
        variants = [{}]
        if species == "rockruff":
            variants = [{"ability": "Own Tempo"}, {"ability": "Keen Eye"}]
        elif species == "tyrogue":
            variants = [
                {"iv": dict.fromkeys(STATS, 15) | {"atk": n}} for n in (0, 15, 31)
            ]
        elif species in ("wurmple", "dunsparce", "tandemaus", "toxel"):
            variants = [
                {"iv": dict.fromkeys(STATS, 15) | {"hp": hp}, "nature": nature}
                for hp in range(0, 32, 5)
                for nature in ("Hardy", "Modest")
            ]
        teams = ([], [remoraid, dark]) if species in ("mantyke", "pancham") else ([],)
        for state, variant, game.team in itertools.product(
            _states(species, entry), variants, teams
        ):
            level, friendship, gender, game.now, game.region, moves, count = state
            pokemon = _pokemon(
                _id(species),
                level=level,
                friendship=friendship,
                gender=gender,
                attacks=moves,
                evo_condition=count,
                pokemon_defeated=count,
                **variant,
            )
            readiness = fe.evolution_readiness(pokemon, game.now)
            result = evolution_routes(pokemon, readiness)
            assert result["routes"] and readiness["evolvable"], pokemon
            assert all(row["note"] for row in result["routes"])
            ids = [row["id"] for row in result["routes"]]
            assert len(ids) == len(set(ids)), pokemon

            true = {}
            for row in result["routes"]:
                first, *rest = row["needs"]
                item = first["text"].lower().replace(" ", "-").replace("'", "")
                item = "love-sweet" if item == "any-sweet" else item
                if item in ITEMS:
                    assert not first["met"], "the bag is empty"
                    gives = pf.check_evolution_by_item(
                        pokemon["id"], ITEMS[item], gender
                    )
                    held = all(need["met"] for need in rest)
                    assert (gives == row["id"]) == held, (row, pokemon)
                    assert not row["ready"] and not row["now"]
                else:
                    rest = row["needs"]
                    if all(need["met"] for need in rest):
                        true[row["id"]] = row["ready"]
                for need in rest:
                    holds = _holds(need["text"], pokemon, game)
                    assert need["met"] == holds, (need, pokemon, game)
            expected = {readiness["evo_id"]: True} if readiness["ready"] else {}
            assert true == expected, (result, pokemon, game)
            assert result["ready_id"] == next(iter(expected), None)
            checked += 1
    assert checked > 5000
