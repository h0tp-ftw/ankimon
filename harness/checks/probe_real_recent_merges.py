"""PR #893: real Qt escape failures and mixed level/item evolution controls.

Run: QT_QPA_PLATFORM=offscreen python -m harness.checks.probe_real_recent_merges
Set ANKIMON_PROOF_SCREENSHOTS to retain PNGs of the evolution details and bag.
"""

from contextlib import nullcontext
import os
from pathlib import Path
import random
import shutil
import tempfile
from unittest.mock import patch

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
    from PyQt6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget
    from Ankimon.functions import encounter_functions
    from Ankimon import gui_presenter
    from Ankimon.gui_classes.pokemon_details import PokemonCollectionDetailsSplit
    from Ankimon.singletons import get_item_window, get_evo_window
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

    for species, level, gender, target, item_target in (
        (281, 30, "M", 282, "Gallade"),
        (361, 42, "F", 362, "Froslass"),
        (25, 30, "M", None, "Raichu"),
    ):
        pokemon = build_pokemon({"id": species, "level": level, "gender": gender})
        record = pokemon.to_dict()
        db.save_pokemon(record)
        header, stats, footer, _ = PokemonCollectionDetailsSplit(
            name=pokemon.name,
            level=level,
            id=species,
            shiny=False,
            ability=pokemon.ability,
            type=pokemon.type,
            detail_stats=pokemon.stats,
            attacks=pokemon.attacks,
            base_experience=pokemon.base_experience,
            growth_rate=pokemon.growth_rate,
            ev=pokemon.ev,
            iv=pokemon.iv,
            gender=gender,
            nickname=None,
            individual_id=pokemon.individual_id,
            pokemon_defeated=0,
            everstone=False,
            captured_date="2026-01-01",
            language=9,
            gif_in_collection=False,
            remove_levelcap=False,
            logger=driver.services.logger,
            refresh_callback=lambda: None,
            show_sprites=False,
        )
        window = QWidget()
        layout = QVBoxLayout(window)
        for widget in (header, stats, footer):
            layout.addWidget(widget)
        window.show()
        driver.env.app.processEvents()
        texts = [label.text() for label in header.findChildren(QLabel)]
        assert any(item_target in text for text in texts), texts
        buttons = header.findChildren(QPushButton)
        assert not any("Use Evolution Item" in button.text() for button in buttons)
        evolve = [button for button in buttons if "Evolve into" in button.text()]
        assert len(evolve) == int(target is not None), [
            button.text() for button in buttons
        ]
        if target is not None:
            assert (
                evolve[0].width()
                >= evolve[0].fontMetrics().horizontalAdvance(evolve[0].text()) + 10
            ), (
                evolve[0].width(),
                evolve[0].sizeHint().width(),
                evolve[0].fontMetrics().horizontalAdvance(evolve[0].text()),
            )
            with patch.object(get_evo_window(), "ask_pokemon_evo") as prompt:
                QTest.mouseClick(evolve[0], Qt.MouseButton.LeftButton)
            prompt.assert_called_once_with(pokemon.individual_id, species, target)
        screenshot(window, f"evolution-{species}")
        window.close()
    check_forms_in_pc(driver)
    check_form_names(driver)
    print(
        "probe_real_recent_merges: OK (SQLite refunds, post-replacement failure, native escape and failure messages, evolution buttons, forms in the PC, form names)"
    )
    return True


