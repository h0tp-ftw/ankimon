"""Regression tests for two-turn semi-invulnerable moves (Dig, Bounce, etc.).

Covers GitHub Issue #392: when a wild Pokémon uses a two-turn move (e.g. Dig)
on a wrong card review, answering the next card correctly must still let the
opponent execute turn 2 of that move instead of overriding it to Splash and
leaving the opponent stuck invulnerable forever.
"""

import json
import pathlib
import subprocess
import sys

_REPO = pathlib.Path(__file__).resolve().parents[1]
_MARKER = "FORCED_MOVE_RESULT:"

_BLOCK_QT = (
    "import sys\n"
    "class _NoQt:\n"
    "    _b = ('aqt', 'PyQt6', 'PyQt5')\n"
    "    def find_spec(self, name, path=None, target=None):\n"
    "        if name.split('.')[0] in self._b:\n"
    "            raise ModuleNotFoundError(name + ' blocked: Tier-1 is Qt-free')\n"
    "        return None\n"
    "sys.meta_path.insert(0, _NoQt())\n"
)


def _subrun(snippet: str) -> dict:
    code = (
        _BLOCK_QT
        + "import json\nsys.path.insert(0, %r)\n%s" % (str(_REPO), snippet)
    )
    proc = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert proc.returncode == 0, (
        f"subprocess failed (rc={proc.returncode}):\n"
        f"--- stdout ---\n{proc.stdout}\n--- stderr ---\n{proc.stderr}"
    )
    for line in reversed(proc.stdout.splitlines()):
        if line.startswith(_MARKER):
            return json.loads(line[len(_MARKER) :])
    raise AssertionError(
        f"no {_MARKER} in output:\n{proc.stdout}\n{proc.stderr}"
    )


def test_opponent_dig_completes_on_correct_review():
    """Wild Pokemon using Dig executes turn 2 even when the next card is Good."""
    res = _subrun(
        "from harness.driver import Driver\n"
        "d = Driver(\n"
        "    seed={'main': {'name': 'Snorlax', 'id': 143, 'level': 50, 'ability': 'Thick Fat', 'attacks': ['splash']}},\n"
        "    settings_overrides={'battle.cards_per_round': 1, 'battle.smart_battle': False},\n"
        ")\n"
        "from Ankimon import battle_loop\n"
        "d.set_enemy(name='Diglett', species_id=50, level=50, attacks=['dig'])\n"
        "# First review in a fresh session keeps mult=1; second 'again' sets mult=0.0.\n"
        "d.answer('again')\n"
        "# Turn 1 (mult=0.0): wild Diglett uses Dig and goes underground.\n"
        "ev1 = d.answer('again')\n"
        "b1 = [e for e in ev1 if e['type'] == 'battle'][-1]\n"
        "v1 = sorted(battle_loop._state.new_state.opponent.active.volatile_status)\n"
        "# Turn 2: correct card -> Diglett must still execute Dig turn 2, not Splash.\n"
        "ev2 = d.answer('good')\n"
        "b2 = [e for e in ev2 if e['type'] == 'battle'][-1]\n"
        "v2 = sorted(battle_loop._state.new_state.opponent.active.volatile_status)\n"
        "print(%r + json.dumps({\n"
        "    'turn1_enemy_move': b1['enemy_move'],\n"
        "    'turn1_volatile': v1,\n"
        "    'turn2_enemy_move': b2['enemy_move'],\n"
        "    'turn2_volatile': v2,\n"
        "    'turn2_dmg_to_user': b2['dmg_to_user'],\n"
        "    'errors': [e for e in ev1 + ev2 if e['type'] == 'error'],\n"
        "}))" % _MARKER
    )
    assert res["errors"] == []
    assert res["turn1_enemy_move"] == "dig"
    assert "dig" in res["turn1_volatile"]
    assert res["turn2_enemy_move"] == "dig"
    assert "dig" not in res["turn2_volatile"]
    assert res["turn2_dmg_to_user"] > 0


def test_user_forced_two_turn_move_completes_on_next_turn():
    """Player Pokemon mid-Bounce is forced to complete Bounce on turn 2."""
    res = _subrun(
        "from harness.driver import Driver\n"
        "d = Driver(\n"
        "    seed={'main': {'name': 'Gyarados', 'id': 130, 'level': 50, 'attacks': ['bounce']}},\n"
        "    settings_overrides={'battle.cards_per_round': 1, 'battle.smart_battle': False},\n"
        ")\n"
        "from Ankimon import battle_loop\n"
        "d.set_enemy(name='Magikarp', species_id=129, level=50, attacks=['splash'])\n"
        "ev1 = d.answer('good')\n"
        "b1 = [e for e in ev1 if e['type'] == 'battle'][-1]\n"
        "v1 = sorted(battle_loop._state.new_state.user.active.volatile_status)\n"
        "# Add another move to main_pokemon.attacks before turn 2 to prove forced_move overrides random/smart selection.\n"
        "d.services.main_pokemon.attacks = ['splash', 'tackle']\n"
        "ev2 = d.answer('good')\n"
        "b2 = [e for e in ev2 if e['type'] == 'battle'][-1]\n"
        "v2 = sorted(battle_loop._state.new_state.user.active.volatile_status)\n"
        "print(%r + json.dumps({\n"
        "    'turn1_user_move': b1['user_move'],\n"
        "    'turn1_volatile': v1,\n"
        "    'turn2_user_move': b2['user_move'],\n"
        "    'turn2_volatile': v2,\n"
        "    'errors': [e for e in ev1 + ev2 if e['type'] == 'error'],\n"
        "}))" % _MARKER
    )
    assert res["errors"] == []
    assert res["turn1_user_move"] == "bounce"
    assert "bounce" in res["turn1_volatile"]
    assert res["turn2_user_move"] == "bounce"
    assert "bounce" not in res["turn2_volatile"]
