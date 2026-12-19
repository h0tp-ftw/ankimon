"""
harness/checks/probe_flee_and_resume.py — no free rerolls, and fleeing works.

1. Resume: the current wild encounter (species, level, IVs, moves, shiny, HP)
   survives a restart. Closing and reopening Anki used to roll a brand-new
   encounter, which made restarting a free reroll. This plays a few turns, saves
   the encounter the way closing the profile does, boots a FRESH session on a
   copy of the save, and restores it the way startup.py does
   (load_current_encounter -> check_id_ok -> apply_saved_encounter).
2. Flee: a flee queued from the Ankimon > Game menu ends the battle on the
   next battle turn with no exp and no capture, and rolls a new encounter. It
   does nothing before that turn, and does not fire on a fainted enemy (that
   is the catch/defeat decision).
3. Flee from the move popup: choosing Flee instead of a move ends the battle on
   that same turn, with the same outcome.

Run:  python3 harness/checks/probe_flee_and_resume.py
"""

import os
import shutil
import sys
import tempfile

sys.path.insert(
    0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
)

from harness.driver import Driver

SIGNATURE = ("name", "id", "level", "shiny", "gender", "nature", "tier", "ability")


def _no_errors(events, what):
    for e in events:
        if e["type"] == "error":
            raise RuntimeError("error event during %s: %r" % (what, e))
    return events


def _signature(p):
    sig = {k: getattr(p, k) for k in SIGNATURE}
    sig.update(iv=dict(p.iv), ev=dict(p.ev), attacks=list(p.attacks))
    return sig


def check_resume():
    d = Driver(
        seed={"main": {"species": "Gengar", "level": 50, "moves": ["Shadow Ball"]}},
        settings_overrides={"battle.cards_per_round": 1},
    )
    # Imported after the Driver: it puts src/ on the path.
    from Ankimon.functions.encounter_functions import check_id_ok
    from Ankimon.functions.encounter_persistence import (
        apply_saved_encounter,
        load_current_encounter,
        save_current_encounter,
    )

    # A real roll saves itself as soon as it appears.
    _no_errors(d.encounter(), "encounter")
    s = d.services
    rolled = _signature(s.enemy_pokemon)
    stored = load_current_encounter(s.db)
    assert stored is not None and stored["name"] == rolled["name"], (
        "a new encounter must be saved as soon as it is rolled",
        stored,
        rolled,
    )

    # Wound it, then save the way profile close does.
    for _ in range(30):
        _no_errors(d.answer("good"), "answer")
        if 0 < s.enemy_pokemon.hp < s.enemy_pokemon.max_hp:
            break
    if s.enemy_pokemon.hp <= 0 or s.enemy_pokemon.hp == s.enemy_pokemon.max_hp:
        s.enemy_pokemon.hp = s.enemy_pokemon.current_hp = max(
            1, s.enemy_pokemon.max_hp // 2
        )
    before = _signature(s.enemy_pokemon)
    before_hp = (s.enemy_pokemon.hp, s.enemy_pokemon.max_hp)
    assert save_current_encounter(s.db, s.enemy_pokemon)

    # Restart: a fresh session on a copy of the save (its own random first
    # encounter stands in for the old always-reroll), then resume as startup does.
    saved = os.path.join(tempfile.mkdtemp(), "save.db")
    shutil.copy(os.path.join(d.env.user_path, "ankimon.db"), saved)
    d2 = Driver(db=saved, first_encounter=False)
    data = load_current_encounter(d2.services.db)
    assert data is not None, "saved encounter missing after restart"
    assert check_id_ok(data["id"]), "saved encounter rejected by gen settings"
    apply_saved_encounter(d2.services.enemy_pokemon, data)
    after = _signature(d2.services.enemy_pokemon)
    after_hp = (d2.services.enemy_pokemon.hp, d2.services.enemy_pokemon.max_hp)
    assert after == before, ("encounter changed across restart", before, after)
    assert after_hp == before_hp, ("HP changed across restart", before_hp, after_hp)
    # And the resumed battle is playable.
    for _ in range(5):
        _no_errors(d2.answer("good"), "answer after resume")
    print(
        "resume: %s Lv%s HP %s/%s survived the restart"
        % (before["name"], before["level"], before_hp[0], before_hp[1])
    )


