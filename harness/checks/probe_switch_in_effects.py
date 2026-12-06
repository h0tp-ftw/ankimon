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


if __name__ == "__main__":
    main()
    print("probe_switch_in_effects: OK")
