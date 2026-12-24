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
    """The region, hour, language and team to play with."""
    state = SimpleNamespace(region=None, now=DAY, language=9, team=[])
    settings = {
        "misc.active_region": lambda: state.region,
        "misc.language": lambda: state.language,
    }
    db = SimpleNamespace(
        get_team=lambda: [{"individual_id": n} for n in range(len(state.team))],
        get_pokemons_by_individual_ids=lambda keys: [state.team[key] for key in keys],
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
    """``(name, how)`` for each row; a "*" marks the ready one."""
    result = evolution_routes(pokemon, **options)
    ready = [row["id"] for row in result["routes"] if row["ready"]]
    assert ready == ([] if result["ready_id"] is None else [result["ready_id"]])
    return [
        ("*" * row["ready"] + pf.search_pokedex_by_id(row["id"]), row["how"])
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
                ("espeon", "160 friendship, during the day"),
                ("umbreon", "160 friendship, at night"),
                ("sylveon", "160 friendship and a Fairy-type move"),
            ],
        ),
        (
            {"friendship": 160},
            NIGHT,
            [
                ("*umbreon", "160 friendship, at night"),
                ("espeon", "160 friendship, during the day"),
                ("sylveon", "160 friendship and a Fairy-type move"),
            ],
        ),
        (
            {"friendship": 160, "attacks": ["babydolleyes"]},
            DAY,
            [
                ("*sylveon", "160 friendship and a Fairy-type move"),
                ("espeon", "160 friendship, during the day, without a Fairy-type move"),
                ("umbreon", "160 friendship, at night, without a Fairy-type move"),
            ],
        ),
    ],
)
def test_eevee(game, changes, now, friendship_rows):
    assert _rows(_pokemon("eevee", **changes), now=now) == friendship_rows + EEVEE_ITEMS