def check_flee():
    d = Driver(
        seed={"main": {"species": "Magikarp", "level": 5, "moves": ["Splash"]}},
        settings_overrides={"battle.cards_per_round": 2},
    )
    s = d.services
    _no_errors(d.set_enemy(species="Snorlax", level=60), "set_enemy")
    state0 = d.get_state()

    s.tracker.flee_requested = True
    # First card: not a battle turn yet, so nothing happens.
    evs = _no_errors(d.answer("good"), "answer 1")
    assert not any(e["type"] == "flee" for e in evs), "fled before the battle turn"
    assert s.enemy_pokemon.name.lower() == "snorlax" and s.tracker.flee_requested

    # Second card completes the round: flee instead of fighting.
    evs = _no_errors(d.answer("good"), "answer 2")
    types = [e["type"] for e in evs]
    assert "flee" in types, ("expected a flee event", types)
    assert "encounter" in types, ("expected a new encounter after fleeing", types)
    assert "battle" not in types, ("no attacks on the turn you flee", types)
    assert not s.tracker.flee_requested, "flee flag must clear"
    state1 = d.get_state()
    assert state1["collection"]["count"] == state0["collection"]["count"], (
        "flee must not catch"
    )
    assert state1["main"]["xp"] == state0["main"]["xp"], "flee must not give exp"
    assert state1["trainer"]["xp"] == state0["trainer"]["xp"], (
        "flee must not give trainer xp"
    )

    # Battle carries on normally afterwards.
    for _ in range(4):
        _no_errors(d.answer("good"), "answer after flee")

    # Fainted enemy: the queued flee does not fire (catch/defeat is pending),
    # and resolving that decision clears it.
    _no_errors(d.set_enemy(species="Pidgey", level=3, hp=0), "set_enemy fainted")
    s.tracker.flee_requested = True
    for _ in range(2):
        evs = _no_errors(d.answer("good"), "answer on fainted enemy")
        assert not any(e["type"] == "flee" for e in evs), "fled from a fainted enemy"
    _no_errors(d.defeat(), "defeat")
    assert not s.tracker.flee_requested, "a new encounter must clear a queued flee"
    print(
        "flee: ends the battle on the next turn, no exp/capture, new encounter rolled"
    )


def check_flee_from_move_popup():
    d = Driver(
        seed={"main": {"species": "Magikarp", "level": 5, "moves": ["Splash"]}},
        settings_overrides={
            "battle.cards_per_round": 1,
            "controls.allow_to_choose_moves": True,
        },
    )
    from Ankimon.ui_port import FLEE_CHOICE

    s = d.services
    _no_errors(d.set_enemy(species="Snorlax", level=60), "set_enemy")
    state0 = d.get_state()

    d.set_move(FLEE_CHOICE)
    evs = _no_errors(d.answer("again"), "answer choosing flee")
    types = [e["type"] for e in evs]
    assert types.count("flee") == 1, ("expected a flee event", types)
    assert "encounter" in types, ("expected a new encounter after fleeing", types)
    assert "battle" not in types, ("no attacks on the turn you flee", types)
    state1 = d.get_state()
    assert state1["collection"]["count"] == state0["collection"]["count"], (
        "flee must not catch"
    )
    assert state1["main"]["xp"] == state0["main"]["xp"], "flee must not give exp"
    assert state1["main"]["hp"] == state0["main"]["hp"], "the enemy must not attack"

    # Choosing a move again fights the new encounter as usual.
    d.set_move("splash")
    types = [e["type"] for e in _no_errors(d.answer("good"), "answer after flee")]
    assert "battle" in types and "flee" not in types, types
    print("flee from the move popup: ends the battle on that turn")


def check_shadow_tag_blocks_flee():
    """A wild Mega Gengar's Shadow Tag keeps the player in battle (#1143)."""
    for chosen in (False, True):
        d = Driver(
            seed={"main": {"species": "Magikarp", "level": 5, "moves": ["Splash"]}},
            settings_overrides={
                "battle.cards_per_round": 1,
                "controls.allow_to_choose_moves": chosen,
            },
        )
        s = d.services
        _no_errors(d.set_enemy(id=10038, level=60), "set_enemy Mega Gengar")
        assert s.enemy_pokemon.ability == "Shadow Tag", s.enemy_pokemon.ability
        if chosen:
            from Ankimon.ui_port import FLEE_CHOICE

            d.set_move(FLEE_CHOICE)
        else:
            s.tracker.flee_requested = True
        evs = _no_errors(d.answer("good"), "answer while trapped")
        types = [e["type"] for e in evs]
        assert "flee" not in types and "flee_trapped" in types, types
        assert "battle" in types, ("the turn is fought instead", types)
        assert not s.tracker.flee_requested, "a blocked flee must not stay queued"
        assert s.enemy_pokemon.id == 10038, "still facing Mega Gengar"

    # A Ghost-type gets away from Shadow Tag.
    d = Driver(
        seed={"main": {"species": "Gastly", "level": 5, "moves": ["Lick"]}},
        settings_overrides={"battle.cards_per_round": 1},
    )
    _no_errors(d.set_enemy(id=10038, level=60), "set_enemy Mega Gengar")
    d.services.tracker.flee_requested = True
    types = [e["type"] for e in _no_errors(d.answer("good"), "Ghost flees")]
    assert "flee" in types, types
    print("shadow tag: blocks fleeing from a wild Mega Gengar, except for a Ghost-type")


def main():
    check_resume()
    check_flee()
    check_flee_from_move_popup()
    check_shadow_tag_blocks_flee()
    print("probe_flee_and_resume: OK")


if __name__ == "__main__":
    main()
