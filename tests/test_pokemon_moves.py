"""Me First, which the bridge resolves itself because the pinned engine lacks it."""

import sys
from pathlib import Path
from types import SimpleNamespace

_SRC = Path(__file__).resolve().parent.parent / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from Ankimon.functions import ankimon_hooks_to_poke_engine as bridge
from Ankimon.functions import battle_functions
from Ankimon.poke_engine import constants
from Ankimon.poke_engine.objects import Pokemon as EnginePokemon


def _engine_pokemon(name, speed, ability="runaway"):
    return EnginePokemon(
        identifier=name,
        level=50,
        types=("normal",),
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


def _battler(name, speed, moves):
    return SimpleNamespace(
        name=name,
        display_name=name.title(),
        level=50,
        hp=150,
        current_hp=150,
        max_hp=150,
        attacks=list(moves),
        battle_status="fighting",
        stats={"hp": 150, "atk": 100, "def": 100, "spa": 100, "spd": 100, "spe": speed},
        to_poke_engine_Pokemon=lambda: _engine_pokemon(name, speed),
    )


def _turn(monkeypatch, user_move, enemy_move, enemy_speed=60, state=None, **kwargs):
    """One turn of a speed-150 user against an opponent; returns (battle_info, damage dealt)."""
    monkeypatch.setattr(bridge, "settings_obj", None)
    battle_info, _, _, dmg_to_opponent, _, _ = bridge.simulate_battle_with_poke_engine(
        _battler("persian", 150, [user_move]),
        _battler("rattata", enemy_speed, [enemy_move]),
        user_move,
        enemy_move,
        mutator_full_reset=0 if state else 1,
        state=state,
        **kwargs,
    )
    return battle_info, dmg_to_opponent


def test_me_first_copies_a_damaging_move_at_1_5x(monkeypatch):
    info, copied = _turn(monkeypatch, "Me First", "Tackle")
    _, direct = _turn(monkeypatch, "Tackle", "Tackle")
    assert info.get("mefirst_copied_move") == "tackle"
    assert 1.2 <= copied / direct <= 1.9


def test_me_first_boosts_a_variable_power_move_after_its_power_is_known(monkeypatch):
    # Low Kick stores base power 0 and gets its power from the target's weight
    # during damage generation; the boost has to apply after that.
    _, copied = _turn(monkeypatch, "Me First", "Low Kick")
    _, direct = _turn(monkeypatch, "Low Kick", "Low Kick")
    assert direct > 0
    assert 1.2 <= copied / direct <= 1.9


def test_me_first_does_not_boost_a_fixed_damage_move(monkeypatch):
    # A level-50 Seismic Toss deals 50 whether it was copied or not.
    _, copied = _turn(monkeypatch, "Me First", "Seismic Toss")
    _, direct = _turn(monkeypatch, "Seismic Toss", "Seismic Toss")
    assert direct == 50
    assert copied == direct


def test_me_first_fails_against_status_slower_or_uncopyable_moves(monkeypatch):
    for enemy_move, enemy_speed in [
        ("Splash", 60),  # status move
        ("Toxic", 60),  # status move
        ("Tackle", 200),  # the opponent acts first
        ("Thief", 60),  # flagged failmefirst
    ]:
        info, dmg = _turn(monkeypatch, "Me First", enemy_move, enemy_speed)
        assert dmg == 0, enemy_move
        assert "mefirst_copied_move" not in info, enemy_move


def test_me_first_is_blocked_by_taunt(monkeypatch):
    # The engine only sees the damaging copy, which Taunt would allow.
    user = _battler("persian", 150, ["Me First"])
    enemy = _battler("rattata", 60, ["Tackle"])
    state = bridge.prepare_battle_state(user, enemy, None, 1, None)
    state.user.active.volatile_status.add(constants.TAUNT)

    info, dmg = _turn(monkeypatch, "Me First", "Tackle", state=state)
    assert dmg == 0
    assert "mefirst_copied_move" not in info


def test_me_first_copies_from_the_moveset_of_a_suppressed_opponent(monkeypatch):
    # Good/Easy rounds make the opponent use Splash and hand Me First a move
    # from its moveset instead. The same rules apply to that move.
    info, dmg = _turn(monkeypatch, "Me First", "Splash", mefirst_copy_source="Tackle")
    assert dmg > 0
    assert info.get("mefirst_copied_move") == "tackle"

    for copy_source in ("Toxic", "Quick Attack"):  # status; outprioritises Me First
        info, dmg = _turn(monkeypatch, "Me First", "Splash", mefirst_copy_source=copy_source)
        assert dmg == 0, copy_source
        assert "mefirst_copied_move" not in info, copy_source


def test_sample_me_first_copy_source_only_offers_copyable_moves(monkeypatch):
    enemy = _battler("rattata", 60, ["Toxic", "Thief", "Tackle"])
    assert bridge.sample_me_first_copy_source(enemy, "Tackle") is None
    assert bridge.sample_me_first_copy_source(enemy, "Me First") == "Tackle"
    assert bridge.sample_me_first_copy_source(_battler("rattata", 60, ["Toxic"]), "Me First") is None


def _state(user_speed, user_ability="runaway"):
    def side(active):
        return SimpleNamespace(active=active, side_conditions={"tailwind": 0})

    return SimpleNamespace(
        user=side(_engine_pokemon("persian", user_speed, user_ability)),
        opponent=side(_engine_pokemon("rattata", 120)),
        weather=None,
        field=None,
        trick_room=False,
    )


def test_me_first_keeps_the_prankster_priority_on_the_copy():
    # Prankster lifts Me First (a status move) to +1, so a slower user can act
    # first. The damaging copy must keep that priority or the opponent slips in.
    copied = bridge._resolve_me_first_move(_state(40, "prankster"), "mefirst", "tackle")
    assert copied[constants.PRIORITY] == 1
    assert bridge._resolve_me_first_move(_state(40), "mefirst", "tackle") is None


def test_me_first_boosts_only_moves_with_a_base_power():
    def boost(move):
        copied = bridge._resolve_me_first_move(_state(200), "mefirst", move)
        return copied.get(bridge._ME_FIRST_BOOST_KEY)

    assert boost("tackle") == 1.5
    assert boost("seismictoss") is None  # damage equals the user's level
    assert boost("fissure") is None  # OHKO: damage equals the target's HP


def test_the_battle_log_names_the_copied_move(monkeypatch):
    monkeypatch.setattr(battle_functions, "format_move_name", lambda name: name.title())
    translator = SimpleNamespace(
        translate=lambda key, **kw: f"{kw.get('pokemon_name')} used {kw.get('attack_name')}!"
    )
    log = battle_functions.process_battle_data(
        battle_info={"instructions": [], "mefirst_copied_move": "tackle"},
        multiplier=1.0,
        main_pokemon=_battler("persian", 150, ["Me First"]),
        enemy_pokemon=_battler("rattata", 60, ["Tackle"]),
        user_attack="me first",
        enemy_attack="splash",
        dmg_from_user_move=30,
        dmg_from_enemy_move=0,
        user_hp_after=150,
        opponent_hp_after=120,
        battle_status="fighting",
        pokemon_encounter=1,
        translator=translator,
        changes=[],
        review_based_damage=False,
    )
    assert "Persian used Me First -> Tackle!" in log
