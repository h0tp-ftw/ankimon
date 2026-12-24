"""Run the Mega/Primal ability probes in isolation from the suite's engine mocks.

* probe_mega_abilities: every Mega and Primal ability in pokedex.json either acts
  in a real battle turn or is listed as having nothing to act on (#1143, #1146).
* probe_species_ability_refresh: Pokemon caught before a form's ability was
  corrected in pokedex.json are given the corrected one (#1145).
"""

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(
    "probe",
    ["probe_mega_abilities.py", "probe_species_ability_refresh.py"],
)
def test_mega_ability_probe(probe):
    proc = subprocess.run(
        [sys.executable, str(ROOT / "harness/checks" / probe)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
