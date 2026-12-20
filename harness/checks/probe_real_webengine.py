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

# WebEngine must be configured and imported before QApplication is constructed.
os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")
os.environ.setdefault(
    "QTWEBENGINE_CHROMIUM_FLAGS",
    "--no-sandbox --disable-gpu --disable-dev-shm-usage",
)

from PyQt6.QtCore import QEventLoop, QTimer
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import QApplication

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from harness.real_env import start_real_session


def _wait_until(predicate, timeout_seconds=15.0):
    deadline = time.monotonic() + timeout_seconds
    app = QApplication.instance()
    while time.monotonic() < deadline:
        if predicate():
            return True
        if app is not None:
            app.processEvents()
        time.sleep(0.02)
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
            const current = () => {
                const rows = document.querySelectorAll('.setting-row.current');
                if (rows.length !== 1 || !rows[0].getClientRects().length) return null;
                return rows[0].dataset.key;
            };
            const press = key => document.activeElement.dispatchEvent(
                new KeyboardEvent('keydown', {key, bubbles: true, cancelable: true})
            );
            find('.group-jump[data-group="Battle"]').click();
            const first = current();
            const classic = find('#help-text').textContent;
            find('.current .setting-label').focus();
            press('ArrowRight');
            const oras = find('#help-text').textContent;
            press('ArrowDown');
            const second = current();
            find('.section-tab[data-page="Evolution"]').click();
            const evolution = current();
            const search = find('#settings-search');
            search.value = 'ORAS';
            search.dispatchEvent(new Event('input', {bubbles: true}));
            const draft = find('.current select').value;
            find('#discard-btn').click();
            const restored = find('.current select').value;
            const clean = find('#save-btn').disabled;
            find('.current .step-next').click();
            find('.group-jump[data-group="Sound"]').click();
            const volume = find('[data-key="audio.volume"] input[type="range"]');
            volume.value = '45';
            volume.dispatchEvent(new Event('input', {bubbles: true}));
            find('.group-jump[data-group="HUD and Reviewer"]').click();
            const layout = find('[data-key="gui.show_mainpkmn_in_reviewer"] select');
            layout.value = '0';
            layout.dispatchEvent(new Event('change', {bubbles: true}));
            find('#save-btn').click();
            return {first, classic, oras, second, evolution, draft, restored, clean};
        })()
        """,
    )
    assert result and result["first"] == "trainer.xp_share_mode", result
    assert "50/50" in result["classic"] and "full XP" in result["oras"], result
    assert result["second"] == "battle.cards_per_round", result
    assert result["evolution"] == "evolution.friendship_time_enabled", result
    assert result["draft"] == "oras" and result["restored"] == "classic", result
    assert result["clean"] and _wait_for_saved(page), result
    config = settings.load_config()
    assert config["trainer.xp_share_mode"] == "oras"
    assert config["audio.volume"] == 0.45, config["audio.volume"]
    assert config["gui.show_mainpkmn_in_reviewer"] == 0
    wishlist = _run_javascript(
        page, "document.querySelector('.wishlist-chips').textContent"
    )
    assert "Pikachu (#25)" in wishlist and "Eevee (#133)" in wishlist, wishlist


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
                selected: names('.active-selected .replay-member-name'),
            }};
        }})()
    """,
    )
    assert labels == {
        "grid": [nickname, "✨ " + nickname],
        "picker": [nickname, "✨ " + nickname],
        "selected": ["✨ " + nickname],
    }, labels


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
        + " && document.getElementById('badges-section').getBoundingClientRect().top < innerHeight",
    )
    visit(
        profile,
        "Trainer Card",
        "profile",
        hidden + " && document.querySelector('.content-scroll').scrollTop === 0",
    )

    game = menu_buttons.game_menu
    active = "document.querySelector('.nav-item.active')?.dataset.filter"
    visit(game, "Item Shop", "items", active + " === 'in_shop'")
    page = window.stack.currentWidget().page()
    # Open the confirmation without buying a reroll, even on a new trainer's budget.
    assert _wait_until(
        lambda: _run_javascript(
            page,
            """document.getElementById('reroll-btn').dispatchEvent(new MouseEvent('click'));
            !document.getElementById('confirm-modal').classList.contains('hidden')""",
        )
    )
    visit(
        game,
        "Item Bag",
        "items",
        active
        + " === 'owned' && document.getElementById('confirm-modal').classList.contains('hidden')",
    )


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
    _check_auto_catch_scope(page, session.services.settings)
    _check_reviewer_buttons(page, session.services.settings)
    _check_mobile_companion_names(window, session.services.db)
    _check_menu_navigation(window)
    print(
        "probe_real_webengine: OK "
        f"({page_state['rowCount']} settings rows, real QWebEngine, "
        "DOM save + API-key lifecycle persisted, mobile companion badges and menu navigation checked)"
    )
    window.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
