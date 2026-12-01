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
from Ankimon.poke_engine.data import all_move_json
from Ankimon.poke_engine.objects import Pokemon as EnginePokemon


class _DummyTranslator:
    def translate(self, key, **kwargs):
        templates = {
            "battle_multiplier_display": "Multiplier: {multiplier}",
            "enemy_attack_announcement": "{pokemon_name} used {attack_name}!",
            "player_attack_announcement": "{pokemon_name} used {attack_name}!",
            "pokemon_is_paralyzed": "{pokemon_name} is paralyzed! It can't move!",
            "pokemon_is_burned": "{pokemon_name} is burned!",
        }
        tpl = templates.get(key, f"{key}:{kwargs}")
        return tpl.format(**kwargs)


def _make_pokemon(name, level=50, speed=100, status=None, moves=None):
    eng = EnginePokemon(
        identifier=name,
        level=level,
        types=("normal",),
        hp=150,
        maxhp=150,
        ability="static",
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
        level=level,
        hp=eng.hp,
        current_hp=eng.hp,
        max_hp=eng.maxhp,
        attacks=moves or ["Tackle"],
        ability="static",
        type=["Normal"],
        gender="M",
        shiny=False,
        individual_id=f"id-{name}",
        battle_status=status or "fighting",
        volatile_status=set(),
        stat_stages={
            "atk": 0,
            "def": 0,
            "spa": 0,
            "spd": 0,
            "spe": 0,
            "accuracy": 0,
            "evasion": 0,
        },
        stats={
            "hp": eng.maxhp,
            "atk": eng.attack,
            "def": eng.defense,
            "spa": eng.special_attack,
            "spd": eng.special_defense,
            "spe": speed,
        },
        ev={"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0},
        to_poke_engine_Pokemon=lambda: copy_engine_pokemon(eng),
    )


def copy_engine_pokemon(eng):
    return EnginePokemon(
        identifier=eng.id,
        level=eng.level,
        types=eng.types,
        hp=eng.hp,
        maxhp=eng.maxhp,
        ability=eng.ability,
        item=eng.item,
        attack=eng.attack,
        defense=eng.defense,
        special_attack=eng.special_attack,
        special_defense=eng.special_defense,
        speed=eng.speed,
        status=eng.status,
    )


def test_paralysis_message_only_when_immobilized():
    main_pkmn = _make_pokemon("pikachu", status="par")
    enemy_pkmn = _make_pokemon("rattata")
    translator = _DummyTranslator()

    msg_acted = battle_functions.process_battle_data(
        battle_info={"instructions": [], "user_immobilized": False},
        multiplier=1.0,
        main_pokemon=main_pkmn,
        enemy_pokemon=enemy_pkmn,
        user_attack="tackle",
        enemy_attack="splash",
        dmg_from_user_move=10,
        dmg_from_enemy_move=0,
        user_hp_after=main_pkmn.hp,
        opponent_hp_after=enemy_pkmn.hp - 10,
        battle_status="par",
        pokemon_encounter=1,
        translator=translator,
        changes=[],
        review_based_damage=False,
    )
    assert "Pikachu used Tackle!" in msg_acted
    assert "paralyzed! It can't move!" not in msg_acted

    msg_blocked = battle_functions.process_battle_data(
        battle_info={"instructions": [], "user_immobilized": True},
        multiplier=1.0,
        main_pokemon=main_pkmn,
        enemy_pokemon=enemy_pkmn,
        user_attack="tackle",
        enemy_attack="splash",
        dmg_from_user_move=0,
        dmg_from_enemy_move=0,
        user_hp_after=main_pkmn.hp,
        opponent_hp_after=enemy_pkmn.hp,
        battle_status="par",
        pokemon_encounter=1,
        translator=translator,
        changes=[],
        review_based_damage=False,
    )
    assert "Pikachu is paralyzed! It can't move!" in msg_blocked
    assert "Pikachu used Tackle!" not in msg_blocked


def test_non_immobilizing_status_still_announces_move():
    main_pkmn = _make_pokemon("pikachu", status="brn")
    enemy_pkmn = _make_pokemon("rattata")
    translator = _DummyTranslator()

    msg = battle_functions.process_battle_data(
        battle_info={"instructions": []},
        multiplier=1.0,
        main_pokemon=main_pkmn,
        enemy_pokemon=enemy_pkmn,
        user_attack="tackle",
        enemy_attack="splash",
        dmg_from_user_move=10,
        dmg_from_enemy_move=0,
        user_hp_after=main_pkmn.hp,
        opponent_hp_after=enemy_pkmn.hp - 10,
        battle_status="brn",
        pokemon_encounter=1,
        translator=translator,
        changes=[],
        review_based_damage=False,
    )
    assert "Pikachu used Tackle!" in msg


def test_simulate_paralysis_tracks_user_immobilized(monkeypatch):
    monkeypatch.setattr(bridge, "settings_obj", None)
    main_pkmn = _make_pokemon("pikachu", speed=120, status=constants.PARALYZED, moves=["Tackle"])
    enemy_pkmn = _make_pokemon("rattata", speed=80, moves=["Splash"])

    # Deterministic random.choices: first pick the 75% move branch, then 25% immobilized branch.
    picks = []
    for immobilized_pick in (False, True):
        def _fake_choices(population, weights=None, k=1, _pick=immobilized_pick):
            for outcome in population:
                has_dmg = any(
                    inst[0] == constants.MUTATOR_DAMAGE and inst[1] == constants.OPPONENT
                    for inst in outcome.instructions
                )
                if _pick and not has_dmg:
                    return [outcome]
                if not _pick and has_dmg:
                    return [outcome]
            return [population[0]]

        monkeypatch.setattr(bridge.random, "choices", _fake_choices)
        battle_info, _, _, dmg_user, _, _ = bridge.simulate_battle_with_poke_engine(
            main_pkmn,
            enemy_pkmn,
            "Tackle",
            "Splash",
            mutator_full_reset=1,
            state=None,
        )
        picks.append((battle_info["user_immobilized"], dmg_user))

    assert picks[0][0] is False and picks[0][1] > 0
    assert picks[1][0] is True and picks[1][1] == 0


def test_me_first_copies_damaging_move_at_1_5x_power(monkeypatch):
    monkeypatch.setattr(bridge, "settings_obj", None)
    fast_user = _make_pokemon("persian", speed=150, moves=["Me First"])
    slow_enemy = _make_pokemon("rattata", speed=60, moves=["Tackle"])

    battle_info, _, _, dmg_mefirst, _, _ = bridge.simulate_battle_with_poke_engine(
        fast_user,
        slow_enemy,
        "Me First",
        "Tackle",
        mutator_full_reset=1,
        state=None,
    )
    assert dmg_mefirst > 0
    assert battle_info.get("mefirst_copied_move") == "Tackle"
    assert bridge._ME_FIRST_TEMP_KEY not in all_move_json

    # Compare against baseline Tackle from the same user
    _, _, _, dmg_tackle, _, _ = bridge.simulate_battle_with_poke_engine(
        _make_pokemon("persian", speed=150, moves=["Tackle"]),
        _make_pokemon("rattata", speed=60, moves=["Tackle"]),
        "Tackle",
        "Tackle",
        mutator_full_reset=1,
        state=None,
    )
    assert dmg_mefirst > dmg_tackle


def test_me_first_fails_against_status_slower_or_blocked_moves(monkeypatch):
    monkeypatch.setattr(bridge, "settings_obj", None)

    # 1. Opponent uses Splash (status move)
    info_status, _, _, dmg_status, _, _ = bridge.simulate_battle_with_poke_engine(
        _make_pokemon("persian", speed=150, moves=["Me First"]),
        _make_pokemon("rattata", speed=60, moves=["Splash"]),
        "Me First",
        "Splash",
        mutator_full_reset=1,
        state=None,
    )
    assert dmg_status == 0
    assert "mefirst_copied_move" not in info_status

    # 2. Opponent moves first (higher speed)
    info_slower, _, _, dmg_slower, _, _ = bridge.simulate_battle_with_poke_engine(
        _make_pokemon("persian", speed=50, moves=["Me First"]),
        _make_pokemon("rattata", speed=150, moves=["Tackle"]),
        "Me First",
        "Tackle",
        mutator_full_reset=1,
        state=None,
    )
    assert dmg_slower == 0
    assert "mefirst_copied_move" not in info_slower

    # 3. Opponent uses failmefirst move (Thief)
    info_blocked, _, _, dmg_blocked, _, _ = bridge.simulate_battle_with_poke_engine(
        _make_pokemon("persian", speed=150, moves=["Me First"]),
        _make_pokemon("rattata", speed=60, moves=["Thief"]),
        "Me First",
        "Thief",
        mutator_full_reset=1,
        state=None,
    )
    assert dmg_blocked == 0
    assert "mefirst_copied_move" not in info_blocked
