"""Tier-2 WebEngine probe: play through the Pokémon PC in the real web shell (#1359).

Opens a seeded save in the real shell and works the page like a player: mouse, wheel
and key events go to Chromium, and JavaScript only reads the page. After each action
it compares what is on the page with what is in the database.

Each part starts on a freshly loaded page. One that fails doesn't stop the others, and
all failures are listed at the end.

Run (Tier-2 environment; xvfb-run on Linux):
    python -m harness.checks.probe_real_pc [part ...]
Optional ANKIMON_PROOF_SCREENSHOTS saves pictures in that directory, and
ANKIMON_SPRITE_CACHE uses downloaded sprites.
"""

from __future__ import annotations

import json
import os
import pathlib
import sys
import tempfile
import time
import traceback
from datetime import datetime, timedelta
from unittest.mock import patch

# WebEngine must be configured and imported before QApplication is constructed.
os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")
os.environ.setdefault(
    "QTWEBENGINE_CHROMIUM_FLAGS",
    "--no-sandbox --disable-gpu --disable-dev-shm-usage",
)

from PyQt6.QtCore import QCoreApplication, QEvent, QPoint, QPointF, Qt
from PyQt6.QtGui import QMouseEvent, QWheelEvent
from PyQt6.QtTest import QTest
from PyQt6.QtWebEngineWidgets import QWebEngineView  # noqa: F401
from PyQt6.QtWidgets import QApplication

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from harness.bootstrap import quiet
from harness.checks.probe_real_webengine import _run_javascript, _wait_until
from harness.fixtures import build_pokemon
from harness.real_env import start_real_session

Key = Qt.Key
LEFT, RIGHT = Qt.MouseButton.LeftButton, Qt.MouseButton.RightButton
NO_BUTTON = Qt.MouseButton.NoButton
NO_KEY, SHIFT = Qt.KeyboardModifier.NoModifier, Qt.KeyboardModifier.ShiftModifier

PICTURES = os.environ.get("ANKIMON_PROOF_SCREENSHOTS")
SIZES = ((1180, 720), (840, 590), (420, 640))
SIX = ("hp", "atk", "def", "spa", "spd", "spe")
HTML_NAME = "<img src=x onerror=hacked=1>"
# At night an Eevee can become an Umbreon, and a Riolu has to wait for the day.
NIGHT, DAY = datetime(2026, 12, 24, 21, 22), datetime(2026, 12, 24, 9, 5)

# The Pokémon that the parts look at, by their id. Everything else in the PC is filler.
STARS = {
    "active": {"species": "pikachu", "level": 33, "friendship": 40,
               "moves": ["quickattack", "thunderbolt", "irontail", "nuzzle"]},
    "ember": {"species": "charizard", "nickname": "Ember", "level": 38, "nature": "adamant",
              "ability": "Blaze", "shiny": True, "is_favorite": True, "held_item": "leftovers",
              "friendship": 140, "pokemon_defeated": 212, "xp": 500,
              "moves": ["flamethrower", "airslash", "slash", "dragonbreath"],
              "ivs": {"hp": 31, "atk": 12, "def": 7, "spa": 20, "spd": 3, "spe": 25},
              "evs": {"atk": 252, "spe": 85}},
    "eevee": {"species": "eevee", "level": 26, "gender": "F", "friendship": 230,
              "moves": ["tackle", "growl", "swift", "bite"]},
    "riolu": {"species": "riolu", "level": 9, "friendship": 160},
    "golbat": {"species": "golbat", "level": 36, "friendship": 160},
    "snorlax": {"species": "snorlax", "nickname": "Sir Naps-a-Lot", "level": 39,
                "held_item": "leftovers", "moves": ["tackle", "lick", "yawn", "rest"]},
    "lapras": {"species": "lapras", "level": 32, "moves": ["sing", "watergun", "mist"],
               "gift_id": "seeded", "gift_from": "Oura"},
    "crab": {"species": "crabominable", "level": 44},
    # The longest numbers: Lv 100 and a CP over 10,000
    "mewtwo": {"species": "mewtwo", "level": 100},
    "mew": {"species": "mew", "level": 50, "is_favorite": True},
    "raichu": {"species": "raichualola", "level": 30, "shiny": True},
    "mega": {"species": "charizardmegax", "level": 60, "tier": "Mega"},
    "bulba": {"species": "bulbasaur", "level": 12, "moves": ["tackle"]},
    "tangela": {"species": "tangela", "level": 28, "held_item": "everstone",
                "everstone": True, "moves": ["absorb", "bind", "growth", "vinewhip"]},
    "html": {"species": "magikarp", "nickname": HTML_NAME, "level": 20},
}
FILLER = (*range(10, 25), *range(152, 165), *range(252, 270), *range(387, 399))
BAG = {"leftovers": 1, "everstone": 1, "scope-lens": 2, "oran-berry": 4,
       "potion": 3, "poke-ball": 9, "water-stone": 1}
TMS = ("swordsdance", "earthquake", "thunderbolt")


def seed(db):
    """Fill the save. It is the same on every run, apart from when they were caught."""
    now = datetime.now()
    specs = [(key, dict(spec)) for key, spec in STARS.items()]
    specs += [(f"filler-{species}", {"id": species, "level": 5 + n % 40})
              for n, species in enumerate(FILLER)]
    # For the evolution tree: one that only waits for the region, a long name, two with
    # three evolutions, and one that needs an item. Last, so that the others stay as they were.
    specs += [("stantler", {"species": "stantler", "level": 31, "evo_condition": 20}),
              ("darumaka", {"species": "darumakagalar", "level": 20}),
              ("tyrogue", {"species": "tyrogue", "level": 20}), ("applin", {"species": "applin", "level": 12}),
              ("feebas", {"species": "feebas", "level": 52})]
    for n, (key, spec) in enumerate(specs):
        # The fixture doesn't know these.
        extra = {name: spec.pop(name) for name in ("is_favorite", "pokemon_defeated", "everstone", "evo_condition",
                                                   "gift_id", "gift_from") if name in spec}
        caught = now - timedelta(hours=5 * n + 3, minutes=10)
        record = build_pokemon({
            "gender": "M",
            "ivs": {stat: (7 * n + 5 * i) % 32 for i, stat in enumerate(SIX)},
            "evs": {stat: n * (i + 1) % 60 for i, stat in enumerate(SIX)},
            "friendship": n % 7,
            **spec,
            "individual_id": key,
            "captured_date": caught.strftime("%Y-%m-%d %H:%M:%S"),
        }).to_dict()
        db.save_pokemon({**record, **extra})
    db.set_main_pokemon("active")
    for item, count in BAG.items():
        db.add_item(item, count)
    for move in TMS:
        db.add_item(move, 1, {"type": "TM"})


# ---------------- What the PC should show, worked out without its own code ----------------
def cp(record):
    from Ankimon.business import calculate_cp_from_dict

    return calculate_cp_from_dict(record)


def stat(key):
    from Ankimon.pyobj.pokemon_obj import PokemonObject

    return lambda p: PokemonObject.calc_stat(
        key, p["base_stats"][key], p["level"], p["iv"][key], p["ev"][key], p["nature"],
        pokemon_id=p["id"], pokemon_name=p["name"],
    )


def number(record):
    """The Pokédex number. A form has the one of its species."""
    return {10034: 6, 10100: 26, 10176: 554}.get(record["id"], record["id"])


def generation(record):
    ends = (151, 251, 386, 493, 649, 721, 809)
    return 1 + sum(number(record) > end for end in ends)


class Player:
    """The eyes and hands of a player in front of the Pokémon PC."""

    def __init__(self, session, window):
        self.window, self.view = window, window.webview_pc
        self.services, self.db = session.services, session.services.db
        self.now = NIGHT

    # ---------------- Eyes ----------------
    def js(self, script):
        return _run_javascript(self.view.page(), f"(() => {{ {script} }})()")

    def read(self, expression):
        return self.js(f"return {expression}")

    def all(self, selector, attribute=None):
        """The words, or an attribute, of each element that is on screen."""
        return self.read(
            f"[...document.querySelectorAll({json.dumps(selector)})]"
            ".filter(e => e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden')"
            f".map(e => {f'e.getAttribute({json.dumps(attribute)})' if attribute else SPOKEN})"
        )

    def text(self, selector):
        found = self.all(selector)
        return found[0] if found else None

    def visible(self, selector):
        return bool(self.all(selector))

    def until(self, look, expected, what="expected"):
        """Wait until something is as expected, or say what it is instead."""
        found = []

        def as_expected():
            found[:] = [look()]
            return found[0] == expected

        assert _wait_until(as_expected, 3), f"{what}: {expected!r}, found {found[0]!r}"

    def says(self, selector, expected):
        self.until(lambda: self.text(selector), expected, selector)

    def shows(self, selector, visible=True):
        self.until(lambda: self.visible(selector), visible, f"{selector} visible")

    def settle(self):
        """Wait two animation frames so resize/matchMedia handlers finish."""
        self.js("window.frames_passed = 0; requestAnimationFrame(() => requestAnimationFrame(() => { frames_passed = 2; }));")
        self.until(lambda: self.read("window.frames_passed"), 2, "frames")

    def gone(self, pop_up="dialog[open]"):
        """Wait until a pop-up is closed. The page hears of it one frame later."""
        self.shows(pop_up, False)
        self.settle()

    def problems(self):
        """What doesn't fit. The box can still get its Pokémon, so it has a second for that."""
        _wait_until(lambda: not self.js(PROBLEMS), 1)
        return self.js(PROBLEMS)

    def tiles(self):
        return self.read(
            "[...document.querySelectorAll('.mon:not(.vacant)')].map(tile => ({"
            " id: tile.dataset.id, name: tile.querySelector('.name').lastChild.textContent.trim(),"
            " numbers: [...tile.querySelectorAll('.numbers > span')]"
            "   .filter(e => e.getClientRects().length).map(e => e.textContent.trim()),"
            " marks: [...tile.querySelectorAll('.marks > [role=\"img\"]')].map(e => e.ariaLabel),"
            # On a card, and said to be one. None if only one of the two is right.
            " ...Object.fromEntries([['favorite', 'Favorite'], ['friend', 'Best friend'], ['gift', 'Gift']].map(([name, words]) => {"
            "   const said = [...tile.querySelectorAll('.sr-only')].some(e => e.textContent.includes(words));"
            "   return [name, tile.matches('.' + name) === said ? said : null]; }))}))"
        )

    def tile(self, key):
        return next((tile for tile in self.tiles() if tile["id"] == key), None)

    def ids(self):
        return [tile["id"] for tile in self.tiles()]

    def room(self):
        """How many Pokémon a box holds in this window."""
        return self.read("document.querySelectorAll('.mon').length")

    def box(self, expected):
        self.until(self.ids, list(expected), "Pokémon in the box")

    def in_sight(self, *keys):
        """Whether these tiles can be seen as the page is, between whole columns."""
        return self.read(f"""(() => {{
            const list = document.querySelector('.content-scroll'), place = list.getBoundingClientRect();
            const [first, second] = [...document.querySelectorAll('.mon')].map(tile => tile.getBoundingClientRect().left);
            const columns = list.scrollLeft / (second - first);
            return Math.abs(columns - Math.round(columns)) < 0.03 && {json.dumps(keys)}.every(key => {{
                const tile = document.querySelector(`.mon[data-id="${{key}}"]`)?.getBoundingClientRect();
                return tile && tile.left >= place.left - 1 && tile.right <= place.right + 1;
            }});
        }})()""")

    def chosen(self):
        return self.read("document.querySelector('.mon[aria-current=\"true\"]')?.dataset.id ?? null")

    def focus(self):
        """What has the keyboard: a Pokémon, the id or key of a control, or its words."""
        return self.read(
            "(e => e === document.body ? null : e.dataset.id || e.id || e.dataset.key"
            " || e.dataset.item || e.firstChild.textContent.trim())(document.activeElement)"
        )

    def focused(self, expected):
        self.until(self.focus, expected, "focus")

    def moves(self):
        """The moves in the panel, and whether each is locked."""
        return self.read(
            "[...document.querySelectorAll('.move:not(.free)')].map(row => ["
            " row.querySelector('.px-name').textContent, row.querySelector('.lock')?.ariaPressed === 'true'])"
        )

    # ---------------- Hands ----------------
    @property
    def hands(self):
        return self.view.focusProxy()

    def spot(self, selector, containing=""):
        """The middle of an element, which the mouse has to be able to reach.

        What the last click opens can come a moment later.
        """
        found = []
        look = (
            f"const element = [...document.querySelectorAll({json.dumps(selector)})]"
            f".find(e => e.getClientRects().length && e.textContent.includes({json.dumps(containing)}));"
            "if (!element) return null;"
            "element.scrollIntoView({block: 'nearest'});"
            "const box = element.getBoundingClientRect();"
            "const [x, y] = [box.x + box.width / 2, box.y + box.height / 2].map(Math.round);"
            "const top = document.elementFromPoint(x, y);"
            "return [x, y, element.contains(top) || Boolean(top?.contains(element)),"
            " top?.outerHTML.slice(0, 120)];"
        )

        def there():
            found[:] = self.js(look) or []
            return bool(found)

        assert _wait_until(there, 3), f"not on the page: {selector} {containing}"
        x, y, reachable, cover = found
        assert reachable, f"{selector} {containing} is under {cover}"
        return QPoint(x, y)

    def click(self, selector, containing="", button=LEFT):
        QTest.mouseClick(self.hands, button, NO_KEY, self.spot(selector, containing))
        QTest.qWait(30)

    def mouse(self, kind, spot, button=LEFT, held=LEFT):
        """An event that QTest can't make, or only sends to the window on top."""
        where = QPointF(spot), QPointF(self.hands.mapToGlobal(spot))
        QCoreApplication.sendEvent(self.hands, QMouseEvent(kind, *where, button, held, NO_KEY))

    def double_click(self, selector, between):
        """A slow double click. ``between`` waits for what the first half does."""
        spot, kinds = self.spot(selector), QEvent.Type
        self.mouse(kinds.MouseButtonPress, spot)
        self.mouse(kinds.MouseButtonRelease, spot, held=NO_BUTTON)
        between()
        self.mouse(kinds.MouseButtonDblClick, spot)
        self.mouse(kinds.MouseButtonRelease, spot, held=NO_BUTTON)
        QTest.qWait(80)

    def move(self, spot):
        self.mouse(QEvent.Type.MouseMove, spot, NO_BUTTON, NO_BUTTON)
        QTest.qWait(40)

    def point(self, selector):
        self.move(self.spot(selector))

    def press(self, *keys, modifier=NO_KEY):
        for key in keys:
            QTest.keyClick(self.hands, key, modifier)
            QTest.qWait(25)

    def type(self, text):
        QTest.keyClicks(self.hands, text)
        QTest.qWait(25)

    def wheel(self, turns, sideways=0):
        """Turn the mouse wheel over the box. Up is positive, as in Qt."""
        spot = self.spot("#box")
        QCoreApplication.sendEvent(self.hands, QWheelEvent(
            QPointF(spot), QPointF(self.hands.mapToGlobal(spot)), QPoint(), QPoint(sideways, round(120 * turns)),
            NO_BUTTON, NO_KEY, Qt.ScrollPhase.NoScrollPhase, False,
        ))

    def pick(self, dropdown, name):
        """Choose from a dropdown, in the menu that the page draws for it."""
        self.click(dropdown)
        self.click(".px-menu [role=option]", name)
        self.shows(".px-menu", False)

    def search(self, words):
        self.gone()
        self.click("#clear-search" if self.visible("#clear-search") else "#search")
        self.focused("search")
        self.type(words)

    def open(self, key, tab=None):
        """Find a Pokémon by its name, and choose it."""
        self.search(self.name(key))
        self.until(lambda: key in self.ids() and len(self.ids()) < 4, True, f"{key} found")
        self.click(f'.mon[data-id="{key}"]')
        self.says("#pc-name", self.name(key))
        if tab:
            self.click("#panel-tabs .px-tab", tab)

    # ---------------- The game ----------------
    def saved(self, key):
        return self.db.get_pokemon(key)

    def save(self, key, **fields):
        """Change a saved Pokémon behind the back of the page."""
        self.db.save_pokemon({**self.saved(key), **fields})

    def owned(self, item):
        return (self.db.get_item(item) or {}).get("quantity", 0)

    def name(self, key):
        from Ankimon.functions.pokedex_functions import resolve_display_name

        record = self.saved(key)
        return resolve_display_name(record["id"], record["name"], record.get("nickname") or "", 9)

    def order(self, value=cp, descending=True):
        """The ids of the whole save by ``value``. Equal ones are listed newest first."""
        newest = sorted(self.db.get_all_pokemon(), key=lambda p: p["captured_date"], reverse=True)
        return [p["individual_id"] for p in sorted(newest, key=value, reverse=descending)]

    def activate(self, key):
        """Make a Pokémon active outside the PC."""
        from Ankimon.pyobj.collection_dialog import MainPokemon

        s = self.services
        with quiet():
            done = MainPokemon(self.saved(key), s.main_pokemon, s.logger, s.translator, s.reviewer, s.test_window)
        assert done["ok"] and self.db.get_main_pokemon()["individual_id"] == key, done

    # ---------------- The page ----------------
    def load(self):
        """Start again: a fresh page, sorted by CP and without filters."""
        self.window.ready_screens.discard("pc")
        self.view.reload()
        assert _wait_until(lambda: "pc" in self.window.ready_screens), "the PC did not load"
        self.until(lambda: self.visible(".mon") or self.visible("#empty"), True, "the first box")
        self.hands.setFocus()

    def picture(self, name):
        if PICTURES:
            pathlib.Path(PICTURES).mkdir(parents=True, exist_ok=True)
            QTest.qWait(250)
            assert self.window.grab().save(str(pathlib.Path(PICTURES) / f"{name}.png"))


# The words of an element ``e`` on screen, without those for screen readers
SPOKEN = (
    "(copy => { copy.querySelectorAll('.sr-only').forEach(part => part.remove());"
    " return copy.textContent.trim(); })(e.cloneNode(true))"
)


# ---------------- Parts: the boxes ----------------
def boxes(pc):
    """Thirty in a box, and paging with the arrows, the wheel and the keys."""
    order = pc.order()
    pc.window.resize(*SIZES[1])  # Six by five there
    pc.until(pc.room, 30, "tiles")
    pages = [order[i : i + 30] for i in range(0, len(order), 30)]
    assert len(pages) == 3 and len(pages[2]) < 25, "the seed needs a last box with room"

    def at(page):
        pc.box(pages[page])
        assert (pc.text("#box-number"), pc.text("#box-count")) == (str(page + 1), "of 3")

    at(0)
    assert pc.text("#count") == f"{len(order)} Pokémon"
    for arrow, page in (("next", 1), ("next", 2), ("next", 0), ("previous", 2), ("previous", 1)):
        pc.click(f"#{arrow}-box")
        at(page)
    for turns, page in ((-1, 2), (-1, 0), (1, 2), (1, 1)):
        pc.wheel(turns)
        at(page)
        QTest.qWait(200)  # A pause, as between two turns
    at(1)

    # The keyboard cursor keeps its place, and stays in the box when that is empty.
    pc.press(Key.Key_Down, Key.Key_Right, Key.Key_Down)
    pc.focused(pages[1][7])
    pc.press(Key.Key_PageDown)
    at(2)
    pc.focused(pages[2][7])
    pc.press(Key.Key_PageUp)
    at(1)
    pc.focused(pages[1][7])
    pc.press(Key.Key_Down, Key.Key_Down, Key.Key_Down)
    pc.focused(pages[1][25])
    pc.press(Key.Key_PageDown)
    at(2)
    pc.until(lambda: pc.focus() in pages[2], True, "the cursor is in the box")
    pc.press(Key.Key_PageDown)
    at(0)
    assert not pc.visible("#panel"), "paging chose a Pokémon"


def another_size(pc):
    """A box with more or less room still has most of the Pokémon that were in it."""

    def resize(size, tiles):
        pc.window.resize(*size)
        pc.until(pc.room, tiles, "tiles")
        pc.until(lambda: pc.order()[(int(pc.text("#box-number")) - 1) * tiles], pc.ids()[0], "first of the box")
        return pc.ids()

    usual, large, small = (SIZES[0], 45), ((1241, 800), 50), (SIZES[1], 30)
    first = pc.ids()
    for other in (large, small, usual):  # The first box stays the first.
        assert resize(*other)[0] == first[0]
    pc.click("#next-box")
    pc.says("#box-number", "2")
    seen = pc.ids()
    assert 20 < len(seen) < 45, "the seed needs a second box with room"
    for other in (large, small):
        kept = set(seen) & set(resize(*other))
        assert len(kept) >= len(seen) / 2, f"{len(kept)} of {len(seen)} in a box of {other[1]}"
    assert resize(*usual) == seen


def pictures_stay(pc):
    """An animation goes on when the page paints the same Pokémon again."""
    pc.click('.mon[data-id="ember"]')
    pc.says("#pc-name", "Ember")
    pc.js("""window.replaced = [];
        const watch = new MutationObserver(all => replaced.push(...all.map(change => change.oldValue)));
        for (const image of document.querySelectorAll('#pc-sprite, .mon img')) watch.observe(image, {attributeFilter: ['src'], attributeOldValue: true});""")
    for tab in ("Stats", "About", "Moves"):
        pc.click("#panel-tabs .px-tab", tab)
        pc.says('#panel-tabs [aria-current="true"]', tab)
    pc.window.resize(1241, 800)
    pc.until(pc.room, 50, "tiles")
    assert not pc.read("replaced"), pc.read("replaced")
    pc.click('.mon[data-id="snorlax"]')
    pc.says("#pc-name", pc.name("snorlax"))
    sprite = pc.window.pc_bridge.getDetails("snorlax")["sprite"]
    assert pc.read("document.querySelector('#pc-sprite').getAttribute('src')") == sprite


