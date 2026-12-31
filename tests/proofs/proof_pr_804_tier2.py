"""Run a committed replay through a worker and the real Qt moveset dialog."""

from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import sys
import threading
import time
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def run_proof():
    from PyQt6.QtCore import QTimer
    from PyQt6.QtWidgets import QDialog
    from harness.real_driver import RealDriver

    native_exec = QDialog.exec  # RealDriver disables modals for unattended boot.
    driver = RealDriver(first_encounter=False)
    from aqt.operations import QueryOp
    from harness.fixtures import build_pokemon, seed_db
    from Ankimon.functions.mobile_sync import commit_replay_outcome
    from Ankimon.functions.pokemon_functions import find_experience_for_level
    from Ankimon.functions.update_main_pokemon import update_main_pokemon
    from Ankimon.dialog_boxes.move_selection.move_selection import MovesetDialog

    services = driver.services
    db = services.db
    moves = ["tackle", "growl", "vinewhip", "razorleaf"]
    seed_db({"main": {"species": "Bulbasaur", "level": 14, "moves": moves}}, db)
    main = services.main_pokemon
    update_main_pokemon(main)
    xp = int(find_experience_for_level(main.growth_rate, 14, False)) + 1
    db.queue_mobile_battles([dict(id=101, cid=1, ease=3, time=3000, type=1)])
    outcome = dict(
        companion_id=main.individual_id,
        enemy_pokemon=build_pokemon({"species": "Pidgey"}),
        battle_xp=xp,
        total_xp=xp,
        total_trainer_xp=0,
        accumulated_evs={},
        review_ids=[db.get_next_pending_mobile_batch()[0]["queue_id"]],
    )
    results, errors, shown = [], [], []

    def run_worker(op):
        with ThreadPoolExecutor(1) as pool:
            result = pool.submit(op._op, None).result(timeout=10)
        assert not shown and not results and main.level == 14
        assert db.get_main_pokemon()["level"] == 15
        assert len(db.get_pending_mobile_moves()) == 2
        op._success(result)

    def interact(dialog):
        try:
            assert threading.current_thread() is threading.main_thread()
            assert results[0]["success"] and main.level == 15
            assert not db._get_connection().in_transaction
            assert set(dialog.new_attacks) == {"poisonpowder", "sleeppowder"}
            shown.append(dialog.pokemon_name)
            for box in dialog._checkboxes:
                if box.property("raw_move") in ("growl", "sleeppowder"):
                    box.click()
            assert dialog.confirm_button.isEnabled()
            if os.environ.get("ANKIMON_PROOF_SCREENSHOT"):
                assert dialog.grab().save(os.environ["ANKIMON_PROOF_SCREENSHOT"])
            dialog.confirm_button.click()
        except BaseException as exc:
            errors.append(exc)
            dialog.reject()

    def show(dialog):
        QTimer.singleShot(20, lambda: interact(dialog))
        return native_exec(dialog)

    try:
        with (
            patch.object(QueryOp, "run_in_background", run_worker),
            patch.object(MovesetDialog, "exec", show),
        ):
            ack = commit_replay_outcome(
                "defeat",
                outcome,
                db,
                services.settings,
                None,
                main,
                on_complete=results.append,
            )
            assert ack == {"loading": True}, ack
            deadline = time.monotonic() + 5
            while not shown and not errors and time.monotonic() < deadline:
                driver.env.app.processEvents()
            if errors:
                raise errors[0]
            assert shown == ["Bulbasaur"], shown
            assert not db.get_pending_mobile_moves()
            assert (
                main.attacks
                == db.get_main_pokemon()["attacks"]
                == ["tackle", "sleeppowder", "vinewhip", "razorleaf"]
            )
            print(
                "PASS: one real Qt picker after worker commit, live and saved moves agree"
            )
            return True
    finally:
        db.close()


if __name__ == "__main__":
    run_proof()
