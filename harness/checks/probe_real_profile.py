"""Tier-2 WebEngine probe: the Profile screen in the real web shell.

Starts on a new trainer's save and drives the real page with real key presses:

* a new profile shows zeros and no placeholder text;
* Enter saves a new name, Escape cancels, and a hostile name stays plain text;
* the sprite chooser searches, filters through the pixel menu, cancels and saves;
* both changes are still there after the page is loaded again;
* a catch, XP, cash and badges reach the open page, even during a rename;
* a badge of Ankimon's own shows the picture that ships with the add-on;
* a secret badge shows up once it is earned, and no count includes it;
* the name of a shiny Pokémon is in foil, in its tile and in the dialogue box;
* Export card copies and saves a picture and awards its badge once;
* the desktop menu opens a gift code: a copied code is filled in and not sent, each box
  takes one character, a pasted message fills them all, a problem keeps the code, Enter
  opens the present, its note stays plain text and fits, and it closes with the window
  unless the server still has to answer;
* long names never push a panel or a name past its edge, at five window widths;
* Manage opens Team, and the arrow keys reach every part at three window sizes;
* the desktop menu opens the trainer card, the sprite chooser and the badges.

Run (Tier-2 environment; xvfb-run on Linux):
    python -m harness.checks.probe_real_profile [screenshot.png]
"""

from __future__ import annotations

import json
import os
import pathlib
import sys
import tempfile

# WebEngine must be configured and imported before QApplication is constructed.
os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")
os.environ.setdefault(
    "QTWEBENGINE_CHROMIUM_FLAGS",
    "--no-sandbox --disable-gpu --disable-dev-shm-usage",
)

from PyQt6.QtCore import QCoreApplication, QEvent, Qt
from PyQt6.QtGui import QKeyEvent
from PyQt6.QtTest import QTest
from PyQt6.QtWebEngineCore import qWebEngineChromiumVersion
from PyQt6.QtWebEngineWidgets import QWebEngineView  # noqa: F401
from PyQt6.QtWidgets import QApplication

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from harness.checks.probe_real_webengine import _run_javascript, _wait_until
from harness.real_env import start_real_session

# Window sizes, and the tabs that replace the single page when it can't fit.
# At 720, the page has 11px to spare, less than one more line in a badge. On Linux, the
# older browsers already show tabs there.
OLDER_BROWSER = int(qWebEngineChromiumVersion().split(".")[0]) < 120  # Before Anki 25.09
SIZES = {
    (1180, 760 if OLDER_BROWSER else 720): [],
    (840, 590): ["Overview", "Badges"],
    (420, 640): ["Stats", "Team", "Catches", "Badges"],
}
HOSTILE = "<img src=x onerror=a=1>"


def _pokemon(name, dex, level, **extra):
    """The parts of a saved Pokémon that the Profile reads."""
    return {
        "individual_id": f"probe-{name}",
        "id": dex,
        "name": name,
        "level": level,
        "gender": "N",
        "shiny": False,
        "friendship": 70,
        "captured_date": f"2026-12-22 10:00:{dex % 60:02d}",
        **extra,
    }


