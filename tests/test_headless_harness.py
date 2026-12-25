"""
Regression test: the headless agent harness can boot and play Ankimon.

This is the high-value end-to-end test the whole refactor exists to enable — it
runs the *real* battle loop / encounter logic against a throwaway profile with no
Anki and no Qt, and asserts the core loop produces the right observable events
with zero errors.

Isolation: these tests need the GENUINE ``Ankimon`` package booted fresh. The rest
of the unit suite (and this repo's conftest.py) stub ``aqt`` / ``Ankimon.*`` in
sys.modules at import time, which makes an in-process real boot unreliable when
this file runs after them. So — exactly like ``harness/check.py`` — each test runs
its scenario in a CLEAN child interpreter and asserts on a JSON result. That makes
the suite robust (no in-process pollution) without any mocking.

Runs under pytest (CI) or as a plain script:  python3 tests/test_headless_harness.py
"""

import json
import pathlib
import re
import subprocess
import sys

_repo = pathlib.Path(__file__).resolve().parents[1]
_MARKER = "HARNESS_RESULT:"


# Force the Tier-1 contract in the child: NO Qt. This unit suite (integrity_tests)
# installs aqt+PyQt6 (requirements.txt) and runs under xvfb, so an Ankimon leaf
# module's "Qt present" path would construct a QWidget at import with no
# QApplication and SIGABRT the child. The dedicated harness CI (harness.yml) runs
# Tier-1 with no Qt deps at all; we reproduce that by making aqt/PyQt6 unimportable
# in the child, so the guarded modules take their headless no-Qt path.
_BLOCK_QT = (
    "import sys\n"
    "class _NoQt:\n"
    "    _b = ('aqt', 'PyQt6', 'PyQt5')\n"
    "    def find_spec(self, name, path=None, target=None):\n"
    "        if name.split('.')[0] in self._b:\n"
    "            raise ModuleNotFoundError(name + ' blocked: harness Tier-1 is Qt-free')\n"
    "        return None\n"
    "sys.meta_path.insert(0, _NoQt())\n"
)


def _subrun(snippet):
    """Run a harness snippet in a fresh, Qt-free interpreter; return its JSON result.

    The snippet must print ``HARNESS_RESULT:<json>`` once. We isolate in a child
    process so the in-process sys.modules stubs other test files install can't
    break the real Ankimon boot (the same reason check.py shells out per probe),
    and we block Qt so the child runs the genuine Tier-1 (no-Anki/no-Qt) path."""
    code = _BLOCK_QT + "import json\nsys.path.insert(0, %r)\n%s" % (str(_repo), snippet)
    proc = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, timeout=300
    )
    assert proc.returncode == 0, (
        "harness subprocess failed (rc=%d):\n--- stdout ---\n%s\n--- stderr ---\n%s"
        % (proc.returncode, proc.stdout, proc.stderr)
    )
    for line in reversed(proc.stdout.splitlines()):
        if line.startswith(_MARKER):
            return json.loads(line[len(_MARKER) :])
    raise AssertionError(
        "no %s in harness output:\n%s\n%s" % (_MARKER, proc.stdout, proc.stderr)
    )


def test_play_session_runs_without_errors():
    summary = _subrun(
        "from harness.scenarios import smoke_play\n"
        "print(%r + json.dumps(smoke_play.run(verbose=False)))" % _MARKER
    )
    assert summary["caught"] >= 1
    assert summary["defeated"] >= 1
    assert summary["event_counts"].get("battle", 0) > 0
    assert summary["event_counts"].get("encounter", 0) > 0
    assert summary["event_counts"].get("faint", 0) > 0
    assert "error" not in summary["event_counts"], "play produced error events"
    assert summary["collection"] >= 1


def test_state_snapshot_and_single_answer():
    result = _subrun(
        "from harness.driver import Driver\n"
        "d = Driver(settings_overrides={'battle.cards_per_round': 1})\n"
        "st = d.get_state()\n"
        "events = d.answer('good')\n"
        "print(%r + json.dumps({\n"
        "    'state_keys': list(st.keys()),\n"
        "    'max_hp': st['main']['max_hp'],\n"
        "    'enemy_attacks_is_list': isinstance(st['enemy']['attacks'], list),\n"
        "    'has_battle': any(e['type'] == 'battle' for e in events),\n"
        "    'has_error': any(e['type'] == 'error' for e in events),\n"
        "}))" % _MARKER
    )
    for key in ("main", "enemy", "tracker", "collection", "trainer"):
        assert key in result["state_keys"], f"missing state key: {key}"
    assert result["max_hp"] >= 1
    assert result["enemy_attacks_is_list"]
    assert result["has_battle"], "answering produced no battle"
    assert not result["has_error"], "answering produced an error"


def test_the_wild_types_follow_a_change_in_battle():
    """Protean gives the wild Pokemon the type of its move. The next one has its own."""
    result = _subrun(
        "from harness.driver import Driver\n"
        "d = Driver(seed={'main': {'species': 'Snorlax', 'level': 80, 'moves': ['splash']}},\n"
        "           settings_overrides={'battle.cards_per_round': 1})\n"
        "from Ankimon.battle_loop import _state\n"
        "from Ankimon.poke_engine_hooks import current_wild_types\n"
        "wild = d.services.enemy_pokemon\n"
        "types = lambda: [t.lower() for t in current_wild_types(_state.new_state, wild)]\n"
        "d.set_enemy(species='Greninja', level=20, ability='Protean', moves=['icebeam'])\n"
        "seen = [types()]\n"
        "d.answer('again')\n"
        "seen += [types(), [t.lower() for t in wild.type]]\n"
        "d.set_enemy(species='Golem', level=20, moves=['splash'])\n"
        "print(%r + json.dumps(seen + [types()]))" % _MARKER
    )
    # Its own types stay as they are: they go into the collection with it.
    own = ["water", "dark"]
    assert result == [own, ["ice"], own, ["rock", "ground"]]


