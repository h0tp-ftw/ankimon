"""Tier-2 WebEngine probe: exercise the real Chromium-backed Settings shell.

This probe is intentionally stricter than the normal Tier-2 boot/play checks:
PyQt6-WebEngine must be importable and the harness must construct genuine
QWebEngineView instances. It then loads the real Settings HTML/JavaScript,
changes Trainer Name through the DOM, clicks Save, and verifies that the live
SQLite-backed Settings service received the change.

Run with a display wrapper on Linux:
    xvfb-run -a python3 -m harness.checks.probe_real_webengine
"""

from __future__ import annotations

import json
import os
import pathlib
import sys
import time
from unittest.mock import patch

# WebEngine must be configured and imported before QApplication is constructed.
os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")
os.environ.setdefault(
    "QTWEBENGINE_CHROMIUM_FLAGS",
    "--no-sandbox --disable-gpu --disable-dev-shm-usage",
)

from PyQt6.QtCore import QEvent, QEventLoop, QPointF, Qt, QTimer
from PyQt6.QtGui import QMouseEvent
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import QApplication

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from harness.real_env import start_real_session


def _wait_until(predicate, timeout_seconds=15.0):
    """Run the event loop until something is true.

    ``processEvents`` in between sleeps isn't enough for the browser of Qt 6.5 (Anki
    2.1.66): pages that load in half a second don't get done in 15.
    """
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        if predicate():
            return True
        loop = QEventLoop()
        QTimer.singleShot(20, loop.quit)
        loop.exec()
    return bool(predicate())


def _run_javascript(page, script, timeout_ms=10_000):
    result = {}
    loop = QEventLoop()
    timer = QTimer()
    timer.setSingleShot(True)

    def finish(value):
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


def _edit_and_save(page, key, value):
    """Edit one rendered Settings input and click the real Save button."""
    return _run_javascript(
        page,
        f"""
        (() => {{
            const row = document.querySelector(
                '.setting-row[data-key=' + {json.dumps(json.dumps(key))} + ']'
            );
            const input = row && row.querySelector('input');
            const save = document.getElementById('save-btn');
            if (!input || !save) return {{ok: false}};
            input.value = {json.dumps(value)};
            input.dispatchEvent(new Event('input', {{bubbles: true}}));
            const becameDirty = !save.disabled;
            save.click();
            return {{ok: true, becameDirty}};
        }})()
        """,
    )


def _wait_for_saved(page):
    return _wait_until(
        lambda: (
            _run_javascript(page, "document.getElementById('save-status')?.textContent")
            == "All saved"
        )
    )


def _check_settings_menu(page, settings):
    """Check the cursor, contextual help and edits across tabs and searches."""
    result = _run_javascript(
        page,
        """
        (() => {
            const find = selector => document.querySelector(selector);
            const open = (group, tab) => {
                find(`.group-jump[data-group="${group}"]`).click();
                if (tab) find(`.section-tab[data-page="${tab}"]`).click();
            };
            const current = () => {
                const rows = document.querySelectorAll('.setting-row.current');
                if (rows.length !== 1 || !rows[0].getClientRects().length) return null;
                return rows[0].dataset.key;
            };
            const press = key => document.activeElement.dispatchEvent(
                new KeyboardEvent('keydown', {key, bubbles: true, cancelable: true})
            );
            open('Battle');
            const opened = document.querySelectorAll('.setting-row.current').length;
            const headings = Array.from(document.querySelectorAll('.row-heading'))
                .filter(heading => heading.getClientRects().length).map(heading => heading.textContent);
            document.activeElement.blur();
            press('ArrowDown');
            const first = current();
            find('.current').click();
            const typing = document.activeElement.matches('[data-key="battle.cards_per_round"] input');
            open('Battle');
            find('[data-key="battle.review_based_damage"] .setting-label').focus();
            const damage = find('.current .setting-toggle');
            const switched = ['ArrowLeft', 'ArrowLeft', 'ArrowRight', 'Enter', ' '].map(key => {
                press(key);
                return damage.getAttribute('aria-checked') + ' ' + damage.textContent;
            });
            // A click anywhere on the row flips it once.
            for (const part of ['.setting-label', '.setting-control', '.setting-toggle']) {
                find('.current ' + part).click();
                switched.push(damage.textContent);
            }
            damage.click();
            const arrows = Array.from(document.querySelectorAll('.step-next'), arrow =>
                arrow.closest('.setting-row').querySelectorAll('select').length);

            open('Training', 'XP and rewards');
            const share = '[data-key="trainer.xp_share_mode"] ';
            find(share + '.setting-label').focus();
            const classic = find('#help-text').textContent;
            press('ArrowRight');
            const oras = find('#help-text').textContent;
            const search = find('#settings-search');
            search.value = 'ORAS';
            search.dispatchEvent(new Event('input', {bubbles: true}));
            const draft = find(share + 'select').value;
            find('#discard-btn').click();
            const restored = find(share + 'select').value;
            const clean = find('#save-btn').disabled;
            // A click on the row moves to the next choice and wraps around.
            const cycled = ['.setting-label', '.setting-control', '.step-previous'].map(part => {
                find(share + part).click();
                return find(share + 'select').value;
            });
            open('Look & sound', 'Sound');
            const volume = find('[data-key="audio.volume"] input[type="range"]');
            volume.value = '45';
            volume.dispatchEvent(new Event('input', {bubbles: true}));
            open('HUD & reviewer', 'Layout');
            const layout = find('[data-key="gui.show_mainpkmn_in_reviewer"] select');
            layout.value = '0';
            layout.dispatchEvent(new Event('change', {bubbles: true}));
            find('#save-btn').click();
            return {opened, headings, first, typing, switched, arrows, classic, oras, draft, restored, clean, cycled};
        })()
        """,
    )
    assert result and result["opened"] == 0, result
    assert result["headings"] == ["Turns", "Damage", "Healing"], result
    assert result["first"] == "battle.cards_per_round" and result["typing"], result
    # Left is off, right is on, and Enter or Space flips. Only named choices get arrows.
    assert result["switched"] == [
        "false Off",
        "false Off",
        "true On",
        "false Off",
        "true On",
        "Off",
        "On",
        "Off",
    ], result
    assert result["arrows"] and set(result["arrows"]) == {1}, result
    assert "50/50" in result["classic"] and "full XP" in result["oras"], result
    assert result["draft"] == "oras" and result["restored"] == "classic", result
    assert result["cycled"] == ["oras", "classic", "oras"], result
    assert result["clean"] and _wait_for_saved(page), result
    config = settings.load_config()
    assert config["trainer.xp_share_mode"] == "oras"
    assert config["audio.volume"] == 0.45, config["audio.volume"]
    assert config["gui.show_mainpkmn_in_reviewer"] == 0
    # A sprite removes itself, and the picker puts it back from a search.
    # The queries stay inside the catch wishlist's row: the Item Wishlist row
    # keeps tiles of the same class, and only this row's own ones count here.
    row = '.setting-row[data-key="battle.auto_catch_wishlist"] '
    wishlist = (
        "Array.from(document.querySelectorAll('"
        + row
        + ".wishlist-item'), tile => tile.title || tile.textContent)"
    )
    assert _run_javascript(page, wishlist) == [
        "Remove Pikachu (#25)",
        "Remove Eevee (#133)",
        "Add",
    ]
    _run_javascript(
        page,
        f"""
        document.querySelector('{row}.wishlist-item').click();
        document.querySelector('{row}.wishlist-add').click();
        const search = document.querySelector('.wishlist-modal-content input');
        search.value = 'pikachu';
        search.dispatchEvent(new Event('input', {{bubbles: true}}));
        """,
    )
    assert _run_javascript(page, wishlist) == ["Remove Eevee (#133)", "Add"]
    pikachu = (
        "document.querySelector('.wishlist-suggestion-card[title=\"Pikachu (#25)\"]')"
    )
    assert _wait_until(lambda: _run_javascript(page, f"Boolean({pikachu})"))
    _run_javascript(page, f"{pikachu}.click()")
    assert _run_javascript(page, wishlist) == [
        "Remove Eevee (#133)",
        "Remove Pikachu (#25)",
        "Add",
    ]
    # Enter picks from the new search, not from the results still on screen.
    _run_javascript(
        page,
        """
        search.value = 'eevee';
        search.dispatchEvent(new Event('input', {bubbles: true}));
        search.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter', bubbles: true}));
        """,
    )
    eevee = pikachu.replace("Pikachu (#25)", "Eevee (#133)")
    assert _wait_until(lambda: _run_javascript(page, f"Boolean({eevee})"))
    picked = _run_javascript(page, wishlist)
    assert picked == ["Remove Pikachu (#25)", "Add"], picked
    _run_javascript(page, "document.querySelector('.wishlist-modal-header button').click()")
    _run_javascript(page, "document.getElementById('discard-btn').click()")


