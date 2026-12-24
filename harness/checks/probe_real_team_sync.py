"""Tier-2 WebEngine probe: the Team screen and the Pokémon PC edit the same party.

Reviewer scenario on PR #950: with both open, a party edit in the PC must not be
undone by a later Save on the Team screen. Drives the real Chromium-backed Team
page and the real team seam (the same calls the PC's menu/drag actions make):

1. clean view: a PC edit is pushed into the page, which reloads itself;
2. unsaved draft: the draft is kept and the page says the party moved on;
3. stale save: Save on that draft is refused and the stored party keeps the
   PC's edit;
4. reload: the Reload button takes the stored party and clears the notice;
5. a double save, a release with the picker open, and a party that cannot be read.

Run with a display wrapper on Linux:
    xvfb-run -a python3 -m harness.checks.probe_real_team_sync
"""

from __future__ import annotations

import json
import os
import pathlib
import sys
import time

os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")
os.environ.setdefault(
    "QTWEBENGINE_CHROMIUM_FLAGS",
    "--no-sandbox --disable-gpu --disable-dev-shm-usage",
)

from PyQt6.QtCore import QEventLoop, QTimer
from PyQt6.QtWidgets import QApplication

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from harness.real_env import start_real_session

SEED = {
    "main": {"species": "Gengar", "level": 50},
    "box": [
        {"species": s, "level": 10 + i}
        for i, s in enumerate(["Pikachu", "Bulbasaur", "Squirtle", "Eevee"])
    ],
    "items": {"Pokeball": 5},
}


def _wait_until(predicate, timeout_seconds=15.0):
    """Pump the event loop until ``predicate()`` is true or the timeout passes."""
    deadline = time.monotonic() + timeout_seconds
    app = QApplication.instance()
    while time.monotonic() < deadline:
        if predicate():
            return True
        if app is not None:
            app.processEvents()
        time.sleep(0.02)
    return bool(predicate())


def _run_javascript(page, script, timeout_ms=10_000):
    """Run ``script`` in the page and return its value synchronously."""
    result = {}
    loop = QEventLoop()
    timer = QTimer()
    timer.setSingleShot(True)

    def finish(value):
        """Store the callback value and stop the local loop."""
        result["done"] = True
        result["value"] = value
        loop.quit()

    timer.timeout.connect(loop.quit)
    timer.start(timeout_ms)
    page.runJavaScript(script, finish)
    loop.exec()
    timer.stop()
    if not result.get("done"):
        raise AssertionError("Timed out waiting for QWebEngine JavaScript callback")
    return result.get("value")


def _team_state(page):
    """The page's own snapshot of its team state (see team.js getTeamState)."""
    return _run_javascript(page, "window.getTeamState ? window.getTeamState() : null")


def _click(page, selector, containing=""):
    """Click the first match of ``selector`` whose text contains ``containing``."""
    assert _run_javascript(page, (
        f"(() => {{ const el = [...document.querySelectorAll({json.dumps(selector)})]"
        f".find((e) => e.textContent.includes({json.dumps(containing)}));"
        " el?.click(); return Boolean(el); })()"
    )), f"nothing to click: {selector} {containing}"