def animations(pc):
    """The switch in the sidebar stops all that moves here, also after a restart."""
    settings, key = pc.services.settings, "gui.pc_disable_animations"
    sky = "document.querySelector('#sky canvas').toDataURL()"
    moving = "document.getAnimations().length"
    sparks = "[...document.querySelectorAll('.px-spark')].filter(e => e.getClientRects().length).length"

    def gifs():
        images = ".mon:not(.vacant) img, #pc-sprite, .evo-tile img"
        return pc.read(f"[...document.querySelectorAll({json.dumps(images)})].filter(e => /gif$/.test(e.src)).length")

    def sky_moves():
        before = pc.read(sky)
        return _wait_until(lambda: pc.read(sky) != before, 2.3)

    def switch(on):
        pc.until(lambda: pc.read("document.querySelector('#still').ariaPressed"), str(on).lower(), "switch")
        pc.until(lambda: settings.get(key), on, "setting")

    def stands_still():
        switch(True)
        pc.until(gifs, 0, "animated sprites")
        assert pc.read(moving) == 0 and pc.read(sparks) == 0 and not sky_moves()

    settings.set("gui.gif_in_collection", True)
    try:
        pc.load()
        switch(False)
        pc.open("golbat", "Evolution")
        pc.click("#clear-search")
        pc.until(lambda: len(pc.ids()), pc.room(), "Pokémon in the box")
        animated, box = gifs(), pc.ids()
        # Without downloaded sprites there are no animated ones.
        assert animated > 20 or not os.environ.get("ANKIMON_SPRITE_CACHE"), animated
        assert pc.read("matchMedia('(prefers-reduced-motion: reduce)').matches") or (
            pc.read(moving) > 2 and pc.read(sparks) and sky_moves())

        pc.click("#still")
        stands_still()
        assert pc.ids() == box and pc.chosen() == "golbat" and pc.text("#pc-name") == "Golbat"
        assert settings.get("gui.gif_in_collection") is True, "other windows lost their animations"
        pc.picture("still")
        # It is not a filter.
        pc.click('[data-filter="holding"]')
        pc.shows("#clear-filters")
        pc.click("#clear-filters")
        pc.box(box)
        switch(True)

        # Anki starts again.
        settings.config.clear()
        settings.load_config()
        pc.load()
        stands_still()
        pc.open("golbat", "Evolution")
        pc.click("#clear-search")
        pc.box(box)
        assert (gifs(), pc.read(sparks)) == (0, 0)

        # With the keyboard, below the filters
        pc.js("document.querySelector('[data-filter=\"holding\"]').focus()")
        pc.press(Key.Key_Down)
        pc.focused("still")
        pc.press(Key.Key_Space)
        switch(False)
        pc.until(gifs, animated, "animated sprites")
        # Two quick clicks end where they started.
        pc.click("#still")
        pc.click("#still")
        QTest.qWait(200)
        switch(False)
        pc.until(gifs, animated, "animated sprites")
    finally:
        settings.set(key, False)
        settings.set("gui.gif_in_collection", False)


def sorting(pc):
    """Every order in both directions, with the number that decides it on the tiles."""
    def letters(record):
        return "".join(filter(str.isalnum, pc.name(record["individual_id"]).casefold()))

    sorts = {  # The words before the number, or None if the tile has the level instead
        "IV total": ("IVs ", lambda p: sum(p["iv"].values())),
        "EV total": ("EVs ", lambda p: sum(p["ev"].values())),
        "HP": ("HP ", stat("hp")),
        "Attack": ("Atk ", stat("atk")),
        "Defense": ("Def ", stat("def")),
        "Sp. Atk": ("SpA ", stat("spa")),
        "Sp. Def": ("SpD ", stat("spd")),
        "Speed": ("Spe ", stat("spe")),
        "Friendship": ("", lambda p: p["friendship"]),
        "Level": (None, lambda p: p["level"]),
        "Name": (None, letters),
        "Number": (None, lambda p: (number(p), p["id"])),
        "Date caught": (None, lambda p: p["captured_date"]),
        "CP": ("CP ", cp),
    }
    words = {"Name": ("Z to A", "A to Z"), "Date caught": ("Newest first", "Oldest first")}
    records = {key: pc.saved(key) for key in pc.order()}
    pc.click("#next-box")
    pc.says("#box-number", "2")
    for name, (short, value) in sorts.items():
        pc.pick("#sort", name)
        usual = name != "Name"  # Names start at A, and everything else at the top.
        for descending in (usual, not usual):
            pc.box(pc.order(value, descending)[: pc.room()])
            assert pc.text("#box-number") == "1", f"{name} does not start at the first box"
            both = words.get(name, ("Highest first", "Lowest first"))
            assert pc.text("#order .choice") == both[not descending]
            for tile in pc.tiles():
                record = records[tile["id"]]
                expected = f"Lv {record['level']}" if short is None else f"{short}{value(record):,}"
                assert tile["numbers"] == [expected], (name, tile, expected)
            pc.click("#order")
    # The keys work both controls too.
    pc.press(Key.Key_Left)
    pc.box(pc.order(descending=False)[: pc.room()])
    pc.press(Key.Key_Up)
    pc.focused("sort")
    pc.press(Key.Key_Return, Key.Key_Down, Key.Key_Return)
    pc.box(pc.order(lambda p: p["level"])[: pc.room()])


HEIGHTS = "[...document.querySelectorAll('.mon img')].map(e => e.offsetHeight)"