class ProfilePage:
    def __init__(self, window):
        self.window = window
        self.view = window.webview_profile
        self.page = self.view.page()

    def js(self, script):
        return _run_javascript(self.page, script)

    def wait(self, condition, message):
        assert _wait_until(lambda: self.js(condition), 8), message

    def text(self, selector):
        return self.js(f"document.querySelector({json.dumps(selector)})?.textContent")

    def wait_for_text(self, selector, expected):
        assert _wait_until(lambda: self.text(selector) == expected, 8), (
            f"{selector}: expected {expected!r}, got {self.text(selector)!r}"
        )

    def click(self, selector):
        self.js(f"document.querySelector({json.dumps(selector)}).click()")

    def press(self, *keys):
        self.view.setFocus()
        for key in keys:
            target = self.view.focusProxy()
            if isinstance(key, str):
                QTest.keyClicks(target, key)
            else:
                QTest.keyClick(target, key)
        # The page gets the keys a moment later, so wait() for what they do.
        self.js("0")

    def paste(self, text):
        QApplication.clipboard().setText(text)
        self.page.triggerAction(self.page.WebAction.Paste)
        self.js("0")

    def hold_enter(self):
        """One of the repeats that the system sends while Enter is held."""
        nothing = Qt.KeyboardModifier.NoModifier
        event = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Return, nothing, "\r", True)
        QCoreApplication.sendEvent(self.view.focusProxy(), event)
        self.js("0")

    def open(self):
        """Load the page from scratch, as after a restart."""
        from Ankimon.ankimon_items_web.shop_obj import SCREEN_PROFILE

        self.window.ready_screens.discard(SCREEN_PROFILE)
        self.window.loaded_screens.discard(SCREEN_PROFILE)
        self.window.load_screen(SCREEN_PROFILE)
        assert _wait_until(lambda: SCREEN_PROFILE in self.window.ready_screens)
        self.wait("Boolean(document.querySelector('.trainer-name'))", "never filled in")


def _check_new_profile(profile):
    page_text = profile.text(".app-container")
    for placeholder in ("Restart", "undefined", "null", "NaN"):
        assert placeholder not in page_text, placeholder
    profile.wait_for_text("[data-stat=cash]", "0¥")
    profile.wait_for_text("[data-stat=caught]", "0")
    profile.wait_for_text("[data-stat=rate]", "—")
    profile.wait_for_text("[data-part=team-count]", "0/6")
    profile.wait_for_text("#badge-summary", "0/19 earned")
    assert (
        profile.js("document.querySelectorAll('[data-part=unearned] .badge').length")
        == 19
    )


def _check_name(profile, settings):
    original = settings.get("trainer.name")
    profile.click(".trainer-name")
    profile.press("Nope", Qt.Key.Key_Escape)
    profile.wait_for_text(".trainer-name", original)
    assert settings.get("trainer.name") == original, "Escape saved the name"

    profile.click("[data-action=rename]")
    profile.press(Qt.Key.Key_Backspace, Qt.Key.Key_Return)
    profile.wait(
        "document.activeElement.getAttribute('aria-invalid') === 'true'",
        "an empty name was accepted",
    )
    profile.press(HOSTILE, Qt.Key.Key_Return)
    assert _wait_until(lambda: settings.get("trainer.name") == HOSTILE)
    profile.wait_for_text(".trainer-name", HOSTILE)
    assert profile.js("!document.querySelector('img[src=x]') && !window.a"), (
        "the name was read as HTML"
    )

    profile.click(".trainer-name")
    profile.press("Rowan", Qt.Key.Key_Return)
    assert _wait_until(lambda: settings.get("trainer.name") == "Rowan")


