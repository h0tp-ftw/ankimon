"""PR #893: real Qt escape failures and mixed level/item evolution choices in the PC.

Run: QT_QPA_PLATFORM=offscreen python -m harness.checks.probe_real_recent_merges
Set ANKIMON_PROOF_SCREENSHOTS to retain a PNG of the bag.
"""

from contextlib import nullcontext
import json
import os
from pathlib import Path
import random
import shutil
import tempfile
from unittest.mock import MagicMock, call, patch

from harness.real_driver import RealDriver


def run_proof():
    """Drive real widgets, encounter replacement and SQLite in a throwaway save."""
    random.seed(893)
    driver = RealDriver(
        settings_overrides={
            "audio.sounds": False,
            "audio.sound_effects": False,
            "gui.pop_up_dialog_message_on_encounter": False,
        }
    )
    from PyQt6.QtCore import QCoreApplication, QEvent, Qt
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QPushButton
    from Ankimon.functions import encounter_functions
    from Ankimon import gui_presenter
    from Ankimon.singletons import get_evo_window, get_item_window, get_items_window
    from harness.fixtures import build_pokemon

    db = driver.services.db
    bag = get_item_window()
    enemy = driver.services.enemy_pokemon

    def screenshot(widget, name):
        """Capture a shown real widget when an artifact directory was requested."""
        destination = os.environ.get("ANKIMON_PROOF_SCREENSHOTS")
        if destination:
            Path(destination).mkdir(parents=True, exist_ok=True)
            QTest.qWait(100)
            assert widget.grab().save(str(Path(destination) / f"{name}.png"))

    for quantity in (1, 3):
        db.save_item(63, "poke-doll", quantity, {"source": "proof"}, cost=1000)
        before = db.get_item("poke-doll")
        token = enemy._ankimon_encounter_token
        with patch.object(
            encounter_functions,
            "generate_random_pokemon",
            side_effect=RuntimeError("generation failed"),
        ):
            assert bag.dispatch_use("poke-doll")["ok"] is False
        assert db.get_item("poke-doll") == before
        assert enemy._ankimon_encounter_token is token
        assert db.get_mobile_history() == []

    # Use the real new_pokemon function, raising specifically AFTER replacement.
    old_name = enemy.name
    with patch.object(
        driver.services.tracker,
        "randomize_battle_scene",
        side_effect=RuntimeError("scene unavailable"),
    ):
        assert bag.dispatch_use("poke-doll")["ok"] is True
    assert enemy._ankimon_encounter_token is not token
    assert db.get_item("poke-doll")["quantity"] == 2
    history = db.get_mobile_history()
    assert len(history) == 1 and history[0]["enemy_name"] == old_name
    assert history[0]["outcome"] == "escaped"

    # Exercise the native bag button, not just its shared web-dispatch method.
    bag.renewWidgets()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    bag.show()
    driver.env.app.processEvents()
    buttons = [
        button
        for button in bag.findChildren(QPushButton)
        if button.text() == "Escape from battle" and button.isVisible()
    ]
    assert len(buttons) == 1, [
        button.text() for button in bag.findChildren(QPushButton)
    ]
    token = enemy._ankimon_encounter_token
    QTest.mouseClick(buttons[0], Qt.MouseButton.LeftButton)
    driver.env.app.processEvents()
    assert enemy._ankimon_encounter_token is not token
    assert db.get_item("poke-doll")["quantity"] == 1
    assert len(db.get_mobile_history()) == 2
    screenshot(bag, "escape-bag")
    bag.close()

    # Native signals ignore the handler's return value. Both refund outcomes
    # must reach the production presenter's warning leaf with a useful message.
    for refund_fails in (False, True):
        db.save_item(63, "poke-doll", 3)
        bag.renewWidgets()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        bag.show()
        driver.env.app.processEvents()
        button = next(
            button
            for button in bag.findChildren(QPushButton)
            if button.text() == "Escape from battle" and button.isVisible()
        )
        token = enemy._ankimon_encounter_token
        refund_error = (
            patch.object(
                db, "refund_item", side_effect=OSError("private refund details")
            )
            if refund_fails
            else nullcontext()
        )
        with (
            refund_error,
            patch.object(
                encounter_functions,
                "generate_random_pokemon",
                side_effect=RuntimeError("private generation details"),
            ),
            patch.object(gui_presenter, "showWarning") as warning,
        ):
            QTest.mouseClick(button, Qt.MouseButton.LeftButton)
        warning.assert_called_once()
        message = warning.call_args.args[0]
        assert "private" not in message
        if refund_fails:
            assert (
                "could not be returned" in message and "report this problem" in message
            )
        else:
            assert "was returned" in message and "try again" in message
        assert db.get_item("poke-doll")["quantity"] == (2 if refund_fails else 3)
        assert enemy._ankimon_encounter_token is token
        assert len(db.get_mobile_history()) == 2
        bag.close()

    # The PC names both ways to evolve, but only offers the one that is ready now, until
    # the item for the other one is in the bag.
    pc = get_items_window().pc_bridge
    for species, level, gender, target, item_target, stone in (
        (281, 30, "M", 282, "Gallade", "dawn-stone"),
        (361, 42, "F", 362, "Froslass", "dawn-stone"),
        (25, 30, "M", None, "Raichu", "thunder-stone"),
    ):
        pokemon = build_pokemon({"id": species, "level": level, "gender": gender})
        db.save_pokemon(pokemon.to_dict())
        iid = pokemon.individual_id
        evolution = pc.getDetails(iid)["evolution"]
        (by_item,) = [r for r in evolution["routes"] if r["n"] == item_target]
        assert "Stone" in by_item["needs"][0]["text"] and not by_item["ready"], evolution
        ready = [r["id"] for r in evolution["routes"] if r["ready"]]
        assert ready == ([target] if target else []), evolution
        assert evolution["ready_id"] == target, evolution

        def evolve(into):
            with patch.object(get_evo_window(), "ask_pokemon_evo") as prompt:
                answer = pc.evolve(iid, into)
                driver.env.app.processEvents()
            assert answer["ok"] is prompt.called, answer
            assert answer["ok"] or answer["message"], "the PC didn't say why it can't evolve"
            assert db.get_pokemon(iid)["id"] == species
            return prompt.call_args

        if target is not None:
            assert evolve(target) == call(iid, species, target, item_name=None)
        assert evolve(by_item["id"]) is None, "it evolved without the item"
        db.add_item(stone, 1)
        expected = call(iid, species, by_item["id"], item_name=stone)
        assert evolve(by_item["id"]) == expected
        db.update_item_quantity(stone, -1)
    check_forms_in_pc(driver)
    check_form_names(driver)
    print(
        "probe_real_recent_merges: OK (SQLite refunds, post-replacement failure, native escape and failure messages, evolution choices in the PC, forms in the PC, form names)"
    )
    return True