def _check_settings_cursor(view):
    """The cursor and help follow the mouse, and stay on the last row."""
    page = view.page()

    def move_to(selector):
        x, y = _run_javascript(
            page,
            f"""
            (() => {{
                const box = document.querySelector({json.dumps(selector)}).getBoundingClientRect();
                return [box.x + box.width / 2, box.y + box.height / 2];
            }})()
            """,
        )
        target = view.focusProxy()
        position = QPointF(x, y)
        event = QMouseEvent(
            QEvent.Type.MouseMove,
            position,
            QPointF(target.mapToGlobal(position)),
            Qt.MouseButton.NoButton,
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
        )
        QApplication.sendEvent(target, event)

    def cursor_on(key):
        return _wait_until(
            lambda: (
                _run_javascript(
                    page,
                    """
                    Array.from(document.querySelectorAll('.setting-row.current'), row => row.dataset.key)
                        .concat(document.getElementById('help-text').textContent.startsWith('Point at'))
                    """,
                )
                == [key, False]
            ),
            timeout_seconds=5,
        )

    _run_javascript(
        page, "document.querySelector('.group-jump[data-group=\"Battle\"]').click()"
    )
    move_to('[data-key="controls.allow_to_choose_moves"] .setting-info')
    assert cursor_on("controls.allow_to_choose_moves"), "The cursor missed the mouse"
    move_to("#section-title")
    assert cursor_on("controls.allow_to_choose_moves"), "The cursor left with the mouse"