def _check_sprite_chooser(profile, settings):
    before = settings.get("trainer.sprite")
    shown = "document.querySelectorAll('.sprite:not(.hidden)').length"
    closed = "document.getElementById('sprite-modal').classList.contains('hidden')"

    profile.click(".portrait")
    profile.wait(f"{shown} > 1000", "the chooser did not list the sprites")
    everything = profile.js(shown)
    profile.press("misty")
    profile.wait(f"{shown} > 0 && {shown} < 20", "search did not narrow the list")
    profile.press(Qt.Key.Key_Escape)
    profile.wait(closed, "Escape did not close the chooser")
    assert settings.get("trainer.sprite") == before, "cancelling changed the sprite"

    profile.click("[data-action=sprite]")
    assert profile.js(shown) == everything, "the old search is still there"
    # The filters open a pixel menu, not the system's own. Escape closes only that.
    menu_is_open = "Boolean(document.querySelector('.px-menu'))"
    profile.js("document.getElementById('sprite-gen').focus()")
    profile.press(Qt.Key.Key_Down)
    profile.wait(menu_is_open, "the dropdown did not open its menu")
    profile.press(Qt.Key.Key_Escape)
    profile.wait(f"!{menu_is_open}", "Escape did not close the menu")
    assert not profile.js(closed), "Escape closed the chooser as well"
    profile.press(Qt.Key.Key_Space)
    profile.wait(menu_is_open, "Space did not open the menu")
    profile.press("gen 4", Qt.Key.Key_Return)
    profile.wait(f"{shown} < {everything}", "the menu did not filter the sprites")
    generations = profile.js(
        """
        [...new Set(Array.from(
            document.querySelectorAll('.sprite:not(.hidden)'), tile => tile.sprite.gen))]
        """
    )
    assert generations == ["4"], generations
    profile.click("#sprite-cancel")
    profile.wait(closed, "Close did not close the chooser")

    # After restoring a minimized window, WebEngine can omit focusout.
    # Block it here so every platform exercises that case.
    profile.click("[data-action=sprite]")
    profile.js("document.getElementById('sprite-gen').focus()")
    profile.press(Qt.Key.Key_Down)
    profile.wait(menu_is_open, "the generation filter did not open")
    profile.js("""
        document.querySelector('#sprite-modal .px-menu').addEventListener(
            'focusout', event => event.stopPropagation()
        )
    """)
    assert profile.window.close()
    profile.window.show()
    profile.wait(closed, "the chooser survived closing the window")
    assert not profile.js(menu_is_open), "a hidden filter would swallow the next click"
    assert profile.js("!document.querySelector('#sprite-gen[aria-expanded]')")
    assert profile.js("!document.querySelector('.app-container').inert")

    profile.click("[data-action=sprite]")
    profile.press("misty", Qt.Key.Key_Down)
    profile.wait(
        "Boolean(document.activeElement.sprite)", "Down did not reach the list"
    )
    chosen = profile.js("document.activeElement.sprite.name")
    assert chosen and chosen.startswith("misty"), chosen
    profile.press(Qt.Key.Key_Return)
    assert _wait_until(lambda: settings.get("trainer.sprite") == chosen)
    profile.wait(closed, "choosing did not close the chooser")
    return chosen


def _check_live_updates(profile, session):
    """Change the save the way gameplay does while the page is open."""
    from Ankimon.functions.badges_functions import MEW_BADGE, receive_badge
    from Ankimon.singletons import notify_stats_changed

    services = session.services
    profile.click(".trainer-name")
    profile.press("Half-typed")
    profile.wait(
        "document.activeElement.value === 'Half-typed'", "the name field is gone"
    )
    services.db.save_main_pokemon(_pokemon("pikachu", 25, 12))
    services.db.save_pokemon(_pokemon("charmander", 4, 9, shiny=True))
    services.db.save_team([{"individual_id": "probe-pikachu"}])
    services.settings.set("trainer.cash", 4860)
    services.settings.set("trainer.level", 3)
    receive_badge(7, services.achievements)
    receive_badge(MEW_BADGE, services.achievements)
    services.trainer_card.refresh()
    services.trainer_card.gain_xp("legendary")
    notify_stats_changed()

    profile.wait_for_text("[data-stat=cash]", "4,860¥")
    profile.wait_for_text("[data-stat=caught]", "2")
    profile.wait_for_text("[data-stat=dex]", "2")
    profile.wait_for_text("[data-stat=shinies]", "1")
    profile.wait_for_text("[data-stat=rate]", "1 in 2")
    profile.wait_for_text("[data-stat=total]", "120")
    profile.wait_for_text("[data-part=level]", "Lv 3")
    profile.wait_for_text("[data-part=team-count]", "1/6")
    # The Mew badge is a secret one.
    profile.wait_for_text("#badge-summary", "1/19 earned")
    profile.wait(
        f"document.querySelector('[data-key=\"badge:{MEW_BADGE}\"] img').naturalWidth === 144",
        "the picture of the Mew badge is missing",
    )
    assert profile.js("document.activeElement.value") == "Half-typed", (
        "a live update interrupted the rename"
    )
    profile.press(Qt.Key.Key_Escape)
    names = profile.js(
        "Array.from(document.querySelectorAll('[data-part=recent] b'), b => b.textContent)"
    )
    # Only screen readers get the word. The name itself is in foil.
    assert names == ["Pikachu", "Shiny Charmander"], names
    assert profile.js(
        "document.querySelector('[data-part=recent] .px-shiny').lastChild.data"
    ) == "Charmander"
    profile.js("document.querySelectorAll('[data-part=recent] .mon')[1].focus()")
    profile.wait_for_text("#help-text", "Shiny Charmander, Lv 9.")
    profile.wait_for_text("#help-text .px-shiny", "Shiny Charmander")
    for badge, detail in (
        (7, "You earned this badge."),
        (MEW_BADGE, "A secret badge. It doesn't count towards the total."),
    ):
        profile.js(f"document.querySelector('[data-key=\"badge:{badge}\"]').focus()")
        profile.wait_for_text("#help-detail", detail)


