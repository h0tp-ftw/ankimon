"""Render the real reviewer HUD in Chromium (#864).

Run: python -m harness.checks.probe_real_hud_css [screenshot.png]
Requires harness/requirements-webengine.txt and Qt's offscreen platform or xvfb.
Checking computed styles and real boxes catches swallowed rules, overrides and
parts that cover each other, which source-level checks miss.
"""

from __future__ import annotations

import itertools
import json
import pathlib
import re
import sys
import uuid

# Configures Chromium and imports WebEngine before creating QApplication.
from harness.checks.probe_real_webengine import _run_javascript, _wait_until
from harness.real_env import start_real_session
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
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


# What every switch in Settings > HUD & reviewer > Elements shows. The text ones
# share a line, so they are found by what they say.
SWITCHES = {
    "gui.hud_player_sprite": ("#MyPokeImage",),
    "gui.hud_enemy_sprite": ("#PokeImage",),
    "gui.hud_xp_bar": ("#xp-bar",),
    "gui.hud_xp_values": ("#xp-values",),
    "gui.hud_hp_bars": ("#life-bar", "#mylife-bar"),
    "gui.hud_hp_text": ("#hp-display", "#myhp-display"),
    "gui.hud_pokemon_id": ("#name-display #", "#myname-display #"),
    "gui.hud_pokemon_gen": ("#name-display Gen", "#myname-display Gen"),
    "gui.hud_pokemon_gender": ("#name-display ♂", "#myname-display ♀"),
    "gui.hud_pokemon_lvl": ("#name-display Lv", "#myname-display Lv"),
    "gui.hud_pokemon_name": ("#name-display b", "#myname-display b"),
    "gui.hud_enemy_type": (".types",),
    "gui.hud_better_iv": (".better-iv",),
    "gui.hud_enemy_status_badge": ("#pokestatus",),
    "gui.hud_player_status_badge": ("#mypokestatus",),
    "gui.hud_owned_indicator": ("#owned-indicator-badge",),
    "gui.hud_enemy_shiny_indicator": ("#name-display shiny",),
    "gui.hud_player_shiny_indicator": ("#myname-display shiny",),
}

# Every part of the HUD, and what the lines hold, in CSS pixels.
MEASURE = """
(() => {
    const root = window.testHudRoot;
    const box = el => {
        const r = el.getBoundingClientRect();
        return {left: r.left, right: r.right, top: r.top, bottom: r.bottom,
                width: r.width, height: r.height};
    };
    const all = selector => [...root.querySelectorAll(selector)];
    const parts = all('.stats, .types, .better-iv, .status, .boost, .sprite, .xp').map(el => ({
        ...box(el), id: el.id, kind: el.classList[0],
        side: el.closest('.side') ? el.closest('.side').id : 'xp',
        text: el.textContent.trim(),
        inside: [...el.querySelectorAll('*')].filter(child => !child.closest('svg, b *') && getComputedStyle(child).display !== 'contents')
            .map(box),
    }));
    const style = selector => {
        const el = root.querySelector(selector);
        return el && getComputedStyle(el);
    };
    const places = [];
    for (let w = 160; w <= innerWidth; w += 80)
        for (const h of [40, 140])
            places.push([w, h, window.__ankimonHud.battleLogPlace(w, h)]);
    const one = id => { const el = root.getElementById(id); return el && box(el); };
    return {
        width: innerWidth, height: innerHeight, parts, places,
        boxes: Object.fromEntries(['life-bar', 'mylife-bar', 'hp-display', 'myhp-display',
            'xp_text', 'xp-bar', 'xp-values'].map(id => [id, one(id)])),
        xpFill: all('#xp-bar > div').map(box)[0],
        hpFill: all('#life-bar > div, #mylife-bar > div').map(box),
        colors: {
            label: style('#xp_text')?.color, value: style('#hp-display')?.color,
            xp: style('#xp-bar > div')?.backgroundColor,
            // No text has a box. What is behind it has the card's own color. The box of
            // a condition is drawn over that, see _check_conditions. IV+ has one, too.
            boxes: all('.stats, .info, .name-line, .name-line > *, .value, .types, .status, .boost, .xp, .label')
                .map(el => getComputedStyle(el).backgroundColor)
                .filter(color => color !== 'rgba(0, 0, 0, 0)'
                    && color !== root.querySelector('#ankimon-hud').style.getPropertyValue('--card'))
                .length,
        },
        words: Object.fromEntries(all('.name-line').map(el => [el.id, el.textContent])),
        // A click on the HUD belongs to the card.
        under: document.elementFromPoint(innerWidth / 2, innerHeight - 60)?.id || '',
    };
})()
"""


def _set_theme(dark):
    from aqt.theme import theme_manager

    theme_manager.night_mode = dark


def _rgb(color):
    return "rgb(%d, %d, %d)" % tuple(int(color[i : i + 2], 16) for i in (1, 3, 5))


def _sprite(url, attributes):
    """A picture that needs no media server, as wide as the widest GIF there is."""
    width, height = (247, 126) if "/front" in url else (368, 107)
    return (
        f'<img src="data:image/svg+xml,%3Csvg xmlns=%22http://www.w3.org/2000/svg%22'
        f' width=%22{width}%22 height=%22{height}%22/%3E" alt=""'
        f' width="{width}" height="{height}" {attributes}>'
    )


class Hud:
    """Drives the real reviewer against the page and measures what it drew."""

    def __init__(self, session, view, calls):
        self.settings = session.services.settings
        self.reviewer = session.services.reviewer
        self.main, self.enemy = self.reviewer.main_pokemon, self.reviewer.enemy_pokemon
        self.view, self.page, self.calls = view, view.page(), calls

    def resize(self, width):
        if self.view.width() != width:
            self.view.resize(width, 500)
            assert _wait_until(
                lambda: _run_javascript(self.page, "window.innerWidth") == width
            ), (width, "viewport did not resize")

    def draw(self, **settings):
        for key, value in settings.items():
            self.settings.set(f"gui.{key}", value)
        self.calls.clear()
        self.reviewer.invalidate_hud_cache()
        self.reviewer.refresh_hud()
        assert self.calls, (settings, "reviewer emitted no JavaScript")
        for script in self.calls:
            _run_javascript(self.page, script)
        result = _run_javascript(self.page, MEASURE)
        assert not self.page.errors, (settings, self.page.errors)
        return result


def _apart(one, other, slack=0.5):
    return (
        one["right"] <= other["left"] + slack
        or other["right"] <= one["left"] + slack
        or one["bottom"] <= other["top"] + slack
        or other["bottom"] <= one["top"] + slack
    )


