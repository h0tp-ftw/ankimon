"""
Regression test: ``gui.pop_up_dialog_message_on_item`` suppresses the item
pop-up WITHOUT dropping the item.

The trap this guards against: ``battle_loop`` rolls and grants the reward and
only then asks ``test_window.display_item()`` to paint it. Gating the grant on
the new setting would silently rob the user of the item whenever they turned
the pop-up off, so the two are kept apart: with the pop-up off, the item is
still granted and only the painting is skipped.

With the pop-up off, an item on the Item Wishlist (``gui.item_wishlist``) still
gets a pop-up of its own while
``gui.pop_up_dialog_message_wishlist_override`` is on. Because the reward is
rolled once, that pop-up names the very item that was granted.

Isolation: same contract as ``test_headless_harness.py`` — the rest of the unit
suite stubs ``aqt``/``Ankimon.*`` in ``sys.modules`` at import time, so each
scenario runs in a CLEAN child interpreter and asserts on a JSON result.

Runs under pytest (CI) or as a plain script:  python3 tests/test_item_popup_toggle.py
"""

import json
import pathlib
import subprocess
import sys

_repo = pathlib.Path(__file__).resolve().parents[1]
_MARKER = "HARNESS_RESULT:"

# Force the Tier-1 contract in the child: NO Qt — see test_headless_harness.py.
_BLOCK_QT = (
    "import sys\n"
    "class _NoQt:\n"
    "    _b = ('aqt', 'PyQt6', 'PyQt5')\n"
    "    def find_spec(self, name, path=None, target=None):\n"
    "        if name.split('.')[0] in self._b:\n"
    "            raise ModuleNotFoundError(name + ' blocked: harness Tier-1 is Qt-free')\n"
    "        return None\n"
    "sys.meta_path.insert(0, _NoQt())\n"
)

# A stand-in for the seam window that is *alive* (objectName() works, so
# is_alive() returns True) and records what display_item() was asked to show.
# Deliberately does NOT grant an item: battle_loop grants the reward itself,
# so the assertions can tell the shown item and the granted one apart.
_SPY_WINDOW = (
    "class _SpyWindow:\n"
    "    def __init__(self):\n"
    "        self.display_item_calls = 0\n"
    "        self.display_item_items = []\n"
    "    def objectName(self):\n"
    "        return 'SpyWindow'\n"
    "    def display_item(self, item_name=None):\n"
    "        self.display_item_calls += 1\n"
    "        self.display_item_items.append(item_name)\n"
    "    def __getattr__(self, name):\n"
    "        return lambda *a, **k: None\n"
)


def _subrun(body):
    """Run a scenario in a clean child interpreter, return its JSON result."""
    src = _BLOCK_QT + "import json\n" + body
    proc = subprocess.run(
        [sys.executable, "-c", src],
        cwd=str(_repo),
        capture_output=True,
        text=True,
        timeout=300,
    )
    for line in proc.stdout.splitlines():
        if line.startswith(_MARKER):
            return json.loads(line[len(_MARKER) :])
    raise AssertionError(
        "child produced no result marker\nSTDOUT:\n%s\nSTDERR:\n%s"
        % (proc.stdout, proc.stderr)
    )


