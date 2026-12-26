"""Rare sightings in the Ankidex: how rare they are, and which badges they give."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ADDON = Path(__file__).resolve().parents[1] / "src/Ankimon"
SIGHTINGS_JS = ADDON / "ankidex/sightings.js"


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is unavailable")
def test_each_sighting_is_as_rare_as_promised():
    script = r"""
const js = require('fs').readFileSync(process.argv[1], 'utf8');
eval(js.slice(js.indexOf('const SIGHTINGS'), js.indexOf('function rollForSighting')) + `
  const seen = {}, rolls = 8888 * 1000;
  for (let i = 0; i < rolls; i++) {
    const kind = pickSighting((i + 0.5) / rolls);
    seen[kind] = (seen[kind] || 0) + 1;
  }
  const oneIn = Object.entries(seen).map(([kind, n]) => [kind, Math.round(rolls / n)]);
  console.log(JSON.stringify(Object.fromEntries(oneIn)));`);
"""
    result = subprocess.run(
        ["node", "-e", script, str(SIGHTINGS_JS)],
        check=True,
        capture_output=True,
        text=True,
    )
    assert json.loads(result.stdout) == {
        "hooh": 8888,
        "ditto": 1000,
        "mew": 2000,
        "rapidash": 2000,
        "null": 1,
    }


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is unavailable")
def test_a_sighting_can_happen_while_sprites_are_hidden():
    script = r"""
const js = require('fs').readFileSync(process.argv[1], 'utf8');
const document = { body: { classList: { contains: () => true } } };
const state = { sighting: null };
const tile = { matches: () => true };
Math.random = () => 0;
eval(js.slice(js.indexOf('const SIGHTINGS'), js.indexOf('const SCENES')) + `
  function playSighting(kind) { console.log(kind); }
  rollForSighting(tile);`);
"""
    result = subprocess.run(
        ["node", "-e", script, str(SIGHTINGS_JS)],
        check=True,
        capture_output=True,
        text=True,
    )
    assert result.stdout.strip() == "hooh"


def test_every_sighting_has_secret_badges_with_names():
    from Ankimon.functions import badges_functions as badges

    kinds = re.findall(r"kind: \"(\w+)\"", SIGHTINGS_JS.read_text(encoding="utf-8"))
    assert set(kinds) == set(badges.SIGHTING_BADGES)
    scenes = SIGHTINGS_JS.read_text(encoding="utf-8").split("const SCENES = {")[1]
    assert set(kinds) == set(
        re.findall(r"^  (\w+): {$", scenes.split("\n};")[0], re.MULTILINE)
    )
    names = json.loads((ADDON / "addon_files/badges.json").read_text(encoding="utf-8"))
    for earned in badges.SIGHTING_BADGES.values():
        assert set(earned) <= badges.SECRET_BADGES
        assert not {names[str(badge)] for badge in earned} & {"changed", "Add"}
    # Each sighting has a badge that no other one gives.
    given = [badge for earned in badges.SIGHTING_BADGES.values() for badge in earned]
    for earned in badges.SIGHTING_BADGES.values():
        assert any(given.count(badge) == 1 for badge in earned)


def test_a_secret_badge_is_new_only_once(monkeypatch):
    from types import SimpleNamespace

    from Ankimon.functions import badges_functions as badges

    saved = []
    db = SimpleNamespace(
        get_all_badges=lambda: [], save_badge=lambda key, _: saved.append(key)
    )
    monkeypatch.setattr(badges, "services", SimpleNamespace(db=db, achievements={}))
    assert badges.earn_badge(badges.DITTO_BADGE) is True
    assert badges.earn_badge(badges.DITTO_BADGE) is False
    assert saved == [str(badges.DITTO_BADGE)]
