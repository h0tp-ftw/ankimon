"""Focused tests for Metronome, Sleep Talk, and Nature Power (#1214)."""

import sys
from pathlib import Path
from types import SimpleNamespace

_SRC = Path(__file__).resolve().parent.parent / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from Ankimon import poke_engine_hooks as bridge
from Ankimon.poke_engine import constants
from Ankimon.poke_engine.objects import Pokemon as EnginePokemon
from Ankimon.poke_engine_hooks import battle as battle_module
from Ankimon.poke_engine_hooks.patches import moves as moves_module


def _engine_pokemon(name, speed, ability="runaway", types=("normal",)):
    return EnginePokemon(
        identifier=name,
        level=50,
        types=list(types),
        hp=150,
        maxhp=150,
        ability=ability,
        item=None,
        attack=100,
        defense=100,
        special_attack=100,
        special_defense=100,
        speed=speed,
        status=None,
    )


def _battler(name, speed, moves, ability="runaway", types=("normal",)):
    return SimpleNamespace(
        name=name,
        display_name=name.title(),
        level=50,
        hp=150,
        current_hp=150,
        max_hp=150,
        attacks=list(moves),
        battle_status="fighting",
        stats={
            "hp": 150,
            "atk": 100,
            "def": 100,
            "spa": 100,
            "spd": 100,
            "spe": speed,
        },
        to_poke_engine_Pokemon=lambda: _engine_pokemon(name, speed, ability, types),
    )


def _turn(monkeypatch, user_move, enemy_move="Splash", user_moves=None, state=None):
    monkeypatch.setattr(battle_module, "settings_obj", None)
    user = _battler("persian", 150, user_moves or [user_move])
    enemy = _battler("rattata", 60, [enemy_move])
    battle_info, _, _, dmg_to_opponent, _, _ = bridge.simulate_battle_with_poke_engine(
        user,
        enemy,
        user_move,
        enemy_move,
        mutator_full_reset=0 if state else 1,
        state=state,
    )
    return battle_info, dmg_to_opponent


def test_metronome_calls_random_eligible_move(monkeypatch):
    seen = []

    def pick_tackle(candidates):
        seen.extend(candidates)
        assert "metronome" not in candidates
        assert "tackle" in candidates
        return "tackle"

    monkeypatch.setattr(moves_module.random, "choice", pick_tackle)

    info, dmg = _turn(monkeypatch, "Metronome")

    assert seen
    assert info["called_moves"] == {constants.USER: "tackle"}
    assert dmg > 0


def test_sleep_talk_calls_move_while_asleep_and_fails_when_waking_or_awake(monkeypatch):
    def pick_tackle(candidates):
        assert all(move[constants.ID] != "sleeptalk" for move in candidates)
        return next(move for move in candidates if move[constants.ID] == "tackle")

    monkeypatch.setattr(moves_module.random, "choice", pick_tackle)

    user = _battler("persian", 150, ["Sleep Talk", "Tackle"])
    enemy = _battler("rattata", 60, ["Splash"])

    # Staying asleep executes the called move.
    asleep_state = bridge.prepare_battle_state(user, enemy, None, 1, None)
    asleep_state.user.active.status = constants.SLEEP
    monkeypatch.setattr(constants, "WAKE_UP_PERCENT", 0.0)
    info, dmg = _turn(
        monkeypatch, "Sleep Talk", user_moves=user.attacks, state=asleep_state
    )
    assert info["called_moves"] == {constants.USER: "tackle"}
    assert dmg > 0

    # Waking up on the same turn makes Sleep Talk fail.
    wake_state = bridge.prepare_battle_state(user, enemy, None, 1, None)
    wake_state.user.active.status = constants.SLEEP
    monkeypatch.setattr(constants, "WAKE_UP_PERCENT", 1.0)
    info, dmg = _turn(
        monkeypatch, "Sleep Talk", user_moves=user.attacks, state=wake_state
    )
    assert info["called_moves"] == {constants.USER: None}
    assert dmg == 0
    assert wake_state.user.active.status is None

    # Using Sleep Talk while awake also fails.
    info, dmg = _turn(monkeypatch, "Sleep Talk", user_moves=user.attacks)
    assert info["called_moves"] == {constants.USER: None}
    assert dmg == 0


def test_nature_power_maps_terrain_to_called_move(monkeypatch):
    user = _battler("persian", 150, ["Nature Power"])
    enemy = _battler("rattata", 60, ["Splash"])
    cases = [
        (None, "triattack"),
        (constants.ELECTRIC_TERRAIN, "thunderbolt"),
        (constants.GRASSY_TERRAIN, "energyball"),
        (constants.MISTY_TERRAIN, "moonblast"),
        (constants.PSYCHIC_TERRAIN, "psychic"),
    ]
    for field, expected_move in cases:
        state = bridge.prepare_battle_state(user, enemy, None, 1, None)
        state.field = field
        info, dmg = _turn(monkeypatch, "Nature Power", state=state)
        assert info["called_moves"] == {constants.USER: expected_move}, field
        assert dmg > 0, field