def _pc_tiles(window, **query):
    """What the first box of the Pokémon PC shows, by the id of each Pokémon."""
    answer = window.pc_bridge.getBox(json.dumps({"size": 200, **query}))
    assert answer["ok"], answer
    return {tile["id"]: tile for tile in answer["pokemon"]}


def check_forms_in_pc(driver):
    """#1291: the PC finds, describes, names and redraws a form as its species."""
    from PyQt6.QtGui import QMovie
    from Ankimon.functions import encounter_functions
    from Ankimon.functions.sprite_functions import OWN_SPRITES
    from Ankimon.pyobj.animation import Animation
    from Ankimon.singletons import get_items_window
    from harness.fixtures import build_pokemon, set_enemy

    services = driver.services
    db, main = services.db, services.main_pokemon
    process = driver.env.app.processEvents
    generations = {20002: 4, 10009: 4, 10016: 5, 10141: 7, 10091: 1, 129: 1}
    records = {}
    for form in generations:
        records[form] = build_pokemon({"id": form, "level": 12}).to_dict()
        assert db.save_pokemon(records[form])
    ids = {form: str(record["individual_id"]) for form, record in records.items()}

    window = get_items_window()
    window.load_screen("pc")
    window.show()
    pc = window.pc_bridge
    for generation in range(1, 10):
        shown = set(_pc_tiles(window, gen=generation)) & set(ids.values())
        wanted = {ids[form] for form, gen in generations.items() if gen == generation}
        assert shown == wanted, generation

    # Its description is there, and no text shows an internal name.
    for form in (20002, 10009, 10141):
        assert len(pc.getDetails(ids[form])["text"]) > 20, form
    burmy = ids[20002]
    called = []
    for nickname in ("", "Burmy", "Twiggy"):
        assert pc.rename(burmy, nickname)["ok"]
        details = pc.getDetails(burmy)
        called.append((details["name"], details["species"]))
    assert called == [
        ("Trash Burmy", "Trash Burmy"),
        ("Trash Burmy", "Trash Burmy"),
        ("Twiggy", "Trash Burmy"),
    ]
    assert pc.rename(burmy, "")["message"] == "Twiggy is now called Trash Burmy."
    moves = db.get_pokemon(ids[10009])["attacks"]
    said = pc.forgetMove(ids[10009], 0, json.dumps(moves))["message"]
    assert said.startswith("Wash Rotom forgot "), said
    db.save_pokemon({**db.get_pokemon(burmy), "held_item": "leftovers"})
    assert pc.release(burmy)["message"].startswith("Trash Burmy was released.")

    # A new cloak is drawn at once if the PC is open. If not, it waits.
    record = build_pokemon({"id": 412, "level": 12, "gender": "M"}).to_dict()
    assert db.save_pokemon(record)
    db.save_main_pokemon(record)
    burmy = str(record["individual_id"])
    from Ankimon.functions.update_main_pokemon import update_main_pokemon

    update_main_pokemon(main)

    main.hp = main.current_hp = 1
    db.save_item(17, "potion", 1, {}, cost=1)
    from Ankimon.singletons import get_item_window

    # The Bag shows this message itself, so there is no pop-up to look at.
    main.name = "burmysandy"
    healed = get_item_window().dispatch_use("potion")
    main.name = "burmy"
    assert healed == {"ok": True, "message": "Healed Burmy with Potion."}, healed

    def cloak_after(foe):
        """The id of the active Burmy after a battle, and whether the PC was told."""
        set_enemy(services, driver.env.events, {"species": foe, "level": 5})
        services.enemy_pokemon.hp = 0
        with patch.dict(
            window._live_refreshers, {"pc": MagicMock(wraps=window._push_pc_live)}
        ):
            encounter_functions.kill_pokemon(
                main,
                services.enemy_pokemon,
                services.evo_window,
                services.logger,
                services.achievements,
                services.trainer_card,
            )
            process()
            return main.id, window._live_refreshers["pc"].called

    def cloak_in_pc():
        return _pc_tiles(window)[burmy]["n"]

    for _ in range(50):
        if "pc" in window.ready_screens:
            break
        process()
    assert cloak_in_pc() == "Plant Burmy"
    assert cloak_after("geodude") == (20001, True)
    assert cloak_in_pc() == "Sandy Burmy"
    window.hide()
    assert cloak_after("magnemite") == (20002, False)
    assert cloak_after("rattata") == (412, False)
    assert cloak_after("magnemite") == (20002, False)
    window.show()
    process()
    assert cloak_in_pc() == "Trash Burmy"

    # An update deletes the animations that ship with the add-on, which Windows refuses
    # while one is open. So the windows that show one play it from memory.
    folder = Path(tempfile.mkdtemp())
    copy = shutil.copy(f"{OWN_SPRITES}/front_default_gif/20001.gif", folder)

    def frames(movie):
        """What it shows until past its end, and after it was hidden and shown."""
        shown = []
        for steps in (1, 12, movie.frameCount() + 2):
            movie.start()
            for _ in range(steps):
                image = movie.currentImage()
                pixels = image.constBits().asstring(image.sizeInBytes())
                shown.append((movie.currentFrameNumber(), pixels))
                movie.jumpToNextFrame()
            movie.stop()
        return shown

    from_file = frames(QMovie(copy))
    assert len({number for number, _ in from_file}) > 12
    movie = Animation(copy)
    shutil.rmtree(folder)
    assert frames(movie) == from_file
    assert not Animation(copy).isValid()  # A missing file is no error.

    # Undoing a mobile battle takes the cloak off again.
    from Ankimon.functions.mobile_undo import _refresh

    db.save_main_pokemon(db.get_main_pokemon() | {"id": 412, "name": "burmy"})
    _refresh(db, {"captured_pokemon": [(burmy, None)]})
    process()
    window.pc_data.recheck()
    assert cloak_in_pc() == "Plant Burmy"
    window.hide()


