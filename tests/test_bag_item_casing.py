"""Exercise the native bag and shared item actions with case-sensitive SQLite keys."""

import os
from pathlib import Path
import subprocess
import sys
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
    _check_held_item(driver.services.main_pokemon, bag, db)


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
    with patch.object(singletons, "get_items_window", return_value=None):
        confirm.click()
    assert db.get_pokemon(scyther.individual_id)["id"] == 900
    assert db.get_item("Black-Augurite")["quantity"] == 1
    assert db.get_item("black-augurite")["quantity"] == 3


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

    with patch.object(bag.starter_window, "display_fossil_pokemon"):
        assert bag.dispatch_use("Helix-Fossil")["ok"]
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
    bag._give_held_item_by_id(main.individual_id, "Everstone")
    assert main.everstone and db.get_main_pokemon()["everstone"]
    assert db.get_item("Everstone") is None
    main.remove_held_item()
    assert db.get_item("Everstone")["quantity"] == 1


if __name__ == "__main__":
    _exercise_bag(sys.argv[1])