def _check_settings_hud_picture(page):
    """Each HUD switch explains, outlines and dims its element in the picture."""
    result = _run_javascript(
        page,
        """
        (() => {
            const find = selector => document.querySelector(selector);
            find('.group-jump[data-group="HUD & reviewer"]').click();
            const opened = document.querySelectorAll('.setting-row.current').length;
            const chip = key => find(`.setting-chip[data-key="${key}"]`);
            const marks = state => Array.from(document.querySelectorAll('.hud-picture i.' + state), mark => mark.dataset.part);
            const before = marks('off');
            chip('gui.hud_hp_text').focus();
            const hot = marks('hot');
            const help = find('#help-text').textContent;
            chip('gui.hud_hp_text').click();
            const dimmed = marks('off').filter(part => !before.includes(part));
            chip('gui.hud_styling').click();
            const plain = find('.hud-picture').classList.contains('plain');
            const grouped = document.querySelectorAll('.hud-group .setting-chip').length;
            find('#discard-btn').click();
            return {opened, hot, help, dimmed, plain, grouped, after: marks('off').length === before.length,
                total: new Set(Array.from(document.querySelectorAll('.hud-picture i'), mark => mark.dataset.part)).size};
        })()
        """,
    )
    assert result == {
        "opened": 0,
        "hot": ["gui.hud_hp_text"] * 2,
        "help": "Current and full HP as numbers.",
        "dimmed": ["gui.hud_hp_text"] * 2,
        "plain": True,
        "grouped": 21,
        "after": True,
        "total": 20,  # Styling has no place of its own.
    }, result
    # A shiny Pokémon's name loses its gold there, but it doesn't disappear.
    result = _run_javascript(
        page,
        """
        (() => {
            const marks = key => Array.from(document.querySelectorAll(`.hud-picture i[data-part="gui.${key}"]`));
            const [mark] = marks('hud_player_shiny_indicator');
            const look = () => [mark.classList.contains('off'), getComputedStyle(mark).backdropFilter.startsWith('grayscale(1)')];
            const over = marks('hud_pokemon_name').some(name => name.style.cssText === mark.style.cssText);
            const before = look();
            document.querySelector('.setting-chip[data-key="gui.hud_player_shiny_indicator"]').click();
            const off = look();
            document.querySelector('#discard-btn').click();
            return {over, before, off};
        })()
        """,
    )
    assert result == {
        "over": True,
        "before": [False, False],
        "off": [False, True],
    }, result
    # Battle Log stands for the moves and the effects, and both need it.
    result = _run_javascript(
        page,
        """
        (() => {
            const chip = name => document.querySelector(`.setting-chip[data-key="gui.${name}"]`);
            const marks = state => Array.from(document.querySelectorAll('.hud-picture i.' + state));
            const places = list => [...new Set(list.map(mark => mark.style.cssText))].sort();
            const outlined = name => {
                chip(name).focus();
                const found = places(marks('hot'));
                chip(name).blur();
                return found;
            };
            const [log, moves, effects] = ['reviewer_text_message_box', 'battle_log_moves', 'battle_log_effects'];
            const whole = outlined(log);
            const parts = [outlined(moves), outlined(effects)];
            const split = JSON.stringify(parts.flat().sort()) === JSON.stringify(whole);
            const on = name => chip(name).classList.contains('active');
            const blocked = name => chip(name).getAttribute('aria-disabled');
            chip(moves).click();
            const movesOff = [on(moves), on(effects), places(marks('off').filter(m => m.dataset.part === 'gui.battle_log_moves')).length];
            chip(log).click();
            const needs = [blocked(moves), blocked(effects)];
            chip(effects).click();
            const kept = on(effects);
            const toast = document.getElementById('toast').textContent;
            chip(log).click();
            const again = [blocked(moves), blocked(effects)];
            document.querySelector('#discard-btn').click();
            return {counts: [whole.length, ...parts.map(part => part.length)], split, movesOff, needs, kept, toast, again,
                back: on(moves)};
        })()
        """,
    )
    assert result == {
        "counts": [4, 2, 2],  # Both Pokémon have a move and an HP change.
        "split": True,
        "movesOff": [False, True, 2],
        "needs": ["true", "true"],
        "kept": True,
        "toast": "Please enable Battle Log to show effects",
        "again": ["false", "false"],
        "back": True,
    }, result
    # Status style changes the picture, and each side's switch marks its own box or text.
    result = _run_javascript(
        page,
        """
        (() => {
            const chip = key => document.querySelector(`.setting-chip[data-key="gui.${key}"]`);
            const row = document.querySelector('.setting-row[data-key="gui.hud_status_style"]');
            const picture = document.querySelector('.hud-picture');
            const image = () => getComputedStyle(picture).backgroundImage.match(/hud-preview[a-z-]*/)?.[0] || 'none';
            const live = () => {
                const display = picture.querySelector('.hud-live');
                return Boolean(display) && getComputedStyle(display).display !== 'none';
            };
            const shown = side => {
                chip(`hud_${side}_status_badge`).focus();
                const found = Array.from(picture.querySelectorAll('i.hot'))
                    .filter(mark => mark.getClientRects().length)
                    .map(mark => [mark.classList[0], mark.offsetLeft < picture.clientWidth / 2 ? 'left' : 'right'].join(' '));
                chip(`hud_${side}_status_badge`).blur();
                return found.join();
            };
            const look = () => [row.querySelector('select').value, image(), shown('player'), shown('enemy')];
            const next = () => row.querySelector('.step-next').click();
            const box = look();
            next();
            const minimal = look();
            chip('hud_enemy_status_badge').click();
            const off = Array.from(picture.querySelectorAll('i.off.minimal'), mark => mark.dataset.part);
            chip('hud_styling').click();
            next();
            row.querySelector('.setting-label').click();
            const plain = [row.querySelector('select').value, image(), row.classList.contains('unavailable'), row.querySelector('.step-next').disabled, live()];
            // The plain picture is a live display: the switch dims its own words.
            const offParts = () => new Set(Array.from(
                picture.querySelectorAll('.hud-live [data-part].off'),
                mark => mark.dataset.part,
            ));
            const before = offParts();
            chip('hud_hp_text').click();
            const dimmed = [...offParts()].filter(key => !before.has(key));
            chip('hud_hp_text').click();
            // A marker's square hugs only its words: the pipes and dashes dim
            // beside them, without a square of their own.
            const seps = Array.from(picture.querySelectorAll('.hud-live [data-sep-for]'))
                .map(sep => [sep.dataset.sepFor, sep.textContent].join('='));
            const sepOff = picture.querySelectorAll('.hud-live [data-sep-for].off').length;
            chip('hud_enemy_status_badge').focus();
            const hotWords = Array.from(picture.querySelectorAll('.hud-live .hot')).map(mark => mark.textContent);
            chip('hud_enemy_status_badge').blur();
            // A sprite switch takes its whole picture away, so the two sprite
            // toggles make four different pictures. The class says which are
            // away, whether or not this computer has their sprite files.
            const goneParts = () => Array.from(picture.querySelectorAll('.hud-live .live-sprite.gone'))
                .map(sprite => sprite.dataset.part).sort().join(' ');
            const states = [goneParts()];
            chip('hud_enemy_sprite').click();
            const goneEnemy = getComputedStyle(picture.querySelector('.hud-live [data-part="gui.hud_enemy_sprite"]')).display;
            states.push(goneParts());  // Only the player's picture.
            chip('hud_player_sprite').click();
            states.push(goneParts());  // No picture.
            chip('hud_enemy_sprite').click();
            states.push(goneParts());  // Only the enemy's picture.
            chip('hud_player_sprite').click();
            states.push(goneParts());  // Both again.
            chip('hud_styling').click();
            next();
            const back = [row.querySelector('select').value, row.classList.contains('unavailable'), live()];
            document.querySelector('#discard-btn').click();
            return {box, minimal, off, plain, dimmed, seps, sepOff, hotWords, states, goneEnemy, back};
        })()
        """,
    )
    assert result == {
        "box": ["box", "hud-preview", "box left", "box right"],
        "minimal": ["minimal", "hud-preview-minimal", "minimal left", "minimal right"],
        # Enemy Type is off by default.
        "off": ["gui.hud_enemy_type", "gui.hud_enemy_status_badge"],
        # Styling off: no screenshot, the live plain text takes its place, and
        # the status style row is unavailable.
        "plain": ["minimal", "none", True, True, True],
        "dimmed": ["gui.hud_hp_text"],
        "seps": [
            "gui.hud_enemy_type= - ",
            "gui.hud_owned_indicator= - ",
            "gui.hud_enemy_status_badge= | ",
            "gui.hud_player_status_badge= | ",
        ],
        # The type and the toggled-off enemy condition dim their separators.
        "sepOff": 2,
        "hotWords": ["*BURNED"],
        "states": [
            "",
            "gui.hud_enemy_sprite",
            "gui.hud_enemy_sprite gui.hud_player_sprite",
            "gui.hud_player_sprite",
            "",
        ],
        "goneEnemy": "none",
        "back": ["box", False, False],
    }, result
    _run_javascript(
        page,
        """
        window.hudImages = ['hud-preview.png', 'hud-preview-minimal.png'].map(name => {
            const image = new Image();
            image.src = name;
            return image;
        });
        """,
    )
    assert _wait_until(
        lambda: _run_javascript(
            page,
            "window.hudImages.every(image => image.naturalWidth === 1800 && image.naturalHeight === 300)",
        )
    )


