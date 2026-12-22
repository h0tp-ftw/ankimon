"""Render the real reviewer HUD in Chromium (#864).

Run: python -m harness.checks.probe_real_hud_css [screenshot.png]
Requires harness/requirements-webengine.txt and Qt's offscreen platform or xvfb.
The font-color typo was already fixed by #795; checking computed styles catches
its return, swallowed rules, and overrides that source-level brace checks miss.
"""

from __future__ import annotations

import itertools
import json
import pathlib
import sys
import uuid

# Configures Chromium and imports WebEngine before creating QApplication.
from harness.checks.probe_real_webengine import _run_javascript, _wait_until
from harness.real_env import start_real_session
from PyQt6.QtWebEngineCore import QWebEnginePage, qWebEngineChromiumVersion
from PyQt6.QtWebEngineWidgets import QWebEngineView


class CheckedPage(QWebEnginePage):
    def __init__(self, parent):
        super().__init__(parent)
        self.errors = []

    def javaScriptConsoleMessage(self, level, message, line, source):
        if level == self.JavaScriptConsoleMessageLevel.ErrorMessageLevel:
            self.errors.append(message)


def _seed_valid_active_pokemon(session):
    """Seed a valid active Pokémon into the disposable DB and mirror it onto the
    live object so post-#975 ``update_life_bar`` can render.

    ``update_life_bar`` now requires a matching DB row with a usable
    ``current_hp``; without one it clears the HUD and returns, which leaves this
    probe's ``unstyled`` result as ``None``. The renderer's fail-safe is correct
    — the probe's pre-#975 fixture (no seeded active Pokémon, relying on the
    in-memory placeholder) is what is stale. Seed the valid-state precondition
    here and assert it before the first refresh.

    Returns the shared ``individual_id``.
    """

    reviewer = session.services.reviewer
    main_pokemon = reviewer.main_pokemon
    assert main_pokemon is not None, "probe fixture: no active main Pokémon"

    individual_id = getattr(main_pokemon, "individual_id", None) or str(uuid.uuid4())

    saved_row = {
        "individual_id": individual_id,
        "name": getattr(main_pokemon, "name", "Pikachu"),
        "id": getattr(main_pokemon, "id", 25),
        "level": getattr(main_pokemon, "level", 5),
        "xp": getattr(main_pokemon, "xp", 0),
        "growth_rate": getattr(main_pokemon, "growth_rate", "medium-fast"),
        "base_stats": getattr(main_pokemon, "base_stats", None),
        "ev": getattr(main_pokemon, "ev", None),
        "iv": getattr(main_pokemon, "iv", None),
        "nature": getattr(main_pokemon, "nature", "serious"),
        "attacks": getattr(main_pokemon, "attacks", []),
        "friendship": getattr(main_pokemon, "friendship", 0),
        "pokemon_defeated": getattr(main_pokemon, "pokemon_defeated", 0),
        "shiny": getattr(main_pokemon, "shiny", False),
        "gender": getattr(main_pokemon, "gender", "N"),
        "type": getattr(main_pokemon, "type", ["Normal"]),
        "ability": getattr(main_pokemon, "ability", "Run Away"),
        "base_experience": getattr(main_pokemon, "base_experience", 112),
        "battle_status": getattr(main_pokemon, "battle_status", "Fighting"),
        "ev_yield": getattr(main_pokemon, "ev_yield", {}),
        "tier": getattr(main_pokemon, "tier", "Normal"),
        "held_item": getattr(main_pokemon, "held_item", None),
        "captured_date": getattr(main_pokemon, "captured_date", None),
    }

    live_max = getattr(main_pokemon, "max_hp", None)
    try:
        seeded_max = int(live_max) if live_max is not None else 0
    except (TypeError, ValueError, OverflowError):
        seeded_max = 0
    if seeded_max < 1:
        try:
            seeded_max = int(session.services.db._pokemon_max_hp(saved_row))
        except Exception:
            seeded_max = 1
    if seeded_max < 1:
        seeded_max = 1

    live_hp = getattr(main_pokemon, "current_hp", None)
    if live_hp is None:
        live_hp = getattr(main_pokemon, "hp", None)
    try:
        seeded_hp = int(live_hp) if live_hp is not None else seeded_max
    except (TypeError, ValueError, OverflowError):
        seeded_hp = seeded_max
    seeded_hp = max(1, min(seeded_hp, seeded_max))

    saved_row["current_hp"] = seeded_hp
    saved_row["max_hp"] = seeded_max

    main_pokemon.individual_id = individual_id
    main_pokemon.max_hp = seeded_max
    main_pokemon.hp = seeded_hp
    main_pokemon.current_hp = seeded_hp

    db = session.services.db
    assert db.save_pokemon(saved_row), (
        "probe fixture: seeding the active Pokémon failed"
    )

    fetched = db.get_pokemon(str(individual_id))
    assert fetched is not None, (
        "probe fixture: seeded active Pokémon row is missing from the DB"
    )
    assert fetched.get("current_hp") is not None, (
        "probe fixture: seeded active Pokémon row has no current_hp"
    )
    return individual_id