def check_forms_in_pc(driver):
    """#1291: the PC finds, describes, names and redraws a form as its species."""
    from PyQt6.QtCore import QBuffer
    from PyQt6.QtGui import QMovie
    from PyQt6.QtWidgets import QLabel, QMenu, QMessageBox
    from Ankimon.functions import encounter_functions
    from Ankimon.gui_classes import pokemon_details
    from Ankimon.singletons import get_pokemon_pc
    from harness.fixtures import build_pokemon, set_enemy

    services = driver.services
    db, main = services.db, services.main_pokemon
    process = driver.env.app.processEvents
    generations = {20002: 4, 10009: 4, 10016: 5, 10141: 7, 10091: 1, 129: 1}
    records = {}
    for form in generations:
        records[form] = build_pokemon({"id": form, "level": 12}).to_dict()
        assert db.save_pokemon(records[form])

    pc = get_pokemon_pc()
    pc.show()

    def ids_in_grid():
        process()
        return {row["id"] for row in pc._pokemon_cache}

    for generation in range(1, 10):
        pc.generation_combo.setCurrentIndex(generation)
        pc.go_to_box(0)
        wanted = {form for form, gen in generations.items() if gen == generation}
        assert ids_in_grid() & set(generations) == wanted, generation
    pc.generation_combo.setCurrentIndex(0)
    pc.go_to_box(0)

    # Its description is there, and no text shows an internal name.
    for form in (20002, 10009, 10141):
        pc.show_pokemon_details(records[form])
        process()
        texts = [label.text() for label in pc.findChildren(QLabel)]
        assert not any("description not found" in t.lower() for t in texts), form
    titles = []
    with patch.object(
        QMenu, "exec", lambda menu, *a: titles.append(menu.actions()[0].text())
    ):
        button = pc.findChildren(type(pc.sort_combo))[0]
        pc.show_actions_submenu(button, records[20002] | {"nickname": None})
        pc.show_actions_submenu(button, records[20002] | {"nickname": "Burmy"})
        pc.show_actions_submenu(button, records[20002] | {"nickname": "Twiggy"})
    assert [title.split(" - ")[0].rstrip(" ♂♀") for title in titles] == [
        "Trash Burmy",
        "Trash Burmy",
        "Twiggy (Trash Burmy)",
    ]
    rotom = db.get_pokemon(records[10009]["individual_id"])
    said = []
    with patch.object(
        services.logger, "log_and_showinfo", lambda level, text: said.append(text)
    ):
        moves = list(rotom["attacks"])
        pokemon_details.forget_attack(
            rotom["individual_id"], moves, moves[0], services.logger
        )
        burmy = db.get_pokemon(records[20002]["individual_id"])
        burmy["held_item"] = "leftovers"
        assert db.save_pokemon(burmy)
        pc.remove_held_item(burmy)
        with patch.object(
            QMessageBox,
            "question",
            lambda parent, title, text, *a: (
                said.append(text) or QMessageBox.StandardButton.No
            ),
        ):
            pokemon_details.PokemonFree(
                burmy["individual_id"], burmy["name"], services.logger, lambda: None
            )
    assert [text.rstrip(".?").split(" ")[-1] for text in said[1:3]] == ["Burmy"] * 2
    assert said[0].startswith("Your Rotom "), said

    # A new cloak is drawn at once if the PC is open. If not, it waits.
    burmy = build_pokemon({"id": 412, "level": 12, "gender": "M"}).to_dict()
    assert db.save_pokemon(burmy)
    db.save_main_pokemon(burmy)
    from Ankimon.functions.update_main_pokemon import update_main_pokemon

    update_main_pokemon(main)
    pc.refresh_pokemon_grid()
    pc.show_pokemon_details(burmy)

    main.hp = main.current_hp = 1
    db.save_item(17, "potion", 1, {}, cost=1)
    healed = []
    with patch.object(
        services.logger, "log_and_showinfo", lambda level, text: healed.append(text)
    ):
        from Ankimon.singletons import get_item_window

        main.name = "burmysandy"
        assert get_item_window().dispatch_use("potion")["ok"]
        main.name = "burmy"
    assert healed and healed[0].startswith("Burmy was healed"), healed

    def cloak_after(foe, redraws):
        set_enemy(services, driver.env.events, {"species": foe, "level": 5})
        services.enemy_pokemon.hp = 0
        with patch.object(
            pc, "refresh_pokemon_grid", wraps=pc.refresh_pokemon_grid
        ) as redraw:
            encounter_functions.kill_pokemon(
                main,
                services.enemy_pokemon,
                services.evo_window,
                services.logger,
                services.achievements,
                services.trainer_card,
            )
        assert redraw.call_count == redraws, (foe, redraw.call_count)
        process()
        return main.id

    def burmy_in_grid():
        rows = {row["individual_id"]: row["id"] for row in pc._pokemon_cache}
        return rows[burmy["individual_id"]]

    assert burmy_in_grid() == 412
    with patch.object(
        pc, "show_pokemon_details", wraps=pc.show_pokemon_details
    ) as details:
        assert cloak_after("geodude", 1) == 20001 == burmy_in_grid()
    assert details.call_args.args[0]["id"] == 20001  # The open details follow.
    pc.close()
    assert cloak_after("magnemite", 0) == 20002
    assert cloak_after("rattata", 0) == 412
    assert cloak_after("magnemite", 0) == 20002
    pc.show()
    process()
    assert burmy_in_grid() == 20002
    with patch.object(pc, "refresh_pokemon_grid") as redraw:
        pc.close()
        pc.show()
    redraw.assert_not_called()  # Nothing has changed since.

    # Its animation ships with the add-on. An update deletes that file, which Windows
    # refuses while it is open, so the PC plays it from memory.
    from Ankimon.functions.sprite_functions import OWN_SPRITES
    from Ankimon.gui_entities import MovieSplashLabel
    from Ankimon.pyobj.animation import Animation
    from Ankimon.pyobj.pc_box import ScaledMovieLabel

    services.settings.set("gui.gif_in_collection", True)
    pc.refresh_gui()
    pc.show_pokemon_details(db.get_pokemon(burmy["individual_id"]))
    process()
    for kind in (ScaledMovieLabel, MovieSplashLabel):  # The grid and the details
        animations = [label.movie for label in pc.findChildren(kind)]
        animations = [movie for movie in animations if movie.isValid()]
        assert animations, f"Burmy is not animated in {kind.__name__}"
        for movie in animations:
            assert isinstance(movie.device(), QBuffer) and not movie.fileName()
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

    pc.close()
    db.save_main_pokemon(db.get_main_pokemon() | {"id": 412, "name": "burmy"})
    _refresh(db, {"captured_pokemon": [(burmy["individual_id"], None)]})
    pc.show()
    process()
    assert burmy_in_grid() == 412
    pc.close()