def main() -> int:
    """Run the scenario step by step; raise on the first mismatch."""
    session = start_real_session(webengine=True, require_webengine=True)
    from harness.fixtures import seed_db
    from Ankimon.ankimon_items_web.shop_obj import SCREEN_TEAM
    from Ankimon.functions import team_functions
    from Ankimon.singletons import get_items_window

    db = session.services.db
    seed_db(SEED, db)
    boxed = [r[0] for r in db.execute(
        "SELECT individual_id FROM captured_pokemon WHERE is_main = 0 ORDER BY rowid"
    ).fetchall()]
    first, second, third, fourth = boxed[:4]
    assert team_functions.add_to_party(db, first).ok

    def team():
        """Ordered ids in the team table."""
        return [r["individual_id"] for r in db.get_team()]

    window = get_items_window()
    assert session.services.items_web is window, "services.items_web must point at the shell"
    window.load_screen(SCREEN_TEAM)
    window.show()
    assert _wait_until(lambda: SCREEN_TEAM in window.ready_screens), "Team page never loaded"
    page = window.webview_team.page()

    def until(**expected):
        """Wait for the page to report ``expected``; return its whole state."""
        assert _wait_until(lambda: all(
            (_team_state(page) or {}).get(k) == v for k, v in expected.items()
        )), (expected, _team_state(page))
        return _team_state(page)

    def text(selector):
        """Text of one element."""
        return _run_javascript(page, f"document.querySelector({json.dumps(selector)})?.textContent") or ""

    def remove_first():
        """Take the Pokémon out of the first slot, on the page only."""
        _click(page, "#slot-0")
        _click(page, "#menu button", "Remove")

    base = team()  # the seed may already hold the main Pokémon in slot 1
    until(team=base, ids=base)

    # 1. Clean view: a PC edit is pushed and the page follows.
    assert team_functions.add_to_party(db, second).ok
    until(team=base + [second], ids=base + [second], changes=0, outdated=False)

    # 2. A draft survives a PC edit, and the notice says that the team changed.
    remove_first()
    draft = until(team=(base + [second])[1:])
    assert draft["changes"] > 0, draft
    assert team_functions.add_to_party(db, third).ok
    state = until(outdated=True)
    assert state["team"] == draft["team"], state
    assert "changed elsewhere" in text("#team-notice"), text("#team-notice")
    assert _run_javascript(page, "document.querySelectorAll('#team-notice img').length") == 1

    # 3. Saving that draft is refused; the PC's edit stays stored.
    _click(page, "#save-btn")
    until(saving=False, outdated=True)
    assert team() == base + [second, third], team()

    # 4. An edit made while Reload waits for its answer is kept, and stays outdated.
    assert text("#discard-btn") == "Reload"
    _run_javascript(page, (
        "(() => { document.getElementById('discard-btn').click();"
        " document.querySelector('#slot-0').click();"
        " [...document.querySelectorAll('#menu button')]"
        ".find((b) => b.textContent.includes('Remove')).click(); })(); true"
    ))
    settle = time.monotonic() + 1
    _wait_until(lambda: time.monotonic() > settle)
    state = _team_state(page)
    assert state["changes"] > 0 and state["outdated"] is True, state
    assert state["team"] == draft["team"], state

    # Reload takes the stored team and clears the notice.
    _click(page, "#discard-btn")
    until(team=team(), changes=0, outdated=False)
    assert text("#team-notice") == ""

    # 5. Two clicks on Save are one save, and it is not taken for a stale one.
    remove_first()
    until(outdated=False, team=team()[1:])
    _run_javascript(page, "(() => { const b = document.getElementById('save-btn'); b.click(); b.click(); })(); true")
    state = until(changes=0, saving=False)
    assert state["outdated"] is False and state["ids"] == team(), (state, team())

    # 6. Releasing a boxed Pokémon does not touch the team: a draft stays saveable,
    #    and an open picker stops offering the one that is gone.
    remove_first()
    assert until(outdated=False)["changes"] > 0
    empty = _run_javascript(page, "[...document.querySelectorAll('.slot')].at(-1).id")
    _click(page, f"#{empty}")
    assert _wait_until(lambda: fourth in ((_team_state(page) or {}).get("roster") or [])), _team_state(page)
    assert db.release_pokemon(fourth, db.get_pokemon(fourth))
    team_functions.notify_team_screen()
    assert _wait_until(lambda: fourth not in ((_team_state(page) or {}).get("roster") or [fourth])), _team_state(page)
    assert _team_state(page)["outdated"] is False
    _click(page, "[data-act=close-picker]")
    _click(page, "#save-btn")
    until(changes=0, saving=False, ids=team())
    assert team_functions.add_to_party(db, first).ok or first in team()
    until(team=team())

    # 7. An update that could not be read never replaces the team on screen.
    shown = team()
    assert shown
    real_read = db.get_pokemons_by_individual_ids

    def unreadable(ids):
        """Fail the member read like a locked database."""
        raise RuntimeError("database is locked")

    db.get_pokemons_by_individual_ids = unreadable
    try:
        window.notify_team_changed()
        state = until(outdated=True)
        assert state["team"] == shown and state["loadFailed"] is False, state

        # 8. A page that opens on an unreadable team says so and cannot save,
        #    also after a change, neither with the button nor with Ctrl+S.
        window.push_screen_data()
        until(loadFailed=True, team=[])
        assert "could not be loaded" in text("#team-notice"), text("#team-notice")
        db.get_pokemons_by_individual_ids = real_read  # the picker needs it
        _click(page, "#slot-0")
        assert _wait_until(lambda: (_team_state(page) or {}).get("roster")), _team_state(page)
        _click(page, "#roster .pick")
        assert until(loadFailed=True)["changes"] == 1
        assert _run_javascript(page, "document.getElementById('save-btn').disabled") is True
        _run_javascript(page, "document.dispatchEvent(new KeyboardEvent('keydown', { key: 's', ctrlKey: true, bubbles: true })); true")
        until(saving=False)
        assert team() == shown, team()
    finally:
        db.get_pokemons_by_individual_ids = real_read

    # 9. Reload brings the team back once it can be read again.
    _click(page, "#discard-btn")
    until(team=shown, loadFailed=False, changes=0)

    print("probe_real_team_sync: OK", flush=True)
    # Same exit path as probe_real_webengine: close the shell so its pages are
    # released before the QWebEngine profile goes away at interpreter exit.
    window.close()
    QApplication.instance().processEvents()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
