"""Exercise battle entry, subsequent reviews, and Smart Battle with the pinned engine."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.modules["aqt"] = sys.modules["PyQt6"] = None

from harness.driver import Driver
from harness.fixtures import build_pokemon


def mon(species, ability, item=None):
    return build_pokemon({
        "species": species, "ability": ability, "moves": ["splash"],
        "level": 50, "held_item": item,
    })


def main():
    Driver(first_encounter=False)
    from Ankimon.functions.ankimon_hooks_to_poke_engine import simulate_battle_with_poke_engine
    from Ankimon.functions.smart_move_selection import _build_state
    from Ankimon.poke_engine import constants

    def turn(player, wild, state=None, reset=1):
        return simulate_battle_with_poke_engine(player, wild, "splash", "splash", reset, state)

    for player_fast in (False, True):
        fast, slow = mon("Ninetales", "Drought"), mon("Pelipper", "Drizzle")
        player, wild = (fast, slow) if player_fast else (slow, fast)
        assert _build_state(player, wild, None, 1).weather == constants.RAIN
        _, state, *_ = turn(player, wild)
        assert state.weather == constants.RAIN

    player, wild = mon("Gyarados", "Intimidate"), mon("Snorlax", "Immunity")
    info, state, _, _, reset, changes = turn(player, wild)
    drop = {"key": "opponent.active.attack_boost", "before": 0, "after": -1}
    assert drop in changes and not info["instructions"]
    _, state, _, _, _, changes = turn(player, wild, state, reset)
    assert state.opponent.active.attack_boost == -1 and drop not in changes
    _, state, _, _, _, changes = turn(player, wild, state, 1)
    assert state.opponent.active.attack_boost == -1 and drop in changes

    # The fast entrant can consume its seed under its own transient terrain
    # or under the slower opponent's terrain after its own item check.
    for seed, stat in (("electric-seed", "defense_boost"), ("psychic-seed", "special_defense_boost")):
        fast = mon("Tapukoko", "Electric Surge", seed)
        slow = mon("Indeedee", "Psychic Surge")
        _, state, *_ = turn(fast, slow)
        assert state.field == constants.PSYCHIC_TERRAIN
        assert getattr(state.user.active, stat) == 1 and state.user.active.item is None
        assert fast.held_item == seed


def check_intimidate():
    from Ankimon.functions.ankimon_hooks_to_poke_engine import (
        _apply_entry_ability, State, StateMutator, reset_side,
    )
    from Ankimon.poke_engine import constants

    # The target can already have stat stages or a Substitute when its
    # opponent switches in. The final two columns are the target/source Attack.
    for ability, start, item, substitute, expected, reflected in (
        ("Contrary", -6, "clear-amulet", False, -5, 0),
        ("Contrary", 6, None, False, 6, 0),
        ("Simple", 0, None, False, -2, 0),
        ("Simple", -5, None, False, -6, 0),
        ("Simple", 0, "clear-amulet", False, 0, 0),
        ("Klutz", 0, "clear-amulet", False, -1, 0),
        ("Guard Dog", 0, "clear-amulet", False, 1, 0),
        ("Guard Dog", -6, None, False, -6, 0),
        ("Mirror Armor", 0, None, False, 0, -1),
        ("Mirror Armor", 0, "clear-amulet", False, 0, 0),
        ("Contrary", 0, None, True, 0, 0),
        ("Inner Focus", 0, None, False, 0, 0),
        ("Neutralizing Gas", 0, None, False, 0, 0),
        ("Competitive", -6, None, False, -6, 0),
        ("Defiant", -6, None, False, -6, 0),
        ("Rattled", -6, None, False, -6, 0),
    ):
        source = mon("Gyarados", "Intimidate").to_poke_engine_Pokemon()
        target = mon("Eevee", ability, item).to_poke_engine_Pokemon()
        target.attack_boost = start
        if substitute:
            target.volatile_status.add(constants.SUBSTITUTE)
        state = State(reset_side(source), reset_side(target), None, None, False)
        _apply_entry_ability(StateMutator(state), constants.USER, constants.OPPONENT)
        assert (target.attack_boost, source.attack_boost) == (expected, reflected), ability
        assert target.special_attack_boost == target.speed_boost == 0, ability


if __name__ == "__main__":
    main()
    check_intimidate()
    print("probe_switch_in_effects: OK")
