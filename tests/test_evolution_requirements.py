"""Every evolution must be possible, and happen as a Pokémon player expects."""

import csv
import json
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from Ankimon.functions import friendship_evolution as fe
from Ankimon.functions import pokedex_functions as pf
from Ankimon.functions.evolution_requirements import individual_evolution
from Ankimon.services import services

SRC = Path(__file__).resolve().parents[1] / "src" / "Ankimon"
DEX = json.loads((SRC / "data_files" / "pokedex.json").read_text(encoding="utf-8"))
with open(SRC / "data_files" / "items.csv", encoding="utf-8") as _file:
    ITEM_IDS = {row["identifier"]: int(row["id"]) for row in csv.DictReader(_file)}
DAY, NIGHT = datetime(2026, 1, 1, 12), datetime(2026, 1, 1, 23)
EVENING = datetime(2026, 1, 1, 17, 30)

# These forms cannot be obtained at all, neither in the wild nor by evolving:
# Burmy's cloaks do not exist here, and no Rockruff is found with Own Tempo.
UNOBTAINABLE = {"wormadamsandy", "wormadamtrash", "lycanrocdusk"}
# These share their id with the common form, which is the one that evolves.
SAME_ID = {"polteageistantique", "sinistchamasterpiece"}


@pytest.fixture
def game(monkeypatch):
    """Records and a team by individual_id, with the region and hour to play in."""
    state = SimpleNamespace(records={}, team=[], region=None, now=DAY)
    db = SimpleNamespace(
        get_pokemon=lambda key: state.records.get(key),
        get_pokemons_by_individual_ids=lambda keys: [
            state.records[key] for key in keys if key in state.records
        ],
        get_team=lambda: [{"individual_id": key} for key in state.team],
    )
    settings = SimpleNamespace(
        get=lambda key, default=None: (
            state.region if key == "misc.active_region" else default
        )
    )
    monkeypatch.setattr(services, "db", db)
    monkeypatch.setattr(services, "settings", settings)
    monkeypatch.setattr(pf, "get_time_of_day", lambda: fe.get_time_of_day(state.now))
    monkeypatch.setattr(fe, "_now_in_configured_tz", lambda: state.now)
    return state


def _id_of(entry):
    return entry.get("actual_id") or entry["species_id"]


def _id(name):
    return _id_of(DEX[name])


def _pokemon(species, **changes):
    return {
        "individual_id": "me",
        "id": _id(species),
        "level": 100,
        "gender": "M",
        "nature": "Hardy",
        "iv": dict.fromkeys(("hp", "atk", "def", "spa", "spd", "spe"), 15),
        "ev": dict.fromkeys(("hp", "atk", "def", "spa", "spd", "spe"), 0),
        "attacks": [],
        **changes,
    }


def _offered(game, pokemon):
    """What the level-up prompt offers; the PC's button must agree."""
    game.records["me"] = pokemon
    window = MagicMock()
    prompt = pf.check_evolution_for_pokemon(
        "me",
        pokemon["id"],
        pokemon["level"],
        window,
        current_attacks=pokemon["attacks"],
        gender=pokemon["gender"],
        nature=pokemon["nature"],
    )
    readiness = fe.evolution_readiness(pokemon, game.now)
    assert prompt == (readiness["evo_id"] if readiness["ready"] else None)
    return prompt


@pytest.mark.parametrize(
    "changes, evolution",
    [
        ({"atk": 20, "def": 10}, "hitmonlee"),
        ({"atk": 10, "def": 20}, "hitmonchan"),
        ({"atk": 15, "def": 15}, "hitmontop"),
    ],
)
def test_tyrogue_follows_its_stats(game, changes, evolution):
    tyrogue = _pokemon("tyrogue")
    tyrogue["iv"].update(changes)
    assert _offered(game, tyrogue) == _id(evolution)


def test_tyrogue_counts_evs_and_nature():
    assert individual_evolution(236, _pokemon("tyrogue", ev={"def": 252})) == 107
    assert individual_evolution(236, _pokemon("tyrogue", nature="Adamant")) == 106
    assert individual_evolution(236, {"id": 236}) == 237  # nothing known


def test_the_pc_names_the_evolution_of_a_young_tyrogue(game):
    """At level 1 both stats round to the same number, which means Hitmontop."""
    tyrogue = _pokemon("tyrogue", level=1)
    tyrogue["iv"].update(atk=2, **{"def": 6})
    hint = fe.evolution_readiness(tyrogue)["status_text"]
    assert hint == "Evolves into Hitmonchan at Lv20"
    tyrogue["level"] = 20
    assert _offered(game, tyrogue) == _id("hitmonchan")


@pytest.mark.parametrize(
    "species, teammate, wrong, evolution",
    [
        ("mantyke", "remoraid", "magikarp", "mantine"),
        ("pancham", "umbreon", "remoraid", "pangoro"),
    ],
)
def test_a_teammate_is_needed(game, species, teammate, wrong, evolution):
    pokemon = _pokemon(species)
    for name in (wrong, teammate):
        game.records[name] = {"id": _id(name), "type": DEX[name]["types"]}
    game.team = ["me", wrong]
    assert _offered(game, pokemon) is None
    assert "on your team" in fe.evolution_readiness(pokemon)["status_text"]
    game.team.append(teammate)
    assert _offered(game, pokemon) == _id(evolution)