def _check_status_badges(session, view):
    """The badges sit outside their wrappers' boxes, so nothing in the page
    layout keeps the battle log off them or a long player name on screen."""
    page = view.page()
    settings = session.services.settings
    reviewer = session.services.reviewer
    main_pokemon, enemy_pokemon = reviewer.main_pokemon, reviewer.enemy_pokemon
    calls = []
    session.aqt.mw.reviewer.web.eval = lambda script, *a, **kw: calls.append(script)
    main_pokemon.battle_status = enemy_pokemon.battle_status = "tox"
    boosted = {"atk": 1, "def": 1, "spa": 1, "spd": 1}
    cases = 0
    for width, mode, sprites, stages in itertools.product(
        (400, 900), (1, 2), (True, False), ({}, boosted)
    ):
        case = (width, mode, sprites, bool(stages))
        view.resize(width, 500)
        assert _wait_until(
            lambda: _run_javascript(page, "window.innerWidth") == width
        ), (case, "viewport did not resize")
        settings.set("gui.show_mainpkmn_in_reviewer", mode)
        settings.set("gui.hud_player_sprite", sprites)
        settings.set("gui.hud_enemy_sprite", sprites)
        main_pokemon.stat_stages = dict(stages)
        calls.clear()
        reviewer.invalidate_hud_cache()
        reviewer.refresh_hud()
        for script in calls:
            _run_javascript(page, script)
        result = _run_javascript(
            page,
            """
            (() => {
                const rect = selector => {
                    const r = window.testHudRoot.querySelector(selector)
                        .getBoundingClientRect();
                    return {left: r.left, right: r.right, top: r.top, bottom: r.bottom};
                };
                const insets = {};
                for (let w = 200; w <= innerWidth; w += 50)
                    insets[w] = window.__ankimonHud.battleLogInset(w);
                return {
                    width: innerWidth, height: innerHeight, insets,
                    pill: rect('#myname-display'),
                    player: rect('#main-status-row #pokestatus'),
                    enemy: rect('#enemy-status-row #pokestatus'),
                };
            })()
            """,
        )
        for name in ("pill", "player"):
            assert 0 <= result[name]["left"] < result[name]["right"] <= width, (
                case,
                name,
                result,
            )
        assert result["player"]["bottom"] <= result["pill"]["top"], (case, result)
        for log_width, inset in result["insets"].items():
            log_left = (width - int(log_width)) / 2
            for name in ("player", "enemy"):
                badge = result[name]
                if badge["right"] <= log_left or badge["left"] >= width - log_left:
                    continue
                assert result["height"] - inset <= badge["top"] + 0.5, (
                    case,
                    log_width,
                    name,
                    "battle log covers the badge",
                    result,
                )
        cases += 1
    main_pokemon.battle_status = enemy_pokemon.battle_status = "fighting"
    main_pokemon.stat_stages = {}
    assert not page.errors, page.errors
    return cases


