"""Future Sight still lands after its user has switched out, with that user's stats.

The engine looked for the user in the reserve, which Ankimon leaves empty. Every review
after the switch then ended in an error, until the player brought the user back.
"""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.modules["aqt"] = sys.modules["PyQt6"] = None

from harness.driver import Driver
from harness.fixtures import build_pokemon


def mon(species, *moves, **spec):
    return build_pokemon(
        {"species": species, "level": 50, "moves": list(moves), **spec}
    )


def main():
    Driver(first_encounter=False)
    from Ankimon import poke_engine_hooks as bridge

    def strike(*players, evolves=False):
        """Xatu foresees an attack, then ``players`` take a turn each. Returns the HP
        that the wild Blissey loses in the last one."""
        wild = mon("Blissey", "splash", level=80)
        state, reset, lost, previous = None, 1, None, None
        for player, move in ((xatu, "futuresight"), *players):
            if previous not in (None, player):
                reset = bridge.COMPANION_SWITCH
            before = wild.hp
            result = bridge.simulate_battle_with_poke_engine(
                player, wild, move, "splash", reset, state
            )
            assert result, f"{player.name}'s turn failed"
            state, reset, previous = result[1], 0, player
            lost = before - wild.hp
            assert not state.user.reserve, "nobody may wait where Roar can find them"
            if evolves:
                # No switch, but the engine no longer knows this name.
                state.user.future_sight = (state.user.future_sight[0], "natu")
        assert state.user.future_sight[0] == 0, state.user.future_sight
        return lost

    xatu = mon("Xatu", "futuresight", "splash")
    snorlax = mon("Snorlax", "splash", ev={"spa": 252})
    magikarp = mon("Magikarp", "splash")
    stayed = strike((xatu, "splash"), (xatu, "splash"))
    assert stayed > 0
    for players in ((snorlax, snorlax), (xatu, magikarp), (snorlax, magikarp)):
        names = [player.name for player in players]
        lost = strike(*((player, "splash") for player in players))
        assert lost == stayed, (names, lost, stayed)
    # The user came back in time.
    assert strike((snorlax, "splash"), (xatu, "splash")) == stayed
    assert strike((xatu, "splash"), (xatu, "splash"), evolves=True) == stayed
    print(f"probe_future_sight_switch: OK ({stayed} HP, whoever is in battle)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
