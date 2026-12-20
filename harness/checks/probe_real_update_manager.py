"""Exercise Update Manager through Chromium, WebChannel and a disposable save.

Run with python -m harness.checks.probe_real_update_manager. Only local fixtures
are offered for download. No checkout or installed add-on is ever updated.
"""

import json
import os
import zipfile
from pathlib import Path
from unittest.mock import patch

from harness.checks.probe_real_webengine import _run_javascript, _wait_until
from harness.real_env import start_real_session


def main():
    session = start_real_session(webengine=True, require_webengine=True)
    from PyQt6.QtCore import QCoreApplication, QEvent
    from PyQt6.QtTest import QTest

    from Ankimon.ankimon_items_web.shop_obj import SCREEN_BACKUP, SCREEN_UPDATE
    from Ankimon.pyobj import update_manager as updater, update_manager_web as web
    from Ankimon.singletons import get_items_window

    key = "misc.update_channel"
    db = session.services.db
    session.services.settings.set(key, "experimental")
    db.set_user_data("hide_developer_warning", 1)
    profile = Path(session.user_path)
    addon = profile / "test-addon"
    save = addon / "user_files" / "ankimon.db"
    save.parent.mkdir(parents=True)
    save.write_bytes(b"example progress")
    manifest = addon / "manifest.json"
    manifest.write_text(json.dumps({"version": "2.5.2-E"}), encoding="utf-8")
    stable = profile / "stable.zip"
    with zipfile.ZipFile(stable, "w") as bundle:
        prefix = "ankimon-2.03/src/Ankimon/"
        bundle.writestr(prefix + "__init__.py", "")
        bundle.writestr(prefix + "manifest.json", json.dumps({"version": "2.03"}))
        bundle.writestr(prefix + "user_files/ankimon.db", b"must be ignored")
    responses = {
        "releases?per_page=100": [
            {"tag_name": tag, "zipball_url": tag, "published_at": date}
            for tag, date in (
                ("2.5.2-E", "2026-12-18T08:45:53Z"),
                ("2.5.1-E", "2026-11-21T09:10:24Z"),
                ("2.03", "2026-06-10T16:21:35Z"),
                ("2.0", "2026-05-20T09:28:18Z"),
            )
        ],
        "branches/main": {"commit": {"sha": "a" * 40}},
        "commits?sha=main&per_page=5": [
            {"sha": "a" * 40, "commit": {"message": "Example change"}}
        ],
        "pulls?state=open&per_page=100": [
            {
                "number": 1111,
                "title": "fix: allow Cycle Team to switch to single team member when main is off-team (#1108)",
                "head": {"sha": "b" * 40, "ref": "fix/team"},
            }
        ],
    }
    window = get_items_window(backup_manager=session.Ankimon.backup_manager)
    view = window.webview_update
    page = view.page()

    def js(script):
        return _run_javascript(page, script)

    def click(selector):
        js(f"document.querySelector({json.dumps(selector)}).click()")

    def wait(condition):
        assert _wait_until(lambda: js(condition)), (
            condition,
            js("document.body.innerText"),
        )

    def capture(name):
        directory = os.environ.get("ANKIMON_PROOF_SCREENSHOTS")
        if directory:
            Path(directory).mkdir(parents=True, exist_ok=True)
            QTest.qWait(220)
            assert view.grab().save(str(Path(directory) / f"updater-{name}.png"))

    with (
        patch.object(updater, "addon_dir", addon),
        patch.object(web, "manifest_path", manifest),
        patch.object(updater, "_api_get", side_effect=responses.get),
        patch.object(updater, "_download_zip_to_temp", return_value=None) as archive,
        patch.object(updater, "_download_pr_zip", return_value=None) as pr,
        patch.object(updater, "_fetch_gitignore_patterns", return_value=[]),
        patch.object(updater, "_fetch_submodule_sha", return_value=None),
        patch.object(updater, "_download_and_extract_submodule"),
        patch.object(updater, "stamp_addon_mod"),
    ):
        window.resize(1180, 720)
        window.load_screen(SCREEN_UPDATE)
        window.show()
        wait(
            "document.querySelector('#latest-release-title')?.textContent === 'Experimental 2.5.2-E'"
        )
        capture("experimental")
        click('[data-release-view="stable"]')
        assert db.get_config_value(key) == "experimental"
        assert (
            js("document.querySelector('#latest-release-btn').textContent")
            == "Install 2.03"
        )
        assert js(
            "[...document.querySelectorAll('#release-select [role=option]')].map(el => el.textContent)"
        ) == ["2.03", "2.0"]
        capture("stable")
        click("#latest-release-btn")
        assert "older" in js("document.querySelector('#modal-message').textContent")
        capture("downgrade")
        assert not js("document.querySelector('#modal-confirm').disabled")
        click("#modal-cancel")
        with patch.object(db, "set_config_value", side_effect=OSError("read only")):
            click("#channel-switch")
            wait(
                "document.querySelector('#toast').textContent.includes('Could not save')"
            )
            assert updater.get_update_channel() == "experimental"
            assert db.get_config_value(key) == "experimental"
        click("#channel-switch")
        assert _wait_until(lambda: db.get_config_value(key) == "stable")
        assert session.services.settings.load_config()[key] == "stable"
        archive.assert_not_called()
        reloaded = []
        view.loadFinished.connect(reloaded.append)
        view.reload()
        assert _wait_until(lambda: reloaded) and reloaded[-1]
        wait(
            "document.querySelector('#latest-release-title')?.textContent === 'Stable 2.03'"
        )
        click("#latest-release-btn")
        click("#modal-confirm")
        wait("document.querySelector('#modal-title').textContent === 'Update failed'")
        assert archive.call_count == 1 and archive.call_args.args[0] == "2.03"
        click("#modal-confirm")

        # A failed download leaves the old build installed. Retry with a
        # real local ZIP and check both the new build and the preserved save.
        assert json.loads(manifest.read_text())["version"] == "2.5.2-E"
        archive.return_value = str(stable)
        click("#latest-release-btn")
        click("#modal-confirm")
        wait("document.querySelector('#modal-title').textContent === 'Update complete'")
        click("#modal-confirm")
        wait(
            "document.querySelector('#installed-version').textContent.includes('2.03')"
        )
        assert updater.read_update_state()["source_name"] == "2.03"
        assert save.read_bytes() == b"example progress"
        assert js(
            "document.querySelector('#latest-release-btn').classList.contains('hidden')"
        )
        assert db.get_config_value(key) == "stable"

        click('[data-release-view="pre-release"]')
        assert js("document.querySelectorAll('[data-developer-view=main]').length") == 0
        # The comparison SHA can match main even though a release is installed.
        assert (
            js("document.querySelector('#branch-update-btn').textContent")
            == "Switch to pre-release"
        )
        assert (
            js("document.querySelector('#branch-status').textContent") != "Up to date"
        )
        assert not js("document.querySelector('#branch-update-btn').disabled")
        click("#branch-update-btn")
        assert js("document.querySelector('#modal-confirm').disabled")
        click("#modal-cancel")
        click('[data-tab="developer"]')
        wait("!document.querySelector('#developer-install-btn').disabled")
        capture("developer")
        window.resize(740, 540)
        wait("innerWidth === 740")
        click("#source-target-trigger")
        assert js("""(() => {
            const menu = document.querySelector('#source-target .custom-select-menu');
            const rect = menu.getBoundingClientRect();
            return menu.scrollHeight <= menu.clientHeight + 1 &&
                rect.bottom <= innerHeight && rect.top >= document.querySelector('.top-bar').offsetHeight;
        })()""")
        click("#source-target .custom-select-option")
        click("#developer-install-btn")
        assert (
            js("document.querySelector('#modal-title').textContent")
            == "Install PR #1111?"
        )
        assert js("document.activeElement.id") == "modal-cancel"
        assert js("document.querySelector('#modal-confirm').disabled")
        capture("pull-request")
        click("#modal-message input")
        wait("!document.querySelector('#modal-confirm').disabled")
        click("#modal-message input")
        assert js("document.querySelector('#modal-confirm').disabled")
        click("#modal-message button")
        assert _wait_until(lambda: window.current_screen == SCREEN_BACKUP)
        pr.assert_not_called()
        window.load_screen(SCREEN_UPDATE)
        wait("!document.querySelector('#developer-install-btn').disabled")
        click("#developer-install-btn")
        assert not js("document.querySelector('#modal-message input').checked")
        click("#modal-message input")
        wait("!document.querySelector('#modal-confirm').disabled")
        click("#modal-confirm")
        assert _wait_until(lambda: pr.called)
        assert pr.call_count == 1 and pr.call_args.args[0] == "b" * 40
        assert updater.read_update_state()["source_name"] == "2.03"
        window.close()
        window.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    print("probe_real_update_manager: OK")


if __name__ == "__main__":
    main()
