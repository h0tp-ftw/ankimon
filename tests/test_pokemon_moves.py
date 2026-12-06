import sys
from pathlib import Path
from types import SimpleNamespace

_SRC = Path(__file__).resolve().parent.parent / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from Ankimon.functions import ankimon_hooks_to_poke_engine as bridge
from Ankimon.poke_engine import constants
from Ankimon.poke_engine.data import all_move_json
from Ankimon.poke_engine.objects import Pokemon as EnginePokemon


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


def _me_first_damage(monkeypatch, user_move, enemy_move, enemy_speed=60, **kwargs):
    monkeypatch.setattr(bridge, "settings_obj", None)
    return bridge.simulate_battle_with_poke_engine(
        _make_pokemon("persian", speed=150, moves=[user_move]),
        _make_pokemon("rattata", speed=enemy_speed, moves=[enemy_move]),
        user_move,
        enemy_move,
        mutator_full_reset=1,
        state=None,
        **kwargs,
    )


def test_me_first_copies_damaging_move_at_1_5x_power(monkeypatch):
    battle_info, _, _, dmg_mefirst, _, _ = _me_first_damage(
        monkeypatch, "Me First", "Tackle"
    )
    assert dmg_mefirst > 0
    assert battle_info.get("mefirst_copied_move") == "tackle"
    assert not any(
        key.startswith(bridge._ME_FIRST_TEMP_KEY_PREFIX) for key in all_move_json
    )

    # Compare against baseline Tackle from the same user
    _, _, _, dmg_tackle, _, _ = _me_first_damage(monkeypatch, "Tackle", "Tackle")
    assert dmg_mefirst > dmg_tackle


def test_me_first_copies_variable_power_move_from_battle_context(monkeypatch):
    # Low Kick's base power comes from the target's weight during damage
    # generation. The 1.5x Me First boost must be applied after that, so the
    # copied move deals about 1.5x a direct Low Kick rather than a fraction.
    _, _, _, dmg_copied, _, _ = _me_first_damage(monkeypatch, "Me First", "Low Kick")
    _, _, _, dmg_direct, _, _ = _me_first_damage(monkeypatch, "Low Kick", "Low Kick")
    assert dmg_direct > 0
    assert 1.2 <= dmg_copied / dmg_direct <= 1.9


def test_me_first_fails_against_status_slower_or_blocked_moves(monkeypatch):
    # 1. Opponent uses Splash (status move)
    info_status, _, _, dmg_status, _, _ = _me_first_damage(
        monkeypatch, "Me First", "Splash"
    )
    assert dmg_status == 0
    assert "mefirst_copied_move" not in info_status

    # 2. Opponent uses Toxic (status move)
    info_toxic, _, _, dmg_toxic, _, _ = _me_first_damage(monkeypatch, "Me First", "Toxic")
    assert dmg_toxic == 0
    assert "mefirst_copied_move" not in info_toxic

    # 3. Opponent moves first (higher speed)
    info_slower, _, _, dmg_slower, _, _ = _me_first_damage(
        monkeypatch, "Me First", "Tackle", enemy_speed=150
    )
    assert dmg_slower == 0
    assert "mefirst_copied_move" not in info_slower

    # 4. Opponent uses a failmefirst move (Thief)
    info_blocked, _, _, dmg_blocked, _, _ = _me_first_damage(
        monkeypatch, "Me First", "Thief"
    )
    assert dmg_blocked == 0
    assert "mefirst_copied_move" not in info_blocked


def test_me_first_does_not_boost_a_fixed_damage_move(monkeypatch):
    # Me First multiplies base power, so a copied move whose damage has its own
    # rule keeps that rule: a level-50 Seismic Toss deals 50 either way.
    _, _, _, dmg_copied, _, _ = _me_first_damage(monkeypatch, "Me First", "Seismic Toss")
    _, _, _, dmg_direct, _, _ = _me_first_damage(
        monkeypatch, "Seismic Toss", "Seismic Toss"
    )
    assert dmg_direct == 50
    assert dmg_copied == dmg_direct