def test_auto_battle_mode_cycles():
    result = _subrun(
        "from harness.scenarios import auto_battle\n"
        "r = auto_battle.run(mode=2, answers=30, verbose=False)\n"
        "print(%r + json.dumps(r['event_counts']))" % _MARKER
    )
    assert result.get("encounter", 0) >= 1
    assert "error" not in result


def test_each_round_uses_the_answers_given_in_it():
    """The damage multiplier of a round comes from that round's cards only (#1315).

    It had a countdown of its own. One more card before Defeat, or a new Cards
    per Round, put the two out of step until Anki was restarted.
    """
    result = _subrun(
        "import random\n"
        "from harness.driver import Driver\n"
        "random.seed(1315)\n"
        "d = Driver(seed={'main': {'species': 'Snorlax', 'moves': ['splash']}},\n"
        "           settings_overrides={'battle.cards_per_round': 2})\n"
        "wild = {'species': 'Blissey', 'level': 100, 'moves': ['splash']}\n"
        "answers = []\n"
        "def rounds(*grades):\n"
        "    found = []\n"
        "    for grade in grades:\n"
        "        answers.append(grade)\n"
        "        for event in d.answer(grade):\n"
        "            if event['type'] == 'battle':\n"
        "                found.append([event['multiplier'], answers[:]])\n"
        "                answers.clear()\n"
        "    return found\n"
        "d.set_enemy({**wild, 'hp': 0})\n"
        "d.answer('easy')\n"
        "d.defeat()\n"
        "d.set_enemy(wild)\n"
        "defeat = rounds(*['again', 'again', 'good', 'good'] * 2)\n"
        "setting = rounds('again')\n"
        "d.set_setting('battle.cards_per_round', 3)\n"
        "setting += rounds('again', 'again', 'good', 'good', 'good')\n"
        "d.set_setting('battle.cards_per_round', '2-4')\n"
        "ranged = rounds(*random.choices(['again', 'hard', 'good', 'easy'], k=200))\n"
        "print(%r + json.dumps([defeat, setting, ranged]))" % _MARKER
    )
    defeat, setting, ranged = result
    assert defeat == [[0, ["again"] * 2], [1, ["good"] * 2]] * 2
    assert setting == [[0, ["again"] * 3], [1, ["good"] * 3]]
    assert {len(answers) for _, answers in ranged} == {2, 3, 4}
    worth = {"again": 0, "hard": 0.5, "good": 1, "easy": 2}
    for multiplier, answers in ranged:
        assert multiplier == sum(worth[grade] for grade in answers) / len(answers)


def test_battle_loop_survives_dead_windows():
    """F24: on_review_card's is_alive guards must skip a deleted (dead) window
    instead of raising 'wrapped C/C++ object of type X has been deleted'.

    We swap the live test_window/evo_window for a stand-in whose every attribute
    access (including the ``objectName`` liveness probe) raises RuntimeError —
    exactly what a Qt widget does once its C++ half is destroyed. The battle loop
    must keep running: real battle/faint/encounter events, zero error events.
    Auto-catch mode (1) is used so the faint path never routes through the
    evo_window level-up branch, isolating this to the battle_loop guards."""
    result = _subrun(
        "from collections import Counter\n"
        "from harness.driver import Driver\n"
        "class _DeadWindow:\n"
        "    # Simulates a Qt window whose underlying C++ object was deleted.\n"
        "    def objectName(self):\n"
        "        raise RuntimeError('wrapped C/C++ object of type TestWindow has been deleted')\n"
        "    def __getattr__(self, name):\n"
        "        raise RuntimeError('wrapped C/C++ object of type TestWindow has been deleted')\n"
        "d = Driver(seed={'main': {'species': 'Eevee', 'moves': ['swift']}}, first_encounter=False,\n"
        "           settings_overrides={'battle.cards_per_round': 1, 'battle.automatic_battle': 1})\n"
        "d.set_enemy(species='Magikarp', hp=1, moves=['splash'])\n"
        "d.services.test_window = _DeadWindow()\n"
        "d.services.evo_window = _DeadWindow()\n"
        "events = d.answer('good')\n"
        "kinds = Counter(e['type'] for e in events)\n"
        "errs = [e for e in events if e['type'] == 'error']\n"
        "print(%r + json.dumps({\n"
        "    'has_battle': kinds.get('battle', 0) > 0,\n"
        "    'has_faint': kinds.get('faint', 0) > 0,\n"
        "    'has_encounter': kinds.get('encounter', 0) > 0,\n"
        "    'errors': kinds.get('error', 0),\n"
        "    'first_error': (errs[0].get('exception') if errs else None),\n"
        "}))" % _MARKER
    )
    assert result["has_battle"], "no battle turns with dead windows"
    assert result["has_faint"], "enemy never fainted (faint guard path not exercised)"
    assert result["has_encounter"], "auto-catch never spawned a new encounter"
    assert result["errors"] == 0, (
        "dead-window touch raised instead of being guarded: %s" % result["first_error"]
    )


