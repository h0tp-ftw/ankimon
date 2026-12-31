"""Tier-2 WebEngine probe: the real AnkiSync window and the strip in the reviewer.

Opens each step through the real presenter and answers it with real key presses
and clicks. Checks that closing or pressing Enter too early never decides
anything, that the words come back as typed, that names are never read as HTML,
that the window fits its page, that a question also opens when a web page asks it, and
that the strip leaves the keyboard to the card.

Run (Tier-2 environment; xvfb-run on Linux):
    python -m harness.checks.probe_real_ankisync [folder for pictures]
"""

from __future__ import annotations

import json
import os
import pathlib
import sys
import time
from types import SimpleNamespace
from unittest.mock import Mock, patch

# WebEngine must be configured and imported before QApplication is constructed.
os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")
os.environ.setdefault(
    "QTWEBENGINE_CHROMIUM_FLAGS",
    "--no-sandbox --disable-gpu --disable-dev-shm-usage",
)

from PyQt6.QtCore import QPoint, Qt, QTimer
from PyQt6.QtTest import QTest
from PyQt6.QtWebEngineWidgets import QWebEngineView  # noqa: F401
from PyQt6.QtWidgets import QApplication, QDialog, QVBoxLayout, QWidget

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from harness.checks.probe_real_webengine import _run_javascript, _wait_until
from harness.real_env import start_real_session

native_exec = QDialog.exec
Key = Qt.Key
MAIN = {
    "name": "eevee",
    "level": 28,
    "id": 133,
    "shiny": False,
    "gift": False,
    "gender": "F",
}
HERE = {
    "id": "",
    "trainer": "Rowan",
    "level": 10,
    "xp": 105,
    "cash": 500,
    "main": MAIN,
    "caught": 41,
    "badges": 3,
    "items": 23,
    "pending": 0,
}
THERE = dict(
    HERE, level=11, xp=208, cash=628, caught=44, items=25, main=dict(MAIN, level=29)
)
STARTER = dict(HERE, trainer="Ash", level=1, cash=100, caught=1, badges=0, items=2)
STARTER["main"] = dict(MAIN, name="pikachu", id=25, level=5)
THIRD = dict(HERE, cash=1204, caught=42, items=19, main=dict(STARTER["main"], level=24))
EARLIER = [
    dict(HERE, cash=390, caught=40, main=dict(MAIN, level=27)),
    dict(HERE, level=9, cash=240, caught=38, badges=2, main=dict(MAIN, level=26)),
    dict(HERE, level=9, cash=95, caught=35, main=dict(STARTER["main"], level=24)),
    dict(HERE, level=8, cash=1204, caught=31, main=dict(STARTER["main"], level=22)),
    dict(HERE, level=7, cash=880, caught=28, main=dict(STARTER["main"], level=21)),
    dict(HERE, level=7, cash=640, caught=27, main=dict(STARTER["main"], level=19)),
]
for age, hours in enumerate((0, 6.6, 21.5, 46.6, 58.2, 71.2)):
    # Each some hours before the evening of yesterday
    evening = time.mktime((*time.localtime()[:3], 18, 40, 0, 0, 0, -1)) - 24 * 3600
    EARLIER[age]["played"] = int((evening - hours * 3600) * 1000)


