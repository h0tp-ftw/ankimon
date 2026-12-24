"""Galarian Yamask evolves after losing 49 HP in one battle without fainting.

Run:  python3 harness/checks/probe_yamask_hp_loss.py
"""

import os
import sys

sys.path.insert(
    0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
)

from harness.driver import Driver

YAMASK, RUNERIGUS = 10179, 867


def fight(
    foe_level,
    stop,
    new_foe_every_hit=False,
    switch_every_hit=False,
    pain_split=False,
    main=None,
    foe=None,
    grade="again",
):
    """Answer cards badly until ``stop``; the offers, and each hit with the HP left."""
    d = Driver(
        seed={"main": {"id": YAMASK, "level": 60, "moves": ["Splash"], **(main or {})}},
        settings_overrides={"battle.cards_per_round": 1},
    )
    foe = foe or dict(species="Rattata", level=foe_level, moves=["Bite"])
    d.set_enemy(**foe)
    from Ankimon import battle_loop

    simulate = battle_loop.simulate_battle_with_poke_engine

    def simulate_with_pain_split(*args, **kwargs):
        # The engine reports a heal by Pain Split as negative damage.
        results = simulate(*args, **kwargs)
        moves = list(results[0]["instructions"])
        results[0]["instructions"] = moves + [
            ["damage", "user", -move[2]] for move in moves if move[0] == "damage"
        ]
        return results

    if pain_split:
        battle_loop.simulate_battle_with_poke_engine = simulate_with_pain_split
    hits, offers = [], []
    for _ in range(40):
        for event in d.answer(grade):
            assert event["type"] != "error", event
            if event["type"] == "battle":
                hits.append((event["dmg_to_user"], event["user_hp"]))
                if new_foe_every_hit and event["dmg_to_user"]:
                    d.encounter()  # a new battle, as the game starts one
                    d.set_enemy(**foe)
                if switch_every_hit and event["dmg_to_user"]:
                    # Out and back in before the next round.
                    battle_loop.mark_swap_turn_lost()
            elif event["type"] == "evolution_offered":
                offers.append((event["evo_id"], len(hits)))
        if offers or stop(hits):
            break
    battle_loop.simulate_battle_with_poke_engine = simulate
    return offers, hits


def main():
    # Several hits in one battle add up to 49.
    offers, hits = fight(20, lambda hits: len(hits) >= 12)
    total = 0
    for number, (damage, hp) in enumerate(hits, 1):
        total += damage
        if total >= 49:
            break
    assert hp > 0 and offers == [(RUNERIGUS, number)], (offers, hits)

    # One hit per battle never adds up, however many battles there are.
    offers, hits = fight(20, lambda hits: hits[-1][1] <= 0, new_foe_every_hit=True)
    damages = [damage for damage, _ in hits]
    assert max(damages) < 49 <= sum(damages) and not offers, (offers, hits)

    # Neither does one hit between switches, even back to the same Yamask.
    offers, hits = fight(20, lambda hits: hits[-1][1] <= 0, switch_every_hit=True)
    damages = [damage for damage, _ in hits]
    assert max(damages) < 49 <= sum(damages) and not offers, (offers, hits)

    # Healing with Pain Split takes nothing off the HP lost.
    offers, hits = fight(20, lambda hits: len(hits) >= 12, pain_split=True)
    assert offers, hits

    # HP lost to its own Life Orb counts too: the foe never hits it.
    offers, hits = fight(
        100,
        lambda hits: len(hits) >= 12,
        main={"moves": ["Night Shade"], "held_item": "life-orb"},
        foe=dict(species="Steelix", level=100, moves=["Splash"]),
        grade="good",
    )
    assert not any(damage for damage, _ in hits) and offers, (offers, hits)
    print("probe_yamask_hp_loss: OK")


if __name__ == "__main__":
    main()
