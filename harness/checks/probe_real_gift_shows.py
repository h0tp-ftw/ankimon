"""Every show that plays when a gift opens, in the real page, from its start to its end.

Run with python -m harness.checks.probe_real_gift_shows [name ...]. The probe turns the
clock itself, so it sees every picture of a show in a second or two.
"""

import json
import os
import sys
from pathlib import Path
from unittest.mock import patch

from harness.checks.probe_real_profile import ProfilePage
from harness.real_env import start_real_session

# Enter at once, as with a code that was copied: the script of the show isn't there yet.
SEND = """
    openGift();
    document.querySelectorAll('#gift-code input').forEach((box, i) => { box.value = 'K7QM2XPD9RTA'[i]; });
    document.getElementById('gift-form').requestSubmit(); 0
"""
GIFT = {"name": "Wooloo", "level": 25, "shiny": False, "note": "Thank you!", "from": "Oura"}
SPRITE = "../user_files/sprites/front_default/831.png"
LAYERS = "document.querySelectorAll('.gift-layer')"
# What a show may have changed in the page
STYLED = (
    'document.querySelectorAll(":is(.app-container, #gift-dialog, #gift-dialog *)'
    """[style]:not([style=''], #gift-picture, .gift-layer)")"""
)
# Reading it fails if the page was given a file and not its data.
SCENE = "document.querySelector('.gift-layer').toDataURL()"


def draw_sprites(folder, urls):
    """A stand-in for each sprite that the shows ask for. CI has none."""
    from PyQt6.QtCore import Qt
    from PyQt6.QtGui import QColor, QImage, QPainter

    for number, url in enumerate(sorted(urls)):
        picture = QImage(96, 96, QImage.Format.Format_ARGB32)
        picture.fill(Qt.GlobalColor.transparent)
        painter = QPainter(picture)
        painter.setBrush(QColor.fromHsv(number * 37 % 360, 180, 220))
        painter.drawEllipse(18, 24, 60, 66)
        painter.end()
        file = folder / url.removeprefix("../user_files/")
        file.parent.mkdir(parents=True, exist_ok=True)
        assert picture.save(str(file))


def play(profile, name, size, theme, hidden):
    where = f"{name}, {theme}{', without sprites' if hidden else ''}"
    profile.window.resize(*size)
    profile.wait(f"innerWidth === {size[0]}", "the window has another size")
    profile.js(f"""
        document.documentElement.dataset.theme = {json.dumps(theme)};
        document.body.classList.toggle('ankimon-sprites-hidden', {json.dumps(hidden)});
        GiftShow.byHand = true; 0
    """)
    profile.js(SEND)
    profile.wait("GiftShow.state?.phase === 'wait'", f"{where}: does not begin")
    profile.js("GiftShow.turn('wait', 900); 0")
    profile.js(f"showGift({json.dumps({**GIFT, 'sprite': '' if hidden else SPRITE})}); 0")
    profile.wait("GiftShow.state?.phase === 'open'", f"{where}: no gift")
    state = profile.js("GiftShow.turn('open', 3000)")
    assert not state["spoken"], f"{where}: the name is there from the start"
    assert profile.js("document.getElementById('gift-dialog').dataset.step") == "show"
    # In parts, as one long script would block the page.
    length = 3000
    while state["phase"] == "open":
        length += 1000
        assert length < 16_000, f"{where}: never ends"
        state = profile.js(f"GiftShow.turn('open', {length})")
    assert state["phase"] == "rest" and state["landed"], f"{where}: {state}"
    assert profile.js("document.getElementById('gift-dialog').dataset.step") == "open"
    assert profile.js(f"{LAYERS}.length") == 1, f"{where}: a layer is left"
    changed = profile.js(f"[...{STYLED}].map(element => element.outerHTML.slice(0, 160))")
    assert changed == [], f"{where}: the page is changed: {changed}"
    # It lives on, and it starts from the last picture.
    last = profile.js(SCENE)
    profile.js("GiftShow.turn('rest', 6000); 0")
    assert profile.js(SCENE) != last, f"{where}: the end stands still"
    return where