def _check_export(profile, session):
    """The button copies a picture, saves it, says so and awards a badge once."""
    from Ankimon.ankimon_profile_web import card_export
    from Ankimon.functions.badges_functions import SHOW_OFF_BADGE, get_achieved_badges

    folder = pathlib.Path(tempfile.mkdtemp()) / "Ankimon"
    card_export.pictures_folder = lambda: folder  # Not the real Pictures folder.
    clipboard = QApplication.clipboard()
    message = "document.getElementById('help-text').textContent"
    copied = f"{message}.startsWith('Copied to your clipboard.')"
    detail = "document.getElementById('help-detail').textContent"

    assert SHOW_OFF_BADGE not in get_achieved_badges()
    profile.js(
        """
        const draw = window.drawTrainerCard;
        window.drawTrainerCard = (card, images) => { window.drawnCard = card; return draw(card, images); };
        """
    )
    # A real click also moves the focus, and the new badge redraws the one that has it.
    profile.js("document.getElementById('export-card').focus()")
    for count in (1, 2):
        clipboard.clear()
        profile.click("#export-card")
        assert _wait_until(lambda: len(list(folder.glob("*.png"))) == count, 15), (
            f"export {count} was not saved: {profile.js(message)}"
        )
        profile.wait(copied, "the page did not say that it copied the card")
        image = clipboard.image()
        assert (image.width(), image.height()) == (1920, 1200)
        # Something is drawn: the trainer, text and the frame need many colors.
        colors = {
            image.pixel(x, y) for x in range(0, 1920, 8) for y in range(0, 1200, 8)
        }
        assert len(colors) > 12, f"the card is almost empty: {len(colors)} colors"
        assert ("New secret badge" in profile.js(detail)) == (count == 1)
        assert get_achieved_badges().count(SHOW_OFF_BADGE) == 1
        profile.js(f"{message[:-12]}.textContent = ''")
    profile.wait(
        f"Boolean(document.querySelector('[data-key=\"badge:{SHOW_OFF_BADGE}\"]'))",
        "the new badge did not show up",
    )
    profile.wait_for_text("#badge-summary", "1/19 earned")
    # The card shows the pictures of the secret badges, but doesn't count them either.
    assert profile.js("drawnCard.badgeCount") == "1/19 badges"
    assert profile.js("drawnCard.badges.length") == 3


