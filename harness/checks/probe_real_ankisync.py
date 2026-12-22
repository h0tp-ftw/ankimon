"""Tier-2 WebEngine probe: the real AnkiSync pop-up and the OUT OF SYNC banner.

Opens each step through the real presenter and answers it with real key presses
and clicks. Checks that closing or pressing Enter too early never decides
anything, that both numbered and older codes come back as typed, that names are
never read as HTML, and that the banner leaves the keyboard to the card.

Run (Tier-2 environment; xvfb-run on Linux):
    python -m harness.checks.probe_real_ankisync [folder for pictures]
"""

from __future__ import annotations

import json
import os
import pathlib
import sys
from types import SimpleNamespace
from unittest.mock import Mock, patch

# WebEngine must be configured and imported before QApplication is constructed.
os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")
os.environ.setdefault(
    "QTWEBENGINE_CHROMIUM_FLAGS",
    "--no-sandbox --disable-gpu --disable-dev-shm-usage",
)

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtTest import QTest
from PyQt6.QtWebEngineWidgets import QWebEngineView  # noqa: F401
from PyQt6.QtWidgets import QApplication, QDialog, QVBoxLayout, QWidget

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from harness.checks.probe_real_webengine import _run_javascript, _wait_until
from harness.real_env import start_real_session

native_exec = QDialog.exec
Key = Qt.Key
HELPERS = """
    const shown = node => node.getClientRects().length > 0;
    const controls = () => [...document.querySelectorAll(
        'button, [role=button], [role=radio], [role=switch], [role=option], input'
    )].filter(shown);
    const words = node => (node.getAttribute('aria-label') || '') + ' ' + node.textContent;
    const find = text => controls().find(node => words(node).includes(text));
"""
SAVE = {
    "id": "da7ee07e",
    "trainer": "<img src=x onerror=document.title='broken'>",
    "level": 11,
    "xp": 208,
    "cash": 628,
    "main": {"name": "eevee", "level": 29, "id": 133, "shiny": True, "gender": "F"},
    "caught": 44,
    "badges": 4,
    "items": 25,
    "pending": 12,
}
LOCAL = dict(SAVE, id="", base="3438e9ef", cash=455, main={}, pending=0)


class Popup:
    """The open pop-up, driven the way a player would."""

    def __init__(self, window, folder):
        self.window = window
        self.folder = folder

    def js(self, script):
        return _run_javascript(
            self.window._page, f"(() => {{ {HELPERS} return {script}; }})()"
        )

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
        assert self.js(f"Boolean(find({json.dumps(text)}))"), f"No control: {text}"
        self.js(f"find({json.dumps(text)}).click()")
        QTest.qWait(30)

    def disabled(self, text):
        return self.js(f"find({json.dumps(text)}).disabled === true")

    def picture(self, name):
        if self.folder:
            self.window.grab().save(str(self.folder / f"{name}.png"))