def _check_settings_key_row(page, settings):
    """Click an action and press a key. Taken keys refuse, and used keys swap.
    Catch and Defeat start without a key, and any action can lose its key, also when
    it is dragged off the keyboard."""
    script = """
        (() => {
            const find = selector => document.querySelector(selector);
            find('.group-jump[data-group="Shortcuts"]').click();
            const press = (key, code = '', extra = {}) => document.activeElement.dispatchEvent(
                new KeyboardEvent('keydown', {key, code, bubbles: true, cancelable: true, ...extra})
            );
            const token = action => find(`.key-token[data-key="controls.${action}_key"]`);
            const keys = () => ['defeat', 'catch', 'team_cycle'].map(action =>
                token(action).parentElement.dataset.cap || token(action).parentElement.querySelector('b').textContent);
            const own = () => ['defeat_only', 'catch_only'].map(action =>
                token(action).parentElement.dataset.cap || token(action).parentElement.querySelector('b').textContent);
            const put = (action, ...key) => {
                token(action).focus();
                press('Enter');
                press(...key);
                return [...keys(), find('#help-text').textContent];
            };
            // From the middle of an action to the middle of each target, then let go.
            const drag = (action, ...targets) => {
                const point = (type, target) => {
                    const box = target.getBoundingClientRect();
                    const [clientX, clientY] = [box.x + box.width / 2, box.y + box.height / 2];
                    (type === 'pointerdown' ? target : window).dispatchEvent(
                        new PointerEvent(type, {clientX, clientY, button: 0, bubbles: true}));
                };
                point('pointerdown', token(action));
                targets.forEach(target => point('pointermove', target));
                const told = find('#help-text').textContent;
                point('pointerup', targets.at(-1));
                return [told, find('#help-text').textContent, ...own()];
            };
            const cap = name => find(`.keycap[data-cap="${name}"]`);
            const away = find('#page-title, .page-title');
            return {
                start: keys(),
                taken: put('defeat', '4'),
                swap: put('defeat', '9'),
                unusable: put('catch', 'ArrowDown'),
                custom: (press('Escape'), put('catch', 'K', 'KeyK', {shiftKey: true})),
                free: put('catch', '0'),
                own: own(),
                bound: [put('catch_only', '7').at(-1), ...own()],
                noKeyToSwap: [put('defeat_only', '0').at(-1), ...own(), keys()[1]],
                removed: [put('defeat_only', 'Backspace').at(-1), ...own()],
                refused: [put('defeat_only', '4').at(-1), find('#help-detail').textContent],
                dragged: drag('defeat_only', cap('0')).slice(1),
                draggedBack: drag('defeat_only', away, cap('0')).slice(2),
                draggedOff: drag('defeat_only', away),
                noKeyToDragOff: drag('defeat_only', away).slice(2),
                deleted: (token('team_cycle').focus(), press('Delete'), keys()[2]),
                restored: put('team_cycle', '5')[2],
                items: put('catch', '0')[1],
            };
        })()
    """
    result = _run_javascript(page, script)
    assert result["start"] == ["5", "6", "9"], result
    assert result["taken"] == [
        "5",
        "6",
        "9",
        "4 grades cards Easy, so it can't be used.",
    ], result
    assert result["swap"][:3] == ["9", "6", "5"], result
    assert result["unusable"][1] == "6" and "can't use" in result["unusable"][3], result
    assert result["custom"][1] == "Shift+K" and result["free"][1] == "0", result
    assert result["own"] == ["No key", "No key"], result
    assert result["bound"] == ["Manual Catch is on 7.", "No key", "7"], result
    # Defeat had no key to give back, so Items waits for a new one.
    assert result["noKeyToSwap"] == ["Manual Defeat is on 0.", "0", "7", "No key"], result
    assert result["removed"] == ["Manual Defeat has no key now.", "No key", "7"], result
    assert result["refused"] == [
        "4 grades cards Easy, so it can't be used.",
        "Manual Defeat still has no key.",
    ], result
    assert result["dragged"] == ["Manual Defeat is on 0.", "0", "7"], result
    assert result["draggedBack"] == ["0", "7"], result
    assert result["draggedOff"] == [
        "Let go to take Manual Defeat off 0.",
        "Manual Defeat has no key now.",
        "No key",
        "7",
    ], result
    assert result["noKeyToDragOff"] == ["No key", "7"], result
    assert result["deleted"] == "No key" and result["restored"] == "5", result
    assert result["items"] == "0", result
    _run_javascript(page, "document.getElementById('save-btn').click()")
    assert _wait_for_saved(page)
    config = settings.load_config()
    saved = [config[f"controls.{key}_key"] for key in ("defeat", "catch", "team_cycle")]
    assert saved == ["9", "0", "5"], saved
    # Numbers come back from the save as text, and no key stays empty.
    own = [config[f"controls.{key}_key"] for key in ("defeat_only", "catch_only")]
    assert own == ["", "7"], own


def _check_settings_search(page):
    """Everyday words, typos and whole questions find the right setting."""
    found = _run_javascript(
        page,
        """
        (() => {
            const search = document.getElementById('settings-search');
            const find = text => {
                search.value = text;
                search.dispatchEvent(new Event('input', {bubbles: true}));
                return Array.from(document.querySelectorAll('.setting-row:not(.hidden)'), row => row.dataset.key);
            };
            const queries = ['how do I mute the game?', 'volmue', 'earn more money', 'use on iphone',
                'the popup covers my card', 'learn new moves automatically', 'Battle Log Position', 'qqqq'];
            const found = Object.fromEntries(queries.map(query => [query, find(query)]));
            find('');
            return found;
        })()
        """,
    )
    expected = {
        "how do I mute the game?": "audio.volume",
        "volmue": "audio.volume",
        "earn more money": "trainer.cash_reward_amount",
        "use on iphone": "mobile.enabled",
        "the popup covers my card": "gui.battle_log_position",
        "learn new moves automatically": "battle.auto_move_replacement",
    }
    for query, key in expected.items():
        assert key in found[query] and len(found[query]) <= 6, (query, found[query])
    assert found["Battle Log Position"] == ["gui.battle_log_position"], found
    assert found["qqqq"] == [], found


