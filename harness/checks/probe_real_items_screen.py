"""Buy, sell, reroll, use and take back items on the real Items screen (#1239).

Real mouse and key events go to Chromium. Each action must change the wallet or
the bag once, and cancelling must leave both alone. The screen must also fit at
three window sizes, with and without sprites.

Run: QT_QPA_PLATFORM=offscreen python -m harness.checks.probe_real_items_screen
Optional ANKIMON_PROOF_SCREENSHOTS saves screenshots in that directory, and
ANKIMON_ITEM_SPRITE_SOURCE uses downloaded sprites (the folder with items/).
"""

import json
import os
from pathlib import Path
import tempfile
from unittest.mock import patch

from harness.checks.probe_real_webengine import _run_javascript, _wait_until
from harness.real_driver import RealDriver

SIZES = ((1180, 720), (840, 590), (420, 640))
# Enough for the bag to scroll at every size, with the Thunder Stone near the end.
BAG = (
    "calcium", "fire-stone", "full-restore", "great-ball", "hyper-potion", "iron",
    "leaf-stone", "poke-ball", "protein", "super-potion", "ultra-ball", "water-stone",
)
# Their pictures ship with the add-on, so they also load without downloaded sprites.
BUNDLED = ("health-mochi", "linking-cord", "resist-mochi")
# Everything must stay inside the window, and the tiles must keep some room.
LAYOUT = """
    (() => {
        const box = selector => document.querySelector(selector).getBoundingClientRect();
        const panel = box('#item-panel'), list = box('.content-scroll'), buy = box('#buy-btn');
        const beside = innerWidth > 760;
        const overlaps = [...document.querySelectorAll('.item-tile')].some(tile => (
            tile.scrollWidth > tile.clientWidth + 1
        ));
        return {
            sideways: document.documentElement.scrollWidth > innerWidth,
            panel: panel.bottom <= innerHeight && panel.right <= innerWidth
                && (beside ? panel.left >= list.right : panel.top >= list.bottom),
            buy: buy.bottom <= panel.bottom && buy.right <= panel.right,
            tiles: list.height > 120 && !overlaps,
            current: box('.item-tile[aria-current="true"]').bottom <= list.bottom + 1
                && box('.item-tile[aria-current="true"]').top >= list.top - 1
                && box('.item-tile[aria-current="true"]').left >= list.left - 1
                && box('.item-tile[aria-current="true"]').right <= list.right + 1,
        };
    })()
"""


def run_proof():
    with tempfile.TemporaryDirectory(prefix="ankimon-items-screen-") as directory:
        previous_cache = os.environ.get("ANKIMON_SPRITE_CACHE")
        source = os.environ.get("ANKIMON_ITEM_SPRITE_SOURCE")
        os.environ["ANKIMON_SPRITE_CACHE"] = source or str(Path(directory) / "no-cache")
        try:
            # Sprite paths for the page are only found under a folder with this name.
            return _run(str(Path(directory) / "user_files"))
        finally:
            if previous_cache is None:
                os.environ.pop("ANKIMON_SPRITE_CACHE", None)
            else:
                os.environ["ANKIMON_SPRITE_CACHE"] = previous_cache


