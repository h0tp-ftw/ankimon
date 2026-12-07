"""When a status stops the user's move, and what the battle log says about it."""

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

_SRC = Path(__file__).resolve().parent.parent / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from Ankimon.functions import ankimon_hooks_to_poke_engine as bridge
from Ankimon.functions import battle_functions
from Ankimon.poke_engine import constants
from Ankimon.poke_engine.objects import Pokemon as EnginePokemon


class _DummyTranslator:
    def translate(self, key, **kwargs):
        templates = {
            "battle_multiplier_display": "Multiplier: {multiplier}",
            "enemy_attack_announcement": "{pokemon_name} used {attack_name}!",
            "player_attack_announcement": "{pokemon_name} used {attack_name}!",
            "pokemon_is_paralyzed": "{pokemon_name} is paralyzed! It can't move!",
            "pokemon_flinched": "{pokemon_name} flinched and couldn't move!",
        }
        tpl = templates.get(key, f"{key}:{kwargs}")
        return tpl.format(**kwargs)


def _battler(name, speed=100, status=None, moves=("Tackle",)):
    def engine_pokemon():
        return EnginePokemon(
            identifier=name,
            level=50,
            types=("normal",),
            hp=150,
            maxhp=150,
            ability="runaway",
            item=None,
            attack=100,
            defense=100,
            special_attack=100,
            special_defense=100,
            speed=speed,
            status=status,
        )

    return SimpleNamespace(
        name=name,
        display_name=name.title(),
        level=50,
        hp=150,
        current_hp=150,
        max_hp=150,
        attacks=list(moves),
        battle_status=status or "fighting",
        stats={"hp": 150, "atk": 100, "def": 100, "spa": 100, "spd": 100, "spe": speed},
        to_poke_engine_Pokemon=engine_pokemon,
    )


# --- The battle log -----------------------------------------------------------


def _battle_log(monkeypatch, battle_info, status):
    # Move-name display is locale-dependent global state; pin it.
    monkeypatch.setattr(battle_functions, "format_move_name", lambda name: name.title())
    return battle_functions.process_battle_data(
        battle_info=battle_info,
        multiplier=1.0,
        main_pokemon=_battler("pikachu", status=status),
        enemy_pokemon=_battler("rattata"),
        user_attack="tackle",
        enemy_attack="splash",
        dmg_from_user_move=0,
        dmg_from_enemy_move=0,
        user_hp_after=150,
        opponent_hp_after=150,
        battle_status=status,
        pokemon_encounter=1,
        translator=_DummyTranslator(),
        changes=[],
        review_based_damage=False,
    )


@pytest.mark.parametrize("status", ["par", "brn"])
def test_a_user_that_acted_has_its_move_announced(monkeypatch, status):
    # Burn never stops a move and paralysis usually does not; neither may hide
    # the move the user actually used.
    log = _battle_log(monkeypatch, {"instructions": [], "user_immobilized_by": None}, status)
    assert "Pikachu used Tackle!" in log
    assert "can't move" not in log


@pytest.mark.parametrize(
    "cause, message",
    [
        ("par", "Pikachu is paralyzed! It can't move!"),
        ("flinch", "Pikachu flinched and couldn't move!"),
    ],
)
def test_a_stopped_user_reports_the_cause_not_its_status(monkeypatch, cause, message):
    # The cause comes from the simulation. A burned Pokemon that flinched must
    # say it flinched, not that it is burned.
    log = _battle_log(monkeypatch, {"instructions": [], "user_immobilized_by": cause}, "brn")
    assert message in log
    assert "Pikachu used Tackle!" not in log


# --- What stopped the user, per simulated outcome -----------------------------


def _outcomes(monkeypatch, user, enemy, user_move, enemy_move, enemy_types=None):
    monkeypatch.setattr(bridge, "settings_obj", None)
    state = bridge.prepare_battle_state(user, enemy, None, 1, None)
    if enemy_types is not None:
        state.opponent.active.types = tuple(enemy_types)
    return bridge._tagged_state_instructions(
        bridge.StateMutator(state), user_move, enemy_move
    )


def _hits_opponent(outcome):
    return any(
        instr[0] == constants.DAMAGE and instr[1] == constants.OPPONENT
        for instr in outcome.instructions
    )


