"""
Tier-2 scenario: catch a Pokemon and change its moves in the Pokemon PC.

It drives the bridge behind the real page: forget a move, teach one from the level-up
list and one from a TM, lock and unlock. Everything is saved to the DB. With
QtWebEngine installed it also takes a screenshot of the page.

Requires the Tier-2 env:
    source .tier2/env.sh
    python -m harness.scenarios.pc_moves
"""

import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from harness import screenshot
from harness.real_driver import RealDriver

try:
    # Sets Chromium up and imports it before there is a QApplication.
    from harness.checks.probe_real_webengine import _run_javascript, _wait_until
except ImportError:
    _run_javascript = _wait_until = None  # Not installed: the page stays empty.


def _screenshot(window, iid, path):
    """The PC with this Pokemon open."""
    from PyQt6.QtTest import QTest

    window.pending_pc_pokemon = iid
    window.load_screen("pc")
    window.show()
    assert _wait_until(lambda: "pc" in window.ready_screens), "the PC did not load"
    level = "document.getElementById('pc-level').textContent"
    assert _wait_until(
        lambda: _run_javascript(window.webview_pc.page(), level)
    ), "the PC did not show the Pokemon"
    QTest.qWait(300)  # Chromium paints a moment later.
    return screenshot.grab(window, path)


def run(verbose: bool = True, shots_dir=None):
    shots = pathlib.Path(shots_dir) if shots_dir else (
        pathlib.Path(__file__).resolve().parents[2] / ".tier2" / "shots"
    )

    d = RealDriver(webengine=_run_javascript is not None, settings_overrides={
        "battle.automatic_battle": 0,
        "audio.sounds": False,
        "audio.sound_effects": False,
    })
    from harness.fixtures import set_enemy
    from Ankimon.singletons import get_items_window

    s = d.services

    # --- catch a wild Pokemon that has fainted, to edit it ---
    set_enemy(s, d.events, {
        "species": "Pikachu", "level": 20, "hp": 0,
        "moves": ["thundershock", "growl", "quickattack"],
    })
    owned = {p["individual_id"] for p in s.db.get_all_pokemon()}
    d.catch()
    caught = [p for p in s.db.get_all_pokemon() if p["individual_id"] not in owned]
    assert len(caught) == 1, "couldn't catch a Pokemon to edit"
    iid = caught[0]["individual_id"]
    before = list(caught[0]["attacks"])

    # --- change its moves through the bridge, as the page does ---
    window = get_items_window()
    pc = window.pc_bridge

    def saved():
        return s.db.get_pokemon(iid)

    def shown():
        """The moves on the page, which it sends along with every change."""
        return json.dumps([move["m"] for move in pc.getDetails(iid)["moves"]])

    def do(slot, *args):
        answer = slot(iid, *args)
        assert answer["ok"], answer
        if verbose and answer["message"]:
            print(f"  {answer['message']}")
        return answer["details"]

    s.db.add_item("thunderbolt", 1, {"type": "TM"})
    do(pc.forgetMove, len(before) - 1, shown())
    assert saved()["attacks"] == before[:-1]

    choices = pc.getMoveChoices(iid)
    assert [move["m"] for move in choices["tms"]] == ["thunderbolt"], choices["tm_note"]
    new = next(m["m"] for m in choices["level"] if m["m"] not in before)
    do(pc.teachMove, 0, new, shown())
    details = do(pc.teachMove, -1, "thunderbolt", shown())
    after = [new, *before[1:-1], "thunderbolt"]
    assert saved()["attacks"] == after

    # What the player taught is locked, until the player says otherwise.
    assert {m["m"] for m in details["moves"] if m["locked"]} == {new, "thunderbolt"}
    do(pc.lockMove, new, False)
    assert saved()["locked_moves"] == ["thunderbolt"]
    assert not [e for e in d.drain_events() if e["type"] == "error"]

    shot = _screenshot(window, iid, shots / "pc.png") if _run_javascript else None
    window.close()
    if verbose:
        print(f"caught: {caught[0]['name']} ({iid[:8]})")
        print(f"  moves before: {before}")
        print(f"  moves after : {after}")
        print(f"  screenshot  : {shot or 'none, QtWebEngine is not installed'}")
    return {"pokemon": caught[0]["name"], "before": before, "after": after, "pc_png": shot}


if __name__ == "__main__":
    print("pc_moves: OK", run())
