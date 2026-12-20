"""
harness/checks/probe_saved_encounter_fuzz.py — a saved encounter is either
rejected on load, or it restores into a battle that plays.

The wild encounter is stored in the save as JSON (encounter_persistence.py),
and a save can be old, hand-edited, half-written or from another version. The
loader's contract is: anything malformed returns None, and startup rolls a new
encounter. Review of #1122 found three records that the loader accepted but
the battle could not use (attacks=[123], attacks=["   "], and a level-101
encounter wrongly rejected). Each was found one at a time, by reading.

This probe states the contract once and checks it against a few hundred
generated records. Starting from real rolled encounters, it breaks one to three
fields per case (drops them, changes their type, empties them, puts junk inside
lists and dicts) and drives the startup path on each:

  load_current_encounter -> check_id_ok -> apply_saved_encounter -> battle turns

and fails if
  * load_current_encounter raises (it must return None instead),
  * the restored battle emits an error event or raises,
  * the enemy's HP leaves [0, max_hp], or max_hp is not positive.

A record that loads but that apply_saved_encounter cannot apply is tolerated:
startup (_apply_first_enemy) catches that and rolls a new encounter. A record
that applies and then breaks every turn is not: the player is stuck with it,
and the profile-close save writes it back.

Deterministic: the same seed gives the same cases. Zero-dep (no hypothesis).

Run:  python3 harness/checks/probe_saved_encounter_fuzz.py [cases] [seed]
"""

import copy
import json
import os
import random
import sys
import traceback

sys.path.insert(
    0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
)

from harness.driver import Driver  # noqa: E402

CASES = 300
SEED = 1122
TURNS = 3
# Real encounters to mutate: a plain one, a dual type, a form id >= 10000, a
# high level (above the default cap, valid with misc.remove_level_cap).
BASES = (
    {"species": "Rattata", "level": 5},
    {"species": "Gyarados", "level": 40},
    {"id": 10038, "level": 60},  # Mega Gengar
    {"species": "Snorlax", "level": 101},
)

_JUNK_STRINGS = ("", "   ", "???", "x" * 300, "Ünïcödé", "123", "null", "None")
_JUNK_SCALARS = (None, True, False, 0, -1, 1, 7.5, -7.5, 10**9, -(10**9))


def _junk(rng, depth=0):
    """Any JSON value: what a corrupted or foreign save could hold."""
    roll = rng.random()
    if roll < 0.35 or depth >= 2:
        return rng.choice(_JUNK_SCALARS)
    if roll < 0.7:
        return rng.choice(_JUNK_STRINGS)
    if roll < 0.85:
        return [_junk(rng, depth + 1) for _ in range(rng.randint(0, 3))]
    return {rng.choice(_JUNK_STRINGS + ("hp", "atk")): _junk(rng, depth + 1)
            for _ in range(rng.randint(0, 3))}


def _break_value(rng, value):
    """A plausible-but-wrong replacement for ``value``, often of the same shape."""
    if rng.random() < 0.3:
        return _junk(rng)
    if isinstance(value, bool):
        return rng.choice((not value, 1, "true", None))
    if isinstance(value, int):
        return rng.choice((0, -1, -value, value * 1000, float(value), str(value), None, True))
    if isinstance(value, str):
        return rng.choice(_JUNK_STRINGS + (value.upper(), value + " ", 5))
    if isinstance(value, list):
        out = list(value)
        choice = rng.randrange(5)
        if choice == 0:
            return []
        if choice == 1 and out:
            out[rng.randrange(len(out))] = _junk(rng)
            return out
        if choice == 2:
            return out * 3
        if choice == 3:
            return out + [_junk(rng)]
        return {"0": out}
    if isinstance(value, dict):
        out = dict(value)
        choice = rng.randrange(5)
        if choice == 0:
            return {}
        if choice == 1 and out:
            del out[rng.choice(sorted(out))]
            return out
        if choice == 2 and out:
            out[rng.choice(sorted(out))] = _junk(rng)
            return out
        if choice == 3:
            out[rng.choice(_JUNK_STRINGS)] = _junk(rng)
            return out
        return list(out.values())
    return _junk(rng)


def make_case(rng, base):
    """(record, description): ``base`` with one to three fields broken."""
    if rng.random() < 0.04:
        value = _junk(rng)
        return value, "the whole record replaced by %r" % (value,)
    record = copy.deepcopy(base)
    changes = []
    for field in rng.sample(sorted(record), rng.randint(1, 3)):
        if rng.random() < 0.2:
            del record[field]
            changes.append("%s removed" % field)
        else:
            record[field] = _break_value(rng, record[field])
            changes.append("%s=%r" % (field, record[field]))
    # The save stores JSON: round-trip so tuples, sets and int keys look as they
    # would after a restart.
    return json.loads(json.dumps(record)), "; ".join(changes)