def _check_gift_code(profile, session):
    """Open a gift with the keyboard alone. The harness is offline, so ask no server."""
    from unittest.mock import patch

    from Ankimon import menu_buttons
    from Ankimon.ankimon_profile_web import gift_bridge
    from Ankimon.functions.gift_codes import PROBLEMS

    gift = {
        "id": "probe",
        "pokemon": {"id": 172, "level": 50, "shiny": True},
        "note": HOSTILE,
        "from": "<b>Oura",
        "unlock_level": 50,
    }
    menu = {action.text(): action for action in menu_buttons.profile_menu.actions()}
    status = "document.getElementById('gift-status').textContent"
    step = "document.getElementById('gift-dialog').dataset.step"
    is_open = "document.getElementById('gift-dialog').open"
    boxes = "[...document.querySelectorAll('#gift-code input')]"
    value = f"{boxes}.map(box => box.value || '_').join('')"
    at = f"{boxes}.indexOf(document.activeElement)"
    before = session.services.db.get_pokemon_count()

    QApplication.clipboard().setText("Your gift code is `K7QM-2XPD-9RTA`.")
    with patch.object(gift_bridge, "request_gift") as request:
        menu["Use a Gift Code"].trigger()
        profile.wait(f"{is_open} && {at} === 0", "the pop-up did not open")
        profile.wait(f"{value} === 'K7QM2XPD9RTA'", "the copied code is not there")
        # Typing goes over what is there. A dash is no character of a code, nor is a U.
        profile.press("bu-b")
        profile.wait(f"{value} === 'BBQM2XPD9RTA' && {at} === 2", "typing failed")
        # Backspace empties a box, and from an empty one it goes back.
        profile.press(Qt.Key.Key_Backspace)
        profile.wait(f"{value} === 'BB_M2XPD9RTA' && {at} === 2", "nothing erased")
        profile.press(Qt.Key.Key_Backspace, Qt.Key.Key_Left)
        profile.wait(f"{value} === 'B__M2XPD9RTA' && {at} === 0", "did not go back")
        profile.press(Qt.Key.Key_Return)
        profile.wait(f"{at} === 1", "Enter did not go to the first empty box")
        assert profile.js(f"{step} === 'closed' && {status} === ''"), "half a code was sent"
        # Down goes to the buttons, and Up back to the first empty box.
        profile.press(Qt.Key.Key_Right, Qt.Key.Key_Down)
        profile.wait("document.activeElement.textContent === 'Open'", "no way to Open")
        profile.press(Qt.Key.Key_Up, Qt.Key.Key_Left, Qt.Key.Key_Delete)
        profile.wait(f"{value} === '___M2XPD9RTA' && {at} === 0", "Delete failed")
        # A part of a code, and Undo, which must not put two characters in a box
        profile.paste("K7QM-2XPD-9RT")
        profile.wait(f"{value} === 'K7QM2XPD9RTA' && {at} === 11", "no part of a code")
        profile.press("z")
        profile.page.triggerAction(profile.page.WebAction.Undo)
        profile.press("bb", Qt.Key.Key_Backspace)
        profile.wait(f"{value} === 'K7QM2XPD9RT_'", "a box has two characters")
        # What is typed right after a paste stays, although the code is found later.
        profile.js(
            "['Code: BBBB-1111-AAAA', 'z'].forEach(data => document.activeElement.dispatchEvent("
            "new InputEvent('beforeinput', {data, bubbles: true, cancelable: true})))"
        )
        profile.press(Qt.Key.Key_Left)
        assert profile.js(value) == "K7QM2XPD9RTZ", "the paste undid a newer change"
        profile.press(Qt.Key.Key_Right, Qt.Key.Key_Backspace)
        profile.paste("Thanks for all your help!")
        profile.wait(f"{status}.startsWith('There is no gift code')", "no problem")
        assert profile.js(value) == "K7QM2XPD9RT_"
        request.assert_not_called()

    # Without a connection. The code stays for the next try.
    profile.paste("Hi @bob,\nyour gift code is\n`K7QM-2XPD-9RTA`.\nHave fun!")
    profile.wait(f"{value} === 'K7QM2XPD9RTA' && {at} === 11", "the message is not read")
    assert profile.js(status) == ""
    profile.press(Qt.Key.Key_Return)
    profile.wait(f"{status} === {json.dumps(PROBLEMS['offline'])}", "not offline")
    # A show plays, and the first key only ends it. probe_real_gift_shows has all of them.
    with patch.object(gift_bridge, "request_gift", return_value=gift):
        profile.press(Qt.Key.Key_Return)
        profile.wait("GiftShow.running && GiftShow.state?.phase === 'open'", "no show")
        profile.press(Qt.Key.Key_Return)
        profile.wait(f"{step} === 'open' && !GiftShow.running", "the present did not open")
    # Its name is purple, here and in the tile, and only screen readers get the words.
    profile.wait_for_text("#gift-opened h3 .px-shiny.px-gift", "Shiny Gift Pichu")
    profile.wait_for_text("[data-part=recent] .px-shiny.px-gift", "Shiny Gift Pichu")
    # The words for screen readers don't make a short name long.
    assert profile.js("document.querySelector('[data-part=recent] b.short .px-gift') !== null")
    profile.wait_for_text("#gift-level", "Lv 50")
    profile.wait_for_text("#gift-from", "From <b>Oura")
    profile.wait_for_text(
        "#gift-lock",
        "Locked until your trainer level is 50. You are at %d."
        % session.services.settings.get("trainer.level"),
    )
    if folder := os.environ.get("ANKIMON_PROOF_SCREENSHOTS"):
        QTest.qWait(1500)  # Its words appear one after the other.
        profile.window.grab().save(os.path.join(folder, "gift-opened-lock.png"))
    profile.wait_for_text("#gift-note", HOSTILE)
    assert profile.js("!document.querySelector('img[src=x]') && !window.a")
    assert session.services.db.get_pokemon_count() == before + 1
    profile.hold_enter()
    assert profile.js(is_open), "holding Enter closed the gift"

    profile.press(Qt.Key.Key_Right, Qt.Key.Key_Return)
    profile.wait(f"{step} === 'closed' && {at} === 0", "no place for another code")
    # While the server answers, Escape neither closes the pop-up nor the window, and the
    # pop-up is still there after somebody closed the window.
    with patch.object(gift_bridge, "run_query") as query:
        profile.press("K7QM-2XPD-9RTA", Qt.Key.Key_Return, Qt.Key.Key_Return)
        profile.wait(f"{step} === 'busy'", "nothing says that it asks the server")
        profile.press(Qt.Key.Key_Escape)
        assert profile.js(is_open) and profile.window.isVisible()
        profile.window.close()
        profile.window.show()
        assert profile.js(is_open), "the pop-up did not wait for the server"
        assert _wait_until(lambda: query.called), "the server was not asked"
        query.assert_called_once()
        refuse = query.call_args.args[2]
        refuse(gift_bridge.GiftProblem("choose"))
    profile.wait(f"{status} === {json.dumps(PROBLEMS['choose'])}", "no answer")
    assert profile.js(value) == "K7QM2XPD9RTA" and not profile.js("GiftShow.running")
    # The page to choose on is one press away, and then the next press opens the gift.
    with patch.object(gift_bridge.QDesktopServices, "openUrl", return_value=True) as browser:
        profile.press(Qt.Key.Key_Return)
        profile.wait("document.activeElement.textContent === 'Open'", "did not go on to Open")
    assert browser.call_args.args[0].toString().endswith("/choose#K7QM2XPD9RTA")
    profile.press(Qt.Key.Key_Up, "a")
    profile.wait("document.getElementById('gift-choose').hidden", "still for the old code")
    profile.press(Qt.Key.Key_Escape)
    profile.wait(f"!{is_open}", "Escape did not close the pop-up")
    assert profile.window.isVisible(), "Escape closed the window"

    # The code that failed is still there, but the player has copied another one.
    QApplication.clipboard().setText("Your gift code is `BBBB-1111-AAAA`.")
    menu["Use a Gift Code"].trigger()
    profile.wait(f"{is_open} && {value} === 'BBBB1111AAAA'", "the old code is there")
    assert profile.js(status) == ""
    profile.window.close()
    profile.window.show()
    profile.wait(f"!{is_open}", "the pop-up survived closing the window")
    menu["Use a Gift Code"].trigger()
    profile.wait(is_open, "the pop-up did not open again")

    # The longest note fits in wide letters, and the form does not keep its height.
    box = "document.querySelector('#gift-dialog > .px-box')"
    size = profile.window.size()
    profile.window.resize(840, 590)
    profile.wait("innerWidth === 840", "the window has another size")
    height = profile.js(f"{box}.offsetHeight")
    answer = {"name": "Pichu", "level": 5, "shiny": False, "note": "漢" * 200, "from": "漢" * 32}
    profile.js(f"window.showGift({json.dumps(answer)})")
    profile.wait(f"{step} === 'open'", "the present did not open")
    assert profile.js(f"{box}.scrollHeight <= {box}.clientHeight"), "the note is cut off"
    note_style = "getComputedStyle(document.getElementById('gift-note')).fontStyle"
    assert profile.js(note_style) == "normal", "Chinese is slanted"
    profile.press(Qt.Key.Key_Escape)
    profile.wait(f"!{is_open}", "Escape did not close the present")
    menu["Use a Gift Code"].trigger()
    profile.wait(f"{is_open} && {step} === 'closed'", "no place for another code")
    assert profile.js(f"{box}.offsetHeight") == height
    profile.press(Qt.Key.Key_Escape)
    profile.wait(f"!{is_open}", "Escape did not close the pop-up")
    profile.window.resize(size)
    errors = [event for event in session.events.drain() if event["type"] == "error"]
    assert not errors, errors


