"""Sparks on the Discovery Map join, split and go on without getting lost."""

import json
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

ANKIDEX_JS = Path(__file__).resolve().parents[1] / "src/Ankimon/ankidex/ankidex.js"

# Uxie, Mesprit and Azelf lead to Dialga and Palkia, then Giratina, then Arceus.
SCRIPT = r"""
const js = require('fs').readFileSync(process.argv[1], 'utf8');
const owned = new Set(JSON.parse(process.argv[2]));
const state = {
  prerequisites: {483: [480, 481, 482], 484: [480, 481, 482], 487: [483, 484], 493: [487]},
  fullSpeciesMap: {480: 'Psychic', 481: 'Psychic', 482: 'Psychic', 483: 'Steel', 484: 'Water', 487: 'Ghost', 493: 'Normal'},
};
for (const id in state.fullSpeciesMap) state.fullSpeciesMap[id] = {types: [state.fullSpeciesMap[id]]};
const nodes = {
  480: {x: 54, y: 100}, 481: {x: 54, y: 228}, 482: {x: 54, y: 356},
  483: {x: 254, y: 164}, 484: {x: 254, y: 292}, 487: {x: 454, y: 228}, 493: {x: 654, y: 229},
};
const isOwned = id => owned.has(id), getVisibilityState = id => (owned.has(id) ? 2 : 0);
const asRequirements = ids => ({ids, any: false});
eval(js.slice(js.indexOf('const FLOW_SECONDS'), js.indexOf('const mapState = {')) + `
  const html = linksHtml(nodes), read = (tag, name) => (tag.match(new RegExp(name + '="([^"]*)"')) || [])[1];
  console.log(JSON.stringify(html.match(/<path[^>]*>/g).map(tag => ({
    kind: read(tag, 'class'), from: read(tag, 'data-from'), to: read(tag, 'data-to'), d: read(tag, ' d'),
    dashes: read(tag, 'stroke-dasharray'), type: (tag.match(/--type: ([^;"]*)/) || [])[1],
    start: parseFloat((tag.match(/--from: ([-0-9.]+)/) || [])[1]), gap: parseFloat((tag.match(/--gap: ([0-9.]+)/) || [])[1]), width: parseFloat((tag.match(/--width: ([0-9.]+)/) || [])[1]),
  }))));`);
"""


def _links(*owned):
    result = subprocess.run(
        ["node", "-e", SCRIPT, str(ANKIDEX_JS), json.dumps(owned)],
        check=True,
        capture_output=True,
        text=True,
    )
    paths = json.loads(result.stdout)
    lines = [p for p in paths if "px-path" in p["kind"]]
    sparks = {}
    for path in paths:
        if path["kind"] == "px-spark":
            sparks.setdefault((path["from"], path["to"], path["d"]), []).append(path)
    return lines, sparks


def _stretches(sparks):
    """For each stretch, when every Pokémon's spark is at its start and its end."""
    for (start, to, d), stripes in sparks.items():
        points = [tuple(map(float, p.split())) for p in d[1:].split("L")]
        length = sum(
            abs(a[0] - b[0]) + abs(a[1] - b[1]) for a, b in zip(points, points[1:])
        )
        speed = stripes[0]["gap"] / 4
        fronts = {}
        assert len(start.split()) == len(stripes)
        for pokemon, stripe in zip(start.split(), stripes):
            drawn = sum(float(n) for n in stripe["dashes"].split()[:-1])
            fronts[pokemon] = (stripe["start"] - drawn) / speed
        ends = {pokemon: time + length / speed for pokemon, time in fronts.items()}
        yield points, to, fronts, ends


def _apart(a, b):
    return min((a - b) % 4, (b - a) % 4)


node = pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is unavailable")


@node
def test_every_spark_goes_on_where_its_stretch_ends():
    _lines, sparks = _links(480, 481, 482, 483, 484, 487, 493)
    stretches = list(_stretches(sparks))
    handovers = 0
    for points, to, _fronts, ends in stretches:
        following = [s for s in stretches if s[0][0] == points[-1]]
        assert following or to == "493", f"a spark gets lost at {points[-1]}"
        for _points, _to, fronts, _ends in following:
            handovers += 1
            if set(ends) <= set(fronts):
                pairs = [(ends[p], fronts[p]) for p in ends]
            else:  # Through a box, where it may wait for its turn
                waits = (min(fronts.values()) - min(ends.values())) % 4
                assert waits < 1 or waits > 3.98, (points, waits)
                pairs = []
            assert all(_apart(a, b) < 0.02 for a, b in pairs), (points, pairs)
    # 3 legs join, 2 branches, 2 boxes, 2 legs join, Giratina, and the way to Arceus
    assert handovers == 3 + 2 + 2 + 2 + 1 + 1


@node
def test_sparks_file_in_without_colliding():
    _lines, sparks = _links(480, 481, 482, 483, 484, 487, 493)
    fronts = {}
    for _points, _to, _fronts, ends in _stretches(sparks):
        if len(ends) == 1:
            fronts.update(ends)
    for junction in (["480", "481", "482"], ["483", "484"]):
        order = [fronts[pokemon] for pokemon in junction]
        for (pokemon, first), second in zip(zip(junction, order), order[1:]):
            stripes = next(s for k, s in sparks.items() if k[0] == pokemon)
            size = float(stripes[0]["dashes"].split()[-2])
            assert _apart(first, second) >= size / 32, "the next one runs into it"


@node
def test_joined_sparks_keep_every_color_and_split_whole():
    lines, sparks = _links(480, 481, 482, 483, 484, 487, 493)

    def find(start, to):
        found = [s for (a, b, _), s in sparks.items() if (a, b) == (start, to)]
        assert len(found) == 1
        return found[0], sum(float(p["dashes"].split()[-2]) for p in found[0])

    joined, length = find("480 481 482", "483 484")
    for target in ("483", "484"):
        half, half_length = find("480 481 482", target)
        assert half_length == length and half[0]["width"] < joined[0]["width"]
    stripes, _ = find("483 484", "487")
    assert [p["type"] for p in stripes] == ["var(--type-steel)", "var(--type-water)"]
    shared = [p for p in lines if (p["from"], p["to"]) == ("483 484", "487")]
    assert [p["type"] for p in shared] == ["var(--type-ghost)"]


@node
def test_missing_pokemon_send_nothing_and_give_nothing_away():
    lines, sparks = _links(480)
    assert {start for start, _to, _d in sparks} == {"480", "480 481 482"}
    unmet = [p for p in lines if "met" not in p["kind"]]
    assert unmet and not any(p.get("type") for p in unmet)


def test_blue_links_setting_reaches_the_page():
    from Ankimon.ankidex.ankidex_data import _prefs

    def prefs(**saved):
        saved = {key.replace("__", "."): value for key, value in saved.items()}
        return _prefs(
            SimpleNamespace(get=lambda key, default=None: saved.get(key, default))
        )

    assert prefs()["typeColors"] is True
    assert prefs(gui__ankidex_type_colors=False)["typeColors"] is False