def _check_layout(case, result):
    """Nothing overlaps, leaves the screen or sticks out of its side, and the
    battle log clears exactly what is under it."""
    parts = result["parts"]
    for part in parts:
        assert part["width"] > 0 and part["height"] > 0, (case, "empty part", part)
        assert -0.5 <= part["left"] and part["right"] <= result["width"] + 0.5, (
            case,
            "off screen",
            part,
        )
        assert -0.5 <= part["top"] and part["bottom"] <= result["height"] + 0.5, (
            case,
            "off screen",
            part,
        )
        if part["kind"] in ("stats", "xp"):
            assert part["text"] or part["inside"], (case, "empty line")
            for child in part["inside"]:
                assert (
                    part["left"] <= child["left"] + 0.5
                    and child["right"] <= part["right"] + 0.5
                    and part["top"] <= child["top"] + 0.5
                    and child["bottom"] <= part["bottom"] + 0.5
                ), (case, "sticks out of its side", part["text"], child)
    for one, other in itertools.combinations(parts, 2):
        assert _apart(one, other), (case, "overlap", one, other)

    def log(width, height, bottom):
        left = (result["width"] - width) / 2
        return {
            "left": left,
            "right": result["width"] - left,
            "top": bottom - height,
            "bottom": bottom,
        }

    for width, height, (inset, room) in result["places"]:
        # Qt cuts the log to the room there is, which is enough for a few lines.
        assert room >= min(height, 100), (case, width, height, room)
        bottom = result["height"] - inset
        # It covers nothing here, and there is no lower place where it would fit.
        for part in parts:
            assert _apart(log(width, min(height, room), bottom), part), (
                case,
                width,
                height,
                room,
                part,
            )
        for lower in range(round(bottom) + 3, result["height"] + 1, 3):
            there = log(width, height, lower)
            assert not all(_apart(there, part, 0) for part in parts), (
                case,
                width,
                height,
                "fits lower",
                bottom,
                lower,
            )


def _check_everything_on(hud):
    """Long names, a condition and seven boosts on both sides, at every size.

    Dark mode has the conditions in a box, light mode as text."""
    stages = dict(atk=2, spa=6, spe=1, accuracy=-1, evasion=-6)
    stages["def"], stages["spd"] = -2, 3
    hud.main.nickname = "Sir Reginald the Extraordinary <b>&"
    hud.enemy.nickname = "Crabominable"
    hud.enemy.type = ["Fighting", "Electric"]
    cases = 0
    for width, mode, dark, location, full in itertools.product(
        (420, 840, 1180), (0, 1, 2), (False, True), (1, 2), (False, True)
    ):
        case = (width, mode, dark, location, full)
        hud.resize(width)
        _set_theme(dark)
        for pokemon in (hud.main, hud.enemy):
            pokemon.battle_status = "tox" if full else "par"
            pokemon.stat_stages = dict(stages) if full else {"spa": 2}
        result = hud.draw(
            show_mainpkmn_in_reviewer=mode,
            xp_bar_location=location,
            hud_status_style="box" if dark else "minimal",
        )
        _check_layout(case, result)
        assert result["under"] != "ankimon-hud-host", (case, "the HUD takes clicks")

        side = {(p["side"], p["kind"]): p for p in result["parts"]}
        wild = side["enemy-details", "stats"]
        sprite = side["enemy-details", "sprite"]
        assert "Crabominable" in result["words"]["name-display"], (case, result)
        if mode == 2:
            mine, back = (side["main-details", kind] for kind in ("stats", "sprite"))
            assert wild["bottom"] < mine["bottom"], (case, "the wild one is higher")
            assert wild["right"] <= sprite["left"], (case, wild, sprite)
            assert back["right"] <= mine["left"], (case, back, mine)
        else:
            # A sprite stands on the outer end of its line.
            assert abs(sprite["bottom"] - wild["top"]) < 0.5, (case, wild, sprite)
            assert abs(sprite["right"] - wild["right"]) < 0.5, (case, wild, sprite)
        if mode == 1:
            mine = side["main-details", "stats"]
            assert abs(mine["bottom"] - wild["bottom"]) < 0.5, (case, mine, wild)
            assert max(mine["width"], wild["width"]) <= width / 2, (case, mine, wild)
        cases += 1
    return cases


def _check_switches(hud):
    """Each switch removes just its own part, and the rest closes up."""

    def shown():
        return _run_javascript(
            hud.page,
            """(selectors => selectors.filter(selector => {
                const [, element, text] = selector.match(/^(\\S+)(?: (.*))?$/);
                const el = window.testHudRoot.querySelector(element);
                if (!el) return false;
                if (!text) return el.getBoundingClientRect().width > 0;
                // A gold name, or a star when names are hidden
                const part = {b: 'b', shiny: '.foil, svg'}[text];
                return part ? Boolean(el.querySelector(part)) : el.textContent.includes(text);
            }))(%s)"""
            % json.dumps(everything),
        )

    everything = [part for parts in SWITCHES.values() for part in parts]
    names = [key.split(".", 1)[1] for key in SWITCHES]
    hud.main.battle_status = hud.enemy.battle_status = "par"
    hud.main.nickname = hud.enemy.nickname = ""
    hud.resize(840)
    for mode in (1, 2):
        hud.draw(show_mainpkmn_in_reviewer=mode, **dict.fromkeys(names, True))
        assert shown() == everything, (mode, set(everything) - set(shown()))
        for key, parts in SWITCHES.items():
            name = key.split(".", 1)[1]
            result = hud.draw(**{name: False})
            _check_layout((mode, key), result)
            assert shown() == [part for part in everything if part not in parts], (
                mode,
                key,
                shown(),
            )
            if key == "gui.hud_hp_bars":
                texts = [p["text"] for p in result["parts"] if p["kind"] == "stats"]
                assert any(re.search(r"HP \d+/\d+$", text) for text in texts), texts
            hud.draw(**{name: True})

        # A line with nothing in it isn't there.
        lines = {
            ".stats > .bar, .info .value": ["hud_hp_bars", "hud_hp_text"],
            ".name-line": [n for n in names if re.search("pokemon_|shiny|owned", n)],
            "#xp-strip": ["hud_xp_bar", "hud_xp_values"],
        }
        for line, group in lines.items():
            _check_layout((mode, line), hud.draw(**dict.fromkeys(group, False)))
            assert not _run_javascript(
                hud.page, f"window.testHudRoot.querySelectorAll('{line}').length"
            ), (mode, line)
            hud.draw(**dict.fromkeys(group, True))
        # The boosts go with the name line, so nothing at all is left here.
        assert hud.draw(**dict.fromkeys(names, False))["parts"] == []
        hud.draw(**dict.fromkeys(names, True))
    return len(SWITCHES)


