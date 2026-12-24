"""Forms count as their species where a player looks for one or reads about it."""

import re

import pytest

from Ankimon.functions import friendship_evolution, pokedex_functions as pokedex


def test_evolutions_are_named_as_the_player_knows_them():
    evolutions = [
        *friendship_evolution.get_level_evolutions_for_species(20001),
        *friendship_evolution.get_level_evolutions_for_species(20002),
        *friendship_evolution.get_item_evolutions_for_species(10027),
    ]
    assert {evo.evo_id: evo.evo_name for evo in evolutions} == {
        10004: "Sandy Wormadam",
        10005: "Trash Wormadam",
        414: "Mothim",
        10030: "Small Gourgeist",
    }
    for id_ in (20001, 10027, 10107, 744):
        for find in (
            friendship_evolution.get_level_evolutions_for_species,
            friendship_evolution.get_item_evolutions_for_species,
            friendship_evolution.get_friendship_evolutions_for_species,
        ):
            for evo in find(id_):
                assert not re.search(
                    r"-(Sandy|Trash|Small|Alola|Dusk|Midnight)", evo.evo_name, re.I
                ), evo


def test_every_form_that_shares_a_name_can_be_told_apart():
    shared = {}
    for id_ in (entry["actual_id"] for entry in pokedex._load_pokedex_cache().values()):
        name = pokedex.get_pretty_name_for_id(id_)
        shared.setdefault(name, set()).add(id_)
    for name in pokedex._ONE_NAME_SPECIES:
        shown = {pokedex.add_form_to_name(name, id_) for id_ in shared[name]}
        assert len(shown) == len(shared[name]) > 1, name


@pytest.mark.parametrize(
    "id_,name,shown",
    [
        (10029, "Pumpkaboo", "Super Pumpkaboo"),
        (710, "Pumpkaboo", "Average Pumpkaboo"),
        (479, "Rotom", "Rotom"),
        (10009, "Motisma", "Wash Motisma"),
        (774, "Minior", "Meteor Minior"),
        (10248, "Basculegion", "Female Basculegion"),
        (10322, "Mega Tatsugiri", "Mega Tatsugiri"),
        (10100, "Alolan Raichu", "Alolan Raichu"),
        (25, "Pikachu", "Pikachu"),
        (99999, "???", "???"),
        (None, "???", "???"),
    ],
)
def test_the_form_is_added_only_to_a_name_that_leaves_it_out(id_, name, shown):
    assert pokedex.add_form_to_name(name, id_) == shown


def test_a_name_from_any_data_file_is_the_one_the_player_knows():
    # An evolved Burmy is saved as "Wormadam-plant", its name in pokemon.csv.
    for id_, row in pokedex._load_pokemon_csv_cache().items():
        for name in (row["identifier"], row["identifier"].capitalize()):
            shown = pokedex.get_pretty_name_for_name(name)
            assert shown == pokedex.get_pretty_name_for_id(id_), name
    assert pokedex.get_pretty_name_for_name("Wormadam-plant") == "Wormadam"
    assert pokedex.get_pretty_name_for_name("Lycanroc-midday") == "Lycanroc"


@pytest.mark.parametrize(
    "record,shown",
    [
        ({"id": 20001, "name": "burmysandy", "nickname": None}, "Burmy"),
        ({"id": 20001, "name": "burmysandy", "nickname": "McFly"}, "McFly"),
        # Reviving a fossil saves its internal name as the nickname.
        ({"id": 696, "name": "tyrunt", "nickname": "tyrunt"}, "Tyrunt"),
        ({"id": "10009", "name": "rotomwash"}, "Rotom"),
        ({"name": "rotomwash"}, "Rotom"),
        ({"id": 413, "name": "Wormadam-plant", "nickname": ""}, "Wormadam"),
    ],
)
def test_a_saved_pokemon_is_called_by_its_nickname_or_species(record, shown):
    assert pokedex.saved_pokemon_name(record) == shown
