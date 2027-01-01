"""Tier-2 WebEngine probe: edit and save a team in the real Team screen.

Opens Team in the real web shell with a seeded save, then uses the page's own
controls to switch, add and remove Pokémon, choose who gets XP Share and change
the rotation. It checks that nothing is stored before Save Team, that the stored
team is right after it, and that reopening the window shows the saved team.

Run (Tier-2 environment; xvfb-run on Linux):
    python -m harness.checks.probe_real_team_page
"""

from __future__ import annotations

import json
import os
import pathlib
import sys

# WebEngine must be configured and imported before QApplication is constructed.
os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")
os.environ.setdefault(
    "QTWEBENGINE_CHROMIUM_FLAGS",
    "--no-sandbox --disable-gpu --disable-dev-shm-usage",
)

from PyQt6.QtCore import QPoint, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWebEngineCore import qWebEngineChromiumVersion
from PyQt6.QtWebEngineWidgets import QWebEngineView  # noqa: F401

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from harness.checks.probe_real_webengine import _run_javascript, _wait_until
from harness.fixtures import build_pokemon
from harness.real_env import start_real_session

TEAM = [("pikachu", 33), ("eevee", 26), ("charizard", 38)]
BOX = [("snorlax", 39), ("lapras", 32)]


def main() -> int:
    session = start_real_session(first_run=True, webengine=True, require_webengine=True)
    from Ankimon.singletons import get_items_window

    db, settings = session.services.db, session.services.settings
    ids = {}
    for species, level in TEAM + BOX:
        pokemon = build_pokemon({"species": species, "level": level})
        gift = {"gift_id": "probe"} if species == "snorlax" else {}
        db.save_pokemon({**pokemon.to_dict(), **gift})
        ids[species] = str(pokemon.individual_id)
    db.set_main_pokemon(ids["eevee"])
    db.save_team([{"individual_id": ids[species]} for species, _ in TEAM])
    settings.set("trainer.xp_share", None)
    settings.set("controls.team_cycle_count", 2)

    def stored():
        by_id = {value: name for name, value in ids.items()}
        team = [by_id[str(row["individual_id"])] for row in db.get_team()]
        return team, by_id.get(str(settings.get("trainer.xp_share")))

    window = get_items_window()
    window.show()
    window.load_screen("team")
    assert _wait_until(lambda: "team" in window.ready_screens), "Team did not load"
    page = window.webview_team.page()

    def js(script):
        return _run_javascript(page, f"(() => {{ {script} }})()")

    def text(selector):
        return js(
            f"return document.querySelector({json.dumps(selector)})?.textContent.trim()"
        )

    def click(selector, containing=""):
        clicked = js(
            f"const found = [...document.querySelectorAll({json.dumps(selector)})]"
            f".find((element) => element.textContent.includes({json.dumps(containing)}));"
            "found?.click(); return Boolean(found);"
        )
        assert clicked, f"nothing to click: {selector} {containing}"

    def command(slot, name):
        click(f"#slot-{slot}")
        click("#menu button", name)

    def pick(name):
        rows = "return document.querySelectorAll('#roster .pick').length"
        assert _wait_until(lambda: js(rows) >= 5), "the roster did not load"
        click("#roster .pick", name)

    def tags(slot):
        return js(
            f"return [...document.querySelectorAll('#slot-{slot} .px-tag')]"
            ".map((tag) => tag.textContent)"
        )

    assert _wait_until(lambda: text("#team-count") == "3/6"), text("#team-count")
    assert [tags(0), tags(1), tags(2)] == [["Rotation"], ["In battle", "Rotation"], []]

    # The tiles start under the title picture and end under Save Team, and the
    # names start under the tabs.
    offsets = js(
        "const box = (part) => document.querySelector(part).getBoundingClientRect();"
        "return [box('#slot-0').left - box('.app-logo').left,"
        " box('#slot-1').right - box('#save-btn').right,"
        " box('#slot-0 .px-name').left - box('.px-tab').left].map(Math.round)"
    )
    assert offsets == [0, 0, 0], offsets
    title = (
        "(() => { const { left, top, width } = document.getElementById('nav-trigger')"
        ".getBoundingClientRect(); return [left, top, width].map(Math.round); })()"
    )
    team_title = _run_javascript(page, title)

    # XP Share only has the gold cursor beside its name.
    def tab_to(selector):
        for _ in range(20):
            QTest.keyClick(window.webview_team.focusProxy(), Qt.Key.Key_Tab)
            QTest.qWait(40)
            if js(f"return document.activeElement.matches({json.dumps(selector)})"):
                return js(
                    "const { outlineStyle, boxShadow } = getComputedStyle(document.activeElement);"
                    "return [outlineStyle, boxShadow]"
                )
        raise AssertionError(f"Tab does not reach {selector}")

    window.webview_team.focusProxy().setFocus()
    assert tab_to("#xp-share-mode") == ["none", "none"]
    cursor = "getComputedStyle(document.querySelector('[data-part=xp-share-mode] .px-name'), '::before')"
    assert js(f"return {cursor}.content") != "none", "XP Share has no cursor"

    # Switch a slot, fill an empty one and give XP Share to a team member.
    command(0, "Switch")
    # The hint can be read, and an arrow with the focus gets a gold line.
    # Chromium 122 (Anki 25.09) and older give the color of the field for its hint.
    if int(qWebEngineChromiumVersion().split(".")[0]) > 122:
        hint = "getComputedStyle(document.getElementById('picker-search'), '::placeholder').color"
        assert js(f"return {hint}") == {"dark": "rgb(148, 161, 179)", "light": "rgb(79, 90, 102)"}[
            js("return document.documentElement.dataset.theme") or "dark"
        ]
    outline, line = tab_to("#picker .px-arrow")
    gold = js(
        "const probe = document.body.appendChild(document.createElement('i'));"
        "probe.style.color = 'var(--cursor)'; const { color } = getComputedStyle(probe);"
        "probe.remove(); return color"
    )
    assert outline == "none" and line.startswith(gold) and "inset" in line, line
    pick("Snorlax")
    click("#slot-4")
    pick("Lapras")
    command(1, "Give XP Share")
    assert _wait_until(lambda: text("#save-btn") == "Save Team (3)"), text("#save-btn")
    assert "XP Share" in tags(1)
    assert stored() == (["pikachu", "eevee", "charizard"], None), (
        "stored before Save Team"
    )

    # The holder can also be a Pokémon outside the team.
    click("#xp-share")
    pick("Pikachu")
    assert "XP Share" not in tags(1) and "Pikachu" in text("#xp-share")

    # The rotation is saved at once and does not need Save Team. Its list is the
    # page's own, so a click must open that one.
    js(
        "document.getElementById('rotation').dispatchEvent("
        "new MouseEvent('mousedown', { bubbles: true, cancelable: true }));"
    )
    click("#menu button", "First 4")
    assert _wait_until(lambda: settings.get("controls.team_cycle_count") == 4)

    click("#save-btn")
    assert _wait_until(lambda: text("#save-status") == "All saved"), text(
        "#save-status"
    )
    assert stored() == (["snorlax", "eevee", "charizard", "lapras"], "pikachu"), (
        stored()
    )

    # Leaving with an unsaved change asks first, and Discard drops the change.
    command(1, "Remove")
    js("window.navBeforeLeave(() => { window.left = true; });")
    assert js("return !document.getElementById('unsaved').classList.contains('hidden')")
    click("#unsaved [data-act=leave-discard]")
    assert js("return window.left") is True and text("#save-status") == "All saved"

    # Reopening the window shows what was saved, without the gap in slot 4.
    window.close()
    window.show()
    window.load_screen("team")
    assert _wait_until(lambda: text("#team-count") == "4/6"), text("#team-count")
    names = [text(f"#slot-{slot} .px-name") for slot in range(6)]
    assert names == [
        "Gift Snorlax",  # Only for screen readers. The name is purple.
        "Eevee",
        "Charizard",
        "Lapras",
        "Add Pokémon",
        "Add Pokémon",
    ], names
    assert js("return document.querySelector('#slot-0 .px-gift').dataset.tip") == "Gift"
    assert "Pikachu" in text("#xp-share")

    # The team changes behind the open page, as when a Shedinja joins. Save Team must
    # not undo that. It shows the saved team, and then the player can save again.
    changed = ["snorlax", "eevee", "charizard", "lapras", "pikachu"]
    db.save_team([{"individual_id": ids[species]} for species in changed])
    command(1, "Remove")
    click("#save-btn")
    assert _wait_until(lambda: text("#team-count") == "5/6"), text("#team-count")
    assert "Nothing was saved" in text("#toast") and text("#save-status") == "All saved"
    assert stored() == (changed, "pikachu"), stored()
    command(4, "Remove")
    click("#save-btn")
    assert _wait_until(lambda: stored() == (changed[:4], "pikachu")), stored()
    assert _wait_until(lambda: text("#save-status") == "All saved")

    # More saves work without opening the page again.
    command(3, "Remove")
    click("#save-btn")
    assert _wait_until(lambda: stored() == (changed[:3], "pikachu")), stored()
    assert _wait_until(lambda: text("#save-status") == "All saved")
    click("#slot-3")
    pick("Lapras")
    click("#save-btn")
    assert _wait_until(lambda: stored() == (changed[:4], "pikachu")), stored()
    assert _wait_until(lambda: text("#save-status") == "All saved")

    # A team that can't be read looks empty, but is never saved as an empty one.
    read, db.get_team = db.get_team, lambda: 1 / 0
    window.push_screen_data()
    assert _wait_until(lambda: text("#team-count") == "0/6"), text("#team-count")
    assert "could not be read" in text("#toast")
    db.get_team = read
    click("#slot-0")
    pick("Lapras")
    click("#save-btn")
    assert _wait_until(lambda: text("#team-count") == "4/6"), text("#team-count")
    assert "Nothing was saved" in text("#toast")
    assert stored() == (changed[:4], "pikachu"), stored()

    # A gift that waits for a trainer level is in the list, but can't be chosen (#1435).
    pikachu, before = db.get_pokemon(ids["pikachu"]), stored()
    db.save_pokemon({**pikachu, "unlock_level": 50})
    db.save_team([{"individual_id": ids[species]} for species in changed[:4]])
    window.push_screen_data()
    assert _wait_until(lambda: text("#xp-share") == "Nobody"), text("#xp-share")
    click("#slot-4")
    pick("Pikachu")
    locked = "document.querySelector('.pick[data-id=\"%s\"]')" % ids["pikachu"]
    assert js(f"return {locked}.ariaDisabled") == "true"
    assert js(f"return {locked}.querySelector('.px-tag').textContent") == "Locked"
    why = "Pikachu: Locked until your trainer level is 50. You are at %d." % (settings.get("trainer.level") or 0)
    assert js(f"return {locked}.dataset.pick") == why
    if folder := os.environ.get("ANKIMON_PROOF_SCREENSHOTS"):
        js(f"{locked}.focus()")
        QTest.qWait(400)
        pathlib.Path(folder).mkdir(parents=True, exist_ok=True)
        assert window.grab().save(str(pathlib.Path(folder) / "team-picker-lock.png"))
    assert text("#team-count") == "4/6", "a locked gift joined the team"
    db.replace_pokemon({**pikachu, "individual_id": "open"}, ids["pikachu"])
    ids["pikachu"] = "open"
    settings.set("trainer.xp_share", "open")
    window.push_screen_data()
    assert _wait_until(lambda: "Pikachu" in text("#xp-share")), text("#xp-share")
    assert stored() == before, stored()

    # A refresh while a menu and the picker are open closes both.
    click("#slot-1")
    window.push_screen_data()
    assert _wait_until(
        lambda: js("return document.getElementById('menu').matches('.hidden')")
    )
    command(1, "Switch")
    window.push_screen_data()
    assert _wait_until(
        lambda: js("return document.getElementById('picker').matches('.hidden')")
    )

    # Matchups: Snorlax, Eevee, Charizard and Lapras against Rock.
    click("[data-tab=matchups]")
    click("#foe-Rock")
    signs = js(
        "return [...document.querySelectorAll('.fighter')].map((fighter) =>"
        " [...fighter.querySelectorAll('.signs span')].map((s) => s.textContent).join())"
    )
    assert signs == ["", "", "Takes 4x", "Hits hard,Takes double"], signs
    # Snorlax is a gift. The ground is darker then, because its name is purple.
    assert js("return getComputedStyle(document.getElementById('stage')).getPropertyValue('--deep').trim()") == "10%"

    # With sprites hidden, a Poké Ball stands in for each of the four.
    balls = (
        "return [...document.querySelectorAll('.fighter')].filter((fighter) =>"
        " getComputedStyle(fighter, '::before').content !== 'none').length"
    )
    assert js(balls) == 0
    window._apply_sprite_visibility(False)
    assert _wait_until(lambda: js(balls) == 4), js(balls)
    window._apply_sprite_visibility(True)
    assert _wait_until(lambda: js(balls) == 0), js(balls)

    # The order of the types. A click on its name changes it, as on XP Share.
    order = (
        "return [document.getElementById('matchup-order').textContent,"
        " ...document.querySelectorAll('.foe')].map((part) => part.dataset?.foe || part)"
    )
    opened = "return document.querySelector('.foe[aria-checked=\"true\"]').dataset.foe"
    window.push_screen_data()  # Opens the best type again.
    assert _wait_until(lambda: js(opened) != "Rock"), js(opened)
    best, best_first = js(opened), js(order)
    assert best_first[:2] == ["Best first", best], best_first
    middle = js(
        "const { left, top, width, height } = document.querySelector('#matchup-order .choice')"
        ".getBoundingClientRect(); return [left + width / 2, top + height / 2].map(Math.round)"
    )
    QTest.mouseClick(
        window.webview_team.focusProxy(), Qt.MouseButton.LeftButton, pos=QPoint(*middle)
    )
    assert _wait_until(lambda: js(order) != best_first), "the order did not change"
    assert js(order) == ["A to Z", *sorted(best_first[1:])] and js(opened) == best
    window.push_screen_data()
    QTest.qWait(200)
    assert js(order)[0] == "A to Z" and js(opened) == best
    click("#matchup-order")
    assert js(order) == best_first and js(opened) == best

    # After a change of the team, its new best type is open. Discard shows now.
    click("[data-tab=party]")
    command(3, "Remove")
    click("[data-tab=matchups]")
    assert js(opened) == js(order)[1] != best, js(opened)

    # At every width the words fit, nothing overlaps, and Up goes one row up and from
    # the first row to the tab.
    header = (
        "const parts = ['#nav-trigger', '[data-tab=party]', '[data-tab=matchups]',"
        " '#matchup-order', '#discard-btn', '#save-btn'].map((part) =>"
        " document.querySelector(part).getBoundingClientRect());"
        "const choice = document.querySelector('#matchup-order .choice');"
        "const word = document.createRange(); word.selectNodeContents(choice);"
        "const apart = (a, b) => a.right <= b.left || b.right <= a.left"
        " || a.bottom <= b.top || b.bottom <= a.top;"
        "return word.getBoundingClientRect().width <= choice.clientWidth"
        " && parts.every((a, i) => a.left >= 0 && a.right <= innerWidth"
        " && parts.every((b, j) => i === j || apart(a, b)))"
    )
    rows = (
        "return [...new Set([...document.querySelectorAll('.foe')].map((foe) => foe.offsetTop))]"
        ".map((top) => [...document.querySelectorAll('.foe')].filter((foe) => foe.offsetTop === top)"
        ".map((foe) => foe.id))"
    )
    focused = "return document.activeElement.id || document.activeElement.dataset.tab"
    for width in (1180, 840, 761, 760, 600, 440, 421, 420, 360, 320):
        window.resize(width, 640)
        assert _wait_until(lambda: js("return innerWidth") == width), width
        for _ in range(2):
            assert js(header), f"the header does not fit at {width}px: {js(order)[0]}"
            click("#matchup-order")
        if 360 <= width <= 760:
            height = js("return document.getElementById('top-bar').offsetHeight")
            assert height == 89, f"the header has more than two rows at {width}px"
        above = ["matchups"]
        for row in js(rows):
            for foe in row:
                js(f"document.getElementById('{foe}').focus()")
                QTest.keyClick(window.webview_team.focusProxy(), Qt.Key.Key_Up)
                assert _wait_until(lambda: js(focused) in above), (width, foe, js(focused))
            above = row
    # Discard goes away, and the order moves under the second half of a double click.
    click("#discard-btn")
    js(
        "document.getElementById('matchup-order').dispatchEvent("
        "new MouseEvent('click', { bubbles: true, detail: 2 }))"
    )
    assert js(order) == best_first, "a double click on Discard changed the order"
    window.resize(1180, 720)
    click("[data-tab=party]")
    assert not js("return document.getElementById('matchup-order').checkVisibility()")

    # ORAS gives XP to the whole team. It is the same setting as in Settings, and
    # the bridge refuses anything else.
    click("#xp-share-mode")
    assert _wait_until(lambda: settings.get("trainer.xp_share_mode") == "oras")
    assert text("#xp-share") == "Whole team"
    assert all("XP Share" in tags(slot) for slot in range(4))
    window.team_bridge.saveXpShareMode("everyone")
    assert settings.get("trainer.xp_share_mode") == "oras"
    assert str(settings.get("trainer.xp_share")) == ids["pikachu"], (
        "the holder was lost"
    )

    # Without a key for Next, the hint says where to choose one.
    hint = "return document.getElementById('rotation').closest('[data-tip]').dataset.tip"
    assert "Press 9 while reviewing" in js(hint), js(hint)
    settings.set("controls.team_cycle_key", "")
    js(f"window.initializeTeam({json.dumps(window.team_bridge.getTeam())})")
    assert "give Next a key" in js(hint), js(hint)

    # The title stays in place when the player goes to another screen.
    window.load_screen("settings")
    assert _wait_until(lambda: "settings" in window.ready_screens), (
        "Settings did not load"
    )
    settings_page = window.webview_settings.page()
    assert _wait_until(lambda: _run_javascript(settings_page, title) == team_title), (
        team_title,
        _run_javascript(settings_page, title),
    )

    print(
        "probe_real_team_page: OK (commands, picker, XP Share, rotation, save, leave, reopen, matchups, their order)"
    )
    window.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