@pytest.mark.parametrize(
    "species, changes, rows",
    [
        ("charmander", {}, [("charmeleon", "At Lv 16")]),
        ("golbat", {}, [("crobat", "160 friendship")]),
        ("inkay", {}, [("malamar", "At Lv 30")]),
        ("mantyke", {}, [("mantine", "With a Remoraid on your team")]),
        (
            "pancham",
            {},
            [("pangoro", "At Lv 32, with a Dark-type Pokémon on your team")],
        ),
        ("sneasel", {}, [("weavile", "Razor Claw, at night")]),
        ("happiny", {}, [("chansey", "Oval Stone, during the day")]),
        ("machoke", {}, [("machamp", "Linking Cord")]),
        ("milcery", {}, [("alcremie", "Any Sweet")]),
        ("pawmo", {}, [("pawmot", "100 defeated Pokémon")]),
        (
            "yamaskgalar",
            {},
            [("runerigus", "49 HP lost in one battle, without fainting")],
        ),
        (
            "stantler",
            {"evo_condition": 3},
            [("wyrdeer", "Psyshield Bash landed 20 times (3 so far), in Hisui")],
        ),
        (
            "stantler",
            {"evo_condition": 20},
            [("wyrdeer", "Psyshield Bash landed 20 times, in Hisui")],
        ),
        ("bonsly", {}, [("sudowoodo", "Knows Mimic")]),
        ("bonsly", {"attacks": ["Mimic"]}, [("*sudowoodo", "Knows Mimic")]),
        # Something this individual can't change.
        (
            "kirlia",
            {"gender": "M"},
            [("gardevoir", "At Lv 30"), ("gallade", "Dawn Stone")],
        ),
        (
            "kirlia",
            {"gender": "F", "level": 30},
            [("*gardevoir", "At Lv 30"), ("gallade", "Dawn Stone, male only")],
        ),
        ("combee", {"level": 50}, [("vespiquen", "At Lv 21, female only")]),
        ("burmy", {"gender": "M"}, [("mothim", "At Lv 20")]),
        ("burmy", {"gender": "F"}, [("wormadam", "At Lv 20")]),
        ("espurr", {"gender": "F"}, [("meowsticf", "At Lv 25")]),
        ("toxel", {"nature": "Modest"}, [("toxtricitylowkey", "At Lv 30")]),
        ("nincada", {}, [("ninjask", "At Lv 20")]),
        (
            "rockruff",
            {"ability": "Own Tempo"},
            [("lycanrocdusk", "At Lv 25, in the evening")],
        ),
        (
            "rockruff",
            {"ability": "Keen Eye"},
            [
                ("lycanroc", "At Lv 25, during the day"),
                ("lycanrocmidnight", "At Lv 25, at night"),
            ],
        ),
        # Its stats can change, and one of these is always true.
        (
            "tyrogue",
            {"ev": {"def": 252}},
            [
                ("hitmonchan", "At Lv 20, with more Defense than Attack"),
                ("hitmonlee", "At Lv 20, with more Attack than Defense"),
                ("hitmontop", "At Lv 20, with equal Attack and Defense"),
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
        assert how == "At Lv 7" and _id(name) == individual_evolution(265, wurmple)
        seen.add(name)
    assert seen == {"silcoon", "cascoon"}


def test_the_active_region(game):
    raichu, alolan = "Thunder Stone", "Thunder Stone, in Alola"
    assert _rows(_pokemon("pikachu")) == [("raichu", raichu), ("raichualola", alolan)]
    cubone = _pokemon("cubone", level=28)
    assert _rows(cubone) == [
        ("*marowak", "At Lv 28"),
        ("marowakalola", "At Lv 28, at night, in Alola"),
    ]
    game.region = "alola"
    assert _rows(_pokemon("pikachu")) == [
        ("raichualola", alolan),
        ("raichu", "Thunder Stone, outside Alola"),
    ]
    assert _rows(cubone) == [
        ("marowakalola", "At Lv 28, at night, in Alola"),
        ("marowak", "At Lv 28, outside Alola"),
    ]


def test_names_are_in_the_players_language(game):
    game.language = 6  # German
    hows = [how for _, how in _rows(_pokemon("eevee"))]
    assert hows[2:4] == ["160 friendship and a Fee-type move", "Wasserstein"]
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
        ("*charmeleon", "At Lv 16")
    ]


def test_nothing_known_is_no_error(monkeypatch):
    monkeypatch.setattr(services, "settings", None)
    for pokemon in (None, {}, {"id": "junk"}, {"id": 0}):
        assert evolution_routes(pokemon) == {
            "status": "",
            "ready_id": None,
            "routes": [],
        }
    assert evolution_routes({"id": 4})["routes"] == [
        {"id": 5, "how": "At Lv 16", "ready": False}
    ]


def _holds(part, pokemon, game):
    """Whether one part of a row is true for this Pokémon at this moment."""
    number = int((re.search(r"\d+", part) or [0])[0])
    moves = set(pokemon["attacks"])
    if part.startswith("at lv "):
        return pokemon["level"] >= number
    if " friendship" in part:
        fairy = "moonblast" in moves or "a fairy-type move" not in part
        return pokemon["friendship"] >= number and fairy
    where, _, region = part.partition(" ")
    if where in ("in", "outside") and region != "the evening":
        return ((game.region or "").lower() == region) == (where == "in")
    if part.startswith("knows "):
        return part[6:].replace(" ", "") in moves
    if " landed " in part:
        return pokemon["evo_condition"] >= number
    if " than " in part or part.startswith("with equal "):
        difference = pokemon["iv"]["atk"] - pokemon["iv"]["def"]
        wanted = {
            "with more attack than defense": 1,
            "with more defense than attack": -1,
        }
        return (difference > 0) - (difference < 0) == wanted.get(part, 0)
    return {
        "during the day": game.now != NIGHT,
        "at night": game.now == NIGHT,
        "in the evening": game.now == EVENING,
        "male only": pokemon["gender"] != "F",
        "female only": pokemon["gender"] != "M",
        "without a fairy-type move": "moonblast" not in moves,
        "with a remoraid on your team": bool(game.team),
        "with a dark-type pokémon on your team": bool(game.team),
        "100 defeated pokémon": pokemon["pokemon_defeated"] >= 100,
        "49 hp lost in one battle": pokemon["evo_condition"] >= 1,
        "without fainting": True,
    }[part]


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
            ids = [row["id"] for row in result["routes"]]
            assert len(ids) == len(set(ids)), pokemon

            true = {}
            for row in result["routes"]:
                first, *rest = row["how"].lower().split(", ")
                item = re.sub("[ ']", lambda m: "-" * (m[0] == " "), first)
                item = "love-sweet" if item == "any-sweet" else item
                if item in ITEMS:
                    gives = pf.check_evolution_by_item(
                        pokemon["id"], ITEMS[item], gender
                    )
                    held = all(_holds(part, pokemon, game) for part in rest)
                    assert (gives == row["id"]) == held, (row, pokemon)
                    assert not row["ready"]
                elif all(_holds(part, pokemon, game) for part in (first, *rest)):
                    true[row["id"]] = row["ready"]
            expected = {readiness["evo_id"]: True} if readiness["ready"] else {}
            assert true == expected, (result, pokemon, game)
            assert result["ready_id"] == next(iter(expected), None)
            checked += 1
    assert checked > 5000