def test_no_round_is_fought_while_catch_or_defeat_is_open():
    """In manual mode a fainted wild Pokemon waits for Catch or Defeat (#1322).

    Rounds went on until the choice was made, so a poisoned Pokemon lost HP in
    each of them. Now the choice is only shown again. Automatic Battle turned on
    in the meantime still settles it on the next round, without another attack.
    """
    result = _subrun(
        "from harness.driver import Driver\n"
        "d = Driver(seed={'main': {'species': 'Rattata', 'level': 60, 'moves': ['swift'],\n"
        "                          'ability': 'Run Away'}}, first_encounter=False,\n"
        "           settings_overrides={'battle.cards_per_round': 2, 'battle.automatic_battle': 0})\n"
        "main, enemy = d.services.main_pokemon, d.services.enemy_pokemon\n"
        "d.set_enemy(species='Magikarp', hp=1, moves=['splash'])\n"
        "main.battle_status = 'psn'\n"
        "def answer(cards):\n"
        "    return [e['type'] for _ in range(cards) for e in d.answer('good')]\n"
        "last_round = answer(2)\n"
        "hp = [main.hp]\n"
        "enemy_hp = enemy.hp\n"
        "waiting = answer(6)\n"
        "hp.append(main.hp)\n"
        "d.set_setting('battle.automatic_battle', 2)\n"
        "settled = answer(2)\n"
        "print(%r + json.dumps({'last_round': last_round, 'enemy_hp': enemy_hp, 'hp': hp,\n"
        "                       'waiting': waiting, 'settled': settled,\n"
        "                       'next_round': answer(2)}))" % _MARKER
    )
    assert "battle" in result["last_round"] and result["enemy_hp"] == 0, result
    assert result["hp"][0] == result["hp"][1], result
    assert "battle" not in result["waiting"], result
    assert result["waiting"].count("faint") == 3, result  # the choice, once a round
    assert "encounter" in result["settled"], result
    assert "battle" not in result["settled"], result
    assert "battle" in result["next_round"], result
    assert "error" not in sum(
        (result[k] for k in ("last_round", "waiting", "settled", "next_round")), []
    ), result


def test_an_engine_error_is_shown_once():
    """The round ended with a second error window about ``None``, which said nothing
    about the real error (#1339)."""
    result = _subrun(
        """
from harness.driver import Driver

d = Driver(
    seed={"main": {"species": "Eevee", "moves": ["swift"]}},
    first_encounter=False,
    settings_overrides={"battle.cards_per_round": 1},
)
from Ankimon.poke_engine_hooks import battle

prepare = battle.prepare_battle_state

def fail(*args, **kwargs):
    raise RuntimeError("the engine failed")

d.set_enemy(species="Snorlax", moves=["splash"])
battle.prepare_battle_state = fail
failed = d.answer("good")
battle.prepare_battle_state = prepare
print("HARNESS_RESULT:" + json.dumps({
    "errors": [str(e.get("exception")) for e in failed if e["type"] == "error"],
    "next": [e["type"] for e in d.answer("good")],
}))
"""
    )
    assert len(result["errors"]) == 1, result["errors"]
    assert "the engine failed" in result["errors"][0]
    assert "battle" in result["next"] and "error" not in result["next"]


def test_review_survives_an_add_on_that_replaces_the_tooltip():
    """#1289, #1290: Onigiri puts its own function in place of ``tooltipWithColour``,
    with the parameters that Ankimon's had when it was written. An argument that it
    doesn't know stopped the turn before the faint, the catch and the next Pokémon."""
    result = _subrun(
        """
from collections import Counter
from harness.driver import Driver

d = Driver(
    seed={"main": {"species": "Eevee", "moves": ["swift"]}},
    first_encounter=False,
    settings_overrides={"battle.cards_per_round": 1, "battle.automatic_battle": 1},
)
from Ankimon.functions import drawing_utils

original = drawing_utils.tooltipWithColour
shown = []

def replacement(
    msg, color, x=0, y=20, xref=1, parent=None, width=0, height=0, centered=False
):
    shown.append((msg, x))
    return original(
        msg, color, x=x, y=y, xref=xref, parent=parent,
        width=width, height=height, centered=centered,
    )

drawing_utils.tooltipWithColour = replacement

d.set_enemy(species="Magikarp", hp=1, moves=["splash"])
events = d.answer("good")
turn = next((msg for msg, _ in shown if getattr(msg, "lines", ())), "")
print("HARNESS_RESULT:" + json.dumps({
    "kinds": Counter(e["type"] for e in events),
    "errors": [str(e.get("exception")) for e in events if e["type"] == "error"],
    "turn": turn,
    "lines": [[line, line.side] for line in getattr(turn, "lines", ())],
    "changes": [msg for msg, x in shown if x],
}))
"""
    )
    assert not result["errors"], result["errors"]
    for kind in ("battle", "faint", "encounter"):
        assert result["kinds"].get(kind), f"the turn ended without a {kind} event"
    # The replacement passes the message on, so each line still knows its Pokémon.
    assert result["turn"] == "\n".join(text for text, _ in result["lines"])
    assert "user" in [side for _, side in result["lines"]]
    # Onigiri shows these on its own sprites. It knows them by exactly this text.
    assert result["changes"]
    for text in result["changes"]:
        assert re.fullmatch(r"[+-]\d+ HP", text), text


