"""Exercise Update Manager through Chromium, WebChannel and a disposable save.

Run with python -m harness.checks.probe_real_update_manager. Only local fixtures
are offered for download. No checkout or installed add-on is ever updated.

It installs, downgrades and fails to install, changes the notification channel,
checks sprites, looks up a pull request, moves with the arrow keys, and measures
the page at the three window sizes that docs/design-system.md asks for.
"""

import json
import os
import zipfile
from pathlib import Path
from unittest.mock import patch

SIZES = ((1180, 720), (840, 590), (420, 640))

from harness.checks.probe_real_webengine import _run_javascript, _wait_until
from harness.real_env import start_real_session


def main():
    session = start_real_session(webengine=True, require_webengine=True)
    from PyQt6.QtCore import QCoreApplication, QEvent
    from PyQt6.QtTest import QTest

    from Ankimon.ankimon_items_web.shop_obj import SCREEN_BACKUP, SCREEN_UPDATE
    from Ankimon.pyobj import (
        sprite_updater,
        update_manager as updater,
        update_manager_web as web,
    )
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
        "pulls/1180": {
            "number": 1180,
            "title": "simplify Settings",
            "state": "closed",
            "merged": True,
            "head": {"sha": "c" * 40, "ref": "settings"},
        },
        "pulls/111": {
            "number": 111,
            "title": "add Item Wishlist",
            "state": "open",
            "head": {"sha": "e" * 40, "ref": "wishlist"},
        },
        "tags?per_page=100": [
            {"name": tag, "zipball_url": tag} for tag in ("2.03", "2.9-test")
        ],
    }
    sprites = {
        "status": "update_available",
        "added": ["front_default/10272.png", "items/metal-alloy.png"],
        "modified": ["front_default/25.png"],
        "deleted": [],
        "remote_sha": "d" * 40,
        "remote_date": "2026-12-20T12:00:00Z",
    }
    sprite_state = Path(web.user_path_sprites).parent / "sprites_update_state.json"
    sprite_state.write_text(json.dumps({"updated_at": 1797681600}), encoding="utf-8")
    window = get_items_window(backup_manager=session.Ankimon.backup_manager)
    view = window.webview_update
    page = view.page()

    def js(script):
        return _run_javascript(page, script)

    def click(selector):
        # The page clears a finished result when the player presses the mouse.
        js(f"""(() => {{
            const target = document.querySelector({json.dumps(selector)});
            target.dispatchEvent(new PointerEvent('pointerdown', {{ bubbles: true }}));
            target.click();
        }})()""")

    def wait(condition):
        assert _wait_until(lambda: js(condition)), (
            condition,
            js("document.body.innerText"),
        )

    def text(selector):
        return js(f"document.querySelector({json.dumps(selector)}).textContent")

    def shown(selector):
        return js(
            f"document.querySelector({json.dumps(selector)}).getClientRects().length > 0"
        )

    def press(key):
        js(f"""document.activeElement.dispatchEvent(new KeyboardEvent('keydown', {{
            key: {json.dumps(key)}, bubbles: true, cancelable: true,
        }}))""")

    def fits(state):
        """Nothing runs off the side, and the dialogue box stays in view."""
        for width, height in SIZES:
            window.resize(width, height)
            wait(f"innerWidth === {width}")
            measured = js("""(() => {
                const box = document.querySelector('#operation-status').getBoundingClientRect();
                const cut = [...document.querySelectorAll('button, h2, h3, #installed-version')]
                    .filter((element) => element.getClientRects().length)
                    .filter((element) => element.getBoundingClientRect().right > innerWidth + 1)
                    .map((element) => element.id || element.textContent);
                return {
                    sideways: document.scrollingElement.scrollWidth - innerWidth,
                    box: box.height > 40 && box.bottom <= innerHeight, cut,
                };
            })()""")
            expected = {"sideways": 0, "box": True, "cut": []}
            assert measured == expected, (state, width, height, measured)
        window.resize(1180, 720)
        wait("innerWidth === 1180")

    def capture(name):
        directory = os.environ.get("ANKIMON_PROOF_SCREENSHOTS")
        if directory:
            Path(directory).mkdir(parents=True, exist_ok=True)
            QTest.qWait(220)
            assert view.grab().save(str(Path(directory) / f"updater-{name}.png"))

    with (
        patch.object(updater, "addon_dir", addon),
        patch.object(web, "manifest_path", manifest),
        patch.object(updater, "_api_get", side_effect=responses.get) as api,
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
        wait("document.querySelector('#release-title')?.textContent === '2.5.2-E'")
        assert text("#installed-version") == "Installed: 2.5.2-E Experimental"
        assert text("#release-status") == "You’re up to date."
        assert not shown("#release-install-btn")
        capture("experimental")
        for tab in ("pre-release", "experimental", "stable"):
            click(f'[data-release-view="{tab}"]')
        assert db.get_config_value(key) == "experimental"
        assert js("document.querySelector('#channel-select').value") == "experimental"
        assert text("#release-install-btn") == "Install 2.03"
        assert js(
            "[...document.querySelectorAll('#release-select [role=option] span:first-child')].map(el => el.textContent)"
        ) == ["2.03", "2.0"]
        assert "Older than your 2.5.2-E" in text("#release-status")
        capture("stable")
        fits("stable")

        # The arrow keys go from the section to the tabs, the list and Install.
        js("document.querySelector('.update-tab-link').focus()")
        for key_name, focused in (
            ("ArrowRight", "Stable"),
            ("ArrowDown", "2.03"),
            ("ArrowDown", "2.0"),
            ("Enter", "Install 2.0"),
            ("ArrowLeft", "2.0"),
            ("ArrowUp", "2.03"),
        ):
            press(key_name)
            assert js("document.activeElement.textContent").startswith(focused)
        click("#release-install-btn")
        assert "older" in js("document.querySelector('#modal-message').textContent")
        capture("downgrade")
        assert not js("document.querySelector('#modal-confirm').disabled")
        click("#modal-cancel")
        with patch.object(db, "set_config_value", side_effect=OSError("read only")):
            click("#channel-previous")
            wait(
                "document.querySelector('#toast').textContent.includes('Could not save')"
            )
            assert updater.get_update_channel() == "experimental"
            assert db.get_config_value(key) == "experimental"
            assert (
                js("document.querySelector('#channel-select').value") == "experimental"
            )
        # Pre-release news needs the main branch, so it can't be picked yet.
        assert js("document.querySelector('#channel-select [value=main]').disabled")
        click("#channel-previous")
        assert _wait_until(lambda: db.get_config_value(key) == "stable")
        assert session.services.settings.load_config()[key] == "stable"
        archive.assert_not_called()
        reloaded = []
        view.loadFinished.connect(reloaded.append)
        view.reload()
        assert _wait_until(lambda: reloaded) and reloaded[-1]
        wait("document.querySelector('#release-title')?.textContent === '2.03'")
        click("#release-install-btn")
        click("#modal-confirm")
        wait("document.querySelector('#modal-title').textContent === 'Update failed'")
        assert archive.call_count == 1 and archive.call_args.args[0] == "2.03"
        click("#modal-confirm")
        assert "Download failed" in text("#help-text")

        # A failed download leaves the old build installed. Retry with a
        # real local ZIP and check both the new build and the preserved save.
        assert json.loads(manifest.read_text())["version"] == "2.5.2-E"
        archive.return_value = str(stable)
        click("#release-install-btn")
        click("#modal-confirm")
        wait("document.querySelector('#modal-title').textContent === 'Update complete'")
        click("#modal-confirm")
        wait(
            "document.querySelector('#installed-version').textContent.includes('2.03')"
        )
        assert updater.read_update_state()["source_name"] == "2.03"
        assert save.read_bytes() == b"example progress"
        assert not shown("#release-install-btn")
        assert db.get_config_value(key) == "stable"

        click('[data-release-view="pre-release"]')
        assert js("document.querySelectorAll('[data-developer-view=main]').length") == 0
        # The comparison SHA can match main even though a release is installed.
        assert (
            js("document.querySelector('#branch-update-btn').textContent")
            == "Switch to pre-release"
        )
        assert text("#active-branch-title") != "Up to date"
        assert not js("document.querySelector('#branch-update-btn').disabled")
        click("#branch-update-btn")
        assert js("document.querySelector('#modal-confirm').disabled")
        click("#modal-cancel")
        click('[data-tab="developer"]')
        wait("!document.querySelector('#developer-install-btn').disabled")
        capture("developer")
        fits("developer")

        # A number that isn't in the list is looked up on GitHub.
        search = """(value) => {
            const field = document.querySelector('#pr-search');
            field.value = value;
            field.dispatchEvent(new Event('input'));
        }"""
        js(f"({search})('1180')")
        wait("document.querySelector('#help-text').textContent === '#1180 was merged.'")
        # An open one joins the list and is chosen over #1111, which only contains
        # the number. It is asked for once.
        js(f"({search})('111')")
        assert text("#source-title") == "#1111"
        wait("document.querySelector('#source-title').textContent === '#111'")
        assert text("#developer-install-btn") == "Install PR #111"
        assert [call.args[0] for call in api.call_args_list].count("pulls/111") == 1
        js(f"({search})('')")

        # A tag of a published release is as safe as the release. Others aren't.
        click('[data-developer-view="tag"]')
        for tag, trusted in (("2.03", True), ("2.9-test", False)):
            click(f'#source-target [data-value="{tag}"]')
            click("#developer-install-btn")
            assert text("#modal-title") == f"Install tag {tag}?", (
                text("#modal-title"),
                js("document.body.innerText"),
            )
            assert js("document.querySelector('#modal-confirm').disabled") != trusted
            switches = js(
                "document.querySelectorAll('#modal-message .px-switch').length"
            )
            assert switches == (0 if trusted else 1)
            click("#modal-cancel")

        # The token field is masked and forgets what was typed.
        click('[data-developer-view="token"]')
        js("""(() => {
            const field = document.querySelector('#github-token');
            field.value = 'example';
            field.dispatchEvent(new Event('input'));
        })()""")
        assert js("document.querySelector('#github-token').type") == "password"
        assert not js("document.querySelector('#github-token-save').disabled")
        fits("token")
        click('[data-developer-view="pr"]')
        assert js("document.querySelector('#github-token').value") == ""
        click('#source-target [data-value="1111"]')
        click("#developer-install-btn")
        assert (
            js("document.querySelector('#modal-title').textContent")
            == "Install PR #1111?"
        )
        assert js("document.activeElement.id") == "modal-cancel"
        assert js("document.querySelector('#modal-confirm').disabled")
        capture("pull-request")
        click("#modal-message .px-switch")
        wait("!document.querySelector('#modal-confirm').disabled")
        click("#modal-message .px-switch")
        assert js("document.querySelector('#modal-confirm').disabled")
        click("#modal-message button.px-link")
        assert _wait_until(lambda: window.current_screen == SCREEN_BACKUP)
        pr.assert_not_called()
        window.load_screen(SCREEN_UPDATE)
        wait("!document.querySelector('#developer-install-btn').disabled")
        click("#developer-install-btn")
        assert (
            js("document.querySelector('#modal-message .px-switch').ariaChecked")
            == "false"
        )
        click("#modal-message .px-switch")
        wait("!document.querySelector('#modal-confirm').disabled")
        click("#modal-confirm")
        assert _wait_until(lambda: pr.called)
        assert pr.call_count == 1 and pr.call_args.args[0] == "b" * 40
        assert updater.read_update_state()["source_name"] == "2.03"
        wait("document.querySelector('#modal-title').textContent === 'Update failed'")
        click("#modal-confirm")

        # Sprites have no version, so their dates stand in for one. Pausing them
        # leaves the updates of Ankimon alone.
        click('[data-tab="sprites"]')
        assert text("#sprites-installed-date") == "19 Dec 2026"
        with patch.object(
            sprite_updater, "calculate_sprite_diff", return_value=sprites
        ):
            click("#sprites-check-btn")
            wait(
                "document.querySelector('#sprites-result-status').textContent === '3 sprites to update'"
            )
        assert text("#sprites-newest-date") == "20 Dec 2026"
        assert js(
            "[...document.querySelectorAll('.sprite-count-value')].map(el => el.textContent)"
        ) == ["2", "1", "0"]
        assert shown("#sprites-install-btn")
        capture("sprites")
        click("#sprites-snooze")
        assert _wait_until(
            lambda: (
                json.loads(sprite_state.read_text(encoding="utf-8"))["snooze_until"] > 0
            )
        )
        assert not (updater.read_update_state() or {}).get("skip_until")

        # The button that was pressed goes away, so the cursor moves on.
        js("document.querySelector('#sprites-check-btn').focus()")
        with patch.object(
            sprite_updater,
            "calculate_sprite_diff",
            return_value={"status": "up_to_date"},
        ):
            js("document.querySelector('#sprites-check-btn').click()")
            wait(
                "document.querySelector('#sprites-result-status').textContent === 'Up to date'"
            )
        assert js("document.activeElement !== document.body")

        # States that need another kind of install, sent as the bridge sends them.
        def receive(**changes):
            data = {
                "releases": web._release_options(
                    [
                        {"name": "2.5.2-E", "published_at": "2026-12-18T08:45:53Z"},
                        {"name": "2.5.1-E", "published_at": None},
                    ],
                    changes.get("version", "2.5.1-E"),
                ),
                "version": "2.5.1-E",
                "channel": "experimental",
                "state": {},
                "main_remote_sha": "a" * 40,
            } | changes
            js(f"window.onUpdateData({json.dumps(data)})")

        def words():
            return js(
                "[...document.querySelectorAll('#release-select [role=option] span:last-child')].map(el => el.textContent)"
            )

        click('[data-tab="releases"]')
        click('[data-release-view="experimental"]')
        receive(state={"source_type": "branch", "source_name": "main"})
        assert words() == ["Newest", ""], "a build of main is not newer than itself"
        receive(version="unknown")
        assert words() == ["Newest", ""]
        assert text("#release-status") == "Available to install."

        # A checkout of a side branch must never offer to install main as its update.
        receive(
            git_clone=True,
            git_info={"branch": "feature-x", "sha": "bbbbbbb"},
            active_branch="feature-x",
            source_type="branch",
            source_name="feature-x",
            local_sha="b" * 40,
            remote_sha="c" * 40,
        )
        click('[data-tab="developer"]')
        click('[data-developer-view="current"]')
        assert text("#active-branch-title") == "feature-x"
        assert not shown("#branch-update-btn")
        assert text("#recent-commits") == "See the changes on GitHub"
        click("#git-pull-btn")
        assert text("#modal-title") == "Fast-forward branch feature-x?"
        click("#modal-cancel")

        # With a side branch followed, the right arrow starts at Stable.
        receive(channel="main", state={"source_type": "branch", "source_name": "feat"})
        click("#channel-next")
        assert _wait_until(lambda: db.get_config_value(key) == "stable")

        window._apply_sprite_visibility(False)
        wait("document.body.classList.contains('ankimon-sprites-hidden')")
        fits("sprites hidden")
        window.close()
        window.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    print("probe_real_update_manager: OK")


if __name__ == "__main__":
    main()
