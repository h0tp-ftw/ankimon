"""The ``pc`` bridge between the Pokémon PC page and Python (#1359)."""

import json
import re
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import MagicMock

import pytest

pytest.importorskip("PyQt6")

from PyQt6.QtCore import QByteArray
from PyQt6.QtGui import QColor, QImage
from PyQt6.QtWidgets import QApplication

from Ankimon.ankimon_pc_web import pc_bridge
from Ankimon.ankimon_pc_web.pc_data import GONE, PcData
from Ankimon.functions.trading import passwords, read_code
from Ankimon.pyobj.database_manager import AnkimonDB
from Ankimon.services import services

ADDON = Path(__file__).resolve().parents[1] / "src" / "Ankimon"
SIX = ("hp", "atk", "def", "spa", "spd", "spe")


@pytest.fixture
def pc(qtbot, tmp_path, monkeypatch):
    """The bridge of a window that only counts how often it fills the page."""
    db = AnkimonDB(db_path=tmp_path / "pc.db")
    settings = {"gui.show_sprites_across_ankimon": True}
    monkeypatch.setattr(services, "db", db)
    monkeypatch.setattr(services, "settings", settings)
    for name in ("logger", "ui", "translator", "reviewer"):
        monkeypatch.setattr(services, name, MagicMock())
    monkeypatch.setattr(services, "test_window", None)
    window = SimpleNamespace(
        pc_data=PcData(), pending_pc_pokemon=None, push_screen_data=MagicMock()
    )
    for key, species, fields in (
        ("active", "pikachu", {"id": 25}),
        ("riolu", "riolu", {"id": 447, "friendship": 160, "level": 9}),
    ):
        record = {
            "individual_id": key,
            "name": species,
            "level": 20,
            "ability": "Static",
            "type": ["Normal"],
            "iv": dict.fromkeys(SIX, 15),
            "ev": dict.fromkeys(SIX, 0),
            "attacks": ["tackle"],
            "gender": "M",
            "nature": "hardy",
            **fields,
        }
        (db.save_main_pokemon if key == "active" else db.save_pokemon)(record)
    monkeypatch.setattr(
        services, "main_pokemon", SimpleNamespace(individual_id="active")
    )
    yield SimpleNamespace(
        bridge=pc_bridge.PcBridge(window), window=window, db=db, wait=qtbot.wait
    )
    db.close()


def _module(monkeypatch, name, **contents):
    module = ModuleType(name)
    vars(module).update(contents)
    monkeypatch.setitem(sys.modules, name, module)


def test_the_page_calls_only_slots_that_exist():
    """A renamed slot or function fails silently in the web view."""
    page, trade = (
        (ADDON / "ankimon_pc_web" / name).read_text(encoding="utf-8")
        for name in ("pc.js", "trade.js")
    )
    shell = (ADDON / "ankimon_items_web" / "shop_obj.py").read_text(encoding="utf-8")
    bridge = (ADDON / "ankimon_pc_web" / "pc_bridge.py").read_text(encoding="utf-8")

    slots = set(re.findall(r"@pyqtSlot\([^\n]*\)\n    def (\w+)\(", bridge))
    called = set(
        re.findall(r"\b(?:call\(|(?:act|ask)\([\w.]+, )'(\w+)'", page + trade)
    )
    called |= set(re.findall(r"\bask\('(\w+)'", trade))
    assert called and called == slots
    pushed = {"initializePc", "liveRefreshPc", "refreshPcSprites"}
    assert pushed == set(re.findall(r"window\.(\w+Pc\w*)\(", shell))
    assert pushed == set(re.findall(r"window\.(\w+Pc\w*) =", page))


def test_every_slot_answers_even_without_a_save(pc, monkeypatch):
    monkeypatch.setattr(services, "db", None)
    bridge = pc.bridge
    for answer in (
        bridge.getBox("{}"),
        bridge.getDetails("active"),
        bridge.getMoveChoices("active"),
        bridge.getItemChoices(),
        bridge.teachMove("active", 0, "tackle", "[]"),
        bridge.forgetMove("active", 0, "[]"),
        bridge.lockMove("active", "tackle", True),
        bridge.takeBack("active", "[]"),
        bridge.setFavorite("active", True),
        bridge.rename("active", "Name"),
        bridge.giveItem("active", "leftovers"),
        bridge.takeItem("active"),
        bridge.makeActive("active"),
        bridge.release("active"),
        bridge.openTrade("active"),
        bridge.copyForTrade("active", "code"),
        bridge.pasteForTrade("active", "a code"),
        bridge.renewTrade("active"),
        bridge.finishTrade("active", ""),
        bridge.evolve("active", 26),
    ):
        assert answer["ok"] is False and answer["message"]
    assert bridge.getClock()["time"]


def test_slots_reach_the_save(pc):
    box = pc.bridge.getBox(json.dumps({"search": "riolu"}))
    assert [mon["id"] for mon in box["pokemon"]] == ["riolu"]
    pc.bridge.setFavorite("riolu", True)
    pc.bridge.lockMove("riolu", "tackle", True)
    saved = pc.db.get_pokemon("riolu")
    assert saved["is_favorite"] is True and saved["locked_moves"] == ["tackle"]


def test_the_page_can_open_the_discord(pc, monkeypatch):
    browser = MagicMock(side_effect=[True, False])
    monkeypatch.setattr(pc_bridge.QDesktopServices, "openUrl", browser)
    assert pc.bridge.openDiscord() == {"ok": True}
    assert browser.call_args.args[0].toString() == "https://discord.gg/p7hNh2YjUt"
    answer = pc.bridge.openDiscord()
    assert not answer["ok"] and "discord.gg/p7hNh2YjUt" in answer["message"]