def _scenario(
    popup_enabled,
    reviewer_popups=True,
    override=True,
    wishlist=None,
    forced_item=None,
    failing_presenter=False,
    goal=None,
):
    """Run the item-reward scenario with the popup enabled or disabled.

    ``forced_item`` makes the reward that item every time, so a wish can be
    made to come true. ``wishlist`` is the scenario's Item Wishlist.
    ``failing_presenter`` swaps in a wishlist presenter that raises, to prove
    the battle loop contains the failure. ``goal`` is the goal of ``forced_item``.
    """
    force = (
        "from Ankimon import battle_loop, utils\n"
        "def forced_random_item():\n"
        f"    utils.give_item('{forced_item}')\n"
        f"    return '{forced_item}'\n"
        "utils.random_item = forced_random_item\n"
        "battle_loop.random_item = forced_random_item\n"
        if forced_item
        else ""
    )
    presenter = (
        "class _RaisingPresenter:\n"
        "    def show_wishlist_popup(self, *a, **k):\n"
        "        raise RuntimeError('the wishlist window is gone')\n"
        "d.services.ui = _RaisingPresenter()\n"
        if failing_presenter
        else ""
    )
    return _subrun(
        _SPY_WINDOW
        + "from harness.driver import Driver\n"
        + "d = Driver(settings_overrides={\n"
        + "    'battle.cards_per_round': 1,\n"
        + "    'gui.pop_up_dialog_message_on_item': %r,\n" % bool(popup_enabled)
        + "    'gui.show_reviewer_popups': %r,\n" % reviewer_popups
        + "    'gui.pop_up_dialog_message_wishlist_override': %r,\n" % bool(override)
        + "    'gui.item_wishlist': %r,\n" % (wishlist or [])
        + "})\n"
        + presenter
        # Driver() runs harness bootstrap(), which is what makes the top-level
        # ``Ankimon`` package importable — so this import must come after it.
        + "from Ankimon import battle_loop\n"
        # random_item() picks the reward by listing the item sprite directory,
        # which the throwaway harness profile does not ship. Seed a few names so
        # the grant path can actually complete — otherwise random_item() returns
        # None and the test would pass for the wrong reason (no item, but also
        # no popup).
        + "import os\n"
        + "from Ankimon.utils import items_path\n"
        + force
        + "os.makedirs(items_path, exist_ok=True)\n"
        + "for _n in ('potion', 'ether', 'revive'):\n"
        + "    open(os.path.join(items_path, _n + '.png'), 'wb').close()\n"
        + "spy = _SpyWindow()\n"
        + "d.services.test_window = spy\n"
        + "before = {i['item_name']: i.get('quantity', 0) for i in d.services.db.get_all_items()}\n"
        + ("d.services.db.set_user_data('item_wishlist_goals', %r)\n" % {forced_item: goal} if goal else "")
        # Arm the trigger so the very next answered card fires the item branch.
        + "battle_loop._state.item_receive_value = 1\n"
        + "events = d.answer('good')\n"
        + "after = d.services.db.get_all_items()\n"
        # Quantity deltas, not just names: two Potions granted must not read
        # the same as one.
        + "deltas = {i['item_name']: i.get('quantity', 0) - before.get(i['item_name'], 0) for i in after}\n"
        + "granted = [name for name, delta in deltas.items() if delta > 0]\n"
        + "granted_qty = sum(delta for delta in deltas.values() if delta > 0)\n"
        + "popups = [e for e in events if e.get('dialog') == 'item_wishlist']\n"
        + "errs = [e for e in events if e['type'] == 'error']\n"
        + "badge6 = any(str(b.get('badge_id')) == '6' for b in d.services.db.get_all_badges())\n"
        + "print(%r + json.dumps({\n" % _MARKER
        + "    'display_item_calls': spy.display_item_calls,\n"
        + "    'display_item_items': spy.display_item_items,\n"
        + "    'granted': granted,\n"
        + "    'granted_qty': granted_qty,\n"
        + "    'wishlist_popups': popups,\n"
        + "    'badge_6': badge6,\n"
        + "    'wishlist': d.services.settings.get('gui.item_wishlist'),\n"
        + "    'errors': len(errs),\n"
        + "    'first_error': (errs[0].get('exception') if errs else None),\n"
        + "}))"
    )


def test_item_popup_disabled_still_grants_item():
    """Disabling the item pop-up still awards the item, without the pop-up."""
    r = _scenario(popup_enabled=False)
    assert r["errors"] == 0, "item branch raised: %s" % r["first_error"]
    assert r["display_item_calls"] == 0, (
        "display_item() was called with the pop-up setting disabled — "
        "the toggle does not actually suppress the dialog"
    )
    assert len(r["granted"]) == 1, (
        "no item was granted with the pop-up disabled — the reward was "
        "silently dropped along with the dialog (granted=%s)" % r["granted"]
    )
    assert r["granted_qty"] == 1, "exactly one item per trigger, got %s" % r["granted_qty"]


