"""Tier-2 WebEngine probe: the menu behind the title, on every web screen (#1216).

Sends real key presses and clicks to all eleven screens of the web shell and
checks that:

* each screen shows the same title and the same ten places at 1180 x 720,
  840 x 590 and 420 x 640, and neither they nor the menu's frame are cut off;
* left and right visit every place, and up and down stay in their column, also in
  the shorter one;
* the title has the same room at both ends, and its sparkle touches nothing;
* the title is in the same place on every screen, unless the sidebar is folded;
* there is one cursor for the mouse and the keys. It starts on the current
  place and stays in view, also on the title;
* Escape, Tab, a click on the dimmed page and the current place close the menu
  and give the focus back to the title;
* only a click, Enter or Space opens the menu. Pointing at the title and the
  arrow keys don't;
* the page's own shortcuts wait while the menu is open;
* the pending review mark shows on every screen and can go away again;
* leaving Settings asks about unsaved edits, leaving Ankidex saves its
  preferences and leaving Backup Manager cancels an open confirmation.

Run (Tier-2 environment; xvfb-run on Linux):
    python -m harness.checks.probe_real_menu_selector
Set ANKIMON_PROOF_SCREENSHOTS to a folder to keep pictures of each screen.
"""

from __future__ import annotations

import os
import pathlib
import sys

# Configures Chromium and imports WebEngine before creating QApplication.
from harness.checks.probe_real_webengine import _run_javascript, _wait_until
from harness.real_env import start_real_session

PLACES = [
    "items",
    "ankidex",
    "team",
    "pc",
    "profile",
    "leaderboard",
    "settings",
    "mobile",
    "update_manager",
    "backup_manager",
]
COLUMNS = 2
SIZES = [(1180, 720), (840, 590), (420, 640)]
STATE = """
    (() => {
        const find = id => document.getElementById(id);
        const box = element => {
            const {left, top, right, bottom} = element.getBoundingClientRect();
            return right > left && left >= 0 && top >= 0
                && right <= innerWidth + 0.5 && bottom <= innerHeight + 0.5;
        };
        const menu = find('nav-menu');
        const reachable = element => {
            const {left, top, width, height} = element.getBoundingClientRect();
            const hit = document.elementFromPoint(left + width / 2, top + height / 2);
            return box(element) && element.contains(hit);
        };
        const items = [...menu.querySelectorAll('[role="menuitem"]')];
        const places = selector => items.filter(item => item.matches(selector))
            .map(item => item.dataset.screen);
        return {
            size: [innerWidth, innerHeight],
            open: !menu.classList.contains('hidden'),
            expanded: find('nav-trigger').getAttribute('aria-expanded'),
            title: reachable(find('nav-trigger')),
            focus: document.activeElement === find('nav-trigger')
                ? 'title' : places(':focus')[0] ?? null,
            places: places('*'),
            visible: items.filter(reachable).length,
            framed: box(menu),
            cursor: places('.current'),
            here: places('[aria-current="true"]'),
            columns: new Set(items.map(item => item.offsetLeft)).size,
            marks: [...document.querySelectorAll('#nav-switcher .px-alert:not([hidden])')]
                .map(mark => mark.getAttribute('aria-label')),
        };
    })()
"""


