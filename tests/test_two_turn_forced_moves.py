"""Drive the #392 battle regressions in isolated, Qt-free harness sessions."""

from functools import wraps
from pathlib import Path
import subprocess
import sys


_ROOT = Path(__file__).resolve().parents[1]


def headless_test(scenario):
    """Run the named test in a fresh interpreter, isolated from pytest's Anki stubs."""
    if __name__ == "__main__":
        return scenario

    @wraps(scenario)
    def run():
        result = subprocess.run(
            [sys.executable, __file__, scenario.__name__],
            cwd=_ROOT, capture_output=True, text=True, timeout=120,
        )
        assert result.returncode == 0, result.stdout + result.stderr

    return run


def start(main, enemy, *, settings=None, team=()):
    from harness.driver import Driver

    driver = Driver(
        seed={"main": main, "team": team},
        first_encounter=False,
        settings_overrides={
            "battle.cards_per_round": 1,
            "battle.smart_battle": False,
            **(settings or {}),
        },
    )
    driver.set_enemy(enemy)
    return driver


def review(driver, grade):
    from Ankimon import battle_loop

    events = driver.answer(grade)
    assert not [event for event in events if event["type"] == "error"], events
    turn, = [event for event in events if event["type"] == "battle"]
    return turn, battle_loop._state.new_state, events


@headless_test
def test_opponent_dig_completes_on_correct_review():
    driver = start(
        {"species": "Snorlax", "moves": ["splash"]},
        {"species": "Diglett", "moves": ["dig"]},
    )
    # First review in the session uses the initial multiplier of 1.
    review(driver, "again")
    turn, state, _ = review(driver, "again")
    assert turn["enemy_move"] == "dig"
    assert "dig" in state.opponent.active.volatile_status

    turn, state, _ = review(driver, "good")
    assert turn["enemy_move"] == "dig"
    assert turn["dmg_to_user"] > 0
    assert "dig" not in state.opponent.active.volatile_status

    turn, _, _ = review(driver, "good")
    assert turn["enemy_move"] == "splash"


@headless_test
def test_both_sides_finish_their_moves_and_the_picker_resumes():
    driver = start(
        {"species": "Gyarados", "moves": ["splash", "bounce"]},
        {"species": "Seaking", "moves": ["dive"]},
        settings={"controls.allow_to_choose_moves": True},
    )
    driver.set_move("splash")
    review(driver, "again")

    driver.set_move("bounce")
    turn, state, _ = review(driver, "again")
    assert "bounce" in state.user.active.volatile_status
    assert "dive" in state.opponent.active.volatile_status

    driver.set_move("splash")
    turn, state, events = review(driver, "good")
    assert (turn["user_move"], turn["enemy_move"]) == ("bounce", "dive")
    # Faster Gyarados misses the submerged Seaking, lands, then takes Dive.
    assert turn["dmg_to_enemy"] == 0
    assert turn["dmg_to_user"] > 0
    assert not any(e.get("dialog") == "choose_move" for e in events)
    assert "bounce" not in state.user.active.volatile_status
    assert "dive" not in state.opponent.active.volatile_status

    turn, _, events = review(driver, "good")
    assert (turn["user_move"], turn["enemy_move"]) == ("splash", "splash")
    assert any(e.get("dialog") == "choose_move" for e in events)


@headless_test
def test_opponent_dig_ends_even_when_the_target_is_immune():
    driver = start(
        {"species": "Rotom", "ability": "Levitate", "moves": ["splash"]},
        {"species": "Diglett", "moves": ["dig"]},
    )
    review(driver, "again")
    _, state, _ = review(driver, "again")
    assert "dig" in state.opponent.active.volatile_status

    turn, state, _ = review(driver, "good")
    assert turn["enemy_move"] == "dig"
    assert turn["dmg_to_user"] == 0
    assert "dig" not in state.opponent.active.volatile_status