@pytest.mark.parametrize(
    "status, chance_stopped",
    [
        ("par", constants.FULLY_PARALYZED_PERCENT),
        ("slp", 1 - constants.WAKE_UP_PERCENT),
        ("frz", 1 - constants.THAW_PERCENT),
    ],
)
@pytest.mark.parametrize("user_speed", [300, 60], ids=["user-first", "opponent-first"])
def test_status_that_stops_the_user_is_reported(
    monkeypatch, status, chance_stopped, user_speed
):
    outcomes = _outcomes(
        monkeypatch,
        _battler("pikachu", speed=user_speed, status=status),
        _battler("rattata", speed=80),
        "tackle",
        "splash",
    )
    stopped = [outcome for outcome, cause in outcomes if cause == status]
    assert sum(outcome.percentage for outcome in stopped) == pytest.approx(chance_stopped)
    assert not any(_hits_opponent(outcome) for outcome in stopped)
    assert {cause for _, cause in outcomes} == {status, None}


@pytest.mark.parametrize("enemy_status", ["par", "slp"])
def test_the_opponents_status_never_stops_the_user(monkeypatch, enemy_status):
    # The faster opponent can be fully paralysed or stay asleep. That stops its
    # action, not the user's: a burned user must not be told "X is burned!"
    # instead of having its move announced.
    outcomes = _outcomes(
        monkeypatch,
        _battler("pikachu", speed=50, status="brn"),
        _battler("rattata", speed=300, status=enemy_status),
        "tackle",
        "tackle",
    )
    assert {cause for _, cause in outcomes} == {None}


def test_a_flinch_from_a_faster_opponent_is_reported(monkeypatch):
    outcomes = _outcomes(
        monkeypatch,
        _battler("pikachu", speed=50),
        _battler("rattata", speed=80),
        "tackle",
        "headbutt",
    )
    flinched = [outcome for outcome, cause in outcomes if cause == constants.FLINCH]
    assert flinched
    assert not any(_hits_opponent(outcome) for outcome in flinched)


def test_a_paralysed_user_that_misses_still_acted(monkeypatch):
    # A miss freezes the state just like full paralysis, but the move was used.
    outcomes = _outcomes(
        monkeypatch,
        _battler("pikachu", speed=300, status="par"),
        _battler("rattata", speed=80),
        "stoneedge",
        "splash",
    )
    assert any(
        cause is None and not _hits_opponent(outcome) for outcome, cause in outcomes
    )


def test_paralysis_is_reported_even_against_an_immune_target(monkeypatch):
    # The Electric/Ground immunity freezes the state as well. A fully paralysed
    # user is still stopped; one that passed its check attacked the immune target.
    outcomes = _outcomes(
        monkeypatch,
        _battler("pikachu", speed=300, status="par"),
        _battler("sandshrew", speed=80),
        "thunderbolt",
        "splash",
        enemy_types=["ground"],
    )
    assert {cause for _, cause in outcomes} == {"par", None}
    # The internal marker never reaches a caller.
    assert not any(
        instr[0] == bridge._STATUS_BLOCK_OPCODE
        for outcome, _ in outcomes
        for instr in outcome.instructions
    )


def test_full_paralysis_is_kept_apart_from_a_used_splash(monkeypatch):
    # Splash adds no instructions whether it is used or not, so the two outcomes
    # must not be merged into one.
    outcomes = _outcomes(
        monkeypatch,
        _battler("pikachu", speed=300, status="par", moves=("Splash",)),
        _battler("rattata", speed=80, moves=("Splash",)),
        "splash",
        "splash",
    )
    assert sorted(cause or "acted" for _, cause in outcomes) == ["acted", "par"]


@pytest.mark.parametrize("cause", ["par", None])
def test_simulation_reports_the_chosen_outcomes_cause(monkeypatch, cause):
    monkeypatch.setattr(bridge, "settings_obj", None)
    every_outcome = bridge._tagged_state_instructions
    monkeypatch.setattr(
        bridge,
        "_tagged_state_instructions",
        lambda *args: [pair for pair in every_outcome(*args) if pair[1] == cause],
    )
    battle_info, _, _, dmg_to_opponent, _, _ = bridge.simulate_battle_with_poke_engine(
        _battler("pikachu", speed=300, status="par"),
        _battler("rattata", speed=80),
        "Tackle",
        "Splash",
        mutator_full_reset=1,
        state=None,
    )
    assert battle_info["user_immobilized_by"] == cause
    assert (dmg_to_opponent > 0) is (cause is None)