def main(names):
    session = start_real_session(webengine=True, require_webengine=True)
    from PyQt6.QtTest import QTest

    from Ankimon.ankimon_profile_web import gift_bridge
    from Ankimon.singletons import get_items_window

    def only(name):
        return patch.object(gift_bridge, "SHOWS", (name,))

    names = names or gift_bridge.SHOWS
    window = get_items_window()
    window.show()
    profile = ProfilePage(window)
    profile.open()
    profile.js("window.problems = []; console.error = (...words) => problems.push(words.join(' ')); 0")
    close = "document.querySelector('#gift-opened [data-close]').click(); 0"

    asked = set()
    find = gift_bridge.picture_file
    with patch.object(gift_bridge, "run_query"):  # The server never answers. play() does.
        with patch.object(
            gift_bridge, "picture_file", lambda url, *folders: asked.add(url) or find(url, *folders)
        ):
            for name in names:
                # A sprite can be missing, too.
                for hidden, theme in ((True, "light"), (False, "dark")):
                    with only(name):
                        where = play(profile, name, (420, 640), theme, hidden)
                    window.gift_bridge._busy = False
                    profile.js(close)
                    profile.wait(f"{LAYERS}.length === 0", f"{where}: closing leaves it")
        assert SPRITE in asked
        draw_sprites(Path(session.user_path), asked)
        for name in names:
            with only(name):
                where = play(profile, name, (1180, 720), "dark", False)
            window.gift_bridge._busy = False
            # In another window, the scene is made again.
            window.resize(840, 590)
            profile.wait(
                f"{LAYERS}.length === 1 && {LAYERS}[0].clientWidth >= 840 && {LAYERS}[0].clientWidth < 850"
                " && GiftShow.state?.phase === 'rest'",
                f"{where}: does not fit another window",
            )
            assert profile.js(f"{SCENE}.length") > 5000, f"{where}: nothing to see"
            profile.js(close)
            profile.wait(f"{LAYERS}.length === 0", f"{where}: closing leaves it")
            # A code that is refused, in the middle of it
            profile.js("GiftShow.byHand = false; 0")
            with only(name):
                profile.js(SEND)
                profile.wait("GiftShow.state?.phase === 'wait' && GiftShow.state.count > 5", f"{where}: does not play")
            profile.js("showGift({problem: 'No gift.'}); 0")
            window.gift_bridge._busy = False
            assert profile.js(f"{LAYERS}.length + {STYLED}.length") == 0, f"{where}: a refusal leaves it"
            assert not profile.js("GiftShow.running")
            print(f"  {where}: OK")
    # With reduced motion nothing moves, and only the last picture shows.
    step = "document.getElementById('gift-dialog').dataset.step"
    profile.js("window.motion = matchMedia; window.matchMedia = () => ({matches: true}); 0")
    for name in names:
        with patch.object(gift_bridge, "run_query"), only(name):
            profile.js(SEND)
            profile.wait("GiftShow.state?.phase === 'wait'", f"{name}: does not load")
            blank = profile.js(SCENE)
            QTest.qWait(200)
            count, scene = profile.js("GiftShow.state.count"), profile.js(SCENE)
            assert (count, scene) == (0, blank), f"{name}: moves, {count}, {len(blank)} and {len(scene)}"
            profile.js(f"showGift({json.dumps({**GIFT, 'sprite': SPRITE})}); 0")
            profile.wait(f"{step} === 'open' && GiftShow.state?.phase === 'over'", f"{name}: no gift")
            assert profile.js(SCENE) != blank, f"{name}: no last picture"
        window.gift_bridge._busy = False
        profile.js(close)
        profile.wait(f"{LAYERS}.length + {STYLED}.length === 0", f"{name}: closing leaves it")
    profile.js("window.matchMedia = window.motion; 0")
    # One that takes long to load: a click, and two new sizes of the window, come before it is there.
    profile.js("""
        window.drawn = [];
        GiftShow.add('slow', {
            async load(stage) { await new Promise(done => setTimeout(done, 700)); stage.layer(true); stage.set(stage.dom.box, {opacity: 1}); stage.state.there = true; },
            open(stage) { stage.done(); }, still(stage) { drawn.push(Boolean(stage.state.there)); },
        }); 0""")
    click = "document.getElementById('gift-dialog').dispatchEvent(new PointerEvent('pointerdown', {bubbles: true})); document.getElementById('gift-dialog').click(); 0"
    with patch.object(gift_bridge, "run_query"), only("slow"):
        profile.js(SEND)
        profile.wait("GiftShow.state?.phase === 'load'", "slow: does not begin")
        profile.js(f"showGift({json.dumps(GIFT)}); 0")
        QTest.qWait(100)
        profile.js(click)
        profile.wait(f"{step} === 'open' && !GiftShow.running", "slow: no gift")
        window.resize(900, 640)
        QTest.qWait(500)  # In the middle of making it again
        window.resize(980, 660)
        profile.wait("drawn.length === 3 && !GiftShow.running", "slow: not drawn for each size")
        assert profile.js("drawn") == [True, True, True] and profile.js(f"{LAYERS}.length") == 1
        window.gift_bridge._busy = False
        profile.js(close)
        # A refusal that comes before it has loaded
        profile.js(SEND)
        profile.wait("GiftShow.state?.phase === 'load'", "slow: does not begin again")
        profile.js("showGift({problem: 'No gift.'}); 0")
        QTest.qWait(800)
        assert profile.js(f"{LAYERS}.length + {STYLED}.length") == 0, "slow: a refusal leaves it"
        window.gift_bridge._busy = False
        # A new size while the gift waits for the show
        profile.js("drawn = []; 0")
        profile.js(SEND)
        profile.wait("GiftShow.state?.phase === 'load'", "slow: does not begin a third time")
        profile.js(f"showGift({json.dumps(GIFT)}); 0")
        window.resize(900, 640)
        profile.wait(f"{step} === 'open' && !GiftShow.running", "slow: a new size keeps the gift")
        profile.wait("drawn.length === 2 && !GiftShow.running", "slow: not made for the new size")
        assert profile.js("drawn") == [True, True] and profile.js(f"{LAYERS}.length") == 1
        window.gift_bridge._busy = False
        profile.js(close)
    # A show that breaks or never ends doesn't keep the gift away.
    broken = "{load() { throw Error('load'); }}", "{open() { throw Error('open'); }}", "{load: () => Promise.reject(Error('late')), open() {}}", "{wait() { throw Error('wait'); }, open(stage) { stage.done(); }}"
    for number, show in enumerate(broken):
        profile.js(f"GiftShow.add('broken-{number}', {show}); 0")
        with patch.object(gift_bridge, "run_query"), only(f"broken-{number}"):
            profile.js(SEND)
            profile.wait("GiftShow.state", f"broken show {number} does not begin")
            if "wait()" in show:
                profile.wait("problems.length === 4 && GiftShow.state.count > 5", "wait does not fail once")
            profile.js(f"showGift({json.dumps(GIFT)}); 0")
            profile.wait(f"{step} === 'open' && !GiftShow.running", f"broken show {number} keeps the gift")
        window.gift_bridge._busy = False
    profile.js("GiftShow.add('endless', {open() {}}); GiftShow.byHand = true; 0")
    with patch.object(gift_bridge, "run_query"), only("endless"):
        profile.js(SEND)
        profile.wait("GiftShow.state?.phase === 'wait'", "endless: does not begin")
        profile.js(f"showGift({json.dumps(GIFT)}); 0")
        profile.wait("GiftShow.state?.phase === 'open'", "endless: no gift")
        profile.js("GiftShow.turn('open', 60000); 0")
        assert profile.js(step) == "open" and not profile.js("GiftShow.running")
    problems = profile.js("problems")
    assert len(problems) == len(broken) and all("broken-" in problem for problem in problems), problems
    errors = [event for event in session.events.drain() if event["type"] == "error"]
    assert not errors, errors
    print(f"probe_real_gift_shows: OK, {len(names)} shows")
    return 0


if __name__ == "__main__":
    code = main(tuple(sys.argv[1:]))
    sys.stdout.flush()
    # Chromium can crash while Python takes the open window apart.
    os._exit(code)
