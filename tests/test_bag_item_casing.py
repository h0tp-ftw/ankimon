"""Exercise the native bag and shared item actions with case-sensitive SQLite keys."""

from functools import partial
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import patch

import pytest


@pytest.mark.tier2
def test_mixed_case_bag_actions(tmp_path):
    # Run outside the suite's Qt and Anki mocks.
    result = subprocess.run(
        [sys.executable, __file__, str(tmp_path)],
        cwd=Path(__file__).resolve().parents[1],
        env={**os.environ, "QT_QPA_PLATFORM": "offscreen"},
        capture_output=True,
        text=True,
        timeout=60,
    )
    if result.returncode == 77:
        pytest.skip("Requires PyQt6")
    assert result.returncode == 0, result.stdout + result.stderr


def _exercise_bag(profile):
    try:
        import PyQt6.QtWidgets  # noqa: F401
    except ImportError:
        sys.exit(77)

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from harness.real_driver import RealDriver

    driver = RealDriver(
        user_path=profile,
        first_encounter=False,
        settings_overrides={
            "gui.show_sprites_across_ankimon": False,
            "audio.sounds": False,
            "audio.sound_effects": False,
            "misc.active_region": "Kanto",
        },
    )
    from Ankimon import singletons

    db = driver.services.db
    bag = singletons.get_item_window()
    _check_evolution(driver, bag, db, singletons)
    _check_consumables(driver, bag, db)
    _check_fossil_halves(driver, bag, db)
    _check_rotom_catalog(driver, bag, db)
    _check_held_item(driver.services.main_pokemon, bag, db)
    _check_battle_equipment(driver, bag, db)
    _check_status_cures(driver, bag, db)


def _check_evolution(driver, bag, db, singletons):
    from PyQt6.QtCore import QEvent
    from PyQt6.QtWidgets import QInputDialog, QPushButton
    from harness.fixtures import build_pokemon

    scyther = build_pokemon({"species": "Scyther", "level": 10, "moves": ["Tackle"]})
    assert db.save_pokemon(scyther.to_dict())
    assert db.add_item("Black-Augurite", 2)
    assert db.add_item("Potion", 1)
    assert db.add_item("Helix-Fossil", 1)

    def filter_button(category, text):
        bag.category.setCurrentText(category)
        driver.env.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        driver.env.app.processEvents()
        assert bag.contentLayout.count() == 1, category
        card = bag.contentLayout.itemAt(0).widget()
        return next(
            b for b in card.findChildren(QPushButton) if b.text().startswith(text)
        )

    bag.show()
    filter_button("Fossils", "Evolve Fossil")
    filter_button("Heal", "Heal Mainpokemon")
    evolve = filter_button("Evolution Items", "Evolve Pokemon")
    # Introduce another stack after rendering. Only the selected one may change.
    assert db.add_item("black-augurite", 3)
    label = next(
        label
        for label, iid, _ in bag._load_pokemon_choices()
        if iid == scyther.individual_id
    )
    with patch.object(QInputDialog, "getItem", return_value=(label, True)):
        evolve.click()
    driver.env.app.processEvents()
    assert db.get_item("Black-Augurite")["quantity"] == 2
    confirm = next(
        b
        for b in bag.evo_window.findChildren(QPushButton)
        if b.text() == "Evolve Pokémon"
    )
    # Don't open a second window for the post-commit web bag refresh.
    with (
        patch.object(singletons, "get_items_window", return_value=None),
        patch.object(singletons, "show_in_pc") as shown,
    ):
        confirm.click()
    shown.assert_called_once_with(scyther.individual_id)
    assert db.get_pokemon(scyther.individual_id)["id"] == 900
    assert db.get_item("Black-Augurite")["quantity"] == 1
    assert db.get_item("black-augurite")["quantity"] == 3