class Popup:
    """The open window, driven the way a player would."""

    def __init__(self, window, folder):
        self.window = window
        self.folder = folder

    def js(self, script):
        return _run_javascript(self.window._page, f"(() => {{ return {script}; }})()")

    def has(self, text):
        return text in self.js("document.body.innerText")

    def press(self, *keys):
        for key in keys:
            QTest.keyClick(self.window._view.focusProxy(), key)
            QTest.qWait(30)

    def type(self, text):
        QTest.keyClicks(self.window._view.focusProxy(), text)
        QTest.qWait(60)

    def click(self, text):
        """A real click on the control that says ``text`` or has it as its label."""
        self.click_at(
            "(() => { const node = [...document.querySelectorAll('button')]"
            f".find(node => node.textContent.includes({json.dumps(text)})"
            f" || node.getAttribute('aria-label') === {json.dumps(text)});"
            " if (!node) return null; const box = node.getBoundingClientRect();"
            " return [box.x + box.width / 2, box.y + box.height / 2]; })()"
        )

    def click_at(self, script):
        """A real click on the point that ``script`` returns."""
        # Expanding the join form from 6 to 12 inputs triggers an async fit() resize.
        # Wait until the viewport matches the page height before reading coordinates.
        assert _wait_until(
            lambda: self.js(
                "innerHeight >= Math.ceil("
                "document.getElementById('page')?.getBoundingClientRect().height)"
            )
        ), "Window did not resize to fit the page"
        spot = self.js(script)
        assert spot, f"Nothing to click: {script}"
        QTest.mouseClick(
            self.window._view.focusProxy(),
            Qt.MouseButton.LeftButton,
            pos=QPoint(*map(round, spot)),
        )
        QTest.qWait(60)

    def disabled(self, text):
        return self.js(
            "[...document.querySelectorAll('button')]"
            f".find(node => node.textContent === {json.dumps(text)}).disabled"
        )

    def settled(self):
        """What was just pasted can have grown the page, and the window is resized
        to it while the next click is measured. Wait until they agree on a size,
        as ``drive`` asks of a fresh step."""
        assert _wait_until(
            lambda: self.js(
                "[innerHeight - Math.ceil(document.getElementById('page')"
                ".getBoundingClientRect().height),"
                " document.documentElement.scrollWidth - innerWidth]"
            )
            == [0, 0],
            5,
        ), "the window did not take the size of its page"
        QTest.qWait(60)

    def picture(self, name):
        if self.folder:
            QTest.qWait(150)
            self.window.grab().save(str(self.folder / f"{name}.png"))


