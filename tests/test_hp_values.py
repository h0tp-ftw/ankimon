"""``functions/hp_values.py``: HP made safe for the battle window and the HUD."""

import sys
from pathlib import Path

import pytest

_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from Ankimon.functions.hp_values import safe_hp_pair  # noqa: E402


@pytest.mark.parametrize(
    "hp, max_hp, expected",
    [
        (12, 20, (12, 20)),
        ("12", 20.9, (12, 20)),
        (None, None, (0, 1)),
        ("invalid", 0, (0, 1)),
        (float("inf"), float("nan"), (0, 1)),
        (-5, 20, (0, 20)),
        (150, 100, (100, 100)),
        (10**400, 1, (1, 1)),
    ],
)
def test_safe_hp_pair(hp, max_hp, expected):
    assert safe_hp_pair(hp, max_hp) == expected