def main() -> int:
    session = start_real_session(first_run=True, webengine=True, require_webengine=True)
    from PyQt6.QtCore import QPoint, Qt
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QApplication

    from Ankimon import update_notice
    from Ankimon.singletons import get_items_window

    db = session.services.db
    settings = session.services.settings
    window = get_items_window(backup_manager=session.Ankimon.backup_manager)
    window.show()
    shots = os.environ.get("ANKIMON_PROOF_SCREENSHOTS")

    def js(script):
        return _run_javascript(window.stack.currentWidget().page(), script)

    def wait(condition, message):
        assert _wait_until(condition), (window.current_screen, message, js(STATE))

    def press(key, modifier=Qt.KeyboardModifier.NoModifier):
        QTest.keyClick(window.stack.currentWidget().focusProxy(), key, modifier)

    def click(x, y):
        QTest.mouseClick(
            window.stack.currentWidget().focusProxy(),
            Qt.MouseButton.LeftButton,
            pos=QPoint(int(x), int(y)),
        )

    def move_mouse(point):
        # The starter window of a new profile can lie there and take the mouse.
        for other in QApplication.topLevelWidgets():
            if other is not window:
                other.hide()
        QApplication.processEvents()  # Hiding takes effect here.
        QTest.mouseMove(window.stack.currentWidget().focusProxy(), point)

    def click_on(selector):
        click(
            *js(f"""
            (() => {{
                const box = document.querySelector('{selector}').getBoundingClientRect();
                return [box.left + box.width / 2, box.top + box.height / 2];
            }})()
            """)
        )

    def expect(message, **wanted):
        """Wait until the menu reaches this state. Key events arrive async."""
        wait(lambda: wanted.items() <= (js(STATE) or {}).items(), (message, wanted))
        return js(STATE)

    def open_screen(screen):
        window.load_screen(screen)
        assert _wait_until(lambda: screen in window.ready_screens), screen
        assert window.windowTitle() == "Ankimon", (screen, window.windowTitle())
        wait(
            lambda: js("document.body.classList.contains('shell-mode')"),
            "the menu was not wired",
        )
        window.stack.currentWidget().setFocus()

    def open_menu():
        js("document.getElementById('nav-trigger').focus()")
        press(Qt.Key.Key_Return)
        return expect("Enter opens the menu", open=True, expanded="true")

    # Two reviews wait, so every screen must show the mark twice: on the title
    # and on Mobile & Web Reviews.
    review = {"cid": 1, "ease": 3, "time": 4000, "type": 1}
    assert db.queue_mobile_battles([{"id": 1, **review}, {"id": 2, **review}]) == 2

    titles = set()
    spots = {}
    for screen in [*PLACES, "history"]:
        # Battle History belongs to Mobile & Web Reviews.
        here = "mobile" if screen == "history" else screen
        window.resize(*SIZES[0])
        open_screen(screen)
        expect("the pending reviews have a mark", marks=["2 battles are waiting"] * 2)
        # Updates have one too, on every page that is loaded, and the title says both.
        update_notice.set_waiting("version", True)
        expect(
            "waiting updates have a mark",
            marks=[
                "2 battles are waiting. A new version is waiting",
                "2 battles are waiting",
                "A new version is waiting",
            ],
        )
        update_notice.clear_waiting()
        expect("the mark goes away", marks=["2 battles are waiting"] * 2)
        for size in SIZES:
            window.resize(*size)
            wait(lambda size=size: js("[innerWidth, innerHeight]") == list(size), size)
            assert js(STATE)["title"], (screen, size, "the title is out of reach")
            titles.add(
                js("""
                (() => {
                    const style = getComputedStyle(document.querySelector('#nav-trigger h1'));
                    return [style.fontFamily, style.fontSize, style.fontWeight,
                        document.querySelector('#nav-trigger h1').offsetHeight].join();
                })()
                """)
            )
            room = js("""
                (() => {
                    const title = document.getElementById('nav-trigger');
                    const box = part => title.querySelector(part).getBoundingClientRect();
                    const words = document.createRange();
                    words.selectNodeContents(title.querySelector('h1'));
                    const name = words.getBoundingClientRect(), picture = box('.app-logo');
                    const mark = box('.px-alert'), arrow = box('.nav-chevron');
                    const {left, right} = title.getBoundingClientRect();
                    return {
                        // Update Manager hides its picture when the sprites are missing.
                        ends: [(picture.width ? picture : name).left - left, right - arrow.right],
                        mark: [mark.left - name.right, arrow.left - mark.right],
                        spot: [left, right, title.getBoundingClientRect().top].map(Math.round),
                    };
                })()
            """)
            assert abs(room["ends"][0] - room["ends"][1]) < 1, (screen, size, room)
            assert min(room["mark"]) >= 8, (screen, size, "the title is cramped", room)
            if size[0] > 760:
                spot = spots.setdefault(size, room["spot"])
                assert room["spot"] == spot, (
                    screen,
                    size,
                    "the title moves",
                    spot,
                    room,
                )
            if shots:
                directory = pathlib.Path(shots)
                directory.mkdir(parents=True, exist_ok=True)
                name = f"{screen}-{size[0]}"
                QTest.qWait(120)
                window.grab().save(str(directory / f"{name}-closed.png"))
            state = open_menu()
            assert state["places"] == PLACES, (screen, state)
            assert state["visible"] == len(PLACES), (screen, state)
            assert state["framed"] and state["columns"] == COLUMNS, (screen, state)
            assert state["cursor"] == state["here"] == [here], (screen, state)
            assert state["focus"] == here, (screen, state)
            if shots:
                QTest.qWait(120)
                window.grab().save(str(directory / f"{name}-open.png"))
            press(Qt.Key.Key_Escape)
            expect("Escape closes", open=False, expanded="false", focus="title")
            assert js("""
                (() => {
                    const title = document.getElementById('nav-trigger');
                    const cursor = getComputedStyle(title, '::before');
                    return cursor.content !== 'none' &&
                        title.getBoundingClientRect().left + parseFloat(cursor.left) >= 0;
                })()
            """), (screen, size, "the title's cursor is cut off")

        # This page keeps its place while the title has the focus, but shows no
        # second cursor there.
        if screen == "mobile":
            js("document.querySelector('.command .px-name').focus()")
            open_menu()
            press(Qt.Key.Key_Escape)
            expect("Escape closes", open=False, focus="title")
            cursors = js("""
                [...document.querySelectorAll('#nav-trigger, .current .px-name')]
                    .map(name => getComputedStyle(name, '::before').content !== 'none')
            """)
            assert cursors == [True, False], (screen, "cursors", cursors)

        # The sparkle on the title hides while the menu shows its own, in every
        # frame of the twinkle.
        open_menu()
        shown = js("""
            (() => {
                const mark = document.querySelector('#nav-trigger .px-alert');
                const moves = document.getAnimations()
                    .filter(move => move.effect.target === mark);
                const shown = [];
                for (let percent = 0; percent < 100; percent += 2) {
                    for (const move of moves) {
                        move.currentTime = move.effect.getComputedTiming().duration * percent / 100;
                    }
                    for (const part of ['::before', '::after']) {
                        if (getComputedStyle(mark, part).visibility !== 'hidden') shown.push(part + percent);
                    }
                }
                return shown;
            })()
        """)
        assert not shown, (screen, "the title's sparkle shines through", shown)
        press(Qt.Key.Key_Escape)
        expect("Escape closes", open=False)

        # Right visits all of them, wraps around and never leaves two cursors. Up
        # and down stay in their column and wrap around there. Each screen starts at
        # its own place, so together they try both columns from every row.
        open_menu()
        start = PLACES.index(here)
        for place in PLACES[start + 1 :] + PLACES[: start + 1]:
            press(Qt.Key.Key_Right)
            expect("Right moves the cursor", focus=place, cursor=[place])
        column = PLACES[start % COLUMNS :: COLUMNS]
        row = column.index(here)
        for place in column[row + 1 :] + column[: row + 1]:
            press(Qt.Key.Key_Down)
            expect("Down stays in the column", focus=place, cursor=[place])
        for key, place in (
            (Qt.Key.Key_Up, column[row - 1]),
            (Qt.Key.Key_Down, here),
            (Qt.Key.Key_Left, PLACES[start - 1]),
        ):
            press(key)
            expect("the arrows move in two directions", focus=place, cursor=[place])
        press(Qt.Key.Key_Home)
        expect("Home", focus="items")
        press(Qt.Key.Key_Left)
        expect("Left wraps", focus="backup_manager", cursor=["backup_manager"])

        # The mouse moves the same cursor.
        for place in ("team", "profile"):
            point = QPoint(
                *js(f"""
                (() => {{
                    const box = document.querySelector('[data-screen="{place}"][role="menuitem"]')
                        .getBoundingClientRect();
                    return [Math.round(box.left + 60), Math.round(box.top + 12)];
                }})()
            """)
            )
            move_mouse(point)
            expect("the mouse moves the cursor", focus=place, cursor=[place])
        press(Qt.Key.Key_End)

        # "/" is a search shortcut on some screens. It must not take the focus.
        press(Qt.Key.Key_Slash)
        QTest.qWait(30)
        expect("shortcuts wait", open=True, focus="backup_manager")
        press(Qt.Key.Key_Tab)
        expect("Tab closes", open=False)

        # Even a very short window has room for all of them.
        window.resize(420, 300)
        wait(lambda: js("innerHeight") == 300, "resize")
        state = open_menu()
        assert state["visible"] == len(PLACES), (screen, "cut off", state)
        assert state["framed"], (screen, "cut off", state)
        window.resize(*SIZES[0])
        wait(lambda: js("innerWidth") == SIZES[0][0], "resize back")

        # A click on the dimmed page closes, and so does the current place. It covers
        # the page, so the click can't press anything on it.
        assert js("""
            document.elementFromPoint(innerWidth - 20, innerHeight - 20)
                === document.getElementById('nav-menu')
        """), (screen, "the page is not covered")
        click(SIZES[0][0] - 20, SIZES[0][1] - 20)
        expect("a click on the dimmed page closes", open=False, focus="title")

        # The title has the focus now. Only a click may open the menu again.
        for key in (Qt.Key.Key_Down, Qt.Key.Key_Up):
            js("document.getElementById('nav-trigger').focus()")
            press(key)
            QTest.qWait(30)
            assert not js(STATE)["open"], (screen, "an arrow key opened the menu")
        # Team has no sidebar, so its title starts further to the right.
        title = 44 + round(
            js("document.getElementById('nav-trigger').getBoundingClientRect().left")
        )
        for x in (title + 240, title + 140, title + 60, title):
            move_mouse(QPoint(x, 34))
        QTest.qWait(100)
        assert js("document.getElementById('nav-trigger').matches(':hover')"), screen
        assert not js(STATE)["open"], (screen, "pointing at the title opened the menu")
        open_menu()
        if screen != "history":
            js("window.sameVisit = true")
            press(Qt.Key.Key_Return)
            expect("the current place closes the menu", open=False, focus="title")
            assert window.current_screen == screen and js("window.sameVisit") is True
        else:
            press(Qt.Key.Key_Return)
            wait(lambda: window.current_screen == "mobile", "History opens Mobile")
    assert len(titles) == 1, f"the title differs between screens: {titles}"

    # The mark goes away with the last review.
    db.execute("DELETE FROM pending_mobile_battles")
    db._get_connection().commit()
    assert db.get_pending_mobile_count() == 0
    window._run_live_refresh()
    expect("no reviews, no mark", marks=[])

    # A real click travels, and Ankidex keeps its preferences on the way out.
    open_screen("ankidex")
    choices = "document.querySelectorAll('#sort-menu [data-sort]')"
    wait(lambda: js(f"{choices}.length > 1"), "sort")
    js(f"{choices}[1].click()")
    chosen = js("window.getAnkidexState().sortMode")
    assert settings.get("ankidex.sortMode") != chosen
    click_on("#nav-trigger")
    expect("a click opens", open=True)
    click_on('[data-screen="settings"][role="menuitem"]')
    wait(lambda: window.current_screen == "settings", "the click did not travel")
    assert settings.get("ankidex.sortMode") == chosen, "Ankidex preferences were lost"

    # Settings asks before it drops an edit. Stay keeps the page and the edit.
    prompt = "Boolean(document.querySelector('.wishlist-modal-backdrop'))"
    wait(
        lambda: js(
            "Boolean(document.querySelector('[data-key=\"trainer.name\"] input'))"
        ),
        "form",
    )
    js("""
        (() => {
            const name = document.querySelector('[data-key="trainer.name"] input');
            name.value = 'Red';
            name.dispatchEvent(new Event('input', {bubbles: true}));
        })()
    """)
    for answer, lands_on in (("Stay", "settings"), ("Discard", "items")):
        open_menu()
        press(Qt.Key.Key_Home)
        expect("Home", focus="items")
        press(Qt.Key.Key_Return)
        wait(lambda: js(prompt), "Settings left without asking")
        assert window.current_screen == "settings"
        assert js("document.activeElement.textContent") == "Stay", (
            "prompt needs the focus"
        )
        js(f"""
            [...document.querySelectorAll('.wishlist-modal-backdrop button')]
                .find(button => button.textContent === '{answer}').click()
        """)
        wait(lambda goal=lands_on: window.current_screen == goal, answer)
        if answer == "Stay":
            expect("Stay returns to the title", focus="title")
    assert settings.get("trainer.name") != "Red"

    # The shell keeps each page. Back on Settings, the arrow keys move its rows
    # and don't open the menu that the player left through.
    open_screen("settings")
    expect("the title lost the focus on the way out", open=False, focus=None)
    press(Qt.Key.Key_Down)
    wait(lambda: js("Boolean(document.querySelector('.setting-row.current'))"), "rows")
    assert not js(STATE)["open"]

    # The rows of Settings keep one cursor when the mouse takes over from the keys.
    js("document.querySelector('.setting-row.current .px-name').focus()")
    press(Qt.Key.Key_Down)
    point = QPoint(
        *js("""
        (() => {
            const rows = [...document.querySelectorAll('.setting-row:not(.current)')]
                .filter(row => row.getClientRects().length);
            const box = rows.at(-1).getBoundingClientRect();
            return [Math.round(box.left + 300), Math.round(box.top + box.height / 2)];
        })()
        """)
    )
    move_mouse(point)
    QTest.qWait(100)
    cursors = js("""
        [...document.querySelectorAll('#settings-content .px-name')]
            .filter(name => getComputedStyle(name, '::before').content !== 'none').length
    """)
    assert cursors == 1, f"Settings shows {cursors} cursors"

    # Leaving Backup Manager cancels its confirmation.
    open_screen("backup_manager")
    wait(
        lambda: js("!document.getElementById('manual-backup-btn').disabled"), "backups"
    )
    hidden = "document.getElementById('backup-modal').classList.contains('hidden')"
    js("document.getElementById('manual-backup-btn').click()")
    assert not js(hidden), "no confirmation to cancel"
    js('document.querySelector(\'[role="menuitem"][data-screen="items"]\').click()')
    wait(lambda: window.current_screen == "items", "navigation")
    open_screen("backup_manager")
    wait(lambda: js(hidden), "the confirmation outlived the page")

    print(
        f"probe_real_menu_selector: OK ({len(PLACES)} places on {len(PLACES) + 1} "
        f"screens, {len(SIZES)} sizes)"
    )
    window.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