def _check_settings_arrow_keys(page, services):
    """Arrow keys reach every section, and touring them all earns one badge."""
    from Ankimon.functions.badges_functions import (
        SETTINGS_TOUR_BADGE,
        get_achieved_badges,
    )

    script = """
        (() => {
            const press = key => document.activeElement.dispatchEvent(
                new KeyboardEvent('keydown', {key, bubbles: true, cancelable: true})
            );
            const at = () => {
                const el = document.activeElement;
                return el.dataset.page || el.dataset.group
                    || el.closest('.setting-row')?.dataset.key || el.id;
            };
            const go = keys => keys.map(key => {
                press(key);
                // The row cursor must follow the keyboard out of the list.
                const cursor = document.querySelector('.setting-row.current')?.dataset.key;
                const inList = Boolean(document.activeElement.closest('.setting-row'));
                return Boolean(cursor) === inList ? at() : 'stray cursor on ' + cursor;
            });
            const jumps = Array.from(document.querySelectorAll('.group-jump'));
            jumps[0].click();
            jumps[0].focus();
            const tour = go(jumps.map(() => 'ArrowDown'));
            const path = go(['ArrowDown', 'ArrowDown', 'ArrowRight', 'ArrowRight', 'ArrowDown',
                'ArrowUp', 'ArrowLeft', 'ArrowLeft', 'ArrowUp', 'ArrowRight', 'ArrowLeft']);
            return {tour, path, sections: jumps.map(jump => jump.dataset.group)};
        })()
    """
    assert SETTINGS_TOUR_BADGE not in get_achieved_badges()
    result = _run_javascript(page, script)
    sections = result["sections"]
    assert result["tour"] == sections[1:] + sections[:1], result
    assert result["path"] == [
        "Battle",
        "Wild Pokémon",
        "Catching",
        "Encounters",
        "battle.daily_average",
        "Encounters",
        "Catching",
        "Wild Pokémon",
        "Battle",
        "battle.cards_per_round",
        "Battle",
    ], result
    toast = "document.getElementById('toast').textContent"
    assert _wait_until(lambda: "secret badge" in _run_javascript(page, toast))
    assert get_achieved_badges().count(SETTINGS_TOUR_BADGE) == 1
    assert services.achievements[str(SETTINGS_TOUR_BADGE)] is True

    # A second tour is not a second discovery.
    _run_javascript(page, "document.getElementById('toast').textContent = ''")
    _run_javascript(page, script)
    assert _run_javascript(page, toast) == ""
    assert get_achieved_badges().count(SETTINGS_TOUR_BADGE) == 1


def _check_auto_catch_scope(page, settings):
    """Mode 3 reveals the choice during search and saves alongside the battle log."""
    from Ankimon.singletons import get_settings_window

    result = _run_javascript(
        page,
        """
        (() => {
            const mode = document.querySelector('[data-key="battle.automatic_battle"] select');
            const scope = document.querySelector('[data-key="battle.auto_catch_scope"] select');
            const position = document.querySelector('[data-key="gui.battle_log_position"] select');
            const save = document.getElementById('save-btn');
            const search = document.getElementById('settings-search');
            const choose = (input, value) => {
                input.value = value;
                input.dispatchEvent(new Event('change', {bubbles: true}));
            };
            search.value = 'Automatic Battle';
            search.dispatchEvent(new Event('input', {bubbles: true}));
            const visible = value => {
                choose(mode, value);
                return scope.getClientRects().length > 0;
            };
            const states = [1, 2, 3, 0].map(visible);
            const clean = save.disabled;
            choose(mode, 3);
            const initial = scope.value;
            choose(scope, 'history');
            search.value = 'Battle Log Position';
            search.dispatchEvent(new Event('input', {bubbles: true}));
            if (!position.getClientRects().length) return {missing: 'Battle Log Position'};
            const initialPosition = position.value;
            choose(position, 'below');
            save.click();
            return {states, clean, initial, initialPosition};
        })()
        """,
    )
    assert result == {
        "states": [False, False, True, False],
        "clean": True,
        "initial": "collection",
        "initialPosition": "overlay",
    }, result
    assert _wait_for_saved(page)
    config = settings.load_config()
    assert config["battle.automatic_battle"] == 3
    assert config["battle.auto_catch_scope"] == "history"
    assert config["gui.battle_log_position"] == "below"

    # The legacy window must see the same values and keep unsaved edits local.
    native = get_settings_window()
    native.show_window()
    mode = native.input_widgets["battle.automatic_battle"]
    scope = native.input_widgets["battle.auto_catch_scope"]
    assert scope.isVisible() and scope.currentData() == "history"
    assert native.input_widgets["gui.battle_log_position"].currentData() == "below"
    mode.setCurrentIndex(mode.findData(2))
    native.search_bar.setText("Living Dex")
    assert mode.isVisible() and not scope.isVisible()
    assert settings.get("battle.automatic_battle") == 3
    mode.setCurrentIndex(mode.findData(3))
    assert scope.isVisible() and scope.currentData() == "history"
    # Plain text has no boxes, so Styling off leaves no style to choose.
    style = native.input_widgets["gui.hud_status_style"]
    styling = native.input_widgets["gui.hud_styling"]
    assert style.isEnabled() and style.currentData() == "box"
    for on in (0, 1):
        styling.button(on).click()
        assert style.isEnabled() == bool(on), on
    native.close()


def _check_reviewer_buttons(page, settings):
    """A saved web choice must round-trip into the native settings window."""
    from Ankimon.singletons import get_settings_window

    key = "controls.pokemon_buttons"
    hints = "controls.shortcut_labels"
    options = [["disabled", "Disabled"], ["legacy", "Legacy"], ["on", "On"]]
    result = _run_javascript(
        page,
        """
        (() => {
            const search = document.getElementById('settings-search');
            search.value = 'Show Pokémon Buttons';
            search.dispatchEvent(new Event('input', {bubbles: true}));
            const select = document.querySelector('[data-key="controls.pokemon_buttons"] select');
            if (!select || !select.getClientRects().length) return null;
            const initial = select.value;
            const options = Array.from(select.options, o => [o.value, o.text]);
            const hints = document.querySelector('[data-key="controls.shortcut_labels"] select');
            if (hints.value !== 'hide_reviewer') return {unexpectedDefault: hints.value};
            hints.value = 'hide_items';
            hints.dispatchEvent(new Event('change', {bubbles: true}));
            select.value = 'legacy';
            select.dispatchEvent(new Event('change', {bubbles: true}));
            document.getElementById('save-btn').click();
            return {initial, options};
        })()
        """,
    )
    assert result == {"initial": "on", "options": options}, result
    assert _wait_for_saved(page)
    assert settings.load_config()[key] == "legacy"
    assert settings.get(hints) == "hide_items"
    native = get_settings_window()
    native.show_window()
    native.search_bar.setText("Show Pokémon Buttons")
    combo = native.input_widgets[key]
    assert combo.isVisible() and combo.currentData() == "legacy"
    native.search_bar.setText("Shortcut Labels")
    hint_combo = native.input_widgets[hints]
    assert hint_combo.isVisible() and hint_combo.currentData() == "hide_items"
    assert [hint_combo.itemData(i) for i in range(hint_combo.count())] == [
        "all",
        "hide_reviewer",
        "hide_items",
        "hide_both",
    ]
    assert [
        [combo.itemData(i), combo.itemText(i)] for i in range(combo.count())
    ] == options
    combo.setCurrentIndex(combo.findData("disabled"))
    assert settings.get(key) == "legacy"
    native.close()


