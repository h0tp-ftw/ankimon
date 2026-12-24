"""Me First, which the bridge resolves itself because the pinned engine lacks it.

Adapted from #1085 (h0tp-ftw, Nut2026), rebuilt on the per-turn markers #1131
added.
"""

import sys
from pathlib import Path
from types import SimpleNamespace

_SRC = Path(__file__).resolve().parent.parent / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from Ankimon import poke_engine_hooks as bridge
from Ankimon.poke_engine_hooks import battle as battle_module
from Ankimon.functions import battle_functions
from Ankimon.poke_engine import constants
from Ankimon.poke_engine.objects import Pokemon as EnginePokemon


def _engine_pokemon(name, speed, ability="runaway", types=("normal",)):
    return EnginePokemon(
        identifier=name,
        level=50,
        types=types,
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
        stats={"hp": 150, "atk": 100, "def": 100, "spa": 100, "spd": 100, "spe": speed},
        to_poke_engine_Pokemon=lambda: _engine_pokemon(name, speed, ability, types),
    )


def _turn(monkeypatch, user_move, enemy_move, enemy_speed=60, state=None, **kwargs):
    """One turn of a speed-150 user against an opponent; returns (battle_info, damage dealt)."""
    monkeypatch.setattr(battle_module, "settings_obj", None)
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
    assert info["me_first_copied"] == "tackle"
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
        assert info["me_first_copied"] is None, enemy_move


def test_me_first_is_blocked_by_taunt(monkeypatch):
    # The engine only sees the damaging copy, which Taunt would allow.
    user = _battler("persian", 150, ["Me First"])
    enemy = _battler("rattata", 60, ["Tackle"])
    state = bridge.prepare_battle_state(user, enemy, None, 1, None)
    state.user.active.volatile_status.add(constants.TAUNT)

    info, dmg = _turn(monkeypatch, "Me First", "Tackle", state=state)
    assert dmg == 0
    assert info["me_first_copied"] is None


def test_me_first_copies_from_the_moveset_of_a_suppressed_opponent(monkeypatch):
    # A correct answer makes the opponent use Splash; the battle loop hands Me
    # First a move from its moveset instead. The same rules apply to that move.
    info, dmg = _turn(monkeypatch, "Me First", "Splash", me_first_copy_source="Tackle")
    assert dmg > 0
    assert info["me_first_copied"] == "tackle"

    for copy_source in ("Toxic", "Quick Attack"):  # status; outprioritises Me First
        info, dmg = _turn(
            monkeypatch, "Me First", "Splash", me_first_copy_source=copy_source
        )
        assert dmg == 0, copy_source
        assert info["me_first_copied"] is None, copy_source


def test_a_copy_source_does_not_replace_a_move_the_opponent_really_used(monkeypatch):
    # The copy source stands in only for a turn the opponent sat out. One that
    # acted and used a status move makes Me First fail, as in the games.
    info, dmg = _turn(monkeypatch, "Me First", "Toxic", me_first_copy_source="Tackle")
    assert dmg == 0
    assert info["me_first_copied"] is None


def test_sample_me_first_copy_source_only_offers_copyable_moves():
    enemy = _battler("rattata", 60, ["Toxic", "Thief", "Tackle"])
    assert bridge.sample_me_first_copy_source(enemy, "Tackle") is None
    assert bridge.sample_me_first_copy_source(enemy, "Me First") == "Tackle"
    assert (
        bridge.sample_me_first_copy_source(
            _battler("rattata", 60, ["Toxic"]), "Me First"
        )
        is None
    )


def test_other_moves_report_nothing_about_me_first(monkeypatch):
    info, _ = _turn(monkeypatch, "Tackle", "Tackle")
    assert "me_first_copied" not in info


def _state(user_speed, user_ability="runaway", opponent_types=("normal",)):
    def side(active):
        return SimpleNamespace(active=active, side_conditions={"tailwind": 0})

    return SimpleNamespace(
        user=side(_engine_pokemon("persian", user_speed, user_ability)),
        opponent=side(_engine_pokemon("rattata", 120, types=opponent_types)),
        weather=None,
        field=None,
        trick_room=False,
    )


def test_me_first_excludes_chatter_and_z_moves():
    # Neither move has failmefirst in the pinned engine. Check the opponent's
    # actual move, the candidate pool and the source supplied on a Good answer.
    for move in ("chatter", "guardianofalola"):
        enemy = _battler("rattata", 60, [move])
        assert bridge.sample_me_first_copy_source(enemy, "mefirst") is None, move
        assert bridge._resolve_me_first_move(_state(200), "mefirst", move) is None, move
        assert (
            bridge._resolve_me_first_move(_state(200), "mefirst", "splash", move)
            is None
        ), move


def test_me_first_keeps_the_prankster_priority_on_the_copy():
    # Prankster lifts Me First (a status move) to +1, so a slower user can act
    # first. The damaging copy must keep that priority or the opponent slips in.
    copied = bridge._resolve_me_first_move(_state(40, "prankster"), "mefirst", "tackle")
    assert copied[constants.PRIORITY] == 1
    assert bridge._resolve_me_first_move(_state(40), "mefirst", "tackle") is None


def test_prankster_me_first_fails_against_a_dark_type():
    state = _state(200, "prankster", opponent_types=("dark",))
    assert bridge._resolve_me_first_move(state, "mefirst", "tackle") is None
    # Without Prankster, Dark types are no obstacle.
    state = _state(200, opponent_types=("dark",))
    assert bridge._resolve_me_first_move(state, "mefirst", "tackle") is not None


def test_me_first_boosts_only_moves_with_a_base_power():
    def boost(move):
        copied = bridge._resolve_me_first_move(_state(200), "mefirst", move)
        return copied.get(bridge._ME_FIRST_BOOST_KEY)

    assert boost("tackle") == 1.5
    assert boost("seismictoss") is None  # damage equals the user's level
    assert boost("fissure") is None  # OHKO: damage equals the target's HP


def _battle_log(monkeypatch, battle_info):
    monkeypatch.setattr(battle_functions, "format_move_name", lambda name: name.title())
    texts = {
        "player_attack_announcement": "{pokemon_name} used {attack_name}!",
        "move_failed": "But it failed!",
    }
    translator = SimpleNamespace(
        translate=lambda key, **kw: texts.get(key, key).format(**kw)
    )
    return battle_functions.battle_lines(
        battle_info={"instructions": [], **battle_info},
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


def test_both_names_are_moves_and_a_failure_is_an_effect(monkeypatch):
    """Settings can hide the moves or the effects."""
    lines = _battle_log(monkeypatch, {"me_first_copied": "tackle"})
    assert [line.short for line in lines if line.move][-2:] == ["Me First", "Tackle"]
    lines = _battle_log(monkeypatch, {"me_first_copied": None})
    assert [line.move for line in lines if line == "But it failed!"] == [False]


def test_the_battle_log_names_the_copied_move(monkeypatch):
    log = "\n".join(_battle_log(monkeypatch, {"me_first_copied": "tackle"}))
    assert "Persian used Me First!\nPersian used Tackle!" in log


def test_the_battle_log_says_a_failed_me_first_failed(monkeypatch):
    log = "\n".join(_battle_log(monkeypatch, {"me_first_copied": None}))
    assert "Persian used Me First!\nBut it failed!" in log
