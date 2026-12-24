"""Items whose pictures ship with the add-on can be found and bought."""

import csv
from pathlib import Path

from Ankimon import utils
from Ankimon.functions.encounter_data import FOSSIL_HALVES, FOSSILS

SRC = Path(__file__).resolve().parents[1] / "src" / "Ankimon"
with open(SRC / "data_files" / "items.csv", encoding="utf-8") as _file:
    COSTS = {row["identifier"]: int(row["cost"]) for row in csv.DictReader(_file)}


def test_bundled_items_have_a_picture_and_a_price():
    for item in (*utils._BUNDLED_FOSSILS, *utils.ONE_TIME_ITEMS):
        assert (SRC / "addon_sprites" / "items" / f"{item}.png").is_file(), item
        assert COSTS[item] > 0, item


def test_two_fossil_halves_cost_as_much_as_a_whole_fossil():
    assert {COSTS[half] * 2 for half in FOSSIL_HALVES} == {COSTS["jaw-fossil"]}
    assert COSTS["jaw-fossil"] in {COSTS[fossil] for fossil in FOSSILS}