def _bases(d):
    from Ankimon.functions.encounter_persistence import encounter_to_dict

    out = []
    for spec in BASES:
        d.set_enemy(**spec)
        out.append(json.loads(json.dumps(encounter_to_dict(d.services.enemy_pokemon))))
    return out


def _as_after_restart():
    """Drop the battle engine's state, as a restart does before the restore.

    The engine keeps its state between turns while the enemy's (name,
    individual_id) is unchanged, and a wild Pokemon has no individual_id. In
    the add-on a restore only runs at startup, with no state yet, and a new
    encounter (new_pokemon) clears it. Without this, two cases whose enemies
    share a junk name would fight with the earlier case's HP.
    """
    from Ankimon.battle_loop import _state

    _state.new_state = None
    _state.mutator_full_reset = 1



def _hp_problem(ep, when):
    """Why the enemy's HP is out of range, or None. A record that restores
    with max_hp <= 0 also starts at 0 HP, so this must run before the loop's
    0-HP exit as well as after each turn."""
    if not (isinstance(ep.max_hp, int) and ep.max_hp > 0):
        return "%s: enemy max_hp is %r" % (when, ep.max_hp)
    if not 0 <= ep.hp <= ep.max_hp:
        return "%s: enemy hp %r outside [0, %r]" % (when, ep.hp, ep.max_hp)
    return None

def check_case(d, record):
    """(problem, played): what broke (None if the contract holds), and whether
    the record was restored and fought."""
    from Ankimon.functions.encounter_functions import check_id_ok
    from Ankimon.functions.encounter_persistence import (
        ENCOUNTER_KEY,
        apply_saved_encounter,
        load_current_encounter,
    )

    s = d.services
    s.db.set_user_data(ENCOUNTER_KEY, record)
    try:
        data = load_current_encounter(s.db)
    except Exception:
        return "load_current_encounter raised:\n" + traceback.format_exc(limit=4), False
    if data is None:
        return None, False
    try:
        if not check_id_ok(data["id"]):
            return None, False  # startup rolls a new one: the generation is off
    except Exception:
        return "check_id_ok raised on an accepted record:\n" + traceback.format_exc(limit=4), False
    try:
        apply_saved_encounter(s.enemy_pokemon, data)
        s.tracker.randomize_battle_scene()
    except Exception:
        return None, False  # startup's fallback: it rolls a new encounter
    d.drain_events()
    _as_after_restart()

    ep = s.enemy_pokemon
    problem = _hp_problem(ep, "after restore")
    if problem:
        return problem, True
    for turn in range(TURNS):
        if ep.hp <= 0:
            break  # a 0-HP encounter goes to the catch/defeat choice
        try:
            events = d.answer("good")
        except Exception:
            return "turn %d raised:\n%s" % (turn + 1, traceback.format_exc(limit=6)), True
        errors = [e for e in events if e.get("type") == "error"]
        if errors:
            return "turn %d emitted an error event: %r" % (turn + 1, errors[0]), True
        problem = _hp_problem(ep, "turn %d" % (turn + 1))
        if problem:
            return problem, True
        if any(e.get("type") == "encounter" for e in events):
            break  # the battle ended and a new encounter replaced this one
    return None, True


def main(argv):
    cases = int(argv[1]) if len(argv) > 1 else CASES
    seed = int(argv[2]) if len(argv) > 2 else SEED
    rng = random.Random(seed)
    d = Driver(
        seed={"main": {"species": "Machamp", "level": 60, "moves": ["Tackle"]}},
        settings_overrides={"battle.cards_per_round": 1},
    )
    bases = _bases(d)

    failures, played = [], 0
    for i in range(cases):
        base = bases[i % len(bases)]
        record, change = make_case(rng, base)
        problem, fought = check_case(d, record)
        played += fought
        if problem is not None:
            failures.append((i, base["name"], change, problem))
        # Start each case from a healthy battle, whatever the last one left.
        d.set_enemy(species="Rattata", level=5)

    if failures:
        print("FAIL: %d/%d saved-encounter cases broke the contract (seed %d)\n"
              % (len(failures), cases, seed))
        seen = set()
        for i, name, change, problem in failures:
            first_line = problem.splitlines()[0]
            key = (first_line, problem.strip().splitlines()[-1])
            if key in seen:
                continue  # one example per distinct failure
            seen.add(key)
            print("case %d (from %s): %s\n  %s\n" % (i, name, change, problem.replace("\n", "\n  ")))
        print("Reproduce: python3 harness/checks/probe_saved_encounter_fuzz.py %d %d" % (cases, seed))
        return 1
    # Guard against a vacuous pass: a loader that rejected everything would
    # satisfy the contract while restoring nothing.
    if played < cases // 10:
        print("FAIL: only %d/%d cases restored and fought; the generator no longer "
              "reaches the battle" % (played, cases))
        return 1
    print("saved encounter: %d broken records; %d restored and played, the rest "
          "rejected" % (cases, played))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