def _run(directory):
    from PyQt6.QtCore import QCoreApplication, QEvent, QPoint, QPointF, Qt
    from PyQt6.QtGui import QMouseEvent
    from PyQt6.QtTest import QTest

    driver = RealDriver(
        user_path=directory,
        first_encounter=False,
        webengine=True,
        require_webengine=True,
        settings_overrides={
            "misc.language": 9,
            "audio.sounds": False,
            "audio.sound_effects": False,
            "trainer.cash": 5000,
        },
    )
    from harness.fixtures import build_pokemon
    from Ankimon.ankimon_items_web.shop_obj import SCREEN_ITEMS
    from Ankimon.singletons import get_item_window, get_items_window
    from Ankimon.study_day import study_day_key
    from Ankimon.utils import give_item

    db = driver.services.db
    cash = lambda: driver.services.settings.get("trainer.cash")  # noqa: E731
    owned = lambda name: (db.get_item(name) or {}).get("quantity", 0)  # noqa: E731

    rows = [
        build_pokemon({"id": pokedex_id, "level": 30}).to_dict()
        for pokedex_id in (25, 143, 281)
    ]
    rows[0].update(nickname="Sparky", gift_id="probe")  # A gift from a maintainer
    rows[1]["shiny"] = True
    rows[2]["gender"] = "F"  # A female Kirlia can't use a Dawn Stone.
    for row in rows:
        db.save_pokemon(row)
    pikachu, snorlax, _ = (row["individual_id"] for row in rows)
    main = driver.services.main_pokemon
    main.update_stats(**rows[0])
    db.save_main_pokemon(main.to_dict())
    for name, quantity in (("leftovers", 2), ("dawn-stone", 1), ("potion", 2)):
        db.add_item(name, quantity)
    for name in BAG + BUNDLED:
        db.add_item(name, 1)

    window = get_items_window()
    manager = window.shop_manager
    # The real pool lists only items with a downloaded sprite, and CI has none.
    prices = {name: window._lookup_price(name) for name in ("thunder-stone", "plume-fossil")}
    assert all(prices.values()), prices
    stock = {
        "items": [{"name": name, "price": cost} for name, cost in prices.items()],
        "technical_machines": [{"name": "swordsdance", "item_type": "TM"}],
        "date": study_day_key(),
    }
    db.set_user_data("todays_shop", stock)
    window.load_screen(SCREEN_ITEMS)
    window.show()
    view = window.webview_items
    page = view.page()

    def js(script):
        return _run_javascript(page, script)

    def point(selector):
        """The center of an element, after scrolling to it."""
        found = js(
            f"(() => {{ const e = document.querySelector({json.dumps(selector)});"
            " if (!e || !e.getClientRects().length) return null;"
            " e.scrollIntoView({block: 'nearest'}); const b = e.getBoundingClientRect();"
            " return [b.x + b.width / 2, b.y + b.height / 2]; })()"
        )
        assert found, selector
        return QPoint(*map(round, found))

    def click(selector):
        QTest.mouseClick(
            view.focusProxy(),
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            point(selector),
        )
        QTest.qWait(60)

    def double_click(selector):
        """What Qt sends for one. QTest spreads its clicks out, so they count as single."""
        spot, target = point(selector), view.focusProxy()
        for kind in (
            QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease,
            QEvent.Type.MouseButtonDblClick, QEvent.Type.MouseButtonRelease,
        ):
            left, none = Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton
            QCoreApplication.sendEvent(target, QMouseEvent(
                kind, QPointF(spot), QPointF(target.mapToGlobal(spot)), left,
                none if kind == QEvent.Type.MouseButtonRelease else left,
                Qt.KeyboardModifier.NoModifier,
            ))
            QTest.qWait(30)

    def press(key):
        QTest.keyClick(view.focusProxy(), key)
        QTest.qWait(60)

    def text(selector):
        return js(f"document.querySelector({json.dumps(selector)})?.textContent ?? null")

    def wait(script):
        assert _wait_until(lambda: js(script), 8), script

    def place():
        """The open list and category."""
        return js(
            "[document.querySelector('.view[aria-expanded=\"true\"]').dataset.view,"
            " document.querySelector('#categories [aria-current=\"true\"]').dataset.category || 'all']"
        )

    def settle():
        """Give a second, unwanted action time to reach Python."""
        QTest.qWait(200)

    def closed():
        return js("!document.querySelector('dialog[open]')")

    def screenshot(name):
        destination = os.environ.get("ANKIMON_PROOF_SCREENSHOTS")
        if destination:
            Path(destination).mkdir(parents=True, exist_ok=True)
            QTest.qWait(300)
            assert window.grab().save(str(Path(destination) / f"{name}.png"))

    def tile(name):
        return f'[data-item-name="{name}"]'

    panel_open = "!!document.querySelector('#item-panel').getClientRects().length"

    try:
        wait("!!window.bridge && !!document.querySelector('.item-tile')")
        view.focusProxy().setFocus()
        assert not js(panel_open), "The panel is open before an item is picked"
        assert text(tile("swordsdance") + " .tile-name") == "Swords Dance"

        # Who in the team can learn a TM. Only a TM has the button.
        check = "document.querySelector('#compatibility-btn').getClientRects().length > 0"
        verdicts = (
            "[...document.querySelectorAll('#team-list li')].map(row =>"
            " [row.querySelector('.member-name').textContent, row.querySelector('.px-tag').textContent])"
        )
        click(tile("thunder-stone"))
        assert not js(check)
        click(tile("swordsdance"))
        db.save_team([])
        click("#compatibility-btn")
        wait("document.querySelector('#team-modal').open")
        assert text("#team-title") == "Who can learn Swords Dance?"
        assert text("#team-note") == "Your team is empty." and js(verdicts) == []
        press(Qt.Key.Key_Escape)
        assert closed() and js("document.activeElement.id") == "compatibility-btn"
        # Two clicks before Python answers open it once, also if it is closed in between.
        js(
            "(modal => { window.opened = 0; modal.showModal = () => { window.opened++; };"
            " const button = document.querySelector('#compatibility-btn'); button.click(); button.click(); })"
            "(document.querySelector('#team-modal'))"
        )
        wait("window.opened > 0")
        settle()
        assert js("window.opened") == 1
        js("delete document.querySelector('#team-modal').showModal")
        team = [
            build_pokemon({"id": pokedex_id, "level": 30}).to_dict()
            for pokedex_id in (133, 217, 6, 123, 229, 57)
        ]
        team[2]["attacks"] = ["Swords Dance"]
        team[3].update(shiny=True, level=60, attacks=["Tackle"])  # It learns the move by then.
        for row in team:
            db.save_pokemon(row)
        db.save_team([{"individual_id": row["individual_id"]} for row in team])
        for show in (True, False):
            window._apply_sprite_visibility(show)
            for width, height in SIZES:
                window.resize(width, height)
                assert _wait_until(lambda: js("[innerWidth, innerHeight]") == [width, height])
                click("#compatibility-btn")
                wait("document.querySelector('#team-modal').open")
                assert js(verdicts) == [
                    ["Eevee", "Cannot Learn"], ["Ursaring", "Can Learn"],
                    ["Charizard", "Already Knows"], ["Shiny Scyther", "Can Relearn"],
                    ["Houndoom", "Cannot Learn"], ["Primeape", "Cannot Learn"],
                ], js(verdicts)
                assert text("#team-note").startswith("Can Relearn")
                screenshot(f"compatibility-{width}{'' if show else '-no-sprites'}")
                assert js(
                    "(list => list.scrollHeight <= list.clientHeight && list.scrollWidth <= list.clientWidth)"
                    "(document.querySelector('#team-list'))"
                ), (width, height, show)
                click("#team-close")
                assert closed()
        window._apply_sprite_visibility(True)
        window.resize(1180, 720)
        assert _wait_until(lambda: js("innerWidth") == 1180)
        for row in team:  # The rest of this check counts the Pokémon.
            db.delete_pokemon(row["individual_id"])
        db.save_team([])

        # Buying: the promised balance is what the wallet holds afterwards.
        price = prices["thunder-stone"]
        click(tile("thunder-stone"))
        assert text("#buy-btn") == f"Buy {price:,}¥"
        assert text("#det-balance") == f"You will have {5000 - price:,}¥ left."
        assert not js("document.querySelector('#use-btn').getClientRects().length")
        shown = text("#det-description")
        assert "Pokémon" in shown and "POK" not in shown, shown
        screenshot("shop")
        click("#buy-btn")
        wait(f"document.querySelector('#currency-value').textContent === '{5000 - price:,}¥'")
        settle()
        assert (cash(), owned("thunder-stone")) == (5000 - price, 1)
        assert text(tile("thunder-stone") + " .tile-note") == "Own 1"
        assert text("#use-btn") == "Evolve a Pokémon ×1"
        # Two clicks before Python answers still buy one.
        driver.services.settings.set("trainer.cash", 10000)
        window.update_ui_data()
        wait("document.querySelector('#currency-value').textContent === '10,000¥'")
        js("document.querySelector('#buy-btn').click(); document.querySelector('#buy-btn').click()")
        assert _wait_until(lambda: owned("thunder-stone") == 2)
        settle()
        assert (cash(), owned("thunder-stone")) == (10000 - price, 2)

        # Keyboard: Enter on a tile goes to Buy, and Enter there buys one.
        js("document.querySelector('.view').focus()")
        press(Qt.Key.Key_Right)
        assert js("document.activeElement.matches('.item-tile')")
        js(f"document.querySelector({json.dumps(tile('swordsdance'))}).focus()")
        press(Qt.Key.Key_Return)
        assert js("document.activeElement.id") == "buy-btn"
        before = cash()
        press(Qt.Key.Key_Return)
        assert _wait_until(lambda: owned("swordsdance") == 1)
        wait("document.querySelector('#buy-btn').textContent.trim() === 'Already owned'")
        assert js("document.querySelector('#buy-btn').disabled")
        assert js("document.activeElement.dataset.itemName") == "swordsdance"
        settle()
        assert before - cash() == manager.tm_price

        # Enter again and again buys what the player can afford, then stops. It
        # must not go on to use the item. Holding the key does nothing.
        driver.services.settings.set("trainer.cash", price + 500)
        window.update_ui_data()
        wait(f"document.querySelector('#currency-value').textContent === '{price + 500:,}¥'")
        js(f"document.querySelector({json.dumps(tile('thunder-stone'))}).focus()")
        for _ in range(6):
            press(Qt.Key.Key_Return)
            settle()
        assert closed(), "Enter went on to use the item"
        assert (cash(), owned("thunder-stone")) == (500, 3)
        assert js("document.activeElement.dataset.itemName") == "thunder-stone"
        for button in ("#reroll-btn", tile("thunder-stone")):
            prevented = js(
                f"(() => {{ const b = document.querySelector({json.dumps(button)}); b.focus();"
                " return !b.dispatchEvent(new KeyboardEvent('keydown',"
                " {key: 'Enter', repeat: true, bubbles: true, cancelable: true})); })()"
            )
            assert prevented, f"Holding Enter works {button} again and again"

        # Low funds: both ways of spending are off and say what is missing.
        driver.services.settings.set("trainer.cash", 40)
        window.update_ui_data()
        wait("document.querySelector('#reroll-btn').disabled")
        assert text("#reroll-cost") == "60¥ short"
        click(tile("plume-fossil"))
        assert js("document.querySelector('#buy-btn').disabled")
        assert text("#det-balance") == f"You need {prices['plume-fossil'] - 40:,}¥ more."

        # Rerolling: every way out keeps the money and the stock.
        driver.services.settings.set("trainer.cash", 1000)
        window.update_ui_data()
        wait("!document.querySelector('#reroll-btn').disabled")

        def cancel_button():
            click("#confirm-cancel")

        def enter_on_cancel():
            js("document.querySelector('#confirm-cancel').focus()")
            press(Qt.Key.Key_Return)

        def shade():
            QTest.mouseClick(
                view.focusProxy(), Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier, QPoint(8, 8),
            )
            QTest.qWait(60)

        for leave in (cancel_button, enter_on_cancel, shade, lambda: press(Qt.Key.Key_Escape)):
            click("#reroll-btn")
            assert js("document.querySelector('#confirm-modal').open")
            assert text("#confirm-ok") == "Reroll 100¥" and text("#confirm-balance") == "900¥"
            leave()
            assert closed()
            settle()
            assert cash() == 1000 and db.get_user_data("todays_shop") == stock
            assert window.isVisible(), "Escape in the pop-up closed the window"

        click("#reroll-btn")
        for amount in (1500, 1000):  # A review can pay out while the pop-up is open.
            driver.services.settings.set("trainer.cash", amount)
            driver.services.reviewer.refresh_hud()
            wait(f"document.querySelector('#confirm-balance').textContent === '{amount - 100:,}¥'")
        screenshot("reroll")
        press(Qt.Key.Key_Return)  # The Reroll button has the focus.
        assert _wait_until(lambda: cash() == 900)
        settle()
        assert cash() == 900 and db.get_user_data("todays_shop") != stock
        # "Don't ask again" rerolls at once, also once for each click.
        click("#reroll-btn")
        click("#confirm-skip")
        click("#confirm-ok")
        assert _wait_until(lambda: cash() == 800)
        wait("document.querySelector('#currency-value').textContent === '800¥'")
        click("#reroll-btn")
        assert closed()
        assert _wait_until(lambda: cash() == 700)
        settle()
        assert cash() == 700

        # What the shop has every day sells out. A reroll doesn't refill it.
        driver.services.settings.set("trainer.cash", 1000)
        window.update_ui_data()
        wait("document.querySelector('#currency-value').textContent === '1,000¥'")
        headings = (
            "[...document.querySelectorAll('#items-grid section:not(.hidden) .px-heading')]"
            ".map(heading => heading.textContent)"
        )
        assert js(headings) == ["Every day", "Only today", "TMs"], js(headings)
        click(tile("antidote"))
        # A wish with a goal. Up and Down leave the slider, Left and Right move it.
        goals = lambda: db.get_user_data("item_wishlist_goals")  # noqa: E731
        assert text("#wishlist-btn").strip() == "Add to item wishlist"
        click("#wishlist-btn")
        wait("document.querySelector('.wish-tick') !== null")
        js("document.querySelector('#goal').focus()")
        for _ in range(3):
            press(Qt.Key.Key_Right)
        assert _wait_until(lambda: goals() == {"antidote": 3}), goals()
        press(Qt.Key.Key_Down)
        assert js("document.activeElement.id") == "goal"
        press(Qt.Key.Key_Up)
        assert js("document.activeElement.id") == "wishlist-btn"
        settle()
        assert (goals(), text("#goal-value")) == ({"antidote": 3}, "3")
        for left in (2, 1):
            click("#buy-btn")
            wait(f"document.querySelector('{tile('antidote')} .tile-note').textContent === '{left} left'")
        screenshot("limit")
        # Two clicks before Python answers still buy only the last one.
        js("document.querySelector('#buy-btn').click(); document.querySelector('#buy-btn').click()")
        wait("document.querySelector('#buy-btn').textContent.trim() === 'Sold out'")
        # The last one also reaches the goal. The slider can't be moved while it says so.
        assert text("#wishlist-btn").strip() == "Goal reached 3/3"
        js("(goal => { goal.value = 1; goal.dispatchEvent(new Event('input', {bubbles: true})); })"
           "(document.querySelector('#goal'))")
        settle()
        assert not js("document.querySelector('#toast').classList.contains('error')"), text("#toast")
        wait("document.querySelector('#wishlist-btn').textContent.trim() === 'Add to item wishlist'")
        assert goals() == {} and "antidote" not in driver.services.settings.get("gui.item_wishlist")
        assert js("document.querySelector('#buy-btn').disabled")
        assert js("document.activeElement.dataset.itemName") == "antidote"
        assert text("#det-balance") == "The shop has more tomorrow."
        assert text(tile("antidote") + " .tile-figure") == "Sold out"
        assert (cash(), owned("antidote")) == (400, 3)
        refused = window.handle_buy("antidote", False)
        assert refused == {"ok": False, "message": "Antidote is sold out until tomorrow."}
        assert window.handle_reroll()["ok"]
        assert manager.stock_left(study_day_key())["antidote"] == 0
        assert (cash(), owned("antidote")) == (300, 3)
        screenshot("sold-out")
        # A big number doesn't fit beside it in a narrow tile, which still keeps two lines.
        db.save_item(None, "antidote", 888)
        db.save_item(None, "awakening", 888)
        window.resize(840, 590)
        window.update_ui_data()
        for name, facts in (("antidote", "Sold outOwn 888"), ("awakening", "200¥3 leftOwn 888")):
            wait(f"document.querySelector('{tile(name)} .tile-facts').textContent === '{facts}'")
            assert js(f"document.querySelector('{tile(name)} .tile-facts').offsetHeight") < 25, name
        assert js(f"document.querySelector('{tile('antidote')}').classList.contains('short')")
        js("document.querySelector('.view[data-view=\"owned\"]').click()")
        assert text(tile("antidote") + " .tile-note") == ""
        assert text(tile("awakening") + " .tile-note") == "In shop"
        js("document.querySelector('.view[data-view=\"in_shop\"]').click()")
        window.resize(1180, 720)
        for name in ("antidote", "awakening"):
            db.save_item(None, name, 0)
        window.update_ui_data()

        # Nobody can use the stone: say so, and keep it.
        # The other list opens at the same category. A second click on the open
        # list leads back to everything.
        click('[data-category="heal"]')
        assert place() == ["in_shop", "heal"]
        click('.view[data-view="owned"]')
        assert place() == ["owned", "heal"] and text("#category-title") == "Healing"
        assert js("document.querySelectorAll('#items-grid .item-tile').length") == 4
        QTest.qWait(600)  # Longer than a double click
        click('.view[data-view="owned"]')
        assert place() == ["owned", "all"] and text("#category-title") == "In Your Bag"
        # Arrow keys walk through both lists in the order on the screen.
        press(Qt.Key.Key_Down)
        assert place() == ["owned", "heal"], place()
        press(Qt.Key.Key_Up)
        press(Qt.Key.Key_Up)
        assert place() == ["in_shop", "all"], place()
        press(Qt.Key.Key_Up)  # Nothing is above the first list.
        assert place() == ["in_shop", "all"], place()
        click('.view[data-view="owned"]')

        # The panel is only there for a picked item. The X, Enter on the X and Escape
        # close it. It covers the last column, so no tile moves.
        places = (
            "[...document.querySelectorAll('#items-grid section:not(.hidden) .item-tile')].map(tile => {"
            " const b = tile.getBoundingClientRect(); return [b.x, b.y, b.width].map(Math.round); })"
        )
        before = js(places)
        for leave in ("click", Qt.Key.Key_Return, Qt.Key.Key_Escape):
            click(tile("potion"))
            assert js(panel_open) and text("#det-name") == "Potion"
            assert js(places) == before, leave
            if leave == "click":
                click("#close-panel")
            else:
                js("document.querySelector('#close-panel').focus()")
                press(leave)
            assert not js(panel_open) and js(places) == before, leave
            assert not js("document.querySelector('.item-tile[aria-current=true]')")
        # The next arrow key goes on from the item, not from the first one.
        press(Qt.Key.Key_Down)
        assert js("document.activeElement.dataset.itemName") == "potion"
        press(Qt.Key.Key_Escape)
        # An arrow shows the covered column, and another one leads back. The list glides
        # there, and never stops between two columns.
        glides = "document.querySelector('#items-grid section:not(.hidden) .item-tiles').getAnimations().length"
        slid = "document.querySelector('.content-scroll').scrollLeft"
        arrows = "['left', 'right'].map(side => !document.querySelector('#slide-' + side).classList.contains('hidden'))"
        for width, height in ((840, 590), (1180, 720)):
            window.resize(width, height)
            assert _wait_until(lambda: js("[innerWidth, innerHeight]") == [width, height])
            assert js(arrows) == [False, False]
            before = js(places)
            columns = sorted({x for x, _y, _width in before})
            step = columns[1] - columns[0]
            first = lambda column: before.index([columns[column], *before[0][1:]])  # noqa: E731
            names = js(
                "[...document.querySelectorAll('#items-grid section:not(.hidden) .item-tile')]"
                ".map(tile => tile.dataset.itemName)"
            )
            click(tile(names[first(-2)]))
            assert js(places) == before and js(arrows) == [False, True], width
            js("document.querySelector('#slide-right').click()")
            assert js(glides) == 1, "The list jumps"
            wait(f"{glides} === 0")
            assert abs(js(slid) - step) <= 1 and js(arrows) == [True, False], (js(slid), step)
            screenshot(f"slid-{width}")
            click("#slide-left")
            wait(f"{glides} === 0")
            assert js(places) == before and js(arrows) == [False, True], width
            # An item in the covered column comes into sight, also with the arrow keys.
            js(f"document.querySelector({json.dumps(tile(names[first(-2)]))}).focus()")
            press(Qt.Key.Key_Right)
            assert js("document.activeElement.dataset.itemName") == names[first(-1)]
            wait(f"{glides} === 0")
            assert js(LAYOUT)["current"] and js(arrows) == [True, False], width
            press(Qt.Key.Key_Right)
            assert js("!!document.activeElement.closest('#det-actions')")
            # The keyboard never goes back to an item that the player slid out of sight.
            click("#slide-left")
            press(Qt.Key.Key_Escape)
            assert js("document.activeElement.dataset.itemName") == names[first(-1)]
            wait(f"{glides} === 0")
            assert js(LAYOUT)["current"], "The keyboard is on a covered item"
            press(Qt.Key.Key_Escape)
            wait(f"{glides} === 0")
            assert js(places) == before and js(arrows) == [False, False], width

        # Without the panel every column fits, also just before there is room for one more.
        for width in (1024, 1061, 1329, 1180):
            window.resize(width, 720)
            assert _wait_until(lambda: js("[innerWidth, innerHeight]") == [width, 720])
            ends = js(
                "[...document.querySelectorAll('#items-grid .item-tile, .search-container')]"
                ".map(e => e.getBoundingClientRect().right)"
            )
            assert max(ends) <= width - 20, (width, max(ends))

        # In a narrow window the title keeps its one line beside the panel, or the list would
        # move down, and a tile has room for "10 left".
        size = window.size()
        for width in (761, 800, 836):
            window.resize(width, 600)
            assert _wait_until(lambda: js("[innerWidth, innerHeight]") == [width, 600])
            for row in ('[data-category="other"]', '.view[data-view="in_shop"]', '.view[data-view="in_shop"]'):
                click(row)  # The shop opens at the same category. The second click shows all of it.
                before = js(places)
                js("document.querySelector('#items-grid section:not(.hidden) .item-tile')?.click()")
                assert js(places) == before, (width, row)
                if js(panel_open):
                    press(Qt.Key.Key_Escape)
            under = js(
                "[...document.querySelectorAll('.limited .tile-note')].filter(note => note.textContent.endsWith('left'))"
                ".map(note => note.offsetTop - note.previousElementSibling.offsetTop)"
            )
            assert under and not any(under), f"The number left is cut off at {width}"
            screenshot(f"shop-{width}")
            click('.view[data-view="owned"]')
        window.resize(size)
        assert _wait_until(lambda: js("innerWidth") == size.width())

        # The panel opens under the mouse and can slide the list. The second half of a
        # double click must not press what is there now or pick another item.
        js(
            "window.pressed = []; for (const id of ['buy-btn', 'use-btn', 'take-btn'])"
            " document.getElementById(id).addEventListener('click', () => pressed.push(id))"
        )
        names = js("[...document.querySelectorAll('.item-tile')].map(tile => tile.dataset.itemName)")
        for name in names:
            double_click(tile(name))
            picked = js("document.querySelector('.item-tile[aria-current=true]')?.dataset.itemName")
            assert picked == name and not js("pressed"), (name, picked, js("pressed"))
            press(Qt.Key.Key_Escape)
            wait(f"{glides} === 0")
        # The arrow keys reach the X from the actions, and lead back to the item.
        js(f"document.querySelector({json.dumps(tile('potion'))}).focus()")
        press(Qt.Key.Key_Return)
        press(Qt.Key.Key_Up)
        assert js("document.activeElement.id") == "close-panel"
        press(Qt.Key.Key_Left)
        assert js("document.activeElement.dataset.itemName") == "potion"
        click(tile("dawn-stone"))
        click("#use-btn")
        wait("document.querySelector('#picker-empty').textContent.includes('stays in your bag')")
        assert js("document.activeElement.id") == "picker-close"
        press(Qt.Key.Key_Return)
        assert closed() and owned("dawn-stone") == 1

        # Giving: cancel first, then give one to Snorlax and one to Pikachu.
        with patch.object(get_item_window().logger, "log_and_showinfo"):
            click(tile("leftovers"))
            click("#use-btn")
            wait("document.querySelectorAll('#picker-grid .item-tile').length === 3")
            # Only the shiny one asks for the shiny sprite first.
            pictures = js(
                "Object.fromEntries([...document.querySelectorAll('#picker-grid .item-tile')]"
                ".map(tile => [tile.dataset.id,"
                " tile.querySelector('img').dataset.sprite.split('front_default/')[1]]))"
            )
            assert pictures[snorlax] == "shiny/143.png", pictures
            assert pictures[pikachu] == "25.png", pictures
            # Its name is in foil, and only screen readers get the word.
            foil = "[...document.querySelectorAll('#picker-grid .px-shiny')].map(e => e.textContent)"
            assert js(foil) == ["Shiny Snorlax"], js(foil)
            assert js(foil.replace("px-shiny", "px-gift")) == ["Gift Sparky"]
            press(Qt.Key.Key_Escape)
            settle()
            assert closed() and owned("leftovers") == 2
            for holder, left in ((snorlax, 1), (pikachu, 0)):
                click(tile("leftovers"))
                click("#use-btn")
                wait(f"!!document.querySelector('[data-id=\"{holder}\"]')")
                click(f'[data-id="{holder}"]')
                assert _wait_until(lambda: owned("leftovers") == left)
                settle()
                assert owned("leftovers") == left
                assert db.get_pokemon(holder)["held_item"] == "leftovers"
                wait(f"!document.querySelector('#use-btn').classList.contains('hidden') === {json.dumps(left > 0)}")
                if left:  # Snorlax is the only holder, and its name is in foil here too.
                    wait("document.querySelector('#take-btn .px-shiny')?.textContent === 'Shiny Snorlax'")

            # Taking back: two holders open the picker, one acts at once.
            assert text("#take-btn") == "Take back ×2"
            click("#take-btn")
            wait("document.querySelectorAll('#picker-grid .item-tile').length === 2")
            click(f'[data-id="{snorlax}"]')
            assert _wait_until(lambda: owned("leftovers") == 1)
            assert not db.get_pokemon(snorlax).get("held_item")
            wait("document.querySelector('#take-btn .px-gift')?.textContent === 'Gift Sparky'")
            assert text("#use-btn") == "Give to a Pokémon ×1"
            click("#take-btn")
            assert _wait_until(lambda: owned("leftovers") == 2)
            settle()
            assert closed() and owned("leftovers") == 2

        # Using one on the active Pokémon spends one.
        main.hp = main.current_hp = 1
        db.save_main_pokemon(main.to_dict())
        with patch.object(get_item_window().logger, "log_and_showinfo"):
            click(tile("potion"))
            assert text("#det-description") == "Restores 25% of max HP (at least 20 HP)."
            click("#use-btn")
            assert _wait_until(lambda: owned("potion") == 1)
            settle()
        assert owned("potion") == 1 and main.hp > 1

        # Selling: every way out keeps the Potions and the cash.
        db.save_item(None, "potion", 4)
        driver.services.settings.set("trainer.cash", 1000)
        window.update_ui_data()
        wait("document.querySelector('#currency-value').textContent === '1,000¥'")
        wait(f"document.querySelector('{tile('potion')} .tile-figure').textContent === '×4'")
        click(tile("potion"))
        assert text("#sell-btn") == "Sell 100¥"
        chosen = "document.querySelector('#sale-marks .current').textContent"
        handle = "Number(document.querySelector('#sale-slider').value)"
        for leave in (
            lambda: click("#sale-cancel"), shade, lambda: press(Qt.Key.Key_Escape),
        ):
            click("#sell-btn")
            assert text("#sale-title") == "Sell Potion?" and js(chosen) == "1"
            assert (text("#sale-balance"), text("#sale-ok")) == ("1,100¥", "Sell 100¥")
            press(Qt.Key.Key_Right)
            leave()
            assert closed() and js("document.activeElement.id") == "sell-btn"
            settle()
            assert (cash(), owned("potion")) == (1000, 4)
            assert window.isVisible(), "Escape in the pop-up closed the window"

        # The handle follows the mouse, a short pull is enough for the next number, and it
        # goes there when the player lets go.
        click("#sell-btn")
        left, top, width = js(
            "(b => [b.x + 5, b.y + b.height / 2, b.width - 10])"
            "(document.querySelector('#sale-slider').getBoundingClientRect())"
        )
        mark = lambda number: QPoint(round(left + width * (number - 1) / 3), round(top))  # noqa: E731
        button = Qt.MouseButton.LeftButton
        for start, pull, number in ((1, 30, 2), (2, -30, 1), (1, 200, 3), (3, 12, 3)):
            QTest.mousePress(view.focusProxy(), button, pos=mark(start))
            for part in (0.3, 0.6, 1):
                QTest.mouseMove(view.focusProxy(), mark(start) + QPoint(round(pull * part), 0))
                QTest.qWait(30)
            at, now = js(handle), js(chosen)
            screenshot("sell-drag")
            QTest.mouseRelease(view.focusProxy(), button, pos=mark(start) + QPoint(pull, 0))
            QTest.qWait(80)
            assert at != start and at % 1, f"The handle stays at {at}"
            assert (now, js(chosen), js(handle)) == (str(number), str(number), number), (start, pull)
        for number in (4, 2):
            click(f"#sale-marks span:nth-child({number})")
            assert (js(chosen), js(handle)) == (str(number), number)
        press(Qt.Key.Key_Right)  # The keyboard goes on from the number.
        assert (js(chosen), js(handle)) == ("3", 3)
        assert (text("#sale-balance"), text("#sale-ok")) == ("1,300¥", "Sell 300¥")
        screenshot("sell")
        # Up does nothing, Enter goes to Sell, and Enter there sells them once.
        js("document.querySelector('#sale-slider').focus()")
        press(Qt.Key.Key_Up)
        press(Qt.Key.Key_Return)
        assert js("document.activeElement.id") == "sale-ok" and js(chosen) == "3"
        press(Qt.Key.Key_Return)
        assert _wait_until(lambda: owned("potion") == 1)
        wait("document.querySelector('#currency-value').textContent === '1,300¥'")
        settle()
        assert (cash(), owned("potion")) == (1300, 1) and text("#toast") == "Sold Potion ×3 for 300¥"
        assert js("document.activeElement.id") == "sell-btn"
        # A pop-up that opens again at once is a new sale. With one left, it asks nothing.
        js(
            "document.querySelector('#sell-btn').click(); document.querySelector('#sale-cancel').click();"
            " document.querySelector('#sell-btn').click()"
        )
        settle()
        assert not js("document.querySelector('#sale-count').getClientRects().length")
        # A review can pay out while the pop-up is open.
        driver.services.settings.set("trainer.cash", 1700)
        driver.services.reviewer.refresh_hud()
        wait("document.querySelector('#sale-balance').textContent === '1,800¥'")
        assert text("#currency-value") == "1,700¥"
        driver.services.settings.set("trainer.cash", 1300)
        driver.services.reviewer.refresh_hud()
        wait("document.querySelector('#sale-balance').textContent === '1,400¥'")
        names = js("[...document.querySelectorAll('#items-grid .item-tile')].map(tile => tile.dataset.itemName)")
        after = names[names.index("potion") + 1]
        double_click("#sale-ok")
        assert _wait_until(lambda: owned("potion") == 0)
        wait(f"!document.querySelector({json.dumps(tile('potion'))})")
        settle()
        assert cash() == 1400 and closed() and not js(panel_open)
        # Enter does nothing to the next item, and the arrow keys go on from there.
        press(Qt.Key.Key_Return)
        assert not js(panel_open)
        press(Qt.Key.Key_Right)
        assert js("document.activeElement.dataset.itemName") == after
        press(Qt.Key.Key_Escape)
        wait(f"{glides} === 0")
        # Too many for marks: a figure says how many.
        db.save_item(None, "potion", 12)
        db.add_item("shiny-charm", 1)
        window.update_ui_data()
        wait(f"!!document.querySelector({json.dumps(tile('shiny-charm'))})")
        click(tile("potion"))
        click("#sell-btn")
        press(Qt.Key.Key_End)
        assert text("#sale-value") == "12/12" and text("#sale-ok") == "Sell 1,200¥"
        assert js("document.querySelector('#sale-marks').hidden")
        # The bag can change under the pop-up. It never offers more than there is.
        db.save_item(None, "potion", 5)
        window.update_ui_data()
        wait("document.querySelector('#sale-ok').textContent === 'Sell 500¥'")
        assert js(chosen) == "5" and js(handle) == 5 and text("#sale-value") == ""
        db.save_item(None, "potion", 0)
        window.update_ui_data()
        wait("!document.querySelector('dialog[open]')")
        db.save_item(None, "potion", 1)
        window.update_ui_data()
        wait(f"!!document.querySelector({json.dumps(tile('potion'))})")
        # Neither a Shiny Charm nor a TM can be sold, and nothing is sold from the shop.
        for name, note in (
            ("shiny-charm", ""), ("swordsdance", "You keep a TM after using it. Use it in the Pokémon PC."),
        ):
            click(tile(name))
            assert text("#det-note") == note, name
            assert text("#sell-btn").strip() == "Can't be sold", name
            click("#sell-btn")
            assert closed() and js("document.querySelector('#sell-btn').disabled"), name
            screenshot(f"no-sale-{name}")
        click('.view[data-view="in_shop"]')
        click(tile("poke-ball"))  # One is in the bag, too.
        assert owned("poke-ball") and not js("document.querySelector('#sell-btn').getClientRects().length")
        click('.view[data-view="owned"]')
        for name, quantity in (("potion", 1), ("shiny-charm", 0)):
            db.save_item(None, name, quantity)
        window.update_ui_data()
        wait(f"!document.querySelector({json.dumps(tile('shiny-charm'))})")
        press(Qt.Key.Key_Escape)  # The intro below would open for a ball that is still picked.
        wait(f"{glides} === 0")
        assert not js(panel_open)

        # Poké Balls: the panel compares the ones in the bag, says why a throw has to
        # wait, and follows the battle while the page is open.
        def odds():
            """Name, chance and outline of each row, and the picked one."""
            return js(
                "[...document.querySelectorAll('#catch-odds:not(.hidden) #ball-list button')].map(r =>"
                " [r.querySelector('.ball-name').textContent, r.querySelector('b').textContent,"
                " r.querySelector('.reach').style.getPropertyValue('--reach'), r.classList.contains('chosen')])"
            )

        from harness.fixtures import set_enemy

        wild = set_enemy(driver.services, driver.events, {"species": "Magikarp", "level": 5})
        with patch("Ankimon.pyobj.item_window.has_live_encounter", return_value=True):
            db.add_item("great-ball", 3)
            window.update_ui_data()
            wait(
                f"document.querySelector({json.dumps(tile('great-ball') + ' .tile-figure')})"
                "?.textContent === '×3'"
            )
            double_click(tile("great-ball"))  # The second half must not close the intro.
            assert text("#wild p") == "Chance to catch Magikarp"
            assert odds() == [
                ["Ultra Ball", "95%", "95%", False], ["Great Ball", "87%", "92%", True],
                ["Poke Ball", "43%", "73.6%", False],
            ], odds()
            # The first time, an arrow points at the hollow part of a bar. It covers the
            # Throw button, so a click or Enter on it only closes it.
            intro = "document.querySelector('#odds-intro').getClientRects().length > 0"
            wait(intro)
            screenshot("ball-intro")
            assert js(
                "(() => { const arrow = document.querySelector('#odds-intro svg').getBoundingClientRect();"
                " const bar = document.querySelector('#ball-list button:last-child .reach').getBoundingClientRect();"
                " const at = (arrow.x + arrow.width / 2 - bar.x) / bar.width * 100;"
                " const p = document.querySelector('#odds-intro p').getBoundingClientRect();"
                " return at > 43 && at < 73 && arrow.y >= bar.bottom && p.right <= innerWidth && p.bottom <= innerHeight; })()"
            )
            click("#odds-intro p")
            settle()
            assert not js(intro) and owned("great-ball") == 3
            js("document.querySelector('#use-btn').blur()")
            click("#ball-list button:last-child")
            assert text("#det-name") == "Poke Ball" and odds()[2][3]
            assert not js(intro)
            press(Qt.Key.Key_Up)
            press(Qt.Key.Key_Return)
            assert text("#det-name") == "Great Ball" and odds()[1][3]
            assert text("#use-btn") == "Throw at wild Pokémon ×3"
            screenshot("ball")
            size = window.size()
            for height in (590, 626, 700):
                window.resize(840, height)
                assert _wait_until(lambda: js("[innerWidth, innerHeight]") == [840, height])
                screenshot(f"ball-{height}")
                assert js("(p => p.scrollHeight - p.clientHeight)(document.querySelector('#item-panel'))") == 0, height
            window.resize(size)
            assert _wait_until(lambda: js("innerWidth") == size.width())
            with patch("Ankimon.pyobj.item_window.random.random", return_value=0.999):
                click("#use-btn")
                wait("document.querySelector('#use-btn').disabled")
            assert text("#toast") == "Magikarp broke free!"
            assert odds()[1][1] == "87%" and owned("great-ball") == 2
            assert "one ball each turn" in text("#det-note")
            screenshot("ball-wait")
            wild.ball_thrown, wild.hp = False, wild.max_hp // 2  # As after a battle turn
            driver.services.reviewer.refresh_hud()
            wait("!document.querySelector('#use-btn').disabled")
            assert [row[1] for row in odds()] == ["95%", "92%", "61%"] and text("#det-note") == ""
            assert js("document.querySelector('[aria-current=\"true\"].item-tile').dataset.itemName") == "great-ball"
            # With many kinds it shows the best five, and always the picked one.
            for name in ("master-ball", "quick-ball", "net-ball", "heal-ball"):
                db.add_item(name, 1)
            window.update_ui_data()
            wait(f"!!document.querySelector({json.dumps(tile('heal-ball'))})")
            click(tile("heal-ball"))
            assert len(odds()) == 5 and odds()[4][0] == "Heal Ball" and odds()[4][3], odds()
            assert "Master Ball" not in [row[0] for row in odds()]
            screenshot("balls")
            # The Throw button stays in view in a small window, whatever the list needs.
            size = window.size()
            for width, height in ((840, 640), (420, 640)):
                window.resize(width, height)
                wait(f"innerWidth === {width} && innerHeight <= {height}")
                screenshot(f"balls-{width}")
                assert js(
                    "(() => { const b = document.querySelector('#use-btn').getBoundingClientRect();"
                    " return b.height > 0 && b.top >= 0 && b.bottom <= innerHeight; })()"
                ), f"Throw is out of view at {width}x{height}"
            window.resize(size)
            wait(f"innerWidth === {size.width()}")
            for name in ("master-ball", "quick-ball", "net-ball", "heal-ball"):
                db.consume_item(name)
            window.update_ui_data()
            # The page draws the shorter list once its pictures are there. That moves the tiles.
            wait(f"!document.querySelector({json.dumps(tile('heal-ball'))})")
            click(tile("great-ball"))
            assert text("#det-name") == "Great Ball"
            # A throw from the reviewer's list counts here too, also under the shop.
            with patch("Ankimon.pyobj.item_window.random.random", return_value=0.999):
                assert window.item_window.dispatch_use("great-ball", from_reviewer=True)["ok"]
            wait("document.querySelector('#use-btn').disabled")
            assert text("#use-btn") == "Throw at wild Pokémon ×1"
            db.add_item("poke-ball", 1)
            window.update_ui_data()
            click('.view[data-view="in_shop"]')
            click(tile("poke-ball"))
            assert text("#buy-btn") == "Buy 200¥" and js("document.querySelector('#use-btn').disabled")
            assert "one ball each turn" in text("#det-note")
            assert text(tile("poke-ball") + " .tile-note") == "10 left"
            # An item from a review can reach the goal of its wish while the page is open.
            settings = driver.services.settings
            for name in ("poke-ball", "burn-heal"):
                click(tile(name))
                settings.set("gui.item_wishlist", [name])
                goal = owned(name) + 1
                db.set_user_data("item_wishlist_goals", {name: goal})
                window.update_ui_data()
                wait(f"document.querySelector('#wishlist-btn').textContent.includes('{goal - 1}/{goal}')")
                screenshot(f"wish-{name}")
                give_item(name)
                assert settings.get("gui.item_wishlist") == []
                driver.services.reviewer.refresh_hud()
                wait(f"document.querySelector('#wishlist-btn').textContent.includes('Goal reached {goal}/{goal}')")
                wait("document.querySelector('#wishlist-btn').textContent.trim() === 'Add to item wishlist'")
            db.consume_item("burn-heal")
            click('.view[data-view="owned"]')

        # Search covers names with and without spaces, and counts each category.
        db.save_item(None, "swordsdance", 1, category_id=37)
        window.update_ui_data()
        for query in ("swords dance", "swordsdance"):
            js(
                f"(() => {{ const s = document.querySelector('#shop-search'); s.value = '{query}';"
                " s.dispatchEvent(new Event('input', {bubbles: true})); })()"
            )
            wait("document.querySelectorAll('#items-grid .item-tile').length === 1")
            assert text('[data-category="tm"] .count') == "1"
            assert text('[data-category="heal"] .count') == "0"
        js("document.querySelector('#shop-search').focus()")
        press(Qt.Key.Key_Escape)
        wait("document.querySelectorAll('#items-grid .item-tile').length > 1")

        # Every size keeps the selected tile, its panel and Buy in view, and the
        # mouse and keyboard reach the same things.
        db.set_user_data("todays_shop", stock)
        window.handle_set_skip_reroll_confirm(False)
        window.update_ui_data()

        def inside(selector):
            return js(
                f"(() => {{ const b = document.querySelector({json.dumps(selector)}).getBoundingClientRect();"
                " return b.width > 0 && b.left >= 0 && b.top >= 0 && b.right <= innerWidth"
                " && b.bottom <= innerHeight; })()"
            )

        def open_list(view, category="all"):
            """Use the sidebar, or the menu that replaces it in a narrow window."""
            if js("innerWidth") <= 760:
                assert inside("#category-select")
                js(
                    "(() => { const s = document.querySelector('#category-select');"
                    f" s.value = '{view} {category}'; s.dispatchEvent(new Event('change')); }})()"
                )
            else:
                if place() != [view, "all"]:
                    click(f'.view[data-view="{view}"]')
                if place() != [view, "all"]:
                    QTest.qWait(600)  # Longer than a double click
                    click(f'.view[data-view="{view}"]')
                if category != "all":
                    click(f'[data-category="{category}"]')
            assert place() == [view, category], place()

        open_list("in_shop")
        for show in (True, False):
            window._apply_sprite_visibility(show)
            for width, height in SIZES:
                window.resize(width, height)
                assert _wait_until(lambda: js("[innerWidth, innerHeight]") == [width, height])
                js("document.querySelector('.item-tile').click()")
                js(f"document.querySelector({json.dumps(tile('swordsdance'))}).click()")
                current = js(LAYOUT)["current"]  # The long names below move the tiles.
                # Some translated names are one long word.
                js(
                    "for (const name of document.querySelectorAll('#items-grid .tile-name'))"
                    " if (!name.closest('[aria-current=\"true\"]')) name.textContent = 'Riesenbambussprossen';"
                )
                QTest.qWait(60)
                assert js(
                    "[...document.querySelectorAll('#items-grid .item-tiles')]"
                    ".every(grid => grid.scrollWidth <= grid.clientWidth)"
                ), (width, height, show, "a name makes the list wider")
                layout = {**js(LAYOUT), "current": current}
                fits = {"sideways": False, "panel": True, "buy": True, "tiles": True, "current": True}
                assert layout == fits, (width, height, show, layout)
                window.update_ui_data()  # Puts the names back
                wait("document.querySelector('.tile-name').textContent !== 'Riesenbambussprossen'")
                screenshot(f"{width}{'' if show else '-no-sprites'}")

                # The same item stays in view when the other list has it further down.
                click(tile("thunder-stone"))
                open_list("owned")
                assert text("#det-name") == "Thunder Stone"
                assert js(LAYOUT)["current"], (width, height, show)
                js("document.querySelector('#shop-search').focus()")
                press(Qt.Key.Key_Down)  # From search to the tile, then to its action
                press(Qt.Key.Key_Return)
                assert js("document.activeElement.id") == "use-btn"
                press(Qt.Key.Key_Return)
                wait("document.querySelectorAll('#picker-grid .item-tile').length === 1")
                assert inside("#picker-search") and inside("#picker-close"), (width, height)
                press(Qt.Key.Key_Down)
                assert js("document.activeElement.dataset.id") == pikachu
                press(Qt.Key.Key_Up)
                assert js("document.activeElement.id") == "picker-search"
                press(Qt.Key.Key_Up)
                assert js("document.activeElement.id") == "picker-close"
                press(Qt.Key.Key_Return)
                assert closed() and owned("thunder-stone") == 3

                open_list("in_shop")
                click("#reroll-btn")
                assert inside("#confirm-ok") and inside("#confirm-cancel"), (width, height)
                press(Qt.Key.Key_Left)
                assert js("document.activeElement.id") == "confirm-cancel"
                press(Qt.Key.Key_Return)
                assert closed() and db.get_user_data("todays_shop") == stock

                open_list("in_shop", "fossil")
                names = "[...document.querySelectorAll('#items-grid .tile-name')].map(e => e.textContent)"
                assert js(names) == ["Plume Fossil"], js(names)
                open_list("in_shop")

        # At this width the word beside a price used to break: "Owne" and "d".
        window._apply_sprite_visibility(True)
        window.resize(1204, 720)
        assert _wait_until(lambda: js("[innerWidth, innerHeight]") == [1204, 720])
        press(Qt.Key.Key_Escape)
        assert not js(panel_open) and text(tile("swordsdance") + " .tile-note") == "Owned"
        assert js("[...document.querySelectorAll('.tile-note')].every(note => note.offsetHeight < 30)")

        assert not [event for event in driver.drain_events() if event["type"] == "error"]
        print(
            "probe_real_items_screen: OK (one purchase, sale, reroll, gift, return and potion for each"
            " action; cancelling keeps everything; mouse and keys in six window layouts)"
        )
        return True
    finally:
        window.close()
        for each in window._views.values():
            each.page().setWebChannel(None)
            each.setParent(None)
            each.deleteLater()
        driver.env.app.processEvents()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


if __name__ == "__main__":
    run_proof()
