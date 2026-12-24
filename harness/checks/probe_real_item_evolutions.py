"""Exercise remapped item evolutions through real WebEngine + Qt (#838, #904).

Run: QT_QPA_PLATFORM=offscreen python3 -m harness.checks.probe_real_item_evolutions
Optional screenshot directory: ANKIMON_PROOF_SCREENSHOTS=/tmp/pr838-screenshots
"""

from contextlib import ExitStack, nullcontext
from datetime import datetime
import json
import os
from pathlib import Path
import tempfile
from unittest.mock import patch

from harness.checks.probe_real_webengine import _run_javascript, _wait_until
from harness.checks.probe_item_evolutions import ITEM_EVOLUTIONS
from harness.real_driver import RealDriver


def run_proof():
    """Run the real UI proof without using or changing a shared sprite cache."""
    # Never link this fixture to a developer's shared sprite pack.
    with (
        tempfile.TemporaryDirectory(prefix="ankimon-items-proof-") as directory,
        ExitStack() as fixtures,
    ):
        previous_cache = os.environ.get("ANKIMON_SPRITE_CACHE")
        os.environ["ANKIMON_SPRITE_CACHE"] = str(Path(directory) / "no-cache")
        try:
            return _run(directory, fixtures)
        finally:
            if previous_cache is None:
                os.environ.pop("ANKIMON_SPRITE_CACHE", None)
            else:
                os.environ["ANKIMON_SPRITE_CACHE"] = previous_cache