def check_form_names(driver):
    """#1291: a player can tell forms apart where they look at or choose one."""
    from datetime import datetime
    from PyQt6.QtGui import QPainter
    from PyQt6.QtWidgets import QLabel, QPushButton
    from Ankimon.functions import friendship_evolution
    from Ankimon.pyobj.translator import Translator
    from Ankimon.singletons import get_evo_window, get_pokemon_pc
    from harness.fixtures import build_pokemon

    services = driver.services
    db, process = services.db, driver.env.app.processEvents
    services.settings.set("gui.show_sprites_across_ankimon", False)

    def catch(form, nickname, **more):
        pokemon = build_pokemon({"id": form, "level": 30, **more}).to_dict()
        pokemon["nickname"] = nickname
        assert db.save_pokemon(pokemon)
        return pokemon

    large = catch(10028, "Pumpkaboo")  # Catching saves the name as the nickname.
    super_ = catch(10029, "Pumpkaboo")
    pie = catch(10029, "Pie")
    rockruff = catch(744, "Rockruff", gender="M")

    pc = get_pokemon_pc()
    pc.refresh_gui()
    pc.show()
    process()
    buttons = pc.grid_container.findChildren(QPushButton, "pokemonSlot")
    slots = {button.toolTip().split("\n")[0] for button in buttons}
    assert {"Large Pumpkaboo", "Super Pumpkaboo", "Pie", "Rockruff"} <= slots, slots

    def shown(kind, pokemon):
        pc.show_pokemon_details(pokemon)
        process()
        return [widget.text() for widget in pc.findChildren(kind) if widget.isVisible()]

    for pokemon, form in ((large, "Large"), (super_, "Super"), (pie, "Super")):
        texts = shown(QLabel, pokemon)
        assert any(f"Form: {form}\n" in text for text in texts), (form, texts)
    assert not any("Form:" in text for text in shown(QLabel, rockruff))

    # Rockruff's evolution depends on the hour, and can't be undone.
    painted = []

    class Painter(QPainter):
        def drawText(self, *args):
            painted.append(args[-1])
            super().drawText(*args)

    window = get_evo_window()
    for hour, evo_id, name in ((12, 745, "Midday"), (23, 10126, "Midnight")):
        now = datetime(2026, 1, 1, hour, 30)
        for language in range(1, 15):
            with (
                patch.object(friendship_evolution, "_now_in_configured_tz", lambda: now),
                patch.object(services, "translator", Translator(language)),
            ):
                shown(QPushButton, rockruff)
            button = pc.findChildren(QPushButton, "evolveNowButton")[-1]
            assert f"{name.upper()} LYCANROC" in button.text().replace("\n", " ")
            text = button.fontMetrics().size(0, button.text())
            # Without its margin, padding and border
            assert text.width() <= button.width() - 18, (button.text(), text)
            assert text.height() <= button.height() - 22, (button.text(), text)
        with patch(f"{type(window).__module__}.QPainter", Painter):
            window._ask_pokemon_evo_layout(rockruff["individual_id"], 744, evo_id)
        assert f"Rockruff is evolving to {name} Lycanroc" in painted, painted
    window.close()
    pc.close()


if __name__ == "__main__":
    assert run_proof()