def test_an_add_on_that_replaces_the_tooltip_gets_only_what_is_on():
    """Onigiri's function shows all that it gets. So a player who turned a part of the
    battle text off in Ankimon still saw it in Onigiri's HUD."""
    result = _subrun(
        """
import types
from harness.driver import Driver

d = Driver(
    # Strong enough that nobody faints, which would be news of its own.
    seed={"main": {"species": "Eevee", "level": 80, "moves": ["swift"]}},
    first_encounter=False,
    settings_overrides={"battle.cards_per_round": 1, "battle.automatic_battle": 0},
)
from Ankimon.functions import drawing_utils

shown = []

def replacement(msg, color, x=0):
    shown.append((str(msg), x))
    d.services.logger.log_and_showinfo("game", str(msg))

drawing_utils.tooltipWithColour = replacement
settings, seen = d.services.settings, {}
# Pop-ups are only muted during a review.
sys.modules["aqt"] = types.SimpleNamespace(mw=types.SimpleNamespace(state="review"))
for name, off in {
    "all on": (),
    "moves": ["gui.battle_log_moves"],
    "effects": ["gui.battle_log_effects"],
    "both": ["gui.battle_log_moves", "gui.battle_log_effects"],
    "battle log": ["gui.reviewer_text_message_box"],
    "pop-ups": ["gui.show_reviewer_popups"],
}.items():
    for key in off:
        settings.config[key] = False
    d.set_enemy(species="Snorlax", level=40, moves=["tackle"])
    shown.clear()
    events = d.answer("again")
    seen[name] = {
        "turn": [msg for msg, x in shown if not x],
        "changes": [msg for msg, x in shown if x],
        "events": [str(e["message"]) for e in events if e["type"] == "tooltip"],
        "log": [str(e["message"]) for e in events if e["type"] == "log"],
        "errors": [str(e.get("exception")) for e in events if e["type"] == "error"],
    }
    for key in off:
        settings.config[key] = True
print("HARNESS_RESULT:" + json.dumps(seen))
"""
    )
    assert not any(turn["errors"] for turn in result.values()), result
    on = result["all on"]
    assert "Eevee used Swift!" in "\n".join(on["turn"]) and on["changes"]
    assert "used" not in "\n".join(result["moves"]["turn"])
    assert result["moves"]["changes"]
    assert "used" in "\n".join(result["effects"]["turn"])
    assert result["effects"]["changes"] == []
    for name in ("both", "battle log", "pop-ups"):
        assert result[name]["turn"] == result[name]["changes"] == [], name
        # Ankimon's own function got the whole turn, and that one only logs it.
        assert "used" in "\n".join(result[name]["events"]), name
    for name in ("all on", "moves", "effects"):
        log = "\n".join(result[name]["log"])
        assert log.count("Eevee used Swift!") == 1 == log.count("Multiplier"), name


def test_victory_path_move_gate_sees_moves_learned_at_level_up():
    """The victory-time move-type gate must evaluate the CURRENT moveset.

    Regression for a tempting but wrong optimization. The friendship checker
    falls back to a services.db.get_pokemon() read for whichever of `attacks` /
    `pokemon_defeated` the caller leaves as None, and most defeats grant no
    level-up, so `attacks` is None on the common path. Replacing that read with
    the in-memory `main_pokemon.attacks` looks free but is not: the level-up
    merge writes the learned move to the DB dict only, so the PokemonObject's
    moveset goes stale on the first level-up and never re-syncs (verified: still
    ['tackle','growl'] 1200 answers after the DB reached
    ['tackle','growl','babydolleyes','swift']).

    Concretely: an Eevee that learns Baby-Doll Eyes at Lv15 must be offered
    Sylveon (700) on a later defeat, not Espeon/Umbreon. Reading the stale
    in-memory list breaks exactly that, and flip-flops, because the rarer
    level-up defeats still pass a fresh list.
    """
    result = _subrun(
        "from harness.driver import Driver\n"
        "import random\n"
        "random.seed(0)\n"
        # Starts below Lv15 knowing no Fairy move, with room in the moveset for
        # Baby-Doll Eyes, and enough friendship that Sylveon is offerable as
        # soon as the gate is met.
        "d = Driver(seed={'main': {'species': 'Eevee', 'level': 14, 'gender': 'M',\n"
        "                          'friendship': 300,\n"
        "                          'attacks': ['Tackle', 'Growl']}},\n"
        "           settings_overrides={'battle.cards_per_round': 1},\n"
        "           evolution_policy='ignore')\n"
        "import Ankimon.functions.encounter_functions as ef\n"
        "import Ankimon.functions.friendship_evolution as fe\n"
        "s = d.services\n"
        "offers = []\n"
        "_real = fe.check_friendship_evolution_for_pokemon\n"
        # The moveset the gate actually evaluates: what the caller passed, or —
        # when it passes None — the stored one the checker falls back to.
        "def spy(*a, **kw):\n"
        "    stored = (s.db.get_main_pokemon() or {}).get('attacks') or []\n"
        "    passed = kw.get('attacks')\n"
        "    effective = stored if passed is None else passed\n"
        "    norm = lambda ms: [str(m).lower().replace(' ', '').replace('-', '')\n"
        "                       for m in (ms or [])]\n"
        "    r = _real(*a, **kw)\n"
        "    offers.append({'evo': r,\n"
        "                   'learned': 'babydolleyes' in norm(stored),\n"
        "                   'gate_saw_it': 'babydolleyes' in norm(effective)})\n"
        "    return r\n"
        "ef.check_friendship_evolution_for_pokemon = spy\n"
        "for _ in range(700):\n"
        "    d.answer('good')\n"
        "    if s.enemy_pokemon.hp <= 0:\n"
        "        d.defeat()\n"
        "after = [o for o in offers if o['learned']]\n"
        "print(%r + json.dumps({\n"
        "    'checks': len(offers),\n"
        "    'after_learning': len(after),\n"
        "    'gate_blind_to_learned_move': sum(1 for o in after if not o['gate_saw_it']),\n"
        "    'sylveon': sum(1 for o in after if o['evo'] == 700),\n"
        "    'wrong_eeveelution': sorted({o['evo'] for o in after\n"
        "                                 if o['evo'] not in (None, 700)}),\n"
        "    'db_attacks': (d.services.db.get_main_pokemon() or {}).get('attacks'),\n"
        "    'obj_attacks': list(s.main_pokemon.attacks),\n"
        "}))" % _MARKER
    )
    assert result["checks"] > 0, "no defeats occurred; the check never ran"
    assert "babydolleyes" in (result["db_attacks"] or []), (
        "Eevee never learned Baby-Doll Eyes; the scenario did not exercise the gate"
    )
    assert result["after_learning"] > 0, (
        "no victory check ran after the move was learned"
    )
    # The invariant: once the move is in the save, every victory-time check must
    # evaluate a moveset that contains it.
    assert result["gate_blind_to_learned_move"] == 0, (
        "%d/%d victory checks evaluated a moveset missing the learned Fairy move "
        "(db=%s, in-memory=%s)"
        % (
            result["gate_blind_to_learned_move"],
            result["after_learning"],
            result["db_attacks"],
            result["obj_attacks"],
        )
    )
    assert not result["wrong_eeveelution"], (
        "move gate evaluated a stale moveset: offered %s instead of Sylveon after "
        "the Fairy move was learned (db=%s, in-memory=%s)"
        % (result["wrong_eeveelution"], result["db_attacks"], result["obj_attacks"])
    )
    assert result["sylveon"] > 0, (
        "Sylveon was never offered after the Fairy move was learned (db=%s)"
        % (result["db_attacks"],)
    )