def test_item_popup_enabled_shows_the_item_that_was_granted():
    """Setting ON (the default): the pop-up is shown, for the item that was granted."""
    r = _scenario(popup_enabled=True)
    assert r["errors"] == 0, "item branch raised: %s" % r["first_error"]
    assert r["display_item_calls"] == 1, (
        "display_item() was not called with the pop-up setting enabled "
        "(calls=%s) — the default behaviour regressed" % r["display_item_calls"]
    )
    assert len(r["granted"]) == 1, "exactly one reward per trigger, got %s" % r["granted"]
    assert r["granted_qty"] == 1, "exactly one reward per trigger, got %s" % r["granted_qty"]
    assert r["display_item_items"] == r["granted"], (
        "the pop-up must show the item that was granted, not roll another one"
    )


def test_muted_reviewer_still_grants_one_item():
    r = _scenario(popup_enabled=True, reviewer_popups=False)
    assert r["errors"] == 0, r["first_error"]
    assert r["display_item_calls"] == 0
    assert len(r["granted"]) == 1
    assert r["granted_qty"] == 1, "exactly one reward per trigger, got %s" % r["granted_qty"]
    assert r["wishlist_popups"] == []


def test_wishlisted_item_pops_up_while_the_item_pop_up_is_off():
    """A wishlisted item gets a pop-up of its own when the item pop-up is off."""
    r = _scenario(
        popup_enabled=False, override=True, wishlist=["potion"], forced_item="potion"
    )
    assert r["errors"] == 0, "item branch raised: %s" % r["first_error"]
    assert r["display_item_calls"] == 0
    assert r["granted"] == ["potion"]
    assert r["granted_qty"] == 1, "exactly one reward per trigger, got %s" % r["granted_qty"]
    assert len(r["wishlist_popups"]) == 1, r["wishlist_popups"]
    popup = r["wishlist_popups"][0]
    assert popup["title"] == "Wish comes true!"
    assert "Potion" in popup["message"]
    assert popup["items"] == ["potion"]
    assert popup["shop_button"] is False


def test_the_gift_that_reaches_a_goal_still_pops_up():
    """It leaves the wishlist before the pop-up, which must not cost the player
    the news of it."""
    r = _scenario(popup_enabled=False, wishlist=["potion", "ether"], forced_item="potion", goal=1)
    assert r["errors"] == 0, "item branch raised: %s" % r["first_error"]
    assert r["wishlist"] == ["ether"]
    (popup,) = r["wishlist_popups"]
    assert "off your Item Wishlist" in popup["detail"]


def test_item_not_on_the_wishlist_stays_quiet():
    """The same pop-up is not for items the player did not wish for."""
    r = _scenario(
        popup_enabled=False,
        override=True,
        wishlist=["linking-cord"],
        forced_item="potion",
    )
    assert r["errors"] == 0, r["first_error"]
    assert r["display_item_calls"] == 0
    assert r["granted"] == ["potion"]
    assert r["granted_qty"] == 1
    assert r["wishlist_popups"] == []


def test_wishlist_pop_up_needs_its_own_setting():
    r = _scenario(
        popup_enabled=False, override=False, wishlist=["potion"], forced_item="potion"
    )
    assert r["errors"] == 0, r["first_error"]
    assert r["granted"] == ["potion"]
    assert r["granted_qty"] == 1
    assert r["wishlist_popups"] == []


def test_muted_reviewer_silences_the_wishlist_pop_up_too():
    r = _scenario(
        popup_enabled=False,
        override=True,
        wishlist=["potion"],
        forced_item="potion",
        reviewer_popups=False,
    )
    assert r["errors"] == 0, r["first_error"]
    assert r["granted"] == ["potion"]
    assert r["granted_qty"] == 1
    assert r["wishlist_popups"] == []