def test_the_page_can_save_its_switch(pc, monkeypatch):
    saved = {}
    settings = SimpleNamespace(get=saved.get, set=saved.__setitem__)
    monkeypatch.setattr(services, "settings", settings)
    assert pc.bridge.getBox("{}")["still"] is False
    assert pc.bridge.disableAnimations(True) == {"ok": True}
    assert saved == {"gui.pc_disable_animations": True}
    assert pc.bridge.getBox("{}")["still"] is True


@pytest.mark.parametrize("ok", [True, False])
def test_make_active_answers_with_the_result(pc, monkeypatch, ok):
    switch = MagicMock(return_value={"ok": ok, "message": "Said once."})
    _module(monkeypatch, "Ankimon.pyobj.collection_dialog", MainPokemon=switch)
    answer = pc.bridge.makeActive("riolu")
    assert (answer["ok"], answer["message"]) == (ok, "Said once.")
    assert answer["details"]["id"] == "riolu"
    record, main, *_rest, test_window = switch.call_args.args
    assert record["individual_id"] == "riolu" and main is services.main_pokemon
    assert test_window is None
    services.logger.log_and_showinfo.assert_not_called()
    assert pc.bridge.makeActive("gone")["message"] == GONE


def test_a_trade_goes_through_the_clipboard(pc):
    clipboard = QApplication.clipboard()
    assert "can't trade it" in pc.bridge.openTrade("active")["message"]
    assert pc.bridge.openTrade("riolu")["ok"] is True
    assert pc.bridge.copyForTrade("riolu", "code")["ok"] is True
    mine = clipboard.text()
    assert mine.startswith("-200,447,9,")
    # The page never gets anything else that the player has copied.
    clipboard.setText("my secret")
    answer = pc.bridge.pasteForTrade("riolu", "")
    assert answer["ok"] is False and "secret" not in str(answer)

    theirs = "-200,143,30,0,0,0,0,0,0,0,0,31,31,31,31,31,31,12,33"
    clipboard.setText(f"here: {theirs}")
    assert pc.bridge.pasteForTrade("riolu", "")["theirs"]["name"] == "Snorlax"
    own, needed = passwords(read_code(mine), read_code(theirs))
    assert pc.bridge.copyForTrade("riolu", "password")["ok"] is True
    assert clipboard.text() == own
    offer = pc.bridge.pasteForTrade("riolu", needed)["offer"]
    answer = pc.bridge.finishTrade("riolu", offer)
    assert answer["ok"] is True and pc.db.get_pokemon("riolu") is None
    assert pc.db.get_pokemon(answer["new"])["id"] == 143


def test_a_show_gets_pictures_that_it_can_read(pc, tmp_path, monkeypatch):
    """A page can't read the pixels of a file, so it gets sprites as data URLs."""
    folder = tmp_path / "sprites" / "front_default"
    folder.mkdir(parents=True)
    image = QImage(4, 3, QImage.Format.Format_ARGB32)
    image.fill(QColor("red"))
    assert image.save(str(folder / "1.png"))
    monkeypatch.setattr(pc_bridge, "user_path", tmp_path)
    url = pc_bridge.first_picture("../user_files/sprites/front_default/1.png")
    read = QImage.fromData(QByteArray.fromBase64(url.split(",")[1].encode()))
    assert url.startswith("data:image/png;base64,") and read.size() == image.size()
    for other in ("", None, "../../secret.png", "../user_files/sprites/../../secret.png"):
        assert pc_bridge.first_picture(other) == ""
    assert pc.bridge.spriteOf(99999) == ""


def test_evolve_asks_only_when_it_is_ready(pc, monkeypatch):
    monkeypatch.setattr(
        "Ankimon.functions.friendship_evolution.get_time_of_day", lambda now=None: "day"
    )
    window = MagicMock()
    _module(monkeypatch, "Ankimon.singletons", get_evo_window=lambda: window)
    assert "can't evolve" in pc.bridge.evolve("active", 26)["message"]
    assert pc.bridge.evolve("riolu", 448)["ok"] is True
    window.ask_pokemon_evo.assert_not_called()
    pc.wait(20)
    window.ask_pokemon_evo.assert_called_once_with("riolu", 447, 448, item_name=None)


def test_evolve_names_the_item_that_it_uses_up(pc, monkeypatch):
    window = MagicMock()
    _module(monkeypatch, "Ankimon.singletons", get_evo_window=lambda: window)
    pc.db.add_item("thunder-stone", 1)
    assert pc.bridge.evolve("active", 26)["ok"] is True
    pc.wait(20)
    window.ask_pokemon_evo.assert_called_once_with(
        "active", 25, 26, item_name="thunder-stone"
    )
    # Only a yes in that window takes it away.
    assert pc.db.get_item("thunder-stone")["quantity"] == 1


def test_a_window_that_fails_to_open_is_reported(pc, monkeypatch):
    monkeypatch.setattr(
        "Ankimon.functions.friendship_evolution.get_time_of_day", lambda now=None: "day"
    )
    problem = RuntimeError("deleted")
    window = MagicMock(side_effect=problem)
    _module(monkeypatch, "Ankimon.singletons", get_evo_window=window)
    assert pc.bridge.evolve("riolu", 448)["ok"] is True
    pc.wait(20)
    services.ui.report_error.assert_called_once()
    assert services.ui.report_error.call_args.args[0] is problem