def test_amulet_coin_doubles_cash_reward_interval():
    """Amulet Coin / Lucky Incense held by the main Pokemon double the
    trainer.cash payout at the reward interval — mirrors their identical
    "double prize money" effect in the mainline games, adapted onto
    Ankimon's own per-review cash-interval reward."""
    result = _subrun(
        "from harness.driver import Driver\n"
        "overrides = {'battle.cards_per_round': 1, 'trainer.cash_reward_interval': 1, 'trainer.cash_reward_amount': 50}\n"
        "d = Driver(settings_overrides=overrides)\n"
        "d.services.main_pokemon.held_item = None\n"
        "before = d.services.settings.get('trainer.cash', 0)\n"
        "d.answer('good')\n"
        "no_item_gain = d.services.settings.get('trainer.cash', 0) - before\n"
        "d2 = Driver(settings_overrides=overrides)\n"
        "d2.services.main_pokemon.held_item = 'amulet-coin'\n"
        "before2 = d2.services.settings.get('trainer.cash', 0)\n"
        "d2.answer('good')\n"
        "amulet_gain = d2.services.settings.get('trainer.cash', 0) - before2\n"
        "print(%r + json.dumps({'no_item_gain': no_item_gain, 'amulet_gain': amulet_gain}))"
        % _MARKER
    )
    assert result["no_item_gain"] == 50
    assert result["amulet_gain"] == 100


def test_item_picker_suggests_cell_battery_from_an_empty_hand():
    """The item picker previews a bag item its holder does not have in hand.

    A held-item hook reads its item off the holder, so with nothing equipped
    the Cell Battery hook took the empty hand for Klutz switching the item
    off, and the battery never reached the picker's first page. Klutz itself
    must still keep it off, and Neutralizing Gas must still hand it back.
    """
    result = _subrun(
        "from harness.driver import Driver\n"
        "def kinds(ability):\n"
        "    spec = {'species': 'Snorlax', 'moves': ['bodyslam']}\n"
        "    if ability:\n"
        "        spec['ability'] = ability\n"
        "    d = Driver(seed={'main': spec}, first_encounter=False)\n"
        "    from Ankimon.poke_engine_hooks import battle_item_matchups\n"
        "    d.set_enemy(species='Pikachu', moves=['thunderbolt'])\n"
        "    main, enemy = d.services.main_pokemon, d.services.enemy_pokemon\n"
        "    held = main.held_item\n"
        "    matches = battle_item_matchups(main, enemy, ['cell-battery'])\n"
        "    return [m.kind for m in matches.values()], main.held_item == held\n"
        "print(%r + json.dumps({'plain': kinds(None), 'klutz': kinds('Klutz'),\n"
        "                       'gas': kinds('Neutralizing Gas')}))" % _MARKER
    )
    assert result["plain"] == [["battery"], True]
    assert result["klutz"] == [[], True]
    assert result["gas"] == [["battery"], True]