def test_item_pop_up_on_covers_a_wishlisted_item():
    """With the item pop-up on, every item already pops up: no second one."""
    r = _scenario(popup_enabled=True, override=True, wishlist=["potion"], forced_item="potion")
    assert r["errors"] == 0, r["first_error"]
    assert r["display_item_calls"] == 1
    assert r["display_item_items"] == ["potion"]
    assert r["granted_qty"] == 1
    assert r["wishlist_popups"] == []


def test_a_failing_wishlist_popup_keeps_the_rest_of_the_review():
    """Presentation failure is contained: the reward stays granted exactly
    once, and the work that follows on the same review — the badge — still
    happens. Nothing escapes into the reviewer's error handler."""
    r = _scenario(
        popup_enabled=False,
        override=True,
        wishlist=["potion"],
        forced_item="potion",
        failing_presenter=True,
    )
    assert r["errors"] == 0, r["first_error"]
    assert r["display_item_calls"] == 0
    assert r["granted"] == ["potion"] and r["granted_qty"] == 1
    assert r["wishlist_popups"] == []  # The presenter raised before recording.
    assert r["badge_6"] is True, "the badge due on the review was skipped"


def test_item_popup_setting_is_registered_everywhere():
    """The key must exist in the defaults AND be reachable from both settings
    surfaces. Both UIs resolve entries by *display name* via setting_name.json,
    so a missing name mapping ships the toggle invisible."""
    import importlib.util

    src = _repo / "src" / "Ankimon"
    key = "gui.pop_up_dialog_message_on_item"

    names = json.loads((src / "lang" / "setting_name.json").read_text(encoding="utf-8"))
    descs = json.loads(
        (src / "lang" / "setting_description.json").read_text(encoding="utf-8")
    )
    assert key in names, "%s missing from setting_name.json" % key
    assert key in descs, "%s missing from setting_description.json" % key
    label = names[key]

    config = json.loads((src / "config.json").read_text(encoding="utf-8"))
    assert config.get(key) is True, "%s should default to True in config.json" % key

    # settings_schema has no third-party imports, so it loads standalone.
    spec = importlib.util.spec_from_file_location(
        "_ankimon_item_popup_schema", src / "ankimon_items_web" / "settings_schema.py"
    )
    schema = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(schema)
    web_labels = [
        s for g in schema.GROUPS for s in g.get("settings", []) if isinstance(s, str)
    ] + [
        s
        for g in schema.GROUPS
        for sub in g.get("subgroups", [])
        for s in sub.get("settings", [])
        if isinstance(s, str)
    ]
    assert label in web_labels, (
        "%r not listed in settings_schema.GROUPS — the toggle would be "
        "invisible in the web settings screen" % label
    )

    desktop = (src / "pyobj" / "settings_window.py").read_text(encoding="utf-8")
    assert '"%s"' % label in desktop, (
        "%r not listed in settings_window.py — the toggle would be invisible "
        "in the desktop settings window" % label
    )

    defaults = (src / "pyobj" / "settings.py").read_text(encoding="utf-8")
    assert '"%s": True' % key in defaults, (
        "%s missing from DEFAULT_CONFIG — existing users would not get the key" % key
    )


if __name__ == "__main__":
    test_item_popup_setting_is_registered_everywhere()
    test_item_popup_disabled_still_grants_item()
    test_item_popup_enabled_shows_the_item_that_was_granted()
    test_muted_reviewer_still_grants_one_item()
    test_wishlisted_item_pops_up_while_the_item_pop_up_is_off()
    test_item_not_on_the_wishlist_stays_quiet()
    test_wishlist_pop_up_needs_its_own_setting()
    test_muted_reviewer_silences_the_wishlist_pop_up_too()
    test_item_pop_up_on_covers_a_wishlisted_item()
    test_a_failing_wishlist_popup_keeps_the_rest_of_the_review()
    print("item popup toggle tests: OK")
