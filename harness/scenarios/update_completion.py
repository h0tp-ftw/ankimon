"""Real Qt regression for PR #778's update completion actions.

Run with the Tier-2 environment: python -m harness.scenarios.update_completion
Downloads and installation are controlled; no installed addon files are changed.

The update windows moved to the pixel-UI web page
(dialog_boxes/update_and_version/), so the progress meter is no longer a
QProgressBar: this drives the same flow through the page-bound controllers
and asserts what would be pushed onto the meter.
"""

from pathlib import Path
import tempfile
from threading import Thread
from unittest.mock import patch

from harness.real_driver import RealDriver


def main():
    driver = RealDriver(first_encounter=False)
    from Ankimon.dialog_boxes.update_and_version import (
        update_and_version as ud,
        update_manager as um,
    )
    from Ankimon.pyobj import sprite_updater

    app = driver.env.app
    queue = []
    screenshots = Path(tempfile.mkdtemp(prefix="ankimon-update-completion-"))

    def query(parent, op, success, failure):
        result = []

        def worker():
            try:
                result.append((True, op(None)))
            except Exception as exc:
                result.append((False, exc))

        thread = Thread(target=worker)
        thread.start()
        thread.join()
        while queue:
            queue.pop(0)()
        (success if result[0][0] else failure)(result[0][1])

    def download(*args, progress_cb=None):
        for n in (25, 50, 100):
            progress_cb(n, 100)
        return "controlled-archive.zip"

    def install(*args, status_cb=None, **kwargs):
        for n in (0, 20, 50, 95, 97, 99, 100):
            status_cb(f"__PROGRESS__{n}|100")
            status_cb("Installing files...")
        return True, "Installed", None

    with (
        patch.object(ud, "_start_query_op", query),
        patch.object(driver.aqt.mw.taskman, "run_on_main", queue.append),
        patch.object(um, "apply_update", install),
        patch.object(sprite_updater, "update_sprites_with_version", return_value=None),
    ):
        for release in (None, {"name": "2.1", "zipball_url": "controlled"}):
            for outcome in ("success", "download_failure", "worker_failure"):
                with (
                    patch.object(
                        um, "_download_branch_zip", side_effect=download
                    ) as branch,
                    patch.object(
                        um, "_download_zip_to_temp", side_effect=download
                    ) as archive,
                ):
                    if outcome != "success":
                        effect = (
                            (lambda *a, **k: None)
                            if outcome == "download_failure"
                            else RuntimeError("download failed")
                        )
                        branch.side_effect = archive.side_effect = effect
                    window = ud.UpdateWindow("main", "abcdef123", release=release)
                    sent = []
                    window._send = lambda callback, payload: sent.append(
                        (callback, payload)
                    )
                    assert not window.btn_close.isEnabled()
                    # The real click on Update Now: the same window turns into
                    # the progress window and runs the update there.
                    window._on_update_now()
                    app.processEvents()

                    def pushed(callback):
                        return [
                            payload["percent"]
                            for name, payload in sent
                            if name == callback
                        ]

                    if outcome == "success":
                        values = pushed("setUpdateProgress")
                        assert values == sorted(values), values
                        assert values[-1] == 100 and 40 in values and 90 in values
                        assert window.btn_close.isEnabled()
                        assert window.btn_close._text == "Close Anki"
                        statuses = "".join(
                            payload["text"]
                            for name, payload in sent
                            if name == "setUpdateStatus"
                        )
                        assert "reopen" in statuses
                        assert not window.windowIcon().isNull()
                    else:
                        assert pushed("setUpdateProgress")[-1] == 0
                        assert window.btn_close.isEnabled()
                        assert window.btn_close._text == "Close"
                    channel = "release" if release else "branch"
                    try:
                        window.grab().save(
                            str(screenshots / f"{channel}-{outcome}.png")
                        )
                    except Exception:
                        pass  # offscreen grabs are best-effort
                    with patch.object(driver.aqt.mw, "close") as close_anki:
                        window._on_close_clicked()
                        app.processEvents()
                        assert close_anki.call_count == int(outcome == "success")
                    window.deleteLater()
                    app.processEvents()
                    print(f"PASS {channel} {outcome}: sent={len(sent)} events")
    print(f"Screenshots: {screenshots}")
    print("update_completion: OK")


if __name__ == "__main__":
    main()