def test_faint_persists_healed_hp_without_dropping_moves_or_is_main():
    """A faint heal must land on the stored row without replacing it.

    Saving the object on faint used to overwrite a move learned on level-up,
    and save_main_pokemon() forced is_main back on after it had been cleared.
    The learned move now also reaches the live moveset at once (it used to stay
    stale for the rest of the session), and the faint keeps it in the save.
    """
    result = _subrun(
        "from harness.driver import Driver\n"
        "d = Driver(seed={'main': {'species': 'Slowpoke', 'level': 11,\n"
        "                          'attacks': ['tackle'], 'friendship': 0}},\n"
        "           settings_overrides={'battle.cards_per_round': 1},\n"
        "           first_encounter=False, evolution_policy='ignore')\n"
        "from Ankimon.functions.encounter_functions import (\n"
        "    handle_main_pokemon_faint, save_main_pokemon_progress)\n"
        "from Ankimon.functions.pokemon_functions import find_experience_for_level\n"
        "main = d.services.main_pokemon\n"
        "db = d.services.db\n"
        "cost = int(find_experience_for_level(\n"
        "    main.growth_rate, main.level,\n"
        "    d.services.settings.get('misc.remove_level_cap')))\n"
        "main.xp = 0\n"
        "save_main_pokemon_progress(main, d.services.enemy_pokemon, cost + 1,\n"
        "    d.services.achievements, d.services.logger, d.services.evo_window)\n"
        "stored = db.get_main_pokemon()\n"
        "learned = list(stored.get('attacks') or [])\n"
        "memory = list(main.attacks)\n"
        "stored['current_hp'] = 0\n"
        "db.save_main_pokemon(stored)\n"
        "main.hp = 0\n"
        "main.current_hp = 0\n"
        "handle_main_pokemon_faint(main, d.services.enemy_pokemon,\n"
        "    d.services.test_window, d.services.reviewer, d.services.translator,\n"
        "    spawn_replacement=False)\n"
        "reloaded = db.get_main_pokemon()\n"
        "d2 = Driver(seed={'main': {'species': 'Pikachu', 'level': 20,\n"
        "                           'attacks': ['thundershock']}},\n"
        "            settings_overrides={'battle.cards_per_round': 1},\n"
        "            first_encounter=False, evolution_policy='ignore')\n"
        "main2 = d2.services.main_pokemon\n"
        "db2 = d2.services.db\n"
        "db2.execute('UPDATE captured_pokemon SET is_main = 0')\n"
        "db2._get_connection().commit()\n"
        "main2.hp = 0\n"
        "main2.current_hp = 0\n"
        "handle_main_pokemon_faint(main2, d2.services.enemy_pokemon,\n"
        "    d2.services.test_window, d2.services.reviewer, d2.services.translator,\n"
        "    spawn_replacement=False)\n"
        "flag = db2.execute(\n"
        "    'SELECT is_main FROM captured_pokemon WHERE individual_id = ?',\n"
        "    (main2.individual_id,)).fetchone()\n"
        "row2 = db2.get_pokemon(main2.individual_id)\n"
        "print(%r + json.dumps({\n"
        "    'level': int(main.level),\n"
        "    'learned': learned,\n"
        "    'memory': memory,\n"
        "    'reloaded_attacks': list((reloaded or {}).get('attacks') or []),\n"
        "    'current_hp': None if not reloaded else reloaded.get('current_hp'),\n"
        "    'hp': None if not reloaded else reloaded.get('hp'),\n"
        "    'max_hp': int(main.max_hp),\n"
        "    'is_main': None if flag is None else int(flag[0]),\n"
        "    'cleared_hp': None if not row2 else row2.get('current_hp'),\n"
        "    'cleared_max': int(main2.max_hp),\n"
        "}))" % _MARKER
    )
    assert result["level"] == 12, result
    assert "confusion" in result["learned"], result
    assert "confusion" in result["memory"], result
    assert "confusion" in result["reloaded_attacks"], result
    assert result["current_hp"] == result["max_hp"], result
    assert result["hp"] is None, result
    assert result["is_main"] == 0, result
    assert result["cleared_hp"] == result["cleared_max"], result


def test_victory_path_seeds_the_moveset_from_the_stored_record():
    """The victory-time gate should not need its own DB read on a healthy save.

    `save_main_pokemon_progress` already loads the main Pokemon's record at the
    top. Seeding `attacks` from it means the friendship checker never falls back
    to `services.db.get_pokemon()` mid-review — the repo rule is no synchronous
    I/O on the review path.

    Safe where the reverted 9a54562f change was not: the seed is the stored
    RECORD (the same captured_pokemon row the fallback would re-read), not the
    in-memory PokemonObject, whose moveset goes stale on the first level-up.
    `test_victory_path_move_gate_sees_moves_learned_at_level_up` above is what
    pins that distinction; this test pins that the read is actually gone.
    """
    result = _subrun(
        "from harness.driver import Driver\n"
        "import random\n"
        "random.seed(0)\n"
        "d = Driver(seed={'main': {'species': 'Eevee', 'level': 14, 'gender': 'M',\n"
        "                          'friendship': 300,\n"
        "                          'attacks': ['Tackle', 'Growl']}},\n"
        "           settings_overrides={'battle.cards_per_round': 1},\n"
        "           evolution_policy='ignore')\n"
        "import Ankimon.functions.encounter_functions as ef\n"
        "import Ankimon.functions.friendship_evolution as fe\n"
        "passed_none = []\n"
        "_real = fe.check_friendship_evolution_for_pokemon\n"
        "def spy(*a, **kw):\n"
        "    passed_none.append(kw.get('attacks') is None)\n"
        "    return _real(*a, **kw)\n"
        "ef.check_friendship_evolution_for_pokemon = spy\n"
        "for _ in range(400):\n"
        "    d.answer('good')\n"
        "    if d.services.enemy_pokemon.hp <= 0:\n"
        "        d.defeat()\n"
        "print(%r + json.dumps({\n"
        "    'checks': len(passed_none),\n"
        "    'fell_back_to_db': sum(passed_none),\n"
        "}))" % _MARKER
    )
    assert result["checks"] > 0, "no victory-time friendship checks ran"
    assert result["fell_back_to_db"] == 0, (
        f"{result['fell_back_to_db']} of {result['checks']} victory checks still "
        "sent the checker to the DB for a moveset the caller already had"
    )