def _check_fossil_halves(driver, bag, db):
    def owned():
        return {
            row["item_name"]: row["quantity"]
            for row in db.get_all_items()
            if "fossilized" in row["item_name"].lower() and row["quantity"]
        }

    def revived():
        return [row["id"] for row in db.get_all_pokemon() if 880 <= row["id"] <= 883]

    asked = []

    def answer(choice):
        def choose(title, message, options):
            asked.append((title, options))
            return choice

        return patch.object(driver.services.ui, "choose_sync", choose)

    use = bag.dispatch_use
    with patch.object(bag.starter_window, "display_fossil_pokemon"):
        # One half alone does nothing, and neither do two that don't fit.
        db.add_item("Fossilized-Bird", 2)
        db.add_item("fossilized-fish", 1)
        with answer(0):
            result = use("Fossilized-Bird")
        assert not result["ok"] and not asked
        assert "a Fossilized Drake or a Fossilized Dino" in result["message"]

        db.add_item("fossilized-dino", 1)
        with answer(None):  # The player cancels.
            assert use("Fossilized-Bird") == {"ok": False, "message": ""}
        assert asked.pop() == ("Revive Arctozolt?", ["Revive"])
        assert not revived()
        assert owned() == {
            "Fossilized-Bird": 2,
            "fossilized-fish": 1,
            "fossilized-dino": 1,
        }

        db.add_item("Fossilized-Drake", 1)
        with answer(0):
            assert use("Fossilized-Bird") == {
                "ok": True,
                "message": "Revived Dracozolt.",
            }
        assert asked.pop()[1] == [
            "Dracozolt (with Fossilized Drake)",
            "Arctozolt (with Fossilized Dino)",
        ]
        assert revived() == [880]
        assert owned() == {
            "Fossilized-Bird": 1,
            "fossilized-fish": 1,
            "fossilized-dino": 1,
        }

        # Either half can start it. The other one goes away while the question is open.
        def lose(*args):
            db.consume_item("fossilized-fish")
            return 1

        with patch.object(driver.services.ui, "choose_sync", lose):
            assert not use("fossilized-dino")["ok"]
        assert revived() == [880]
        with answer(0):
            assert use("fossilized-dino")["ok"]
        assert sorted(revived()) == [880, 881] and not owned()


def _check_rotom_catalog(driver, bag, db):
    from harness.fixtures import build_pokemon

    answers = []

    def choose(title, message, options):
        wanted = answers.pop(0)
        if wanted is None:
            return None
        return next(i for i, option in enumerate(options) if option.startswith(wanted))

    def change(individual_id, *replies):
        answers[:] = replies
        with patch.object(driver.services.ui, "choose_sync", choose):
            result = bag.change_rotom(individual_id)
        assert not answers, answers
        return result

    db.add_item("rotom-catalog", 1)
    benched = build_pokemon({"species": "Rotom", "level": 30, "moves": ["Astonish"]})
    assert db.save_pokemon(benched.to_dict())
    id_ = benched.individual_id
    assert change(id_, "Washing machine")["ok"]
    saved = db.get_pokemon(id_)
    assert (saved["id"], saved["type"]) == (10009, ["Electric", "Water"])
    assert [move.lower() for move in saved["attacks"]] == ["astonish", "hydropump"]
    assert saved["base_stats"]["def"] == 107
    assert 10009 in db.get_caught_ids()
    # The next device's move takes the place of this one's.
    assert change(id_, "Lawn mower")["ok"]
    assert db.get_pokemon(id_)["attacks"][1:] == ["leafstorm"]
    # Leaving a device forgets its move, and Rotom always has one left.
    record = db.get_pokemon(id_)
    record["attacks"] = ["leafstorm"]
    db.save_pokemon(record)
    assert change(id_, "Light bulb")["ok"]
    saved = db.get_pokemon(id_)
    assert (saved["id"], saved["attacks"]) == (479, ["thundershock"])
    assert saved["base_stats"]["def"] == 77

    # With four moves, the player picks which one goes, or none.
    four = ["thundershock", "astonish", "confuseray", "charge"]
    record = dict(saved, attacks=four)
    db.save_pokemon(record)
    for replies in ((None,), ("Microwave oven", None)):
        assert change(id_, *replies) == {"ok": False, "message": ""}
        assert db.get_pokemon(id_) == db.get_pokemon(id_) | {"id": 479, "attacks": four}
    assert change(id_, "Microwave oven", "Don't learn")["ok"]
    assert db.get_pokemon(id_)["attacks"] == four
    assert change(id_, "Light bulb")["ok"]
    assert change(id_, "Microwave oven", "Astonish")["ok"]
    assert db.get_pokemon(id_)["attacks"][1] == "overheat"

    # The active one changes in the middle of a battle and keeps its HP.
    main = driver.services.main_pokemon
    before = main.to_dict()
    rotom = build_pokemon({"species": "Rotom", "level": 50, "moves": ["Astonish"]})
    main.update_stats(**dict(before, **rotom.to_dict()))
    main.individual_id = before["individual_id"]
    main.hp = main.current_hp = 30
    assert db.save_main_pokemon(main.to_dict())
    old_defense = main.stats["def"]
    assert change(main.individual_id, "Refrigerator")["ok"]
    assert (main.id, main.name, main.current_hp) == (10010, "rotomfrost", 30)
    assert main.type == ["Electric", "Ice"] and "blizzard" in main.attacks
    assert main.stats["def"] > old_defense and main.display_name == "Rotom"
    assert db.get_main_pokemon()["id"] == 10010
    driver.answer("good")
    assert main.id == 10010 and db.get_main_pokemon()["id"] == 10010

    # It stays in the bag, and only works on a Rotom.
    assert db.get_item("rotom-catalog")["quantity"] == 1
    scyther = build_pokemon({"species": "Scyther", "level": 10, "moves": ["Tackle"]})
    db.save_pokemon(scyther.to_dict())
    assert not change(scyther.individual_id)["ok"]