@headless_test
def test_full_paralysis_ends_the_charged_bounce_without_damage():
    driver = start(
        {"species": "Jumpluff", "moves": ["bounce"]},
        {"species": "Gyarados", "moves": ["splash"]},
    )
    from Ankimon.poke_engine import constants

    _, state, _ = review(driver, "good")
    assert "bounce" in state.user.active.volatile_status
    state.user.active.status = constants.PARALYZED
    # Exercise the blocked outcome deterministically.
    constants.FULLY_PARALYZED_PERCENT = 1.0
    driver.services.main_pokemon.attacks = ["splash"]
    turn, state, _ = review(driver, "good")
    assert turn["user_move"] == "bounce"
    assert turn["dmg_to_enemy"] == 0
    assert state.user.active.status == constants.PARALYZED
    assert "bounce" not in state.user.active.volatile_status

    turn, _, _ = review(driver, "good")
    assert turn["user_move"] == "splash"


@headless_test
def test_leaf_guard_blocks_paralysis_only_while_sunny():
    driver = start(
        {"species": "Jumpluff", "ability": "Leaf Guard", "moves": ["splash"]},
        {"species": "Arbok", "moves": ["glare"]},
    )
    _, state, _ = review(driver, "again")
    state.weather = "sunnyday"

    turn, state, _ = review(driver, "again")
    assert turn["enemy_move"] == "glare"
    assert state.user.active.status is None

    state.weather = None
    turn, state, _ = review(driver, "again")
    assert turn["enemy_move"] == "glare"
    assert state.user.active.status == "par"


@headless_test
def test_swapping_to_same_species_does_not_transfer_the_outgoing_move():
    driver = start(
        {"species": "Diglett", "moves": ["dig", "tackle"]},
        {"species": "Blissey", "moves": ["splash"]},
        team=[{"species": "Diglett", "moves": ["tackle"]}],
        settings={"battle.heal_on_swap": True, "controls.allow_to_choose_moves": True},
    )
    from Ankimon.ankimon_profile_web.profile_data import ProfileData

    driver.set_move("dig")
    _, state, _ = review(driver, "good")
    assert "dig" in state.user.active.volatile_status

    services = driver.services
    lead_id, bench_id = [row["individual_id"] for row in services.db.get_team()]
    profile = ProfileData(None, None, services.settings, services.logger)

    def switch_to(individual_id):
        result = profile.handle_save_team([lead_id, bench_id], None, individual_id)
        assert result["ok"], result
        assert services.main_pokemon.individual_id == individual_id

    switch_to(bench_id)
    driver.set_move("tackle")
    turn, state, _ = review(driver, "good")
    assert turn["user_move"] == "tackle", turn
    assert "dig" not in state.user.active.volatile_status

    # Both switches happen between cards. The same individual is active
    # again, but its earlier commitment to Dig ended on the first switch.
    switch_to(lead_id)
    driver.set_move("dig")
    _, state, _ = review(driver, "good")
    assert "dig" in state.user.active.volatile_status
    switch_to(bench_id)
    switch_to(lead_id)
    driver.set_move("tackle")
    turn, state, _ = review(driver, "good")
    assert turn["user_move"] == "tackle", turn
    assert "dig" not in state.user.active.volatile_status


@headless_test
def test_team_switch_preserves_the_wild_pokemon_and_its_pending_move():
    driver = start(
        {"species": "Eevee", "moves": ["growl"]},
        {"species": "Gyarados", "ability": "Intimidate", "moves": ["bounce"]},
        team=[{"species": "Snorlax", "moves": ["splash"]}],
    )
    from Ankimon import battle_loop
    from Ankimon.ankimon_profile_web.profile_data import ProfileData
    from Ankimon.functions.smart_move_selection import _build_state

    _, state, _ = review(driver, "again")
    assert state.user.active.attack_boost == -1
    assert state.opponent.active.attack_boost == -1
    _, state, _ = review(driver, "again")
    assert state.opponent.active.forced_move() == "bounce"
    wild_attack = state.opponent.active.attack_boost

    services = driver.services
    ids = [row["individual_id"] for row in services.db.get_team()]
    profile = ProfileData(None, None, services.settings, services.logger)
    assert profile.handle_save_team(ids, None, ids[1])["ok"]
    preview = _build_state(
        services.main_pokemon, services.enemy_pokemon, state, battle_loop._state.mutator_full_reset
    )
    assert preview.user.active.id == "snorlax"
    assert preview.user.active.attack_boost == 0
    assert preview.opponent.active.attack_boost == wild_attack
    assert state.user.active.id == "eevee"
    turn, state, _ = review(driver, "good")
    assert (turn["user_move"], turn["enemy_move"]) == ("splash", "bounce")
    assert state.opponent.active.forced_move() is None
    assert state.user.active.attack_boost == 0
    assert state.opponent.active.attack_boost == wild_attack