@pytest.mark.parametrize("species", ["mantyke", "pancham"])
def test_a_victory_does_not_read_the_team(game, monkeypatch, species):
    """The check after a victory never offers these, and runs during reviews."""
    monkeypatch.setattr(fe, "party_allows", MagicMock(side_effect=AssertionError))
    window = MagicMock()
    assert not fe.check_friendship_evolution_for_pokemon(
        "me", _id(species), window, attacks=[], pokemon_defeated=100
    )
    window.ask_pokemon_evo.assert_not_called()


def test_pancham_still_needs_its_level(game):
    game.records["dark"] = {"id": 197, "type": ["Dark"]}
    game.team = ["dark"]
    assert _offered(game, _pokemon("pancham", level=31)) is None


def test_basculegion_follows_gender(game):
    for gender, evolution in (("M", "basculegion"), ("F", "basculegionf")):
        basculin = _pokemon("basculinwhitestriped", gender=gender, pokemon_defeated=100)
        assert _offered(game, basculin) == _id(evolution)
        window = MagicMock()
        offered = fe.check_friendship_evolution_for_pokemon(
            "me",
            basculin["id"],
            window,
            attacks=[],
            pokemon_defeated=100,
            gender=gender,
        )
        assert offered == _id(evolution)


@pytest.mark.parametrize(
    "species, item, now, evolution",
    [
        ("sneasel", "razor-claw", NIGHT, "weavile"),
        ("sneasel", "razor-claw", DAY, None),
        ("sneaselhisui", "razor-claw", DAY, "sneasler"),
        ("sneaselhisui", "razor-claw", NIGHT, None),
        ("gligar", "razor-fang", NIGHT, "gliscor"),
        ("gligar", "razor-fang", DAY, None),
        ("karrablast", "linking-cord", DAY, "escavalier"),
        ("shelmet", "linking-cord", DAY, "accelgor"),
        ("milcery", "love-sweet", DAY, "alcremie"),
        ("milcery", "sweet-apple", DAY, None),
        ("duraludon", "metal-alloy", DAY, "archaludon"),
    ],
)
def test_items(game, species, item, now, evolution):
    game.now = now
    found = pf.check_evolution_by_item(_id(species), ITEM_IDS[item])
    assert found == (_id(evolution) if evolution else None)


def test_the_item_hint_tells_the_time(game):
    hint = fe.evolution_readiness(_pokemon("sneasel"))["status_text"]
    assert hint == "Evolves into Weavile using a Razor Claw at night"


def test_alolan_meowth_evolves_by_friendship(game):
    meowth = _pokemon("meowthalola", friendship=159)
    assert not fe.evolution_readiness(meowth)["ready"]
    meowth["friendship"] = 160
    readiness = fe.evolution_readiness(meowth)
    assert readiness["ready"] and readiness["evo_id"] == _id("persianalola")


def test_nincada_evolves_into_ninjask(game):
    assert _offered(game, _pokemon("nincada")) == _id("ninjask")


@pytest.mark.parametrize(
    "ability, now, evolution",
    [
        ("Own Tempo", EVENING, "lycanrocdusk"),
        ("owntempo", EVENING, "lycanrocdusk"),
        ("Own Tempo", DAY, None),
        ("Own Tempo", NIGHT, None),
        ("Keen Eye", DAY, "lycanroc"),
        ("Keen Eye", EVENING, "lycanroc"),
        ("Keen Eye", NIGHT, "lycanrocmidnight"),
        (None, EVENING, "lycanroc"),
    ],
)
def test_rockruff_needs_own_tempo_for_dusk(game, ability, now, evolution):
    game.now = now
    offered = _offered(game, _pokemon("rockruff", ability=ability))
    assert offered == (_id(evolution) if evolution else None)


def test_own_tempo_rockruff_waits_for_the_evening(game):
    rockruff = _pokemon("rockruff", ability="Own Tempo")
    readiness = fe.evolution_readiness(rockruff, DAY)
    assert readiness["evo_id"] == _id("lycanrocdusk")
    assert readiness["status_text"] == "Ready — waiting for Evening (now Day)"
    assert readiness["level_ok"]
    rockruff["level"] = 24
    assert not fe.evolution_readiness(rockruff, EVENING)["ready"]
    # The PC shows "Ready to evolve in the evening" only when this is True.
    assert not fe.evolution_readiness(rockruff, DAY)["level_ok"]


def test_evening_is_the_hour_before_night(game):
    assert [h for h in range(24) if fe.is_evening(datetime(2026, 1, 1, h))] == [17]