def _check_conditions(hud):
    """A condition is in a box of its own color, or text that looks like the boosts.
    Both Pokémon have the same one, mirrored, and nothing else moves with the style.

    The types and IV+ are off here: they stand between the wild one's sprite and its
    condition."""
    from Ankimon.const import status_names
    from Ankimon.pixel_theme import colors

    look = """(() => {
        const root = window.testHudRoot;
        const all = selector => [...root.querySelectorAll(selector)];
        const box = el => { const r = el.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; };
        return {conditions: all('#mypokestatus, #pokestatus').map(el => {
                const style = getComputedStyle(el), layer = part => getComputedStyle(el, part);
                return {text: el.innerText, color: style.color, size: style.fontSize,
                    fill: layer('::after').content === 'none' ? '' : layer('::after').backgroundColor,
                    line: layer('::before').content === 'none' ? '' : layer('::before').backgroundColor,
                    corners: layer('::after').clipPath.startsWith('polygon'), place: box(el)};
            }),
            boost: all('.boost').map(el => [getComputedStyle(el).color, getComputedStyle(el).fontSize])[0],
            others: all('.stats, .sprite, .value, .name-line > *, .bar').map(box)};
    })()"""
    hud.resize(1180)
    palette = colors(True)
    ink = {False: _rgb(palette["type-ink"]), True: "rgb(255, 255, 255)"}
    hp = hud.enemy.hp, hud.main.hp
    hud.settings.set("gui.hud_enemy_type", False)
    hud.settings.set("gui.hud_better_iv", False)
    for dark, status in itertools.product((True, False), status_names):
        _set_theme(dark)
        for pokemon in (hud.main, hud.enemy):
            pokemon.battle_status, pokemon.stat_stages = status, {"spa": 2}
        # A Pokémon has only fainted at 0 HP, whatever its status says.
        hud.enemy.hp = 0 if status == "fainted" else hp[0]
        hud.settings.set("gui.show_mainpkmn_in_reviewer", 1)
        case, name = (dark, status), status_names[status]
        color = _rgb(palette[f"status-{status}"])
        places = []
        for style in ("box", "minimal"):
            _check_layout((*case, style), hud.draw(hud_status_style=style))
            found = _run_javascript(hud.page, look)
            conditions = found["conditions"]
            assert len(conditions) == (1 if status == "fainted" else 2), (case, found)
            for one in conditions:
                if style == "box":
                    assert one["text"] == name.upper(), (case, one)
                    assert one["fill"] == one["line"] == color, (case, color, one)
                    assert one["corners"], (case, one)
                    light = status in ("psn", "tox", "fainted")
                    assert one["color"] == ink[light], (case, one)
                else:
                    assert one["text"] == name and not one["fill"], (case, one)
                    assert [one["color"], one["size"]] == found["boost"], (case, one)
            if len(conditions) == 2:
                (left, top, right, bottom), wild = (c["place"] for c in conditions)
                assert abs(left - (1180 - wild[2])) < 0.5, (case, style, conditions)
                assert abs(right - (1180 - wild[0])) < 0.5, (case, style, conditions)
                assert abs(top - wild[1]) + abs(bottom - wild[3]) < 0.5, (case, style)
            places.append(found["others"])
        assert places[0] == places[1], (case, "the style moved something")
    hud.enemy.hp = hp[0]
    _set_theme(True)
    hud.draw(hud_status_style="box", hud_enemy_type=True, hud_better_iv=True)
    return len(status_names)


def _check_types_leave_room(hud):
    """In a narrow window, long names wrap and the sprite keeps its size."""
    language = hud.settings.get("misc.language")
    hud.enemy.battle_status, hud.enemy.stat_stages = "fighting", {}
    hud.resize(420)
    # Fighting/Psychic in English, Dark/Ghost in Spanish, Ice/Bug in Italian
    for number, types in (
        (9, ["Fighting", "Psychic"]),
        (7, ["Dark", "Ghost"]),
        (8, ["Ice", "Bug"]),
    ):
        hud.settings.set("misc.language", number)
        hud.enemy.type = types
        for mode in (0, 1, 2):
            sizes = []
            for on in (True, False):
                result = hud.draw(show_mainpkmn_in_reviewer=mode, hud_enemy_type=on)
                _check_layout((number, types, mode, on), result)
                sprite = next(p for p in result["parts"] if p["id"] == "PokeImage")
                sizes.append(sprite["width"])
            assert sizes == [96, 96], (types, mode, sizes)
    hud.settings.set("misc.language", language)
    hud.draw(hud_enemy_type=True)


def _check_types_of_now(hud):
    """Protean changes the type in the engine. The HUD has to show that one."""
    from Ankimon.battle_loop import _state
    from Ankimon.poke_engine_hooks import prepare_battle_state

    shown = "[...window.testHudRoot.querySelectorAll('.types span')].map(el => el.innerText)"
    before = _state.new_state
    hud.enemy.type = ["Water", "Dark"]
    _state.new_state = prepare_battle_state(hud.main, hud.enemy, None, 1)
    hud.draw()
    assert _run_javascript(hud.page, shown) == ["Water", "Dark"]
    _state.new_state.opponent.active.types = ["ice"]
    hud.draw()
    assert _run_javascript(hud.page, shown) == ["Ice"]
    assert hud.enemy.type == ["Water", "Dark"], "its own types go into the collection"
    _state.new_state = before


