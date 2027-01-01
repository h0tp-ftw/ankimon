"""Three IVs of 31 for special Pokémon, and Bottle Caps (#1583)."""

import json
import random
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from Ankimon.business import calculate_cp_from_dict
from Ankimon.functions import encounter_data, encounter_functions, gift_codes, ivs
from Ankimon.functions.auto_move_replacement import _own_stats
from Ankimon.functions.encryption_constant import encryption_constant
from Ankimon.functions.evolution_requirements import individual_evolution
from Ankimon.functions.item_usage import bottle_cap_summary, is_non_holdable
from Ankimon.functions.mobile_sync import _calculate_mobile_reward
from Ankimon.functions.pokedex_functions import search_pokedex
from Ankimon.pyobj.database_manager import AnkimonDB
from Ankimon.pyobj.pokemon_obj import PokemonObject
from Ankimon.services import services

LOW = dict.fromkeys(ivs.STATS, 4)


def record(species="garchomp", **fields):
    return {
        "individual_id": "one",
        "id": search_pokedex(species, "actual_id"),
        "name": species,
        "level": 100,
        "type": search_pokedex(species, "types"),
        "base_stats": search_pokedex(species, "baseStats"),
        "ability": "Rough Skin",
        "iv": dict(LOW),
        "ev": dict.fromkeys(ivs.STATS, 0),
        "attacks": ["tackle"],
        "nature": "hardy",
        "gender": "M",
        "shiny": False,
        "growth_rate": "slow",
        "captured_date": None,
        "tier": "Normal",
        **fields,
    }


def trained(*stats, **fields):
    return record(hyper_trained=list(stats), **fields)


def caught_with_31(*stats, **fields):
    """The same Pokémon, if it had been caught with 31 in these stats."""
    return record(iv={**LOW, **dict.fromkeys(stats, 31)}, **fields)


@pytest.fixture
def db(tmp_path, monkeypatch):
    db = AnkimonDB(db_path=tmp_path / "ivs.db")
    monkeypatch.setattr(services, "db", db)
    yield db
    db.close()


# ---------------- New Pokémon ----------------
@pytest.mark.parametrize(
    "species, special",
    [
        (150, True),  # Mewtwo
        (151, True),  # Mew
        (793, True),  # Nihilego, an Ultra Beast
        (1007, True),  # Koraidon is Paradox and Legendary
        (10043, True),  # Mega Mewtwo X
        (10169, True),  # Galarian Articuno
        (718, True),  # Zygarde, which only has its forms in the list
        (10120, True),  # Zygarde Complete
        (10301, True),  # Mega Zygarde
        (984, False),  # Great Tusk is only Paradox
        (445, False),  # Garchomp
        (10058, False),  # Mega Garchomp
        (20001, False),  # A cloak of Burmy
        (None, False),
        (999999, False),
    ],
)
def test_which_pokemon_have_three_best_ivs(species, special):
    assert ivs.has_three_best_ivs(species) is special


def test_every_special_pokemon_that_can_be_met_has_them():
    special = (
        encounter_data.LEGENDARY + encounter_data.MYTHICAL + encounter_data.ULTRA
    )
    assert [species for species in special if not ivs.has_three_best_ivs(species)] == []


def test_a_special_pokemon_has_31_in_three_random_stats():
    random.seed(1583)
    rolls = [ivs.roll_ivs(150) for _ in range(400)]
    assert all(list(roll.values()).count(31) >= 3 for roll in rolls)
    assert all(tuple(roll) == ivs.STATS for roll in rolls)
    assert all(0 <= value <= 31 for roll in rolls for value in roll.values())
    # Any stat can be one of them, and the others are still random.
    for stat in ivs.STATS:
        best = sum(roll[stat] == 31 for roll in rolls)
        assert 150 < best < 260, stat
        assert len({roll[stat] for roll in rolls}) > 20


def test_other_pokemon_roll_as_before():
    random.seed(1)
    rolled = ivs.roll_ivs(19)
    random.seed(1)
    assert rolled == {stat: random.randint(0, 31) for stat in ivs.STATS}


def test_wild_and_given_pokemon_use_these_ivs(monkeypatch):
    given = gift_codes.build_pokemon(150, 70, False)
    assert list(given["iv"].values()).count(31) >= 3

    ef = encounter_functions
    monkeypatch.setattr(ef, "settings_obj", Mock(get=lambda key, default=None: default))
    monkeypatch.setattr(ef, "get_tier", lambda *_args, **_kwargs: "Legendary")
    monkeypatch.setattr(ef, "get_all_pokemon_in_tier", lambda tier: [144])
    monkeypatch.setattr(ef, "check_id_ok", lambda pokemon_id: True)
    monkeypatch.setattr(ef, "check_min_generate_level", lambda name: 1)
    monkeypatch.setattr(ef, "_get_regional_form_lookup", lambda: {})
    for _ in range(5):
        wild = ef.generate_random_pokemon(
            70, Mock(), trainer_level=50, main_level=70, collected_ids=set()
        )
        assert wild[1] == 144 and list(wild[10].values()).count(31) >= 3