def _check_bottom_actions(session, view):
    """Anki keeps one bottom document while the HUD and encounter change."""
    from types import SimpleNamespace
    from aqt.reviewer import Reviewer
    from Ankimon import reviewer_ui

    mw = session.aqt.mw
    page = view.page()
    mw.state = "review"
    mw.bottomWeb = SimpleNamespace(eval=page.runJavaScript)
    s = session.services
    enemy = s.enemy_pokemon
    enemy.hp = 1
    enemy.ability = "Keen Eye"
    reviewer = Reviewer()
    # Fake Anki's _bottomHTML is empty. Supply the native side cells, the
    # space taken by four grading buttons and the bridge.
    loaded = []
    view.loadFinished.connect(loaded.append)
    view.resize(1000, 100)
    view.setHtml(
        "<style>body { margin: 0 } .stat > button { font: 13px sans-serif; "
        "box-sizing: content-box; margin: 0 9px; min-width: 60px; "
        "padding: 3px 12px; border: 1px solid }</style>"
        '<table id="innertable" width="100%" cellspacing="0" cellpadding="0"><tr>'
        '<td class="stat"><button>Edit</button></td>'
        '<td id="middle" style="min-width:416px">Good</td>'
        '<td class="stat"><button id="more">More</button></td></tr></table>'
        "<script>function pycmd(command) { window.clicked = command; }</script>"
        + reviewer._bottomHTML()
    )
    assert _wait_until(lambda: bool(loaded)) and loaded[-1], "bottom bar did not load"

    def visible_actions():
        return _run_javascript(
            page,
            """Array.from(document.querySelectorAll('#ankimon-actions button'))
                .filter(b => b.offsetWidth).map(b => { b.click(); return window.clicked; })""",
        )

    def visible_keys():
        return _run_javascript(
            page,
            """Array.from(document.querySelectorAll('#ankimon-actions button[data-key]'))
                .filter(b => b.offsetWidth).map(b => b.dataset.key)""",
        )

    live = ["ankimon_flee", "ankimon_items", "team_cycle"]
    assert visible_actions() == live
    assert visible_keys() == []
    # Resizing should move the same controls into their own row and back.
    for width, rows in ((584, 2), (1000, 1)):
        view.resize(width, 100)
        assert _wait_until(
            lambda: (
                _run_javascript(page, "document.querySelectorAll('tr').length") == rows
            )
        )
        assert _wait_until(
            lambda: _run_javascript(page, "window.clicked") == "ankimon_resize"
        )
        assert visible_actions() == live
        assert _run_javascript(
            page,
            "document.getElementById('more').getBoundingClientRect().right <= innerWidth",
        )
    for queued in (True, False):
        reviewer._linkHandler("ankimon_flee")
        assert _run_javascript(
            page,
            """(() => {
                const flee = document.getElementById('ankimon-flee');
                return [flee.getAttribute('aria-pressed'), flee.innerText.includes('✓')];
            })()""",
        ) == [str(queued).lower(), queued]
    for styled in (False, True):
        s.settings.set("gui.hud_styling", styled)
        enemy.hp = 0
        s.reviewer.refresh_hud()
        assert visible_actions() == ["defeat", "catch", "team_cycle"]
        enemy.hp = 1
        s.reviewer.refresh_hud()
        assert visible_actions() == live
    reviewer_ui.setup_reviewer_ui("6", "5", "legacy")
    assert visible_actions() == ["defeat", "catch", "team_cycle"]
    reviewer_ui.setup_reviewer_ui("6", "5", "disabled")
    assert visible_actions() == []
    assert (
        _run_javascript(page, "document.getElementById('middle').innerText") == "Good"
    )
    reviewer_ui.setup_reviewer_ui("6", "5", "on")
    assert visible_actions() == live
    for mode in ("hide_reviewer", "hide_both", "hide_items", "all"):
        s.settings.set("controls.shortcut_labels", mode)
        reviewer_ui.setup_reviewer_ui("6", "5", "on")
        assert visible_keys() == (
            [] if mode in ("hide_reviewer", "hide_both") else ["5", "6", "9"]
        )
        assert visible_actions() == live
    # A longer binding should remain visible without crowding the grading buttons.
    _run_javascript(
        page,
        """window.ankimonSetKeys({defeat: "Ctrl+K", catch: "Ctrl+J", team_cycle: "9"})""",
    )
    assert (
        _run_javascript(
            page,
            """document.querySelector('#ankimon-extra-row [data-binding="catch"]').dataset.key""",
        )
        == "Ctrl+J"
    )
    # Already narrow: changing labels can wrap the third button without
    # crossing the media-query breakpoint. Ask Anki to grow and shrink.
    view.resize(584, 100)
    assert _wait_until(lambda: _run_javascript(page, "innerWidth") == 584)
    height = "document.querySelector('#ankimon-extra-row').offsetHeight"
    normal = _run_javascript(page, height)
    assert normal > 0
    for show in (True, False):
        keys = (
            {
                key: "Ctrl+Alt+Shift+Meta+PageDown"
                for key in ("defeat", "catch", "team_cycle")
            }
            if show
            else {}
        )
        _run_javascript(
            page, f"window.clicked = ''; window.ankimonSetKeys({json.dumps(keys)})"
        )
        assert _wait_until(
            lambda: _run_javascript(page, "window.clicked") == "ankimon_resize"
        )
        current = _run_javascript(page, height)
        if show:
            assert current > normal
        else:
            assert current == normal
        assert visible_actions() == live
    assert not page.errors, page.errors