def main(folder=None):
    session = start_real_session(first_run=True, webengine=True, require_webengine=True)
    from Ankimon.gui_presenter import QtPresenter
    from Ankimon.pyobj.ankisync_window import AnkiSyncWindow
    from Ankimon.sync_code import check_pairing_code, format_pairing_code
    from Ankimon.ui_port import BACK

    app = session.app
    # The harness turns modal dialogs off at boot. This check needs them.
    QDialog.exec = lambda dialog: native_exec(dialog)
    ui = QtPresenter()
    windows, failures, cards = [], [], {}

    def during(act, ask):
        """Run ``act`` on the window that ``ask`` opens, and return its answer."""

        deadline = time.monotonic() + 10

        def drive():
            window = app.activeModalWidget()
            if window is None and time.monotonic() < deadline:
                QTimer.singleShot(20, drive)  # A page asks a moment later.
                return
            assert isinstance(window, AnkiSyncWindow), window
            popup = Popup(window, folder)
            try:
                title = window.step["title"]
                assert _wait_until(lambda: window.windowOpacity() == 1), title
                assert _wait_until(lambda: popup.has(title)), f"{title} did not open"
                # The second half of a double click belongs to the question before. A
                # switch brings its menu back, so that one answers at once.
                if window.step["step"] != "menu":
                    popup.js(
                        f"(showStep({json.dumps(window.step)}),"
                        " [...document.querySelectorAll('button:not(.px-arrow)')].pop().click())"
                    )
                QTest.qWait(450)
                assert window.isVisible(), f"{title} took an answer at once"
                assert popup.js(
                    "document.activeElement === document.body"
                    " && !document.querySelector('.current')"
                ), "Qt put the cursor on a control"
                # The window is exactly as large as what it shows.
                gap = popup.js(
                    "[innerHeight - Math.ceil(document.getElementById('page')"
                    ".getBoundingClientRect().height),"
                    " document.documentElement.scrollWidth - innerWidth]"
                )
                assert gap == [0, 0], (title, gap)
                windows.append(window)
                card = popup.js(
                    "(() => { const card = document.querySelector('.card');"
                    " if (!card) return null; const box = card.getBoundingClientRect();"
                    " return [box.x, box.y, box.width, box.height].join(); })()"
                )
                if card:
                    cards.setdefault(card, title)
                act(popup)
                assert _wait_until(lambda: not window.isVisible()), (
                    f"{title} is still waiting"
                )
            except Exception as error:
                failures.append(error)
                window.reject()

        QTimer.singleShot(0, drive)
        answer = ask()
        if failures:
            raise failures[0]
        return answer

    def escape(popup):
        popup.press(Key.Key_Return)  # On a fresh question it decides nothing.
        assert popup.window.isVisible()
        popup.press(Key.Key_Escape)

    def compare(saves=(HERE, THERE), **details):
        others = len(saves) - 1
        names = ["This computer", "Other computer"]
        if others > 1:
            names = [names[0], *(f"Other save {n + 1}" for n in range(others))]
        return ui.choose_sync(
            "Merge Conflict",
            "You played on both computers. Pick one save to keep.",
            ["Keep this save"] + ["Use this save"] * others,
            step="compare",
            window="AnkiSync",
            **{"tone": "alarm", "names": names, "saves": saves, **details},
        )

    def confirm():
        return ui.choose_sync(
            "Load the other computer’s save?",
            "Open Anki again after it quits.",
            ["Quit Anki now"],
            window="AnkiSync",
            save=THERE,
            name="Other computer",
        )

    # Escape and the title bar mean Cancel.
    for ask in (compare, confirm, ui.enter_sync_code):
        assert during(escape, ask) is None
    assert during(lambda popup: popup.window.close(), confirm) is None

    # Only what differs is in the table, and each side answers for itself.
    def pick(button, name, *, facts=(), missing=()):
        def act(popup):
            for text in facts:
                assert popup.has(text), f"{text} is missing"
            for text in missing:
                assert not popup.has(text), f"{text} is the same in both"
            popup.picture(name)
            popup.click(button)

        return act

    differ = ["Trainer", "Rowan Lv 11", "628¥", "+128", "+3"]
    act = pick("Use this save", "conflict", facts=differ, missing=["Badges", "XP"])
    assert during(act, compare) == 1
    assert (
        during(pick("Keep this save", "first"), lambda: compare((STARTER, THERE))) == 0
    )

    def third(popup):
        popup.picture("several")
        popup.press(Key.Key_Down, Key.Key_Right, Key.Key_Right, Key.Key_Return)

    assert during(third, lambda: compare((HERE, THERE, THIRD))) == 2

    # A name can come from another computer.
    def read_name(popup):
        assert popup.has("<img src=x"), "The trainer name was read as HTML"
        assert popup.js("document.title") != "broken"
        popup.press(Key.Key_Escape)

    broken = dict(THERE, trainer="<img src=x onerror=document.title='broken'>")
    during(read_name, lambda: compare((HERE, broken)))

    # A shiny or a gift has its color in the table too, and a long name stays inside.
    def long_name(popup):
        popup.picture("names")
        assert popup.js("document.querySelectorAll('.fact .px-shiny.px-gift').length")
        assert popup.js(
            "(() => { const edge = document.querySelector('.saves').getBoundingClientRect();"
            " return [...document.querySelectorAll('.value')].every(node => {"
            " const box = node.getBoundingClientRect();"
            " return box.left > edge.left && box.right < edge.right; }); })()"
        ), "A name runs out of the table"
        assert popup.js(
            "[...document.querySelectorAll('.sr-only')].every(node => node.offsetWidth < 2)"
        ), "A word for screen readers takes space"
        popup.press(Key.Key_Escape)

    rare = dict(HERE, trainer="W" * 24, main=dict(MAIN, shiny=True, gift=True))
    during(long_name, lambda: compare((rare, THERE)))

    # Burmy's cloaks come with the add-on, so their pictures are in another folder.
    def cloak(popup):
        assert _wait_until(
            lambda: (
                popup.js(
                    "[...document.images].every(image => image.naturalWidth > 0)"
                    " && document.images.length"
                )
                == 1
            )
        ), "The cloak has no picture"
        popup.press(Key.Key_Escape)

    burmy = dict(MAIN, name="burmy", id=20001)
    during(cloak, lambda: compare((dict(HERE, main={}), dict(THERE, main=burmy))))

    assert during(lambda popup: popup.click("Quit Anki now"), confirm) == 0

    # The card shows the save under the cursor.
    def history(at=0, saves=EARLIER):
        return ui.choose_sync(
            "Earlier saves",
            "",
            ["Go back to this save"] * 6 + ["Clear old saves"],
            step="history",
            window="AnkiSync",
            saves=saves,
            at=at,
        )

    def third_save(popup):
        popup.picture("history")
        shown = "document.querySelector('.card').innerText"
        assert "390¥" in popup.js(shown)
        popup.press(*[Key.Key_Down] * 3)
        assert "95¥" in popup.js(shown) and "Pikachu" in popup.js(shown)
        popup.press(Key.Key_Return)

    assert during(third_save, history) == 2
    assert during(lambda popup: popup.click("Clear old saves"), history) == 6

    # Left and right turn the page, and so do the arrows. The window keeps its size.
    def pages(popup):
        size = popup.window.size()
        shown = "document.querySelector('.pager span').innerText"
        assert popup.js(shown) == "1 of 2" and popup.has("Yesterday")
        popup.press(Key.Key_Down, Key.Key_Down, Key.Key_Right)
        assert popup.js(shown) == "2 of 2"
        assert "640¥" in popup.js("document.querySelector('.card').innerText")
        popup.picture("history-2")
        popup.press(Key.Key_Right)  # There is no third one.
        popup.click("Newer saves")
        assert popup.js(shown) == "1 of 2"
        popup.click("Older saves")
        assert popup.js(shown) == "2 of 2" and popup.window.size() == size
        # The foot of a row, where the empty edge of the next sprite lies over it.
        assert popup.js("document.querySelectorAll('.px-row img').length") == 2
        popup.click_at(
            "(() => { const box = document.querySelector('.px-row')"
            ".getBoundingClientRect(); return [box.x + 22, box.bottom - 5]; })()"
        )

    # Burmy's cloaks come with the add-on, so these have pictures everywhere.
    cloaked = [
        dict(save, main=dict(save["main"], name="burmysandy", id=20001))
        for save in EARLIER
    ]
    assert during(pages, lambda: history(saves=cloaked)) == 4

    def second_page(popup):
        assert "640¥" in popup.js("document.querySelector('.card').innerText")
        assert popup.has("2 of 2")
        popup.press(Key.Key_Left, Key.Key_Down, Key.Key_Return)

    assert during(second_page, lambda: history(5)) == 0

    # A switch turns over in place, and the window stays open.
    state = {"on": True}

    def flip():
        state["on"] = not state["on"]
        return dict(state)

    def menu():
        return ui.choose_sync(
            "Your shared save is up to date",
            "",
            [
                "Load newer saves at start",
                "Earlier saves",
                "Pairing words",
                "Disconnect",
            ],
            step="menu",
            window="AnkiSync",
            save=HERE,
            toggle=0,
            on=state["on"],
            flip=flip,
        )

    def turn(popup):
        switch = "document.querySelector('[role=switch]').getAttribute('aria-checked')"
        popup.picture("menu")
        popup.press(Key.Key_Down, Key.Key_Return)
        assert _wait_until(lambda: popup.js(switch) == "false"), "It is still on"
        assert popup.window.isVisible() and state == {"on": False}
        popup.press(Key.Key_Right)  # The cursor is still on it.
        assert _wait_until(lambda: popup.js(switch) == "true"), "It is still off"
        popup.press(Key.Key_Down, Key.Key_Return)

    assert during(turn, menu) == 1

    # The arrow, Escape and Cancel lead back. The title bar closes the window for good.
    def later(**details):
        return ui.choose_sync(
            "Earlier saves",
            "",
            ["Go back to this save"] * 2,
            step="history",
            window="AnkiSync",
            saves=EARLIER[:2],
            back=True,
            **details,
        )

    def arrow(popup):
        popup.picture("back")
        spot = popup.js(
            "(() => { const box = document.querySelector('.back')"
            ".getBoundingClientRect();"
            " return [box.x + box.width / 2, box.y + box.height / 2]; })()"
        )
        QTest.mouseClick(
            popup.window._view.focusProxy(),
            Qt.MouseButton.LeftButton,
            pos=QPoint(*map(round, spot)),
        )

    def by_keys(popup):
        popup.press(Key.Key_Down, Key.Key_Up, Key.Key_Return)

    def question():
        return ui.choose_sync("Sure?", "It stops.", ["Do it"], back=True)

    for act in (arrow, by_keys, escape):
        assert during(act, later) == BACK, act
    for act in (lambda popup: popup.click("Cancel"), escape):
        assert during(act, question) == BACK
    assert during(escape, lambda: ui.enter_sync_code(back=True)) == BACK
    assert during(lambda popup: popup.window.close(), later) is None
    assert during(lambda popup: popup.window.close(), question) is None

    # Two steps in a row share one window. It goes away afterwards.
    first = len(windows)
    during(escape, compare)
    during(escape, confirm)
    assert windows[first] is windows[first + 1]
    assert _wait_until(lambda: ui._sync_window is None)

    # Other screens ask here, too. Every choice has its row.
    def rotom():
        return ui.choose_sync(
            "Rotom Catalog",
            "Which device should Rotom hop into?",
            ["Microwave oven (Electric/Fire)", "Fan (Electric/Flying)"],
        )

    assert during(lambda popup: popup.click("Fan"), rotom) == 1

    def paragraphs(popup):
        assert popup.window.windowTitle() == "Ankimon"
        assert popup.js("document.querySelectorAll('.text').length") == 2
        popup.click("Undo")

    undo = "Return 3 reviews?\n\nYour Anki reviews stay unchanged."
    assert during(paragraphs, lambda: ui.choose_sync("Undo it?", undo, ["Undo"])) == 0

    # The words can be copied without closing the window.
    code = format_pairing_code("0ab75a47cde2bf32").split()
    older = format_pairing_code("02" * 16).split()

    def words(shown=code):
        return ui.choose_sync(
            "Type these words on your other computer",
            "On your other computer(s), click Join. Don’t quit Anki on this computer.",
            ["Done"],
            step="words",
            window="AnkiSync",
            words=shown,
            save=HERE,
        )

    def copy(popup):
        assert all(popup.has(word) for word in code)
        popup.picture("words")
        popup.click("Copy words")
        clipboard.return_value.setText.assert_called_once_with(" ".join(code))
        assert popup.window.isVisible()
        popup.click("Done")

    with patch.object(QApplication, "clipboard") as clipboard:
        assert during(copy, words) == 0
    during(escape, lambda: words(older))

    # Typing works at once. Space moves on, and a word is judged once it is finished.
    def type_words(popup):
        assert popup.disabled("Join")
        popup.type(" ".join([*code[:5], "typo"]))
        popup.press(Key.Key_Return)
        assert _wait_until(lambda: popup.has("Check word 6")), "No word is marked"
        assert popup.disabled("Join")
        popup.press(*[Key.Key_Backspace] * 4)
        popup.type(code[5].upper())
        assert _wait_until(lambda: not popup.disabled("Join"))
        popup.picture("join")
        popup.click("Join")

    assert during(type_words, ui.enter_sync_code).lower().split() == code

    def paste(text):
        def act(popup):
            popup.js(
                "(() => { const data = new DataTransfer();"
                f" data.setData('text/plain', {json.dumps(text)});"
                " document.dispatchEvent(new ClipboardEvent('paste',"
                " {clipboardData: data, bubbles: true, cancelable: true})); })()"
            )
            assert _wait_until(lambda: not popup.disabled("Join"))
            popup.settled()
            popup.click("Join")

        return act

    # A pairing from before the six words has twelve.
    for shown in (code, older):
        answer = during(paste("\n".join(shown)), ui.enter_sync_code)
        assert answer.lower().split() == shown, (shown, answer)

    # Nobody can paste words from another computer's window, so they can be typed.
    typed = next(
        words
        for words in (format_pairing_code(f"{n:02x}" * 16).split() for n in range(99))
        if not check_pairing_code(" ".join(words[:6]))["ok"]
    )

    def type_older(move_on):
        def act(popup):
            for word in typed[:6]:
                popup.type(word)
                popup.press(move_on)
            boxes = "document.querySelectorAll('input').length"
            assert popup.js(boxes) == 6 and popup.disabled("Join")
            for word in typed[6:]:
                popup.type(word)
                popup.press(move_on)
            assert popup.js(boxes) == 12
            assert _wait_until(lambda: not popup.disabled("Join")), "Twelve don't fit"
            popup.click("Join")

        return act

    for move_on in (Key.Key_Space, Key.Key_Return, Key.Key_Tab):
        answer = during(type_older(move_on), ui.enter_sync_code)
        assert answer.lower().split() == typed, move_on

    # Going back to fix a word after the sixth doesn't add any.
    def fix(popup):
        popup.type(" ".join([*code[:4], "typo", code[5]]) + " ")
        assert _wait_until(lambda: popup.has("Check word 5"))
        popup.press(Key.Key_Up, *[Key.Key_Backspace] * 4)
        popup.press(Key.Key_Left, *[Key.Key_Backspace] * 4)
        popup.js("[...document.querySelectorAll('input')][4].select()")
        popup.js("[...document.querySelectorAll('input')][4].focus()")
        popup.type(code[4])
        assert popup.js("document.querySelectorAll('input').length") == 6
        popup.press(Key.Key_Escape)

    during(fix, ui.enter_sync_code)

    # An error can offer to try again.
    def read(popup):
        assert popup.has("AnkiSync is paused") and popup.has("Close")
        popup.click("Try again")

    problem = "Anki didn’t finish syncing."
    assert during(read, lambda: ui.sync_error(problem, "Try again")) is True
    assert during(escape, lambda: ui.sync_error(problem)) is False

    # The card is the one thing that stays, so it must not jump between windows.
    assert len(cards) == 1, cards

    asked_by_a_page(session, during, ui)
    strip(session, folder)
    assert not [
        event for event in session.events.drain() if event.get("type") == "error"
    ]
    print(f"probe_real_ankisync: OK ({len(windows)} steps answered)")
    return 0