def check_form_names(driver):
    """#1291: a player can tell forms apart where they look at or choose one."""
    from datetime import datetime
    from PyQt6.QtGui import QPainter
    from Ankimon.ankimon_pc_web import pc_data
    from Ankimon.functions import friendship_evolution
    from Ankimon.singletons import get_evo_window, get_items_window
    from harness.fixtures import build_pokemon

    services = driver.services
    db, window = services.db, get_items_window()
    pc = window.pc_bridge

    def catch(form, nickname, **more):
        pokemon = build_pokemon({"id": form, "level": 30, **more}).to_dict()
        pokemon["nickname"] = nickname
        assert db.save_pokemon(pokemon)
        return str(pokemon["individual_id"])

    large = catch(10028, "Pumpkaboo")  # Catching saves the name as the nickname.
    super_ = catch(10029, "Pumpkaboo")
    pie = catch(10029, "Pie")
    rockruff = catch(744, "Rockruff", gender="M")
    tiles = _pc_tiles(window)
    names = [tiles[key]["n"] for key in (large, super_, pie, rockruff)]
    assert names == ["Large Pumpkaboo", "Super Pumpkaboo", "Pie", "Rockruff"]
    assert pc.getDetails(pie)["species"] == "Super Pumpkaboo"
    assert pc.getDetails(rockruff)["species"] == "Rockruff"
    # It is found by its form, too.
    assert set(_pc_tiles(window, search="super")) == {super_, pie}

    # Rockruff's evolution depends on the hour, and can't be undone.
    painted = []

    class Painter(QPainter):
        def drawText(self, *args):
            painted.append(args[-1])
            super().drawText(*args)

    prompt = get_evo_window()
    for hour, evo_id, name in ((12, 745, "Midday"), (23, 10126, "Midnight")):
        now = datetime(2026, 1, 1, hour, 30)
        with (
            patch.object(friendship_evolution, "_now_in_configured_tz", lambda: now),
            patch.object(pc_data, "_now_in_configured_tz", lambda: now),
        ):
            evolution = pc.getDetails(rockruff)["evolution"]
        ready = [route["n"] for route in evolution["routes"] if route["ready"]]
        assert ready == [f"{name} Lycanroc"], evolution
        with patch(f"{type(prompt).__module__}.QPainter", Painter):
            prompt._ask_pokemon_evo_layout(rockruff, 744, evo_id)
        assert f"Rockruff is evolving to {name} Lycanroc" in painted, painted
    prompt.close()
    message = pc.makeActive(large)["message"]
    assert message == "Large Pumpkaboo is now your active Pokémon.", message


if __name__ == "__main__":
    assert run_proof()
