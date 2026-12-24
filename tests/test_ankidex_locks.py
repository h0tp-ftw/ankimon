"""The lock in the Ankidex list means "catch others first", as the Catch tab does."""

import json
import re
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from test_encounter_functions import ef

ANKIDEX = Path(__file__).resolve().parents[1] / "src/Ankimon/ankidex"

pytestmark = pytest.mark.skipif(
    shutil.which("node") is None, reason="Node.js is unavailable"
)

# Runs the whole page script on the real Pokédex and draws every tile.
SCRIPT = r"""
const fs = require('fs'), path = require('path');
const [folder, payload] = process.argv.slice(1);
global.window = {};
global.pixelUnknown = () => ({outerHTML: '<i class="px-unknown"></i>'});  // pixel-dex.js draws on a page
global.fetch = async file => ({json: async () => JSON.parse(fs.readFileSync(path.join(folder, file), 'utf8'))});
const read = file => fs.readFileSync(path.join(folder, file), 'utf8');
eval(read('../web/pokemon-sprites.js') + read('ankidex.js') + `
  (async () => {
    const data = JSON.parse(payload);
    for (const kind of ['owned', 'shinies', 'seen', 'encounterable'])
      state.collection[kind] = new Set(data[kind]);
    state.prerequisites = data.prerequisites;
    await loadSpeciesData();
    await loadFlavorData();
    console.log(JSON.stringify(Object.fromEntries(state.allPokemon.map(p => {
      const {text, detail = ''} = describePokemon(p.actual_id);
      return [p.actual_id, {
        html: tileHtml(p), species: p.species_id,
        status: getCatchInfo(p, p.actual_id).status, dialogue: text + ' ' + detail,
      }];
    }))));
  })();
`);
"""


def _tiles(monkeypatch, *owned, shinies=(), seen=(), encounterable=()):
    from Ankimon.ankidex import ankidex_data

    monkeypatch.setattr(
        ankidex_data, "build_encounterable_ids", lambda settings: set(encounterable)
    )

    def execute(query):
        ids = shinies if "shiny" in query else ()
        return SimpleNamespace(fetchall=lambda: [(id_,) for id_ in ids])

    db = SimpleNamespace(
        execute=execute, get_caught_ids=lambda: owned, get_seen_ids=lambda: seen
    )
    payload = json.dumps(ankidex_data.get_ankidex_data(db, None))
    result = subprocess.run(
        ["node", "-e", SCRIPT, str(ANKIDEX), payload],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    tiles = {int(id_): tile for id_, tile in json.loads(result.stdout).items()}
    for tile in tiles.values():
        tile["marks"] = re.findall(
            r'aria-label="(\w+)"',
            re.search(r'<span class="marks">(.*?)</span>', tile["html"])[1],
        )
    return tiles


@pytest.mark.parametrize(
    "owned",
    [
        (),
        (1, 4, 7, 151),
        (144, 145),
        (2, 150, 484, 1007),
        (480, 481, 482, 716, 717, 10119),
    ],
)
def test_the_list_the_catch_tab_and_the_game_agree(monkeypatch, owned):
    # Some have been seen. That changes what the page shows, but not the lock.
    tiles = _tiles(monkeypatch, *owned, seen={2, 5, 249, 483} - set(owned))
    assert len(tiles) > 1000
    for id_, tile in tiles.items():
        locked = "Locked" in tile["marks"]
        assert locked == (tile["status"] in ("Locked", "In progress")), id_
        # The game has one more rule for Mega and Gigantamax forms.
        if id_ == tile["species"] or id_ == 10119:
            blocked = not ef._meets_prerequisites(id_, set(owned))
            assert locked == (blocked and id_ not in owned), id_
        if locked:
            assert "First, catch " in tile["dialogue"], id_
            assert re.search(r'<svg class="locked".*?#icon-lock"', tile["html"]), id_


def test_the_lock_goes_away_when_the_requirements_are_met(monkeypatch):
    lugia = [
        _tiles(monkeypatch, *owned)[249]
        for owned in ((), (144, 145), (144, 145, 146), (249,))
    ]
    assert [tile["status"] for tile in lugia] == [
        "Locked",
        "In progress",
        "Can't appear now",
        "Caught",
    ]
    assert [tile["marks"] for tile in lugia] == [["Locked"], ["Locked"], [], ["Caught"]]


def test_any_one_requirement_can_be_enough(monkeypatch):
    assert _tiles(monkeypatch)[1024]["marks"] == ["Locked"]
    assert _tiles(monkeypatch, 1008)[1024]["marks"] == []


def test_a_generation_that_is_turned_off_has_no_locks_of_its_own(monkeypatch):
    # Sprigatito can't appear, and there is nothing to catch first.
    sprigatito = _tiles(monkeypatch, encounterable=(1,))[906]
    assert sprigatito["status"] == "Can't appear now"
    assert sprigatito["marks"] == []


def test_a_caught_shiny_has_its_name_in_foil_and_no_lock(monkeypatch):
    # Venusaur was caught before the player had its first form.
    shinies = (3, 52, 63, 10100)
    tiles = _tiles(monkeypatch, 6, *shinies, shinies=shinies)

    def foil(name):
        word = '<span class="sr-only">Shiny </span>'
        return f'<span class="px-shiny">{word}{name}</span>'

    assert tiles[3]["marks"] == ["Caught"]
    for id_, name in ((3, "Venusaur"), (10100, "Alolan Raichu")):
        assert f'<span class="name">{foil(name)}</span>' in tiles[id_]["html"]
    assert '<span class="name">Charizard</span>' in tiles[6]["html"]

    # Its entry in the dialogue box has it too.
    assert f"asleep, {foil('Abra')} can" in tiles[63]["dialogue"]
    # Meowth's entry only names another one, Galarian Meowth.
    assert "Galarian Meowth." in tiles[52]["dialogue"]


def test_progress_is_written_as_a_fraction(monkeypatch):
    assert _tiles(monkeypatch, 144, 145)[249]["dialogue"].endswith("2/3 caught.")