def _run(directory, fixtures):
    """Exercise purchases and item evolutions against real Qt, Chromium and SQLite."""
    from PyQt6.QtCore import Qt
    from PyQt6.QtGui import QPixmap
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QLabel, QPushButton

    d = RealDriver(
        user_path=directory,
        first_encounter=False,
        webengine=True,
        require_webengine=True,
        settings_overrides={
            "trainer.cash": 20000,
            "audio.sounds": False,
            "audio.sound_effects": False,
        },
    )
    from harness.fixtures import build_pokemon
    from Ankimon import utils
    from Ankimon.functions import pokedex_functions
    from Ankimon.singletons import (
        get_items_window,
        get_item_window,
        get_evo_window,
    )
    from Ankimon.functions.pokedex_functions import get_pretty_name_for_id
    from Ankimon.ankimon_items_web.shop_obj import SCREEN_ITEMS
    from Ankimon.pyobj import ankimon_shop

    db = d.services.db
    utils.items_path.mkdir(parents=True, exist_ok=True)
    for name in ("oran-berry", "psychic-gem", "berry-juice"):
        (utils.items_path / f"{name}.png").touch()
    pool = {entry["name"] for entry in utils.daily_item_list()}
    assert "berry-juice" in pool and not {"oran-berry", "psychic-gem"} & pool
    assert not (utils.items_path / "linking-cord.png").exists()
    assert not QPixmap(str(utils.get_item_sprite_path("linking-cord"))).isNull()
    # This proof buys a Cord before testing evolutions. Owning one does not
    # put it in the shop view, and the rotating stock can omit it as the pool
    # grows. Seed the real shop entry and hold its date through every refresh.
    sched = d.aqt.mw.col.sched
    fixtures.enter_context(
        patch.object(sched, "day_cutoff", int(datetime(2026, 10, 16, 4).timestamp()))
    )
    cord = next(
        (
            item
            for item in ankimon_shop.get_daily_items_pool()
            if item["name"] == "linking-cord"
        ),
        None,
    )
    assert cord is not None, "Linking Cord is missing from the shop pool"
    db.set_user_data(
        "todays_shop",
        {
            "date": "2026-10-15",
            "items": [cord, {"name": "Psychic-Gem", "price": 200}],
            "technical_machines": [],
        },
    )
    records = []
    for item, pairs, item_id in ITEM_EVOLUTIONS:
        db.save_item(item_id, item, len(pairs))
        for prevo, evolved in pairs:
            mon = build_pokemon(
                {"id": prevo, "level": 30, "moves": ["Tackle"]}
            ).to_dict()
            mon["nickname"] = f"Proof {prevo}-{evolved}"
            db.save_pokemon(mon)
            records.append((mon, evolved, item))
    bag = get_item_window()
    assert {item for item, _, _ in ITEM_EVOLUTIONS} <= bag.evolution_items
    native_card = bag.ItemLabel("linking-cord", 12, None)
    assert any(
        not label.pixmap().isNull() for label in native_card.findChildren(QLabel)
    ), "The native bag lost the bundled icon"
    assert any(
        button.text() == "Evolve Pokemon"
        for button in native_card.findChildren(QPushButton)
    ), "The native bag did not expose the evolution action"
    native_card.deleteLater()
    window = get_items_window()
    window.load_screen(SCREEN_ITEMS)
    window.show()
    page = window.webview_items.page()

    def js(script):
        """Evaluate JavaScript and wait for the real page's callback."""
        return _run_javascript(page, script)

    def click(selector):
        """Require the requested DOM control to exist, then activate it."""
        assert js(f"Boolean(document.querySelector({json.dumps(selector)}))"), selector
        js(f"document.querySelector({json.dumps(selector)}).click()")

    def screenshot(name):
        """Optionally capture the window after Chromium presents the new frame."""
        dest = os.environ.get("ANKIMON_PROOF_SCREENSHOTS")
        if dest:
            Path(dest).mkdir(parents=True, exist_ok=True)
            # Wait for Chromium to paint the asserted DOM state.
            QTest.qWait(500)
            assert window.grab().save(str(Path(dest) / f"{name}.png"))

    assert _wait_until(
        lambda: js(
            "Boolean(document.querySelector('[data-item-name=\"linking-cord\"]'))"
        )
    ), "Cord never rendered"
    assert _wait_until(
        lambda: js(
            "(() => { const i = document.querySelector('[data-item-name=\"linking-cord\"] img'); return !!i && i.complete && i.naturalWidth === 88 && i.naturalHeight === 87; })()"
        )
    ), "Bundled icon did not load in Chromium"
    # A shop saved by a previous version must not sell unusable gems.
    assert not window.handle_buy("Psychic-Gem", False)["ok"]
    assert d.services.settings.get("trainer.cash") == 20000
    click('[data-item-name="linking-cord"]')
    click("#buy-btn")
    assert _wait_until(lambda: db.get_item("linking-cord")["quantity"] == 13)
    assert d.services.settings.get("trainer.cash") == 20000 - cord["price"]
    screenshot("linking-cord-shop")

    # A paid reroll and its confirmation preference share the stock's study day.
    click("#reroll-btn")
    assert _wait_until(
        lambda: js("!!document.querySelector('#confirm-modal[open]')")
    )
    click("#confirm-skip")
    click("#confirm-ok")
    manager = window.shop_manager
    expected = 20000 - cord["price"] - manager.daily_items_reroll_cost
    assert _wait_until(lambda: d.services.settings.get("trainer.cash") == expected)
    stock = db.get_user_data("todays_shop")
    assert stock["date"] == "2026-10-15"
    assert manager.get_daily_items() == stock["items"]
    assert manager.get_daily_tms() == stock["technical_machines"]
    assert window.get_inventory_data()["skip_reroll_confirm"]
    sched.day_cutoff = int(datetime(2026, 10, 17, 4).timestamp())
    assert not window.get_inventory_data()["skip_reroll_confirm"]

    def open_picker(item):
        """Select an owned item and open its populated evolution picker."""
        # Bag view includes the Oval Stone, which need not be in today's stock.
        click('.view[data-view="owned"]')
        assert _wait_until(
            lambda: js(
                f"Boolean(document.querySelector('[data-item-name=\"{item}\"]'))"
            )
        )
        click(f'[data-item-name="{item}"]')
        assert "Evolve a Pokémon" in js(
            "document.querySelector('#use-btn')?.textContent || ''"
        )
        click("#use-btn")
        assert _wait_until(
            lambda: (
                js("document.querySelectorAll('#picker-grid .item-tile').length") > 0
            )
        )

    def choose(mon):
        """Select a fixture Pokemon and wait for its native evolution prompt."""
        assert js(
            f"(() => {{ const c = [...document.querySelectorAll('#picker-grid .item-tile')].find(c => c.textContent.includes({json.dumps(mon['nickname'])})); if (!c) return false; c.click(); return true; }})()"
        ), mon["id"]
        assert _wait_until(lambda: get_evo_window().isVisible())

    def press(label):
        """Click the unique visible action on the native evolution window."""
        matches = [
            button
            for button in get_evo_window().findChildren(QPushButton)
            if button.text() == label and button.isVisible()
        ]
        assert len(matches) == 1, (label, matches)
        QTest.mouseClick(matches[0], Qt.MouseButton.LeftButton)
        d.env.app.processEvents()

    # Cancellation must preserve both the selected Pokemon and its item.
    open_picker("linking-cord")
    assert js("document.querySelectorAll('#picker-grid .item-tile').length") == 12
    screenshot("linking-cord-picker")
    mon, _, _ = records[0]
    choose(mon)
    press("Cancel Evolution")
    assert db.get_pokemon(mon["individual_id"])["id"] == mon["id"]
    assert db.get_item("linking-cord")["quantity"] == 13

    # Spending the item during confirmation must prevent evolution.
    original = db.get_pokemon(mon["individual_id"])
    open_picker("linking-cord")
    choose(mon)
    assert db.update_item_quantity("linking-cord", -13) == 0
    press("Evolve Pokémon")
    assert db.get_pokemon(mon["individual_id"]) == original
    assert db.get_item("linking-cord") is None
    get_evo_window().close()
    db.save_item(2160, "linking-cord", 13)
    window.update_ui_data()

    # Inject a SQLite failure; intercept dialogs to keep the proof unattended.
    from Ankimon.pyobj import evolution_window

    open_picker("linking-cord")
    choose(mon)
    db.execute(
        "CREATE TEMP TRIGGER fail_item_charge BEFORE UPDATE OF quantity ON items "
        "WHEN OLD.item_name = 'linking-cord' "
        "BEGIN SELECT RAISE(ABORT, 'injected item charge failure'); END"
    )
    try:
        evo = get_evo_window()
        with patch.object(evolution_window, "show_warning_with_traceback") as warning:
            with patch.object(evo.logger, "log_and_showinfo") as told:
                with patch.object(evo.logger, "log") as logged:
                    press("Evolve Pokémon")
        warning.assert_not_called()
        warnings = [
            call.args for call in told.call_args_list if call.args[0] == "warning"
        ]
        assert warnings, "the player was told nothing about the failed evolution"
        assert "please try again" in warnings[-1][1].lower(), warnings[-1]
        assert any(
            "injected item charge failure" in str(call.args[1])
            for call in logged.call_args_list
            if call.args and call.args[0] == "error"
        ), "the underlying sqlite error never reached the log"
        assert db.get_pokemon(mon["individual_id"]) == original
        assert db.get_item("linking-cord")["quantity"] == 13
        assert not db._get_connection().in_transaction
    finally:
        db.execute("DROP TRIGGER fail_item_charge")
        get_evo_window().close()
    print("UI rollback: stale inventory and failed item charge preserve the Pokémon")

    mon, _, _ = records[-1]
    original = db.get_pokemon(mon["individual_id"])
    history = {
        key: db.get_user_data(key, []) for key in ("pokedex_caught", "pokedex_seen")
    }
    with patch.object(
        pokedex_functions, "get_time_of_day", return_value="day"
    ) as clock:
        open_picker("oval-stone")
        choose(mon)
        clock.return_value = "night"
        with patch.object(get_evo_window().logger, "log_and_showinfo") as told:
            press("Evolve Pokémon")
        assert db.get_pokemon(mon["individual_id"]) == original
        assert db.get_item("oval-stone")["quantity"] == 1
        assert all(db.get_user_data(key, []) == value for key, value in history.items())
        assert any(
            "day" in str(call.args[1]) and "Nothing was used" in str(call.args[1])
            for call in told.call_args_list
        )
        get_evo_window().close()
    print("UI time gate: delayed confirmation preserves Happiny and the Oval Stone")

    scroll_results = {
        "scroll-of-darkness": ("Single Strike", "Dark", "wickedblow"),
        "scroll-of-waters": ("Rapid Strike", "Water", "surgingstrikes"),
    }
    for mon, evolved, item in records:
        time_context = (
            patch.object(pokedex_functions, "get_time_of_day", return_value="day")
            if item == "oval-stone"
            else nullcontext()
        )
        with time_context:
            before = db.get_item(item)["quantity"]
            open_picker(item)
            if item in scroll_results:
                assert scroll_results[item][0] in js(
                    "document.querySelector('#det-description').textContent"
                )
                assert _wait_until(
                    lambda: js(
                        f"document.querySelector('#det-sprite').src.endsWith('/{item}.png')"
                        " && document.querySelector('#det-sprite').naturalWidth > 0"
                    )
                ), item
                screenshot(f"{item}-picker")
            choose(mon)
            press("Evolve Pokémon")
            assert _wait_until(
                lambda: db.get_pokemon(mon["individual_id"])["id"] == evolved
            ), (mon["id"], evolved)
            saved = db.get_pokemon(mon["individual_id"])
            assert saved["nickname"] == mon["nickname"]
            if item in scroll_results:
                _, second_type, move = scroll_results[item]
                assert saved["type"] == ["Fighting", second_type], saved
                assert move in saved["attacks"], saved
                assert saved["ability"] == "Unseen Fist", saved
            assert (db.get_item(item) or {}).get("quantity", 0) == before - 1
            print(
                f"UI evolution: {mon['id']} -> {evolved} ({get_pretty_name_for_id(evolved)}), consumed one {item}"
            )
            get_evo_window().close()

    # Check both Bag routes and the PC with mixed-case inventory keys.
    unavailable = ("ability-capsule", "Ability-Patch", "Rowap-Berry", "psychic-gem")
    for item in (*unavailable, "Scroll-of-Darkness", "scroll-of-waters", "leftovers"):
        assert db.add_item(item, 1)
    window.update_ui_data()
    click('.view[data-view="owned"]')
    target_id = records[0][0]["individual_id"]
    for item in unavailable:
        selector = f'[data-item-name="{item}"]'
        assert _wait_until(lambda: js(f"!!document.querySelector('{selector}')"))
        click(selector)
        assert js("document.querySelector('#use-btn').disabled")
        assert (
            js("document.querySelector('#use-btn span').textContent")
            == "Unavailable"
        )
        assert (
            js(f"document.querySelector('{selector} .tile-note').textContent")
            == "Unavailable"
        )
        assert js(
            "document.getElementById('det-description').textContent"
        ) == d.services.translator.translate("item_effect_unavailable")
        assert not window.handle_use(item)["ok"]
        assert not window.handle_use_with_target(item, target_id)["ok"]
        assert not bag.dispatch_use(item)["ok"]
        native_card = bag.ItemLabel(item, 1, None)
        assert any(
            label.text() == "Unavailable" for label in native_card.findChildren(QLabel)
        )
        native_card.deleteLater()
        assert db.get_item(item)["quantity"] == 1

    # The PC says why it can't give a berry or a gem yet, and doesn't list what no
    # Pokémon holds: the ability items and the scrolls.
    pc = window.pc_bridge
    offered = {choice["item"]: choice["blocked"] for choice in pc.getItemChoices()["items"]}
    reason = d.services.translator.translate("item_effect_unavailable")
    assert offered["Rowap-Berry"] == offered["psychic-gem"] == reason, offered
    assert offered["leftovers"] == "", offered
    assert not offered.keys() & {"ability-capsule", "Ability-Patch"}, offered
    assert not any("scroll" in item.lower() for item in offered), offered
    for item in (*unavailable, "Scroll-of-Darkness"):
        assert not pc.giveItem(target_id, item)["ok"], item
        assert db.get_item(item)["quantity"] == 1, item
    assert not db.get_pokemon(target_id).get("held_item")
    assert pc.giveItem(target_id, "leftovers")["ok"]
    assert db.get_pokemon(target_id)["held_item"] == "leftovers"
    assert pc.takeItem(target_id)["ok"]
    assert db.get_item("leftovers")["quantity"] == 1
    assert not db.get_pokemon(target_id).get("held_item")

    # A gem equipped before the restriction can still be returned to the Bag.
    db.save_pokemon(dict(db.get_pokemon(target_id), held_item="fire-gem"))
    assert window.handle_unequip_item(target_id, "fire-gem")["ok"]
    assert db.get_item("fire-gem")["quantity"] == 1
    assert not db.get_pokemon(target_id).get("held_item")
    assert not [event for event in d.drain_events() if event["type"] == "error"]
    window.close()
    print(
        "probe_real_item_evolutions: OK (real Chromium icons + purchase + 15 picker/Qt confirmations + cancellation + stale inventory + failed charge rollback + delayed time gate + held items + SQLite checks)"
    )
    return True


if __name__ == "__main__":
    run_proof()
