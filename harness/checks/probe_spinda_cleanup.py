"""
harness/checks/probe_spinda_cleanup.py — painted Spinda stay only when caught.

Fights two wild Spinda through the real battle code, with stand-ins for the
sprites painted for them. Defeating the first deletes its files; catching the
second keeps them, also after the next encounter ends.

Run:  python3 harness/checks/probe_spinda_cleanup.py
"""

import os
import sys

sys.path.insert(
    0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
)

from harness.driver import Driver


def main():
    d = Driver(settings_overrides={"battle.automatic_battle": 0})
    # Imported after the Driver: it puts src/ on the path.
    from Ankimon import background_ops
    from Ankimon.functions.encryption_constant import encryption_constant
    from Ankimon.functions.spinda import SPINDA_ID
    from Ankimon.resources import pkmnimgfolder

    # There is no Anki to run background work here, so run it at once.
    background_ops.run_in_background = lambda task, on_done=None, **_: task()

    def meet(hp_iv):
        ivs = {"hp": hp_iv, "atk": 1, "def": 2, "spa": 3, "spd": 4, "spe": 5}
        # Not the defaults: the cleanup must read these from the save too.
        traits = {"gender": "F", "nature": "Hardy"}
        d.set_enemy({"species": "Spinda", "level": 5, "ivs": ivs, **traits})
        enemy = d.services.enemy_pokemon
        assert enemy.id == SPINDA_ID, enemy.id
        name = f"{encryption_constant(enemy):08x}"
        files = [
            pkmnimgfolder / "front_default_gif" / "spinda" / f"{name}.gif",
            pkmnimgfolder / "front_default" / "spinda" / f"{name}.png",
        ]
        for file in files:
            file.parent.mkdir(parents=True, exist_ok=True)
            file.touch()
        enemy.hp = enemy.current_hp = 0
        return files

    def finish(action):
        errors = [e for e in action() if e["type"] == "error"]
        assert not errors, errors

    defeated = meet(10)
    finish(d.defeat)
    assert not any(f.exists() for f in defeated), "a defeated Spinda kept its sprites"

    caught = meet(20)
    finish(d.catch)
    assert all(f.exists() for f in caught), "a caught Spinda lost its sprites"

    also_defeated = meet(30)
    finish(d.defeat)
    assert not any(f.exists() for f in also_defeated)
    assert all(f.exists() for f in caught), "a caught Spinda lost its sprites later"
    print("OK: painted Spinda sprites are kept only for caught Spinda")


if __name__ == "__main__":
    main()