def main(folder=None):
    session = start_real_session(first_run=True, webengine=True, require_webengine=True)
    from Ankimon.gui_presenter import QtPresenter
    from Ankimon.pyobj.ankisync_window import AnkiSyncWindow
    from Ankimon.sync_code import format_pairing_code

    app = session.app
    # The harness turns modal dialogs off at boot. This check needs them.
    QDialog.exec = lambda dialog: native_exec(dialog)
    ui = QtPresenter()
    windows, failures, sizes = [], [], []

    def during(act, ask):
        """Run ``act`` on the pop-up that ``ask`` opens, and return its answer."""

        def drive():
            window = app.activeModalWidget()
            assert isinstance(window, AnkiSyncWindow), window
            popup = Popup(window, folder)
            try:
                title = json.dumps(window.step["title"])
                assert _wait_until(
                    lambda: popup.js(f"document.body.innerText.includes({title})")
                ), f"{title} did not open"
                QTest.qWait(600)  # The page ignores answers for half a second.
                untouched = popup.js("document.activeElement === document.body")
                assert untouched, "Qt put the cursor on a control"
                windows.append(window)
                act(popup)
                QTest.qWait(80)
                assert not window.isVisible(), f"{title} is still waiting"
            except Exception as error:
                failures.append(error)
                window.reject()

        QTimer.singleShot(0, drive)
        answer = ask()
        if failures:
            raise failures[0]
        return answer

    def compare(options=("Use this game", "Keep this computer’s game"), **details):
        return ui.choose_sync(
            "Merge Conflict",
            "You played on both computers, and progress can’t be combined.",
            options,
            **{
                "step": "compare",
                "reason": "conflict",
                "detail": "Not sure? Cancel.",
                "local": LOCAL,
                "saves": [SAVE],
                "archive": False,
                **details,
            },
        )

    def confirm():
        return ui.choose_sync(
            "Continue with this game?",
            "It loads when you restart Anki.",
            ["Use this game"],
            step="confirm",
            detail="Until you restart, Cancel Pending Save Import calls it off.",
            save=SAVE,
        )

    # Enter on a fresh question decides nothing. Escape and the title bar cancel.
    def enter_then_escape(popup):
        popup.press(Key.Key_Return)
        if popup.window.isVisible():  # Enter may also mean Cancel here.
            popup.press(Key.Key_Escape)

    for ask in (compare, confirm):
        assert during(enter_then_escape, ask) is None
    assert during(lambda popup: popup.window.close(), confirm) is None

    # A conflict is loud, preselects nothing and takes the save that was picked.
    def pick(name, picture=None):
        def act(popup):
            assert popup.has("OUT OF SYNC")
            assert popup.has("<img src=x"), "The trainer name was read as HTML"
            assert popup.js("document.title") != "broken"
            assert popup.js(
                "!controls().some(node => node.getAttribute('aria-checked') === 'true')"
            )
            if picture:
                popup.picture(picture)
            popup.click(name)
            assert popup.window.isVisible(), "Picking a save must not confirm it"
            popup.js("document.querySelector('.px-button.primary').click()")

        return act

    assert during(pick("Other computer:", "conflict"), compare) == 0
    assert during(pick("This computer:"), compare) == 1

    # With several saves, the row that was picked is the answer. The last option
    # keeps this computer's game.
    several = [
        dict(SAVE, id=f"0000000{i}", cash=i, main=dict(SAVE["main"], level=30 + i))
        for i in range(8)
    ]
    for index, name in ((0, "Lv 30:"), (6, "Lv 36:"), (8, "This computer:")):
        picked = during(
            pick(name),
            lambda: compare(saves=several, options=["Use this game"] * 8 + ["Keep"]),
        )
        assert picked == index, (name, picked)

    # A row of Earlier saves answers at once, and so does the button above them.
    def history():
        return ui.choose_sync(
            "Earlier saves",
            "Pick a save to go back to.",
            ["Use this game"] * 8 + ["Move older saves off sync…"],
            step="history",
            detail="It loads when you restart Anki.",
            local=LOCAL,
            saves=several,
            archive=True,
        )

    for index, name in ((5, "Lv 35:"), (8, "Move older saves")):
        assert during(lambda popup: popup.click(name), history) == index

    # Every other question names its one action, and Escape leaves it.
    def setup():
        return ui.choose_sync(
            "Set up AnkiSync",
            "Play one game.",
            ["Share this game", "Join a shared game"],
            step="setup",
            help=["Get six words.", "Type six words."],
            notes=["Newer progress loads.", "Devices can read your game."],
        )

    def share(popup):
        assert popup.has("Devices can read your game."), "No privacy note"
        popup.click("Join a shared game")

    assert during(share, setup) == 1

    def ready():
        return ui.choose_sync(
            "Restart Anki to finish",
            "If you play here first, it won’t load.",
            ["Quit Anki now"],
            step="ready",
            save=SAVE,
            path="/recovery/ankimon.db",
        )

    def ask(**details):
        return ui.choose_sync("Are you sure?", "It stops.", ["Do it"], **details)

    def read_then(name, *texts):
        def act(popup):
            for text in texts:
                assert popup.has(text), f"{text} is missing"
            popup.click(name) if name else popup.press(Key.Key_Escape)

        return act

    path = "/recovery/ankimon.db"
    for name, answer in (("Quit Anki now", 0), (None, None)):
        assert during(read_then(name, "won’t load", path), ready) == answer
    for name, answer in (("Do it", 0), (None, None)):
        danger = during(read_then(name, "Other computer"), lambda: ask(tone="danger"))
        assert danger == answer
        # A question from another screen has nothing to do with two computers.
        compact = read_then(name, "It stops.")
        alone = during(
            lambda popup: (compact(popup), sizes.append(popup.window.height())),
            lambda: ask(compact=True),
        )
        assert alone == answer
    assert not any(height > 360 for height in sizes), sizes

    # Two steps in a row share one window. It goes away afterwards.
    first = len(windows)
    during(lambda popup: popup.press(Key.Key_Escape), compare)
    during(lambda popup: popup.press(Key.Key_Escape), confirm)
    assert windows[first] is windows[first + 1]
    assert _wait_until(lambda: ui._sync_window is None)

    # The words can be copied without closing the window.
    code = format_pairing_code("0ab75a47cde2bf32").split()

    def copy(popup):
        assert all(popup.has(word) for word in code)
        popup.click("Copy words")
        clipboard.return_value.setText.assert_called_once_with(" ".join(code))
        assert popup.window.isVisible()
        popup.picture("words")
        popup.click("Sync now")

    with patch.object(QApplication, "clipboard") as clipboard:
        answer = during(
            copy,
            lambda: ui.choose_sync(
                "Pair your computers",
                "Keep these words private.",
                ["Sync now"],
                step="code",
                words=code,
                steps=["Type them there.", "Click Sync now here.", "Click Apply code."],
            ),
        )
    assert answer == 0

    # Type a wrong word, fix it, then apply. Space moves to the next field.
    def type_words(popup):
        assert popup.disabled("Apply code")
        popup.type(" ".join([*code[:5], "typo"]))
        popup.press(Key.Key_Return)  # A word is only judged once it is finished.
        assert _wait_until(
            lambda: popup.js(
                "[...document.querySelectorAll('input')]"
                ".map(field => field.getAttribute('aria-invalid') === 'true')"
                ".indexOf(true) === 5"
            )
        ), "The wrong word is not marked"
        assert popup.disabled("Apply code")
        popup.press(*[Key.Key_Backspace] * 4)
        popup.type(code[5].upper())
        assert _wait_until(lambda: not popup.disabled("Apply code"))
        popup.picture("join")
        popup.click("Apply code")

    assert during(type_words, ui.enter_sync_code).lower().split() == code

    def paste(text):
        def act(popup):
            popup.js(
                "(() => { const field = document.activeElement.matches('input') ?"
                " document.activeElement : document.querySelector('input');"
                " const data = new DataTransfer();"
                f" data.setData('text/plain', {json.dumps(text)});"
                " if (field.dispatchEvent(new ClipboardEvent('paste',"
                " {clipboardData: data, bubbles: true, cancelable: true})))"
                " { field.value = data.getData('text/plain');"
                " field.dispatchEvent(new Event('input', {bubbles: true})); } })()"
            )
            assert _wait_until(lambda: not popup.disabled("Apply code"))
            popup.click("Apply code")

        return act

    older = format_pairing_code("02" * 16)
    for text in ("\n".join(code), older, "01" * 16):
        answer = during(paste(text), ui.enter_sync_code)
        assert answer.lower().split() == text.split(), (text, answer)

    # A setting is a switch, and it answers like every other choice.
    def menu(automatic):
        return ui.choose_sync(
            "AnkiSync",
            "This game is shared.",
            [
                "Compare saves",
                "Earlier saves",
                "Pairing words",
                "Automatic receiving",
                "Disconnect",
            ],
            step="menu",
            automatic=automatic,
            help=["See both.", "Go back.", "Add one.", "It loads itself.", "Stop."],
            help_off="You choose when to load a save.",
        )

    for automatic in (True, False):

        def flip(popup):
            state = popup.js(
                "document.querySelector('[role=switch]').getAttribute('aria-checked')"
            )
            assert state == str(automatic).lower()
            popup.picture(f"menu-{state}")
            popup.click("Automatic receiving")

        assert during(flip, lambda: menu(automatic)) == 3

    # Errors keep their words and need one key to close.
    def read(popup):
        assert popup.has("Try Apply code again") and popup.has("To retry")
        popup.press(Key.Key_Escape)

    during(read, lambda: ui.sync_error("Try Apply code again.", "To retry, open it."))

    banner(session, folder)
    assert not [
        event for event in session.events.drain() if event.get("type") == "error"
    ]
    print(f"probe_real_ankisync: OK ({len(windows)} steps answered)")
    return 0