def test_victory_path_still_consults_the_store_when_there_is_no_main_record():
    """With no is_main row there is nothing to seed from — keep the lookup.

    The obvious one-liner (`(main_pokemon_data or {}).get("attacks") or []`)
    passes an EMPTY LIST here instead of None. `check_evolution_for_pokemon`
    treats a non-None `current_attacks` as authoritative and skips its own
    `db.get_pokemon()` fallback entirely, so a `levelMove` evolution that is
    currently still offered on such a save would be silently suppressed. That
    call site sits outside the `if main_pokemon_data:` guard, so it really is
    reachable. `None` is the only value that reaches the fallback.
    """
    result = _subrun(
        "from harness.driver import Driver\n"
        "import random\n"
        "random.seed(0)\n"
        "d = Driver(seed={'main': {'species': 'Eevee', 'level': 14, 'gender': 'M',\n"
        "                          'friendship': 300,\n"
        "                          'attacks': ['Tackle', 'Growl']}},\n"
        "           settings_overrides={'battle.cards_per_round': 1},\n"
        "           evolution_policy='ignore')\n"
        "import Ankimon.functions.encounter_functions as ef\n"
        "seen = []\n"
        "_real = ef.check_evolution_for_pokemon\n"
        "def spy(*a, **kw):\n"
        "    seen.append(kw.get('current_attacks'))\n"
        "    return _real(*a, **kw)\n"
        "ef.check_evolution_for_pokemon = spy\n"
        # Break the save the way a missing is_main row would.
        "ef.services.db.execute('UPDATE captured_pokemon SET is_main = 0')\n"
        "ef.services.db._get_connection().commit()\n"
        "for _ in range(400):\n"
        "    d.answer('good')\n"
        "    if d.services.enemy_pokemon.hp <= 0:\n"
        "        d.defeat()\n"
        "print(%r + json.dumps({\n"
        "    'level_checks': len(seen),\n"
        "    'none_passed': sum(1 for v in seen if v is None),\n"
        "    'empty_list_passed': sum(1 for v in seen if v == []),\n"
        "}))" % _MARKER
    )
    assert result["level_checks"] > 0, "no level-up evolution checks ran"
    assert result["empty_list_passed"] == 0, (
        "an empty list was passed where the store should have been consulted — "
        "this fails the levelMove gate closed instead of letting it look"
    )
    # The reward reads this Pokemon's own record by individual_id, so a missing
    # is_main flag no longer matters: the checker gets the real moveset.
    assert result["none_passed"] == 0


def test_toxel_evolves_by_nature_on_level_up():
    """Toxel (848) leveling to 30+ in battle and via XP share offers
    10184 (Low-Key) or 849 (Amped) according to its nature."""
    result = _subrun(
        "from harness.driver import Driver\n"
        "def run_case(nature):\n"
        "    d = Driver(seed={'main': {'species': 'Toxel', 'level': 29, 'nature': nature}},\n"
        "               settings_overrides={'battle.cards_per_round': 1},\n"
        "               evolution_policy='ignore')\n"
        "    rec = d.services.db.get_pokemon(d.services.main_pokemon.individual_id)\n"
        "    rec['xp'] = 2300\n"
        "    d.services.db.save_pokemon(rec)\n"
        "    d.drain_events()\n"
        "    d.set_enemy(species='Caterpie', level=50)\n"
        "    d.services.enemy_pokemon.hp = 0\n"
        "    events = d.defeat()\n"
        "    return [e['evo_id'] for e in events if e['type'] == 'evolution_offered']\n"
        "d_xp = Driver(seed={'main': {'species': 'Pikachu', 'level': 30},\n"
        "                    'team': [{'species': 'Toxel', 'level': 29, 'nature': 'Modest'}]},\n"
        "              evolution_policy='ignore')\n"
        "from Ankimon.functions import trainer_functions as tf\n"
        "toxel_full = next(\n"
        "    rec for slot in (d_xp.services.db.get_team() or [])\n"
        "    for rec in [d_xp.services.db.get_pokemon(slot['individual_id'])]\n"
        "    if rec and rec.get('id') == 848\n"
        ")\n"
        "toxel_full['xp'] = 2300\n"
        "d_xp.services.db.save_pokemon(toxel_full)\n"
        "seen_xp = []\n"
        "class _SpyEvo:\n"
        "    def ask_pokemon_evo(self, ind_id, pid, evo_id):\n"
        "        seen_xp.append(evo_id)\n"
        "tf._grant_xp_to_pokemon(d_xp.services.logger, d_xp.services.settings, _SpyEvo(), toxel_full['individual_id'], 500)\n"
        "print(%r + json.dumps({'modest': run_case('Modest'), 'adamant': run_case('Adamant'), 'xp_share_modest': seen_xp}))"
        % _MARKER
    )
    assert result["modest"] == [10184]
    assert result["adamant"] == [849]
    assert result["xp_share_modest"] == [10184]