def asked_by_a_page(session, during, ui):
    """Qt loads no page while another one waits for an answer from Python."""
    from Ankimon.ankimon_items_web.shop_obj import SCREEN_ITEMS, SCREEN_MOBILE
    from Ankimon.functions import mobile_undo, rotom
    from Ankimon.singletons import get_items_window
    from Ankimon.utils import give_item

    from harness.fixtures import build_pokemon

    services = session.services
    services.ui = ui
    for item in ("fossilized-bird", "fossilized-drake", rotom.CATALOG):
        give_item(item)
    ghost = build_pokemon({"name": "rotom", "level": 30}).to_dict()
    ghost["attacks"] = ["astonish"]
    services.db.save_pokemon(ghost)
    shell = get_items_window()
    shell.pending_view = "owned"
    shell.load_screen(SCREEN_ITEMS)
    shell.show()
    page = shell.webview_items.page()
    assert _wait_until(
        lambda: _run_javascript(
            page, "!!window.bridge && document.body.innerText.length > 100"
        )
    )
    caught = len(services.db.get_all_pokemon())
    answers = []

    def answer(question, button):
        def act(popup):
            assert popup.has(question)
            popup.click(button)
            answers.append(button)

        return act

    def asks(script):
        def ask():
            before = len(answers)
            _run_javascript(page, f"{script}; true")
            assert _wait_until(lambda: len(answers) > before)

        return ask

    # With the page's own button, which waits until the first question is over.
    tile = "document.querySelector('[data-item-name=\"fossilized-bird\"]')"
    assert _wait_until(lambda: _run_javascript(page, f"!!{tile}")), "No fossil"
    use = asks(f"{tile}.click(); document.getElementById('use-btn').click()")
    during(answer("Revive Dracozolt?", "Cancel"), use)
    assert len(services.db.get_all_pokemon()) == caught
    during(answer("Revive Dracozolt?", "Revive"), use)
    assert _wait_until(lambda: len(services.db.get_all_pokemon()) == caught + 1)
    toast = "document.getElementById('toast').innerText"
    assert _wait_until(lambda: "Revived Dracozolt" in _run_javascript(page, toast))

    hop = f"window.bridge.useItemOnPokemon('{rotom.CATALOG}', '{ghost['individual_id']}', () => {{}})"
    during(answer("Which device should Rotom hop into?", "Electric fan"), asks(hop))
    assert _wait_until(
        lambda: services.db.get_pokemon(ghost["individual_id"])["id"] != ghost["id"]
    )

    # Undo in Mobile & Web Reviews asks the same way.
    shell.load_screen(SCREEN_MOBILE)
    page = shell.webview_mobile.page()
    ready = "typeof mobileBridge !== 'undefined' && !!mobileBridge && !!window.mobileUndone"
    assert _wait_until(lambda: _run_javascript(page, ready))
    page.runJavaScript("window.mobileUndone = result => { window.undone = result; }")

    def undo():
        page.runJavaScript("mobileBridge.undoMobileAction('last'); true")
        assert _wait_until(lambda: _run_javascript(page, "window.undone?.cancelled"))

    action = {"id": "last", "reviews": 3, "kind": "dismiss"}
    with patch.object(mobile_undo, "latest", lambda db: action):
        during(answer("Return 3 reviews to the pending list?", "Cancel"), undo)
    shell.close()