def _check_arrow_keys(profile, window):
    """Follow every arrow from every stop. Nothing may be out of reach or covered."""
    walk = """
        (() => {
            const visible = selector => Array.from(document.querySelectorAll(selector))
                .filter(element => element.getClientRects().length);
            const tabs = visible('.px-tab');
            const open = tab => { if (tab && !tab.hasAttribute('aria-current')) tab.click(); };
            const all = new Set();
            for (const tab of tabs.length ? tabs : [null]) {
                open(tab);
                visible('.app-container [data-stop]').forEach(stop => all.add(stop));
            }
            open(tabs[0]);
            const stops = Array.from(all);
            const covered = new Set();
            const reached = new Map([[stops[0], tabs[0]]]);  // And the tab each one is on
            const queue = [stops[0]];
            while (queue.length) {
                const from = queue.shift();
                for (const key of ['ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight']) {
                    open(reached.get(from));
                    from.focus();
                    document.dispatchEvent(new KeyboardEvent('keydown', {key, bubbles: true}));
                    const next = document.activeElement;
                    const box = next.getBoundingClientRect();
                    const top = document.elementFromPoint(box.x + box.width / 2, box.bottom - 3);
                    if (!next.contains(top)) covered.add(next.textContent);
                    if (!reached.has(next)) {
                        reached.set(next, tabs.find(tab => tab.hasAttribute('aria-current')));
                        queue.push(next);
                    }
                }
            }
            document.activeElement.blur();
            open(tabs[0]);
            return {
                tabs: tabs.map(tab => tab.textContent),
                covered: Array.from(covered),
                missed: stops.filter(stop => !reached.has(stop)).map(stop => stop.textContent),
                wide: document.documentElement.scrollWidth > innerWidth,
            };
        })()
    """
    seen = """
        (() => {
            const tabs = Array.from(document.querySelectorAll('.px-tab')).filter(e => e.getClientRects().length);
            return [tabs.length, innerWidth, innerHeight];
        })()
    """
    room = """
        (() => {
            const modes = document.body.classList, tabbed = modes.contains('tabbed');
            modes.remove('tabbed');
            const boxes = ['.content-scroll', '.pokemon'].map(name => {
                const box = document.querySelector(name);
                return `${name} has ${box.clientWidth} x ${box.clientHeight} and needs ${box.scrollWidth} x ${box.scrollHeight}`;
            });
            modes.toggle('tabbed', tabbed);
            return boxes.join(', ');
        })()
    """
    for (width, height), tabs in SIZES.items():
        window.resize(width, height)
        assert _wait_until(
            lambda: profile.js(seen) == [len(tabs), width, height], 8
        ), f"tabs did not settle for {width} x {height}: {profile.js(seen)}, {profile.js(room)}"
        result = profile.js(walk)
        expected = {"tabs": tabs, "covered": [], "missed": [], "wide": False}
        assert result == expected, (width, result)
    window.resize(*next(iter(SIZES)))