def _check_types(hud):
    """The wild Pokémon's types are beside its sprite, each in its own color. A condition
    and the boosts come and go beyond them, so the types stay where they are."""
    from Ankimon.pixel_theme import TYPES, colors
    from Ankimon.pyobj import reviewer_obj

    # As large as the PNGs. The widest GIFs shrink for a condition in any case.
    usual = reviewer_obj.sprite_html
    reviewer_obj.sprite_html = lambda url, attributes: re.sub(
        r'(width|height)=(%22|")\d+', r"\1=\g<2>96", usual(url, attributes)
    )
    look = """(() => {
        const line = window.testHudRoot.querySelector('.types').getBoundingClientRect();
        const names = [...window.testHudRoot.querySelectorAll('.types span')];
        return {place: [line.left, line.top, line.right, line.bottom],
            names: names.map(el => [el.innerText, getComputedStyle(el).color]),
            count: window.testHudRoot.querySelectorAll('.types').length};
    })()"""
    own, status = hud.enemy.type, hud.enemy.battle_status
    for width, mode in itertools.product((420, 840, 1180), (0, 1, 2)):
        hud.resize(width)
        case, places = (width, mode), []
        hud.enemy.type = ["Fighting", "Electric"]
        for status_now, stages in (("fighting", {}), ("brn", {}), ("brn", {"atk": -1})):
            hud.enemy.battle_status, hud.enemy.stat_stages = status_now, stages
            result = hud.draw(show_mainpkmn_in_reviewer=mode)
            _check_layout((*case, status_now), result)
            place = _run_javascript(hud.page, look)["place"]
            sprite = next(p for p in result["parts"] if p["id"] == "PokeImage")
            assert abs(sprite["left"] - place[2] - 10) < 0.5, (case, sprite, place)
            places.append(place)
        # The box of a condition is taller than text, which only shifts the line a little.
        for place in places[1:]:
            assert place[0::2] == places[0][0::2], (case, places)
            assert abs(place[1] - places[0][1]) <= 6, (case, places)
    _check_types_leave_room(hud)
    _check_types_of_now(hud)
    hud.resize(840)
    for dark in (True, False):
        _set_theme(dark)
        for name in TYPES:
            hud.enemy.type = [name.capitalize()]
            hud.draw(show_mainpkmn_in_reviewer=1)
            found = _run_javascript(hud.page, look)
            color = _rgb(colors(dark)[f"word-{name}"])
            assert found["names"] == [[name.capitalize(), color]], (dark, found)
            assert found["count"] == 1, (dark, name, "only the wild one has them")
    _set_theme(True)
    hud.enemy.type, hud.enemy.battle_status = own, status
    reviewer_obj.sprite_html = usual
    hud.draw()
    return len(TYPES)


def _check_iv_plus(hud):
    """IV+ is a small green box beside the sprite. The name, the HP, the bars and the types stay
    where they are, however long the name and however small the window (#1530)."""
    from Ankimon.pixel_theme import colors

    look = """(() => {
        const root = window.testHudRoot, word = root.querySelector('.better-iv');
        const box = el => { const r = el.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom].map(Math.round); };
        return {word: word && [word.innerText, getComputedStyle(word).color, getComputedStyle(word).backgroundColor],
            others: [...root.querySelectorAll('.stats, .sprite, .value, .name-line > *, .bar, .types')].map(box)};
    })()"""
    wild = hud.enemy
    before = wild.nickname, wild.type, wild.level, wild.battle_status, wild.stat_stages
    wild.battle_status, wild.stat_stages, wild.level = "fighting", {}, 100
    cases = 0
    for name, types, width, mode in itertools.product(
        ("Mew", "Galarian Stunfisk"),
        (["Water"], ["Fighting", "Electric"]),
        (400, 420, 480, 640, 840, 1180),  # Anki's window can't get narrower than 400.
        (0, 1, 2),
    ):
        hud.resize(width)
        wild.nickname, wild.type = name, types
        found = []
        for on in (False, True):
            result = hud.draw(show_mainpkmn_in_reviewer=mode, hud_better_iv=on)
            _check_layout((name, types, width, mode, on), result)
            found.append(_run_javascript(hud.page, look))
        assert found[0]["word"] is None, found
        assert found[0]["others"] == found[1]["others"], (name, types, width, mode)
        cases += 1
    for dark in (False, True):
        _set_theme(dark)
        hud.draw()
        word = _run_javascript(hud.page, look)["word"]
        ink = _rgb(colors(dark)["type-ink"]) if dark else "rgb(255, 255, 255)"
        assert word == ["IV+", ink, _rgb(colors(dark)["hp"])], (dark, word)
    wild.nickname, wild.type, wild.level, wild.battle_status, wild.stat_stages = before
    hud.draw()
    return cases


def _check_surroundings(hud):
    """Anki's language, its star and flag, and the note type leave the HUD alone."""
    hud.resize(840)
    usual = hud.draw(show_mainpkmn_in_reviewer=1, xp_bar_location=1)
    [strip] = [part for part in usual["parts"] if part["side"] == "xp"]
    # Anki draws the star and the flag in the top corners, and the card starts at 20.
    assert 38 <= strip["left"] and strip["right"] <= 840 - 38, strip
    assert strip["bottom"] < 20, strip
    _run_javascript(
        hud.page,
        """document.documentElement.dir = 'rtl';
        document.documentElement.style = '--fill: red; --bar: 30px'""",
    )
    assert hud.draw() == usual, "the page changed the HUD"
    _run_javascript(
        hud.page,
        """document.documentElement.removeAttribute('dir');
        document.documentElement.removeAttribute('style')""",
    )
    # Plain text follows the card, so the log fits at the bottom, not over the question.
    result = hud.draw(hud_styling=False, xp_bar_location=2)
    assert all(inset == 0 for *_, (inset, _) in result["places"]), result["places"]
    hud.draw(hud_styling=True)


def _check_hide_key(hud):
    """8 hides and shows the HUD, except while the player types an answer (#1332)."""
    hud.draw(hud_styling=True)
    _run_javascript(
        hud.page,
        """document.body.insertAdjacentHTML('beforeend', `<div id="fields">
            <input id="typeans"><textarea></textarea><select><option>8</select>
            <div contenteditable>text</div><div id="host"></div>
            <input type="checkbox"><input type="button" value="Hint">
            <button>Show</button></div>`);
        document.getElementById('host').attachShadow({mode: 'open'}).innerHTML =
            '<input>';""",
    )
    hud.view.focusProxy().setFocus()

    def toggles(target):
        """Press 8 with the focus on ``target``. Returns whether the HUD changed."""
        shown = "Boolean(document.getElementById('ankimon-hud-host'))"
        before = _run_javascript(hud.page, shown)
        _run_javascript(
            hud.page,
            f"""document.activeElement.blur(); {target}?.focus(); window.pressed = 0;
            document.addEventListener('keyup', () => window.pressed++, {{once: true}});""",
        )
        QTest.keyClick(hud.view.focusProxy(), Qt.Key.Key_8)
        assert _wait_until(lambda: _run_javascript(hud.page, "window.pressed") == 1)
        return _run_javascript(hud.page, shown) != before

    field = "document.querySelector('#fields {}')".format
    for target in (
        field("#typeans"),
        field("textarea"),
        field("select"),
        field("[contenteditable]"),
        field("#host") + ".shadowRoot.firstChild",
    ):
        assert not toggles(target), (target, "typing an 8 changed the HUD")
    assert _run_javascript(hud.page, field("#typeans") + ".value") == "8"
    buttons = ("[type=checkbox]", "[type=button]", "button")
    for target in ("null", *map(field, buttons)):
        assert toggles(target) and toggles(target), (target, "8 did nothing")
    _run_javascript(hud.page, "document.getElementById('fields').remove()")