def test_every_evolution_is_possible(game, monkeypatch):
    names = {number: name for name, number in ITEM_IDS.items()}
    monkeypatch.setattr(pf, "return_identifier_for_item_id", names.get)
    game.records.update(
        remoraid={"id": 223, "type": ["Water"]}, dark={"id": 197, "type": ["Dark"]}
    )
    game.team = ["remoraid", "dark"]
    # 1 in 100, or appearing beside another: these have tests of their own.
    skipped = UNOBTAINABLE | SAME_ID | {"shedinja", "dudunsparcethreesegment", "maushold"}

    def possible(species, target):
        moves = [target["evoMove"]] if target.get("evoMove") else []
        if target["name"] == "Sylveon":
            moves = ["moonblast"]
        wanted = target.get("actual_id") or target["species_id"]
        items = [
            number
            for name, number in ITEM_IDS.items()
            if pf.evolution_item_matches(target, name)
        ]
        for region in (None, target.get("evoRegion")):
            for game.now in (DAY, NIGHT):
                for gender in "MF":
                    game.region = region
                    for item in items:
                        found = pf.check_evolution_by_item(_id(species), item, gender)
                        if found == wanted:
                            return True
                    for nature in ("Hardy", "Modest"):
                        for iv in range(17):
                            pokemon = _pokemon(
                                species,
                                gender=gender,
                                nature=nature,
                                friendship=400,
                                attacks=moves,
                                pokemon_defeated=999,
                                evo_condition=999,
                            )
                            pokemon["iv"].update(atk=iv, spe=iv * 2)
                            ready = fe.evolution_readiness(pokemon, game.now)
                            if ready["ready"] and ready["evo_id"] == wanted:
                                return True
        return False

    impossible = []
    for species, entry in DEX.items():
        for name in entry.get("evos") or ():
            key = "".join(char for char in name.lower() if char.isalnum())
            target = DEX.get(key) or DEX[name.lower()]
            if key not in skipped and not possible(species, target):
                impossible.append(f"{species} -> {name}")
    assert impossible == []


def test_evolving_gives_the_stats_of_the_new_form():
    """EvoWindow looks a form up by its name in pokemon.csv.

    Basculegion-F and Oinkologne-F have a name of their own there, and once got
    the stats and abilities of the male.
    """
    for entry in DEX.values():
        for name in entry.get("evos") or ():
            key = pf.search_pokedex_by_id(_id_of(pf.evolution_target(DEX, name)))
            csv_name = pf.return_name_for_id(_id_of(DEX[key]))
            for field in ("types", "baseStats", "abilities"):
                assert pf.search_pokedex(csv_name, field) == DEX[key][field], csv_name


def test_every_evolution_item_can_be_used_and_shown():
    """The bag offers "Evolve" only for items with a CSV row."""
    with open(SRC / "data_files" / "pokemon_evolution.csv", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    usable = {row["trigger_item_id"] for row in rows} | {
        row["held_item_id"] for row in rows if row["evolution_trigger_id"] == "2"
    }
    # The rare forms of Sinistea and Poltchageist cannot be found here.
    rare = {"chipped-pot", "masterpiece-teacup"}
    for entry in DEX.values():
        if not entry.get("evoItem"):
            continue
        items = [n for n in ITEM_IDS if pf.evolution_item_matches(entry, n)]
        assert items, entry["evoItem"]
        for item in set(items) - rare:
            assert str(ITEM_IDS[item]) in usable, item


def test_bundled_evolution_items_have_a_picture_and_a_price():
    from Ankimon import utils

    with open(SRC / "data_files" / "items.csv", encoding="utf-8") as file:
        costs = {row["identifier"]: int(row["cost"]) for row in csv.DictReader(file)}
    for item in utils._BUNDLED_EVOLUTION_ITEMS:
        assert (SRC / "addon_sprites" / "items" / f"{item}.png").is_file(), item
        assert costs[item] > 0, item


def test_evolution_items_in_the_mart_say_what_they_do():
    from Ankimon import utils

    with open(
        SRC / "data_files" / "item_flavor_text.csv", encoding="utf-8"
    ) as file:
        english = {r["item_id"] for r in csv.DictReader(file) if r["language_id"] == "9"}
    for item in (*utils._BUNDLED_EVOLUTION_ITEMS, "peat-block", "black-augurite"):
        assert str(ITEM_IDS[item]) in english, item


def test_items_for_equivalent_evolutions_cost_the_same():
    with open(SRC / "data_files" / "items.csv", encoding="utf-8") as file:
        costs = {row["identifier"]: int(row["cost"]) for row in csv.DictReader(file)}
    sweets = [f"{n}-sweet" for n in "strawberry love berry clover flower star ribbon".split()]
    for price, items in (
        (3000, ("auspicious-armor", "malicious-armor", "metal-alloy", "fire-stone")),
        (3000, ("peat-block", "black-augurite")),
        (2200, ("sweet-apple", "tart-apple", "syrupy-apple")),
        (2000, ("cracked-pot", "unremarkable-teacup", "sachet", "whipped-dream", *sweets)),
    ):
        assert {item: costs[item] for item in items} == dict.fromkeys(items, price)
