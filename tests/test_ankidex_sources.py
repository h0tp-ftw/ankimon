"""Why a Pokémon is never in the wild, as the Ankidex explains it."""

import json
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

ANKIDEX = Path(__file__).resolve().parents[1] / "src/Ankimon/ankidex"

SCRIPT = r"""
const fs = require('fs'), path = require('path');
const [folder, payload] = process.argv.slice(1);
global.window = {};
global.fetch = async file => ({json: async () => JSON.parse(fs.readFileSync(path.join(folder, file), 'utf8'))});
eval(fs.readFileSync(path.join(folder, 'ankidex.js'), 'utf8') + `
  (async () => {
    const {sources, prerequisites, owned} = JSON.parse(payload);
    state.sources = {
      fossils: sources.fossils,
      events: new Set(sources.events),
      unavailable: new Set(sources.unavailable),
    };
    state.prerequisites = prerequisites;
    state.collection.owned = new Set(owned);
    await loadSpeciesData();
    const base = state.allPokemon.filter(p => p.actual_id === p.species_id);
    console.log(JSON.stringify(Object.fromEntries(base.map(p => {
      const id = p.actual_id, {status, text, detail} = getCatchInfo(p, id);
      return [id, {status, words: text + ' ' + detail, seal: getSeal(p, id)}];
    }))));
  })();
`);
"""


def _payload(owned=(), items=None):
    from Ankimon.ankidex.ankidex_data import get_ankidex_data

    db = SimpleNamespace(
        execute=lambda query: SimpleNamespace(fetchall=lambda: []),
        get_caught_ids=lambda: owned,
        get_seen_ids=lambda: (),
        get_all_items=lambda: [
            {"item_name": name, "quantity": quantity}
            for name, quantity in (items or {}).items()
        ],
    )
    return get_ankidex_data(db, None)