def _check_long_names(profile, window):
    """Panels keep to the page and cut nothing off. Too wide for one page means tabs."""
    # The first team is almost too wide for one page, the second far too wide.
    teams = [
        json.dumps(
            [
                {"id": f"long-{name}", "n": name, "l": 100, "s": n % 2, "sprite": ""}
                for n, name in enumerate(names.split())
            ]
        )
        for names in (
            "Typhlosion Feraligatr Corviknight Centiskorch Lucario Garchomp",
            "Crabominable Polteageist Barraskewda Pikachu Eevee Corviknight",
        )
    ]
    outside = """
        (() => {
            const past = (inner, outer) => inner.getBoundingClientRect().right
                > outer.getBoundingClientRect().right + 0.5;
            const shown = selector => Array.from(document.querySelectorAll(selector))
                .filter(element => element.getClientRects().length);
            const found = [];
            const tabs = shown('.px-tab');
            for (const tab of tabs.length ? tabs : [null]) {
                tab?.click();
                for (const panel of shown('.page .px-panel')) {
                    if (past(panel, document.querySelector('.page'))) found.push(panel.id);
                    for (const label of panel.querySelectorAll('.label')) {
                        if (label.getClientRects().length && past(label, panel)) found.push(label.textContent);
                    }
                }
            }
            tabs[0]?.click();
            return found;
        })()
    """
    profile.js("trainer.getProfile().then(data => { window.saved = data; }); 0")
    profile.wait("Boolean(window.saved)", "the page could not ask for its data")
    for width, height in ((1180, 720), (1120, 720), (840, 590), (536, 640), (420, 640)):
        window.resize(width, height)
        profile.wait(f"innerWidth === {width}", f"the page is not {width} px wide")
        for team in teams:
            profile.js(
                f"liveRefreshProfile({{...saved, team: {team}, recent: {team}}}); 0"
            )
            assert profile.js(outside) == [], f"past its edge at {width} px"
    profile.js("initializeProfile(saved); 0")
    window.resize(*next(iter(SIZES)))


