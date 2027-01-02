"""**Always catch stronger Pokémon** in real battles, and the item picker beside it.

    python3 harness/checks/probe_stronger_catch.py
"""

import itertools
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from harness.driver import Driver  # noqa: E402

MANUAL, CATCH, DEFEAT, CATCH_NEW = range(4)
OWNED = 10
STATS = ("hp", "atk", "def", "spa", "spd", "spe")


def main():
    d = Driver(
        settings_overrides={
            "battle.cards_per_round": 1,
            "battle.auto_catch_wishlist": [],
            "battle.auto_catch_scope": "history",
        },
        seed={"main": {"species": "mewtwo", "level": 90, "moves": ["psychic"]}},
    )
    from Ankimon.functions import encounter_functions as ef
    from Ankimon.functions.battle_item_priority import _xp_opportunity

    services = d.services
    services.db.mark_as_caught(19)
    battle = SimpleNamespace(collected_pokemon_ids={19})
    cases = 0
    for mode, on, iv, defeat in itertools.product(
        (MANUAL, CATCH, DEFEAT, CATCH_NEW),
        (False, True),
        (OWNED - 1, OWNED, OWNED + 1),
        (False, True),
    ):
        if defeat and mode == MANUAL:
            continue  # There is nothing to override.
        case = dict(mode=mode, on=on, iv=iv, defeat=defeat)
        # Only the one Rattata, whatever the case before this one caught
        for row in services.db.get_all_pokemon():
            if row["id"] == 19:
                services.db.delete_pokemon(row["individual_id"])
        services.db.save_pokemon(
            {
                "individual_id": "owned",
                "id": 19,
                "name": "rattata",
                "level": 100,
                "iv": dict.fromkeys(STATS, OWNED),
            }
        )
        d.set_setting("battle.automatic_battle", mode)
        d.set_setting("battle.auto_catch_better_iv", on)
        d.set_enemy(id=19, level=3)
        enemy = services.enemy_pokemon
        enemy.shiny, enemy.hp, enemy.iv = False, 1, dict.fromkeys(STATS, iv)
        if defeat:
            ef._auto_battle_override = "defeat"
        stronger = on and iv > OWNED
        wanted = "catch" if mode == CATCH or stronger else "defeat"
        if defeat:
            wanted = "defeat"
        if mode == MANUAL:
            wanted = None
        else:
            # Lucky Egg is only worth it for a defeat.
            opportunity = _xp_opportunity(services.main_pokemon, enemy, battle)
            assert opportunity == (wanted == "defeat"), case
        ends = []
        for _ in range(20):
            events = d.answer("good")
            assert not any(e["type"] == "error" for e in events), (case, events)
            ends = [e["type"] for e in events if e["type"] in ("catch", "defeat")]
            if ends or enemy.hp <= 0:
                break
        assert ends == ([wanted] if wanted else []), (case, ends)
        ef.clear_auto_battle_override()
        cases += 1
    print(f"probe_stronger_catch: OK ({cases} cases)")


if __name__ == "__main__":
    main()