def _check_consumables(driver, bag, db):
    from harness.fixtures import build_pokemon

    main = driver.services.main_pokemon
    main.update_stats(**build_pokemon({"species": "Pikachu", "level": 100}).to_dict())
    main.hp = main.current_hp = 1
    assert db.save_main_pokemon(main.to_dict())
    assert db.add_item("potion", 3)
    assert bag.dispatch_use("Potion")["ok"]
    assert main.current_hp == 1 + (main.max_hp + 3) // 4
    assert db.get_item("Potion") is None
    assert db.get_item("potion")["quantity"] == 3

    assert db.add_item("Net-Ball", 1)
    assert db.add_item("net-ball", 3)
    bag.enemy_pokemon.type = ["water"]
    with patch.object(
        bag, "modified_pokeball_chances", wraps=bag.modified_pokeball_chances
    ) as bonus:
        assert bag.dispatch_use("Net-Ball")["ok"]
        bonus.assert_called_once_with("net-ball", bag.pokeball_chances["net-ball"])
    assert db.get_item("Net-Ball") is None
    assert db.get_item("net-ball")["quantity"] == 3

    from Ankimon import singletons

    with (
        patch.object(bag.starter_window, "display_fossil_pokemon"),
        patch.object(singletons, "notify_stats_changed") as told,
    ):
        assert bag.dispatch_use("Helix-Fossil")["ok"]
    told.assert_called_once_with()
    assert db.get_item("Helix-Fossil") is None
    assert any(row["id"] == 138 for row in db.get_all_pokemon())

    assert db.add_item("Smoke-Ball", 1)
    with patch("Ankimon.functions.encounter_functions.new_pokemon") as escape:
        assert bag.dispatch_use("Smoke-Ball")["ok"]
        escape.assert_called_once()
    assert db.get_item("Smoke-Ball") is None

    assert db.add_item("Protein", 1)
    assert bag.dispatch_use("Protein")["ok"]
    assert main.ev["atk"] == 10
    assert db.get_item("Protein") is None
    assert db.add_item("Fresh-Start-Mochi", 1)
    with patch.object(
        driver.services.ui, "confirm_ev_reset", return_value=False
    ) as prompt:
        assert not bag.dispatch_use("Fresh-Start-Mochi")["ok"]
        prompt.assert_called_once()
    assert db.get_item("Fresh-Start-Mochi")["quantity"] == 1
    assert main.ev["atk"] == 10