@pytest.fixture
def look(monkeypatch):
    if shutil.which("node") is None:
        pytest.skip("Node.js is unavailable")
    from Ankimon.ankidex import ankidex_data

    monkeypatch.setattr(ankidex_data, "build_encounterable_ids", lambda settings: set())

    def run(owned=(), items=None):
        result = subprocess.run(
            ["node", "-e", SCRIPT, str(ANKIDEX), json.dumps(_payload(owned, items))],
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        return {int(id_): info for id_, info in json.loads(result.stdout).items()}

    return run


def test_every_species_that_never_spawns_has_a_reason(look):
    from Ankimon.functions import encounter_data

    tiers = ("NORMAL", "BABY", "ULTRA", "LEGENDARY", "MYTHICAL", "PARADOX")
    wild = {id_ for tier in tiers for id_ in getattr(encounter_data, tier)}
    wild -= set(encounter_data.UNAVAILABLE)
    starters = set(encounter_data.STARTERS)
    first = {id_ for id_ in starters if id_ not in encounter_data.PREREQUISITES}
    assert len(first) == 27
    reasons = {"Fossil", "Events only", "Not found yet"}
    for id_, info in look().items():
        # Zygarde has the id of its form in the game, and it does spawn.
        if id_ == 718:
            continue
        # Only a starter itself comes from events. Its evolutions need it first.
        assert ("events" in info["words"]) == (id_ in first), (id_, info)
        if id_ in starters - first:
            assert info["status"] == "Locked" and "First, catch " in info["words"], id_
        else:
            assert (info["status"] in reasons) == (id_ not in wild), (id_, info)
        if id_ not in wild:
            kind = "fossil" if info["status"] == "Fossil" else "locked"
            assert info["seal"] == kind, id_


def test_a_fossil_names_its_item_and_counts_the_players(look):
    dex = look(items={"Helix-Fossil": 1, "old-amber": 3})
    assert "Only a Helix Fossil can bring it back" in dex[138]["words"]
    assert "You have one." in dex[138]["words"]
    assert (
        "Only an Old Amber" in dex[142]["words"] and "You have 3." in dex[142]["words"]
    )
    assert "Look for one in the Mart" in dex[140]["words"]
    # An evolution leads back to the same item.
    assert "It evolves from a Pokémon that a Helix Fossil" in dex[139]["words"]


def test_an_evolution_is_open_once_the_player_had_the_one_before(look):
    dex = look(owned=(138, 1))
    assert dex[138]["seal"] == ""
    for id_, name in ((139, "Omanyte"), (2, "Bulbasaur")):
        assert dex[id_] == {
            "status": "By evolving",
            "words": f"Evolve {name} to get it. ",
            "seal": "",
        }
    assert dex[3]["status"] == "Locked" and "First, catch " in dex[3]["words"]


def test_the_bag_and_the_ankidex_share_one_list_of_fossils():
    from Ankimon.ankidex.ankidex_data import _sources
    from Ankimon.functions import encounter_data

    fossils = _sources(None)["fossils"]
    assert {v["item"]: int(k) for k, v in fossils.items()} == encounter_data.FOSSILS
    assert set(encounter_data.FOSSILS.values()) <= set(encounter_data.UNAVAILABLE)
    source = (ANKIDEX.parent / "pyobj/item_window.py").read_text(encoding="utf-8")
    assert "self.fossil_pokemon = dict(FOSSILS)" in source


def test_a_broken_item_table_still_shows_the_fossils():
    from Ankimon.ankidex.ankidex_data import _sources

    def fail():
        raise RuntimeError("no such table: items")

    sources = _sources(SimpleNamespace(get_all_items=fail))
    assert sources["fossils"]["138"] == {"item": "helix-fossil", "owned": 0}


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is unavailable")
def test_a_fossil_plays_a_different_animation_every_day():
    script = r"""
const js = require('fs').readFileSync(process.argv[1], 'utf8');
const part = (from, to) => js.slice(js.indexOf(from), js.indexOf(to));
const state = { ui: {}, today: '' };
const days = JSON.parse(process.argv[2]);
eval(part('const FOSSIL_SCENES', 'const SEAL_SIZE') + part('function getFossilScene', 'const getScene') + `
  const seen = days.map(day => {
    state.today = day;
    const scene = getFossilScene();
    Object.assign(state.ui, { fossilScene: scene, fossilDay: day });
    return scene;
  });
  // Looking without opening one doesn't use it up.
  state.today = 'later';
  const next = [getFossilScene(), getFossilScene()];
  state.ui.fossilScene = 'removed';
  console.log(JSON.stringify({ all: FOSSIL_SCENES, seen, next, unknown: getFossilScene() }));`);
"""
    # Twice on one day, then a week away
    days = ["12-01", "12-01", "12-02", "12-03", "12-10", "12-11", "12-12"]
    result = subprocess.run(
        ["node", "-e", script, str(ANKIDEX / "seals.js"), json.dumps(days)],
        check=True,
        capture_output=True,
        text=True,
    )
    cycle = json.loads(result.stdout)
    first, second, third, fourth, fifth = cycle["all"]
    assert cycle["seen"] == [first, first, second, third, fourth, fifth, first]
    assert cycle["next"] == [second, second]
    assert cycle["unknown"] == first


def test_the_last_fossil_animation_is_remembered(look):
    from Ankimon.ankidex.ankidex_data import _prefs, get_ankidex_data

    saved = {"ankidex.fossilScene": "ghost", "ankidex.fossilDay": "2026-12-22"}
    prefs = _prefs(
        SimpleNamespace(get=lambda key, default=None: saved.get(key, default))
    )
    assert (prefs["fossilScene"], prefs["fossilDay"]) == ("ghost", "2026-12-22")
    db = SimpleNamespace(
        execute=lambda query: SimpleNamespace(fetchall=lambda: []),
        get_seen_ids=lambda: (),
    )
    assert len(get_ankidex_data(db, None)["today"]) == 10


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is unavailable")
def test_a_form_of_some_regions_says_where_it_appears(monkeypatch):
    from Ankimon.ankidex import ankidex_data

    monkeypatch.setattr(ankidex_data, "build_encounterable_ids", lambda settings: set())
    script = r"""
const fs = require('fs'), path = require('path');
const [folder, payload] = process.argv.slice(1);
global.window = {};
global.fetch = async file => ({json: async () => JSON.parse(fs.readFileSync(path.join(folder, file), 'utf8'))});
eval(fs.readFileSync(path.join(folder, 'ankidex.js'), 'utf8') + `
  (async () => {
    state.regionalData = JSON.parse(payload);
    await loadSpeciesData();
    const look = id => { const {status, detail, regions} = getWildInfo(state.speciesMap[id], id); return {status, detail, regions}; };
    state.collection.encounterable = new Set([550]);
    const away = look(10247);
    state.collection.encounterable = new Set([550, 10247]);
    console.log(JSON.stringify({ away, there: look(10247),
      names: [10247, 10029, 20001].map(id => formatLoreName(state.speciesMap[id].name)),
      sprites: [getSpritePath(20001, 'animated'), getSpritePath(412, 'animated')] }));
  })();
`);
"""
    result = subprocess.run(
        ["node", "-e", script, str(ANKIDEX), json.dumps(_payload()["regional_data"])],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    page = json.loads(result.stdout)
    where = "It only appears while you are in Hisui or Paldea."
    assert page["away"] == {"status": "Can't appear now", "detail": where}
    assert page["there"] == {"status": "Can appear now", "detail": where, "regions": []}
    assert page["sprites"] == [
        "../addon_sprites/pokemon/front_default_gif/20001.gif",
        "../user_files/sprites/front_default_gif/412.gif",
    ]
    from Ankimon.functions.pokedex_functions import get_pretty_name_for_id

    assert page["names"] == ["White-Striped Basculin", "Jumbo Pumpkaboo", "Sandy Burmy"]
    assert page["names"] == [get_pretty_name_for_id(i) for i in (10247, 10029, 20001)]
