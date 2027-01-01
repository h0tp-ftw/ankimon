"""The chance to catch a wild Pokémon with each Poké Ball."""

from types import SimpleNamespace

import pytest

from Ankimon.functions.encounter_data import LEGENDARY, MYTHICAL
from Ankimon.functions.poke_balls import (
    POKE_BALLS,
    apply_friendship_bonus,
    ball_bonus,
    catch_chance,
    chance_text,
)
from Ankimon.functions.pokedex_functions import get_capture_rate, get_species_id


@pytest.mark.parametrize(
    "ball, battle, expected",
    [
        ("net-ball", {"types": ["Water"]}, 12.6),
        ("net-ball", {"types": ["bug", "Flying"]}, 12.6),
        ("net-ball", {"types": ["Fire"]}, 0.75),
        ("net-ball", {"types": None}, 0.75),
        ("dive-ball", {"types": ["Water", "Ground"]}, 12.6),
        ("dive-ball", {"types": ["Bug"]}, 0.75),
        ("dusk-ball", {"night": True}, 12.6),
        ("dusk-ball", {}, 0.75),
        ("repeat-ball", {"caught": True}, 12.6),
        ("repeat-ball", {}, 0.75),
        ("quick-ball", {"turns": 0}, 7.6),
        ("quick-ball", {"turns": 1}, 0.75),
        ("timer-ball", {"turns": 0}, 0.75),
        ("timer-ball", {"turns": 15}, 3.25),
        ("timer-ball", {"turns": 99}, 6),
        ("nest-ball", {"level": 6}, 4.75),
        ("nest-ball", {"level": 60}, 0.75),
        ("great-ball", {}, 1.5),
        ("ultra-ball", {}, 5.6),
    ],
)
def test_ball_bonus(ball, battle, expected):
    assert ball_bonus(ball, **battle) == expected


@pytest.mark.parametrize(
    "ball, rate, hp, status, expected",
    [
        ("poke-ball", 255, 100, None, 43.3),
        ("poke-ball", 25, 100, "fighting", 13.6),
        ("poke-ball", 25, 5, None, 23.1),
        ("poke-ball", 25, 100, "slp", 19.2),
        ("poke-ball", 25, 100, "PAR", 16.6),
        ("ultra-ball", 255, 1, None, 95),
        ("ultra-ball", 3, 100, None, 35.1),
        ("master-ball", 3, 100, None, 100),
    ],
)
def test_catch_chance(ball, rate, hp, status, expected):
    chance = catch_chance(ball, rate=rate, hp=hp, max_hp=100, status=status)
    assert chance == pytest.approx(expected, abs=0.05)


@pytest.mark.parametrize(
    "ball, good",
    [
        ("net-ball", {"types": ["Water"]}),
        ("dive-ball", {"types": ["Water"]}),
        ("dusk-ball", {"night": True}),
        ("repeat-ball", {"caught": True}),
    ],
)
def test_niche_balls_beat_the_others_when_they_fit(ball, good):
    def chance(name, **battle):
        return catch_chance(name, rate=3, hp=100, max_hp=100, **battle)

    assert chance(ball, turns=1, **good) == pytest.approx(79, abs=0.5)
    assert chance(ball, turns=1) == chance("poke-ball", turns=1)
    assert chance("ultra-ball") < chance("quick-ball", turns=0) < chance(ball, **good)


def test_only_a_master_ball_is_certain():
    most = {"great-ball": 92, "ultra-ball": 95, "quick-ball": 98, "master-ball": 100}
    best = {"types": ["Water"], "level": 1, "night": True, "caught": True}
    for ball in POKE_BALLS:
        for turns in (0, 99):
            chance = catch_chance(
                ball, rate=255, hp=1, max_hp=100, status="slp", turns=turns, **best
            )
            assert chance == most.get(ball, 90)


def test_shown_chance_is_never_a_false_promise():
    shown = [chance_text(c) for c in (0.02, 0.39, 0.97, 1, 7.8, 99.9, 100)]
    assert shown == ["0.1", "0.4", "1", "1", "8", "99", "100"]


def test_forms_share_the_capture_rate_of_their_species():
    assert (get_capture_rate(16), get_capture_rate(150)) == (255, 3)
    assert get_species_id(10009) == 479  # Wash Rotom
    assert get_capture_rate(10009) == get_capture_rate(479) == 45


def test_no_legendary_is_an_easy_catch():
    rates = {id_: get_capture_rate(id_) for id_ in LEGENDARY + MYTHICAL}
    assert max(rates.values()) == 45  # Rayquaza, Mew and a few others, as in the games
    # Necrozma with a form, Eternatus and Terapagos
    assert {
        rates.get(id_, get_capture_rate(id_)) for id_ in (800, 10155, 890, 1024)
    } == {3}


