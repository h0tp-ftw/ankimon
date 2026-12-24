"""Negative controls for the saved-encounter probe's event checks."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from harness.checks.probe_saved_encounter_fuzz import _play_restored


def _driver(hp=1, automatic=False):
    return SimpleNamespace(
        services=SimpleNamespace(
            enemy_pokemon=SimpleNamespace(hp=hp, max_hp=10),
            settings={"battle.automatic_battle": 2 if automatic else 0},
        ),
        answer=Mock(return_value=[]),
        defeat=Mock(return_value=[{"type": "defeat"}, {"type": "encounter"}]),
    )


def test_an_empty_answer_is_not_a_battle():
    problem, played = _play_restored(_driver())
    assert "no battle" in problem
    assert not played


def test_fainted_restore_requires_resolution_but_does_not_count_as_played():
    driver = _driver(hp=0)
    assert _play_restored(driver) == (None, False)
    driver.answer.assert_not_called()
    driver.defeat.assert_called_once_with()


def test_manual_defeat_errors_are_reported():
    driver = _driver()
    driver.answer.return_value = [{"type": "battle", "enemy_hp": 0}]
    driver.defeat.return_value = [{"type": "error", "message": "bad reward"}]
    problem, _ = _play_restored(driver)
    assert "bad reward" in problem


@pytest.mark.parametrize("automatic", [False, True])
def test_knockout_must_start_exactly_one_next_encounter(automatic):
    driver = _driver(automatic=automatic)
    battle = {"type": "battle", "enemy_hp": 0}
    for count in (0, 1, 2):
        outcome = [{"type": "defeat"}] + [{"type": "encounter"}] * count
        driver.answer.return_value = [battle, *outcome] if automatic else [battle]
        driver.defeat.return_value = outcome
        problem, played = _play_restored(driver)
        assert played
        assert (problem is None) == (count == 1)
    assert driver.defeat.call_count == (0 if automatic else 3)
