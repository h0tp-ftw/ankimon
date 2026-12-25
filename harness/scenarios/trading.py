"""Tier-2 scenario: trade a Pokemon through the real trade web window.

It opens the window the PC's Trade button opens, drives the bridge behind the
page the way a player's clicks would (preview their code, generate the
passwords, confirm) and finishes a real trade in the save. With QtWebEngine
installed it also takes a screenshot of the page.

Requires the Tier-2 env:
    source .tier2/env.sh
    python -m harness.scenarios.trading
"""

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from harness import screenshot
from harness.real_driver import RealDriver

try:
    # Sets Chromium up and imports it before there is a QApplication.
    from harness.checks.probe_real_webengine import _run_javascript, _wait_until
except ImportError:
    _run_javascript = _wait_until = None  # Not installed: the page stays empty.

THEIR_CODE = "-200,133,30,0,0,0,0,0,0,0,0,31,31,31,31,31,31,12,33,39,45,98"


def _screenshot(window, path):
    """The trade window with both stages filled."""
    from PyQt6.QtTest import QTest

    view = window._view
    name = "document.getElementById('your-name').textContent"
    assert _wait_until(lambda: _run_javascript(view.page(), name)), (
        "the trade page did not show the Pokemon"
    )
    QTest.qWait(300)  # Chromium paints a moment later.
    return screenshot.grab(window.trade_window, path)


def run(verbose: bool = True, shots_dir=None):
    shots = pathlib.Path(shots_dir) if shots_dir else (
        pathlib.Path(__file__).resolve().parents[2] / ".tier2" / "shots"
    )

    d = RealDriver(webengine=_run_javascript is not None, settings_overrides={
        "battle.automatic_battle": 0,
        "audio.sounds": False,
        "audio.sound_effects": False,
    })
    s = d.services

    # --- catch the Pokemon that goes away ---
    from harness.fixtures import set_enemy

    set_enemy(s, d.events, {
        "species": "Pikachu", "level": 20, "hp": 0,
        "moves": ["thundershock", "growl", "quickattack"],
    })
    owned = {p["individual_id"] for p in s.db.get_all_pokemon()}
    d.catch()
    caught = [p for p in s.db.get_all_pokemon() if p["individual_id"] not in owned]
    assert len(caught) == 1, "couldn't catch a Pokemon to trade"
    record = caught[0]
    iid = record["individual_id"]

    # --- open the window, as the PC's Trade button does, and drive it ---
    from Ankimon.dialog_boxes.trading import trading, trading_bridge

    # The window opens modally; the scenario plays it like a page instead.
    trading_bridge.TradeWindow.exec = lambda self: self.show()
    trade = trading.PokemonTrade(
        record["name"],
        record["id"],
        record["level"],
        record["ability"],
        record["iv"],
        record["ev"],
        record["gender"],
        record["attacks"],
        iid,
        record.get("shiny", False),
        s.logger,
        lambda: None,
        nature=record.get("nature") or "serious",
    )
    window = trade.trade_window
    assert isinstance(window, trading_bridge.TradeWindow)
    bridge = window._bridge

    assert bridge.getTrade()["name"], "the page did not get its Pokemon"
    preview = bridge.previewTheirCode(THEIR_CODE)
    assert preview["ok"] and preview["display_name"] == "Eevee", preview
    passwords = bridge.generatePasswords(THEIR_CODE, False)
    assert passwords["ok"], passwords
    confirm = bridge.performTrade(trade._their_password_part)
    assert confirm["ok"] and "Are you sure" in confirm["confirm"], confirm
    assert bridge.doTrade()["ok"]

    saved = {p["name"] for p in s.db.get_all_pokemon()}
    assert "Eevee" in saved and record["name"] not in saved, saved
    assert not [e for e in d.drain_events() if e["type"] == "error"]

    shot = _screenshot(window, shots / "trading.png") if _run_javascript else None
    window.close()
    if verbose:
        print(f"traded: {record['name']} ({iid[:8]}) for Eevee")
        print(f"  screenshot  : {shot or 'none, QtWebEngine is not installed'}")
    return {"traded_away": record["name"], "received": "Eevee", "trading_png": shot}


if __name__ == "__main__":
    print("trading: OK", run())