def strip(session, folder):
    """The strip sits between the card and the grading buttons."""
    from Ankimon.pyobj.ankiweb_sync import NEWER, UNDECIDED
    from Ankimon.pyobj.sync_warning import SyncWarning

    app, mw = session.app, session.aqt.mw
    window = QWidget()
    mw.mainLayout = QVBoxLayout(window)
    mw.mainLayout.setSpacing(0)
    mw.mainLayout.setContentsMargins(0, 0, 0, 0)
    card, mw.bottomWeb = QWidget(), QWidget()
    card.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    mw.mainLayout.addWidget(card, 1)
    mw.mainLayout.addWidget(mw.bottomWeb)
    mw.bottomWeb.setFixedHeight(60)
    window.resize(850, 320)
    window.show()
    card.setFocus()
    mw.state = "review"
    reviewer = session.services.reviewer
    target = session.services.db.db_path
    sync = SimpleNamespace(
        out_of_sync_targets={target.with_name("other.db"): NEWER}, scan=Mock()
    )
    session.services._save_sync = sync
    reviewer.refresh_sync_warning()
    assert mw.mainLayout.count() == 2, "Another save's warning is showing"
    looks = []
    for hint, tip in (NEWER, UNDECIDED):
        sync.out_of_sync_targets[target] = hint, tip
        reviewer.refresh_sync_warning()
        app.processEvents()
        assert mw.mainLayout.count() == 3
        warning = mw.mainLayout.itemAt(1).widget()
        assert isinstance(warning, SyncWarning) and warning.isVisible()
        assert warning.accessibleName() == f"Out of sync. {hint}."
        assert warning.toolTip() == tip
        looks.append(warning.grab().toImage())
        if folder:
            warning.grab().save(str(folder / f"strip-{len(looks)}.png"))
    assert looks[0] != looks[1], "The hint isn't drawn"
    assert card.geometry().bottom() < warning.y()
    assert warning.geometry().bottom() < mw.bottomWeb.y()
    for width in (380, 240):
        window.resize(width, 320)
        app.processEvents()
        warning.grab()
        if folder:
            warning.grab().save(str(folder / f"strip-{width}.png"))

    QTest.mouseClick(warning, Qt.MouseButton.LeftButton)
    sync.scan.assert_called_once_with(manual=True)
    assert warning.focusPolicy() == Qt.FocusPolicy.NoFocus
    assert window.focusWidget() is card, "The strip took the keyboard"

    reviewer.reviewer_reset_life_bar_inject()
    assert warning.isHidden()
    reviewer.refresh_sync_warning()
    sync.out_of_sync_targets.clear()
    reviewer.refresh_sync_warning()
    assert all(item.isHidden() for item in window.findChildren(SyncWarning))
    session.services._save_sync = None
    window.close()


if __name__ == "__main__":
    pictures = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else None
    if pictures:
        pictures.mkdir(parents=True, exist_ok=True)
    sys.exit(main(pictures))