# ---------------- What a trained stat changes ----------------
@pytest.mark.parametrize("stats", [("atk",), ("hp", "spe"), ivs.STATS])
def test_a_trained_stat_counts_as_31_everywhere(stats):
    one, other = trained(*stats), caught_with_31(*stats)
    assert calculate_cp_from_dict(one) == calculate_cp_from_dict(other)
    assert AnkimonDB._pokemon_max_hp(one) == AnkimonDB._pokemon_max_hp(other)
    assert _own_stats(one, {}) == _own_stats(other, {})

    mine, theirs = PokemonObject(**one), PokemonObject(**other)
    assert mine.stats == theirs.stats and mine.cp == theirs.cp
    assert mine.max_hp == theirs.max_hp == mine.current_hp
    assert mine.to_engine_format() == theirs.to_engine_format()
    # What it was caught with is still there.
    assert mine.iv == LOW and mine.to_dict()["iv"] == LOW


def test_a_mobile_reward_counts_the_training(db):
    rewarded = trained("hp", "atk", level=20), caught_with_31("hp", "atk", level=20)
    settings = Mock(get=lambda key, default=None: default)
    for one in rewarded:
        random.seed(5)
        _calculate_mobile_reward(one, 10, {}, settings, 1, xp_share=False)
    assert rewarded[0]["stats"] == rewarded[1]["stats"]
    assert rewarded[0]["cp"] == rewarded[1]["cp"]
    assert rewarded[0]["iv"] == LOW


def test_a_trained_tyrogue_evolves_by_the_stats_on_screen():
    plain = record("tyrogue", level=20)
    assert individual_evolution(236, plain) == individual_evolution(236, {**plain, "level": 30})
    assert individual_evolution(236, {**plain, "hyper_trained": ["atk"]}) == 106  # Hitmonlee
    assert individual_evolution(236, {**plain, "hyper_trained": ["def"]}) == 107  # Hitmonchan


def test_training_keeps_what_the_ivs_decide():
    """A Spinda's spots, and what a Wurmple evolves into."""
    for nature in ("hardy", "lonely"):
        before = record("spinda", nature=nature)
        after = trained(*ivs.STATS, species="spinda", nature=nature)
        assert encryption_constant(before) == encryption_constant(after)
        assert encryption_constant(PokemonObject(**after)) == encryption_constant(before)


def test_train_says_what_is_new():
    one = record(iv={**LOW, "def": 31})
    assert ivs.train(one, ["def"]) == [] and "hyper_trained" not in one
    assert ivs.train(one, ["spe"]) == ["spe"]
    assert ivs.train(one, ["spe"]) == []
    assert ivs.train(one, ["nonsense"]) == []
    assert ivs.train(one, ivs.STATS) == ["hp", "atk", "spa", "spd"]
    assert one["hyper_trained"] == ["hp", "atk", "spa", "spd", "spe"]
    assert one["iv"] == {**LOW, "def": 31}


@pytest.mark.parametrize("damaged", [None, "atk", 7, {}, [None, ["atk"], "luck"]])
def test_damaged_training_counts_as_none(damaged):
    one = record(hyper_trained=damaged)
    assert ivs.trained_stats(one) == ()
    assert PokemonObject(**one).stats == PokemonObject(**record()).stats
    assert "hyper_trained" not in PokemonObject(**one).to_dict()


# ---------------- Saving ----------------
def test_training_survives_a_save_without_it(db):
    """Some code saves a whole record that it made before the training."""
    one = trained("atk")
    db.save_pokemon(one)
    db.save_pokemon(record(level=99))
    assert db.get_pokemon("one")["hyper_trained"] == ["atk"]
    db.save_main_pokemon(record(hyper_trained=["hp"]))
    saved = db.get_main_pokemon()
    assert saved["hyper_trained"] == ["hp", "atk"]
    # A Pokémon without training gets no empty list.
    db.save_pokemon(record(individual_id="two"))
    assert "hyper_trained" not in db.get_pokemon("two")


def test_full_hp_stays_full_after_training_hp(db):
    one = PokemonObject(**trained("hp"))
    assert one.current_hp == one.max_hp
    db.save_main_pokemon(one.to_dict())
    again = PokemonObject(**db.get_main_pokemon())
    assert (again.current_hp, again.max_hp) == (one.max_hp, one.max_hp)
    assert one.max_hp == PokemonObject(**record()).max_hp + 27


