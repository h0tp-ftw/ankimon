"""Run the ability and move rules probes in isolation from the suite's engine mocks.

* probe_ability_rules: the 31 abilities the pinned battle engine handled only
  partly (Armor Tail, Good as Gold, Clear Body and friends, Sturdy, Magic Guard,
  Neutralizing Gas, ...) behave as the games say in real battle turns, and
  Neutralizing Gas reaches every one of them.
* probe_move_type_abilities: Pixilate and its like, and Normalize, change the moves
  that they should, and their boost and the same-type bonus multiply.
* probe_multi_hit_and_weight_moves: Double Kick, Triple Kick and every other
  multi-hit move deal the damage of all their hits, and Low Kick, Grass Knot,
  Heavy Slam and Heat Crash go by the right weight.
"""

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(
    "probe",
    [
        "probe_ability_rules.py",
        "probe_move_type_abilities.py",
        "probe_multi_hit_and_weight_moves.py",
    ],
)
def test_ability_rules_probe(probe):
    proc = subprocess.run(
        [sys.executable, str(ROOT / "harness/checks" / probe)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
