"""The chance to catch a wild Pokémon with each Poké Ball."""

import pytest

from Ankimon.functions.poke_balls import ball_bonus, catch_chance, chance_text
from Ankimon.functions.pokedex_functions import get_capture_rate, get_species_id


@pytest.mark.parametrize(
    "ball, battle, expected",
    [
        ("net-ball", {"types": ["Water"]}, 3),
        ("net-ball", {"types": ["bug", "Flying"]}, 3),
        ("net-ball", {"types": ["Fire"]}, 1),
        ("net-ball", {"types": None}, 1),
        ("dive-ball", {"types": ["Water", "Ground"]}, 3.5),
        ("dive-ball", {"types": ["Bug"]}, 1),
        ("dusk-ball", {"night": True}, 3.5),
        ("dusk-ball", {}, 1),
        ("repeat-ball", {"caught": True}, 3),
        ("repeat-ball", {}, 1),
        ("quick-ball", {"turns": 0}, 4),
        ("quick-ball", {"turns": 1}, 1),
        ("timer-ball", {"turns": 0}, 1),
        ("timer-ball", {"turns": 15}, 2.5),
        ("timer-ball", {"turns": 99}, 4),
        ("nest-ball", {"level": 5}, 3.5),
        ("nest-ball", {"level": 60}, 1),
        ("ultra-ball", {}, 2),
    ],
)
def test_ball_bonus(ball, battle, expected):
    assert ball_bonus(ball, **battle) == expected


@pytest.mark.parametrize(
    "ball, rate, hp, status, expected",
    [
        ("poke-ball", 255, 100, None, 33.3),
        ("poke-ball", 60, 100, "fighting", 7.8),
        ("poke-ball", 60, 5, None, 22.7),
        ("poke-ball", 60, 100, "slp", 15.7),
        ("poke-ball", 60, 100, "PAR", 11.8),
        ("ultra-ball", 255, 1, None, 100),
        ("master-ball", 3, 100, None, 100),
    ],
)
def test_catch_chance(ball, rate, hp, status, expected):
    chance = catch_chance(ball, rate=rate, hp=hp, max_hp=100, status=status)
    assert chance == pytest.approx(expected, abs=0.05)


def test_shown_chance_is_never_a_false_promise():
    shown = [chance_text(c) for c in (0.02, 0.39, 0.97, 1, 7.8, 99.9, 100)]
    assert shown == ["0.1", "0.4", "1", "1", "8", "99", "100"]


def test_forms_share_the_capture_rate_of_their_species():
    assert (get_capture_rate(16), get_capture_rate(150)) == (255, 3)
    assert get_species_id(10009) == 479  # Wash Rotom
    assert get_capture_rate(10009) == get_capture_rate(479) == 45