def test_training_comes_back_after_an_older_ankimon(tmp_path, monkeypatch):
    """One from before Bottle Caps drops it from each Pokémon that becomes active."""
    path = tmp_path / "shared.db"
    db = AnkimonDB(db_path=path)
    monkeypatch.setattr(services, "db", db)
    try:
        db.save_pokemon(trained("atk"))
        db.save_pokemon(trained("atk", "spe"))  # Another cap
        db.save_pokemon(record(individual_id="never"))
        for key in ("one", "never"):
            older = {k: v for k, v in db.get_pokemon(key).items() if k != "hyper_trained"}
            db.execute(
                "UPDATE captured_pokemon SET data = ? WHERE individual_id = ?",
                (db._obfuscate({**older, "level": 99, "cp": 1}), key),
            )
        db.save_pokemon(trained("hp", individual_id="gone"))
        db.delete_pokemon("gone")
    finally:
        db.close()

    db = AnkimonDB(db_path=path)
    monkeypatch.setattr(services, "db", db)
    try:
        one = db.get_pokemon("one")
        assert one["hyper_trained"] == ["atk", "spe"] and one["level"] == 99
        assert one["cp"] == calculate_cp_from_dict(one) and one["iv"] == LOW
        assert "hyper_trained" not in db.get_pokemon("never")
        assert db.get_pokemon("gone") is None
    finally:
        db.close()


def test_switching_takes_the_training_of_the_other_pokemon():
    main = PokemonObject(**trained("atk"))
    main.update_stats(level=50)
    assert main.hyper_trained == ("atk",)
    main.update_stats(**record(individual_id="two"))
    assert main.hyper_trained == ()
    main.update_stats(**trained("spe", individual_id="three"))
    assert main.hyper_trained == ("spe",)
    assert main.cp == calculate_cp_from_dict(trained("spe"))


# ---------------- The items ----------------
def test_no_pokemon_can_hold_a_bottle_cap():
    assert all(is_non_holdable(cap) for cap in ivs.BOTTLE_CAPS)
    assert is_non_holdable("Gold Bottle Cap")


def test_every_language_says_what_a_cap_does(monkeypatch):
    """The games only say that it is pretty."""
    from Ankimon.pyobj.translator import LANG_NUMBERS, Translator

    texts = set()
    for number, name in LANG_NUMBERS.items():
        monkeypatch.setattr(services, "translator", Translator(number))
        for cap in (*ivs.BOTTLE_CAPS, "Gold Bottle Cap"):
            text = bottle_cap_summary(cap)
            assert "31" in text, (name, cap)
            texts.add(text)
    folder = Path(ivs.__file__).parents[1] / "lang"
    for path in folder.glob("*_text.json"):
        words = json.loads(path.read_text(encoding="utf-8"))
        assert {words["trains_one_iv"], words["trains_all_ivs"]} <= texts, path.name
    assert bottle_cap_summary("potion") == ""


def test_bottle_caps_drop_and_are_sold(monkeypatch, tmp_path):
    from Ankimon import utils

    # Without the downloaded pictures, only what ships with the add-on is there.
    (tmp_path / "items").mkdir()
    monkeypatch.setattr(utils, "items_path", tmp_path / "items")
    monkeypatch.setattr(utils, "_random_item_cache", None)
    monkeypatch.setattr(utils, "services", SimpleNamespace(db=None))
    assert set(ivs.BOTTLE_CAPS) <= set(utils.get_review_item_pool())
    prices = {item["name"]: item["price"] for item in utils.daily_item_list()}
    # Six stats cost as much with one gold cap as with six others.
    assert prices["gold-bottle-cap"] == 6 * prices["bottle-cap"] == 30000


def test_the_bag_sends_the_player_to_the_pc():
    """It must not offer to give a cap to a Pokémon to hold."""
    pytest.importorskip("PyQt6")
    from Ankimon.pyobj.item_window import ItemWindow

    kinds = ("hp_heal_items", "fossil_pokemon", "escape_items", "poke_balls")
    bag = SimpleNamespace(
        **dict.fromkeys((*kinds, "evolution_items", "ev_items"), {}),
        _prompt_and_give_held_item=lambda item: pytest.fail("offered to hold it"),
    )
    for cap in ivs.BOTTLE_CAPS:
        answer = ItemWindow.dispatch_use(bag, cap)
        assert answer == {"ok": False, "message": "Use it in the Pokémon PC."}
        assert ItemWindow.battle_item_action(bag, cap, None) == "bag"