def _check_held_item(main, bag, db):
    assert db.add_item("Everstone", 1)
    from Ankimon import singletons

    with patch.object(singletons, "notify_stats_changed") as told:
        bag._give_held_item_by_id(main.individual_id, "Everstone")
    told.assert_called_once_with()
    assert main.everstone and db.get_main_pokemon()["everstone"]
    assert db.get_item("Everstone") is None
    for item in ("Rowap Berry", "Psychic-Gem"):
        assert db.add_item(item, 1)
        with patch.object(bag.logger, "log_and_showinfo"):
            bag._give_held_item_by_id(main.individual_id, item)
        assert db.get_item(item)["quantity"] == 1
        assert db.get_main_pokemon()["held_item"] == main.held_item == "Everstone"
    main.remove_held_item()
    assert db.get_item("Everstone")["quantity"] == 1


def _check_battle_equipment(driver, bag, db):
    from Ankimon.battle_loop import _state
    from Ankimon.poke_engine_hooks import (
        COMPANION_SWITCH,
        prepare_battle_state,
    )
    from Ankimon.functions.mobile_sync import mobile_sync_guard
    from harness.fixtures import build_pokemon, set_enemy

    main = driver.services.main_pokemon
    wild = set_enemy(driver.services, driver.events, {"species": "Pidgey"})
    state = _state.new_state = prepare_battle_state(main, wild, None, 1)
    state.user.active.speed_boost = 2
    hp = state.user.active.hp

    def equip(name):
        return bag.dispatch_use(name, from_reviewer=True)["ok"]

    for name in (
        "X-Speed",
        "x-speed-2",
        "gengarite",
        "flying-memory",
        "normalium-z--held",
    ):
        assert bag.battle_item_action(name) == "equip"
    assert bag.battle_item_action("water-stone") == "bag"
    # A stale equipment category must not let the reviewer equip Kubfu's scrolls.
    for scroll in ("Scroll-of-Darkness", "scroll-of-waters"):
        assert db.save_item(None, scroll, 1, category_id=16)
        assert bag.battle_item_action(scroll, 16) == "bag"
        assert not equip(scroll)
        assert db.get_item(scroll)["quantity"] == 1
    assert db.add_item("leftovers", 1, extra_data={"type": "TM"})
    assert not equip("leftovers")
    assert db.get_item("leftovers")["quantity"] == 1

    assert db.add_item("Flame-Plate", 2)
    assert db.add_item("flame-plate", 3)
    assert equip("Everstone")
    assert db.get_item("Everstone") is None
    assert main.everstone and db.get_main_pokemon()["everstone"]
    assert state.user.active.item == "everstone"
    with mobile_sync_guard():
        assert not equip("Flame-Plate")

    # Simulate a write failure after the old item was put back. All three
    # changes (debit, return, equip) must roll back together.
    db.execute(
        "CREATE TEMP TRIGGER refuse_equip BEFORE UPDATE ON captured_pokemon "
        "BEGIN SELECT RAISE(ABORT, 'failed swap'); END"
    )
    try:
        assert not equip("Flame-Plate")
    finally:
        db.execute("DROP TRIGGER refuse_equip")
    assert db.get_item("Flame-Plate")["quantity"] == 2
    assert db.get_item("Everstone") is None
    assert db.get_main_pokemon()["held_item"] == main.held_item == "Everstone"
    assert state.user.active.item == "everstone"

    assert equip("Flame-Plate")
    assert not equip("Flame-Plate")
    assert db.get_item("Flame-Plate")["quantity"] == 1
    assert db.get_item("flame-plate")["quantity"] == 3
    assert db.get_item("Everstone")["quantity"] == 1
    assert db.get_item("Everstone")["category_id"] == 16
    assert db.get_main_pokemon()["held_item"] == main.held_item == "Flame-Plate"
    assert not main.everstone and not db.get_main_pokemon()["everstone"]
    assert state.user.active.item == state._ankimon_equipped_item == "flameplate"

    # An item that comes back can be the last one that the player wished for.
    from Ankimon.functions import item_wishlist

    driver.services.settings.set("gui.item_wishlist", ["Flame-Plate"])
    item_wishlist.set_goal("Flame-Plate", 2)
    assert bag.unequip_for_battle()
    assert db.get_item("Flame-Plate")["quantity"] == 2
    assert item_wishlist.wished_items() == [] and item_wishlist.goals() == {}
    assert equip("Flame-Plate")
    assert state.user.active.hp == hp and state.user.active.speed_boost == 2
    assert equip("Everstone")
    assert db.get_item("Flame-Plate")["quantity"] == 2
    for blocked in ("poke-ball", "revive", "shiny-charm", "oran-berry", "fire-gem"):
        assert db.add_item(blocked, 1)
        assert not equip(blocked)
        assert db.get_item(blocked)["quantity"] == 1
        assert main.held_item == "Everstone"

    # Knock Off suppresses the first companion's item for this encounter.
    # After cycling back, the UI can re-equip it before the next review
    # publishes the switch to the engine.
    state.user.active.item = None
    teammate = build_pokemon({"species": "Pikachu"})
    prepare_battle_state(teammate, wild, state, COMPANION_SWITCH)
    other_item = state.user.active.item
    assert main.individual_id in state._ankimon_bench_items
    assert not equip("Everstone")
    assert main.individual_id in state._ankimon_bench_items
    assert equip("Flame-Plate") and equip("Everstone")
    assert state.user.active.item == other_item
    prepare_battle_state(main, wild, state, COMPANION_SWITCH)
    assert state.user.active.item == "everstone"
    assert db.get_item("Flame-Plate")["quantity"] == 2