def _check_hp_changes(hud):
    """What a Pokémon lost or gained stands beside its HP and moves nothing."""
    look = """(() => {
        const root = window.testHudRoot;
        const box = el => { const r = el.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; };
        const all = (selector) => [...root.querySelectorAll(selector)];
        return {parts: all('.stats, .sprite, .value, .name-line > *, .bar').map(box),
                changes: all('.change').map(el => [el.parentNode.id, el.textContent, box(el), box(el.parentNode)])};
    })()"""
    set_changes = "window.__ankimonHud.hpChanges(['-130', '+112'], ['-9'])"
    for layout in (0, 1, 2):
        for width in (1180, 840, 420):
            case = (layout, width)
            hud.resize(width)
            hud.draw(show_mainpkmn_in_reviewer=layout)
            before = _run_javascript(hud.page, look)
            assert not before["changes"], case
            sides = _run_javascript(hud.page, set_changes)
            after = _run_javascript(hud.page, look)
            assert after["parts"] == before["parts"], case
            assert [side[0] for side in sides] == [layout > 0, True], (case, sides)
            shown = {name: (text, box, hp) for name, text, box, hp in after["changes"]}
            for name, i, text in (
                ("myhp-display", 0, "-130+112"),
                ("hp-display", 1, "-9"),
            ):
                assert (name in shown) == sides[i][1], (case, sides, shown)
                if name not in shown:
                    continue
                words, box, hp = shown[name]
                # The battle messages are centered on the number without the change.
                assert abs(sides[i][2] - (hp[0] + hp[2]) / 2) < 0.1, (case, sides, hp)
                assert words == text and box[0] >= 0 and box[2] <= width, (case, shown)
                # On the outer side of the number.
                assert box[2] < hp[0] if i == 0 else box[0] > hp[2], (case, shown)
            # The battle view gives its big sprites the space.
            assert sides[1][1] or layout == 2, (case, "room for a small change")
            # They stay when the HUD is drawn again, and go when they are over.
            _run_javascript(
                hud.page,
                "window.__ankimonHud.update(window.__ankimonHudData.html, window.__ankimonHudData.css)",
            )
            again = _run_javascript(hud.page, look)["changes"]
            assert again == after["changes"], case
            _run_javascript(hud.page, "window.__ankimonHud.hpChanges([], [])")
            assert _run_javascript(hud.page, look) == before, case
    hud.draw(show_mainpkmn_in_reviewer=1, hud_hp_text=False)
    sides = _run_javascript(hud.page, set_changes)
    assert [side[:2] for side in sides] == [[True, False], [True, False]], sides
    _run_javascript(hud.page, "window.__ankimonHud.hpChanges([], [])")
    hud.draw(hud_hp_text=True)


def _check_card_colors(hud):
    """The text can be read on any card, also if its color is not Anki's."""
    look = """(() => {
        const root = window.testHudRoot.querySelector('#ankimon-hud');
        return [root.classList.contains('night_mode'), root.style.getPropertyValue('--card')];
    })()"""
    body = "document.body.style.background = %r; window.__ankimonHud.hpChanges([], [])"
    before = _run_javascript(hud.page, "document.body.style.background")
    hud.draw(show_mainpkmn_in_reviewer=1)
    themed = _run_javascript(hud.page, look)
    assert themed[1].startswith("rgba(44" if themed[0] else "rgba(255"), themed
    for color, dark in (
        ("rgb(255, 255, 255)", False),
        ("rgb(20, 20, 20)", True),
        ("rgb(230, 230, 0)", False),
        ("rgb(60, 60, 160)", True),
    ):
        _run_javascript(hud.page, body % color)
        assert _run_javascript(hud.page, look) == [dark, color], color
        hud.draw()  # The next battle repaint keeps it.
        assert _run_javascript(hud.page, look) == [dark, color], color
    # A gradient or a picture has no color, so the theme decides, not the last card.
    for card in ("linear-gradient(red, blue)", "transparent"):
        _run_javascript(hud.page, body % "rgb(20, 20, 20)")
        _run_javascript(hud.page, body % card)
        assert _run_javascript(hud.page, look) == themed, card
    # Another card's class changes the color without a repaint.
    _run_javascript(
        hud.page,
        """document.head.insertAdjacentHTML('beforeend',
            '<style>body.dark-type { background: rgb(1, 2, 3) !important }</style>');
        document.body.classList.add('dark-type');""",
    )
    assert _wait_until(
        lambda: _run_javascript(hud.page, look) == [True, "rgb(1, 2, 3)"]
    )
    _run_javascript(hud.page, "document.body.classList.remove('dark-type')")
    _run_javascript(hud.page, body % before)


def _check_shiny_names(hud):
    """A shiny Pokémon's name is in gold foil on the card's own color, and a star only
    stands in for a name that is hidden. That of a gift is purple."""
    from Ankimon.pixel_theme import colors

    look = """(() => {
        const root = window.testHudRoot;
        return ['#myname-display', '#name-display'].map(id => {
            const line = root.querySelector(id), foil = line.querySelector('.foil');
            const style = foil && getComputedStyle(foil), word = line.querySelector('.sr-only');
            return {stars: line.querySelectorAll('svg').length, foil: foil && {
                clip: style.webkitBackgroundClip, color: style.color,
                gold: style.getPropertyValue('--shiny').trim(),
                behind: getComputedStyle(foil.parentNode).backgroundColor,
                word: [word.textContent, word.offsetWidth],
                time: foil.getAnimations().map(glint => glint.startTime)}};
        });
    })()"""
    body = "document.body.style.background = %r; window.__ankimonHud.hpChanges([], [])"
    before = _run_javascript(hud.page, "document.body.style.background")
    hud.resize(840)
    for card, dark in (("rgb(255, 255, 255)", False), ("rgb(20, 20, 20)", True)):
        _run_javascript(hud.page, body % card)
        hud.draw(show_mainpkmn_in_reviewer=1)
        for side in _run_javascript(hud.page, look):
            foil = side["foil"]
            assert side["stars"] == 0 and foil, (card, side)
            # Drawing the HUD again doesn't start the glint over.
            assert foil.pop("time") in ([], [0]), (card, side)
            assert foil == {
                "clip": "text",
                "color": "rgba(0, 0, 0, 0)",
                "gold": colors(dark)["shiny"],
                "behind": card,
                "word": ["Shiny ", 1],
            }, (card, foil)
    _run_javascript(hud.page, body % before)
    for off, expected in (
        ({"hud_player_shiny_indicator": False}, [(0, False), (0, True)]),
        ({"hud_enemy_shiny_indicator": False}, [(0, True), (0, False)]),
        ({"hud_pokemon_name": False}, [(1, False), (1, False)]),
    ):
        hud.draw(**off)
        sides = _run_javascript(hud.page, look)
        found = [(side["stars"], bool(side["foil"])) for side in sides]
        assert found == expected, (off, found)
        hud.draw(**dict.fromkeys(off, True))

    # That of a gift from a maintainer is purple. Its glow comes and goes, which the
    # page's script must not turn off. In a shiny one, half of the name is gold.
    look = """(() => {
        const foil = window.testHudRoot.querySelector('#myname-display .foil');
        const style = getComputedStyle(foil), moves = foil.getAnimations();
        const start = moves.map(move => move.startTime);
        for (const move of moves) { move.pause(); move.currentTime = 2400; }
        return [foil.previousSibling.textContent, style.getPropertyValue('--shiny').trim(),
            style.backgroundImage.includes(GOLD), start, style.filter.includes('drop-shadow'), style.filter.includes('brightness(1.25)')];
    })()"""
    palette, still = colors(False), hud.main.shiny
    _run_javascript(hud.page, body % "rgb(255, 255, 255)")
    red, green, blue = bytes.fromhex(palette["gift-gold"][1:])
    look = look.replace("GOLD", f"'rgb({red}, {green}, {blue})'")
    for shiny, words in ((False, "Gift "), (True, "Shiny Gift ")):
        hud.main.shiny, hud.main.gift_id = shiny, "probe"
        hud.draw()
        found = _run_javascript(hud.page, look)
        # Brighter, the gold would be white.
        assert found == [words, palette["gift"], shiny, [0, 0], True, not shiny], found
    hud.main.shiny, hud.main.gift_id = still, None
    _run_javascript(hud.page, body % before)
    hud.draw()


