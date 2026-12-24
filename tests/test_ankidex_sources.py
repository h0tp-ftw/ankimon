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
const read = file => fs.readFileSync(path.join(folder, file), 'utf8');
eval(read('../web/pokemon-sprites.js') + read('ankidex.js') + `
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


def test_a_fossil_in_two_halves_names_both(look):
    dex = look(items={"fossilized-bird": 1, "Fossilized-Dino": 2})
    for id_, halves, hint in (
        (880, ("Bird", "Drake"), "You have the Fossilized Bird. Look for the other"),
        (881, ("Bird", "Dino"), "You have both. Use one in your Bag."),
        (882, ("Fish", "Drake"), "Look for them in the Mart"),
        (883, ("Fish", "Dino"), "You have the Fossilized Dino. Look for the other"),
    ):
        assert dex[id_]["status"] == "Fossil" and dex[id_]["seal"] == "fossil"
        words = "Only a Fossilized {} and a Fossilized {} together can".format(*halves)
        assert words in dex[id_]["words"] and hint in dex[id_]["words"], dex[id_]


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
    pairs = {int(k): v for k, v in fossils.items() if "other" in v}
    assert {
        id_: (v["item"], v["other"]["item"]) for id_, v in pairs.items()
    } == encounter_data.FOSSIL_PAIRS
    assert {
        v["item"]: int(k) for k, v in fossils.items() if "other" not in v
    } == encounter_data.FOSSILS
    assert set(map(int, fossils)) <= set(encounter_data.UNAVAILABLE)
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
const read = file => fs.readFileSync(path.join(folder, file), 'utf8');
eval(read('../web/pokemon-sprites.js') + read('ankidex.js') + `
  (async () => {
    const {regional_data, sources} = JSON.parse(payload);
    state.regionalData = regional_data;
    state.sources = {fossils: {}, changes: sources.changes, events: new Set(), unavailable: new Set()};
    await loadSpeciesData();
    const look = id => { const {status, detail, regions} = getWildInfo(state.speciesMap[id], id); return {status, detail, regions}; };
    state.collection.encounterable = new Set([550]);
    const away = look(10247);
    const wash = state.speciesMap[10009];
    const {text, status, detail} = getWildInfo(wash, 10009);
    state.collection.encounterable = new Set([550, 10247, 745]);
    console.log(JSON.stringify({ away, there: look(10247), dusk: look(10152), rotom: {text, status, detail, seal: getSeal(wash, 10009)},
      names: Object.fromEntries(state.allPokemon.map(p => [p.actual_id, formatLoreName(p._enName || p.name)])),
      sprites: [getSpritePath(20001, 'animated'), getSpritePath(412, 'animated')] }));
  })();
`);
"""
    result = subprocess.run(
        ["node", "-e", script, str(ANKIDEX), json.dumps(_payload())],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    page = json.loads(result.stdout)
    where = "It only appears while you are in Hisui or Paldea."
    assert page["away"] == {"status": "Can't appear now", "detail": where}
    assert page["there"] == {"status": "Can appear now", "detail": where, "regions": []}
    assert page["dusk"]["detail"] == (
        "It only appears while you are in Paldea, in the last hour before night."
    )
    assert page["sprites"] == [
        "../addon_sprites/pokemon/front_default_gif/20001.gif",
        "../user_files/sprites/front_default_gif/412.gif",
    ]
    from Ankimon.functions.pokedex_functions import get_pretty_name_for_id

    from Ankimon.functions.encounter_data import FORM_WEIGHTS
    from Ankimon.functions.rotom import DEVICES

    # The games give these forms no names of their own.
    for base, forms in {**FORM_WEIGHTS, 479: DEVICES}.items():
        name = get_pretty_name_for_id(base)
        assert "-" not in name and " " not in name
        for id_ in forms:
            assert page["names"][str(id_)] == name == get_pretty_name_for_id(id_), id_
    for id_, name in {10023: "White Kyurem", 10091: "Alolan Rattata"}.items():
        assert page["names"][str(id_)] == name == get_pretty_name_for_id(id_)

    # Only the Rotom Catalog makes these.
    where = {"text": "Use a Rotom Catalog on a Rotom to get it."}
    assert page["rotom"] == {
        **where,
        "status": "By changing form",
        "detail": "Look for one in the Mart.",
        "seal": "",
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is unavailable")
def test_a_species_shows_the_form_that_the_player_has():
    """Forms that share one name share a tile: caught, or else seen, or else the first."""
    script = r"""
const fs = require('fs'), path = require('path');
const [folder, payload] = process.argv.slice(1);
global.window = {};
global.fetch = async file => ({json: async () => JSON.parse(fs.readFileSync(path.join(folder, file), 'utf8'))});
const read = file => fs.readFileSync(path.join(folder, file), 'utf8');
eval(read('../web/pokemon-sprites.js') + read('ankidex.js') + `
  (async () => {
    syncControls = renderGrid = showProgress = () => {};
    state.registry = {};
    state.ui.mode = 'collection';
    await loadSpeciesData();
    console.log(JSON.stringify(JSON.parse(payload).map(({owned, seen, shiny, filter, search, sort}) => {
      state.collection.owned = new Set(owned);
      state.collection.seen = new Set(seen);
      state.collection.shinies = new Set(shiny || []);
      Object.assign(state.ui, {activeFilter: filter || 'all', searchQuery: search || '', sortMode: sort || 'id-asc'});
      applyFiltersAndRender();
      return state.visibleIds.map(id => [id, displayNumber(state.speciesMap[id])]);
    })));
  })();
`);
"""
    indigo, violet = 10141, 10142
    cases = [
        ({"owned": [indigo], "search": "minior"}, [[indigo, "#0774"]]),
        ({"owned": [774, indigo], "search": "minior"}, [[774, "#0774"]]),
        ({"seen": [violet], "search": "minior"}, [[violet, "#0774"]]),
        ({"owned": [violet], "seen": [774], "search": "774"}, [[violet, "#0774"]]),
        ({"search": "minior"}, [[774, "#0774"]]),
        ({"owned": [774], "search": "10141"}, [[indigo, "#0774"]]),
        ({"owned": [20002], "search": "burmy"}, [[20002, "#0412"]]),
        ({"owned": [indigo], "filter": "caught"}, [[indigo, "#0774"]]),
        ({"owned": [indigo], "filter": "uncaught", "search": "minior"}, []),
        (
            {"owned": [indigo], "seen": [violet], "filter": "seen"},
            [],
        ),
        ({"seen": [violet], "filter": "seen"}, [[violet, "#0774"]]),
        ({"filter": "uncaught", "search": "minior"}, [[774, "#0774"]]),
        # Looking for one form still finds that one.
        (
            {"owned": [479], "filter": "uncaught", "search": "rotom-wash"},
            [[10009, "#0479"]],
        ),
        ({"owned": [479], "filter": "caught", "search": "rotom-wash"}, []),
        # Any shiny one counts, not only the form that the tile shows.
        (
            {"owned": [indigo, violet], "shiny": [violet], "filter": "shiny"},
            [[violet, "#0774"]],
        ),
        # Other forms have a name of their own, and don't replace the first one.
        ({"owned": [10091], "search": "rattata"}, [[19, "#0019"]]),
        ({"owned": [10322], "search": "tatsugiri"}, [[978, "#0978"]]),
        ({"owned": [10322], "filter": "caught"}, [[10322, "#10322"]]),
        (
            {"owned": [19], "filter": "uncaught", "search": "rattata"},
            [[10091, "#10091"]],
        ),
        # The tile stays in its place.
        ({"owned": [indigo]}, None),
        ({"owned": [indigo], "sort": "id-desc"}, None),
    ]
    payload = [{"owned": [], "seen": [], **case} for case, _ in cases]
    result = subprocess.run(
        ["node", "-e", script, str(ANKIDEX), json.dumps(payload)],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    tiles = json.loads(result.stdout)
    for (case, wanted), shown in zip(cases, tiles):
        assert wanted is None or shown == wanted, case
    numbers = [int(number[1:]) for _, number in tiles[-2]]
    assert numbers == list(range(1, 1026))
    assert [int(number[1:]) for _, number in tiles[-1]] == numbers[::-1]
    assert [indigo, "#0774"] in tiles[-2]


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is unavailable")
def test_open_details_follow_their_tile_to_a_new_form():
    script = r"""
const fs = require('fs'), path = require('path');
const [folder, payload] = process.argv.slice(1);
global.window = {};
global.fetch = async file => ({json: async () => JSON.parse(fs.readFileSync(path.join(folder, file), 'utf8'))});
const read = file => fs.readFileSync(path.join(folder, file), 'utf8');
eval(read('../web/pokemon-sprites.js') + read('ankidex.js') + `
  (async () => {
    const chosen = [];
    syncControls = renderGrid = showProgress = renderDexNav = showHelp = () => {};
    selectPokemon = id => chosen.push(state.ui.selectedPokemonId = id);
    state.registry = {};
    state.ui.mode = 'collection';
    const push = (owned, names) => window.initializeAnkidex({owned, seen: [], shinies: [], i18n: {names}});
    await loadSpeciesData();
    for (const [id, filter, before, after] of JSON.parse(payload)) {
      state.ui.activeFilter = filter;
      state.ui.selectedPokemonId = null;
      await push(before);
      state.ui.selectedPokemonId = id;
      await push(after);
    }
    console.log(JSON.stringify(chosen));
  })();
`);
"""
    cases = [
        (774, "all", [], [10141], 10141),  # Caught another form of it
        (774, "all", [], [774], 774),
        (774, "uncaught", [], [774], 774),
        (774, "all", [774], [774, 10141], 774),
        (10136, "all", [774], [774, 10141], 10136),  # Opened from the Forms list
        (19, "all", [], [10091], 19),
    ]
    result = subprocess.run(
        ["node", "-e", script, str(ANKIDEX), json.dumps([case[:4] for case in cases])],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert json.loads(result.stdout) == [case[4] for case in cases]


def test_forms_without_a_name_of_their_own_are_translated():
    from Ankimon.ankidex.ankidex_data import _ankidex_i18n
    from Ankimon.functions import pokedex_functions as pokedex

    german = SimpleNamespace(get=lambda key, default=None: 6)
    names = _ankidex_i18n(german)["names"]
    forms = [
        entry
        for entry in pokedex._load_pokedex_cache().values()
        if pokedex._has_one_name(entry["name"])
    ]
    assert {10126, 10137, 20001} <= {form["actual_id"] for form in forms}
    for form in forms:
        species = names[str(form["species_id"])]
        assert names.get(str(form["actual_id"])) == species, form["name"]