def filters(pc):
    """Each filter alone, several together, and the search."""
    records = {key: pc.saved(key) for key in pc.order()}

    def lists(rule, *some):
        """The box and the count have everyone who fits, and nobody else."""
        found = [key for key, record in records.items() if rule(record)]
        assert found and set(some) <= set(found), (some, found)
        pc.box(found[: pc.room()])
        pc.says("#count", f"{len(found)} of {len(records)} Pokémon")
        assert pc.text("#box-number") == "1"

    def lists_everyone():
        pc.box(list(records)[: pc.room()])
        pc.says("#count", f"{len(records)} Pokémon")
        assert not pc.visible("#clear-filters") and not pc.visible("#clear-search")
        chosen = "[...document.querySelectorAll('#type, #gen, #tier')].map(e => e.selectedIndex)"
        assert pc.read(chosen) == [0, 0, 0]
        assert pc.all("[data-filter]", "aria-pressed") == ["false"] * 4

    pc.click("#previous-box")  # A filter starts at the first box.
    pc.says("#box-number", str(-(-len(records) // pc.room())))
    for dropdown, name, rule, some in (
        ("type", "Fire", lambda p: "Fire" in p["type"], ("ember", "mega")),
        ("gen", "Generation 1", lambda p: generation(p) == 1, ("mega", "raichu")),
        ("gen", "Generation 7", lambda p: generation(p) == 7, ("crab",)),
        ("tier", "Legendary", lambda p: p["individual_id"] == "mewtwo", ()),
        ("tier", "Mythical", lambda p: p["individual_id"] == "mew", ()),
        ("tier", "Mega", lambda p: p["individual_id"] == "mega", ()),
    ):
        pc.pick(f"#{dropdown}", name)
        lists(rule, *some)
        pc.click("#clear-filters")
        lists_everyone()
    for switch, rule, some in (
        ("favorite", lambda p: p.get("is_favorite"), ("ember", "mew")),
        ("gift", lambda p: p.get("gift_id"), ("lapras",)),
        ("shiny", lambda p: p["shiny"], ("ember", "raichu")),
        ("holding", lambda p: p.get("held_item"), ("ember", "snorlax", "tangela")),
    ):
        pc.click(f'[data-filter="{switch}"]')
        lists(rule, *some)
        assert pc.all(f'[data-filter="{switch}"]', "aria-pressed") == ["true"]
        pc.press(Key.Key_Space)
        lists_everyone()

    # Together they let through what fits all of them.
    heights = pc.read(HEIGHTS)
    pc.click('[data-filter="shiny"]')
    pc.pick("#type", "Fire")
    pc.click('[data-filter="favorite"]')
    pc.pick("#gen", "Generation 1")
    lists(lambda p: p["individual_id"] == "ember")
    pc.pick("#gen", "Generation 2")
    pc.box([])
    pc.says("#empty p", "No Pokémon match.")
    assert not pc.visible("#next-box") and pc.text("#count") == f"0 of {len(records)} Pokémon"
    pc.click("#empty button", "Clear filters")
    lists_everyone()
    assert not pc.visible("#empty")
    pc.until(lambda: pc.read(HEIGHTS), heights, "sprites as large as before")

    # The search knows the nickname, the species behind it, and the number.
    pc.press(Key.Key_Down)
    for words, found in (
        ("ember", ("ember",)), ("CHARIZARD", ("mega", "ember")), ("naps", ("snorlax",)),
        ("snorlax", ("snorlax",)), ("#006", ("mega", "ember")), ("143", ("snorlax",)),
    ):
        pc.press(Key.Key_Slash)
        pc.focused("search")
        pc.type(words)
        lists(lambda p, found=found: p["individual_id"] in found)
        pc.press(Key.Key_Escape)
        lists_everyone()
        pc.focused("search")
        pc.press(Key.Key_Down)  # Out of the field, where / is a letter
    pc.search("zzz")
    pc.box([])
    pc.says("#empty p", "No Pokémon match.")
    # Whoever has a gift isn't told where to get one.
    pc.click('[data-filter="gift"]')
    pc.box([])
    pc.says("#empty p", "No Pokémon match.")
    assert not pc.visible("#join-discord") and not pc.visible("#empty img")
    pc.click('[data-filter="gift"]')
    pc.click("#clear-search")
    lists_everyone()
    pc.focused("search")


def no_gifts(pc):
    """The Gifts filter without a gift tells where they come from, and opens the Discord."""
    from Ankimon.ankimon_pc_web import pc_bridge

    pc.press(Key.Key_Escape)  # The menu
    pc.click('[data-filter="gift"]')
    pc.says("#empty p", "No gifts yet, we give them away on Discord for bug reports and events.")
    pc.shows("#join-discord")
    chansey = "../user_files/sprites/front_default/113.png"
    assert pc.read("document.querySelector('#empty img').getAttribute('src')") == chansey
    if (pc.window.addon_dir / "ankimon_pc_web" / chansey).exists():
        pc.shows("#empty img")
    pc.picture("no-gifts")
    with patch.object(pc_bridge.QDesktopServices, "openUrl", side_effect=(True, False)) as browser:
        pc.read("document.querySelector('#empty button').focus()")
        pc.press(Key.Key_Right)
        pc.focused("join-discord")
        pc.press(Key.Key_Return)
        pc.until(lambda: browser.call_count, 1, "browser")
        assert browser.call_args.args[0].toString() == pc_bridge.GIFT_DISCORD_URL
        assert not pc.visible("#toast.visible")
        pc.press(Key.Key_Return)
        pc.says("#toast.visible", "Your browser didn't open. Go to discord.gg/p7hNh2YjUt")
    # The buttons go away, and the focus is somewhere that shows.
    pc.press(Key.Key_Left, Key.Key_Return)
    pc.says("#empty p", "Your PC is empty. Catch a Pokémon while you review.")
    assert not pc.visible("#empty button") and not pc.visible("#join-discord")
    pc.focused("sort")


def slid_by_hand(pc):
    """The details cover three columns. An arrow or a swipe shows the Pokémon there."""
    from Ankimon.singletons import notify_stats_changed

    def arrows(left=None, right=None):
        """How many Pokémon each arrow says are out of sight. Without any it is gone."""
        pc.until(
            lambda: pc.read("['left', 'right'].map(side => document.getElementById(`slide-${side}`))"
                            ".map(arrow => arrow.getClientRects().length ? arrow.dataset.tip : null)"),
            [count and f"{count} more in this box" for count in (left, right)], "arrows")

    def in_sight(*keys):
        pc.until(lambda: pc.in_sight(*keys), True, f"{keys} in sight")

    def refresh():
        """What a caught Pokémon or a won battle does while the page is open."""
        with quiet():
            notify_stats_changed()
        QTest.qWait(300)

    def choose(key):
        pc.click(f'.mon[data-id="{key}"]')
        pc.says("#pc-name", pc.name(key))

    def slide(side):
        pc.click(f"#slide-{side}")
        pc.until(lambda: pc.read("document.querySelector('#box').getAnimations().length"), 0, "glides on their way")

    order = pc.order()
    first, last = order[0], order[8]  # Of the first row
    arrows()
    choose(order[4])
    in_sight(first)
    arrows(right=15)
    pc.click("#slide-right")
    in_sight(order[3], last)
    arrows(left=15)
    assert pc.chosen() == order[4], "an arrow has chosen another Pokémon"
    pc.focused(order[4])
    refresh()
    in_sight(last)
    pc.click("#slide-left")
    in_sight(first, order[4])
    arrows(right=15)
    # A refresh in the middle of the way doesn't stop it there.
    pc.click("#slide-right")
    with quiet():
        notify_stats_changed()
    in_sight(last)
    choose(last)
    pc.click("#slide-left")
    in_sight(first)
    # The arrow keys go on from the chosen one, and never to an arrow.
    pc.press(Key.Key_Left)
    pc.until(pc.chosen, order[7], "chosen tile")
    in_sight(order[7])
    arrows(left=10, right=5)
    pc.press(Key.Key_Right)
    pc.until(pc.chosen, last, "chosen tile")
    arrows(left=15)
    slide("left")
    choose(order[23])  # Level with the tabs, and with the arrow between them
    arrows(right=15)
    pc.click("#panel-tabs .px-tab", "Moves")
    pc.press(Key.Key_Left)
    pc.focused(order[23])
    slide("right")
    choose(last)
    # An arrow key in the middle of a glide
    pc.click(".mon")
    pc.says("#pc-name", pc.name(first))
    pc.click("#slide-right")
    pc.press(Key.Key_Right)
    pc.until(pc.chosen, order[1], "chosen tile")
    QTest.qWait(300)
    in_sight(order[1])
    slide("right")
    choose(last)
    # A swipe does the same. It ends at a whole column, and a refresh leaves it there.
    pc.wheel(0, sideways=600)
    in_sight(first)
    refresh()
    in_sight(first)
    pc.wheel(0, sideways=-600)
    in_sight(last)
    pc.wheel(0, sideways=140)
    arrows(left=10, right=5)
    in_sight(order[2], order[7])  # Only true between whole columns
    # So does a finger, which turns no wheel.
    choose(order[7])
    pc.js("const list = document.querySelector('.content-scroll');"
          "list.dispatchEvent(new Event('touchmove')); list.scrollLeft = 0;")
    in_sight(first)
    refresh()
    in_sight(first)
    # The next box starts at its first column.
    pc.click("#next-box")
    pc.box(order[pc.room() :])
    in_sight(order[pc.room()])
    pc.click("#previous-box")
    pc.box(order[: pc.room()])
    pc.press(Key.Key_Escape)
    arrows()
    # It glides, unless the player has disabled animations.
    pc.js("window.glides = []; const box = document.querySelector('#box'), {animate} = box;"
          "box.animate = (...how) => { const glide = animate.apply(box, how), at = glides.push('on its way') - 1;"
          " glide.finished.then(() => { glides[at] = 'arrived'; }, () => { glides[at] = 'cut off'; }); return glide; };")
    choose(last)
    pc.until(lambda: pc.read("window.glides"), ["arrived"], "glides")
    pc.click("#slide-left")
    with quiet():
        notify_stats_changed()
    pc.until(lambda: pc.read("window.glides"), ["arrived"] * 2, "glides")
    in_sight(first)
    pc.press(Key.Key_Escape)
    pc.click("#still")
    pc.until(lambda: pc.services.settings.get("gui.pc_disable_animations"), True, "setting")
    choose(last)
    in_sight(last)
    assert len(pc.read("window.glides")) == 2, "the box glides"
    pc.press(Key.Key_Escape)
    pc.click("#still")
    pc.until(lambda: pc.services.settings.get("gui.pc_disable_animations"), False, "setting")
    # Seven Pokémon: only one is covered, and the arrow doesn't go on to the empty places.
    liked = [key for key in order if not pc.saved(key).get("is_favorite")][:5]
    for key in liked:
        pc.save(key, is_favorite=True)
    pc.window.pc_data.forget()
    pc.click('[data-filter="favorite"]')
    pc.until(lambda: len(pc.ids()), 7, "favorites")
    row = pc.ids()
    choose(row[0])
    arrows(right=1)
    pc.click("#slide-right")
    in_sight(*row[1:])
    arrows(left=1)
    for key in liked:
        pc.save(key, is_favorite=False)
    pc.window.pc_data.forget()
    pc.click("#clear-filters")
    pc.box(order[: pc.room()])
    # They cover nothing that can be read or pressed. A narrow window has none: the
    # details cover the whole box there.
    under = """['left', 'right'].map(side => document.getElementById(`slide-${side}`)).flatMap(arrow => {
        const a = arrow.getBoundingClientRect(), list = document.querySelector('.content-scroll').getBoundingClientRect();
        return [...document.querySelectorAll('.mon .name, .mon .numbers, .sidebar button, .sidebar select, #panel button, #panel p, #panel-body *, .top-bar *')]
            .filter(e => { const b = e.getBoundingClientRect(), tile = e.closest('.mon')?.getBoundingClientRect();
                return b.width && !(tile && (tile.left < list.left - 2 || tile.right > list.right + 2)) && Math.min(a.right, b.right) - Math.max(a.left, b.left) > 0.5 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 0.5; })
            .map(e => `${arrow.id} is on ${e.id || e.className} ${e.textContent.trim().slice(0, 20)}`);
    })"""
    fits = ("(style => style.getPropertyValue('--columns') * style.getPropertyValue('--rows')"
            " === document.querySelectorAll('.mon').length)(getComputedStyle(document.querySelector('#box')))")
    for size in ((1920, 1080), (1300, 720), (1000, 720), SIZES[1], (761, 480), SIZES[0]):
        pc.press(Key.Key_Escape)
        pc.window.resize(*size)
        pc.until(lambda size=size: pc.read("[innerWidth, innerHeight]"), list(size), "window size")
        pc.until(lambda: pc.read(fits), True, "the box has its new size")
        columns = pc.read("getComputedStyle(document.querySelector('#box')).gridTemplateColumns.split(' ').length")
        choose(pc.ids()[columns - 2])  # One column is covered on the right, and two on the left.
        for side in ("left", "right"):
            pc.shows(f"#slide-{side}")
        assert pc.read(under) == [], (size, pc.read(under))
        if size == SIZES[1]:  # Low enough for the menu of the screens to reach the arrow, which is under it
            pc.click("#nav-trigger")
            pc.shows("#nav-menu")
            assert pc.read("""(() => {
                const [a, b] = ['#slide-left', '#nav-menu'].map(e => document.querySelector(e).getBoundingClientRect());
                const [left, top] = [Math.max(a.left, b.left), Math.max(a.top, b.top)];
                const [right, bottom] = [Math.min(a.right, b.right), Math.min(a.bottom, b.bottom)];
                return left < right && top < bottom && Boolean(document.elementFromPoint((left + right) / 2, (top + bottom) / 2).closest('#nav-menu'));
            })()"""), "the menu is not over the arrow"
            pc.press(Key.Key_Escape)
            pc.shows("#nav-menu", False)
    pc.press(Key.Key_Escape)
    # Wider columns, but as many of them: the same ones stay in sight.
    for size in ((1700, 900), (2099, 900)):
        pc.window.resize(*size)
        pc.until(lambda size=size: pc.read("[innerWidth, innerHeight]"), list(size), "window size")
        pc.until(lambda: pc.read(fits), True, "the box has its new size")
        if size[0] == 1700:
            choose(order[0])
            pc.click("#slide-right")
        arrows(left=18)
        QTest.qWait(300)
        arrows(left=18)
    pc.press(Key.Key_Escape)
    pc.window.resize(*SIZES[2])
    pc.until(lambda: pc.read("innerWidth"), SIZES[2][0], "window size")
    pc.until(lambda: pc.read(fits), True, "the box has its new size")
    pc.click(".mon")
    pc.shows("#panel")
    arrows()


def choosing(pc):
    """The details open with a click and close again, and nothing in the box ever moves."""
    order = pc.order()
    places = """[...document.querySelectorAll('.mon, .mon > *')].map(e => {
        const [box, first] = [e, document.querySelector('.mon')].map(part => part.getBoundingClientRect());
        return [box.x - first.x, box.y - first.y, box.width, box.height].map(Math.round);
    })"""
    left = "Math.round(document.querySelector('.mon').getBoundingClientRect().x)"
    in_sight = """(() => {
        const [tile, list] = ['.mon[aria-current="true"]', '.content-scroll'].map(e => document.querySelector(e).getBoundingClientRect());
        return tile.left >= list.left - 1 && tile.right <= list.right + 1;
    })()"""

    def opened(key, moved=False):
        pc.says("#pc-name", pc.name(key))
        pc.until(pc.chosen, key, "chosen tile")
        pc.until(lambda: pc.read(in_sight), True, "the chosen tile is beside the details")
        assert pc.read(places) == before, "a tile has another size or place in the box"
        assert moved or pc.read(left) == start, "the box has moved"

    def closed(key):
        pc.shows("#panel", False)
        pc.focused(key)
        assert pc.chosen() is None and pc.read(places) == before and pc.read(left) == start

    before, start = pc.read(places), pc.read(left)
    assert not pc.visible("#panel"), "a Pokémon is open before the player chose one"
    columns = pc.read("getComputedStyle(document.querySelector('#box')).gridTemplateColumns.split(' ').length")
    assert columns == 9 and pc.room() == 45, "nine by five in the usual window"
    pc.click(f'.mon[data-id="{order[4]}"]')
    opened(order[4])
    pc.click("#close-panel")
    closed(order[4])
    pc.press(Key.Key_Right)
    closed(order[5])  # Only open details follow the arrow keys.
    pc.press(Key.Key_Return)
    opened(order[5])
    pc.press(Key.Key_Escape)
    closed(order[5])
    pc.press(Key.Key_Left, Key.Key_Space)
    opened(order[4])
    for key, slot in ((Key.Key_Right, 5), (Key.Key_Left, 4), (Key.Key_Down, 4 + columns), (Key.Key_Up, 4)):
        pc.press(key)
        opened(order[slot])
        pc.focused(order[slot])
    # The details cover the last three columns. The box slides to a tile there, and back.
    pc.press(Key.Key_Right, Key.Key_Right)
    opened(order[6], moved=True)
    pc.press(Key.Key_Escape)
    closed(order[6])
    pc.click(f'.mon[data-id="{order[8]}"]')
    opened(order[8], moved=True)
    pc.click("#close-panel")
    closed(order[8])
    pc.press(Key.Key_Return)
    opened(order[8], moved=True)
    # From the last column, Right goes on to the panel. The Pokémon stays the same.
    last = columns - 1
    pc.press(Key.Key_Right)
    assert pc.read("document.querySelector('#panel').contains(document.activeElement)"), pc.focus()
    opened(order[last], moved=True)
    # In another box there is no chosen tile, but the panel keeps its Pokémon.
    pc.press(Key.Key_PageDown)
    pc.box(order[pc.room() : 2 * pc.room()])
    assert pc.chosen() is None and pc.text("#pc-name") == pc.name(order[last])
    pc.press(Key.Key_PageUp)
    pc.box(order[: pc.room()])
    opened(order[last], moved=True)
    # In a narrow window the details would cover the box, so they close.
    pc.window.resize(*SIZES[2])
    pc.shows("#panel", False)
    pc.window.resize(*SIZES[0])
    pc.until(lambda: pc.read(places), before, "places in the box")
    assert not pc.visible("#panel")


def gold_frame(pc):
    """The gold frame of a tile waits for an arrow key or Tab, whatever else is pressed."""
    order = pc.order()
    tile = lambda key: f'.mon[data-id="{key}"]'
    gold = """[...document.querySelectorAll('.px-tile')].filter(tile => {
        const [line, cursor] = ['--line', '--cursor'].map(name => getComputedStyle(tile).getPropertyValue(name).trim());
        return line === cursor; }).map(tile => tile.dataset.id)"""

    def framed(*keys):
        pc.until(lambda: pc.read(gold), list(keys), "tiles in a gold frame")

    def looks(key):
        """How a tile and everything on it is drawn, with the mouse somewhere else."""
        pc.point(".page-title")
        return pc.js(f"""
            const tile = document.querySelector({json.dumps(tile(key))});
            const parts = [[tile], [tile, '::after'], ...['.card', '.name', '.numbers', '.marks'].map(part => [tile.querySelector(part)])];
            return parts.map(part => getComputedStyle(...part)).map(style =>
                [style.background, style.outlineStyle, style.visibility, style.color, style.getPropertyValue('--outline')]);
        """)

    def open_and_close(selector):
        pc.click(selector)
        pc.shows("#panel")
        pc.click("#close-panel")
        pc.shows("#panel", False)

    framed()
    # A plain one, a favorite, the best friend and a gift: open and closed they look as with the mouse.
    for key in ("mewtwo", "ember", "eevee", "lapras"):
        closed = looks(key)
        pc.click(tile(key))
        pc.until(pc.chosen, key, "chosen tile")
        opened = looks(key)
        for other in (Key.Key_A, Key.Key_Shift, Key.Key_Space):
            pc.press(other)
            assert looks(key) == opened, f"{key} looks different after {other}"
        framed()
        pc.press(Key.Key_Escape)
        pc.shows("#panel", False)
        pc.focused(key)
        assert looks(key) == closed, f"{key} looks different after Esc"
        framed()
    # On a card only the line turns gold. Everything else stays.
    for key in ("ember", "eevee", "lapras"):
        (_, *before), at = looks(key), pc.ids().index(key)
        # From the tile beside it, which is on the right of the first one in a row.
        columns = pc.read("Number(getComputedStyle(document.querySelector('#box')).getPropertyValue('--columns'))")
        beside, arrow = (at - 1, Key.Key_Right) if at % columns else (at + 1, Key.Key_Left)
        open_and_close(tile(pc.ids()[beside]))
        pc.press(arrow)
        framed(key)
        (_, *after) = looks(key)
        assert after == before, f"the gold frame changes the card of {key}"
        assert pc.read(f"getComputedStyle(document.querySelector({json.dumps(tile(key) + ' .card')})).visibility") == "visible"
    # An arrow key goes on from the last click. The frame stays until the next one.
    open_and_close(tile(order[1]))
    framed()
    pc.press(Key.Key_Right)
    framed(order[2])
    pc.press(Key.Key_Return)
    pc.shows("#panel")
    pc.press(Key.Key_Escape)
    pc.shows("#panel", False)
    framed(order[2])
    pc.click(tile(order[4]), button=RIGHT)
    pc.shows("#menu")
    pc.press(Key.Key_Escape)
    pc.shows("#menu", False)
    pc.focused(order[4])
    framed()
    # Page Down takes the focus along, but not the frame.
    pc.press(Key.Key_PageDown)
    pc.box(order[pc.room() : 2 * pc.room()])
    framed()
    pc.press(Key.Key_PageUp)
    pc.box(order[: pc.room()])
    pc.press(Key.Key_Tab)
    pc.press(Key.Key_Tab, modifier=SHIFT)
    framed(pc.focus())
    # Enter in the search of the items goes on to the first one, which has to be marked.
    pc.click(tile("crab"))
    pc.shows("#held-item")
    pc.click("#held-item")
    pc.focused("item-search")
    pc.type("e")
    framed()
    pc.press(Key.Key_Return)
    pc.until(lambda: pc.read("document.activeElement.matches('.item')"), True, "the first item has the focus")
    pc.until(lambda: pc.read(gold.replace("tile.dataset.id", "tile === document.activeElement")), [True], "a gold item")
    pc.press(Key.Key_Escape)
    pc.gone()
    # Every visit starts without it.
    pc.window.load_screen("items")
    pc.until(lambda: pc.read("document.hidden"), True, "the page is hidden")
    pc.window.load_screen("pc")
    pc.until(lambda: pc.read("document.hidden"), False, "the page is hidden")
    pc.press(Key.Key_Shift)
    framed()


def covered_columns(pc):
    """The box has slid for a tile in the last column. What matters next is in sight."""
    from Ankimon.singletons import notify_stats_changed

    def in_sight(*keys):
        pc.until(lambda: pc.in_sight(*keys), True, f"{keys} in sight")

    order = pc.order()
    pc.click(f'.mon[data-id="{order[8]}"]')
    pc.says("#pc-name", pc.name(order[8]))
    in_sight(order[8])
    slid = "document.querySelector('.content-scroll').scrollLeft"
    assert pc.read(slid) > 200
    pc.search("Mewtwo")
    pc.box(["mewtwo"])
    in_sight("mewtwo")
    pc.click("#clear-search")
    pc.box(order[: pc.room()])
    in_sight(order[8])
    pc.click("#next-box")
    pc.box(order[pc.room() : 2 * pc.room()])
    in_sight(order[pc.room()])
    pc.click("#previous-box")
    pc.box(order[: pc.room()])
    # A stronger one pushes the chosen one below the details. The box follows it.
    pc.click(f'.mon[data-id="{order[5]}"]')
    pc.says("#pc-name", pc.name(order[5]))
    pc.save(order[40], level=100)
    with quiet():
        notify_stats_changed()
    pc.until(lambda: pc.order().index(order[5]) == 6 == pc.ids().index(order[5]), True, "its new place")
    in_sight(order[5])
    for size in ((1238, 720), (1102, 720), (1000, 720), (1300, 720), (800, 720), (1920, 1080), SIZES[0]):
        pc.window.resize(*size)
        pc.until(lambda size=size: pc.read("[innerWidth, innerHeight]"), list(size), "window size")
        in_sight(order[5])
    pc.press(Key.Key_Escape)
    # The same box is there after the window was large for a moment.
    pc.click("#next-box")
    second = pc.order()[pc.room() : 2 * pc.room()]
    pc.box(second)
    for size in ((1920, 1080), SIZES[0]):
        pc.window.resize(*size)
        pc.until(lambda size=size: pc.read("[innerWidth, innerHeight]"), list(size), "window size")
        QTest.qWait(200)
    pc.box(second)
    # The chosen one is still there with more rows, as without sprites.
    pc.click(f'.mon[data-id="{second[-1]}"]')
    pc.says("#pc-name", pc.name(second[-1]))
    pc.services.settings.set("gui.show_sprites_across_ankimon", False)
    pc.window.apply_theme()
    pc.window.push_screen_data()  # As when the player comes back from Settings
    pc.until(pc.chosen, second[-1], "chosen tile")
    pc.services.settings.set("gui.show_sprites_across_ankimon", True)
    pc.window.apply_theme()
    pc.window.push_screen_data()
    pc.until(pc.chosen, second[-1], "chosen tile")
    # A swipe to the side doesn't open another box.
    number = pc.text("#box-number")
    pc.wheel(-0.4, sideways=-160)
    QTest.qWait(200)
    assert pc.text("#box-number") == number
    # Neither do the page keys while the details cover the box in a narrow window.
    pc.press(Key.Key_Escape)
    pc.window.resize(700, 720)
    pc.until(lambda: pc.read("innerWidth"), 700, "window size")
    # The box gets other Pokémon with its new size.
    fits = ("(style => style.getPropertyValue('--columns') * style.getPropertyValue('--rows')"
            " === document.querySelectorAll('.mon').length)(getComputedStyle(document.querySelector('#box')))")
    pc.until(lambda: pc.read(fits), True, "the box has its new size")
    pc.click(f'.mon[data-id="{pc.ids()[2]}"]')
    pc.shows("#panel")
    number = pc.text("#box-number")
    pc.press(Key.Key_PageDown)
    QTest.qWait(200)
    assert pc.text("#box-number") == number


def long_menu(pc):
    """A dropdown with more choices than fit has a scroll bar that the mouse can move."""
    pc.click("#gen")
    pc.shows(".px-menu")
    assert not pc.visible(".px-menu .bar i"), "a bar without anything to scroll"
    pc.press(Key.Key_Escape)
    pc.window.resize(*SIZES[1])
    pc.load()
    pc.click("#type")
    pc.shows(".px-menu .bar i")
    top = "document.querySelector('.px-menu').scrollTop"
    ends = """(() => {
        const [menu, bar] = ['.px-menu', '.px-menu .bar i'].map(e => document.querySelector(e).getBoundingClientRect());
        return [bar.top - menu.top - 12, menu.bottom - 12 - bar.bottom].map(Math.round);
    })()"""
    assert pc.read(top) == 0 and pc.read(ends)[0] == 0 < pc.read(ends)[1], pc.read(ends)
    pc.picture("long-menu")
    grip = pc.spot(".px-menu .bar i")
    low = QPoint(grip.x(), SIZES[1][1] - 3)
    pc.move(grip)
    pc.mouse(QEvent.Type.MouseButtonPress, grip)
    pc.move(low)
    pc.until(lambda: pc.read(ends)[1], 0, "the bar at the end")
    pc.mouse(QEvent.Type.MouseButtonRelease, low)
    assert pc.visible(".px-menu") and pc.read("document.querySelector('#type').value") == ""
    pc.click(".px-menu button", "Fairy")
    pc.shows(".px-menu", False)
    assert pc.read("document.querySelector('#type').value") == "Fairy"


def double_clicks(pc):
    """In a narrow window the details cover the box. The second half of a double click
    must not hit what is under the mouse by then, such as Make active."""
    wrong = []
    for size, slots in ((SIZES[0], (4, 8, 26, 44)), (SIZES[1], (6, 29)), (SIZES[2], (2, 5, 8, 11, 13, 14))):
        pc.window.resize(*size)
        pc.load()
        order = pc.order()
        for slot in slots:
            key = order[slot]
            pc.double_click(f'.mon[data-id="{key}"]', lambda key=key: pc.says("#pc-name", pc.name(key)))
            found = (pc.text("#pc-name"), pc.all("dialog[open] h3"), pc.db.get_main_pokemon()["individual_id"])
            if found != (pc.name(key), [], "active"):
                wrong.append((size, pc.name(key), found))
                pc.activate("active")
                pc.load()
            else:
                pc.press(Key.Key_Escape)
                pc.shows("#panel", False)
    pc.window.resize(*SIZES[0])
    assert not wrong, "\n".join(map(str, wrong))

    # The move picker opens under the mouse. It must not teach what is there.
    pc.open("ember")
    before = pc.saved("ember")["attacks"]
    pc.double_click(".move .px-type", lambda: pc.shows("#move-picker"))
    assert pc.saved("ember")["attacks"] == before
    pc.press(Key.Key_Escape)
    pc.gone()
    # Twice on the same lock is on and off, although the panel is drawn again between.
    locked = pc.moves()
    pc.double_click(".move .lock", lambda: pc.until(lambda: pc.moves() == locked, False))
    pc.until(pc.moves, locked, "locks")


def in_a_narrow_window(pc):
    """There the details cover the box, so the cursor has to go with them."""
    pc.window.resize(*SIZES[2])
    pc.load()
    order = pc.order()
    pc.press(Key.Key_Down)
    pc.focused(order[0])
    pc.press(Key.Key_Return)
    pc.says("#pc-name", pc.name(order[0]))
    inside = "document.querySelector('#panel').contains(document.activeElement)"
    pc.until(lambda: pc.read(inside), True, "the cursor is on the details, not on a covered tile")
    for key in (Key.Key_Down, Key.Key_Left, Key.Key_Left, Key.Key_Up, Key.Key_Up, Key.Key_Backtab):
        pc.press(key)
        assert pc.read(inside) or not pc.read("document.querySelector('.main-content').contains(document.activeElement)"), pc.focus()
    pc.press(Key.Key_Escape)
    pc.shows("#panel", False)
    pc.focused(order[0])


def commands(pc):
    """The menu of a right click and of Shift+F10. It works without the details."""
    def menu(*expected):
        pc.shows("#menu")
        assert pc.all("#menu button") == list(expected), pc.all("#menu button")

    def closed(focus):
        pc.shows("#menu", False)
        pc.focused(focus)

    # It goes away with its Pokémon. The page takes a turn right after it loads for the end
    # of the last one.
    pc.until(lambda: pc.read("performance.now() > 200"), True, "a pause")
    pc.click('.mon[data-id="mew"]', button=RIGHT)
    pc.shows("#menu")
    pc.wheel(-1)
    pc.says("#box-number", "2")
    pc.shows("#menu", False)
    pc.wheel(1)
    pc.says("#box-number", "1")

    pc.click('.mon[data-id="mew"]', button=RIGHT)
    menu("Make active", "Remove from favorites", "Give an item")
    pc.press(Key.Key_Down)
    pc.focused("Remove from favorites")
    pc.press(Key.Key_Up, Key.Key_Up)
    pc.focused("Give an item")
    pc.press(Key.Key_Escape)
    closed("mew")
    assert not pc.visible("#panel"), "the menu opened the details"

    # Favorite, with the keys and with the mouse
    pc.press(Key.Key_F10, modifier=SHIFT)
    pc.focused("Make active")
    pc.press(Key.Key_Down, Key.Key_Return)
    closed("mew")
    pc.until(lambda: (pc.tile("mew")["favorite"], pc.saved("mew")["is_favorite"]), (False, False), "favorite")
    pc.click('.mon[data-id="mew"]', button=RIGHT)
    menu("Make active", "Add to favorites", "Give an item")
    pc.click("#menu button", "Add to favorites")
    pc.until(lambda: (pc.tile("mew")["favorite"], pc.saved("mew")["is_favorite"]), (True, True), "favorite")

    # Give an item and take it back
    pc.press(Key.Key_F10, modifier=SHIFT)
    pc.focused("Make active")
    pc.press(Key.Key_End, Key.Key_Return)
    pc.shows("#item-picker")
    pc.click('.item[data-item="scope-lens"]')
    pc.until(lambda: pc.saved("mew").get("held_item"), "scope-lens", "saved item")
    pc.gone("#item-picker")
    pc.focused("mew")
    pc.press(Key.Key_F10, modifier=SHIFT)
    menu("Make active", "Remove from favorites", "Change item", "Take back Scope Lens")
    pc.click("#menu button", "Take back Scope Lens")
    pc.until(lambda: pc.saved("mew").get("held_item"), None, "saved item")
    assert pc.owned("scope-lens") == 2

    # It stays inside the window, and a click elsewhere only closes it.
    corner = pc.ids()[-1]
    pc.click(f'.mon[data-id="{corner}"]', button=RIGHT)
    pc.shows("#menu")
    assert pc.js(PROBLEMS) == []
    pc.click(".page-title")
    pc.shows("#menu", False)
    pc.click(f'.mon[data-id="{corner}"]', button=RIGHT)
    pc.shows("#menu")
    pc.click("#menu button", "Make active")
    pc.until(lambda: pc.services.main_pokemon.individual_id, corner, "active Pokémon")
    assert not pc.visible("#panel")
    # The one in battle can't be made active again.
    pc.click(f'.mon[data-id="{corner}"]', button=RIGHT)
    menu("Add to favorites", "Give an item")
    pc.activate("active")


# ---------------- Parts: moves ----------------
def locks(pc):
    """Lock and unlock. A lock survives a reload and a change of the active Pokémon."""
    names = ["Flamethrower", "Air Slash", "Slash", "Dragon Breath"]

    def locked(*some):
        pc.until(pc.moves, [[name, name in some] for name in names], "locks")
        return pc.saved("ember").get("locked_moves")

    pc.open("ember")
    assert not locked(), "looking at a Pokémon changed it"
    pc.click('.lock[aria-label="Lock Air Slash"]')
    assert locked("Air Slash") == ["airslash"]
    # The cursor stays on the lock, and the keys go on from there.
    pc.focused("lock-1")
    pc.press(Key.Key_Down, Key.Key_Space)
    assert locked("Air Slash", "Slash") == ["airslash", "slash"]
    pc.focused("lock-2")
    pc.press(Key.Key_Return)
    assert locked("Air Slash") == ["airslash"]
    pc.press(Key.Key_Left)
    pc.focused("move-2")

    pc.activate("ember")
    pc.activate("active")
    pc.load()
    pc.open("ember")
    assert locked("Air Slash") == ["airslash"]
    assert pc.saved("ember")["attacks"] == STARS["ember"]["moves"]
    pc.click('.lock[aria-label="Lock Air Slash"]')
    assert locked() == []


def locks_off(pc):
    """Without Auto move replacement there is nothing to lock. The locks are kept."""
    pc.save("ember", locked_moves=["airslash"])
    pc.services.settings.set("battle.auto_move_replacement", False)
    pc.load()
    pc.open("ember")
    shown = len(pc.moves()), pc.visible(".lock")
    pc.services.settings.set("battle.auto_move_replacement", True)
    assert shown == (4, False) and pc.saved("ember")["locked_moves"] == ["airslash"]
    pc.load()
    pc.open("ember")
    assert pc.all(".lock", "aria-pressed") == ["false", "true", "false", "false"]


def take_back(pc):
    """Undo what Auto move replacement did, until the moves change in another way."""
    before, after = ["sing", "watergun", "growl", "mist"], ["sing", "watergun", "iceshard", "mist"]
    change = {"before": before, "after": after}
    pc.save("lapras", attacks=after, last_auto_moves=change)
    pc.open("lapras")
    pc.says("#panel .change p", "Ice Shard replaced Growl")
    pc.click("#panel .change button", "Take back")
    pc.until(pc.moves, [["Sing", False], ["Water Gun", False], ["Growl", True], ["Mist", False]], "moves")
    pc.says("#toast.visible", "Lapras knows Growl again.")
    record = pc.saved("lapras")
    assert (record["attacks"], record["locked_moves"]) == (before, ["growl"]), record
    assert "last_auto_moves" not in record and not pc.visible("#panel .change")

    # A change by hand ends the chance.
    pc.db.save_pokemon({**pc.saved("lapras"), "attacks": after, "last_auto_moves": change})
    pc.load()
    pc.open("lapras")
    pc.shows("#panel .change")
    pc.click('[data-key="move-3"]')
    pc.click("#forget-move")
    pc.shows("#panel .change", False)
    record = pc.saved("lapras")
    assert record["attacks"] == after[:3] and "last_auto_moves" not in record, record
    # Nothing was forgotten for this one.
    learned = {"before": after[:2], "after": after[:3]}
    pc.db.save_pokemon({**record, "last_auto_moves": learned})
    pc.load()
    pc.open("lapras")
    pc.says("#panel .change p", "It learned Ice Shard by itself")


def teach(pc):
    """Teach from the list and from a TM. A move that it knows can't be chosen."""
    from Ankimon.functions.learnset_retrieval import get_all_pokemon_moves
    from Ankimon.move_names import format_move_name

    pc.open("active")
    pc.click('[data-key="move-0"]')
    pc.focused("move-search")
    assert pc.text("#move-title") == "Replace Quick Attack"
    assert pc.text("#move-picker .picker-help").startswith("Quick Attack: ")
    known = [format_move_name(move) for move in pc.saved("active")["attacks"]]
    learnable = map(format_move_name, get_all_pokemon_moves("pikachu", 33))
    shown = pc.read(
        "[...document.querySelectorAll('#move-list tr')].map(row => [row.querySelector('.px-name').firstChild.textContent,"
        " Boolean(row.querySelector('.px-tag')) && row.ariaDisabled === 'true'])"
    )
    assert shown == [[name, name in known] for name in sorted({*learnable, *known})], shown

    pc.click("#move-list tr", "Iron Tail")
    pc.click("#move-search")
    pc.type("iron")
    pc.until(lambda: pc.all("#move-list .px-name"), ["Iron TailKnown"], "moves found")
    pc.press(Key.Key_Return, Key.Key_Return)
    QTest.qWait(100)
    assert pc.visible("#move-picker") and pc.saved("active")["attacks"][0] == "quickattack"
    pc.click("#move-search")
    pc.type("zzz")
    pc.says("#move-picker .picker-empty", "No moves match.")
    pc.press(*[Key.Key_Backspace] * 7)

    # A number is sorted from the top first, and the other way with a second click.
    powers = "[...document.querySelectorAll('#move-list tr')].map(row => Number(row.children[3].textContent) || 0)"
    for descending in (True, False):
        pc.click("#move-picker [data-sort]", "Power")
        power = pc.read(powers)
        assert len(set(power)) > 5 and power == sorted(power, reverse=descending), power

    # The Pokémon in battle has the new move at once, and it is locked.
    pc.click("#move-list tr", "Agility")
    pc.until(pc.moves, [["Agility", True], ["Thunderbolt", False], ["Iron Tail", False], ["Nuzzle", False]], "moves")
    pc.says("#toast.visible", "Pikachu forgot Quick Attack and learned Agility.")
    pc.focused("move-0")
    record, moves = pc.saved("active"), ["agility", "thunderbolt", "irontail", "nuzzle"]
    assert (record["attacks"], record["locked_moves"]) == (moves, ["agility"]), record
    assert list(pc.services.main_pokemon.attacks) == moves

    # From a TM, which the bag keeps
    pc.open("ember")
    pc.click('[data-key="move-2"]')
    pc.says("#move-title", "Replace Slash")
    pc.click("#move-picker .px-tab", "TMs")
    assert pc.all("#move-list .px-name") == ["Earthquake", "Swords Dance"], pc.all("#move-list .px-name")
    pc.click("#move-list tr", "Swords Dance")
    pc.until(lambda: pc.moves()[2], ["Swords Dance", True], "new move")
    record = pc.saved("ember")
    assert record["attacks"] == ["flamethrower", "airslash", "swordsdance", "dragonbreath"]
    assert "swordsdance" in record["locked_moves"] and pc.owned("swordsdance") == 1

    # Why there are no TMs
    pc.open("riolu")
    pc.db.update_item_quantity("swordsdance", -1)
    pc.db.update_item_quantity("earthquake", -1)
    pc.click('[data-key="move-0"]')
    pc.click("#move-picker .px-tab", "TMs")
    pc.says("#move-picker .picker-empty", "Riolu can't learn from any TM you own.")
    for move in ("swordsdance", "earthquake"):
        pc.db.add_item(move, 1, {"type": "TM"})


def picker_keys(pc):
    """The arrow keys go through the moves and the items of a pop-up."""
    pc.open("tangela")
    pc.click('[data-key="move-0"]')
    pc.focused("move-search")
    pc.press(Key.Key_Return)
    names = pc.all("#move-list .px-name")
    pc.focused(names[0].replace("Known", ""))
    pc.press(Key.Key_Down)
    pc.focused(names[1].replace("Known", ""))
    # The head of the table stays on top of the list, but never on the current move.
    pc.press(*[Key.Key_Down] * (len(names) - 2), *[Key.Key_Up] * (len(names) - 2))
    assert pc.read(
        "document.activeElement.getBoundingClientRect().top >= document.querySelector('#move-picker thead').getBoundingClientRect().bottom - 1"
    ), pc.focus()
    # A click beside the controls takes the focus from them, but not the arrow keys.
    pc.click("#move-title")
    pc.press(Key.Key_Down)
    pc.until(lambda: pc.read("document.activeElement.matches('#move-picker :is(button, input)')"), True)
    pc.press(Key.Key_Escape)
    pc.click("#held-item")
    pc.focused("item-search")
    pc.press(Key.Key_Down)
    pc.focused("everstone")
    pc.press(Key.Key_Right)
    pc.focused("leftovers")


def forget(pc):
    """Forget a move, learn one in its place, and keep the last one."""
    pc.save("lapras", attacks=["sing", "icebeam", "mist"], locked_moves=["icebeam", "sing"])
    pc.open("lapras")
    pc.click('[data-key="move-0"]')
    pc.click("#forget-move")
    pc.until(pc.moves, [["Ice Beam", True], ["Mist", False]], "moves")
    record = pc.saved("lapras")
    assert (record["attacks"], record["locked_moves"]) == (["icebeam", "mist"], ["icebeam"]), record
    pc.gone()

    pc.click(".move.free button", "Learn a move")
    pc.says("#move-title", "Teach Lapras a move")
    assert not pc.visible("#forget-move")
    pc.click("#move-list tr", "Water Pulse")
    pc.until(pc.moves, [["Ice Beam", True], ["Mist", False], ["Water Pulse", True]], "moves")
    assert pc.saved("lapras")["attacks"] == ["icebeam", "mist", "waterpulse"]

    pc.open("bulba")
    pc.click('[data-key="move-0"]')
    pc.shows("#move-picker")
    assert pc.read("document.querySelector('#forget-move').disabled")
    pc.press(Key.Key_Escape)
    pc.gone("#move-picker")
    pc.focused("move-0")
    assert pc.saved("bulba")["attacks"] == ["tackle"]


def lost_for_good(pc):
    """A move that can't be learned again asks before it is replaced or forgotten."""
    known = ["sing", "icebeam", "mist", "watergun"]  # No list and no TM has Ice Beam.
    pc.save("lapras", attacks=known, locked_moves=[])
    pc.open("lapras")
    for target, containing, action in (("#forget-move", "", "Forget"), ("#move-list tr", "Growl", "Teach Growl")):
        pc.click('[data-key="move-1"]')
        pc.says("#move-title", "Replace Ice Beam")
        pc.click(target, containing)
        pc.says("#confirm-title", "Forget Ice Beam?")
        assert pc.text("#confirm-text") == "Lapras can't learn Ice Beam again."
        assert pc.text("#confirm-ok") == action
        pc.press(Key.Key_Escape)
        pc.gone("#confirm")
        QTest.qWait(100)
        assert pc.visible("#move-picker") and pc.saved("lapras")["attacks"] == known
        pc.press(Key.Key_Escape)
        pc.gone("#move-picker")
    pc.click('[data-key="move-1"]')
    pc.click("#move-list tr", "Growl")
    pc.click("#confirm-ok")
    pc.until(lambda: pc.moves()[1], ["Growl", True], "new move")
    assert pc.saved("lapras")["attacks"] == ["sing", "growl", "mist", "watergun"]
    pc.gone()


# ---------------- Parts: item, name and goodbyes ----------------
def items(pc):
    """Give, change and take back an item. The bag has the others."""
    def holds(item, button, scope_lenses, leftovers):
        pc.says("#held-item", button)
        assert pc.saved("crab").get("held_item") == item
        assert (pc.owned("scope-lens"), pc.owned("leftovers")) == (scope_lenses, leftovers)
        pc.gone()
        pc.focused("held-item")

    pc.open("crab")
    assert pc.text("#held-item") == "Give an item"
    pc.click("#held-item")
    pc.focused("item-search")
    assert pc.text("#item-title") == "Give Crabominable an item" and not pc.visible("#take-item")
    # Only what a Pokémon can hold (#1338): no TM, ball, potion or stone.
    offered = ["Everstone×1", "Leftovers×1", "Scope Lens×2", "Oran Berry×4"]
    assert pc.all(".item") == offered, pc.all(".item")
    # One that does nothing yet says so, and stays in the bag.
    pc.point('.item[data-item="oran-berry"]')
    pc.until(lambda: len(pc.text("#item-picker .picker-help")) > 15, True, "the reason")
    pc.click('.item[data-item="oran-berry"]')
    QTest.qWait(100)
    assert pc.visible("#item-picker") and pc.owned("oran-berry") == 4
    pc.click("#item-search")
    pc.type("SCOPE")
    pc.until(lambda: pc.all(".item"), ["Scope Lens×2"], "items found")
    pc.press(Key.Key_Return)
    pc.focused("scope-lens")
    pc.press(Key.Key_Return)
    holds("scope-lens", "Scope Lens", 1, 1)
    pc.says("#toast.visible", "Crabominable now holds Scope Lens.")
    pc.press(Key.Key_Return)
    pc.click('.item[data-item="leftovers"]')
    holds("leftovers", "Leftovers", 2, 0)
    pc.click("#held-item")
    pc.click("#take-item", "Take back Leftovers")
    holds(None, "Give an item", 2, 1)


def bottle_caps(pc):
    """Use a Bottle Cap and then a gold one, from the Stats tab and from the Bag (#1583)."""
    from Ankimon.functions.ivs import counted_ivs
    from Ankimon.pyobj.pokemon_obj import PokemonObject

    caught = {"hp": 31, "atk": 12, "def": 7, "spa": 20, "spd": 3, "spe": 25}

    def corners():
        """The numbers at each corner, or None, and whether a cap can go there."""
        return pc.read(
            "Object.fromEntries([...document.querySelectorAll('.cap-corner')].map(corner => {"
            " const numbers = corner.querySelector('b');"
            " const shown = getComputedStyle(numbers).visibility === 'hidden' ? null"
            "   : [...numbers.children].filter(e => e.getClientRects().length).map(e => e.textContent).filter(Boolean).join(' ');"
            " return [corner.dataset.stat, [shown, !corner.disabled]]; }))"
        )

    def shown():
        return {stat: numbers for stat, (numbers, _) in corners().items() if numbers}

    def asks(title, text):
        pc.says("#confirm-title", title)
        assert pc.text("#confirm-text") == text, pc.text("#confirm-text")
        pc.focused("Cancel")

    def ivs():
        while pc.text("#chart-choice .choice") != "IVs":
            pc.click("#chart-choice .next")
        numbers = pc.all("#stat-chart .value")
        return dict(zip(("hp", "atk", "def", "spe", "spd", "spa"), map(int, numbers)))

    def resize(size):
        """A click must not aim at where a part was before."""
        pc.window.resize(*size)
        pc.until(lambda: pc.read("[innerWidth, innerHeight]"), list(size), "window size")
        pc.settle()

    def bag(bottle_caps, gold_ones):
        found = pc.owned("bottle-cap"), pc.owned("gold-bottle-cap")
        assert found == (bottle_caps, gold_ones), found

    pc.save("crab", iv=caught)
    pc.open("crab", "Stats")
    place = "JSON.stringify(document.querySelector('#stat-chart').getBoundingClientRect())"
    chart = pc.read(place)
    assert not pc.visible("#use-cap")  # Nothing to use
    pc.db.add_item("bottle-cap", 2)
    pc.db.add_item("gold-bottle-cap", 1)
    pc.js("window.liveRefreshPc()")
    pc.says("#use-cap b", "×2")
    assert pc.all("#use-cap", "data-tip") == ["Use a Bottle Cap."]
    assert pc.read(place) == chart  # It is in the corner, and takes no room.
    pc.click("#panel-tabs .px-tab", "Moves")
    pc.shows("#use-cap", False)
    pc.click("#panel-tabs .px-tab", "Stats")
    attack = int(pc.all("#stat-chart .value")[1])

    pc.click("#use-cap")
    pc.says("#cap-title", "Train\u00a0Crabominable")
    pc.focused("Close")
    assert shown() == {} and {stat for stat, (_, is_open) in corners().items() if not is_open} == {"hp"}, corners()
    QTest.qWait(420)  # The second half of a double click does nothing.
    pc.picture("bottle-cap")
    pc.point('.cap-corner[data-stat="atk"]')
    pc.until(lambda: list(shown()), ["atk"], "numbers only for the stat under the mouse")
    now, best = map(int, shown()["atk"].split())
    assert now == attack < best
    pc.picture("bottle-cap-aim")
    # A cap is only used after a yes.
    question = f"It will go from {now} to {best}, using up a Bottle Cap."
    pc.click('.cap-corner[data-stat="atk"]')
    asks("Train Attack?", question)
    pc.picture("bottle-cap-question")
    pc.press(Key.Key_Return)
    pc.gone("#confirm[open]")
    assert pc.visible("#cap-picker[open]")
    bag(2, 1)
    assert "hyper_trained" not in pc.saved("crab")
    # The mark on the line does the same as the name, and nothing is between the two.
    marks = pc.read(
        "(() => { const chart = document.querySelector('.cap-chart canvas'), box = chart.getBoundingClientRect();"
        " const size = box.width / chart.width, {data} = chart.getContext('2d').getImageData(0, 0, chart.width, chart.height);"
        " return [...document.querySelectorAll('.cap-dot:not([hidden])')].map(dot => {"
        " const {x, y, width, height} = dot.getBoundingClientRect(), stat = dot.dataset.stat;"
        " const name = document.querySelector(`.cap-corner[data-stat=${stat}]`).getBoundingClientRect();"
        " const [left, top] = [x + width / 2, y + height / 2], isAbove = name.y < top;"
        " const at = [left - box.x, top - box.y].map(value => Math.floor(value / size));"
        " const isDrawn = [-2, 2].every(away => data[((at[1] + away) * chart.width + at[0] + away) * 4 + 3] === 255);"
        " const way = Array.from({length: 60}, (_, i) => i).filter(i => isAbove ? top - i > name.bottom - 9 : top + i < name.top + 9);"
        " const found = way.map(i => document.elementFromPoint(left, top + (isAbove ? -i : i))?.closest('[data-stat]')?.dataset.stat);"
        " return [stat, isDrawn, way.length > 15 && found.every(one => one === stat)]; }); })()"
    )
    assert marks == [[stat, True, True] for stat in ("atk", "def", "spe", "spd", "spa")], marks
    pc.point('.cap-dot[data-stat="spd"]')
    pc.until(lambda: list(shown()), ["spd"], "numbers for the mark under the mouse")
    look = "getComputedStyle(document.querySelector('.cap-corner[data-stat=\"%s\"]')).backgroundColor"
    assert pc.read(look % "spd") != pc.read(look % "def")
    pc.picture("bottle-cap-mark")
    pc.click('.cap-dot[data-stat="spd"]')
    pc.says("#confirm-title", "Train Sp. Def?")
    pc.click("#confirm [data-close]")
    pc.gone("#confirm[open]")
    assert pc.read("document.activeElement.dataset.stat") == "spd"
    bag(2, 1)
    pc.click('.cap-corner[data-stat="atk"]')
    asks("Train Attack?", question)
    assert pc.read("document.querySelector('#confirm-ok').className") == "px-button primary"
    pc.click("#confirm-ok")
    pc.until(lambda: corners()["atk"], [str(best), False], "Attack")
    pc.focused("Close")  # One more Enter must not use one more cap.
    bag(1, 1)
    record = pc.saved("crab")
    assert record["iv"] == caught and record["hyper_trained"] == ["atk"]
    pc.says("#pc-cp", f"{cp(record):,}")
    assert pc.all(".caps b") == ["×1", "×1"]

    # The gold one with the keyboard, also in a narrow window
    pc.press(Key.Key_Escape)
    pc.gone()
    pc.focused("use-cap")
    for size in (*SIZES[1:], SIZES[0]):
        resize(size)
        if not pc.visible("#use-cap"):  # The details close when the window gets narrow.
            pc.click('.mon[data-id="crab"]')
            pc.shows("#use-cap")
        # It is in the corner of the picture, and covers nothing of the largest Pokémon.
        corner = "document.querySelector('#use-cap').getBoundingClientRect()"
        picture = "document.querySelector('#pc-picture').getBoundingClientRect()"
        half = 96 if pc.read(f"{picture}.height") >= 192 else 48  # Of a sprite that fills its picture
        assert pc.read(f"{corner}.left - {picture}.left - {picture}.width / 2") >= half - 1
        assert pc.read(f"{corner}.bottom <= {picture}.bottom"), (size, pc.read(f"[JSON.stringify({corner}), JSON.stringify({picture}), document.querySelector('#use-cap').innerHTML]"))
        pc.js("document.querySelector('#panel-tabs [aria-current=\"true\"]').focus()")
        pc.press(Key.Key_Up)
        pc.focused("use-cap")
        pc.press(Key.Key_Down)
        pc.focused("Stats")
    pc.press(Key.Key_Up, Key.Key_Return)
    pc.focused("Close")
    QTest.qWait(420)
    gold = "document.activeElement.dataset.stat === 'all'"
    for _ in range(6):
        if pc.read(gold):
            break
        pc.press(Key.Key_Down)
    assert pc.read(gold), pc.focus()
    pc.until(lambda: sorted(shown()), sorted(caught.keys() - {"hp", "atk"}), "what the gold one does")
    pc.press(Key.Key_Return)
    asks("Train all six?", "This will make every stat perfect and use up your Gold Bottle Cap.")
    pc.press(Key.Key_Right)
    pc.focused("confirm-ok")
    pc.press(Key.Key_Return)
    pc.until(lambda: [is_open for _, is_open in corners().values()], [False] * 6, "corners")
    pc.until(lambda: pc.all(".caps b"), ["×1", "×0"], "caps")
    pc.picture("bottle-cap-gold")
    bag(1, 0)
    pc.press(Key.Key_Escape)
    pc.gone()
    pc.shows("#use-cap", False)  # One cap is left, but there is nothing to gain.
    pc.focused("Stats")
    pc.until(ivs, dict.fromkeys(SIX, 31), "the IVs on the chart")
    assert pc.saved("crab")["iv"] == caught
    tips = pc.read("[...document.querySelectorAll('#stat-chart text[data-tip]')].map(e => e.dataset.tip)")
    assert len(tips) == 5 and "Trained with a Bottle Cap. It was 12." in tips, tips

    # A level that it gains while the pop-up is open, and a low window
    pc.save("bulba", iv=caught, level=12)
    pc.db.add_item("bottle-cap", 2)
    pc.open("bulba", "Stats")
    resize((1180, 500))
    pc.click("#use-cap")
    QTest.qWait(420)
    pc.shows("#cap-picker[open]")
    assert pc.read("document.querySelector('.caps').getBoundingClientRect().bottom < innerHeight - 12")
    status = pc.read("document.querySelector('#cap-picker [role=\"status\"]').textContent")
    assert status == "", f"the result of another Pokémon: {status}"
    resize(SIZES[0])
    pc.save("bulba", level=40)
    pc.click('.cap-corner[data-stat="atk"]')
    pc.click("#confirm-ok")
    pc.until(lambda: corners()["atk"][1], False, "Attack can still improve")
    defense = PokemonObject(**pc.saved("bulba")).stats["def"]
    pc.point('.cap-corner[data-stat="def"]')
    pc.until(lambda: (shown().get("def") or "0").split()[0], str(defense), "Defense at the new level")
    pc.press(Key.Key_Escape)
    pc.gone()

    # From the Bag, which opens the PC on this tab. The one in battle gets better at once.
    bag_page = pc.window.webview_items.page()
    pc.window.pending_view = "owned"
    pc.window.load_screen("items")

    def in_the_bag(script):
        return _run_javascript(bag_page, f"(() => {{ {script} }})()")

    tile = "const tile = [...document.querySelectorAll('.item-tile')].find(e => e.textContent.includes('Bottle Cap'));"
    assert _wait_until(lambda: in_the_bag(f"{tile} tile?.click(); return Boolean(tile);"), 5)
    use = "document.querySelector('#use-btn')"
    assert _wait_until(lambda: in_the_bag(f"return {use}.textContent.startsWith('Use in the Pokémon PC');"), 3), in_the_bag(f"return {use}.textContent")
    pc.picture("bottle-cap-bag")
    in_the_bag(f"{use}.click();")
    assert _wait_until(lambda: pc.window.current_screen == "pc", 3), pc.window.current_screen
    main = pc.services.main_pokemon
    before = dict(main.stats)
    pc.open("active")
    assert pc.read("document.querySelector('#panel-tabs [aria-current=\"true\"]').textContent") == "Stats"
    pc.click("#use-cap")
    QTest.qWait(420)
    assert pc.all(".caps b") == ["×1"]  # No gold one
    pc.click('.cap-dot[data-stat="spe"]')
    pc.click("#confirm-ok")
    pc.until(lambda: pc.owned("bottle-cap"), 0, "caps")
    pc.until(lambda: corners()["spe"][1], False, "Speed can still improve")
    pc.press(Key.Key_Escape)
    pc.gone()
    pc.shows("#use-cap", False)
    saved = pc.saved("active")
    assert saved["hyper_trained"] == ["spe"] == list(main.hyper_trained)
    assert counted_ivs(main)["spe"] == 31 and main.stats["spe"] > before["spe"]
    assert {**main.stats, "spe": 0} == {**before, "spe": 0}


def favorite_cards(pc):
    """Favorites, the best friend and gifts are on a card, and one light passes over all cards."""
    def look(key, part=""):
        style = f"getComputedStyle(document.querySelector('.mon[data-id={json.dumps(key)}]'), {json.dumps(part)})"
        return pc.read(f"{style}.{'visibility' if part else 'background'}")

    def lights():
        """Each light, where it starts, and how much later than the first tile's."""
        return pc.read(
            "document.querySelector('#box').getAnimations({subtree: true})"
            ".filter(light => light.animationName === 'card-light')"
            ".map(light => [light.effect.target.dataset.id, light.startTime, light.effect.getTiming().delay])"
        )

    def in_step():
        cards = {tile["id"]: [tile[kind] for kind in ("favorite", "friend", "gift")] for tile in pc.tiles()}
        cards = {key: kinds for key, kinds in cards.items() if any(kinds)}
        columns = pc.read("Number(getComputedStyle(document.querySelector('#box')).getPropertyValue('--columns'))")
        waves = {key: sum(divmod(pc.ids().index(key), columns)) for key in cards}
        # A gift that is both others has a second light, 0.2 seconds behind the first.
        expected = sorted((key, 0, 120 * wave + late) for key, wave in waves.items() if not reduced
                          for late in ((0, 200) if all(cards[key]) else (0,)))
        pc.until(lambda: sorted((key, start, round(delay)) for key, start, delay in lights()), expected, "lights")
        return set(cards)

    pc.point(".page-title")
    reduced = pc.read("matchMedia('(prefers-reduced-motion: reduce)').matches")
    for tile in pc.tiles():
        assert tile["favorite"] is bool(pc.saved(tile["id"]).get("is_favorite")), tile
        assert tile["friend"] is (tile["id"] == "eevee"), tile
        assert tile["gift"] is (tile["id"] == "lapras"), tile
    cards = {"ember", "mew", "eevee", "lapras"}
    assert in_step() == cards
    # Only a card has an inside, and only the best friend's has hearts.
    def inside(part=""):
        return set(pc.read(
            "[...document.querySelectorAll('.mon:not(.vacant)')].filter(tile => {"
            f" const card = tile.querySelector('.card'), style = getComputedStyle(card, {json.dumps(part)});"
            " return style.visibility === 'visible' && style.content !== 'none'; }).map(tile => tile.dataset.id)"
        ))

    assert inside("::before") == cards
    assert inside("::after") == {"eevee"}
    # A card stays a card while it is open, and only its line turns blue.
    card, plain = look("ember"), look("mewtwo")
    assert card != plain and card == look("mew")
    assert look("eevee") not in (card, plain)
    def frame(key):
        """The color of its line, and how thick it is on a card."""
        tile = f"document.querySelector('.mon[data-id={json.dumps(key)}]')"
        return pc.read(f"[getComputedStyle({tile}).getPropertyValue('--line').trim(), getComputedStyle({tile}.querySelector('.card')).top]")

    blue = pc.read("getComputedStyle(document.body).getPropertyValue('--accent-blue').trim()")
    closed = frame("ember")
    assert closed[0] != blue and closed[1] == "2px", closed
    pc.click('.mon[data-id="ember"]')
    pc.until(pc.chosen, "ember", "chosen")
    pc.point("#pc-name")
    pc.js("document.activeElement.blur()")
    assert frame("ember") == [blue, "2px"], frame("ember")
    assert inside("::before") == cards and look("ember", "::after") == "visible"
    # A new one joins in, and other boxes and a new page keep the step.
    pc.click('.mon[data-id="mega"]')
    pc.says("#pc-name", pc.name("mega"))
    pc.click("#favorite")
    pc.until(lambda: pc.tile("mega")["favorite"], True, "card")
    assert in_step() == cards | {"mega"}
    pc.click("#favorite")
    pc.until(lambda: pc.tile("mega")["favorite"], False, "card")
    pc.click("#close-panel")
    # The best friend stays pink as a favorite. Only the light on it changes, to teal.
    def light(key):
        """The color, the place and the visibility of its light, and of the second one of a gift."""
        return pc.read(
            f"['::after', '::before'].map(part => getComputedStyle(document.querySelector('.mon[data-id={json.dumps(key)}]'), part))"
            ".filter(light => light.content !== 'none')"
            ".map(light => [light.backgroundColor, parseFloat(light.webkitMaskPosition), light.visibility])"
        )

    def favor(key, on):
        pc.click(f'.mon[data-id="{key}"]')
        pc.says("#pc-name", pc.name(key))
        pc.click("#favorite")
        pc.until(lambda: pc.tile(key)["favorite"], on, "card")
        pc.click("#close-panel")
        pc.point("#count")
        pc.js("document.activeElement.blur()")

    def at_rest(key):
        """Where its stripes stand still without animations. A plain light is out of sight there."""
        moving = light(key)
        pc.click("#still")
        pc.until(lights, [], "lights")
        still, (_, hidden, _) = light(key), light("mew")[0]
        places = [place for _, place, _ in still]
        assert hidden not in places and [(color, seen) for color, _, seen in still] == [(color, seen) for color, _, seen in moving]
        pc.click("#still")
        pc.until(lambda: pc.services.settings.get("gui.pc_disable_animations"), False, "setting")
        return places

    pink, pink_light = look("eevee"), light("eevee")[0][0]
    favor("eevee", True)
    assert (look("eevee"), pc.tile("eevee")["friend"]) == (pink, True)
    assert light("eevee")[0][0] not in (pink_light, light("mew")[0][0])
    assert in_step() == cards
    middle = at_rest("eevee")
    favor("eevee", False)

    # A gift stays purple, and gets a stripe for each of the two.
    def stripes():
        colors, _places, seen = zip(*light("lapras"))
        assert look("lapras") == purple and set(seen) == {"visible"}
        return colors

    def befriend(friendship):
        pc.save("lapras", friendship=friendship)
        pc.window.refresh_live_screen()
        pc.until(lambda: pc.tile("lapras")["friend"], friendship > 230, "best friend")

    def words(key):
        style = f"getComputedStyle(document.querySelector('.mon[data-id={json.dumps(key)}]'))"
        return pc.read(f"['--plate', '--text-bright', '--gift', '--gift-gold', '--reward'].map(name => {style}.getPropertyValue(name))")

    purple, friendship = look("lapras"), pc.saved("lapras")["friendship"]
    assert purple not in (card, pink, plain)
    own = stripes()
    favor("lapras", True)
    teal_stripe = stripes()
    assert in_step() == cards and at_rest("lapras") == middle
    befriend(999)
    both = stripes()
    assert in_step() == cards - {"eevee"}
    assert (inside("::before"), inside("::after")) == (cards - {"eevee"}, set())  # No hearts on the purple
    # They stay under the mouse and while it is open, and so do the words that fit the purple.
    resting = words("lapras")
    assert resting != words("mewtwo")
    pc.point('.mon[data-id="lapras"]')
    assert words("lapras") == resting and [seen for *_, seen in light("lapras")] == ["visible", "visible"]
    pc.click('.mon[data-id="lapras"]')
    pc.until(pc.chosen, "lapras", "chosen")
    pc.point("#pc-name")
    pc.js("document.activeElement.blur()")
    assert words("lapras") == resting and [seen for *_, seen in light("lapras")] == ["visible", "visible"]
    assert frame("lapras") == [blue, "2px"] and "lapras" in inside("::before")
    pc.click("#close-panel")
    pc.point("#count")
    pc.js("document.activeElement.blur()")
    # Without animations they are as far apart as before.
    first, second = at_rest("lapras")
    assert first - second == 36 and [(first + second) / 2] == middle
    favor("lapras", False)
    pink_stripe = stripes()
    assert in_step() == cards - {"eevee"} and at_rest("lapras") == middle
    befriend(friendship)
    assert stripes() == own and in_step() == cards
    assert len({*own, *teal_stripe, *pink_stripe}) == 3 and both == pink_stripe + teal_stripe
    pc.click("#next-box")
    pc.says("#box-number", "2")
    assert in_step() == set()
    pc.click("#previous-box")
    pc.says("#box-number", "1")
    assert in_step() == cards
    pc.click("#still")
    pc.until(lights, [], "lights")
    pc.click("#still")
    pc.until(lambda: pc.read("document.body.classList.contains('still')"), False, "switch")
    pc.until(lambda: pc.services.settings.get("gui.pc_disable_animations"), False, "setting")
    assert in_step() == cards
    # Another number of columns, with room for as many Pokémon
    pc.window.resize(1300, 900)
    pc.until(pc.room, 60, "tiles")
    in_step()
    pc.window.resize(1500, 700)
    pc.until(lambda: pc.read("getComputedStyle(document.querySelector('#box')).getPropertyValue('--columns').trim()"), "12", "columns")
    assert pc.room() == 60 and in_step() == cards


def favorite_and_name(pc):
    """The favorite button, a nickname, and back to the name of the species."""
    species = pc.name("mega")
    pc.click('.mon[data-id="mega"]')
    pc.says("#pc-name", species)
    pc.click("#favorite")
    pc.until(lambda: pc.tile("mega")["favorite"], True, "card")
    assert pc.saved("mega")["is_favorite"] and pc.all("#favorite", "aria-pressed") == ["true"]
    pc.press(Key.Key_Return)
    pc.until(lambda: pc.tile("mega")["favorite"], False, "card")
    assert not pc.saved("mega")["is_favorite"]

    def rename(text, expected):
        pc.click("#rename")
        pc.focused("nickname")
        assert pc.read("document.querySelector('#nickname').value") == pc.saved("mega")["nickname"]
        pc.press(Key.Key_Backspace)  # The old name is selected.
        pc.type(text)
        pc.press(Key.Key_Return)
        pc.says("#pc-name", expected or species)
        pc.until(lambda: pc.tile("mega")["name"], expected or species, "name on the tile")
        assert pc.saved("mega")["nickname"] == expected
        pc.gone()
        pc.focused("rename")

    rename("  Big   Red ", "Big Red")
    assert pc.text("#pc-number").startswith(species), "the panel lost the species"
    pc.click("#rename")
    pc.focused("nickname")
    pc.type("Other")
    pc.press(Key.Key_Escape)
    pc.gone()
    assert pc.saved("mega")["nickname"] == "Big Red" == pc.text("#pc-name")
    rename("", "")

    # The Pokémon in battle has its name at once.
    pc.open("active")
    pc.click("#rename")
    pc.focused("nickname")
    pc.type("Sparky")
    pc.click("#rename-dialog .primary")
    pc.says("#pc-name", "Sparky")
    assert pc.saved("active")["nickname"] == "Sparky" == pc.services.main_pokemon.nickname
    pc.save("active", nickname="")
    pc.services.main_pokemon.nickname = ""


def make_active(pc):
    """The one in battle can be neither traded nor released, and another takes over."""
    pc.open("active")
    before = pc.saved("active")
    assert pc.text("#make-active") == "In battle"
    for button in ("#make-active", "#trade", "#release"):
        assert pc.read(f"document.querySelector('{button}').disabled"), button
        pc.click(button)
    QTest.qWait(100)
    assert not pc.visible("dialog[open]") and pc.saved("active") == before
    pc.point("#release")
    pc.says("#tip", "It is in battle. Make another Pokémon active first.")

    pc.open("snorlax")
    pc.click("#make-active", "Make active")
    pc.says("#make-active", "In battle")
    pc.until(lambda: pc.read("document.querySelector('#release').disabled"), True)
    assert pc.services.main_pokemon.individual_id == "snorlax"
    record = pc.db.get_main_pokemon()
    assert (record["individual_id"], record["held_item"]) == ("snorlax", "leftovers")
    pc.activate("active")


def release(pc):
    """It asks. Then the Pokémon is gone, and its item and place on the team are free."""
    gone, total, lenses = "filler-14", len(pc.order()), pc.owned("scope-lens")
    name = pc.name(gone)
    pc.save(gone, held_item="scope-lens")
    pc.db.save_team([{"individual_id": key} for key in ("active", gone, "ember")])
    pc.open(gone)
    pc.click("#release")
    pc.says("#confirm-title", f"Release {name}?")
    assert pc.text("#confirm-text") == "It leaves for good. Your bag gets its Scope Lens back."
    pc.focused("Cancel")  # Enter again doesn't release it.
    pc.press(Key.Key_Return)
    pc.gone("#confirm")
    pc.focused("release")
    assert pc.saved(gone)
    pc.press(Key.Key_Return, Key.Key_Right)
    pc.focused("confirm-ok")
    pc.press(Key.Key_Return)
    pc.shows("#panel", False)
    pc.says("#toast.visible", f"{name} was released. Scope Lens is back in your bag.")
    pc.says("#count", f"0 of {total - 1} Pokémon")
    assert pc.saved(gone) is None and pc.owned("scope-lens") == lenses + 1
    assert [str(slot["individual_id"]) for slot in pc.db.get_team()] == ["active", "ember"]
    history = "SELECT COUNT(*) FROM pokemon_history WHERE individual_id = ?"
    assert pc.db.execute(history, (gone,)).fetchone()[0] == 1
    pc.click("#clear-filters")
    pc.box(pc.order()[: pc.room()])


def trade(pc):
    """Two codes, two passwords and one question, and the Pokémon from the code is there."""
    from Ankimon.functions import trading

    def claim(**fields):
        """What the save knows about the gift besides its Pokémon."""
        db, key = pc.services.db, "gift-claim:probe"
        db.execute("DELETE FROM pokemon_history WHERE individual_id = ?", (key,))
        db.execute("INSERT INTO pokemon_history (individual_id, data) VALUES (?, ?)",
                   (key, db._obfuscate({"individual_id": key, **fields})))
        db._get_connection().commit()

    clipboard = QApplication.clipboard()
    pop_up = "#trade-dialog[open]"

    def paste(text):
        clipboard.setText(text)
        pc.press(Key.Key_V, modifier=Qt.KeyboardModifier.ControlModifier)

    def at(step):
        pc.until(lambda: pc.read("document.querySelector('#trade-dialog > .px-box').dataset.step"), step, "step")

    # No other part looks at a Heracross. From now on, the player has met it.
    partner = {**pc.saved("riolu"), "id": 214, "level": 41, "gender": "F", "shiny": True, "attacks": ["aurasphere"]}
    theirs = trading.trade_code(partner)
    before = pc.saved("tangela")
    pc.save("tangela", held_item="leftovers", nickname="<b>Vines</b>")
    leftovers = pc.owned("leftovers")
    pc.window.refresh_live_screen()
    pc.open("tangela")
    pc.says("#trade", "Trade")
    pc.click("#trade")
    pc.shows(pop_up)
    # What isn't a code changes nothing, and the page says what is wrong with it.
    paste("hello")
    pc.says(".trade-say", "That isn't a trade code.")
    pc.says("#trade-title", "Swap codes with your partner")
    pc.click('[data-key="copy-code"]')
    pc.until(lambda: clipboard.text()[:8], "-200,114", "own code")
    mine = clipboard.text()
    pc.says('[data-key="copy-code"]', "Copied")
    paste(mine)
    pc.says(".trade-say", "This is your own code. Paste the one from your partner.")
    QTest.qWait(800)
    paste(f"here you go: `{theirs}`")
    at("passwords")
    pc.says(".trade-side:last-child .px-shiny", "Heracross")
    own, needed = trading.passwords(trading.read_code(mine), trading.read_code(theirs))
    pc.click('[data-key="copy-password"]')
    pc.until(clipboard.text, own, "own password")

    # The partner can take a day to answer. The Pokémon goes on growing meanwhile.
    pc.press(Key.Key_Escape)
    pc.gone()
    pc.save("tangela", level=60)
    pc.window.refresh_live_screen()
    pc.says("#pc-level", "60")
    pc.says("#trade", "Trading")
    pc.click("#trade")
    pc.shows(pop_up)
    at("passwords")
    paste(own)
    pc.says(".trade-say", "This is your own password. Paste the one from your partner.")
    paste(needed)
    at("ask")
    pc.says("#trade-title", "Trade <b>Vines</b> away for good?")
    pc.says(".trade-item", "You keep Leftovers")
    # Too soon to be an answer, as after a double click, also when the question comes again
    for again in (False, True):
        if again:
            pc.press(Key.Key_Escape)
            pc.gone()
            pc.click("#trade")
            pc.shows(pop_up)
        pc.press(Key.Key_Return)
        QTest.qWait(450)
        assert pc.saved("tangela"), "It was traded without a yes."
    pc.press(Key.Key_Return)
    # An ending plays over the whole window, and a key skips to its last picture.
    pc.until(lambda: pc.read("TradeShow.state?.phase ?? null"), "play", "the ending")
    pc.shows(".trade-layer")
    pc.press(Key.Key_Space)
    at("done")
    pc.focused("Done")
    pc.shows(".trade-landed img")
    pc.press(Key.Key_Return)
    pc.gone()
    assert not pc.visible(".trade-layer, .trade-landed")
    pc.says("#pc-name .px-shiny", "Heracross")
    pc.says("#pc-level", "41")
    assert pc.saved("tangela") is None and pc.owned("leftovers") == leftovers + 1
    new = next(p["individual_id"] for p in pc.db.get_all_pokemon() if p["id"] == 214)
    pc.until(pc.chosen, new, "chosen")
    # Other parts look at the old one.
    pc.db.delete_pokemon(new)
    pc.db.save_pokemon(before)

    # A player who closes the pop-up during the ending has the new one, too, and hears about it.
    # This one was trained with Bottle Caps (#1583), which the new owner keeps.
    theirs = trading.trade_code({**partner, "hyper_trained": ["atk", "spe"]})
    pc.window.refresh_live_screen()
    pc.open("tangela")
    pc.click("#trade")
    pc.shows(pop_up)
    paste(theirs)
    pc.until(lambda: pc.all(".trade-side .trade-note"), ["It keeps the 2 stats that Bottle Caps trained."], "the training")
    pc.picture("trade-trained")
    pc.click('[data-key="copy-code"]')
    at("passwords")
    mine = clipboard.text()
    pc.click('[data-key="copy-password"]')
    pc.until(clipboard.text, trading.passwords(trading.read_code(mine), trading.read_code(theirs))[0], "own password")
    # What changed since the code was copied is neither its name nor its level.
    pc.save("tangela", attacks=before["attacks"][:1])
    paste(trading.passwords(trading.read_code(theirs), trading.read_code(mine))[0])
    at("ask")
    pc.says(".trade-say:not(.trade-item)", f"Your partner gets {pc.name('tangela')} as it was when you copied the code.")
    pc.picture("trade-trained-question")
    QTest.qWait(450)
    pc.press(Key.Key_Return)
    pc.until(lambda: pc.read("TradeShow.state?.phase ?? null"), "play", "the next ending")
    pc.press(Key.Key_Escape)
    pc.gone()
    pc.says("#toast.visible", "Heracross is yours now. Everstone is back in your bag.")
    pc.says("#pc-name .px-shiny", "Heracross")
    assert not pc.visible(".trade-layer, .trade-landed") and pc.saved("tangela") is None
    new = next(p for p in pc.db.get_all_pokemon() if p["id"] == 214)
    assert new["hyper_trained"] == ["atk", "spe"]
    pc.db.delete_pokemon(new["individual_id"])
    pc.db.save_pokemon(before)
    QTest.qWait(500)  # The message stays for longer than shows() waits.
    pc.shows("#toast.visible", False)

    # A gift is traded like any other, as long as the giver doesn't mind.
    pc.open("filler-15")
    pc.save("filler-15", gift_id="probe", gift_from=HTML_NAME)
    claim(gift_tradable=True)
    pc.window.refresh_live_screen()
    pc.says("#pc-name .px-gift", pc.name("filler-15"))
    assert pc.read("document.querySelector('#trade').ariaDisabled") == "false"
    pc.click("#trade")
    pc.shows(pop_up)
    pc.press(Key.Key_Escape)
    pc.gone()

    # If they do, it stays: the button is off and says why, also to the keyboard. Its name
    # is purple, and the name of the giver is plain text.
    claim(gift_tradable=False)
    pc.window.refresh_live_screen()
    pc.until(lambda: pc.read("document.querySelector('#trade').ariaDisabled"), "true", "trade")
    name = pc.name("filler-15")
    pc.says("#pc-name .px-gift:not(.px-shiny)", name)
    assert pc.read("document.querySelector('#pc-name .sr-only').textContent") == "Gift "
    pc.says('.mon[data-id="filler-15"] .px-gift', name)
    assert pc.tile("filler-15")["gift"]
    assert pc.read("document.querySelector('#trade').ariaDisabled") == "true"
    assert not pc.read("document.querySelector('#release').disabled")
    why = f"{HTML_NAME} gave you this one to keep, so it can't be traded."
    pc.point("#trade")
    pc.says("#tip", why)
    pc.point("#pc-name")
    pc.shows("#tip", False)
    pc.read("document.querySelector('#rename').focus()")
    pc.press(Key.Key_Right)
    pc.focused("trade")
    pc.says("#tip", why)
    pc.shows("#tip")
    pc.press(Key.Key_Return)
    pc.click("#trade")
    QTest.qWait(200)
    assert not pc.visible(pop_up) and not pc.visible("#toast.visible")
    # Who gave it is in the place of when it was caught. Its ID can be copied.
    pc.click("#panel-tabs .px-tab", "About")
    facts = dict(zip(pc.all(".facts dt"), pc.all(".facts dd")))
    assert "Caught" not in facts and facts["Gift from"] == HTML_NAME, facts
    assert facts["Gift ID"] == "probe"
    QApplication.clipboard().clear()
    pc.read("document.querySelector('.gift-id button').focus()")
    pc.press(Key.Key_Return)
    pc.says("#toast.visible", "The gift ID is copied.")
    assert QApplication.clipboard().text() == "probe"
    pc.focused("gift-id")
    # Its note has a tab, which other Pokémon and a gift without a note don't have.
    assert "Note" not in pc.all("#panel-tabs .px-tab")
    note = "<b>Thanks</b> for the sync bug!"
    claim(gift_note=note, gift_tradable=False)
    pc.window.refresh_live_screen()
    pc.says('#panel-tabs [data-tab="note"]:not(.hidden)', "Note")
    pc.read("document.querySelector('#panel-tabs [data-tab=about]').focus()")
    pc.press(Key.Key_Right)
    pc.focused("Note")
    pc.says("#panel .entry", f"{note}From {HTML_NAME}")
    tabs = "(t => t.scrollWidth - t.clientWidth)(document.querySelector('#panel-tabs'))"
    for size in ((1102, 720), *SIZES[1:], SIZES[0]):
        pc.window.resize(*size)
        pc.until(lambda: pc.read("[innerWidth, innerHeight].join()"), "%d,%d" % size, "the size")
        assert pc.read(tabs) <= 0, f"the tabs don't fit at {size}"
    pc.open("filler-16")
    pc.says('#panel-tabs [aria-current="true"]', "Moves")
    assert "Note" not in pc.all("#panel-tabs .px-tab")
    pc.open("filler-15")
    pc.click("#panel-tabs .px-tab", "Moves")
    pc.click("#release")
    pc.says("#confirm-title .px-gift", name)
    pc.press(Key.Key_Escape)
    pc.gone("#confirm")
    pc.activate("filler-15")
    saved, main = pc.saved("filler-15"), pc.services.main_pokemon
    assert (saved["gift_id"], saved["gift_from"]) == ("probe", HTML_NAME)
    assert (main.gift_id, main.gift_from) == ("probe", HTML_NAME)
    pc.activate("active")
    assert main.gift_id is main.gift_from is None and "gift_id" not in pc.saved("active")


def endings(pc):
    """Every show at the end of a trade, from its first picture to a while after its last."""
    folder = pathlib.Path(__file__).resolve().parents[2] / "src/Ankimon/ankimon_pc_web/trade_shows"
    names = sorted(file.stem for file in folder.glob("*.js") if file.stem != "engine")
    layers = "document.querySelectorAll('.trade-layer')"
    phase = "TradeShow.state?.phase ?? null"
    pc.open("tangela")
    pc.click("#trade")
    pc.shows("#trade-dialog[open]")
    # The probe turns the clock. Two sizes and colors stand in for the Pokémon: CI has no sprites.
    pc.read("""(() => {
        const guest = (name, type, width, height, color) => {
            const canvas = Object.assign(document.createElement('canvas'), {width: 96, height: 96}), pen = canvas.getContext('2d');
            pen.fillStyle = color;
            pen.fillRect(48 - width / 2, 90 - height, width, height);
            return {name, shiny: false, types: [{t: type, n: type}], picture: canvas.toDataURL()};
        };
        const view = {mine: guest('Large', 'fire', 90, 84, '#d86a2a'), theirs: guest('Small', 'grass', 24, 30, '#5fb04a')};
        TradeShow.byHand = true;
        window.painted = (layer) => layer.toDataURL()
            !== Object.assign(document.createElement('canvas'), {width: layer.width, height: layer.height}).toDataURL();
        window.film = async (name) => {
            window.landed = null;
            await TradeShow.fetch(name);
            const show = TradeShow.shows[name];
            if (show.rate > 24) show.rate = 12;  // What a moving show paints depends on the time alone, so fewer will do.
            TradeShow.play(name, {
                view, popUp: document.getElementById('trade-dialog'), typeColor: (type) => `var(--type-${type})`,
                land: (x, y) => { window.landed = [x, y]; }, sprite: async () => view.theirs.picture,
            });
        };
        return true;
    })()""")
    looks = ((SIZES[1], "dark", False), (SIZES[2], "light", True))
    for (width, height), theme, hidden in looks:
        pc.window.resize(width, height)
        pc.until(lambda: pc.read("innerWidth"), width, "the size")
        pc.read(f"document.documentElement.dataset.theme = '{theme}'")
        pc.read(f"document.body.classList.toggle('ankimon-sprites-hidden', {json.dumps(hidden)})")
        for name in names:
            where = f"{name}, {theme}"
            pc.read(f"film('{name}') && 0")
            pc.until(lambda: pc.read(phase), "play", where)
            for ms in range(1000, 8000, 1000):  # In parts, as one long script would block the page
                pc.read(f"TradeShow.turn('play', {ms}) && 0")
            after = pc.read(f"TradeShow.shows['{name}'].rest ? 'rest' : 'over'")
            assert pc.read(phase) == after, f"{where}: it doesn't end"
            x, y = pc.read("window.landed")
            assert abs(x - width / 2) <= 8 and height / 2 < y < height, f"{where}: it ends at {x}, {y}"
            assert pc.read(f"[...{layers}].some(painted)"), f"{where}: nothing to see"
            pc.read("TradeShow.turn('rest', 4000) && 0")
            assert pc.read(phase) == after, f"{where}: it stops"
            if name == "seasons":  # In another window, its last picture is made again.
                pc.window.resize(*SIZES[0])
                wide = f"(({layers}[0]?.clientWidth ?? 0) - innerWidth) >> 2"
                pc.until(lambda: (pc.read("innerWidth"), pc.read(wide)), (SIZES[0][0], 0), "the new size")
                pc.window.resize(width, height)
                pc.until(lambda: (pc.read("innerWidth"), pc.read(wide)), (width, 0), "the old size")
            pc.read("TradeShow.end()")
            assert pc.read(f"{layers}.length") == 0, f"{where}: it leaves something"
    pc.read("TradeShow.byHand = false")


def level_lock(pc):
    """A gift that waits for a trainer level can be traded, but not made active (#1435)."""
    why = "Locked until your trainer level is 50. You are at 49."
    lines = why.replace(". ", ".\n")  # A line for each sentence
    pc.save("mew", is_favorite=True, gift_id="locked", gift_from="Oura", unlock_level=50)
    settings, level = pc.services.settings, pc.services.settings.get("trainer.level")
    settings.set("trainer.level", 49)
    off = "['ariaDisabled', 'className'].map(key => document.querySelector('#make-active')[key])"
    try:
        pc.load()
        pc.open("mew")
        pc.until(lambda: pc.read(off), ["true", "px-button"], "Make active")
        assert pc.tile("mew")["marks"] == [why], pc.tile("mew")["marks"]
        assert pc.read("document.querySelector('.mon[data-id=mew]').dataset.tip").startswith(lines)
        assert pc.read("document.querySelector('#trade').ariaDisabled") == "false"
        # Chains over both pictures, and the trainer level in the place of the XP
        chained = "[...document.querySelectorAll('.px-chains')].filter(e => e.checkVisibility()).map(e => e.closest('.mon')?.dataset.id ?? 'details')"
        assert pc.read(chained) == ["mew", "details"], pc.read(chained)
        assert [*pc.all("#pc-lock span"), pc.text("#lock-now")] == ["Lv 1", "Your trainer level", "Lv 50", "You are at 49"], pc.all("#pc-lock p")
        assert pc.read("document.querySelector('#pc-lock').style.getPropertyValue('--level')").startswith("97.9")
        assert not pc.visible("#pc-xp") and pc.text("#pc-level") == "50"
        # Pointing at it says nothing. A click does at once, and so does Enter.
        pc.point("#make-active")
        QTest.qWait(1300)
        pc.shows("#tip", False)
        pc.click("#make-active")
        assert pc.text("#tip") == lines, pc.text("#tip")
        pc.picture("level-lock")
        pc.point("#pc-name")
        pc.shows("#tip", False)
        pc.point("#make-active")
        QTest.qWait(1300)
        pc.shows("#tip", False)
        pc.read("document.querySelector('#rename').focus()")
        pc.read("document.querySelector('#make-active').focus()")
        pc.shows("#tip", False)
        pc.press(Key.Key_Return)
        pc.says("#tip", lines)
        assert pc.read("document.querySelector('#make-active').ariaDescription ?? document.querySelector('#make-active').getAttribute('aria-description')") == why
        # Nothing sticks out of its tile, or the box could scroll with it in the last column.
        assert pc.read("(tile => tile.scrollWidth - tile.clientWidth)(document.querySelector('.mon[data-id=mew]'))") == 0
        for size in (*SIZES[1:], SIZES[0]):
            pc.window.resize(*size)
            pc.until(lambda size=size: pc.read("[innerWidth, innerHeight]"), list(size), "window size")
            pc.settle()
            if not pc.visible("#panel"):  # A narrow window goes back to the box.
                pc.click('.mon[data-id="mew"]')
                pc.shows("#panel")
            for tab in ("Stats", "Moves"):
                pc.click("#panel-tabs .px-tab", tab)
                pc.says('#panel-tabs [aria-current="true"]', tab)
                assert not pc.problems(), (size, tab, pc.problems())
        # None of that makes it active, and neither does the menu.
        pc.click('.mon[data-id="mew"]', button=RIGHT)
        pc.shows("#menu")
        assert pc.all("#menu button")[0] == "Remove from favorites", pc.all("#menu button")
        pc.press(Key.Key_Escape)
        assert str(pc.db.get_main_pokemon()["individual_id"]) == "active"

        # It stops shaking when the player opens another one.
        pc.click("#make-active")
        moved = "document.querySelector('#pc-sprite').style.translate"
        pc.until(lambda: bool(pc.read(moved)), True, "the chains shake")
        pc.js("""document.querySelector('.mon[data-id="mewtwo"]').click()""")
        pc.says("#pc-name", pc.name("mewtwo"))
        late = [pc.read(moved) for _ in range(12) if QTest.qWait(40) is None]
        assert not any(late), late
        pc.click('.mon[data-id="mew"]')
        pc.says("#pc-name", pc.name("mew"))

        # A new trainer level shows in the open window.
        settings.set("trainer.level", 50)
        pc.window.refresh_live_screen()
        pc.until(lambda: pc.read(off), ["false", "px-button primary"], "Make active")
        assert not pc.read(chained) and not pc.visible("#pc-lock")
        assert " XP to Lv " in pc.text("#pc-xp p"), pc.text("#pc-xp p")
        assert pc.tile("mew")["marks"] == [], pc.tile("mew")["marks"]
        pc.activate("mew")
        assert pc.saved("mew")["unlock_level"] == 50
        pc.activate("active")
    finally:
        settings.set("trainer.level", level)


# The name of each evolution, and what it needs with a "+" for what is met
ROUTES = """[...document.querySelectorAll('.evo')].map(row => [
    row.querySelector('.px-unknown')?.ariaLabel || row.querySelector('b').textContent,
    [...row.querySelectorAll('.words > span')].map(need => (need.querySelector('.tick') ? '+' : '') + need.textContent),
])"""
# What the wide button says, and "blue", "grey" or "plain"
EVOLVE = """(button => button.getClientRects().length ? [button.firstElementChild.textContent, button.lastElementChild.textContent,
    button.matches('.primary') ? 'blue' : button.ariaDisabled === 'true' ? 'grey' : 'plain'] : null)(document.querySelector('#evolve'))"""


def evolution(pc):
    """Marks, the evolution tree, the wide button and its pop-up, and the evolution window."""
    from PyQt6.QtWidgets import QPushButton

    from Ankimon.singletons import get_evo_window

    db, window = pc.services.db, get_evo_window()

    def look(key, mark, routes, button, ready=False):
        pc.open(key, "Evolution")
        marks = [words for words in pc.tile(key)["marks"] if "evolve" in words]
        assert marks == ([mark] if mark else []), marks
        assert pc.visible("#panel-tabs .px-alert") == ready
        found = pc.read(ROUTES)
        assert found[: len(routes)] == routes, found
        pc.until(lambda: pc.read(EVOLVE), button, f"the button of {key}")
        blue = pc.all("#panel .px-button.primary:not(.hidden)")
        assert len(blue) == 1, blue

    def links():
        """How many of the lines are solid and dashed, and how many have a spark."""
        return pc.read(
            "['.px-path.met', '.px-path:not(.met)', '.px-spark'].map(kind => document.querySelectorAll(`#panel ${kind}`).length)"
        )

    def picked():
        return pc.read("[...document.querySelectorAll('#panel .evo.chosen[aria-pressed=\"true\"]')].map(e => Number(e.dataset.species))")

    def row(species):
        return f'#panel .evo[data-species="{species}"]'

    def answer(text):
        """Click a button in the evolution window, once that asks."""
        found = []

        def asked():
            found[:] = [b for b in window.findChildren(QPushButton) if b.isVisible() and b.text() == text]
            return window.isVisible() and found

        assert _wait_until(asked, 5), "the evolution window did not open"
        with quiet():
            QTest.mouseClick(found[0], LEFT)

    def evolves(key, target, name):
        """The evolution window is open. Say yes."""
        assert _wait_until(window.isVisible, 5), "the evolution window did not open"
        assert pc.saved(key)["id"] != target, "it evolved before the player said yes"
        answer("Evolve Pokémon")
        pc.until(lambda: pc.saved(key)["id"], target, "saved species")
        window.close()
        # The page follows by itself, or a second click would evolve it again.
        pc.says("#pc-name", name)

    assert pc.read("document.querySelector('#clock').textContent") == "Night, 21:22"
    look("tangela", None, [], ["Evolve", "Needs to know Ancient Power", "grey"])
    assert pc.text("#panel .note") == "It holds an Everstone, so it won't evolve."
    assert links() == [0, 1, 0]
    # Nobody has met these yet, so they have no name.
    look("riolu", "Ready to evolve during the day.", [["Unknown", ["+160 friendship", "During the day"]]],
         ["Evolve", "Only during the day", "grey"])
    assert picked() == [], "there is nothing to pick from"
    look("eevee", "Ready to evolve.", [
        ["Unknown", ["+160 friendship", "+At night"]],
        ["Unknown", ["+Water Stone"]],
        ["Unknown", ["+160 friendship", "During the day"]],
        ["Unknown", ["+160 friendship", "A Fairy-type move"]],
        ["Unknown", ["Thunder Stone"]],
    ], ["Evolve", "2 are possible now", "blue"], ready=True)
    assert links()[2] == 2, "the one that is ready, and the one whose stone is in the bag"
    assert pc.tile("eevee")["friend"]
    assert pc.all('.mon[data-id="eevee"]', "data-tip") == ["Your best friend: nobody has more friendship."]

    # The button is about the one that is picked. A second click gives it back.
    for species, button in ((134, ["Evolve", "Uses your Water Stone", "blue"]), (196, ["Evolve", "Only during the day", "grey"])):
        pc.click(row(species))
        pc.until(picked, [species], "the picked evolution")
        assert pc.read(EVOLVE) == button, pc.read(EVOLVE)
    pc.click("#evolve")
    QTest.qWait(150)
    assert not window.isVisible() and not pc.visible("dialog[open]"), "a grey button did something"
    pc.click(row(196))
    pc.until(picked, [], "the picked evolution")
    # What is missing stands out against what is done.
    shades = pc.read("""['.words > .done', '.words > span:not(.done)'].map(kind => {
        const [r, g, b] = getComputedStyle(document.querySelector(`#panel .evo ${kind}`)).color.match(/\\d+/g).map(Number);
        return (r + g + b) / 3; })""")
    assert shades[1] - shades[0] > 90, shades

    # With several possible ones, a pop-up asks. It has them all, and says what is missing.
    pc.click("#evolve")
    pc.shows("#evolution-picker")
    assert pc.text("#evolution-title") == "What should Eevee become?"
    tiles = pc.read("""[...document.querySelectorAll('.evo-choice')].map(e => [Number(e.dataset.choice),
        e.querySelector(':scope > span').textContent, e.ariaDisabled === 'true'])""")
    assert tiles[:3] == [[197, "Ready to evolve", False], [134, "Uses your Water Stone", False], [196, "Only during the day", True]], tiles
    assert len(tiles) == 8 and all(off for *_, off in tiles[2:]), tiles
    pc.picture("evolve-pop-up")
    pc.click('.evo-choice[data-choice="196"]')
    QTest.qWait(150)
    assert pc.visible("#evolution-picker") and not window.isVisible(), "a grey tile did something"
    pc.press(Key.Key_Escape)
    pc.gone()
    pc.click("#evolve")
    pc.shows("#evolution-picker")
    pc.click('.evo-choice[data-choice="134"]')
    pc.gone()
    answer("Cancel Evolution")
    pc.until(window.isVisible, False, "the evolution window")
    pc.until(picked, [134], "what was picked in the pop-up")
    assert pc.saved("eevee")["id"] == 133 and pc.owned("water-stone") == 1

    # The keyboard gets everywhere, too.
    pc.js("document.querySelector('[data-tab=\"evolution\"]').focus()")
    pc.press(Key.Key_Down)
    pc.press(Key.Key_Return)
    pc.until(picked, [197], "picked with the keyboard")

    # A tree. The stages before this one show when there is room for them.
    stages = "#panel .evo-stage b"
    pc.save("filler-156", level=36)
    pc.load()
    look("filler-156", "Ready to evolve.", [
        ["Typhlosion", ["+Lv 36"]],
        ["Unknown", ["+Lv 36", "Switch Active region to Hisui to find out"]],
    ], ["Evolve into Typhlosion", "Ready to evolve", "blue"], ready=True)
    assert picked() == [157], "the only one that is possible"
    pc.click("#panel .evo:last-child")
    pc.until(lambda: pc.read(EVOLVE), ["Evolve", "Switch Active region to Hisui", "grey"], "the button")
    pc.window.resize(1180, 940)
    pc.until(lambda: pc.all(stages), ["Cyndaquil", "Quilava"], "the whole family")
    assert links() == [3, 1, 2]
    pc.window.resize(*SIZES[0])

    def fits(sizes, *keys):
        """Tiles grow with the window, but never into each other."""
        for size in sizes:
            pc.window.resize(*size)
            pc.until(lambda size=size: pc.read("[innerWidth, innerHeight]"), list(size), "window size")
            pc.settle()
            for key in keys:
                if pc.visible("#close-panel"):
                    pc.click("#close-panel")
                pc.open(key, "Evolution")
                pc.until(lambda: pc.js(PROBLEMS), [], f"{key} at {size}")
                pc.picture(f"{size[0]}x{size[1]}-evolve-{key}")
        pc.window.resize(*SIZES[0])
        pc.until(lambda: pc.read("[innerWidth, innerHeight]"), list(SIZES[0]), "window size")

    fits(((1180, 820), (1180, 1000), (840, 900)), "applin", "tyrogue")
    for item in ("tart-apple", "sweet-apple", "syrupy-apple"):
        db.add_item(item, 1)
    pc.load()
    fits(((1180, 1000), *SIZES), "applin", "eevee")
    pc.open("applin", "Evolution")
    assert pc.read(EVOLVE) == ["Evolve", "3 are possible now", "blue"]
    # The pop-up is as wide as it needs to be, and fits in a small window.
    for size in SIZES:
        pc.window.resize(*size)
        pc.until(lambda size=size: pc.read("[innerWidth, innerHeight]"), list(size), "window size")
        pc.settle()
        for key in ("applin", "eevee"):
            if pc.visible("#close-panel"):
                pc.click("#close-panel")
            pc.open(key, "Evolution")
            pc.click("#evolve")
            pc.shows("#evolution-picker")
            pc.until(lambda: pc.js(PROBLEMS), [], f"the pop-up of {key} at {size}")
            pc.picture(f"{size[0]}x{size[1]}-pop-up-{key}")
            pc.press(Key.Key_Escape)
            pc.gone()
    pc.window.resize(*SIZES[0])
    pc.until(lambda: pc.read("[innerWidth, innerHeight]"), list(SIZES[0]), "window size")
    for item in ("tart-apple", "sweet-apple", "syrupy-apple"):
        db.update_item_quantity(item, -1)
    pc.load()

    # Only the region is left. The button opens the setting, and then it can evolve.
    needs = ["+Psyshield Bash hits: 20/20", "Switch Active region to Hisui to find out"]
    switch = ["Switch region", "Switch Active region to Hisui", "plain"]
    look("stantler", None, [["Unknown", needs]], switch)
    pc.click("#evolve")
    page = pc.window.webview_settings.page()
    chosen = "document.querySelector('.setting-row.current')?.dataset.key"
    assert _wait_until(lambda: _run_javascript(page, chosen) == "misc.active_region", 8), "the setting is not chosen"
    assert _run_javascript(page, "document.activeElement.textContent") == "Active region"
    pc.services.settings.set("misc.active_region", "hisui")
    pc.window.load_screen("pc")
    pc.until(lambda: pc.read(EVOLVE), ["Evolve", "Ready to evolve", "blue"], "the button in Hisui")
    pc.services.settings.set("misc.active_region", None)
    pc.window.load_screen("pc")
    pc.until(lambda: pc.read(EVOLVE), switch, "the button in no region")

    look("golbat", "Ready to evolve.", [["Unknown", ["+160 friendship"]]], ["Evolve", "Ready to evolve", "blue"], ready=True)
    pc.js("document.querySelector('#evolve').focus()")
    pc.press(Key.Key_Return)
    evolves("golbat", 169, "Crobat")
    assert "Evolution" not in pc.all("#panel-tabs .px-tab")
    pc.until(lambda: pc.read("document.activeElement.dataset.tab ?? null"), "moves", "the tab that has the focus now")
    assert pc.read(EVOLVE) is None, "the button stayed"

    # With an item. A yes uses it up, and a no changes nothing.
    pc.save("feebas", shiny=True)
    pc.load()
    look("feebas", None, [["Unknown", ["Prism Scale"]]], ["Evolve", "You have no Prism Scale", "grey"])
    db.add_item("prism-scale", 1)
    pc.load()
    look("feebas", None, [["Unknown", ["+Prism Scale"]]], ["Evolve", "Uses your Prism Scale", "blue"])
    assert links() == [1, 0, 1]
    before = pc.saved("feebas")
    pc.click("#evolve")
    answer("Cancel Evolution")
    pc.until(window.isVisible, False, "the evolution window")
    assert pc.saved("feebas") == before and pc.owned("prism-scale") == 1
    pc.click("#evolve")
    evolves("feebas", 350, "Milotic")
    assert pc.saved("feebas")["shiny"] is True and pc.owned("prism-scale") == 0


def under_arrow(pc):
    """Which part of the day the disc has at the top, and at its left and right edge."""
    parts = {"day": ("2c78cf", "4796e3", "74b9f2"), "evening": ("70406f", "c3605f", "f0a262"),
             "night": ("0a1030", "121b47", "1e2e69")}  # fmt: skip
    found = pc.js("""
        const canvas = document.querySelector('#sky canvas');
        const [radius, height] = [canvas.width / 2, canvas.height];
        const copy = Object.assign(document.createElement('canvas'), {width: canvas.width, height});
        const pen = copy.getContext('2d', {willReadFrequently: true});
        pen.drawImage(canvas, 0, 0);
        return [[0, 0.88], [-0.76, 0.58], [0.76, 0.58]].map(([across, up]) => {
            const [x, y] = [radius + across * radius, height - up * radius].map(Math.round);
            const {data} = pen.getImageData(x - 2, y - 2, 5, 5);
            return Array.from({length: 25}, (_, i) => [...data.slice(4 * i, 4 * i + 3)].map(n => n.toString(16).padStart(2, '0')).join(''));
        });
    """)
    return [max(parts, key=lambda part: sum(color in parts[part] for color in patch)) for patch in found]


def day_and_night(pc):
    """The clock decides what is ready, and the disc has the right hours under its arrow."""
    for hour, minute, words, *shown in (
        (9, 5, "Day, 09:05", "day", "day", "night"), (12, 0, "Day, 12:00", "day", "day", "day"),
        (17, 30, "Evening, 17:30", "evening", "night", "day"), (21, 22, "Night, 21:22", "night", "night", "evening"),
        (0, 0, "Night, 00:00", "night", "night", "night"), (3, 0, "Night, 03:00", "night", "day", "night"),
    ):  # fmt: skip
        pc.now = datetime(2026, 12, 24, hour, minute)
        pc.load()
        pc.until(lambda: pc.read("document.querySelector('#clock').textContent"), words, "time")
        assert under_arrow(pc) == shown, (words, under_arrow(pc))
    pc.now = DAY
    pc.load()
    pc.open("riolu")
    by_day = pc.tile("riolu")["marks"]
    pc.now = NIGHT
    # Evolutions by level can depend on the time also without the ones by friendship.
    pc.services.settings.set("evolution.friendship_time_enabled", False)
    pc.load()
    pc.open("riolu")
    without = pc.visible("#clock"), pc.tile("riolu")["marks"]
    pc.services.settings.set("evolution.friendship_time_enabled", True)
    assert by_day == ["Ready to evolve."], by_day
    assert without == (True, []), without


# ---------------- Parts: the page as a whole ----------------
def details(pc):
    """The head, the stats and the facts, against what is saved."""
    from Ankimon.functions.pokemon_functions import find_experience_for_level

    record = pc.saved("ember")
    pc.open("ember")
    assert pc.all("#pc-number span") == ["Charizard", "No. 006"]
    assert pc.all("#pc-types .px-type") == ["Fire", "Flying"]
    assert pc.all("#pc-name .gender", "aria-label") == ["Male"] and pc.visible("#pc-name .px-shiny")
    assert (pc.text("#pc-level"), pc.text("#pc-cp")) == ("38", f"{cp(record):,}")
    need = find_experience_for_level(record["growth_rate"], 38, True) - record["xp"]
    assert pc.text("#pc-xp p") == f"{need:,} XP to Lv 39"
    assert pc.all("#panel-tabs .px-tab") == ["Moves", "Stats", "About"]  # A final form

    pc.click("#panel-tabs .px-tab", "Stats")
    chart(pc, record)
    pc.focused("chart-choice")
    pc.press(Key.Key_Up)
    pc.focused("Stats")

    pc.press(Key.Key_Right)
    pc.focused("About")
    facts = dict(zip(pc.all(".facts dt"), pc.all(".facts dd")))
    assert facts == {
        "Nature": "Adamant", "Ability": "Blaze", "Friendship": "140", "Defeated": "212",
        "Caught": "8 hours ago",
    }, facts
    assert len(pc.all("#panel .entry")[0]) > 20
    book = "[...document.fonts].some(face => face.family.includes('Pixel UI Book') && face.status === 'loaded')"
    pc.until(lambda: pc.read(book), True, "the font of the entry")
    tips = pc.all(".facts [data-tip]", "data-tip")
    assert len(tips) == 2 and "Fire-type" in tips[0] and tips[1].startswith("Caught on "), tips
    # The keyboard reads a long tab to its end.
    pc.window.resize(*SIZES[1])
    pc.press(Key.Key_Down, Key.Key_Down, Key.Key_Down, Key.Key_Down, Key.Key_Down)
    end = "(b => b.scrollHeight - b.clientHeight - b.scrollTop)(document.querySelector('#panel-body'))"
    pc.until(lambda: pc.read(end) <= 1, True, "the end of the tab")
    pc.window.resize(*SIZES[0])
    # The next Pokémon opens at the same tab.
    pc.open("lapras")
    assert pc.all("#pc-number span") == ["No. 131"] and pc.visible(".facts")


def chart(pc, record):
    """The chart has the numbers of the record, and the arrows change what it shows."""

    def shows(name, numbers, total, marks=(), best=()):
        pc.says("#chart-choice", name)
        found = pc.js("""
            const box = document.querySelector('#stat-chart');
            const words = (what) => [...box.querySelectorAll(what)].map(e => e.textContent.trim());
            const arrows = [...box.querySelectorAll('path')].map(e => [e.getAttribute('class'), e.dataset.tip]);
            return {stats: words('text'), total: words('.total')[0] ?? null, arrows, best: words('.best'),
                    label: box.querySelector('svg').getAttribute('aria-label')};
        """)
        assert found["stats"] == [f"{stat}{' ' * (stat in ('HP', 'Speed'))}{n}" for stat, n in numbers], found
        assert found["total"] == total and found["best"] == list(best), found
        assert found["arrows"] == [[way, tip] for _stat, way, tip in marks], found
        said = {stat: f", {tip.split()[0].lower()}" for stat, _way, tip in marks}
        assert found["label"] == ", ".join(f"{stat} {n}{said.get(stat, '')}" for stat, n in numbers), found
        assert pc.js(PROBLEMS) == []

    # Clockwise from the top, as in the games
    order = (("HP", "hp"), ("Attack", "atk"), ("Defense", "def"),
             ("Speed", "spe"), ("Sp. Def", "spd"), ("Sp. Atk", "spa"))  # fmt: skip
    stats = [(name, stat(key)(record)) for name, key in order]
    ivs, evs = ([(name, record[kind][key]) for name, key in order] for kind in ("iv", "ev"))
    nature = (("Attack", "up", "Raised by its Adamant nature."),
              ("Sp. Atk", "down", "Lowered by its Adamant nature."))  # fmt: skip
    shows("Stats", stats, None, nature)
    pc.press(Key.Key_Down)
    pc.focused("chart-choice")
    pc.press(Key.Key_Right)
    shows("IVs", ivs, "Total98/186", best=["31"])
    pc.press(Key.Key_Return)
    shows("EVs", evs, "Total337/510", best=["252"])
    pc.press(Key.Key_Right)
    shows("Stats", stats, None, nature)
    pc.click("#chart-choice .previous")
    shows("EVs", evs, "Total337/510", best=["252"])
    pc.press(Key.Key_Left)
    shows("IVs", ivs, "Total98/186", best=["31"])


def at_level_100(pc):
    """Without more levels to gain, nothing promises another one."""
    pc.open("mewtwo")
    assert pc.text("#pc-level") == "100"
    assert pc.text("#pc-xp p") == "Highest level"


def focus_stays(pc):
    """The keyboard cursor stays in the panel when its button goes away."""
    lost = []
    pc.save("lapras", attacks=["sing", "mist"], last_auto_moves={"before": ["sing"], "after": ["sing", "mist"]})
    pc.open("lapras")
    for button in ('[data-key="take-back"]', "#make-active"):
        pc.click(button)
        pc.until(lambda: not pc.visible(f"{button}:not(:disabled)"), True, f"{button} is gone")
        if not _wait_until(lambda: pc.read("document.querySelector('#panel').contains(document.activeElement)"), 1):
            lost.append(button)
    pc.activate("active")
    assert not lost, f"nothing has the focus after {lost}"


def html_names(pc):
    """A name with HTML in it is text, wherever it is."""
    pc.search("onerror")
    pc.box(["html"])
    assert pc.tiles()[0]["name"] == HTML_NAME
    pc.click(".mon", button=RIGHT)
    pc.until(lambda: pc.all("#menu", "aria-label"), [HTML_NAME], "name of the menu")
    pc.press(Key.Key_Escape)
    pc.click(".mon")
    pc.says("#pc-name", HTML_NAME)
    pc.click('[data-key="move-new"]')
    pc.says("#move-title", f"Teach {HTML_NAME} a move")
    pc.press(Key.Key_Escape)
    pc.click("#release")
    pc.says("#confirm-title", f"Release {HTML_NAME}?")
    pc.press(Key.Key_Escape)
    pc.gone("#confirm")
    pc.click("#held-item")
    pc.says("#item-title", f"Give {HTML_NAME} an item")
    pc.click('.item[data-item="everstone"]')
    pc.says("#toast.visible", f"{HTML_NAME} now holds Everstone.")
    pc.says("#held-item", "Everstone")
    pc.gone()
    pc.click("#held-item")
    pc.click("#take-item")
    pc.says("#held-item", "Give an item")
    assert pc.read("typeof window.hacked") == "undefined"
    assert pc.read("document.querySelectorAll('img[src=\"x\"]').length") == 0


def shiny_names(pc):
    """The name of a shiny Pokémon is gold in every sentence, and only that name."""

    def gold(place, sentence, *names):
        pc.says(place, sentence)
        found = pc.all(f"{place} .px-shiny")
        assert found == list(names), (place, found)

    pc.open("raichu")
    name = pc.name("raichu")
    pc.click("#held-item")
    gold("#item-title", f"Give {name} an item", name)
    pc.press(Key.Key_Escape)
    pc.gone()
    pc.click("#release")
    gold("#confirm-title", f"Release {name}?", name)
    pc.press(Key.Key_Escape)
    pc.gone("#confirm")
    pc.click("#rename")
    gold("#rename-title", f"Rename {name}", name)
    pc.type("Surfer")
    pc.press(Key.Key_Return)
    gold("#toast.visible", f"{name} is now called Surfer.", name, "Surfer")
    pc.save("raichu", nickname="")
    pc.window.refresh_live_screen()
    pc.says("#pc-name", name)
    pc.click("#make-active", "Make active")
    gold("#toast.visible", f"{name} is now your active Pokémon.", name)
    pc.activate("active")
    pc.load()

    pc.open("crab")
    pc.click("#release")
    gold("#confirm-title", f"Release {pc.name('crab')}?")
    pc.press(Key.Key_Escape)
    pc.gone("#confirm")

    # The tip of a tile has the name if it is cut off, and a word about the best friend.
    friend = "Your best friend: nobody has more friendship."
    long_name = "Wwwwwwwwwwwwwwwwwwwwwwwwwwwwww"
    for nickname, names in (("", ()), (long_name, (long_name,))):
        pc.save("raichu", friendship=999, nickname=nickname)
        pc.load()
        pc.until(lambda: pc.tile("raichu")["friend"], True, "best friend")
        pc.point('.mon[data-id="raichu"]')
        pc.shows("#tip")
        gold("#tip", "\n".join((*names, friend)), *names)
    pc.save("raichu", friendship=0, nickname="")
    pc.load()
    # That of a gift says who gave it, with the note. So does the name in the details.
    note = "<b>Thanks</b> & bye"
    claim = {"individual_id": "gift-claim:seeded", "gift_note": note}
    pc.db.execute("INSERT INTO pokemon_history (individual_id, data) VALUES (?, ?)",
                  (claim["individual_id"], pc.db._obfuscate(claim)))
    pc.load()
    pc.point('.mon[data-id="lapras"]')
    pc.says("#tip", f"A gift from Oura.\n“{note}”")
    pc.open("lapras")
    pc.point("#pc-name .px-gift")
    pc.says("#tip", "A gift from Oura.")
    pc.db.execute("DELETE FROM pokemon_history WHERE individual_id = 'gift-claim:seeded'")
    pc.open("crab")

    # A tip is as wide as its longest line, so both sides have the same space.
    for tipped in ("#favorite", "#pc-cp-part"):
        pc.point(tipped)
        pc.shows("#tip")
        left, right = pc.read("""(() => {
            const words = document.createRange(), tip = document.querySelector("#tip");
            words.selectNodeContents(tip);
            const [text, box] = [words.getBoundingClientRect(), tip.getBoundingClientRect()];
            return [text.left - box.left, box.right - text.right];
        })()""")
        assert abs(left - right) <= 1 and left >= 20, (tipped, left, right)


def changes_elsewhere(pc):
    """The game goes on while a Pokémon is open: XP, a catch, other moves, a release."""
    from Ankimon.singletons import notify_stats_changed

    def refresh():
        with quiet():
            notify_stats_changed()

    total = len(pc.order())
    pc.open("crab")
    pc.save("crab", level=45)
    refresh()
    pc.says("#pc-level", "45")
    pc.says("#pc-cp", f"{cp(pc.saved('crab')):,}")
    pc.until(lambda: pc.tiles()[0]["numbers"], [f"CP {cp(pc.saved('crab')):,}"], "CP on the tile")

    # A pop-up stays open and in charge.
    pc.click("#held-item")
    pc.focused("item-search")
    pc.db.save_pokemon(build_pokemon({"id": 129, "level": 5, "individual_id": "caught"}).to_dict())
    refresh()
    pc.says("#count", f"1 of {total + 1} Pokémon")
    assert pc.visible("#item-picker") and pc.focus() == "item-search"
    # The details behind it catch up when it closes.
    pc.save("crab", level=46)
    refresh()
    pc.press(Key.Key_Escape)
    pc.says("#pc-level", "46")

    # The moves changed since the page showed them: nothing is saved, and it says so.
    moves = pc.saved("crab")["attacks"][::-1]
    pc.click('[data-key="move-0"]')
    pc.shows("#move-picker")
    pc.db.save_pokemon({**pc.saved("crab"), "attacks": moves})
    pc.click("#forget-move")
    pc.says("#toast.visible.error", "Its moves have changed in the meantime. Nothing was saved.")
    assert pc.saved("crab")["attacks"] == moves
    refresh()
    pc.until(lambda: [m[0].replace(" ", "").lower() for m in pc.moves()], moves, "moves")

    for key in ("crab", "caught"):
        pc.db.delete_pokemon(key)
    refresh()
    pc.shows("#panel", False)
    pc.says("#count", f"0 of {total - 1} Pokémon")


def coming_back(pc):
    """Box, order, filters, tab and Pokémon are as they were after another screen."""
    pc.pick("#sort", "Level")
    pc.click('[data-filter="holding"]')
    pc.until(lambda: "ember" in pc.ids() and len(pc.ids()) < 9, True, "holders")
    found = pc.ids()
    pc.click('.mon[data-id="ember"]')
    pc.says("#pc-name", "Ember")
    pc.click("#panel-tabs .px-tab", "Stats")
    pc.click("#nav-trigger")
    pc.click('.nav-menu-item[data-screen="team"]')
    assert _wait_until(lambda: "team" in pc.window.ready_screens), "Team did not load"
    pc.save("ember", nickname="Cinder")
    pc.window.nav.openPc()
    pc.says("#pc-name", "Cinder")
    assert pc.ids() == found and pc.read("document.querySelector('#sort').value") == "level"
    assert pc.visible("#stat-chart svg")
    pc.save("ember", nickname="Ember")
    # The shell can ask for one, such as a Pokémon that just evolved.
    pc.click("#clear-filters")
    pc.until(lambda: len(pc.ids()), pc.room(), "Pokémon in the box")
    lowest = pc.order(lambda p: p["level"])[-1]
    pc.window.pending_pc_pokemon = lowest
    pc.window.push_screen_data()
    pc.says("#pc-name", pc.name(lowest))
    assert pc.chosen() == lowest and pc.text("#box-number") == str(-(-len(pc.order()) // pc.room()))
    # The details cover its tile there, so the box slides to it. The resize and a catch
    # at the same time don't make it forget which one to show.
    pc.window.resize(*SIZES[1])
    far = pc.order(lambda p: p["level"])[28]
    pc.window.pending_pc_pokemon = far
    pc.window.push_screen_data()
    pc.window.refresh_live_screen()
    pc.says("#pc-name", pc.name(far))
    inside = """(() => {
        const [tile, list] = ['.mon[aria-current="true"]', '.content-scroll'].map(e => document.querySelector(e).getBoundingClientRect());
        return tile.left >= list.left - 1 && tile.right <= list.right + 1 && tile.bottom <= list.bottom;
    })()"""
    pc.until(lambda: pc.chosen() == far and pc.read(inside), True, "the tile in sight")


def another_save(pc):
    """The account changes while a Pokémon is open. The other save is still empty."""
    from Ankimon.singletons import swap_ankimon_account

    pc.click('.mon[data-id="mewtwo"]')
    pc.says("#pc-name", "Mewtwo")
    with quiet():
        swap_ankimon_account()
    try:
        assert pc.db.db_path.name == "ankimonDEV.db" and not pc.db.get_all_pokemon()
        pc.says("#empty p", "Your PC is empty. Catch a Pokémon while you review.")
        pc.shows("#panel", False)
        assert pc.text("#count") == "0 Pokémon" and pc.ids() == [] and pc.text("#box-number") == "1"
        assert not pc.visible("#empty button"), "there are no filters to clear"
        pc.press(Key.Key_Down, Key.Key_PageDown, Key.Key_Return)
        pc.says("#box-number", "1")
        pc.picture("empty")
        no_gifts(pc)
    finally:
        with quiet():
            swap_ankimon_account()
    pc.box(pc.order()[: pc.room()])
    assert pc.text("#count") == f"{len(pc.order())} Pokémon"
    assert not pc.visible("#panel")


# What is cut off, on two lines, outside the window, or scrolls sideways or for a few pixels
PROBLEMS = """
    const found = [];
    const all = selector => [...document.querySelectorAll(selector)].filter(e => (
        e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden'
    ));
    const say = (e, what) => found.push(`${e.id || e.className} "${e.textContent.replace(/\\s+/g, ' ').trim().slice(0, 30)}": ${what}`);
    if (document.documentElement.scrollWidth > innerWidth) found.push('the page scrolls sideways');
    const field = document.querySelector('#search'), pen = document.createElement('canvas').getContext('2d');
    pen.font = getComputedStyle(field).font;
    const missing = pen.measureText(field.placeholder).width - field.clientWidth;
    if (field.clientWidth && !field.value && missing > 0.5) say(field, `placeholder cut off by ${Math.round(missing)}px`);
    const [title, search] = ['#box-title', '.search-container'].map((e) => document.querySelector(e));
    const ends = Math.max(...[...title.children].map((e) => e.getBoundingClientRect().right));
    const over = search.getBoundingClientRect().right - document.querySelector('.main-content').getBoundingClientRect().right;
    if (title.offsetWidth && over > -6) say(search, `runs out of its place by ${Math.round(over)}px`);
    if (title.offsetWidth && ends > search.getBoundingClientRect().left - 6) say(title, `runs into the search by ${Math.round(ends - search.getBoundingClientRect().left)}px`);
    const [first, second] = [...document.querySelectorAll('.mon')].map(tile => tile.getBoundingClientRect());
    for (const list of all('.content-scroll, #panel-body, #filters, .picker-list')) {
        let [aside, more] = [list.scrollWidth - list.clientWidth, list.scrollHeight - list.clientHeight];
        if (list.matches('.content-scroll')) {
            // The details cover three whole columns. Without them, the box fills the window.
            const covered = list.contains(document.querySelector('#box')) && second && innerWidth > 760 && document.querySelector('#panel').getClientRects().length ? 3 : 0;
            aside = Math.abs(aside - covered * (second ? second.left - first.left : 0)) > 2 ? aside : 0;
            if (more > 0) say(list, `scrolls down by ${more}px`);
            const last = [...document.querySelectorAll('.mon')].at(-1).getBoundingClientRect();
            const [right, below] = [list.getBoundingClientRect().right - last.right - (covered ? -covered * (second.left - first.left) : 0) - list.scrollLeft, innerHeight - last.bottom];
            if (first.width && (right > 45 || below > 45)) say(list, `leaves ${Math.round(right)} by ${Math.round(below)}px free`);
        }
        if (aside > 0) say(list, `scrolls sideways by ${aside}px`);
        if (more > 0 && more < 12) say(list, `scrolls for ${more}px`);
    }
    for (const e of all('.sidebar .px-switch')) {
        const words = document.createRange();
        words.selectNode(e.firstChild);
        const edge = e.getBoundingClientRect().right - words.getBoundingClientRect().right;
        if (edge < 6) say(e, `${Math.round(edge)}px from its edge`);
    }
    for (const e of all('.mon .name, .mon .numbers, button:not(.mon, .px-tab), .px-tab, .px-type, #pc-number, #pc-name, .evo .words, .evo .words > *, td, th, dt, dd, h2, h3, select')) {
        // A tile fits 12 letters. A longer nickname may end in dots.
        if (e.matches('.mon .name') && e.textContent.trim().length > 12) continue;
        const mark = e.querySelector('.px-alert:not([hidden])');
        if (e.scrollWidth > e.clientWidth + 1 && !mark && getComputedStyle(e).display !== 'inline') say(e, `cut off by ${e.scrollWidth - e.clientWidth}px`);
    }
    const tiles = all('.evo-tile').map(e => [e, e.getBoundingClientRect()]);
    tiles.forEach(([e, a], i) => tiles.slice(i + 1).forEach(([, b]) => {
        const apart = Math.max(b.left - a.right, a.left - b.right, b.top - a.bottom, a.top - b.bottom);
        if (apart < 4) say(e, `${Math.round(apart)}px from another tile`);
    }));
    // Only the list for Eevee is longer than the panel.
    const tree = all('.evo-tree')[0], panel = document.querySelector('#panel-body');
    if (tree && panel.scrollHeight > panel.clientHeight) say(panel, `the tree is ${panel.scrollHeight - panel.clientHeight}px too tall`);
    const words = all('#stat-chart text, #stat-chart path, #stat-chart .total');
    const places = words.map((e) => e.getBoundingClientRect());
    const chart = document.querySelector('#stat-chart svg')?.getBoundingClientRect();
    words.forEach((e, i) => {
        const a = places[i];
        if (a.left < chart.left - 0.5 || a.right > chart.right + 0.5 || a.top < chart.top - 1.5 || a.bottom > chart.bottom + 0.5) say(e, 'outside the chart');
        places.slice(i + 1).forEach((b, j) => {
            const across = Math.min(a.right, b.right) - Math.max(a.left, b.left), down = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
            if (across > 0.5 && down > 0.5 && !words[i + 1 + j].matches('path')) say(e, `overlaps "${words[i + 1 + j].textContent}"`);
        });
    });
    // An arrow is beside its number. A box around name and number has room for it.
    for (const arrow of all('#stat-chart path')) {
        const a = arrow.getBoundingClientRect();
        for (const text of all('#stat-chart text')) {
            for (const node of [text.firstChild, text.querySelector('tspan')?.firstChild].filter(Boolean)) {
                const range = document.createRange();
                range.selectNodeContents(node);
                const b = range.getBoundingClientRect();
                if (Math.min(a.right, b.right) - Math.max(a.left, b.left) > 0.5 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 0.5) say(text, 'is under an arrow');
            }
        }
    }
    // Every filter is in sight, and so are the time and the number of Pokémon.
    for (const e of all('.switches button, #clock b, #count')) {
        if (document.querySelector('dialog[open]')) break;
        const b = e.getBoundingClientRect(), [x, y] = [(b.left + b.right) / 2, (b.top + b.bottom) / 2];
        for (const at of [b.top + 6, b.bottom - 6]) if (!e.contains(document.elementFromPoint(x, e.matches('.switches button') ? at : y))) say(e, 'is covered or scrolled away');
    }
    for (const e of all('.mon .numbers > span, #pc-number span:last-child')) if (e.offsetHeight > 24) say(e, 'on two lines');
    const parts = document.querySelector('dialog[open]')
        ? all('dialog[open] > *, dialog[open] button:not(.px-name, .item), dialog[open] input')
        : all('#nav-trigger, #box-title, .search-container, #open-filters, #filters, .sidebar-actions, #panel, #panel button:not(#panel-body *), #menu');
    for (const e of parts) {
        const box = e.getBoundingClientRect();
        if (box.left < 0 || box.top < 0 || box.right > innerWidth + 0.5 || box.bottom > innerHeight + 0.5) say(e, 'outside the window');
    }
    return found;
"""
# How far the Pokémon, without the empty edge of its picture, is below its types and number
HEADROOM = """
    const [kind, sprite] = ['#pc-kind', '#pc-sprite'].map(e => document.querySelector(e).getBoundingClientRect());
    return Math.round(sprite.top + sprite.height * TOP - kind.bottom);
"""
# How far the words of the tiles stay away from the edge, at least. A name of 12 letters
# and the numbers of a Pokémon at Lv 100 need the 6px of docs/design-system.md, too.
TILE_EDGES = """
    const words = document.createRange();
    const edge = row => {
        words.selectNodeContents(row);
        const [text, tile] = [words.getBoundingClientRect(), row.closest('.mon').getBoundingClientRect()];
        return Math.round(Math.min(text.left - tile.left, tile.right - text.right));
    };
    const name = document.querySelector('.mon:not(.vacant) .name');
    const old = [...name.childNodes];
    name.replaceChildren('Crabominable');
    const edges = {name: edge(name), numbers: Math.min(...[...document.querySelectorAll('.mon:not(.vacant) .numbers')].map(edge))};
    name.replaceChildren(...old);
    return edges;
"""
# How far the gold cursor of the current move is from the edge of the panel
CURSOR = """
    const name = document.querySelector('.move.current .px-name');
    const left = parseFloat(getComputedStyle(name, '::before').left);
    return Math.round(name.getBoundingClientRect().left + left - document.querySelector('#panel').getBoundingClientRect().left);
"""


def sizes_dark(pc):
    sizes(pc, "dark")


def sizes_light(pc):
    sizes(pc, "light")


def sizes_no_sprites(pc):
    sizes(pc, "no-sprites")


def sizes(pc, look_of):
    """Everything fits: three window sizes, both themes, and without sprites."""
    problems = []

    def look(place):
        pc.move(QPoint(2, 2))
        problems.extend(f"{place}: {problem}" for problem in pc.problems())
        pc.picture(place)

    def tile_edges(place):
        problems.extend(f"{place}: {words} {edge}px from the edge of a tile"
                        for words, edge in pc.js(TILE_EDGES).items() if edge < 6)

    # The most that the Moves tab can have, below a gold name
    moves = ["dragonclaw", "swordsdance", "slash", "dragonbreath"]
    change = {"before": ["flamethrower", "airslash", *moves[2:]], "after": moves}
    # Another part can have given it 31 everywhere, which leaves nothing to train.
    pc.save("ember", attacks=moves, locked_moves=["dragonclaw"], last_auto_moves=change, iv=STARS["ember"]["ivs"])
    pc.save("filler-156", level=36)
    settings = pc.services.settings
    settings.set("gui.web_theme", "dark" if look_of == "no-sprites" else look_of)
    settings.set("gui.show_sprites_across_ankimon", look_of != "no-sprites")
    pc.window.apply_theme()
    for size in SIZES:
        pc.window.resize(*size)
        pc.load()
        name, narrow = f"{size[0]}-{look_of}", size[0] <= 760
        pc.until(lambda size=size: pc.read("[innerWidth, innerHeight]"), list(size), "window size")
        assert pc.read("document.documentElement.dataset.theme") == settings.get("gui.web_theme")
        pictures = "[...document.querySelectorAll('.mon:not(.vacant) .picture')].filter(e => e.offsetHeight > 30).length"
        assert pc.read(pictures) == (0 if look_of == "no-sprites" else pc.room()), name
        look(f"{name}-box")
        tile_edges(f"{name}-box")
        if look_of == "light" and not PICTURES:
            continue  # Only the colors differ.
        if narrow:
            filters_pop_up(pc, lambda name=name: look(f"{name}-filters"))
        pc.search("Ember")
        pc.box(["ember"])
        pc.press(Key.Key_Escape)
        pc.until(lambda: len(pc.ids()), pc.room(), "Pokémon in the box")
        pc.click('.mon[data-id="ember"]')
        pc.says("#pc-name", "Ember")
        look(f"{name}-moves")
        pc.point('[data-key="move-0"]')
        pc.shows(".move.current")
        cursor = pc.js(CURSOR)
        if cursor < 0:
            problems.append(f"{name}-moves: the gold cursor is cut off by {-cursor}px")
        if not narrow:
            inside = "(b => b.top >= 40 && b.bottom <= innerHeight)(document.querySelector('.mon[aria-current=\"true\"]').getBoundingClientRect())"
            assert pc.read(inside), f"{name}: the chosen Pokémon is out of sight"
            tile_edges(f"{name}-moves")
        pc.click("#panel-tabs .px-tab", "Stats")
        look(f"{name}-stats")
        pc.click("#chart-choice .next")
        look(f"{name}-ivs")
        # With the caps in the corner, and with the most that their pop-up can have
        for cap in ("bottle-cap", "gold-bottle-cap"):
            pc.db.add_item(cap, 1)
        pc.js("window.liveRefreshPc()")
        pc.shows("#use-cap")
        look(f"{name}-ivs-cap")
        pc.click("#use-cap")
        pc.shows("#cap-picker")
        QTest.qWait(420)
        look(f"{name}-cap-picker")
        pc.click('.caps [data-stat="all"]')
        pc.shows("#confirm")
        look(f"{name}-cap-question")
        pc.press(Key.Key_Escape, Key.Key_Escape)
        pc.gone()
        for cap in ("bottle-cap", "gold-bottle-cap"):
            pc.db.update_item_quantity(cap, -pc.owned(cap))
        pc.click("#chart-choice .previous")
        pc.click("#panel-tabs .px-tab", "About")
        look(f"{name}-about")
        pc.click("#panel-tabs .px-tab", "Moves")
        for opener, pop_up in (('[data-key="move-1"]', "move-picker"), ("#held-item", "item-picker"),
                               ("#rename", "rename-dialog"), ("#trade", "trade-dialog"), ("#release", "confirm")):
            pc.click(opener)
            pc.shows(f"#{pop_up}")
            look(f"{name}-{pop_up}")
            pc.press(Key.Key_Escape)
            pc.gone()
        if narrow:
            pc.click("#close-panel")
        for key, kind in (("eevee", "list"), ("filler-156", "tree"), ("stantler", "region"),
                          ("darumaka", "long-name"), ("tyrogue", "three")):
            if narrow and pc.visible("#close-panel"):
                pc.click("#close-panel")
            pc.open(key, "Evolution")
            look(f"{name}-evolution-{kind}")
    assert not problems, "\n" + "\n".join(problems)


def large_windows(pc):
    """A box has as many columns and rows as fit, also beside the longest numbers."""
    problems = []
    pc.save("ember", iv=dict.fromkeys(SIX, 31), ev=dict.fromkeys(SIX, 252))
    for size, tiles in (((1241, 800), 50), ((1440, 859), 50), ((1441, 860), 72), ((1699, 900), 72),
                        ((1700, 1000), 98), ((2100, 1250), 153)):
        pc.window.resize(*size)
        pc.load()
        pc.until(lambda size=size: pc.read("[innerWidth, innerHeight]"), list(size), "window size")
        pc.until(lambda: pc.read("document.querySelectorAll('.mon').length"), tiles, "tiles")
        for place in ("box", "stats", "ivs", "evs"):
            if place == "stats":
                pc.search("Ember")
                pc.box(["ember"])
                pc.press(Key.Key_Escape)
                pc.until(lambda: len(pc.ids()), min(tiles, len(pc.order())), "Pokémon in the box")
                pc.click('.mon[data-id="ember"]')
                pc.says("#pc-name", "Ember")
                pc.click("#panel-tabs .px-tab", "Stats")
            elif place != "box":
                pc.click("#chart-choice .next")
            pc.move(QPoint(2, 2))
            found = pc.problems()
            found += [f"{words} {edge}px from the edge of a tile" for words, edge in pc.js(TILE_EDGES).items() if edge < 6]
            problems.extend(f"{size[0]}x{size[1]}-{place}: {problem}" for problem in found)
            pc.picture(f"{size[0]}-{size[1]}-{place}")
        pc.click("#chart-choice .next")
    # The most that one box can hold
    pc.press(Key.Key_Escape)
    pc.services.settings.set("gui.show_sprites_across_ankimon", False)
    pc.window.apply_theme()
    pc.load()
    pc.until(pc.room, 17 * 14, "tiles without sprites")
    pc.services.settings.set("gui.show_sprites_across_ankimon", True)
    pc.window.apply_theme()
    assert not problems, "\n" + "\n".join(problems)


def from_narrow_to_wide(pc):
    """Nothing is lost when the window gets narrower or wider than 760px."""
    wide, narrow = SIZES[0], (700, 640)

    def resize(size):
        pc.window.resize(*size)
        pc.until(lambda: pc.read("[innerWidth, innerHeight]"), list(size), "window size")

    def sky():
        return pc.read("[document.querySelector('#sky canvas').width * 2, document.querySelector('#sky').clientWidth]")

    # Closed on the Stats tab, there is no Pokémon for the chart.
    resize(narrow)
    pc.shows("#panel", False)
    pc.search("Ember")
    pc.box(["ember"])
    pc.click('.mon[data-id="ember"]')
    pc.says("#pc-name", "Ember")
    pc.click("#panel-tabs .px-tab", "Stats")
    pc.click("#close-panel")
    resize(wide)
    assert not pc.visible("#panel")
    assert sky()[1] - sky()[0] <= 4, sky()
    # The search keeps the cursor and its words.
    pc.click("#search")
    resize(narrow)
    pc.focused("search")
    pc.type("x")
    pc.box([])
    pc.click("#clear-search")
    # The filters go back into the sidebar.
    pc.click("#open-filters")
    pc.shows("#filters")
    resize(wide)
    pc.until(lambda: pc.js(PROBLEMS), [], "problems")  # The box gets more Pokémon first.
    assert not pc.read("document.querySelector('#filters').matches('.px-box')")
    # A pop-up stays open with what the player typed.
    pc.open("bulba")
    pc.click("#rename")
    pc.focused("nickname")
    pc.type("Pinchy")
    resize(narrow)
    pc.press(Key.Key_Return)
    pc.until(lambda: pc.saved("bulba").get("nickname"), "Pinchy", "saved nickname")
    pc.save("bulba", nickname="")
    pc.press(Key.Key_Escape)
    pc.shows("#panel", False)
    pc.click('.mon[data-id="bulba"]', button=RIGHT)
    pc.click("#menu button", "Give an item")
    pc.shows("#item-picker")
    resize(wide)
    assert not pc.visible("#panel")
    pc.says("#item-title", f"Give {pc.name('bulba')} an item")


def odd_sizes(pc):
    """Low windows, and widths around 760px, with the details that need the most room."""
    problems = []
    key = "yveltal"
    pc.db.save_pokemon(build_pokemon({"species": "yveltal", "level": 50}).to_dict() | {
        "individual_id": key, "nickname": "Xerneas and its friend"})
    for size in ((1180, 560), (1180, 640), (1500, 640), (761, 600), (880, 600), (881, 600), (1010, 720), (1011, 720),
                 (1100, 720), (1101, 720), (1180, 720), (536, 720), (546, 720),
                 (420, 560), (420, 600), (700, 619), (700, 660)):
        pc.window.resize(*size)
        pc.load()
        pc.until(lambda size=size: pc.read("[innerWidth, innerHeight]"), list(size), "window size")
        place = f"{size[0]}x{size[1]}"
        found = [f"{words} {edge}px from the edge" for words, edge in pc.js(TILE_EDGES).items() if edge < 6]
        if size[0] <= 760:
            pc.click("#open-filters")
            pc.click('[data-filter="shiny"]')
            pc.shows("#clear-filters")
        else:
            pc.search("Xerneas and")
            pc.box([key])
            pc.click(f'.mon[data-id="{key}"]')
            pc.says("#pc-name", "Xerneas and its friend")
            pc.until(lambda: pc.read("document.querySelector('#pc-sprite').offsetHeight > 50"), True, "sprite")
            _x, y, _w, _h, _width, height = pc.window.pc_bridge.getDetails(key)["art"]
            room = pc.js(HEADROOM.replace("TOP", str(y / height)))
            if room < 0:
                found.append(f"the sprite is {-room}px over the types")
        pc.move(QPoint(2, 2))
        problems.extend(f"{place}: {problem}" for problem in found + pc.problems())
        pc.picture(place)
        if size[0] <= 760:
            pc.click('[data-filter="shiny"]')
            pc.press(Key.Key_Escape)
        else:  # With the whole title beside the empty search
            pc.click("#clear-search")
            pc.until(lambda: len(pc.ids()), pc.room(), "Pokémon in the box")
            assert pc.visible("#panel")
            problems.extend(f"{place}-open: {problem}" for problem in pc.problems())
    assert not problems, "\n" + "\n".join(problems)


def filters_pop_up(pc, look):
    """In a narrow window the filters are behind a button."""
    assert not pc.visible("#filters") and not pc.visible("#clock")
    pc.click("#open-filters")
    pc.focused("sort")
    look()
    pc.click('[data-filter="favorite"]')
    pc.until(lambda: {"ember", "mew"} <= set(pc.ids()) and len(pc.ids()) < 9, True, "favorites")
    assert pc.visible("#filters"), "one filter closed the others"
    pc.press(Key.Key_Escape)
    pc.shows("#filters", False)
    pc.focused("open-filters")
    pc.press(Key.Key_Return)
    pc.click('[data-filter="favorite"]')
    pc.until(lambda: len(pc.ids()), pc.room(), "Pokémon in the box")
    QTest.mouseClick(pc.hands, LEFT, NO_KEY, QPoint(4, 300))  # Beside it, at the edge of the window
    pc.shows("#filters", False)


PARTS = (
    boxes, another_size, pictures_stay, animations, sorting, filters, long_menu, covered_columns, slid_by_hand, choosing, gold_frame, double_clicks, in_a_narrow_window, commands,
    locks, locks_off, take_back, teach, picker_keys, forget, lost_for_good,
    items, bottle_caps, favorite_cards, favorite_and_name, make_active, release, trade, endings, level_lock, evolution, day_and_night,
    details, at_level_100, focus_stays, html_names, shiny_names, changes_elsewhere,
    coming_back, another_save, from_narrow_to_wide, odd_sizes, large_windows, sizes_dark, sizes_light, sizes_no_sprites,
)  # fmt: skip


def play(directory, names):
    """Boot the add-on, and return what went wrong as ``(part, traceback)``."""
    session = start_real_session(
        user_path=directory, first_run=True, webengine=True, require_webengine=True,
        settings_overrides={
            "misc.language": 9, "audio.sounds": False, "audio.sound_effects": False,
            "gui.web_theme": "dark", "gui.gif_in_collection": False,
            "battle.auto_move_replacement": True,
        },
    )
    from Ankimon.ankimon_pc_web import pc_data
    from Ankimon.functions import friendship_evolution
    from Ankimon.functions.update_main_pokemon import update_main_pokemon
    from Ankimon.singletons import get_items_window

    services = session.services
    seed(services.db)
    saved, _ = update_main_pokemon(services.main_pokemon)
    if saved is not services.main_pokemon:
        services.main_pokemon.update_stats(**saved.to_dict())
    window = get_items_window()
    window.show()
    window.load_screen("pc")
    pc = Player(session, window)
    for module in (friendship_evolution, pc_data):
        module._now_in_configured_tz = lambda: pc.now
    assert _wait_until(lambda: "pc" in window.ready_screens), "the PC did not load"
    session.events.drain()

    failures = []
    for part in PARTS:
        if names and part.__name__ not in names:
            continue
        started = time.monotonic()
        try:
            window.resize(*SIZES[0])
            pc.load()
            part(pc)
            errors = [e for e in session.events.drain() if e.get("type") == "error" or "[JS:pc]" in str(e)]
            assert not errors, errors
            assert window.isVisible(), "the window was closed"
        except Exception:
            failures.append((part.__name__, traceback.format_exc()))
            pc.picture(f"failed-{part.__name__}")
            window.show()
        print(f"  {part.__name__}: {time.monotonic() - started:.1f} s", file=sys.stderr)
    return failures


def main(names=()) -> int:
    started = time.monotonic()
    unknown = set(names) - {part.__name__ for part in PARTS}
    assert not unknown, f"no such part: {unknown}"
    with tempfile.TemporaryDirectory(prefix="ankimon-pc-") as directory:
        with quiet():
            failures = play(directory, names)
    for name, failure in failures:
        print(f"--- {name}\n{failure}")
    result = f"FAILED {len(failures)} of" if failures else "OK,"
    print(f"probe_real_pc: {result} {len(names or PARTS)} parts in {time.monotonic() - started:.0f} s")
    return 1 if failures else 0


if __name__ == "__main__":
    code = main(tuple(sys.argv[1:]))
    sys.stdout.flush()
    # Chromium can crash while Python takes the open window apart.
    os._exit(code)