@pytest.mark.parametrize(
    "gain, pokemon, expected",
    [
        (1, {"pokeball": "poke-ball"}, 1),
        (6, {"pokeball": "poke-ball"}, 6),
        (1, {"pokeball": "luxury-ball"}, 2),
        (2, {"pokeball": "luxury-ball"}, 3),
        (6, {"pokeball": " Luxury-Ball "}, 9),
        (6, {"held_item": "soothe-bell"}, 9),
        (1, {"held_item": "soothe-bell", "pokeball": "luxury-ball"}, 2),
        (2, {"held_item": "soothe-bell", "pokeball": "luxury-ball"}, 4),
        (6, {"held_item": "soothe-bell", "pokeball": "luxury-ball"}, 13),
    ],
)
def test_luxury_ball_friendship_bonus(gain, pokemon, expected):
    assert apply_friendship_bonus(gain, pokemon) == expected


def _catch_with_ball(monkeypatch, ball, *, hp=3, max_hp=40, status="brn"):
    from Ankimon.functions import encounter_functions, hp_recovery
    from Ankimon.pyobj import pokemon_obj
    from Ankimon.services import services

    saved = []

    class _DB:
        def identity_token(self):
            return "test-save"

        def get_caught_ids(self):
            return {25}

        def save_pokemon(self, data, **extra):
            saved.append((data, extra))
            return True

    enemy = SimpleNamespace(
        id=25,
        name="pikachu",
        level=10,
        tier="Normal",
        hp=hp,
        battle_status=status,
        xp=0,
        shiny=False,
        gender="M",
        already_caught=False,
        base_stats={"hp": 35, "atk": 55, "def": 40, "spa": 50, "spd": 50, "spe": 90},
        iv={"hp": 15, "atk": 15, "def": 15, "spa": 15, "spd": 15, "spe": 15},
        ev={"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
        stats={"hp": max_hp, "atk": 20, "def": 20, "spa": 20, "spd": 20, "spe": 20},
        calculate_max_hp=lambda: max_hp,
        to_dict=lambda: {
            "id": 25,
            "name": "pikachu",
            "level": 10,
            "tier": "Normal",
            "base_stats": {
                "hp": 35,
                "atk": 55,
                "def": 40,
                "spa": 50,
                "spd": 50,
                "spe": 90,
            },
            "iv": {"hp": 15, "atk": 15, "def": 15, "spa": 15, "spd": 15, "spe": 15},
            "ev": {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
            "stats": {
                "hp": max_hp,
                "atk": 20,
                "def": 20,
                "spa": 20,
                "spd": 20,
                "spe": 20,
            },
            "nature": "Hardy",
        },
    )
    monkeypatch.setattr(services, "db", _DB())
    monkeypatch.setattr(services, "enemy_pokemon", None)
    monkeypatch.setattr(hp_recovery, "current_timestamp", lambda: 7000.0)
    monkeypatch.setattr(
        encounter_functions, "maybe_grant_shiny_charm", lambda *a, **kw: None
    )
    monkeypatch.setattr(
        encounter_functions, "_shiny_charm_catch_scan_save", "test-save"
    )
    encounter_functions.save_caught_pokemon(enemy, spend_item=ball)
    assert len(saved) == 1
    record, extra = saved[0]
    benched = pokemon_obj.benched_status(record["individual_id"])
    pokemon_obj.bench_status(record["individual_id"], "fighting")
    return record, extra, benched


def test_heal_ball_restores_full_hp_and_clears_status(monkeypatch):
    record, extra, benched = _catch_with_ball(
        monkeypatch, "heal-ball", hp=3, max_hp=40, status="psn"
    )
    assert record["pokeball"] == "heal-ball"
    assert record["current_hp"] == 40
    assert "hp_regen_at" not in record
    assert benched == "fighting"
    assert extra == {"spend_item": "heal-ball"}


def test_non_heal_ball_keeps_hurt_hp_status_and_starts_rest_clock(monkeypatch):
    record, extra, benched = _catch_with_ball(
        monkeypatch, "poke-ball", hp=3, max_hp=40, status="brn"
    )
    assert record["pokeball"] == "poke-ball"
    assert record["current_hp"] == 3
    assert record["hp_regen_at"] == 7000.0
    assert benched == "brn"
    assert extra == {"spend_item": "poke-ball"}


def test_luxury_ball_catch_records_ball_and_starts_rest_clock(monkeypatch):
    record, _, benched = _catch_with_ball(
        monkeypatch, "luxury-ball", hp=3, max_hp=40, status="par"
    )
    assert record["pokeball"] == "luxury-ball"
    assert record["current_hp"] == 3
    assert record["hp_regen_at"] == 7000.0
    assert benched == "par"
