"""Tier-2 WebEngine probe: the Leaderboard screen in the real web shell.

Plays the server with made-up trainers, so it needs no connection, and checks that:

* the ranking loads, goes on while the player scrolls, and sorts by a heading;
* the player's own row stays in reach, and a click on it goes to their place;
* a name with markup in it is only text;
* a trainer can become a friend and be hidden, and both are saved;
* a server that doesn't answer leaves a message and no rows;
* no row, name or button is cut off at 1180 x 720, 840 x 590 and 420 x 640.

Run (Tier-2 environment; xvfb-run on Linux):
    python -m harness.checks.probe_real_leaderboard
Set ANKIMON_PROOF_SCREENSHOTS to a folder to keep pictures.
"""

from __future__ import annotations

import json
import os
import pathlib
import sys

# Configures Chromium and imports WebEngine before creating QApplication.
from harness.checks.probe_real_webengine import _run_javascript, _wait_until
from harness.real_env import start_real_session

SIZES = [(1180, 720), (840, 590), (420, 640)]
TOTAL = 400
MINE = 334
NAMES = {1: "<img src=x onerror=boom()>", 2: "Guilherme.Entringer W"}


def _trainer(rank):
    return {
        "username": "Red" if rank == MINE else f"user{rank}",
        "trainerName": NAMES.get(rank, f"Trainer {rank}"),
        "trainerRank": "Rookie",
        "trainerSprite": "ash.png",
        "rank": rank,
        "score": 900_000 - rank * 1000,
        "level": 1 + rank % 60,
        "amountPokemon": 40_000 - rank,
        "shinies": rank % 90,
        "pokedexEntries": 1300 - rank,
        "highestLevel": 100,
        "pointsNeeded": 1000 if rank > 1 else 0,
        "lastSyncedAt": None,
    }


def _server(asked, online):
    def get(path, **query):
        asked.append((path, query))
        if not online["on"]:
            raise OSError("offline")
        if path == "events":
            return {
                "winners": [
                    {"username": "user2", "period": "week", "end": "2026-12-28"}
                ]
            }
        if path == "profile":
            return {
                "progress": {"points": [{"rank": r} for r in (9, 9, 7, 6, 6, 5, 4)]}
            }
        ranks = list(range(1, TOTAL + 1))
        if "friends" in query:
            names = json.loads(query["friends"])
            ranks = [r for r in ranks if _trainer(r)["username"] in names]
        if query["sort"] == "level":
            ranks.sort(
                key=lambda r: _trainer(r)["level"], reverse=query["order"] == "desc"
            )
        if query.get("search"):
            ranks = [r for r in ranks if query["search"] in _trainer(r)["trainerName"]]
        start = (query["page"] - 1) * query["limit"]
        return {
            "leaderboard": [_trainer(r) for r in ranks[start : start + query["limit"]]],
            "total": len(ranks),
            "pinned": _trainer(MINE) if query.get("pin") == "Red" else None,
        }

    return get


def main() -> int:
    session = start_real_session(first_run=True, webengine=True, require_webengine=True)
    settings = session.services.settings
    settings.set("leaderboard.username", "Red")

    from Ankimon.ankimon_leaderboard_web import leaderboard_data
    from Ankimon.singletons import get_items_window

    asked, online = [], {"on": True}
    leaderboard_data._get = _server(asked, online)

    window = get_items_window()
    window.load_screen("leaderboard")
    window.resize(*SIZES[0])
    window.show()
    page = window.webview_leaderboard.page()

    def js(code):
        return _run_javascript(page, code)

    def until(code, what):
        assert _wait_until(lambda: js(code)), what

    def shot(name):
        folder = os.environ.get("ANKIMON_PROOF_SCREENSHOTS")
        if folder:
            pathlib.Path(folder).mkdir(parents=True, exist_ok=True)
            _wait_until(lambda: False, 0.4)
            window.grab().save(str(pathlib.Path(folder) / f"{name}.png"))

    first = "document.querySelector('#rows .label')?.textContent"
    until("document.querySelectorAll('#rows tr').length === 50", "no ranking")
    assert js(first) == NAMES[1], "the first name is not the text that was sent"
    assert js("document.querySelectorAll('#rows .label img').length") == 0
    until(
        "document.querySelectorAll('#rows .won').length === 1", "no mark for a winner"
    )
    assert js("document.querySelector('#mine .rank').innerText.trim()") == str(MINE)
    assert "1,000 points" in js("byId('help-text').textContent") or not js(
        "byId('set-up').classList.contains('hidden')"
    )

    js("document.querySelector('.content-scroll').scrollTop = 1e6; true")
    until(
        "document.querySelectorAll('#rows tr').length >= 100", "scrolling loads no more"
    )

    js("byId('mine').click(); true")
    until(
        "document.querySelector('#rows tr.me.current') !== null", "own place not shown"
    )
    assert js("byId('mine').classList.contains('hidden')"), "the player is there twice"
    ranks = js(
        "Array.from(document.querySelectorAll('#rows .rank')).map(c => Number(c.innerText))"
    )
    assert ranks == list(range(int(ranks[0]), int(ranks[-1]) + 1)), ranks

    js("document.querySelector('[data-sort=level]').click(); true")
    until("document.querySelector('#rows .level')?.textContent === '60'", "not sorted")
    assert (
        js("document.querySelector('th.level').getAttribute('aria-sort')")
        == "descending"
    )

    js("show('global'); true")
    until(f"{first} === {json.dumps(NAMES[1])}", "Global did not open")
    js("rowOf('user2').click(); true")
    until("!byId('history').classList.contains('hidden')", "no rank history")
    assert js("byId('trainer-name').textContent") == NAMES[2]
    shot("trainer")
    js("byId('friend').click(); true")
    until("byId('friend').textContent === 'Remove friend'", "no friend was added")
    assert settings.get("leaderboard.friends") == ["user2"]
    js("byId('trainer').close(); show('friends'); true")
    until("document.querySelectorAll('#rows tr').length === 2", "friends are not alone")

    js("show('global'); true")
    until("document.querySelectorAll('#rows tr').length === 50", "Global did not open")
    js("rowOf('user3').click(); byId('hide').click(); true")
    until(
        "!rowOf('user3') && !byId('show-hidden').classList.contains('hidden')",
        "not hidden",
    )
    assert settings.get("leaderboard.hidden") == ["user3"]

    for width, height in SIZES:
        window.resize(width, height)
        assert _wait_until(lambda w=width: js("innerWidth") == w), "no resize"
        for sprites in (True, False):
            js(
                f"document.body.classList.toggle('ankimon-sprites-hidden', {str(not sprites).lower()}); true"
            )
            cut = js(
                """Array.from(document.querySelectorAll('#board, #mine, .page-help, .px-button, .top-bar'))
                    .filter(e => e.offsetParent && !e.closest('dialog'))
                    .filter(e => { const r = e.getBoundingClientRect(); return r.left < 0 || r.right > innerWidth + 1; })
                    .map(e => e.id || e.className)"""
            )
            assert not cut, f"cut off at {width} x {height}: {cut}"
        shot(f"global-{width}")

    online["on"] = False
    js("show('week'); true")
    until(
        "byId('note').textContent.includes(\"can't be reached\")", "no message offline"
    )
    assert js("document.querySelectorAll('#rows tr').length") == 0
    online["on"] = True
    js("show('month'); true")
    until("document.querySelectorAll('#rows tr').length > 40", "it did not come back")
    assert {q["period"] for p, q in asked if p == "leaderboard"} == {
        "all",
        "week",
        "month",
    }

    window.close()
    print("probe_real_leaderboard: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