def main() -> int:
    session = start_real_session(first_run=True, webengine=True, require_webengine=True)
    from Ankimon.ankimon_items_web.shop_obj import SCREEN_TEAM
    from Ankimon.singletons import get_items_window

    settings = session.services.settings
    window = get_items_window()
    window.show()
    profile = ProfilePage(window)
    profile.open()

    _check_new_profile(profile)
    _check_name(profile, settings)
    sprite = _check_sprite_chooser(profile, settings)

    profile.open()
    profile.wait_for_text(".trainer-name", "Rowan")
    assert profile.js(
        f"document.querySelector('.portrait img').src.endsWith('/{sprite}.png')"
    )

    _check_live_updates(profile, session)
    _check_export(profile, session)
    _check_gift_code(profile, session)
    _check_long_names(profile, window)
    _check_arrow_keys(profile, window)
    if len(sys.argv) > 1:
        profile.wait("innerWidth === 1180", "the window did not return to its size")
        _wait_until(lambda: False, 1)  # Let the page paint at its new size.
        assert window.grab().save(sys.argv[1])

    profile.click("#manage-team")
    assert _wait_until(lambda: window.current_screen == SCREEN_TEAM), "Manage"

    print(f"probe_real_profile: OK (saved name and sprite {sprite!r}, live updates)")
    window.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