def _check_bar_heights(hud):
    """The four sizes are the height of the whole bar. 1 HP still shows."""
    hud.resize(840)
    hud.enemy.max_hp = 700
    for thickness, hp in itertools.product((2, 3, 4, 5), (0, 1, 700)):
        hud.enemy.hp = hp
        result = hud.draw(
            show_mainpkmn_in_reviewer=1, review_hp_bar_thickness=thickness
        )
        case = (thickness, hp)
        _check_layout(case, result)
        for name in ("life-bar", "mylife-bar"):
            assert abs(result["boxes"][name]["height"] - thickness * 4) < 0.1, case
        wild = result["hpFill"][1]["width"]
        inner = result["boxes"]["life-bar"]["width"]
        assert abs(wild - {0: 0, 1: 5, 700: inner}[hp]) < 0.1, (case, wild)
    hud.draw(review_hp_bar_thickness=2)


def _check_other_addons(page, view, visible_actions, live):
    """Other add-ons change the bar too. None of its buttons may leave the window."""
    outside = """[...document.querySelectorAll('button')]
        .map(b => b.getBoundingClientRect())
        .filter(r => r.width && (r.left < -1 || r.right > innerWidth + 1)).length"""
    rows = "document.querySelectorAll('tr').length"
    grades = (
        "document.getElementById('middle').innerHTML = "
        "'<div style=\"white-space:nowrap\">' + '<button style=\"%s\">Good</button>'"
        ".repeat(%d) + '</div>'"
    )

    def settled(width, count):
        view.resize(width, 100)
        assert _wait_until(
            lambda: (
                _run_javascript(page, "innerWidth") == width
                and _run_javascript(page, outside) == 0
                and _run_javascript(page, rows) == count
            )
        ), (width, count, _run_javascript(page, f"[{outside}, {rows}]"))
        assert visible_actions() == live

    settled(1000, 1)
    # A theme that places and shows every span of a centered cell
    _run_javascript(
        page,
        """document.head.insertAdjacentHTML('beforeend', '<style id="theme">'
            + 'td[align=center] > span { display: block; position: absolute }</style>')""",
    )
    assert visible_actions() == live
    _run_javascript(page, "document.getElementById('theme').remove()")
    # Without Edit and More there is more room.
    _run_javascript(
        page, "document.querySelectorAll('.stat button').forEach(b => b.hidden = true)"
    )
    settled(760, 1)
    _run_javascript(
        page, "document.querySelectorAll('.stat button').forEach(b => b.hidden = false)"
    )
    settled(761, 2)
    settled(1000, 1)
    # Wider answer buttons, or five of them. They come with the answer, without a
    # resize. Then the buttons stay on their own line up to that width.
    for width, (style, count) in (
        (1000, ("width:150px", 4)),
        (1100, ("width:180px", 5)),
    ):
        settled(width, 1)
        _run_javascript(page, grades % (style, count))
        settled(width, 2)
        _run_javascript(page, "document.getElementById('middle').innerText = 'Show'")
        settled(width, 2)
    # A button that only the question has (Speed Focus Mode): the line stays the same.
    settled(1200, 1)
    more_time = """(() => {
        const cell = document.querySelector('.stat'), wide = document.createElement('button');
        wide.id = 'more-time'; wide.style.width = '260px'; wide.textContent = 'More time!';
        cell.append(wide);
    })()"""
    _run_javascript(page, more_time)
    settled(1130, 2)
    for shown in (False, True, False, True):
        _run_javascript(
            page,
            "document.getElementById('more-time').hidden = %s;"
            "document.getElementById('middle').textContent = '%s'"
            % (str(not shown).lower(), "Show Answer" if shown else "Good"),
        )
        QTest.qWait(60)
        assert _run_javascript(page, rows) == 2, shown
    _run_javascript(page, "document.getElementById('more-time').remove()")
    # Buttons that stretch over the free space are not too wide.
    settled(1400, 1)
    _run_javascript(page, grades % ("width:20%", 4))
    settled(1401, 1)


# What Onigiri 2.0.6 does to the bar: one row of 64px, and every cell centered.
_ONIGIRI_HEIGHT = """<style>
    :root { --onigiri-reviewer-bottom-bar-height: 64px }
    html, body { height: var(--onigiri-reviewer-bottom-bar-height) !important;
        max-height: var(--onigiri-reviewer-bottom-bar-height) !important;
        margin: 0 !important; overflow: hidden !important }
    #outer { min-height: 64px !important; max-height: 64px !important;
        height: 64px !important; overflow: hidden !important }
</style>"""
_ONIGIRI_ROW = """<style>
    #outer > table { width: 100% !important; height: 100% !important }
    #outer > table tr { display: flex !important; width: 100% !important;
        height: 100% !important; min-height: 100% !important;
        align-items: center !important; justify-content: space-between !important }
    #innertable > tbody > tr { padding: 6px 0 18px }
    #outer > table td { display: flex !important; align-items: center !important;
        height: 100% !important }
    #outer > table td:first-child { flex: 1 !important;
        justify-content: flex-start !important; padding-left: 10px !important }
    #outer > table td:last-child { flex: 1 !important;
        justify-content: flex-end !important; padding-right: 10px !important }
    #outer button { height: 40px; box-sizing: border-box; min-width: 80px !important }
</style>"""