def _check_move_replacement(page, settings):
    """Save the opt-in through the web switch and check the native setting."""
    from Ankimon.singletons import get_settings_window

    key = "battle.auto_move_replacement"
    assert settings.get(key) is False
    switched = _run_javascript(
        page,
        """
        (() => {
            const search = document.getElementById('settings-search');
            search.value = 'Move Replacement';
            search.dispatchEvent(new Event('input', {bubbles: true}));
            const row = document.querySelector('[data-key="battle.auto_move_replacement"]');
            if (!row?.getClientRects().length) return null;
            const toggle = row.querySelector('.setting-toggle');
            const initial = toggle.getAttribute('aria-checked');
            row.querySelector('.setting-label').click();
            const switched = toggle.getAttribute('aria-checked');
            document.getElementById('save-btn').click();
            return [initial, switched];
        })()
        """,
    )
    assert switched == ["false", "true"], switched
    assert _wait_for_saved(page)
    assert settings.load_config()[key] is True
    native = get_settings_window()
    native.show_window()
    native.search_bar.setText("Move Replacement")
    assert native.input_widgets[key].button(1).isVisible()
    assert native.input_widgets[key].checkedId() == 1
    native.close()


def _check_mobile_companion_names(window, db):
    from Ankimon.ankimon_items_web.shop_obj import SCREEN_MOBILE
    from harness.fixtures import build_pokemon

    nickname = "Ace <i>II</i>"
    team = []
    for shiny in (False, True):
        pokemon = build_pokemon({"species": "Pikachu", "shiny": shiny})
        pokemon.nickname = nickname
        db.save_pokemon(pokemon.to_dict())
        team.append({"individual_id": pokemon.individual_id})
    db.save_team(team)

    window.load_screen(SCREEN_MOBILE)
    assert _wait_until(lambda: SCREEN_MOBILE in window.ready_screens)
    page = window.webview_mobile.page()
    status = {"pending_count": 1, "team_status": window._mobile_bridge.getTeamStatus()}
    labels = _run_javascript(
        page,
        f"""
        (() => {{
            window.initializeMobile({json.dumps(status)});
            renderReplayTeamSelector({json.dumps(team[1]["individual_id"])});
            const names = selector => Array.from(document.querySelectorAll(selector), el => el.textContent);
            return {{
                grid: names('.team-name'),
                picker: names('.replay-member-name'),
                selected: names('.chosen .replay-member-name'),
            }};
        }})()
    """,
    )
    assert labels == {
        "grid": [nickname, "Shiny " + nickname],
        "picker": [nickname, "Shiny " + nickname],
        "selected": ["Shiny " + nickname],
    }, labels


def _check_ankidex(window, settings):
    """The Ankidex lists, explains and maps Pokémon, and keeps its view choices."""
    from Ankimon.ankimon_items_web.shop_obj import SCREEN_ANKIDEX, SCREEN_ITEMS

    window.load_screen(SCREEN_ANKIDEX)
    assert _wait_until(lambda: SCREEN_ANKIDEX in window.ready_screens)
    page = window.webview_ankidex.page()

    def run(script):
        return _run_javascript(page, script)

    assert _wait_until(
        lambda: run("document.querySelectorAll('.dex-tile').length > 1000")
    )
    # The details take their space from the list and give it back. The chosen Pokémon
    # keeps its height, and the focus goes back to it.
    panel = run(
        """
        (() => {
            const grid = document.getElementById('pokemon-grid');
            const tile = document.querySelector('.dex-tile[data-id="31"]');
            tile.scrollIntoView({ block: 'center' });
            const look = () => [grid.clientWidth, Math.round(tile.getBoundingClientRect().top)];
            const before = look();
            tile.click();
            const open = look();
            document.getElementById('close-detail').focus();
            document.getElementById('close-detail').click();
            return { before, open, after: look(), focus: document.activeElement.dataset.id };
        })()
        """
    )
    assert panel["open"][0] < panel["before"][0], panel
    assert abs(panel["open"][1] - panel["before"][1]) <= 2, panel
    # Older Qt versions scroll by whole pixels only.
    assert abs(panel["after"][1] - panel["before"][1]) <= 1, panel
    assert panel["after"][0] == panel["before"][0] and panel["focus"] == "31", panel

    details = run(
        """
        document.querySelector('.dex-tile[data-id="3"]').click();
        document.querySelector('[data-tab="catch"]').click();
        ({
            number: document.getElementById('det-id').textContent,
            needs: document.querySelector('#requirement-list [data-id]').dataset.id,
            status: document.querySelector('#catch-facts dd').textContent,
            lock: document.querySelector('.dex-tile[data-id="3"] .locked')?.getAttribute('aria-label'),
            dialogue: document.getElementById('dialogue-text').textContent,
        })
        """
    )
    assert details["number"] == "#0003" and details["needs"] == "2", details
    assert details["dialogue"], details

    # No picture can be dragged, as that would show the sprite behind a silhouette.
    dragged = run(
        """
        ['.dex-tile.unseen .picture img', '#det-sprite', '#dialogue-sprite'].filter(
            picture => document.querySelector(picture).dispatchEvent(
                new DragEvent('dragstart', { bubbles: true, cancelable: true })
            )
        )
        """
    )
    assert dragged == [], dragged

    # The tabs for seen and unseen ones show a silhouette, although Pikachu is caught.
    silhouettes = run(
        """
        ['caught', 'seen', 'unseen'].map(status => {
            tell('', '', '25', status);
            const { filter, opacity } = getComputedStyle(document.getElementById('dialogue-sprite'));
            return [filter !== 'none', Number(opacity)];
        })
        """
    )
    assert silhouettes == [[False, 1], [True, 0.38], [True, 0.13]], silhouettes

    # `current` is where the pointer was last. Only the chosen tile keeps a fill.
    fill = run(
        """
        (() => {
            const tile = document.querySelector('.dex-tile:not([aria-current])');
            tile.classList.add('current');
            const color = getComputedStyle(tile).backgroundColor;
            tile.classList.remove('current');
            return color;
        })()
        """
    )
    assert fill == "rgba(0, 0, 0, 0)", fill

    # A fossil says so, and which item brings it back.
    fossil = run(
        """
        (() => {
            selectPokemon(138);
            return {
                mark: document.getElementById('det-seal').textContent,
                tab: document.querySelector('#det-tabs [aria-current]').dataset.tab,
                item: document.getElementById('source-item').textContent,
                tile: document.querySelector('.dex-tile[data-id="138"] .seal').dataset.seal,
            };
        })()
        """
    )
    assert fossil["mark"] == "Fossil" and fossil["tab"] == "catch", fossil
    assert "Helix Fossil" in fossil["item"] and fossil["tile"] == "fossil", fossil
    halves = run(
        "selectPokemon(882); document.getElementById('source-item').textContent"
    )
    assert "Fossilized Fish" in halves and "Fossilized Drake" in halves, halves
    run("selectPokemon(3); document.querySelector('[data-tab=\"catch\"]').click(); 1")

    # For a caught one, the tab says whether another can appear.
    statuses = run(
        """
        (() => {
            const look = () => document.querySelector('#catch-facts dd').textContent;
            const had = [16, 3].filter(id => state.collection.owned.has(id));
            const seen = [16, 3].map(id => {
                state.collection.owned.add(id);
                selectPokemon(id);
                if (!had.includes(id)) state.collection.owned.delete(id);
                return look();
            });
            selectPokemon(3);
            return seen;
        })()
        """
    )
    assert statuses == ["Can appear now", "Can't appear now"], statuses

    # The map lights up the whole chain of the chosen Pokémon.
    lines = run(
        """
        document.querySelector('[data-dex="discovery"]').click();
        document.querySelector('.discovery-node[data-id="249"]').click();
        [...new Set(Array.from(document.querySelectorAll('.px-path.active'), line => line.dataset.from).join(' ').split(' '))].sort()
        """
    )
    assert lines == ["144", "145", "146"], lines

    # The name of a shiny is in foil on the map, in the details and in the dialogue
    # box. The dots of one that is too long are part of the foil.
    foil = run(
        """
        (() => {
            const { owned, shinies } = state.collection;
            const isNew = !owned.has(144);
            owned.add(144);
            shinies.add(144);
            renderDiscoveryMap();
            selectPokemon(144);
            showHelp(null);
            const looks = ['.discovery-node[data-id="144"] .name', '#det-name', '#dialogue-text'].map(place => {
                const name = document.querySelector(place + ' .px-shiny');
                return [name.textContent, getComputedStyle(name).color, name.firstChild.offsetWidth];
            });
            if (isNew) owned.delete(144);
            shinies.delete(144);
            renderDiscoveryMap();
            closeDetails();
            return looks;
        })()
        """
    )
    assert foil == [["Shiny Articuno", "rgba(0, 0, 0, 0)", 1]] * 3, foil

    # A rare sighting awards its secret badges once, and nothing else can be earned.
    def record(kind):
        run(
            f"window.newBadges = null; dexBridge.recordSighting('{kind}', n => {{ window.newBadges = n; }}); 1"
        )
        assert _wait_until(lambda: run("window.newBadges") is not None), kind
        return run("window.newBadges")

    # The first visitor also gives the badge that they share.
    kinds = ("mew", "hooh", "hooh", "rapidash", "ditto", "1")
    assert [record(kind) for kind in kinds] == [2, 1, 0, 1, 1, 0]

    run(
        """
        document.querySelector('[data-dex="national"]').click();
        document.querySelector('[data-view="list"]').click();
        """
    )
    window.load_screen(SCREEN_ITEMS)
    assert _wait_until(lambda: settings.get("ankidex.viewMode") == "list")