@headless_test
def test_spent_terrain_seed_stays_spent_until_the_next_encounter():
    driver = start(
        {"species": "Pikachu", "held_item": "electric-seed", "moves": ["splash"]},
        {"species": "Tapukoko", "ability": "Electric Surge", "moves": ["splash"]},
        team=[{"species": "Pikachu", "held_item": "electric-seed", "moves": ["splash"]}],
    )
    from Ankimon import battle_loop
    from Ankimon.ankimon_profile_web.profile_data import ProfileData

    services = driver.services
    ids = [row["individual_id"] for row in services.db.get_team()]
    profile = ProfileData(None, None, services.settings, services.logger)
    _, state, _ = review(driver, "good")
    assert state.user.active.defense_boost == 1
    for individual_id, expected_boost in ((ids[1], 1), (ids[0], 0)):
        assert profile.handle_save_team(ids, None, individual_id)["ok"]
        _, state, _ = review(driver, "good")
        assert state.user.active.item is None
        assert state.user.active.defense_boost == expected_boost
        assert state.field == "electricterrain"
        assert services.db.get_pokemon(individual_id)["held_item"] == "electric-seed"

    # The new encounter has fresh battle items even against the same species.
    battle_loop._state.new_state = None
    _, state, _ = review(driver, "good")
    assert state.user.active.defense_boost == 1


@headless_test
def test_leaf_guard_weather_suppression_and_other_status_sources():
    driver = start(
        {"species": "Jumpluff", "ability": "Leaf Guard", "moves": ["tackle"]},
        {"species": "Arbok", "moves": ["glare"]},
    )
    _, state, _ = review(driver, "good")
    from Ankimon.poke_engine import constants
    from Ankimon.poke_engine.find_state_instructions import get_all_state_instructions
    from Ankimon.poke_engine.objects import StateMutator

    holder, opponent = state.user.active, state.opponent.active

    def effects(user_move, enemy_move):
        outcomes = get_all_state_instructions(StateMutator(state), user_move, enemy_move)
        return [step for outcome in outcomes for step in outcome.instructions]

    def received_status(steps):
        return any(step[:2] == (constants.MUTATOR_APPLY_STATUS, constants.USER) for step in steps)

    for weather, ability, item, protected in [
        (constants.DESOLATE_LAND, None, None, True),
        (constants.SUN, "cloudnine", None, False),
        (constants.SUN, "airlock", None, False),
        (constants.SUN, "neutralizinggas", None, False),
        (constants.SUN, "moldbreaker", None, False),
        (constants.SUN, None, "utilityumbrella", False),
    ]:
        state.weather, opponent.ability, holder.item = weather, ability, item
        assert received_status(effects("splash", "glare")) == (not protected), (weather, ability, item)

    # Mold Breaker only bypasses Leaf Guard for the opponent's move.
    # Rest must also lose its heal; either status orb must stay inactive.
    state.weather = constants.SUN
    opponent.ability = "moldbreaker"
    holder.hp = holder.maxhp // 2
    for item in ("flameorb", "toxicorb"):
        holder.item = item
        assert effects("rest", "splash") == []

    holder.item = None
    opponent.ability = "static"
    yawn = (constants.MUTATOR_APPLY_VOLATILE_STATUS, constants.USER, "yawn")
    assert yawn not in effects("splash", "yawn")
    assert not received_status(effects("tackle", "splash"))
    state.weather = None
    assert yawn in effects("splash", "yawn")
    assert received_status(effects("tackle", "splash"))


if __name__ == "__main__":
    sys.path.insert(0, str(_ROOT))
    for qt_module in ("aqt", "PyQt6", "PyQt5"):
        sys.modules[qt_module] = None
    globals()[sys.argv[1]]()
