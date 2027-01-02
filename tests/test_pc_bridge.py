"""The ``pc`` bridge between the Pokémon PC page and Python (#1359)."""

import json
import re
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import MagicMock

import pytest

pytest.importorskip("PyQt6")

from Ankimon.ankimon_pc_web import pc_bridge
from Ankimon.ankimon_pc_web.pc_data import GONE, PcData
from Ankimon.ankimon_profile_web.profile_data import MAX_TEAM_SIZE, ProfileData
from Ankimon.pyobj.database_manager import AnkimonDB
from Ankimon.services import services

ADDON = Path(__file__).resolve().parents[1] / "src" / "Ankimon"
SIX = ("hp", "atk", "def", "spa", "spd", "spe")


@pytest.fixture
def pc(qtbot, tmp_path, monkeypatch):
    """The bridge of a window that only counts how often it fills the page."""
    db = AnkimonDB(db_path=tmp_path / "pc.db")
    values = {
        "gui.show_sprites_across_ankimon": True,
        "trainer.xp_share": None,
        "trainer.xp_share_mode": "classic",
    }
    fake_settings = SimpleNamespace(get=values.get, set=values.__setitem__)
    monkeypatch.setattr(services, "db", db)
    monkeypatch.setattr(services, "settings", fake_settings)
    for name in ("logger", "ui", "translator", "reviewer"):
        monkeypatch.setattr(services, name, MagicMock())
    monkeypatch.setattr(services, "test_window", None)
    window = SimpleNamespace(
        pc_data=PcData(),
        profile_data=ProfileData(ADDON, None, fake_settings, MagicMock()),
        pending_pc_pokemon=None,
        push_screen_data=MagicMock(),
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
    page = (ADDON / "ankimon_pc_web" / "pc.js").read_text(encoding="utf-8")
    shell = (ADDON / "ankimon_items_web" / "shop_obj.py").read_text(encoding="utf-8")
    bridge = (ADDON / "ankimon_pc_web" / "pc_bridge.py").read_text(encoding="utf-8")

    slots = set(re.findall(r"@pyqtSlot\([^\n]*\)\n    def (\w+)\(", bridge))
    called = set(re.findall(r"\b(?:call\(|(?:act|ask)\([\w.]+, )'(\w+)'", page))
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
        bridge.setTeamMember("active", True),
        bridge.setXpShare("active", True),
        bridge.rename("active", "Name"),
        bridge.giveItem("active", "leftovers"),
        bridge.takeItem("active"),
        bridge.makeActive("active"),
        bridge.release("active"),
        bridge.trade("active"),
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


def test_team_commands_save_like_the_team_screen(pc):
    bridge, settings = pc.bridge, pc.window.profile_data.settings_obj
    answer = bridge.setTeamMember("riolu", True)
    assert (answer["ok"], answer["message"]) == (True, "Riolu is added to your team!")
    assert [row["individual_id"] for row in pc.db.get_team()] == ["riolu"]
    assert answer["details"]["in_team"] is True

    answer = bridge.setTeamMember("riolu", False)
    assert answer["ok"] and answer["message"] == "Riolu is removed from your team"
    assert pc.db.get_team() == []

    answer = bridge.setXpShare("riolu", True)
    assert (
        answer["ok"],
        answer["message"],
        answer["details"]["xp_share"],
    ) == (True, "Riolu now holds XP Share!", True)
    assert settings.get("trainer.xp_share") == "riolu"

    answer = bridge.setXpShare("riolu", False)
    assert (
        answer["message"],
        answer["details"]["xp_share"],
    ) == ("Riolu no longer holds XP Share", False)
    assert not settings.get("trainer.xp_share")


def test_the_team_refuses_a_full_one(pc):
    for key in ("a", "b", "c", "d", "e", "f"):
        pc.db.save_pokemon({"individual_id": key, "id": 133, "name": "eevee", "level": 5})
        assert pc.bridge.setTeamMember(key, True)["ok"]
    answer = pc.bridge.setTeamMember("riolu", True)
    assert not answer["ok"] and "full" in answer["message"]
    assert len(pc.db.get_team()) == MAX_TEAM_SIZE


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


def test_trade_opens_its_window_after_the_answer(pc, monkeypatch):
    opened = MagicMock()
    _module(monkeypatch, "Ankimon.pyobj.pokemon_trade", PokemonTrade=opened)
    answer = pc.bridge.trade("active")
    assert answer["ok"] is False and "can't trade it" in answer["message"]
    assert pc.bridge.trade("riolu")["ok"] is True
    opened.assert_not_called()
    pc.wait(20)
    opened.assert_called_once()
    assert opened.call_args.args[:3] == ("riolu", 447, 9)
    assert opened.call_args.kwargs["parent_window"] is pc.window

    # The page then shows the Pokémon that came for it.
    refresh = opened.call_args.args[11]
    pc.db.replace_pokemon(
        {**pc.db.get_pokemon("riolu"), "individual_id": "new"}, "riolu"
    )
    refresh()
    assert pc.window.pending_pc_pokemon == "new"
    pc.window.push_screen_data.assert_called_once_with()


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
    problem = RuntimeError("deleted")
    trade = MagicMock(side_effect=problem)
    _module(monkeypatch, "Ankimon.pyobj.pokemon_trade", PokemonTrade=trade)
    assert pc.bridge.trade("riolu")["ok"] is True
    pc.wait(20)
    services.ui.report_error.assert_called_once()
    assert services.ui.report_error.call_args.args[0] is problem