def _check_menu_navigation(window):
    """Menu actions should reveal their target even when the shell is already open."""
    from Ankimon import menu_buttons

    def visit(menu, label, screen, condition):
        (action,) = [a for a in menu.actions() if a.text() == label]
        action.trigger()
        assert _wait_until(
            lambda: (
                window.current_screen == screen
                and screen in window.ready_screens
                and _run_javascript(window.stack.currentWidget().page(), condition)
            )
        ), label

    profile = menu_buttons.profile_menu
    hidden = "document.getElementById('sprite-modal').classList.contains('hidden')"
    visit(profile, "Choose Trainer Sprite", "profile", "!" + hidden)
    visit(
        profile,
        "Achievements",
        "profile",
        hidden
        + " && document.querySelector('.badge').getBoundingClientRect().height > 0"
        + " && document.querySelector('.badge').getBoundingClientRect().bottom < innerHeight",
    )
    visit(
        profile,
        "Trainer Card",
        "profile",
        hidden + " && document.querySelector('.content-scroll').scrollTop === 0",
    )

    game = menu_buttons.game_menu
    active = "document.querySelector('.view[aria-expanded=\"true\"]')?.dataset.view"
    visit(game, "Item Shop", "items", active + " === 'in_shop'")
    page = window.stack.currentWidget().page()
    # Open the confirmation without buying a reroll, even on a new trainer's budget.
    assert _wait_until(
        lambda: _run_javascript(
            page,
            """document.getElementById('reroll-btn').disabled = false;
            document.getElementById('reroll-btn').click();
            document.getElementById('confirm-modal').open""",
        )
    )
    visit(
        game,
        "Item Bag",
        "items",
        active
        + " === 'owned' && !document.getElementById('confirm-modal').open",
    )


def _check_item_wishlist_popup(services):
    """The shop's notice in its real window: it opens at its page's height,
    stays away after "Remind me later" and never opens over a card."""
    from aqt import gui_hooks, mw
    from Ankimon.dialog_boxes.item_wishlist import wishlist_popup
    from Ankimon.functions import item_wishlist

    class Shop:
        def get_daily_items(self):
            return [{"name": "linking-cord"}]

        def get_daily_tms(self):
            return []

    def forget_today():
        item_wishlist.on_profile_close()
        services.db.set_user_data("wishlist_shop_checked_day", None)

    def popup_visible():
        popup = wishlist_popup._popup
        # While its page loads, the window is laid out but not drawn.
        hidden = Qt.WidgetAttribute.WA_DontShowOnScreen
        return popup is not None and popup.isVisible() and not popup.testAttribute(hidden)

    def stays_hidden():
        return not _wait_until(popup_visible, timeout_seconds=1.0)

    services.settings.set("gui.item_wishlist", ["linking-cord"])
    forget_today()
    state = getattr(mw, "state", None)
    with (
        patch.object(item_wishlist, "_shop_manager", Shop),
        patch.object(item_wishlist, "item_sprites_installed", lambda: True),
    ):
        try:
            # A review begins while the first notice's page is still loading.
            item_wishlist._check_shop()
            mw.state = "review"
            assert _wait_until(lambda: wishlist_popup._popup._ready)
            assert stays_hidden(), "the shop's notice opened over a card"
            item_wishlist._check_shop()
            assert stays_hidden(), "the shop's notice opened over a card"

            # It ends, and the notice opens.
            mw.state = "overview"
            gui_hooks.state_did_change("overview", "review")
            assert _wait_until(popup_visible), "the review's end brought no notice"
            forget_today()
            wishlist_popup._popup.close()

            # The first notice of a session, in a window that was never shown.
            wishlist_popup._popup = None
            item_wishlist._check_shop()
            assert _wait_until(popup_visible)
            popup = wishlist_popup._popup
            page = popup.view.page()
            height = "document.getElementById('wishlist-popup').getBoundingClientRect().height"
            assert _wait_until(
                lambda: abs(popup.height() - _run_javascript(page, height)) <= 1
            ), (popup.height(), _run_javascript(page, height))

            # "Remind me later" holds when the retry armed before it comes due.
            assert _run_javascript(
                page,
                "(() => { const later = document.getElementById('wishlist-close');"
                " later.click(); return later.textContent; })()",
            ) == "Remind me later"
            assert _wait_until(lambda: not popup.isVisible())
            item_wishlist._check_shop()
            assert stays_hidden(), "the notice came back after Remind me later"
        finally:
            mw.state = state
            forget_today()


