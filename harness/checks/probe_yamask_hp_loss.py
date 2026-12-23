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


def fight(foe_level, stop, new_foe_every_hit=False):
    """Answer cards badly until ``stop``; the offers, and each hit with the HP left."""
    d = Driver(
        seed={"main": {"id": YAMASK, "level": 60, "moves": ["Splash"]}},
        settings_overrides={"battle.cards_per_round": 1},
    )
    foe = dict(species="Rattata", level=foe_level, moves=["Bite"])
    d.set_enemy(**foe)
    hits, offers = [], []
    for _ in range(40):
        for event in d.answer("again"):
            assert event["type"] != "error", event
            if event["type"] == "battle":
                hits.append((event["dmg_to_user"], event["user_hp"]))
                if new_foe_every_hit and event["dmg_to_user"]:
                    d.encounter()  # a new battle, as the game starts one
                    d.set_enemy(**foe)
            elif event["type"] == "evolution_offered":
                offers.append((event["evo_id"], len(hits)))
        if offers or stop(hits):
            break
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
    print("probe_yamask_hp_loss: OK")


if __name__ == "__main__":
    main()
