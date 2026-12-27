"""Exercise Update Manager through Chromium, WebChannel and a disposable save.

Run with python -m harness.checks.probe_real_update_manager. Only local fixtures
are offered for download. No checkout or installed add-on is ever updated.

It installs, downgrades and fails to install, changes the notification channel,
checks sprites, looks up a pull request, moves with the arrow keys, goes through
the steps before a pre-release, plays every animation, and measures the page at the
three window sizes that docs/design-system.md asks for.
"""

import json
import os
import zipfile
from contextlib import nullcontext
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
    from Ankimon import update_notice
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
        "new": True,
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
        # The page also listens for the press that comes before a real click.
        js(f"""(() => {{
            const target = document.querySelector({json.dumps(selector)});
            target.dispatchEvent(new PointerEvent('pointerdown', {{ bubbles: true }}));
            target.click();
        }})()""")

    def point(selector):
        js(f"""document.querySelector({json.dumps(selector)}).dispatchEvent(
            new PointerEvent('pointermove', {{ pointerType: 'mouse', bubbles: true }}))""")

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

    def expect_result():
        js("""(() => {
            const show = window.onUpdateFinished;
            window.finished = false;
            window.onUpdateFinished = (data) => {
                window.onUpdateFinished = show;
                show(data);
                window.finished = true;
            };
        })()""")

    def result():
        """Where the install began, the dialogue box tells its result and no
        pop-up covers the end of the animation."""
        wait("window.finished")
        assert not shown("#update-modal")
        return text("#update-question")

    def fits(state):
        """Nothing runs off the side, and the dialogue box can be seen whole."""
        for width, height in SIZES:
            window.resize(width, height)
            wait(f"innerWidth === {width}")
            measured = js("""(() => {
                const dialogue = document.querySelector('#update-dialogue');
                dialogue.scrollIntoView({ block: 'nearest' });
                const box = dialogue.getBoundingClientRect();
                const cut = [...document.querySelectorAll('button, h2, h3, .side')]
                    .filter((element) => element.getClientRects().length)
                    .filter((element) => element.getBoundingClientRect().right > innerWidth + 1)
                    .map((element) => element.id || element.textContent);
                return {
                    sideways: document.scrollingElement.scrollWidth - innerWidth,
                    box: box.height > 40 && box.top >= 0 && box.bottom <= innerHeight + 1, cut,
                };
            })()""")
            expected = {"sideways": 0, "box": True, "cut": []}
            assert measured == expected, (state, width, height, measured)
        window.resize(1180, 720)
        wait("innerWidth === 1180")

    def fits_modal(state):
        """A step can be seen whole, with its way out, in every window."""
        for width, height in SIZES:
            window.resize(width, height)
            wait(f"innerWidth === {width}")
            QTest.qWait(60)
            assert js("""(() => {
                const card = document.querySelector('.update-modal-card').getBoundingClientRect();
                const out = document.querySelector('#modal-cancel').getBoundingClientRect();
                return card.left >= 0 && card.right <= innerWidth && out.height > 20
                    && out.top >= 0 && out.bottom <= innerHeight
                    && document.scrollingElement.scrollWidth <= innerWidth;
            })()"""), (state, width, height)
        window.resize(1180, 720)
        wait("innerWidth === 1180")

    def rows_stay_put(state):
        """The help of a row never moves the row away from the mouse."""
        for width, height in (*SIZES, (761, 590)):
            window.resize(width, height)
            wait(f"innerWidth === {width}")
            tops = js("""(() => {
                const rows = [...document.querySelectorAll('.group > .px-row')]
                    .filter((row) => row.getClientRects().length);
                const top = () => Math.round(rows[0].getBoundingClientRect().top);
                document.querySelector('.content-scroll').scrollTop = 0;
                document.querySelector('.update-tab-link, #section-select').focus();
                return [top(), ...rows.map((row) => {
                    row.querySelector('button').focus({ preventScroll: true });
                    return top();
                })];
            })()""")
            assert len(tops) > 1 and len(set(tops)) == 1, (state, width, height, tops)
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
        patch.object(updater, "_download_branch_zip", return_value=None) as branch,
        patch.object(updater, "_fetch_gitignore_patterns", return_value=[]),
        patch.object(updater, "_fetch_submodule_sha", return_value=None),
        patch.object(updater, "_engine_files", return_value=nullcontext({})),
        patch.object(updater, "stamp_addon_mod"),
        patch.object(
            sprite_updater, "update_sprites_with_version", return_value=True
        ) as new_sprites,
    ):
        window.resize(1180, 720)
        window.load_screen(SCREEN_UPDATE)
        window.show()
        wait("document.querySelector('#release-value')?.textContent === '2.5.2-E'")
        assert text("#installed-version") == "2.5.2-E"
        assert text("#installed-from") == "Experimental 18 Dec 2026"
        assert text("#update-question") == "You’re up to date"
        assert not shown("#latest-release-btn")
        capture("experimental")
        for tab in ("pre-release", "experimental", "stable"):
            click(f'[data-release-view="{tab}"]')
        assert db.get_config_value(key) == "experimental"
        assert js("document.querySelector('#channel-select').value") == "experimental"
        assert text("#latest-release-btn") == "Install 2.03"
        assert js(
            "[...document.querySelectorAll('#release-select [role=option] .px-name')].map(el => el.textContent)"
        ) == ["2.03", "2.0"]
        assert text("#update-question").startswith("2.03 is older than your 2.5.2-E.")
        capture("stable")
        fits("stable")
        rows_stay_put("stable")

        # The arrow keys go from the section to the tabs, then down the page.
        js("document.querySelector('.update-tab-link').focus()")
        for key_name, focused in (
            ("ArrowRight", "Stable"),
            ("ArrowUp", "Star on GitHub"),
            ("ArrowDown", "Stable"),
            ("ArrowDown", "2.03"),
            ("ArrowDown", "Release notes"),
            ("ArrowDown", "Install 2.03"),
            ("ArrowDown", "Notify me about"),
            ("ArrowUp", "Install 2.03"),
            ("ArrowLeft", "Releases"),
        ):
            press(key_name)
            assert js("document.activeElement.textContent.trim()") == focused
        click("#latest-release-btn")
        assert "older" in js("document.querySelector('#modal-message').textContent")
        capture("downgrade")
        assert not js("document.querySelector('#modal-confirm').disabled")
        click("#modal-cancel")
        with patch.object(db, "set_config_value", side_effect=OSError("read only")):
            click("#channel-row .px-arrow.previous")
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
        click("#channel-row .px-arrow.previous")
        assert _wait_until(lambda: db.get_config_value(key) == "stable")
        assert session.services.settings.load_config()[key] == "stable"
        archive.assert_not_called()
        reloaded = []
        view.loadFinished.connect(reloaded.append)
        view.reload()
        assert _wait_until(lambda: reloaded) and reloaded[-1]
        wait("document.querySelector('#release-value')?.textContent === '2.03'")
        click("#latest-release-btn")
        expect_result()
        click("#modal-confirm")
        assert "Download failed" in result()
        assert archive.call_count == 1 and archive.call_args.args[0] == "2.03"

        # On another tab only a pop-up can tell. The result waits in the box.
        js("window.onUpdateInstallStarted({ label: '2.03' })")
        click('[data-tab="sprites"]')
        js("window.onUpdateFinished({ success: false, message: 'No connection' })")
        assert shown("#update-modal") and text("#modal-title") == "Update failed"
        click("#modal-confirm")
        assert not shown("#update-modal")
        assert "No connection" not in text("#update-question")
        click('[data-tab="releases"]')
        assert text("#update-question") == "No connection"

        # A failed download leaves the old build installed. Retry with a
        # real local ZIP and check both the new build and the preserved save.
        assert json.loads(manifest.read_text())["version"] == "2.5.2-E"
        archive.return_value = str(stable)
        click("#latest-release-btn")
        expect_result()
        click("#modal-confirm")
        assert result() == "Update complete"
        restart = "Restart Anki to use the new version."
        assert text("#update-detail") == restart
        # Wherever the mouse goes from here, the box doesn't explain that row instead.
        for row in ("#channel-row", "#branch-snooze-row"):
            point(row)
            assert js(f"document.querySelector('{row}').matches('.current')"), row
            assert text("#update-detail") == restart, row
        # Only the version that did install brought new sprites along.
        assert new_sprites.call_count == 1
        wait(
            "document.querySelector('#installed-version').textContent.includes('2.03')"
        )
        assert updater.read_update_state()["source_name"] == "2.03"
        assert save.read_bytes() == b"example progress"
        assert not shown("#latest-release-btn")
        assert db.get_config_value(key) == "stable"

        click('[data-release-view="pre-release"]')
        # The comparison SHA can match main even though a release is installed.
        assert (
            js("document.querySelector('#branch-update-btn').textContent")
            == "Switch to pre-release"
        )
        assert text("#update-question") == "Want to try the newest changes early?"
        assert not js("document.querySelector('#branch-update-btn').disabled")
        click("#branch-update-btn")
        assert js("document.querySelector('#modal-confirm').disabled")
        click("#modal-cancel")

        # On the way to a pre-release, each playful step shows once.
        def confirm_pre_release():
            click("#branch-update-btn")
            assert not js(step), "it is an ordinary pop-up again after a step"
            click("#modal-message input")
            wait("!document.querySelector('#modal-confirm').disabled")
            click("#modal-confirm")

        step = "document.querySelector('.update-modal-card').dataset.step || ''"
        failed = (
            "document.querySelector('#update-question').classList.contains('is-error')"
        )
        go_through = {
            "button": [".kit-spring", ".kit-cap", ".kit-cap"],
            "coat": [".poke-figure"] * 3 + ["#modal-confirm"],
            "parts": [".part-grip"] * 3 + ["#modal-confirm"],
        }
        steps_seen = []
        for name, clicks in go_through.items():
            db.set_user_data(
                "pre_release_steps",
                {"installs": 4 * len(steps_seen), "seen": steps_seen, "last": 0},
            )
            with patch.object(web.random, "choice", return_value=name):
                confirm_pre_release()
                wait(f"({step}) === {json.dumps(name)}")
                fits_modal(name)
                click("#modal-cancel")
                assert db.get_user_data("pre_release_steps")["seen"] == steps_seen
                confirm_pre_release()
                wait(f"({step}) === {json.dumps(name)}")
            branch.reset_mock()
            expect_result()
            for selector in clicks:
                wait(
                    f"document.querySelector({json.dumps(selector)})?.disabled === false"
                )
                # A part needs a moment to land before the next one can be used.
                QTest.qWait(700)
                branch.assert_not_called()
                click(selector)
            assert _wait_until(lambda: branch.called), name
            steps_seen = [*steps_seen, name]
            assert set(db.get_user_data("pre_release_steps")["seen"]) == set(steps_seen)
            result()
            assert js(failed)
        branch.reset_mock()
        expect_result()
        confirm_pre_release()
        assert _wait_until(lambda: branch.called), "no step is left to show"
        result()
        assert js(failed)
        click('[data-tab="developer"]')
        wait("document.querySelector('#source-target-value').textContent === '#1111'")
        capture("developer")
        fits("developer")

        # A number that isn't in the list is looked up on GitHub.
        def search(value):
            js(f"""(() => {{
                const field = document.querySelector('#pr-search');
                field.value = {json.dumps(value)};
                field.dispatchEvent(new Event('input'));
            }})()""")

        highlighted = "document.querySelector('#source-target .current')?.dataset.value"
        click("#source-target-trigger")
        search("1180")
        wait(
            "document.querySelector('#pr-lookup-status').textContent === '#1180 was merged'"
        )
        # An open one joins the list and goes before #1111, which only contains
        # the number. It is asked for once.
        search("111")
        assert js(highlighted) == "1111"
        # The choice is marked by the gold cursor alone, for the mouse as well.
        assert js("""(() => {
            const [option] = document.querySelectorAll('#source-target [role=option]');
            option.classList.remove('current');
            option.dispatchEvent(new PointerEvent('pointermove', { pointerType: 'mouse', bubbles: true }));
            const cursor = getComputedStyle(option.querySelector('.px-name'), '::before');
            return option.classList.contains('current') && cursor.content !== 'none'
                && getComputedStyle(option).backgroundColor === 'rgba(0, 0, 0, 0)';
        })()""")
        wait(f"{highlighted} === '111'")
        press("Enter")
        assert text("#source-target-value") == "#111"
        assert [call.args[0] for call in api.call_args_list].count("pulls/111") == 1
        click("#developer-install-btn")
        assert text("#modal-title") == "Install PR #111?"
        click("#modal-cancel")

        # A tag of a published release is as safe as the release. Others aren't.
        def choose(kind, value):
            js(f"""(() => {{
                const select = document.querySelector('#source-type-select');
                select.value = {json.dumps(kind)};
                select.dispatchEvent(new Event('change'));
            }})()""")
            click("#source-target-trigger")
            click(f'#source-target [data-value="{value}"]')

        for tag, trusted in (("2.03", True), ("2.9-test", False)):
            choose("tag", tag)
            assert shown("#source-badge") != trusted
            click("#developer-install-btn")
            assert text("#modal-title") == f"Install tag {tag}?"
            assert js("document.querySelector('#modal-confirm').disabled") != trusted
            boxes = js("document.querySelectorAll('#modal-message input').length")
            assert boxes == (0 if trusted else 1)
            click("#modal-cancel")

        # The token field is masked and forgets what was typed.
        click("#token-row")
        js("""(() => {
            const field = document.querySelector('#github-token');
            field.value = 'example';
            field.dispatchEvent(new Event('input'));
        })()""")
        assert js("document.querySelector('#github-token').type") == "password"
        assert not js("document.querySelector('#github-token-save').disabled")
        fits("token")
        click('[data-tab="releases"]')
        assert js("document.querySelector('#github-token').value") == ""
        click('[data-tab="developer"]')

        # A Mac whose keychain is locked: the page asks before macOS does.
        api_module = web.github_api
        keep, refusal, entries = "#github-token-keep", [], {}

        def credential(account, value=None):
            if value and refusal:
                raise refusal[0]
            if value:
                entries[account] = value
            return entries.pop(account, "") if value == "" else entries.get(account, "")

        def unlock_keychain(lock_first=False):
            if refusal and str(refusal[-1]) != "Keychain locked":
                raise refusal[-1]
            refusal.clear()

        def save_token():
            js("""(() => {
                const field = document.querySelector('#github-token');
                field.value = 'example';
                field.dispatchEvent(new Event('input'));
            })()""")
            wait("!document.querySelector('#github-token-save').disabled")
            click("#github-token-save")

        closed = "document.querySelector('#update-modal').classList.contains('hidden')"
        focused = "document.activeElement.id"
        with (
            patch.object(api_module, "credential", credential),
            patch.object(api_module, "unlock_keychain", unlock_keychain),
            patch.object(
                api_module,
                "change_token",
                lambda token: api_module.access.replace(token) or "",
            ),
        ):
            # Another system's store has nothing to unlock, and no password helps
            # after another error of the keychain.
            for reason in ("Secret Service error 1", "Keychain error -25307"):
                refusal[:] = [api_module.StoreError(reason)]
                save_token()
                wait(
                    f"document.querySelector('#github-token-feedback').textContent.includes({json.dumps(reason)})"
                )
                wait("!document.querySelector('#github-token-remove').disabled")
                assert js(closed) and not shown(keep), reason

            refusal[:] = [api_module.StoreError("Keychain locked")]
            save_token()
            wait("!" + closed)
            assert text("#modal-title") == "How long should Ankimon keep it?"
            assert js(focused) == "keep-forever"
            for width, height in SIZES:
                window.resize(width, height)
                wait(f"innerWidth === {width}")
                assert js("""['.update-modal-card', '#keep-until-restart'].every((part) => {
                    const box = document.querySelector(part).getBoundingClientRect();
                    return box.top >= 0 && box.bottom <= innerHeight && box.left >= 0 && box.right <= innerWidth;
                })"""), ("keep token", width, height)
            window.resize(1180, 720)
            wait("innerWidth === 1180")
            capture("keep-token")
            for key_name, row in (
                ("ArrowDown", "until-restart"),
                ("ArrowUp", "forever"),
            ):
                press(key_name)
                assert js(focused) == f"keep-{row}"
                assert (
                    js("document.querySelector('#modal-message .current button').id")
                    == f"keep-{row}"
                )

            # Refused for another reason, cancelled, closed, and asked again.
            for number, answer, line in (
                (-25308, "-25308", "Could not save the token (Keychain error -25308)."),
                (-128, "Your keychain is still locked", "Saved until Anki restarts."),
            ):
                refusal[1:] = [api_module.StoreError(f"Keychain error {number}")]
                click("#keep-forever")
                wait(
                    f"document.querySelector('#keep-note').textContent.includes({json.dumps(answer)})"
                )
                assert js(focused) == "keep-forever"
                assert text("#github-token-feedback").startswith(line)
                capture(f"keep-token{number}")
            press("Escape")
            assert js(closed)
            fits("token until restart")
            capture("token-until-restart")
            click(keep)
            stays, refused = "Your keychain stays locked", "Your Mac refused to save it"
            assert text("#keep-until-restart small") == stays
            click("#keep-until-restart")
            assert js(closed) and shown(keep)
            assert api_module.access.current() == "example" and not entries

            refusal[1:] = []
            click(keep)
            click("#keep-forever")
            wait(closed)
            wait(
                "document.querySelector('#github-token-state').textContent === 'Saved'"
            )
            assert list(entries.values()) == ["example"]
            assert text("#toast") == "GitHub token saved"
            assert js(focused) == "token-row"
            assert not js("document.querySelector('#github-access').open")

            # What the pop-up says depends on why the keychain did not take it.
            for reason, first, second in (
                ("Keychain locked", "Your Mac asks for your keychain password", stays),
                (
                    "Keychain error -128",
                    "Your Mac asks for your keychain password",
                    stays,
                ),
                (
                    "Keychain error -25293",
                    "Your Mac locks your keychain, then asks for its password",
                    refused,
                ),
            ):
                js("window.onGitHubAccess({ state: 'anonymous' })")
                status = {"state": "session", "reason": reason}
                js(f"window.onGitHubAccess({json.dumps(status)})")
                click(keep)
                assert text("#keep-note") == first, reason
                assert text("#keep-until-restart small") == second, reason
                press("Escape")
            # And what it says after another try, also without a known reason.
            js("window.onGitHubAccess({ state: 'anonymous' })")
            js("window.onGitHubAccess({ state: 'session', reason: 'Keychain locked' })")
            click(keep)
            for status, said in (
                ({"reason": "Keychain error -25293"}, "To try again, your Mac locks"),
                ({"reason": "Keychain locked"}, "Your keychain is still locked"),
                ({}, "Your Mac did not save it"),
            ):
                js(
                    f"window.onGitHubAccess({json.dumps({'state': 'session', **status})})"
                )
                js("window.onKeychainAnswer({})")
                assert said in text("#keep-note") and "undefined" not in text(
                    "#keep-note"
                )
                assert js("""(() => {
                    const box = document.querySelector('.update-modal-card').getBoundingClientRect();
                    return box.top >= 0 && box.bottom <= innerHeight;
                })()""")
            press("Escape")
            # A late answer leaves another token that is being entered alone.
            js("""(() => {
                const field = document.querySelector('#github-token');
                field.value = 'another';
                field.focus();
                window.onGitHubAccess({ state: 'saved' });
                window.onKeychainAnswer({});
            })()""")
            QTest.qWait(60)
            assert js("document.querySelector('#github-token').value") == "another"
            assert js(focused) == "github-token" and not shown(keep)
            js("document.querySelector('#github-token').value = ''")
            wait("!document.querySelector('#github-token-remove').disabled")
            click("#github-token-remove")
            click("#modal-confirm")
            wait(
                "document.querySelector('#github-token-state').textContent === 'Not set'"
            )
            assert not entries and not shown(keep)
        wait("!document.querySelector('#source-target-trigger').disabled")
        choose("pr", "1111")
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
        click("#modal-message button.px-link")
        assert _wait_until(lambda: window.current_screen == SCREEN_BACKUP)
        pr.assert_not_called()
        window.load_screen(SCREEN_UPDATE)
        wait("!document.querySelector('#developer-install-btn').disabled")
        click("#developer-install-btn")
        assert js("document.querySelector('#modal-message input').checked") is False
        click("#modal-message input")
        wait("!document.querySelector('#modal-confirm').disabled")
        expect_result()
        click("#modal-confirm")
        assert _wait_until(lambda: pr.called)
        assert pr.call_count == 1 and pr.call_args.args[0] == "b" * 40
        assert updater.read_update_state()["source_name"] == "2.03"
        result()
        assert js(failed)

        # Sprites have no version, so their dates stand in for one. Pausing them
        # leaves the updates of Ankimon alone.
        click('[data-tab="sprites"]')
        assert text("#sprites-installed-date") == "19 Dec 2026"
        with patch.object(
            sprite_updater, "calculate_sprite_diff", return_value=sprites
        ):
            click("#sprites-check-btn")
            wait(
                "document.querySelector('#update-question').textContent.startsWith('3 sprites')"
            )
        assert text("#sprites-newest-date") == "20 Dec 2026"
        assert js(
            "[...document.querySelectorAll('#sprites-counts b')].map(el => el.textContent)"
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
        js("document.querySelector('#sprites-install-btn').focus()")
        js("window.onSpritesChecked({ status: 'up_to_date' })")
        assert text("#update-question") == "Your sprites are up to date"
        assert js("document.activeElement.dataset.tab") == "sprites"

        # New sprites found after a profile opens wait here, marked by a sparkle.
        def marks():
            return js("""[...document.querySelectorAll('.px-alert:not([hidden])')]
                .map((mark) => mark.closest('[data-tab]')?.dataset.tab || mark.closest('.nav-menu-item')?.dataset.screen || 'title')""")

        assert marks() == []
        update_notice.set_waiting("sprites", sprites)
        wait("!document.querySelector('[data-tab=sprites] .px-alert').hidden")
        assert marks() == ["title", "update_manager", "sprites"]
        assert not shown("#update-modal")
        assert text("#update-question") == "3 sprites can be updated. Install them now?"
        # A download that fails leaves them waiting.
        js("window.onSpritesFinished({ success: false, message: 'Stopped.' })")
        assert "Stopped." in text("#update-question")
        click('[data-tab="releases"]')
        click('[data-tab="sprites"]')
        update_notice.set_waiting("version", True)
        wait("!document.querySelector('[data-tab=releases] .px-alert').hidden")
        assert text("#update-question") == "3 sprites can be updated. Install them now?"
        assert text("#section-select [value=sprites]") == "Sprites (new)"
        assert js("document.querySelector('#nav-trigger .px-alert').ariaLabel") == (
            "A new version and new sprites are waiting"
        )
        # They come with any version, and the box says so.
        click('[data-tab="developer"]')
        assert "New sprites come with it." in text("#update-detail")
        update_notice.clear_waiting()
        wait("document.querySelector('[data-tab=sprites] .px-alert').hidden")
        assert marks() == []
        assert "New sprites" not in text("#update-detail")
        click('[data-tab="sprites"]')
        js("window.onSpritesChecked({ status: 'up_to_date' })")

        # The arrow moves only while something installs, on the tab it is for.
        moving = "document.querySelector('#pair-arrow').classList.contains('moving')"
        js("window.onUpdateOperation({ kind: 'sprites-check', busy: true })")
        assert not js(moving)
        js("window.onUpdateOperation({ kind: 'sprites-check', busy: false })")
        js("window.onUpdateOperation({ kind: 'sprites-install', busy: true })")
        assert js(moving)
        click('[data-tab="releases"]')
        assert not js(moving)
        click('[data-tab="sprites"]')
        assert js(moving)
        js("window.onSpritesFinished({ success: true, message: 'Done.' })")
        js("window.onUpdateOperation({ kind: 'sprites-install', busy: false })")
        assert not js(moving)

        # Once GitHub's limit is over, the check can be made again.
        access = {"state": "anonymous", "remaining": 0, "limit": 60}
        for reset, button in ((4102444800, "Add GitHub token"), (1, "Try again")):
            js(f"window.onGitHubAccess({json.dumps(access | {'reset': reset})})")
            js("window.onSpritesChecked({ status: 'error', rate_limited: true })")
            assert text(".dialogue-actions button:not(.hidden)") == button

        # A long picker goes on to the next page with the arrow keys.
        many = [{"number": n, "title": f"Example {n}"} for n in range(160, 100, -1)]
        data = {"tags": [], "branches": [], "prs": many, "errors": {}}
        click('[data-tab="developer"]')
        js(f"window.onDeveloperData({json.dumps(data)})")
        choose("pr", "160")
        click("#source-target-trigger")
        press("End")
        assert js(highlighted) == "111"
        press("ArrowDown")
        assert js(highlighted) == "110"
        press("ArrowUp")
        assert js(highlighted) == "111"
        press("Escape")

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

        click('[data-tab="releases"]')
        click('[data-release-view="experimental"]')
        receive(state={"source_type": "branch", "source_name": "main"})
        click("#release-select .custom-select-trigger")
        click('#release-select [data-value="2.5.1-E"]')
        assert text("#update-question") == "Go back to the published 2.5.1-E?"
        click("#release-select .custom-select-trigger")
        click('#release-select [data-value="2.5.2-E"]')
        receive(version="unknown")
        assert text("#update-question") == "Install 2.5.2-E?"

        # Losing only the list of changes doesn't take the update away.
        click('[data-release-view="pre-release"]')
        for error, question in (
            ("rate_limited", "Could not load the recent changes"),
            (None, "An update is ready. Update now?"),
        ):
            receive(
                state={"source_type": "branch", "source_name": "main"},
                main_commits=[] if error else [{"sha": "a" * 7, "message": "One"}] * 2,
                main_commits_error=error,
            )
            assert text("#update-question") == question
            assert shown("#branch-update-btn")

        # Only the newest changes are listed, but all of them are counted.
        receive(
            state={"source_type": "branch", "source_name": "main"},
            main_commit_sha="b" * 40,
            main_commits=[
                {"sha": f"{n:07x}", "message": f"Change {n}"} for n in range(40, 0, -1)
            ],
        )
        assert text("#update-question") == "40 changes are ready. Update now?"
        assert js(
            "[...document.querySelectorAll('#recent-commits a')].map((a) => a.textContent)"
        ) == [f"Change {n}" for n in range(40, 25, -1)]
        assert "only shows the last 15" in text("#recent-limit")
        assert shown("#recent-limit")
        assert js("document.querySelector('#recent-changes').lastElementChild.id") == (
            "recent-limit"
        ), "it is found at the end of the list"
        wait(
            "[...document.fonts].some((font) => font.family.includes('Pokemon GB')"
            " && font.status === 'loaded')"
        )
        fits("a long list of changes")
        receive(
            state={"source_type": "branch", "source_name": "main"},
            main_commit_sha="b" * 40,
            main_commits=[{"sha": "a" * 7, "message": "One"}] * 15,
        )
        assert not shown("#recent-limit"), "nothing is left out"
        click('[data-release-view="experimental"]')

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
        assert not shown("#channel-settings")
        click('[data-tab="developer"]')
        assert not shown("#branch-update-btn")
        assert not shown('[data-developer-view="current"]')
        assert text("#git-info") == "feature-x bbbbbbb"
        click("#git-pull-btn")
        assert text("#modal-title") == "Fast-forward branch feature-x?"
        click("#modal-cancel")

        # Every animation plays from start to finish and leaves the page whole.
        views = {
            "stable": "stable",
            "experimental": "experimental",
            "pre-release": "pre-release",
            "sprites": "sprites",
            "developer": "source",
        }
        # The browser reports it when a size changes while it hands out the last ones,
        # and hands out the rest a frame later. It is a fault only if it never ends.
        js("""window.problems = [];
            window.loops = 0;
            addEventListener('error', (event) => {
                if (event.message.startsWith('ResizeObserver loop') && ++loops < 10) return;
                problems.push(event.message);
            });
            addEventListener('unhandledrejection', (event) => problems.push(String(event.reason)));""")
        whole = """(() => {
            const parts = document.querySelectorAll('.app-container *');
            const boxes = [...document.querySelectorAll('.pair, .side, #update-dialogue, .group, .top-bar, .sidebar')]
                .map((part) => {
                    const box = part.getBoundingClientRect();
                    const style = getComputedStyle(part);
                    return [box.x, box.y, box.width, box.height].map(Math.round)
                        + [style.transform, style.opacity, style.visibility];
                });
            return JSON.stringify([parts.length, document.body.children.length, boxes]);
        })()"""
        receive()
        click('[data-tab="releases"]')
        click('[data-release-view="pre-release"]')  # Draws its list of changes anew.
        before = {}
        for view in ("experimental", "stable"):  # Without an animation
            click(f'[data-release-view="{view}"]')
            QTest.qWait(80)
            before[view] = js(whole)

        # An animation has its styles while it is on the page, and only then (#1285).
        def styles_on():
            return js("""[...document.querySelectorAll('link[href^="animations/"]')]
                .filter((link) => link.sheet && !link.sheet.disabled)
                .map((link) => link.getAttribute('href').slice(11, -4))""")

        def link_of(name):
            return f"document.querySelector('link[href=\"animations/{name}.css\"]')"

        def new_to_the_page(section):
            """An animation of the section whose files are not loaded yet."""
            return next(
                name
                for name in web._ANIMATIONS
                if name.startswith(section) and not js(f"Boolean({link_of(name)})")
            )

        # The section is left before the files are there.
        name = new_to_the_page("developer")
        receive(animations={"developer": name})
        js("""['developer', 'releases'].forEach((tab) => {
            document.querySelector(`[data-tab="${tab}"]`).click();
        })""")
        wait(f"Boolean(window.updateAnimations['{name}'] && {link_of(name)}.sheet)")
        QTest.qWait(40)
        assert styles_on() == [], name

        # The stylesheet comes after the script.
        name = new_to_the_page("sprites")
        receive(animations={"sprites": name})
        js("""(() => {
            const { head } = document;
            head.append = (link, script) => {
                delete head.append;
                script.addEventListener('load', () => setTimeout(() => head.append(link), 20));
                head.append(script);
            };
            document.querySelector('[data-tab="sprites"]').click();
        })()""")
        wait(f"Boolean({link_of(name)}?.sheet)")
        QTest.qWait(40)
        assert styles_on() == [name]
        click('[data-tab="releases"]')
        assert styles_on() == []

        for name, sections in web._ANIMATIONS.items():
            for section in sections:
                rest = "experimental" if section == "stable" else "stable"
                click(f'[data-release-view="{rest}"]')
                receive(animations={section: name})
                js("window.loops = 0")
                click(
                    f'[data-release-view="{section}"]'
                    if section in ("stable", "experimental", "pre-release")
                    else f'[data-tab="{section}"]'
                )
                wait(f"Boolean(window.updateAnimations[{json.dumps(name)}])")
                QTest.qWait(40)
                for phase, percent in (
                    ("checking", 30),
                    ("installing", None),
                    ("installing", 35),
                    ("installing", 100),
                    ("done", None),
                    ("failed", None),
                ):
                    state = {
                        "view": views[sections[0]],  # As a guest, too
                        "section": section,
                        "phase": phase,
                        "percent": percent,
                        "detail": "Extracting files",
                        "installed": "2.5.1-E",
                        "offer": {"type": "release", "name": "2.5.2-E"},
                        "files": {
                            "added": ["items/a.png"],
                            "modified": [],
                            "deleted": [],
                        },
                    }
                    js(f"updateAnimations[{json.dumps(name)}]({json.dumps(state)})")
                    QTest.qWait(30)
                assert shown("#update-question"), name
                click('[data-tab="releases"]')
                click(f'[data-release-view="{rest}"]')
                QTest.qWait(40)
                assert js(whole) == before[rest], (name, section, "left something")
                assert js("window.problems") == [], (name, js("window.problems"))
                assert styles_on() == [], (name, section, "left its styles on")

        # However fast the sections change, an animation is never without its styles (#1285).
        receive(animations={"sprites": "sprites-album"})
        click('[data-tab="sprites"]')
        wait("Boolean(document.querySelector('.album'))")
        js("""(async () => {
            const open = (tab) => document.querySelector(`[data-tab="${tab}"]`).click();
            const styled = () => [...document.querySelectorAll('.album')]
                .every((page) => getComputedStyle(page).position === 'absolute');
            const frame = () => new Promise(requestAnimationFrame);
            window.unstyled = 0;
            for (let turn = 0; turn < 10; turn += 1) {
                open('releases');
                await frame();
                open('sprites');
                await Promise.resolve();  // The animation starts right after the click.
                unstyled += !document.querySelector('.album') || !styled();
                await frame();
            }
            window.switched = true;
        })()""")
        wait("window.switched")
        QTest.qWait(100)
        assert js("window.unstyled") == 0
        assert (
            js("getComputedStyle(document.querySelector('.album')).position")
            == "absolute"
        )

        # What an animation remembers of an earlier visit never spoils the next one. The
        # tape is drawn again, a failure keeps its amount, and two sections that share
        # an animation don't mix up what they install.
        def attributes(selector, name):
            return js(f"""[...document.querySelectorAll({json.dumps(selector)})]
                .map((part) => part.getAttribute({json.dumps(name)}))""")

        receive(
            version="2.5.2-E",
            animations={
                "developer": "developer-tape",
                "sprites": "sprites-booth",
                "experimental": "experimental-trade",
                "pre-release": "experimental-trade",
            },
        )
        click('[data-tab="developer"]')
        wait(
            "Boolean(document.querySelector('.test-tape path.tape')?.getAttribute('d'))"
        )
        tape = attributes(".test-tape path.tape", "d")
        click('[data-tab="releases"]')
        click('[data-tab="developer"]')
        wait("Boolean(document.querySelector('.test-tape'))")
        assert attributes(".test-tape path.tape", "d") == tape

        click('[data-tab="sprites"]')
        wait("Boolean(window.updateAnimations['sprites-booth'])")
        js("window.onUpdateOperation({ kind: 'sprites-install', busy: true })")
        js("window.onSpriteProgress({ percent: 70 })")
        click('[data-tab="releases"]')
        js("window.onSpritesFinished({ success: false, message: 'Stopped.' })")
        js("window.onUpdateOperation({ kind: 'sprites-install', busy: false })")
        click('[data-tab="sprites"]')
        wait("document.querySelectorAll('.fitting-bulb.on').length === 7")

        click('[data-tab="releases"]')
        click('[data-release-view="experimental"]')
        click("#release-select .custom-select-trigger")
        click('#release-select [data-value="2.5.1-E"]')
        wait("Boolean(document.querySelector('.trade img'))")
        with patch.object(window.update_bridge, "_start_query", return_value=True):
            click("#latest-release-btn")
            click("#modal-confirm")
        for view in ("pre-release", "experimental"):
            click(f'[data-release-view="{view}"]')
            wait(f"document.querySelector('.trade')?.dataset.section === '{view}'")
        js("window.onUpdateFinished({ success: true, message: 'Update complete' })")
        updater.resume_sounds_after_update()
        # An older version was installed, so the newest Pokemon was given away.
        assert attributes(".trade img", "src")[0].endswith("/233.png")

        # A section keeps its animation until Anki restarts: while something installs
        # and the player looks at Sprites and comes back, and once it is over.
        def turns():
            return db.execute(
                "SELECT SUM(times_used) FROM update_animations"
            ).fetchone()[0]

        click('[data-tab="releases"]')
        click('[data-release-view="experimental"]')
        window.update_bridge.loadData()
        kept = {}

        def look_around():
            for tab in ("sprites", "releases") * 3:
                click(f'[data-tab="{tab}"]')
                assert _wait_until(lambda: len(styles_on()) == 1), tab
                assert styles_on() == kept.setdefault(tab, styles_on()), (tab, kept)

        look_around()
        before_install = turns()
        # The download goes on for as long as the player looks around.
        with patch.object(window.update_bridge, "_start_query", return_value=True):
            click("#latest-release-btn")
            click("#modal-confirm")
            assert shown("#update-progress")
            look_around()
        # A failure is no turn: whoever saw only that has not seen the animation.
        js("window.onUpdateFinished({ success: false, message: 'Stopped.' })")
        updater.resume_sounds_after_update()
        QTest.qWait(80)
        assert turns() == before_install, "it has not been seen to the end"
        with patch.object(window.update_bridge, "_start_query", return_value=True):
            click("#latest-release-btn")
            click("#modal-confirm")
            assert shown("#update-progress")
            look_around()
        js("window.onUpdateFinished({ success: true, message: 'Update complete' })")
        updater.resume_sounds_after_update()
        assert _wait_until(lambda: turns() == before_install + 1), "it is one turn"
        window.update_bridge.loadData()  # As after every install
        look_around()
        assert turns() == before_install + 1

        # With a side branch followed, the right arrow starts at Stable.
        session.services.settings.set(key, "experimental")
        click('[data-tab="releases"]')
        receive(channel="main", state={"source_type": "branch", "source_name": "feat"})
        click("#channel-row .px-arrow:not(.previous)")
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
