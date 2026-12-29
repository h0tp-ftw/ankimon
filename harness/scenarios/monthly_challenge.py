"""PR #827 regressions with real Qt modal loops and disposable SQLite saves.

Run ``python -m harness.scenarios.monthly_challenge`` in the Tier-2 environment.
Audio is substituted: these tests exercise dialogs, not native audio devices.
The Pokémon PC and the manual Monthly Challenge window are real web views with
an empty page. Their bridges are called as the pages do, with what the player
still sees.
Set ANKIMON_MONTHLY_SCREENSHOTS to an output directory for sprite screenshots.
"""

import copy
import faulthandler
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import time
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

SCENARIOS = (
    "overlap",
    "profile",
    "refresh",
    "refresh_switch",
    "reclaim",
    "atomic_failure",
    "stale_decision",
    "sprites",
    "pending_learn_reject",
    "pending_learn_close",
    "pending_tm_reject",
    "pending_tm_close",
    "pending_tm_replacement_reject",
    "missing_move_row",
    "tm_progress",
    "tm_without_a_slot",
    "tm_moves_changed",
)


def wide_gif():
    """143x24 two-colour GIF; clear each LZW pixel to keep three-bit codes."""
    codes = [code for _ in range(143 * 24) for code in (4, 1)] + [5]
    bits = sum(code << (3 * i) for i, code in enumerate(codes))
    data = bits.to_bytes((len(codes) * 3 + 7) // 8, "little")
    blocks = b"".join(
        bytes([len(data[i : i + 255])]) + data[i : i + 255]
        for i in range(0, len(data), 255)
    )
    size = struct.pack("<HH", 143, 24)
    return (
        b"GIF89a"
        + size
        + b"\x80\0\0\0\0\0\xd2\x32\x5a"
        + b","
        + b"\0" * 4
        + size
        + b"\0\x02"
        + blocks
        + b"\0;"
    )


def monthly_action():
    """Locate the live Monthly Challenge menu action.

    The action lives at ``mw.pokemenu > Profile > Monthly Challenge``. Since the
    menu is built dynamically at startup and the action is registered with
    objectName "ankimon_monthly_challenge", we retrieve it by searching through
    the profile_menu actions.
    """
    import Ankimon.menu_buttons as menu_buttons

    profile_menu = menu_buttons.profile_menu

    for action in profile_menu.actions():
        if action.objectName() == "ankimon_monthly_challenge":
            return action

    raise AssertionError("Monthly Challenge action is not found in profile_menu")


def run(scenario):
    from PyQt6.QtWidgets import QApplication, QDialog, QPushButton, QLabel
    from PyQt6.QtCore import QTimer
    import PyQt6.QtMultimedia as audio

    for name in ("QSoundEffect", "QAudioOutput", "QMediaPlayer"):
        setattr(audio, name, MagicMock)
    native_exec = QDialog.exec
    from harness.bootstrap import quiet
    from harness.real_driver import RealDriver
    import requests

    def offline(*args, **kwargs):
        raise requests.exceptions.ConnectionError(
            "monthly regression: controlled network"
        )

    with (
        patch.object(requests, "get", side_effect=offline),
        patch.object(requests, "post", side_effect=offline),
        quiet(),
    ):
        d = RealDriver(
            first_run=True,
            first_encounter=False,
            neuter_network=False,
            settings_overrides={
                "gui.show_sprites_across_ankimon": False,
                "mobile.enabled": False,
                "misc.ankiweb_sync": False,
            },
        )
    QDialog.exec = lambda self: native_exec(self)
    import Ankimon.monthly_challenge.monthly_challenge_window.monthly_challenge as monthly
    import Ankimon.profile_hooks as profiles

    db = d.services.db
    logger = SimpleNamespace(
        log=lambda level, message: print(level, message, flush=True)
    )
    profiles.logger = logger
    db.set_user_data("rate_this", True)
    root = Path(__file__).resolve().parents[2]
    payload = json.loads(
        (root / "assets/challenges/monthly_challenges.json").read_text()
    )[-1]
    # English month names independent of the process locale.
    months = (
        "January",
        "February",
        "March",
        "April",
        "May",
        "June",
        "July",
        "August",
        "September",
        "October",
        "November",
        "December",
    )
    now = datetime.now()
    payload["month"] = f"{months[now.month - 1]} {now.year}"
    iid = payload["pokemon"]["individual_id"]
    response = SimpleNamespace(
        raise_for_status=lambda: None, json=lambda: [copy.deepcopy(payload)]
    )
    queued = []
    d.aqt.mw.taskman.run_in_background = lambda task, done: queued.append((task, done))
    timer_errors = []
    seen = []

    def later(action):
        def checked():
            try:
                action()
            except BaseException as error:
                timer_errors.append(error)
                dialog = QApplication.activeModalWidget()
                if dialog:
                    dialog.reject()

        QTimer.singleShot(0, checked)

    def press(name):
        dialog = QApplication.activeModalWidget()
        assert dialog is not None
        button = dialog.findChild(QPushButton, name)
        assert button is not None, (dialog.windowTitle(), name)
        button.click()

    def press_text(text):
        dialog = QApplication.activeModalWidget()
        assert dialog is not None
        button = next(
            (
                button
                for button in dialog.findChildren(QPushButton)
                if button.text() == text
            ),
            None,
        )
        assert button is not None, (dialog.windowTitle(), text)
        button.click()

    def manual_window():
        """The open Monthly Challenge window; its bridge is called as the page does."""
        from Ankimon.monthly_challenge.monthly_challenge_window.monthly_challenge import (
            MonthlyChallengeWindow,
        )

        open_windows = [
            widget
            for widget in QApplication.topLevelWidgets()
            if isinstance(widget, MonthlyChallengeWindow) and widget.isVisible()
        ]
        assert len(open_windows) == 1, open_windows
        return open_windows[0]

    def decide_manually(choice):
        """Answer the open Monthly Challenge window as its page does after its pop-up."""

        def answer():
            window = manual_window()
            if choice == "close":
                window.bridge.close()  # The Close button: leave without a decision.
            else:
                window.bridge.decide(choice)

        later(answer)

    def announcement_window():
        """The open "Monthly Challenge Begins!" announcement."""
        from Ankimon.monthly_challenge.monthly_challenge_announcement.monthly_challenge_announcement import (
            MonthlyChallengeAnnouncement,
        )

        open_windows = [
            widget
            for widget in QApplication.topLevelWidgets()
            if isinstance(widget, MonthlyChallengeAnnouncement) and widget.isVisible()
        ]
        assert len(open_windows) == 1, open_windows
        return open_windows[0]

    def decide_announcement(choice):
        """Answer the open announcement as its page does after its pop-up."""

        def answer():
            window = announcement_window()
            window.page_ready()  # The page's JS reports in, as in Anki.
            window.bridge.decide(choice)

        later(answer)

    def finish():
        task, done = queued.pop(0)
        # Database access on this thread would violate the fetch-only contract.
        db_methods = (
            "get_user_data",
            "get_pokemon",
            "set_monthly_challenge_state",
            "save_pokemon",
        )
        from contextlib import ExitStack

        with ExitStack() as stack:
            for name in db_methods:
                stack.enter_context(
                    patch.object(
                        db, name, side_effect=AssertionError("worker touched DB")
                    )
                )
            with ThreadPoolExecutor(max_workers=1) as executor:
                future = executor.submit(task)
                assert future.result(timeout=5) is not None
        done(future)
        # Automatic results now leave the worker-completion stack and wait for
        # idle Anki. Deliver the real Qt timer (including its modal loops)
        # before inspecting the award; explicit menu requests finish directly.
        deadline = time.monotonic() + 5
        while getattr(d.services, "_monthly_challenge_request", None) is not None:
            QApplication.processEvents()
            if time.monotonic() >= deadline:
                raise AssertionError(
                    "Monthly challenge result did not finish while Anki was idle"
                )
            time.sleep(0.001)

    def notice_window():
        """The open accepted/rejected notice."""
        from Ankimon.monthly_challenge.monthly_challenge_announcement.monthly_challenge_notice import (
            MonthlyChallengeNotice,
        )

        open_windows = [
            widget
            for widget in QApplication.topLevelWidgets()
            if isinstance(widget, MonthlyChallengeNotice) and widget.isVisible()
        ]
        assert len(open_windows) == 1, open_windows
        return open_windows[0]

    def close_notice(fn):
        def wrapped(*args, **kwargs):
            def dismiss():
                window = notice_window()
                window.page_ready()  # The page's JS reports in, as in Anki.
                window.bridge.close()

            later(dismiss)
            return fn(*args, **kwargs)

        return wrapped

    native_decision = monthly.show_monthly_challenge_dialog

    def decision(*args, **kwargs):
        seen.append("decision")
        decide_announcement("accept")
        return native_decision(*args, **kwargs)

    with (
        patch.object(monthly.requests, "get", return_value=response),
        patch.object(monthly, "show_monthly_challenge_dialog", side_effect=decision),
        patch.object(
            monthly,
            "show_monthly_acceptance_dialog",
            side_effect=close_notice(monthly.show_monthly_acceptance_dialog),
        ),
        patch.object(
            monthly,
            "show_monthly_rejection_dialog",
            side_effect=close_notice(monthly.show_monthly_rejection_dialog),
        ),
    ):
        if scenario == "overlap":

            def nested(*args, **kwargs):
                seen.append("decision")

                def request_again():
                    monthly.check_and_award_monthly_pokemon(logger)
                    assert not queued, "nested dialog started another request"
                    announcement_window().bridge.decide("accept")

                later(request_again)
                return native_decision(*args, **kwargs)

            monthly.show_monthly_challenge_dialog.side_effect = nested
            monthly.check_and_award_monthly_pokemon(logger)
            monthly.check_and_award_monthly_pokemon(logger)
            assert len(queued) == 1
            finish()
            assert seen == ["decision"]
            assert db.get_pokemon(iid) is not None
            assert db.get_user_data("monthly_challenge") == 1

        elif scenario == "profile":
            handler = profiles._on_profile_did_open(True)
            with (
                patch.object(profiles, "show_tip_of_the_day"),
                patch.object(profiles, "setup_ankimon_sync_hooks"),
            ):
                handler()
                old_done = queued.pop()[1]
                old_col = d.aqt.mw.col
                d.aqt.mw.col = SimpleNamespace(path="other.anki2", db=old_col.db)
                handler()
                new_done = queued.pop()[1]
                ready = Future()
                ready.set_result(True)
                old_done(ready)
                assert not queued
                new_done(ready)
                assert len(queued) == 1
                finish()
            assert seen == ["decision"]

        elif scenario in ("refresh", "refresh_switch"):
            from Ankimon import singletons

            original = db.db_path.name
            db.switch_database("monthly-B.db")
            db.set_monthly_challenge_state("keep-B", 2)
            db.switch_database(original)
            refreshed = []

            def refresh():
                """An open screen fails to refresh, or the account changes meanwhile."""
                refreshed.append(True)
                assert db.get_pokemon(iid) is not None
                assert db.get_user_data("monthly_challenge") == 1
                if scenario == "refresh":
                    raise RuntimeError("injected refresh error")
                db.switch_database("monthly-B.db")

            with (
                patch.object(singletons, "notify_stats_changed", side_effect=refresh),
                patch.object(monthly, "show_warning_with_traceback") as warning,
            ):
                monthly.check_and_award_monthly_pokemon(logger)
                finish()
            assert refreshed == [True]
            warning.assert_not_called()
            if scenario == "refresh":
                monthly.show_monthly_acceptance_dialog.assert_called_once()
            else:
                assert db.get_user_data("monthly_challenge_id") == "keep-B"
                assert db.get_user_data("monthly_challenge") == 2
                assert db.get_pokemon(iid) is None
                monthly.show_monthly_acceptance_dialog.assert_not_called()
                db.switch_database(original)
            assert db.get_pokemon(iid) is not None
            assert db.get_user_data("monthly_challenge") == 1

        elif scenario == "reclaim":

            monthly.show_monthly_challenge_dialog.side_effect = (
                lambda *args, **kwargs: decide_announcement("reject")
                or native_decision(*args, **kwargs)
            )
            monthly.check_and_award_monthly_pokemon(logger)
            finish()
            assert db.get_user_data("monthly_challenge") == 2
            monthly.show_monthly_challenge_dialog.reset_mock()
            monthly.check_and_award_monthly_pokemon(logger)
            finish()
            monthly.show_monthly_challenge_dialog.assert_not_called()
            monthly.show_monthly_challenge_dialog.side_effect = decision
            action = monthly_action()
            monthly.check_and_award_monthly_pokemon(logger)
            decide_manually("accept")
            action.trigger()
            assert len(queued) == 1
            finish()
            assert db.get_pokemon(iid) is not None
            assert db.get_user_data("monthly_challenge") == 1
            # Reopening an owned challenge reports progress without a new award.
            monthly.show_monthly_challenge_dialog.reset_mock()
            monthly.check_and_award_monthly_pokemon(logger)
            action.trigger()
            assert len(queued) == 1

            def close_owned_progress():
                """The owned challenge shows its progress, and Accept is off."""
                payload = manual_window().payload
                assert payload["owned"] and not payload["accept_enabled"]
                assert payload["reject_enabled"]
                assert "defeated" in payload["owned_details"]
                manual_window().bridge.close()

            later(close_owned_progress)
            finish()
            monthly.show_monthly_challenge_dialog.assert_not_called()
            assert db.get_pokemon(iid) is not None
            assert db.get_user_data("monthly_challenge") == 1

        elif scenario == "atomic_failure":
            db.set_monthly_challenge_state(iid, 2)
            conn = db._get_connection()
            conn.execute("""CREATE TRIGGER fail_monthly_accept BEFORE INSERT ON user_data
                            WHEN NEW.key = 'monthly_challenge' AND NEW.value = '1'
                            BEGIN SELECT RAISE(ABORT, 'injected monthly state failure'); END""").close()
            conn.commit()
            native_warning = monthly.show_warning_with_traceback
            warnings = []

            def warning(*args, **kwargs):
                def close_error():
                    warnings.append("error")
                    assert db.get_pokemon(iid) is None
                    assert db.get_user_data("monthly_challenge") == 2
                    assert not conn.in_transaction
                    press("ok")

                later(close_error)
                return native_warning(*args, **kwargs)

            import Ankimon.pyobj.error_handler as errors

            action = monthly_action()
            with (
                patch.object(monthly, "show_warning_with_traceback", side_effect=warning),
                patch.object(
                    errors,
                    "load_error_images",
                    return_value={"path": "", "credit": "", "url": ""},
                ),
                patch.object(monthly, "_refresh_collection") as refresh,
            ):
                action.trigger()
                decide_manually("accept")
                finish()
                assert warnings == ["error"]
                refresh.assert_not_called()
                monthly.show_monthly_acceptance_dialog.assert_not_called()
                assert d.services._monthly_challenge_request is None
                conn.execute("DROP TRIGGER fail_monthly_accept").close()
                conn.commit()
                action.trigger()
                decide_manually("accept")
                finish()
                refresh.assert_called_once()
                monthly.show_monthly_acceptance_dialog.assert_not_called()
            assert db.get_pokemon(iid) is not None
            assert db.get_user_data("monthly_challenge") == 1

        elif scenario == "stale_decision":

            def external_award(*args, **kwargs):
                def change_and_reject():
                    owned = monthly.create_monthly_challenge_pokemon(payload["pokemon"])
                    owned["level"] = 70
                    db.save_pokemon(owned)
                    db.set_monthly_challenge_state(iid, 1)
                    announcement_window().bridge.decide("reject")

                later(change_and_reject)
                return native_decision(*args, **kwargs)

            monthly.show_monthly_challenge_dialog.side_effect = external_award
            monthly.check_and_award_monthly_pokemon(logger)
            finish()
            assert db.get_pokemon(iid)["level"] == 70
            assert db.get_user_data("monthly_challenge") == 1

        elif scenario.startswith(("pending_", "tm_")) or scenario == "missing_move_row":
            from harness.fixtures import build_pokemon, seed_db
            from Ankimon.functions.update_main_pokemon import update_main_pokemon
            from Ankimon.singletons import get_items_window

            window = get_items_window()
            pc = window.pc_bridge

            def open_pc(four_moves=False):
                """Open the monthly Pokémon in the PC. Return the moves on the page."""
                moves = ["thundershock", "quickattack"]
                if four_moves:
                    moves += ["tailwhip", "growl"]
                seed_db(
                    {
                        "main": {
                            "species": "Bulbasaur",
                            "level": 10,
                            "individual_id": "monthly-picker-backup",
                        },
                        "box": [
                            {
                                "species": "Pikachu",
                                "level": 50,
                                "individual_id": iid,
                                "moves": moves,
                            }
                        ],
                    },
                    db,
                )
                update_main_pokemon(d.services.main_pokemon)
                db.set_monthly_challenge_state(iid, 1)
                window.load_screen("pc")
                window.show()
                QApplication.processEvents()
                assert "pc" in window.ready_screens
                details = pc.getDetails(iid)
                assert details["ok"], details
                assert [move["m"] for move in details["moves"]] == moves
                return moves

            def new_move(source):
                """A move that the open picker offers and the Pokémon doesn't know."""
                known = {move["id"] for move in pc.getDetails(iid)["moves"]}
                offered = pc.getMoveChoices(iid)[source]
                return next(move["m"] for move in offered if move["id"] not in known)

            def refused(answer):
                assert not answer["ok"] and answer["message"], answer
                return answer

            if scenario == "missing_move_row":
                edits = {
                    "teach": lambda shown, move: pc.teachMove(iid, 0, move, shown),
                    "forget": lambda shown, move: pc.forgetMove(iid, 0, shown),
                    "lock": lambda shown, move: pc.lockMove(iid, "quickattack", True),
                    "favorite": lambda shown, move: pc.setFavorite(iid, True),
                    "rename": lambda shown, move: pc.rename(iid, "Sparky"),
                    "item": lambda shown, move: pc.giveItem(iid, "leftovers"),
                }
                assert db.add_item("leftovers", 1)
                for name, edit in edits.items():
                    shown = json.dumps(open_pc())
                    move = new_move("level")
                    assert db.reject_monthly_challenge(iid)
                    # No refresh: the save itself must notice that the row is gone,
                    # even while the page still shows the Pokémon.
                    assert refused(edit(shown, move))["details"] is None
                    assert db.get_pokemon(iid) is None, (
                        f"Stale {name} recreated the deleted row"
                    )
                    assert db.get_user_data("monthly_challenge") == 2
                assert db.get_item("leftovers")["quantity"] == 1
            elif scenario.startswith("tm_"):
                assert db.add_item("protect", 1, {"type": "TM"})
                before = open_pc(four_moves=True)
                move = new_move("tms")
                assert move == "protect"
                changed_moves = ["thunderbolt", *before[1:]]
                # Saved elsewhere while the player looks at the list.
                fresh = db.get_pokemon(iid)
                fresh.update(level=51, xp=123, nickname="Fresh progress")
                if scenario == "tm_moves_changed":
                    fresh["attacks"] = changed_moves
                assert db.save_pokemon(fresh)
                slot = -1 if scenario == "tm_without_a_slot" else 0
                answer = pc.teachMove(iid, slot, move, json.dumps(before))
                if scenario == "tm_progress":
                    assert answer["ok"], answer
                    expected = ["protect", *before[1:]]
                else:
                    refused(answer)
                    expected = (
                        changed_moves if scenario == "tm_moves_changed" else before
                    )
                saved = db.get_pokemon(iid)
                assert saved["level"] == 51, "The new move overwrote newer progress"
                assert saved["xp"] == 123 and saved["nickname"] == "Fresh progress"
                assert saved["attacks"] == expected
                # The page gets what is saved now, so it can go on from there.
                shown = [move["m"] for move in answer["details"]["moves"]]
                assert shown == expected
            else:
                is_tm = scenario.startswith("pending_tm_")
                replacement = scenario == "pending_tm_replacement_reject"
                rejecting = scenario.endswith("reject")
                before = open_pc(four_moves=replacement)
                payload["pokemon"] = build_pokemon(
                    {
                        "species": "Pikachu",
                        "level": 1,
                        "individual_id": iid,
                    }
                ).to_dict()
                if is_tm:
                    assert db.add_item("protect", 1, {"type": "TM"})
                move = new_move("tms" if is_tm else "level")
                slot = -1 if is_tm and not replacement else 0

                # The challenge arrives while the player chooses a move.
                monthly_action().trigger()
                assert len(queued) == 1
                decide_manually("reject" if rejecting else "close")
                refresh = MagicMock()
                with patch.dict(window._live_refreshers, {"pc": refresh}):
                    finish()
                    QApplication.processEvents()
                assert not timer_errors, timer_errors
                if rejecting:
                    assert db.get_pokemon(iid) is None
                    assert db.get_user_data("monthly_challenge") == 2
                    refresh.assert_called_once_with()
                    refused(pc.getDetails(iid))
                    box = pc.getBox(json.dumps({"show": iid}))
                    assert [mon["id"] for mon in box["pokemon"]] == [
                        "monthly-picker-backup"
                    ]
                else:
                    assert db.get_pokemon(iid)["attacks"] == before
                    assert db.get_user_data("monthly_challenge") == 1
                answer = pc.teachMove(iid, slot, move, json.dumps(before))
                if rejecting:
                    assert refused(answer)["details"] is None
                    assert db.get_pokemon(iid) is None, (
                        "A new move resurrected the rejected reward"
                    )
                    assert db.get_user_data("monthly_challenge") == 2
                else:
                    assert answer["ok"], answer
                    expected = before + [move] if is_tm else [move, *before[1:]]
                    assert db.get_pokemon(iid)["attacks"] == expected
                    assert db.get_user_data("monthly_challenge") == 1

        elif scenario == "sprites":
            import Ankimon.functions.sprite_functions as sprites

            # The pages draw the sprite from the payload: the URL follows the
            # GIF setting, the art is the sprite's visible part, and "Show
            # sprites across Ankimon" removes it entirely.
            path = Path(d.env.user_path) / "wide.gif"
            path.write_bytes(wide_gif())
            with patch.object(
                sprites, "get_sprite_path", return_value=str(path)
            ) as sprite_path:
                offered = monthly._sprite_payload(payload["pokemon"])
                assert offered["url"].endswith("wide.gif"), offered
                # GIF frames carry no alpha; the visible part may be None.
                assert offered["art"] is None or offered["art"][2] > 0, offered
                assert sprite_path.call_args.kwargs["sprite_type"] == "gif"

                d.services.settings.set("gui.gif_in_collection", False)
                still = monthly._sprite_payload(payload["pokemon"])
                d.services.settings.set("gui.gif_in_collection", True)
                assert still["url"].endswith("wide.gif"), still
                assert sprite_path.call_args.kwargs["sprite_type"] == "png"

                print("sprite gif/png ok", flush=True)

    assert not timer_errors, timer_errors
    assert getattr(d.services, "_monthly_challenge_request", None) is None
    print(f"PASS monthly_challenge: {scenario}", flush=True)


def main():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    try:
        import PyQt6.QtWidgets
    except ImportError:
        print("NO_QT: monthly challenge requires the Tier-2 environment")
        return 77
    if len(sys.argv) == 1:
        for scenario in SCENARIOS:
            result = subprocess.run(
                [sys.executable, "-m", "harness.scenarios.monthly_challenge", scenario],
                timeout=45,
            )
            if result.returncode:
                return result.returncode
        return 0
    scenario = sys.argv[1]
    if scenario not in SCENARIOS:
        raise ValueError(scenario)
    faulthandler.dump_traceback_later(30, exit=True)
    run(scenario)
    faulthandler.cancel_dump_traceback_later()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