def _check_status_cures(driver, bag, db):
    from Ankimon.battle_loop import _state
    from Ankimon.poke_engine_hooks import prepare_battle_state
    from Ankimon.functions.battle_item_priority import BattleItemChoice
    from Ankimon.pyobj.battle_items import BattleItemsDialog, _battle_items, _describe
    from Ankimon.pyobj.pokemon_obj import bench_status, benched_status
    from Ankimon.utils import USELESS_ITEMS
    from harness.fixtures import set_enemy

    main = driver.services.main_pokemon
    main.update_stats(**db.get_main_pokemon())
    wild = set_enemy(driver.services, driver.events, {"species": "Pidgey"})

    def afflict(status, *volatile, hp=None):
        main.current_hp = main.hp = main.max_hp if hp is None else hp
        main.battle_status = status
        main.volatile_status = set(volatile)
        state = _state.new_state = prepare_battle_state(main, wild, None, 1)
        state.user.active.status = None if status == "fighting" else status
        state.user.active.volatile_status = set(volatile)
        return state

    def use(name):
        return bag.dispatch_use(name, from_reviewer=True)["ok"]

    def choice(name):
        rows = _battle_items(bag, main, wild)
        return next(row for row in rows if row.key == name)

    for name in ("burn-heal", "Pecha Berry", "lum-berry", "full-restore", "potion"):
        assert db.add_item(name, 3)
        assert name not in USELESS_ITEMS

    # An item that would do nothing is refused and kept.
    state = afflict("brn")
    assert not use("Pecha Berry") and db.get_item("Pecha Berry")["quantity"] == 3
    assert state.user.active.status == main.battle_status == "brn"
    assert not choice("Pecha Berry").usable and choice("burn-heal").usable

    # At full HP, the most specific cure comes first.
    rows = _battle_items(bag, main, wild)
    assert rows[0].key == "burn-heal"
    bench_status(main.individual_id, "brn")
    assert use("burn-heal") and db.get_item("burn-heal")["quantity"] == 2
    assert main.battle_status == "fighting" and state.user.active.status is None
    assert benched_status(main.individual_id) == "fighting"
    assert main.current_hp == main.max_hp

    # A cure comes right after the best heal. Confusion does no harm, so a bigger
    # stack of its cure isn't better.
    assert db.add_item("persim-berry", 9)
    afflict("brn", "confusion", hp=1)
    rows = _battle_items(bag, main, wild)
    assert [row.key for row in rows[:2]] == ["full-restore", "burn-heal"]
    afflict("fighting", "confusion")
    assert _battle_items(bag, main, wild)[0].key == "persim-berry"

    # Only an item that would cure something now says so.
    label = partial(BattleItemsDialog._effect, SimpleNamespace(tr_text=str))
    assert label(choice("persim-berry")) == "battle_item_cure"
    assert label(choice("burn-heal")) == ""

    # The web Bag shows these messages, with the item's name and not its key.
    message = bag.dispatch_use("persim-berry")["message"]
    assert message.startswith("Cured ") and message.endswith(" with Persim Berry.")
    message = bag.dispatch_use("persim-berry")["message"]
    assert message == "Could not use Persim Berry. No item was consumed."

    # A failed write leaves the item and the status.
    state = afflict("tox")
    with patch.object(db, "consume_item_and_save_main_pokemon", return_value=False):
        assert not use("Pecha Berry")
    assert main.battle_status == state.user.active.status == "tox"
    assert use("Pecha Berry") and state.user.active.status is None

    # Lum Berry ends confusion too, and nothing else that is volatile.
    state = afflict("par", "confusion", "leechseed")
    assert use("lum-berry")
    assert main.battle_status == "fighting" and state.user.active.status is None
    assert main.volatile_status == state.user.active.volatile_status == {"leechseed"}

    # Full Restore works at full HP if there is a status, and does both at once.
    state = afflict("slp")
    assert choice("full-restore").usable
    assert use("full-restore") and main.battle_status == "fighting"
    state = afflict("psn", hp=1)
    assert use("full-restore")
    assert main.current_hp == state.user.active.hp == main.max_hp
    assert main.battle_status == "fighting" and state.user.active.status is None
    state = afflict("fighting")
    assert not use("full-restore") and db.get_item("full-restore")["quantity"] == 1

    # An old stack with the display name restores HP as well.
    assert db.add_item("Full Restore", 2)
    state = afflict("psn", hp=1)
    assert choice("Full Restore").heal == main.max_hp - 1
    assert use("Full Restore") and main.current_hp == main.max_hp
    assert main.battle_status == "fighting"

    # The Healing filter finds display names too.
    shown = []
    with patch.object(bag, "ItemLabel", side_effect=lambda n, *_: shown.append(n)):
        bag.category.setCurrentIndex(3)
        bag.filter_items()
    bag.category.setCurrentIndex(0)
    assert {"Pecha Berry", "Full Restore", "potion"} <= set(shown)

    # The games' texts say that a held berry works, so More Info has its own.
    with patch.object(bag.logger, "log_and_showinfo") as shown:
        bag.more_info_button_act("Pecha Berry")
    assert shown.call_args.args == ("info", "Cures poison.")
    assert _describe(choice("Pecha Berry")) == "Cures poison."

    # An older save can hold a cure, which does nothing there but works from the bag.
    translate = driver.services.translator.translate
    for name, text in (
        ("lum-berry", "item_only_from_bag"),
        ("antidote", "item_only_from_bag"),
        ("oran-berry", "item_effect_unavailable"),
    ):
        held = BattleItemChoice(name, name, 0, "equipped")
        assert _describe(held) == translate(text)

    # A Potion still leaves the status, and a fainted Pokémon can't use a cure.
    state = afflict("brn", hp=1)
    assert use("potion") and main.battle_status == "brn"
    main.current_hp = main.hp = 0
    assert not choice("burn-heal").usable and not use("burn-heal")
    assert db.get_item("burn-heal")["quantity"] == 2


if __name__ == "__main__":
    _exercise_bag(sys.argv[1])