def _check_onigiri(page, view, reviewer):
    """Onigiri holds the bar at one row, so the second one was cut off. It also put
    Show Answer 5px below the other buttons."""
    from types import SimpleNamespace

    calls = []
    # Its own height comes after ours while the page loads, and again later.
    bar = SimpleNamespace(
        hidden=False,
        maximumHeight=lambda: view.height(),
        setFixedHeight=lambda height: (
            calls.append(height),
            view.resize(view.width(), height),
        ),
        adjustHeightToFit=lambda: calls.append("fit"),
    )
    reviewer.bottom = SimpleNamespace(web=bar)
    buttons = """[...document.querySelectorAll('button')]
        .map(b => [b.innerText.trim(), b.getBoundingClientRect()])
        .filter(([, r]) => r.width)
        .map(([name, r]) => [name, Math.round(r.top + r.height / 2),
            r.top >= 0 && r.bottom <= innerHeight && r.right <= innerWidth])"""

    def load(style, width):
        loaded = []
        view.loadFinished.connect(loaded.append)
        view.resize(width, 64)
        view.setHtml(
            style + '<center id="outer"><table id="innertable" cellspacing="0" '
            'cellpadding="0"><tr><td class="stat"><button>Edit</button></td>'
            '<td id="middle"></td>'
            '<td class="stat"><button>More</button></td></tr></table></center>'
            "<script>window.asked = [];"
            "function pycmd(command) { asked.push(command); }</script>"
            + reviewer._bottomHTML()
        )
        assert _wait_until(lambda: bool(loaded)) and loaded[-1]
        # Anki adds Show Answer once the page is there. Any earlier, both pairs of buttons
        # are still in the row with it, and ours can move down for good.
        _run_javascript(
            page,
            """document.getElementById('middle').innerHTML = '<table cellpadding="0"><tr>'
                + '<td class="stat2" style="padding-top: 10px">'
                + '<button style="width: 360px">Show Answer</button></td></tr></table>'""",
        )

    def settle(height):
        """Answer the page's requests, as Anki does, until the bar keeps this height."""
        calls.clear()

        def answered():
            for command in _run_javascript(page, "asked.splice(0)"):
                assert reviewer._linkHandler(command)
            return _run_javascript(page, "innerHeight") == height

        def kept():
            # A view that is not on screen reports its old height for a moment.
            return answered() and (QTest.qWait(150) or answered())

        assert _wait_until(kept), (height, calls, _run_javascript(page, buttons))
        assert len(calls) < 10, ("the bar must not go back and forth", calls)
        return _run_javascript(page, buttons)

    ours = {"Flee", "Items", "Cycle Team"}
    try:
        load(_ONIGIRI_HEIGHT + _ONIGIRI_ROW, 1000)
        shown = settle(64)
        assert {center for _, center, _ in shown} == {32}, shown
        assert all(inside for *_, inside in shown) and len(shown) == 6, shown
        for width in (800, 700):
            view.resize(width, view.height())
            shown = settle(112)
            assert all(inside for *_, inside in shown) and len(shown) == 6, shown
            assert {c for name, c, _ in shown if name not in ours} == {32}, shown
            assert {c for name, c, _ in shown if name in ours} == {84}, shown
        # Anki shrinks a hidden bar to 1px and measures the page to show it again.
        view.resize(700, 1)
        assert _wait_until(lambda: _run_javascript(page, "innerHeight") == 1)
        assert _run_javascript(page, "document.documentElement.offsetHeight") == 112
        # Onigiri sets its height again, and a new page starts narrow.
        view.resize(700, 64)
        settle(112)
        load(_ONIGIRI_HEIGHT + _ONIGIRI_ROW, 700)
        shown = settle(112)
        assert all(inside for *_, inside in shown), shown
        view.resize(1000, view.height())
        settle(64)
        # Without its button style, the cells are Anki's. Only the height is held.
        load(_ONIGIRI_HEIGHT, 700)
        assert _wait_until(
            lambda: any(c.startswith("ankimon_resize:") for c in _asked(page))
        )
        assert not _run_javascript(
            page, "document.documentElement.classList.contains('ankimon-onigiri-row')"
        )
        # A bar that Anki or Onigiri hides stays hidden.
        calls.clear()
        bar.hidden = True
        assert reviewer._linkHandler("ankimon_resize:112")
        bar.hidden, bar.maximumHeight = False, lambda: 0
        assert reviewer._linkHandler("ankimon_resize:112") and calls == []
        bar.maximumHeight = lambda: 64
        assert reviewer._linkHandler("ankimon_resize") and calls == ["fit"]
    finally:
        del reviewer.bottom


def _asked(page):
    return _run_javascript(page, "asked")