def main() -> int:
    session = start_real_session(first_run=True, webengine=True, require_webengine=True)

    from Ankimon.ankimon_items_web.shop_obj import SCREEN_SETTINGS
    from Ankimon.singletons import get_items_window

    original_secret = "webengine-original-api-secret"
    session.services.settings.set("leaderboard.username", "WebEngineUser")
    session.services.settings.set("leaderboard.api_key", original_secret)
    session.services.settings.set("audio.volume", 1)  # Whole-number legacy value.

    window = get_items_window()
    view = window.webview_settings
    assert isinstance(view, QWebEngineView), type(view)
    assert type(view).__module__.startswith("PyQt6.QtWebEngine"), type(view).__module__

    window.load_screen(SCREEN_SETTINGS)
    window.show()

    assert _wait_until(lambda: SCREEN_SETTINGS in window.ready_screens), (
        "The real Settings page did not emit loadFinished"
    )

    page = view.page()
    assert _wait_until(
        lambda: bool(
            _run_javascript(
                page,
                "Boolean(document.querySelector('.setting-row[data-key=\"trainer.name\"] input'))",
            )
        )
    ), "Settings JavaScript loaded, but the settings rows were never initialized"

    page_state = _run_javascript(
        page,
        """
        (() => {
            const row = document.querySelector('.setting-row[data-key="trainer.name"]');
            const input = row && row.querySelector('input');
            return {
                title: document.title,
                rowCount: document.querySelectorAll('.setting-row').length,
                hasQtTransport: Boolean(window.qt && qt.webChannelTransport),
                hasInput: Boolean(input),
                initialValue: input ? input.value : null,
            };
        })()
        """,
    )
    assert page_state["title"] == "Ankimon Settings", page_state
    assert page_state["rowCount"] > 0, page_state
    assert page_state["hasQtTransport"] is True, page_state
    assert page_state["hasInput"] is True, page_state

    credential_state = _run_javascript(
        page,
        f"""
        (() => {{
            const row = document.querySelector(
                '.setting-row[data-key="leaderboard.api_key"]'
            );
            const input = row && row.querySelector('input');
            const html = document.documentElement.innerHTML;
            const inputValues = Array.from(document.querySelectorAll('input'))
                .map((item) => item.value);
            return {{
                hasRow: Boolean(row),
                type: input ? input.type : null,
                value: input ? input.value : null,
                placeholder: input ? input.placeholder : null,
                secretInHtml: html.includes({json.dumps(original_secret)}),
                secretInInputs: inputValues.some(
                    (value) => value.includes({json.dumps(original_secret)})
                ),
            }};
        }})()
        """,
    )
    assert credential_state == {
        "hasRow": True,
        "type": "password",
        "value": "********",
        "placeholder": "API key saved — type to replace it",
        "secretInHtml": False,
        "secretInInputs": False,
    }, credential_state

    # Saving an unrelated field leaves the masked API-key placeholder untouched.
    expected_name = "WebEngine CI Trainer"
    edit_state = _edit_and_save(page, "trainer.name", expected_name)
    assert edit_state == {"ok": True, "becameDirty": True}, edit_state

    assert _wait_until(
        lambda: session.services.settings.get("trainer.name") == expected_name
    ), "Clicking Save in the real Settings web page did not persist Trainer Name"
    assert _wait_for_saved(page), (
        "Settings persisted, but the browser never completed its saved-state refresh"
    )
    assert session.services.settings.get("leaderboard.api_key") == original_secret

    saved_state = _run_javascript(
        page,
        """
        (() => {
            const row = document.querySelector('.setting-row[data-key="trainer.name"]');
            const input = row && row.querySelector('input');
            return {
                value: input ? input.value : null,
                status: document.getElementById('save-status')?.textContent,
                saveDisabled: document.getElementById('save-btn')?.disabled,
            };
        })()
        """,
    )
    assert saved_state == {
        "value": expected_name,
        "status": "All saved",
        "saveDisabled": True,
    }, saved_state

    replacement_secret = "webengine-replacement-api-secret"
    replace_state = _edit_and_save(page, "leaderboard.api_key", replacement_secret)
    assert replace_state == {"ok": True, "becameDirty": True}, replace_state
    assert _wait_until(
        lambda: (
            session.services.settings.get("leaderboard.api_key") == replacement_secret
        )
    ), "Replacing the API key through the real browser did not persist"
    assert _wait_for_saved(page), "API-key replacement never completed its UI refresh"

    replaced_dom = _run_javascript(
        page,
        f"""
        (() => {{
            const input = document.querySelector(
                '.setting-row[data-key="leaderboard.api_key"] input'
            );
            return {{
                value: input ? input.value : null,
                secretInHtml: document.documentElement.innerHTML.includes(
                    {json.dumps(replacement_secret)}
                ),
            }};
        }})()
        """,
    )
    assert replaced_dom == {
        "value": "********",
        "secretInHtml": False,
    }, replaced_dom

    clear_state = _edit_and_save(page, "leaderboard.api_key", "")
    assert clear_state == {"ok": True, "becameDirty": True}, clear_state
    assert _wait_until(
        lambda: session.services.settings.get("leaderboard.api_key") == ""
    ), "Clearing the API key through the real browser did not persist"
    assert _wait_for_saved(page), "API-key clearing never completed its UI refresh"

    cleared_dom = _run_javascript(
        page,
        """
        (() => {
            const input = document.querySelector(
                '.setting-row[data-key="leaderboard.api_key"] input'
            );
            return {
                value: input ? input.value : null,
                placeholder: input ? input.placeholder : null,
            };
        })()
        """,
    )
    assert cleared_dom == {
        "value": "",
        "placeholder": "Enter your API key",
    }, cleared_dom

    _check_settings_menu(page, session.services.settings)
    _check_settings_cursor(view)
    _check_settings_hud_picture(page)
    _check_settings_key_row(page, session.services.settings)
    _check_settings_search(page)
    _check_settings_arrow_keys(page, session.services)
    _check_auto_catch_scope(page, session.services.settings)
    _check_reviewer_buttons(page, session.services.settings)
    _check_move_replacement(page, session.services.settings)
    _check_mobile_companion_names(window, session.services.db)
    _check_menu_navigation(window)
    _check_ankidex(window, session.services.settings)
    _check_item_wishlist_popup(session.services)
    print(
        "probe_real_webengine: OK "
        f"({page_state['rowCount']} settings rows, real QWebEngine, "
        "DOM save + API-key lifecycle persisted, mobile companion badges and menu navigation checked)"
    )
    window.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