def test_me_first_is_blocked_by_taunt(monkeypatch):
    # Taunt forbids the selected status move. Me First must fail before the
    # damaging copy is substituted, or the engine's cannot_use_move check would
    # pass on the copy and let a Taunted Me First deal damage.
    monkeypatch.setattr(bridge, "settings_obj", None)
    main_pkmn = _make_pokemon("persian", speed=150, moves=["Me First"])
    enemy_pkmn = _make_pokemon("rattata", speed=60, moves=["Tackle"])
    state = bridge.prepare_battle_state(main_pkmn, enemy_pkmn, None, 1, None)
    state.user.active.volatile_status.add(constants.TAUNT)

    info, _, _, dmg, _, _ = bridge.simulate_battle_with_poke_engine(
        main_pkmn, enemy_pkmn, "Me First", "Tackle", mutator_full_reset=0, state=state
    )
    assert dmg == 0
    assert "mefirst_copied_move" not in info


def test_me_first_copies_suppressed_opponent_moveset_move(monkeypatch):
    # Good/Easy rounds suppress the opponent's action (Splash) and supply a
    # damaging move from its moveset for Me First to copy instead.
    info, _, _, dmg, _, _ = _me_first_damage(
        monkeypatch, "Me First", "Splash", mefirst_copy_source="Tackle"
    )
    assert dmg > 0
    assert info.get("mefirst_copied_move") == "tackle"


def test_me_first_rejects_a_status_copy_source(monkeypatch):
    info, _, _, dmg, _, _ = _me_first_damage(
        monkeypatch, "Me First", "Splash", mefirst_copy_source="Toxic"
    )
    assert dmg == 0
    assert "mefirst_copied_move" not in info


def test_me_first_temp_key_is_unique_per_simulation(monkeypatch):
    monkeypatch.setattr(bridge, "settings_obj", None)
    seen = []
    original = bridge._tagged_state_instructions

    def observe(mutator, user_move, opponent_move):
        seen.append(user_move)
        assert user_move in all_move_json
        return original(mutator, user_move, opponent_move)

    monkeypatch.setattr(bridge, "_tagged_state_instructions", observe)
    for _ in range(2):
        _me_first_damage(monkeypatch, "Me First", "Tackle")

    keys = [key for key in seen if key.startswith(bridge._ME_FIRST_TEMP_KEY_PREFIX)]
    assert len(keys) == 2
    assert keys[0] != keys[1]


def _battle_side(active):
    return SimpleNamespace(active=active, side_conditions={"tailwind": 0})


def _me_first_state(user_active, opponent_active):
    return SimpleNamespace(
        user=_battle_side(user_active),
        opponent=_battle_side(opponent_active),
        weather=None,
        field=None,
        trick_room=False,
    )


def test_me_first_prankster_copy_keeps_the_effective_priority():
    # A slower Prankster user may act first because Prankster lifts Me First (a
    # status move) to +1. The copied attack is a damaging move, so it must carry
    # that same effective priority or it drops to 0 and a faster opponent slips
    # in before it.
    slow_prankster = EnginePokemon(
        identifier="sableye",
        level=50,
        types=("dark", "ghost"),
        hp=150,
        maxhp=150,
        ability="prankster",
        item=None,
        attack=100,
        defense=100,
        special_attack=100,
        special_defense=100,
        speed=40,
        status=None,
    )
    fast_enemy = EnginePokemon(
        identifier="rattata",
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
        speed=120,
        status=None,
    )

    copied = bridge._resolve_me_first_move(
        _me_first_state(slow_prankster, fast_enemy), "mefirst", "tackle"
    )
    assert copied is not None
    assert copied[constants.PRIORITY] == 1
    assert copied[bridge._ME_FIRST_BOOST_KEY] == 1.5
    assert constants.BASE_POWER not in copied or copied[constants.BASE_POWER] == 40

    # Without Prankster the same slower user cannot move first at all.
    slow_prankster.ability = "keeneye"
    assert (
        bridge._resolve_me_first_move(
            _me_first_state(slow_prankster, fast_enemy), "mefirst", "tackle"
        )
        is None
    )