def main():
    session = start_real_session(
        webengine=True,
        require_webengine=True,
        settings_overrides={
            "gui.hud_styling": True,
            "gui.hud_hidden_on_startup": False,
            "gui.hud_xp_bar": True,
            "gui.hud_hp_bars": True,
            "gui.hud_hp_text": True,
            "gui.hud_pokemon_name": True,
        },
    )
    from aqt.theme import theme_manager
    from Ankimon.functions.pokemon_functions import find_experience_for_level

    view = QWebEngineView()
    page = CheckedPage(view)
    view.setPage(page)
    view.resize(900, 500)
    loaded = []
    view.loadFinished.connect(loaded.append)
    view.setHtml("<!doctype html><html><body></body></html>")
    view.show()
    assert _wait_until(lambda: bool(loaded)) and loaded[-1], "page did not load"

    # Retain a test-only handle to the CLOSED root without changing its mode or
    # adding inspection hooks to the shipped portal.
    _run_javascript(
        page,
        """
        const attach = Element.prototype.attachShadow;
        Element.prototype.attachShadow = function(options) {
            const root = attach.call(this, options);
            if (this.id === 'ankimon-hud-host') window.testHudRoot = root;
            return root;
        };
    """,
    )
    portal = (
        pathlib.Path(__file__).resolve().parents[2]
        / "src/Ankimon/web/ankimon_hud_portal.js"
    )
    _run_javascript(page, portal.read_text(encoding="utf-8"))
    assert _run_javascript(page, "Boolean(window.__ankimonHud && window.testHudRoot)")
    assert _run_javascript(page, "window.testHudRoot.mode") == "closed"

    calls = []
    session.aqt.mw.reviewer.web.eval = lambda script, *a, **kw: calls.append(script)

    _seed_valid_active_pokemon(session)

    main_pokemon = session.services.reviewer.main_pokemon
    experience = find_experience_for_level(
        main_pokemon.growth_rate,
        main_pokemon.level,
        session.services.settings.get("misc.remove_level_cap"),
    )
    assert experience > 0, experience

    # XP Values remains independently visible when Styling and the XP bar are off.
    session.services.settings.set("gui.hud_xp_values", True)

    # The report's missing bars/plain black text is also the intentional
    # Styling-off mode: empty divs lose their height and text uses normal flow.
    # Re-enable Styling before the first normal render below to verify recovery.
    session.services.settings.set("gui.hud_styling", False)
    session.services.reviewer.refresh_hud()
    for script in calls:
        _run_javascript(page, script)
    unstyled = _run_javascript(
        page,
        """
        (() => {
            const root = window.testHudRoot;
            const values = root.querySelector('#xp-values');
            return {
                css: window.__ankimonHudData.css,
                xpValues: values && values.textContent,
                xpColor: values && getComputedStyle(values).color,
                xpPosition: values && getComputedStyle(values).position,
                hpBar: Boolean(root.querySelector('#life-bar')),
                xpBar: Boolean(root.querySelector('#xp-bar')),
            };
        })()
        """,
    )
    assert unstyled == {
        "css": "",
        "xpValues": f"XP: {int(main_pokemon.xp or 0)}/{experience}",
        "xpColor": "rgb(0, 0, 0)",
        "xpPosition": "static",
        "hpBar": False,
        "xpBar": False,
    }, unstyled
    session.services.settings.set("gui.hud_xp_values", False)
    session.services.settings.set("gui.hud_styling", True)

    xp_values = (-1, 0, experience // 2, experience - 1, experience, experience * 2)
    cases = 0
    for width, mode, dark, location, xp_value in itertools.product(
        (320, 900, 1280), (0, 1, 2), (False, True), (1, 2), xp_values
    ):
        case = (width, mode, dark, location, xp_value)
        if view.width() != width:
            view.resize(width, 500)
            assert _wait_until(
                lambda: _run_javascript(page, "window.innerWidth") == width
            ), (case, "viewport did not resize")
        theme_manager.night_mode = dark
        session.services.settings.set("gui.show_mainpkmn_in_reviewer", mode)
        session.services.settings.set("gui.xp_bar_location", location)
        main_pokemon.xp = xp_value
        calls.clear()
        session.services.reviewer.invalidate_hud_cache()
        session.services.reviewer.refresh_hud()
        assert calls, (case, "reviewer emitted no JavaScript")
        for script in calls:
            _run_javascript(page, script)

        result = _run_javascript(
            page,
            """
            (() => {
                const root = window.testHudRoot;
                const style = id => getComputedStyle(root.querySelector('#' + id));
                const rect = id => {
                    const r = root.querySelector('#' + id).getBoundingClientRect();
                    return {left: r.left, right: r.right, top: r.top,
                        bottom: r.bottom, width: r.width, height: r.height,
                        centerY: (r.top + r.bottom) / 2};
                };
                const xp = style('xp_text');
                const hp = style('hp-display');
                const track = style('xp-bar');
                return {
                    xpColor: xp.color, xpFont: xp.fontFamily,
                    xpLabel: rect('xp_text'), xpTrack: rect('xp-bar'),
                    xpFill: rect('xp-bar-fill'),
                    xpInnerWidth: rect('xp-bar').width
                        - parseFloat(track.borderLeftWidth) - parseFloat(track.borderRightWidth),
                    xpOverflow: track.overflow,
                    viewportWidth: window.innerWidth, viewportHeight: window.innerHeight,
                    hpLabel: rect('hp-display'),
                    logInset: window.__ankimonHud.battleLogInset(220),
                    wideLogInset: window.__ankimonHud.battleLogInset(innerWidth),
                    hpColor: hp.color, hpBackground: hp.backgroundColor,
                    lifePosition: style('life-bar').position,
                    lifeHeight: parseFloat(style('life-bar').height),
                    xpHeight: parseFloat(style('xp-bar').height),
                    mainBar: Boolean(root.querySelector('#mylife-bar')),
                    outline: style('ankimon-hud').getPropertyValue('--ankimon-outline').trim(),
                    xpVisible: root.querySelector('#xp_text').getBoundingClientRect().height > 0,
                };
            })()
        """,
        )
        assert result["xpColor"] == "rgba(0, 191, 255, 0.85)", (case, result)
        assert result["xpFont"] == "Arial, sans-serif", (case, result)
        # Verify the rendered relationship rather than the old label inset:
        # its transform centers the label on the track at either screen edge.
        label, track, fill = (result[key] for key in ("xpLabel", "xpTrack", "xpFill"))
        assert abs(label["centerY"] - track["centerY"]) < 0.5, (case, result)
        assert 0 <= label["left"] < label["right"] < track["left"], (case, result)
        assert 0 <= label["top"] < label["bottom"] <= result["viewportHeight"], (
            case,
            result,
        )
        assert 0 <= track["left"] < track["right"] <= result["viewportWidth"], (
            case,
            result,
        )
        assert 0 <= track["top"] < track["bottom"] <= result["viewportHeight"], (
            case,
            result,
        )
        assert (track["centerY"] < result["viewportHeight"] / 2) == (location == 1), (
            case,
            result,
        )
        assert track["left"] <= fill["left"] <= fill["right"] <= track["right"], (
            case,
            result,
        )
        assert track["top"] <= fill["top"] < fill["bottom"] <= track["bottom"], (
            case,
            result,
        )
        expected_percent = min(100, max(0, int(xp_value / experience * 100)))
        expected_width = result["xpInnerWidth"] * expected_percent / 100
        assert abs(fill["width"] - expected_width) < 0.1, (case, result)
        assert result["xpOverflow"] == "visible", (case, result)
        assert result["hpColor"] == (
            "rgb(255, 255, 255)" if dark else "rgb(109, 109, 110)"
        ), (case, result)
        assert result["hpBackground"] == (
            "rgb(31, 31, 31)" if dark else "rgb(255, 255, 255)"
        ), (case, result)
        assert result["outline"] == ("#1F1F1F" if dark else "#FFFFFF"), (case, result)
        assert result["lifePosition"] == "fixed", (case, result)
        assert result["lifeHeight"] > 0, (case, result)
        assert result["xpHeight"] > 0, (case, result)
        assert result["mainBar"] == (mode > 0), (case, result)
        # A narrow log clears HP text in both battle layouts, even with XP
        # pinned to the top. Wider logs may also need to clear the sprites.
        log_bottom = result["viewportHeight"] - result["logInset"]
        assert 0 < log_bottom <= result["hpLabel"]["top"] + 0.5, (case, result)
        if width == 1280:
            assert abs(log_bottom - result["hpLabel"]["top"]) < 0.5, (case, result)
        assert result["logInset"] <= result["wideLogInset"] < 500, (case, result)
        assert result["xpVisible"], (case, result)
        # Appending a rule to the exact emitted CSS also detects an unclosed
        # final block that would otherwise silently swallow future additions.
        tail = _run_javascript(
            page,
            """
            window.__ankimonHud.update(window.__ankimonHudData.html,
                window.__ankimonHudData.css + '\\n#ankimon-hud { --probe-tail: reached; }');
            getComputedStyle(window.testHudRoot.querySelector('#ankimon-hud'))
                .getPropertyValue('--probe-tail').trim();
        """,
        )
        assert tail == "reached", (case, tail)
        assert not page.errors, (case, page.errors)
        cases += 1

    if len(sys.argv) > 1:
        assert view.grab().save(sys.argv[1]), "could not save screenshot"
    badge_cases = _check_status_badges(session, view)
    _run_javascript(page, "window.__ankimonHud.clear()")
    assert _run_javascript(page, "window.__ankimonHud.battleLogInset(220)") == 0
    _check_bottom_actions(session, view)
    print(
        f"PASS: Chromium {qWebEngineChromiumVersion()}, Styling-off reproduction "
        f"and recovery, {cases} HUD viewport/layout/theme/XP cases, "
        f"{badge_cases} status badge cases, live battle buttons"
    )
    view.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
