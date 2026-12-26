"""Regression tests for accented English Poké item names (#1441)."""

from pathlib import Path
import shutil
import subprocess
from types import SimpleNamespace

import pytest


REPO_ROOT = Path(__file__).resolve().parent.parent
SHOP_JS = REPO_ROOT / "src" / "Ankimon" / "ankimon_items_web" / "shop.js"


def _set_lang(monkeypatch, lang_id):
    from Ankimon.localized_text import _load
    from Ankimon.services import services

    _load.cache_clear()
    monkeypatch.setattr(
        services,
        "settings",
        SimpleNamespace(get=lambda key, *a, **kw: lang_id if key == "misc.language" else None),
    )


@pytest.mark.parametrize(
    ("key", "fallback", "expected"),
    [
        ("poke-ball", "", "Poké Ball"),
        ("poke-ball", "Poke Ball", "Poké Ball"),
        ("Poke Ball", "Poke Ball", "Poké Ball"),
        ("poke-doll", "", "Poké Doll"),
        ("poke-doll", "Poke Doll", "Poké Doll"),
        ("poke-toy", "", "Poké Toy"),
        ("poke-toy", "Poke Toy", "Poké Toy"),
    ],
)
def test_english_item_names_keep_acute_accent(monkeypatch, key, fallback, expected):
    from Ankimon.localized_text import item_name

    _set_lang(monkeypatch, 9)  # English
    assert item_name(key, fallback) == expected


@pytest.mark.parametrize(
    ("lang_id", "key", "expected"),
    [
        (1, "poke-ball", "モンスターボール"),  # Japanese
        (5, "poke-doll", "Poké Poupée"),  # French
        (6, "poke-toy", "Pokéwedel"),  # German
    ],
)
def test_non_english_item_names_use_localized_table(monkeypatch, lang_id, key, expected):
    from Ankimon.localized_text import item_name

    _set_lang(monkeypatch, lang_id)
    assert item_name(key, "Poke Ball") == expected


def test_other_english_items_preserve_fallback(monkeypatch):
    from Ankimon.localized_text import item_name

    _set_lang(monkeypatch, 9)
    assert item_name("great-ball", "Great Ball") == "Great Ball"
    assert item_name("potion", "") == "Potion"


def test_wishlist_display_name_uses_accented_english(monkeypatch):
    from Ankimon.functions import item_wishlist

    _set_lang(monkeypatch, 9)
    assert item_wishlist.display_name("poke-ball") == "Poké Ball"
    assert item_wishlist.display_name("poke-doll") == "Poké Doll"
    assert item_wishlist.display_name("poke-toy") == "Poké Toy"


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is unavailable")
def test_shop_js_search_folds_diacritics():
    script = r"""
const fs = require('fs');
const assert = require('assert');
const js = fs.readFileSync(process.argv[1], 'utf8');
const start = js.indexOf('// ---------- Filters ----------');
const end = js.indexOf('function openList(');
assert.ok(start !== -1 && end !== -1, 'Could not locate filter functions in shop.js');
const source = js.slice(start, end);
const CATEGORIES = [
  {id: 'all', types: null},
  {id: 'pokeball', types: ['pokeball']},
  {id: 'escape', types: ['escape']},
];
const state = {search: ''};
const holders = () => [];
eval(source);

const items = [
  {name: 'poke-ball', ui_name: 'Poké Ball', category: 'pokeball', in_shop: true, owned_quantity: 1},
  {name: 'poke-doll', ui_name: 'Poké Doll', category: 'escape', in_shop: true, owned_quantity: 1},
  {name: 'poke-toy', ui_name: 'Poké Toy', category: 'escape', in_shop: true, owned_quantity: 1},
  {name: 'great-ball', ui_name: 'Great Ball', category: 'pokeball', in_shop: true, owned_quantity: 1},
];

for (const [query, expectedNames] of [
  ['poke', ['poke-ball', 'poke-doll', 'poke-toy', 'great-ball']],
  ['poke ball', ['poke-ball']],
  ['poké ball', ['poke-ball']],
  ['Poké Ball', ['poke-ball']],
  ['poke-ball', ['poke-ball']],
  ['poke doll', ['poke-doll']],
  ['poké doll', ['poke-doll']],
  ['poke toy', ['poke-toy']],
  ['poké toy', ['poke-toy']],
  ['great ball', ['great-ball']],
]) {
  state.search = query;
  const matched = items.filter((item) => matches(item, 'in_shop', 'all')).map((i) => i.name);
  assert.deepStrictEqual(matched, expectedNames, `query=${JSON.stringify(query)}`);
}
"""
    subprocess.run(["node", "-e", script, str(SHOP_JS)], check=True)


def test_shop_js_picker_tile_prefers_localized_held_item_name():
    source = SHOP_JS.read_text(encoding="utf-8")
    assert "if (choice.h) addFact(note, 'Holds', choice.hn || titleCase(choice.h));" in source