def banner(session, folder):
    """The banner sits between the card and the grading buttons."""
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
        out_of_sync_targets={target.with_name("other.db")}, scan=Mock()
    )
    session.services._save_sync = sync
    reviewer.refresh_sync_warning()
    assert mw.mainLayout.count() == 2, "Another save's warning is showing"
    sync.out_of_sync_targets.add(target)
    reviewer.refresh_sync_warning()
    reviewer.refresh_sync_warning()
    app.processEvents()
    assert mw.mainLayout.count() == 3
    warning = mw.mainLayout.itemAt(1).widget()
    assert isinstance(warning, SyncWarning) and warning.isVisible()
    assert "OUT OF SYNC" in warning.accessibleName()
    assert "lose progress" in warning.accessibleDescription()
    assert card.geometry().bottom() < warning.y()
    assert warning.geometry().bottom() < mw.bottomWeb.y()

    # The text explains it inside the window at any width, over the card.
    for width in (850, 380, 240):
        window.resize(width, 320)
        app.processEvents()
        warning.enterEvent(None)
        assert _wait_until(warning.text.isVisible)
        assert window.rect().contains(warning.text.geometry())
        assert warning.text.geometry().bottom() < warning.y()
        if folder:
            window.grab().save(str(folder / f"banner-{width}.png"))
        warning.leaveEvent(None)
        assert not warning.text.isVisible()

    # Electricity runs along the cables, rests, and stops with the banner.
    window.resize(850, 320)
    app.processEvents()
    seen = set()
    assert _wait_until(lambda: seen.add(warning._frame) or len(seen) > 6), seen
    looks = []
    for warning._frame in (6, 20):  # On its way, and at rest.
        looks.append(warning.grab().toImage())
    assert looks[0] != looks[1], "The electricity isn't drawn"
    before, warning._frame = warning._bolts, 20
    warning._tick()
    assert warning._bolts != before, "The same bolts ran twice"

    QTest.mouseClick(warning, Qt.MouseButton.LeftButton)
    sync.scan.assert_called_once_with(manual=True)
    assert warning.focusPolicy() == Qt.FocusPolicy.NoFocus
    assert window.focusWidget() is card, "The banner took the keyboard"

    reviewer.reviewer_reset_life_bar_inject()
    assert warning.isHidden() and not warning._clock.isActive()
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