def test_only_finished_rounds_count_for_poke_balls():
    """A round the engine could not fight keeps the Quick Ball's first-round bonus."""
    result = _subrun(
        "from unittest.mock import patch\n"
        "from harness.driver import Driver\n"
        "d = Driver(settings_overrides={'battle.cards_per_round': 1})\n"
        "import Ankimon.battle_loop as loop\n"
        "d.set_enemy(species='Snorlax', level=60)\n"
        "enemy = d.services.enemy_pokemon\n"
        "with patch.object(loop, 'simulate_battle_with_poke_engine',\n"
        "                  return_value=None):\n"
        "    d.answer('good')\n"
        "failed = enemy.battle_rounds\n"
        "d.answer('good')\n"
        f"print({_MARKER!r} + json.dumps([failed, enemy.battle_rounds]))"
    )
    assert result == [0, 1]


def test_a_battle_turn_gives_the_next_ball_throw():
    """Not each card, but also a turn that is spent on fleeing."""
    result = _subrun(
        "from harness.driver import Driver\n"
        "d = Driver(settings_overrides={'battle.cards_per_round': 2})\n"
        "d.set_enemy(species='Snorlax', level=60)\n"
        "enemy, tracker = d.services.enemy_pokemon, d.services.tracker\n"
        "seen = []\n"
        "for flee in (False, True):\n"
        "    enemy.ball_thrown, tracker.flee_requested = True, flee\n"
        "    for _ in range(2):\n"
        "        d.answer('good')\n"
        "        seen.append(enemy.ball_thrown)\n"
        f"print({_MARKER!r} + json.dumps(seen))"
    )
    assert result == [True, False, True, False]


def test_a_caught_pokemon_is_replaced_instead_of_fought():
    """If no new one could be made after the catch, the next round tries again."""
    result = _subrun(
        "from harness.driver import Driver\n"
        "d = Driver(settings_overrides={'battle.cards_per_round': 1})\n"
        "d.set_enemy(species='Snorlax', level=60)\n"
        "enemy = d.services.enemy_pokemon\n"
        "enemy.already_caught = True\n"
        "names = [e['type'] for e in d.answer('good')]\n"
        f"print({_MARKER!r} + json.dumps("
        "[enemy.already_caught, enemy.battle_rounds, 'encounter' in names, "
        "'battle' in names, 'error' in names]))"
    )
    assert result == [False, 0, True, False, False]


def test_constant_decides_evolution_on_both_paths():
    """The level-up prompt and "Evolve now" offer an individual the same form."""
    result = _subrun(
        "import random\n"
        "from harness.driver import Driver\n"
        "d = Driver(seed={'main': {'species': 'Pikachu', 'level': 50}})\n"
        "from Ankimon.functions.pokedex_functions import check_evolution_for_pokemon\n"
        "from Ankimon.functions.friendship_evolution import evolution_readiness\n"
        "db = d.services.db\n"
        "base = db.get_pokemon(d.services.main_pokemon.individual_id)\n"
        "class _Window:\n"
        "    def ask_pokemon_evo(self, *args):\n"
        "        pass\n"
        "chance = random.Random(0)\n"
        "offers = {}\n"
        "for species in (265, 206, 924):\n"
        "    pairs = set()\n"
        "    for _ in range(600):\n"
        "        record = {**base, 'id': species, 'level': 50, 'everstone': False,\n"
        "                  'attacks': ['hyperdrill'], 'gender': chance.choice('MF'),\n"
        "                  'nature': chance.choice(['Hardy', 'Lonely']),\n"
        "                  'iv': {s: chance.randrange(32) for s in base['iv']}}\n"
        "        db.save_pokemon(record)\n"
        "        prompt = check_evolution_for_pokemon(\n"
        "            record['individual_id'], species, 50, _Window(),\n"
        "            current_attacks=record['attacks'], gender=record['gender'])\n"
        "        pairs.add((prompt, evolution_readiness(record)['evo_id']))\n"
        "    offers[species] = sorted(pairs)\n"
        f"print({_MARKER!r} + json.dumps(offers))"
    )
    assert result == {
        "265": [[266, 266], [268, 268]],
        "206": [[982, 982], [10255, 10255]],
        "924": [[925, 925], [10257, 10257]],
    }


if __name__ == "__main__":
    test_play_session_runs_without_errors()
    test_state_snapshot_and_single_answer()
    test_auto_battle_mode_cycles()
    test_battle_loop_survives_dead_windows()
    test_no_round_is_fought_while_catch_or_defeat_is_open()
    test_an_engine_error_is_shown_once()
    test_victory_path_move_gate_sees_moves_learned_at_level_up()
    test_amulet_coin_doubles_cash_reward_interval()
    test_item_picker_suggests_cell_battery_from_an_empty_hand()
    test_faint_persists_healed_hp_without_dropping_moves_or_is_main()
    test_victory_path_seeds_the_moveset_from_the_stored_record()
    test_victory_path_still_consults_the_store_when_there_is_no_main_record()
    test_toxel_evolves_by_nature_on_level_up()
    test_constant_decides_evolution_on_both_paths()
    test_only_finished_rounds_count_for_poke_balls()
    test_a_battle_turn_gives_the_next_ball_throw()
    test_a_caught_pokemon_is_replaced_instead_of_fought()
    print("headless harness tests: OK")