def _check_bottom_actions(session, view):
    """Anki keeps one bottom document while the HUD and encounter change."""
    from types import SimpleNamespace
    from aqt.reviewer import Reviewer
    from Ankimon import reviewer_ui
    from Ankimon.pyobj.battle_items import _BUTTON

    mw = session.aqt.mw
    page = view.page()
    mw.state = "review"
    mw.bottomWeb = SimpleNamespace(eval=page.runJavaScript)
    s = session.services
    # FakeMW has no card to show the messages about Flee on.
    s.settings.set("gui.reviewer_text_message_box", False)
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
    # The Items menu finds its button here, to open above it.
    spot = _run_javascript(page, _BUTTON)
    assert spot and spot == _run_javascript(
        page,
        """(() => {
            const button = document.querySelector('#ankimon-actions [onclick*="ankimon_items"]');
            const box = button.getBoundingClientRect();
            return [box.left + box.width / 2, box.top];
        })()""",
    ), spot
    # They share Anki's line as long as everything fits, and More is never cut off.
    for width, rows in ((584, 2), (860, 1), (584, 2), (1000, 1)):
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
    # Catch shows its own key at 0 HP, and Defeat the one it shares with Flee.
    s.settings.set("controls.catch_only_key", "7")
    reviewer_ui.setup_reviewer_ui("6", "5", "on")
    assert visible_keys() == ["5", "6", "9"]
    enemy.hp = 0
    s.reviewer.refresh_hud()
    assert visible_keys() == ["5", "7", "9"]
    enemy.hp = 1
    s.reviewer.refresh_hud()
    # Without a key, a button has neither a label nor an empty hint.
    reviewer_ui.setup_reviewer_ui("", "5", "on")
    assert visible_keys() == ["5", "9"]
    items = "document.querySelector('#ankimon-actions [data-binding=\"items\"]').title"
    assert _run_javascript(page, items) == "Battle items"
    s.settings.set("controls.catch_only_key", "")
    reviewer_ui.setup_reviewer_ui("6", "5", "on")
    assert visible_keys() == ["5", "6", "9"]
    # A longer binding should remain visible without crowding the grading buttons.
    _run_javascript(
        page,
        """window.ankimonSetKeys({flee: "Ctrl+K", items: "Ctrl+J", team_cycle: "9"})""",
    )
    assert visible_keys() == ["Ctrl+K", "Ctrl+J", "9"]
    for width in (1000, 860):
        view.resize(width, 100)
        # An older engine has the new width before the page hears of the resize.
        assert _wait_until(
            lambda: _run_javascript(
                page,
                f"innerWidth === {width} && "
                "document.getElementById('more').getBoundingClientRect().right <= innerWidth",
            )
        ), width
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
                for key in ("flee", "items", "team_cycle")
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
    _check_other_addons(page, view, visible_actions, live)
    _check_onigiri(page, view, reviewer)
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
            "gui.hud_enemy_type": True,
            "gui.hud_better_iv": True,
        },
    )
    from Ankimon.functions.pokemon_functions import find_experience_for_level
    from Ankimon.pixel_theme import colors
    from Ankimon.pyobj import reviewer_obj

    reviewer_obj.sprite_html = _sprite
    reviewer_obj.is_stronger = lambda wild: True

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

    hud = Hud(session, view, calls)
    hud.main.gender, hud.enemy.gender = "F", "M"
    hud.main.shiny = hud.enemy.shiny = True
    hud.enemy.battle_status = "par"
    session.services.db.mark_as_caught(hud.enemy.id)

    # XP Values remains independently visible when Styling and the XP bar are off.
    # Plain text has no bars and uses normal flow. It is black on Anki's light
    # card, and one rule lightens all of it on the dark one.
    bright = _rgb(colors(True)["text-bright"])
    for dark, color in ((False, "rgb(0, 0, 0)"), (True, bright)):
        _set_theme(dark)
        hud.draw(hud_styling=False, hud_xp_values=True)
        unstyled = _run_javascript(
            page,
            """
            (() => {
                const root = window.testHudRoot;
                const color = id => getComputedStyle(root.getElementById(id)).color;
                const values = root.querySelector('#xp-values');
                return {
                    css: Boolean(window.__ankimonHudData.css),
                    xpValues: values.textContent,
                    colors: ['xp-values', 'name-display', 'pokestatus'].map(id =>
                        root.getElementById(id) && color(id)),
                    xpPosition: getComputedStyle(values).position,
                    bars: root.querySelectorAll('#life-bar, #xp-bar').length,
                };
            })()
            """,
        )
        assert unstyled == {
            "css": dark,
            "xpValues": f"XP: {int(main_pokemon.xp or 0)}/{experience}",
            # The condition is on the name line unless the wild one fainted.
            "colors": [color, color, None],
            "xpPosition": "static",
            "bars": 0,
        }, unstyled
    hud.enemy.hp = 0
    hud.draw()
    assert (
        _run_javascript(
            page,
            "getComputedStyle(window.testHudRoot.querySelector('#pokestatus')).color",
        )
        == bright
    ), "the status keeps its inline black on the dark card"
    hud.enemy.hp = hud.enemy.max_hp
    # Re-enabling Styling recovers the bars.
    hud.draw(hud_styling=True)

    xp_values = (-1, 0, experience // 2, experience - 1, experience, experience * 2)
    cases = 0
    for width, mode, dark, location, xp_value in itertools.product(
        (320, 420, 840, 1180), (0, 1, 2), (False, True), (1, 2), xp_values
    ):
        case = (width, mode, dark, location, xp_value)
        hud.resize(width)
        _set_theme(dark)
        main_pokemon.xp = xp_value
        result = hud.draw(
            show_mainpkmn_in_reviewer=mode,
            xp_bar_location=location,
            hud_xp_values=bool(cases % 2),
        )
        _check_layout(case, result)
        boxes, palette = result["boxes"], colors(dark)
        assert result["colors"] == {
            "label": _rgb(palette["value"]),
            "value": _rgb(palette["text-bright"]),
            "xp": _rgb(colors(True)["accent-blue"]),
            "boxes": 0,
        }, (case, result["colors"])
        assert bool(boxes["mylife-bar"]) == (mode > 0), (case, boxes)

        # Label, track and number stand beside each other at the chosen edge.
        label, track, fill = boxes["xp_text"], boxes["xp-bar"], result["xpFill"]
        middle = (track["top"] + track["bottom"]) / 2
        assert abs((label["top"] + label["bottom"]) / 2 - middle) < 1, (case, boxes)
        assert label["right"] < track["left"], (case, boxes)
        if boxes["xp-values"]:
            assert track["right"] < boxes["xp-values"]["left"], (case, boxes)
        assert (middle < result["height"] / 2) == (location == 1), (case, boxes)
        assert track["left"] <= fill["left"] <= fill["right"] <= track["right"], (
            case,
            boxes,
        )
        assert (track["top"], track["bottom"]) == (fill["top"], fill["bottom"]), (
            case,
            boxes,
        )
        percent = min(100, max(0, int(xp_value * 100 / experience)))
        assert abs(fill["width"] - track["width"] * percent / 100) < 0.1, (case, boxes)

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
    main_pokemon.xp = experience // 2
    hud.settings.set("gui.hud_xp_values", True)

    full_cases = _check_everything_on(hud)
    if len(sys.argv) > 1:
        assert view.grab().save(sys.argv[1]), "could not save screenshot"
    switches = _check_switches(hud)
    conditions = _check_conditions(hud)
    types = _check_types(hud)
    iv_plus = _check_iv_plus(hud)
    _check_surroundings(hud)
    _check_bar_heights(hud)
    _check_hp_changes(hud)
    _check_hide_key(hud)
    _check_card_colors(hud)
    _check_shiny_names(hud)
    _run_javascript(page, "window.__ankimonHud.clear()")
    assert _run_javascript(page, "window.__ankimonHud.battleLogPlace(220, 90)") == [
        0,
        500,
    ]
    _check_bottom_actions(session, view)
    print(
        f"PASS: Chromium {qWebEngineChromiumVersion()}, Styling off in both themes "
        f"and recovery, {cases} HUD viewport/layout/theme/XP cases, {full_cases} with "
        f"long names and every element, {switches} switches, {conditions} conditions in two "
        f"styles, {types} types, IV+ in {iv_plus} cases, 4 bar heights, live "
        "battle buttons"
    )
    view.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
