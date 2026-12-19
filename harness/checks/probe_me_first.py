"""Me First against every move it can copy, and through the real battle loop.

1. Sweep: a fast Me First user faces each eligible damaging engine move, both
   used by the opponent and handed over as the copy source while the opponent
   sits the turn out. Every turn must simulate (the bridge swallows exceptions
   and returns None, which the battle loop would then crash on), keep HP in
   bounds, and copy the move unless it has higher priority. A second turn
   follows with whatever the first one forced and must simulate too.
2. Battle loop: correct answers make the wild Pokemon sit out; Me First must
   still copy an attack from its moveset and say so in the battle text.
"""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.modules["aqt"] = sys.modules["PyQt6"] = None

from harness.driver import Driver
from harness.fixtures import build_pokemon


def mon(species, moves, level):
    return build_pokemon({"species": species, "moves": moves, "level": level})


def in_bounds(state):
    return all(
        0 <= side.active.hp <= side.active.maxhp
        for side in (state.user, state.opponent)
    )


def sweep():
    from Ankimon.functions.ankimon_hooks_to_poke_engine import (
        _me_first_can_copy,
        locked_in_moves,
        pending_two_turn_moves,
        simulate_battle_with_poke_engine,
    )
    from Ankimon.poke_engine.data import all_move_json

    candidates = sorted(k for k, m in all_move_json.items() if _me_first_can_copy(m))
    assert len(candidates) > 500, len(candidates)
    assert "chatter" not in candidates
    assert not any(all_move_json[move].get("isZ") for move in candidates)

    failures = []
    for move in candidates:
        for opponent_move, copy_source in ((move, None), ("splash", move)):
            # Level 100 Ninjask outspeeds a level 5 Snorlax, so only a move with
            # more priority than Me First is out of reach.
            player = mon("Ninjask", ["mefirst"], 100)
            wild = mon("Snorlax", [move], 5)
            wild.hp = wild.max_hp = wild.current_hp = 10_000  # survive turn one
            result = simulate_battle_with_poke_engine(
                player,
                wild,
                "mefirst",
                opponent_move,
                1,
                None,
                me_first_copy_source=copy_source,
            )
            label = f"{move} ({'copy source' if copy_source else 'used'})"
            if result is None:
                failures.append(f"{label}: turn one raised")
                continue
            info, state, _, _, reset, _ = result
            if not in_bounds(state):
                failures.append(f"{label}: HP out of bounds")
            expected = move if all_move_json[move]["priority"] <= 0 else None
            if info["me_first_copied"] != expected:
                failures.append(
                    f"{label}: copied {info['me_first_copied']!r}, expected {expected!r}"
                )

            user_forced, _ = pending_two_turn_moves(state, player, reset)
            user_locked, _ = locked_in_moves(state, player, wild, reset)
            follow_up = user_forced or user_locked or "mefirst"
            result = simulate_battle_with_poke_engine(
                player,
                wild,
                follow_up,
                opponent_move,
                reset,
                state,
                me_first_copy_source=copy_source,
            )
            if result is None:
                failures.append(f"{label}: turn two ({follow_up}) raised")
            elif not in_bounds(result[1]):
                failures.append(f"{label}: turn two HP out of bounds")

    assert not failures, "\n".join(failures)
    return len(candidates)


def battle_loop():
    d = Driver(
        settings_overrides={"battle.cards_per_round": 1},
        seed={"main": {"species": "Ninjask", "level": 100, "moves": ["Me First"]}},
    )
    copied = 0
    for _ in range(30):
        d.set_enemy(species="Snorlax", level=100, moves=["Body Slam", "Yawn"])
        d.drain_events()
        events = d.answer("good")
        assert not [e for e in events if e["type"] == "error"], events
        battles = [e for e in events if e["type"] == "battle"]
        assert battles and battles[-1]["dmg_to_enemy"] > 0, battles
        text = "\n".join(e["message"] for e in events if e["type"] == "tooltip")
        assert "used Me First!\nNinjask used Body Slam!" in text, text
        copied += 1
    return copied


def main():
    Driver(first_encounter=False)
    moves = sweep()
    turns = battle_loop()
    print(
        f"OK — Me First tested {moves} moves (used and as copy source), "
        f"and {turns}/{turns} correct-answer turns through the battle loop"
    )


if __name__ == "__main__":
    main()
