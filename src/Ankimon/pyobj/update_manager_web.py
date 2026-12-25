import json
import random
import re
import time
import traceback
from pathlib import Path
from urllib.parse import quote

from aqt import mw
from aqt.operations import QueryOp
from PyQt6.QtCore import QObject, QTimer, QUrl, Qt, pyqtSlot
from PyQt6.QtGui import QDesktopServices

from .. import update_notice
from ..resources import manifest_path, user_path_sprites
from ..services import services
from . import github_api
from . import update_manager as updater


_sprite_check_up_to_date = False
# A pull request number as typed: an optional "#", then 1 to 12 digits.
_PR_NUMBER_RE = re.compile(r"#?(\d{1,12})")
# fetch_pull_request's lookup errors that the page words on its own.
_PR_LOOKUP_ERRORS = {"rate_limited", "not_found", "connection"}


# Installing the pre-release starts with a playful step that says what it is: the
# first time, and twice more later on. Each player gets all of them once, in a
# random order. The page draws them (see showPreReleaseStep in update_manager.js).
_PRE_RELEASE_STEPS = ("button", "coat", "parts")
_INSTALLS_BETWEEN_STEPS = 4


# New sprites come with a new version, in the last part of the progress bar.
_VERSION_SHARE = 0.9


# How long the page may take to appear for an update that a pop-up started.
_PAGE_WAIT_MS = 20_000
# How long an animation may take to end. Nothing opens over it in the meantime.
_ENDING_SECONDS = 12


# Every animation of the Update Manager and the sections it may play in, the one it
# was made for first. A section keeps the same one until Anki restarts. The save has a
# table of the ones that have played, so that they take turns from one start to the
# next, and a turn counts in every section. A section shows its own before its guests,
# and Stable has no guests. Each one is a pair of files in
# ankimon_manager_web/update_manager/animations.
_ANIMATIONS = {
    "stable-tumbler": ("stable",),
    "stable-lighthouse": ("stable", "experimental", "pre-release"),
    "stable-barn": ("stable", "experimental"),
    "stable-shoal": ("stable", "experimental"),
    "stable-grotto": ("stable", "experimental"),
    "stable-studio": ("stable", "experimental", "pre-release", "developer"),
    "stable-teddiursa": ("stable", "experimental", "pre-release"),
    "stable-ballet": ("stable", "experimental", "pre-release"),
    "stable-garden": ("stable", "experimental"),
    "experimental-gem": ("experimental", "pre-release", "developer"),
    "experimental-beaker": ("experimental", "pre-release"),
    "experimental-apple": ("experimental", "pre-release"),
    "experimental-weather": ("experimental", "pre-release"),
    "experimental-trade": ("experimental", "pre-release"),
    "experimental-copy": ("experimental",),
    "pre-release-fuse": ("pre-release", "experimental", "developer"),
    "pre-release-metronome": ("pre-release", "experimental", "developer"),
    "pre-release-blackout": ("pre-release", "experimental", "developer"),
    "pre-release-ouch": ("pre-release", "experimental", "developer"),
    "pre-release-tablecloth": ("pre-release", "experimental"),
    "pre-release-heavy": ("pre-release", "experimental", "developer"),
    "pre-release-molt": ("pre-release", "experimental", "developer"),
    "pre-release-crank": ("pre-release", "experimental", "developer"),
    "pre-release-freeze": ("pre-release", "experimental", "developer"),
    "pre-release-toast": ("pre-release", "experimental", "developer"),
    "pre-release-board": ("pre-release", "experimental"),
    "pre-release-fresco": ("pre-release", "experimental", "developer"),
    "developer-tracks": ("developer",),
    "developer-stitches": ("developer", "experimental", "pre-release"),
    "developer-signs": ("developer",),
    "developer-wiring": ("developer", "experimental", "pre-release"),
    "developer-tape": ("developer", "pre-release"),
    "developer-patches": ("developer",),
    "developer-author": ("developer",),
    "developer-shove": ("developer", "experimental", "pre-release"),
    "developer-saw": ("developer", "experimental", "pre-release"),
    "developer-spaghetti": ("developer", "experimental", "pre-release"),
    "developer-armwrestle": ("developer", "experimental", "pre-release"),
    "developer-receipt": ("developer",),
    "developer-blame": ("developer",),
    "developer-bump": ("developer", "experimental", "pre-release"),
    "developer-explain": ("developer",),
    "developer-stamps": ("developer",),
    "developer-closer": ("developer",),
    "developer-semicolon": ("developer",),
    "developer-wheel": ("developer", "experimental", "pre-release"),
    "developer-plunge": ("developer", "experimental", "pre-release"),
    "developer-ages": ("developer", "experimental", "pre-release"),
    "developer-zoom": ("developer", "experimental", "pre-release"),
    "developer-bloat": ("developer", "experimental", "pre-release"),
    "developer-lift": ("developer", "experimental", "pre-release"),
    "developer-backstage": ("developer", "experimental", "pre-release"),
    "developer-limbo": ("developer", "experimental", "pre-release"),
    "developer-fold": ("developer", "experimental", "pre-release"),
    "sprites-squares": ("sprites",),
    "sprites-booth": ("sprites",),
    "sprites-album": ("sprites",),
    "sprites-laundry": ("sprites",),
    "sprites-sunbeam": ("sprites",),
    "sprites-mixup": ("sprites",),
}
_ANIMATION_SECTIONS = ("stable", "experimental", "pre-release", "sprites", "developer")
# The flagship of every section: what a player sees at the very first install there.
# No other section shows it before that, so it is still new.
_OPENING_ANIMATIONS = {
    "stable": "stable-teddiursa",
    "experimental": "stable-barn",
    "pre-release": "pre-release-fuse",
    "sprites": "sprites-laundry",
    "developer": "developer-zoom",
}


def _checked_pre_release_steps(saved):
    """What the save knows about the steps. Anything unusable counts as new.

    ``installs`` counts the pre-releases installed here, ``seen`` names the steps
    the player went through, and ``last`` is the count at the latest of them.
    """
    saved = saved if isinstance(saved, dict) else {}
    installs, last = (
        value if type(value) is int and value >= 0 else 0
        for value in (saved.get("installs"), saved.get("last"))
    )
    seen = saved.get("seen") if isinstance(saved.get("seen"), list) else []
    return {
        "installs": installs,
        "seen": [name for name in _PRE_RELEASE_STEPS if name in seen],
        "last": min(last, installs),
    }


def _due_pre_release_step(steps, on_main):
    """A random step that the player has not seen, if it is time for one.

    The first one is for whoever switches to the pre-release. Someone who was
    on it already meets it later, like the others.
    """
    unseen = [name for name in _PRE_RELEASE_STEPS if name not in steps["seen"]]
    waited = steps["installs"] - steps["last"] >= _INSTALLS_BETWEEN_STEPS
    first = not steps["seen"] and not on_main
    return random.choice(unseen) if unseen and (waited or first) else ""


def _release_options(releases, version):
    """Use the notification checker's tag rules on the list we already fetched."""
    latest = {
        channel: updater.latest_release_for_channel(channel, releases=releases)
        for channel in (updater.CHANNEL_STABLE, updater.CHANNEL_EXPERIMENTAL)
    }
    options = []
    for release in releases:
        name = release["name"]
        channel = updater.channel_of_tag(name)
        options.append(
            {
                "name": name,
                "channel": channel,
                "latest": release is latest[channel],
                "older": updater.is_newer_version(version, name),
                "published_at": release.get("published_at"),
            }
        )
    return options


def _pull_request_entry(number, request):
    """The fields of a fetch_open_prs entry, and nothing else.

    A pull request found by number goes into the same list as the loaded
    ones, so the install path cannot tell where it came from.
    """
    return {
        "number": int(number),
        "title": request.get("title") or "",
        "head_ref": request.get("head_ref") or "",
        "head_sha": request["head_sha"],
    }


class UpdateManagerBridge(QObject):
    """Web UI adapter for the existing updater operations."""

    def __init__(self, window, logger=None):
        super().__init__()
        self._window = window
        self._logger = logger
        self._active_operations = set()
        self._releases = []
        self._tags = []
        self._branches = []
        self._prs = []
        # Open pull requests found by number (lookupPullRequest), keyed by
        # number. Kept apart from the loaded list so a reload keeps them.
        self._looked_up_prs = {}
        self._installed_pr = None
        self._active_branch = "main"
        self._git_clone = False
        self._loaded = None  # What the last loadData found, for _mark_version
        self._animations = None  # The one of every section, until Anki restarts
        self._prompted = None  # What a pop-up outside the page asks to install
        self._offered = None  # The release that it told the player about
        self._ends_at = 0.0  # When the animation of the last install is over
        services._update_on_screen = self._is_on_screen
        self._sprite_diff = None
        self._sprite_thread = None
        self._close_after_sprite_update = False
        self._sprite_check_up_to_date = _sprite_check_up_to_date

    def _log_error(self, message):
        if self._logger:
            self._logger.log("error", message)

    def _send(self, callback, payload):
        script = (
            f"if (typeof window[{json.dumps(callback)}] === 'function') "
            f"window[{json.dumps(callback)}]({json.dumps(payload)});"
        )
        try:
            self._window.webview_update.page().runJavaScript(script)
        except Exception as error:
            self._log_error(
                f"Could not deliver Update Manager event {callback}: {error}"
            )

    @staticmethod
    def _run_on_main(callback):
        if mw is not None and getattr(mw, "taskman", None):
            mw.taskman.run_on_main(callback)
        else:
            callback()

    def _send_from_worker(self, callback, payload):
        try:
            self._run_on_main(lambda: self._send(callback, payload))
        except Exception as error:
            self._log_error(f"Could not queue Update Manager event {callback}: {error}")

    def _report_code_error(self, error):
        details = "".join(
            traceback.format_exception(type(error), error, error.__traceback__)
        )
        self._log_error(f"Update Manager code error: {error}\n{details}")
        self._send(
            "onUpdateCodeError",
            {"message": str(error), "traceback": details},
        )

    @pyqtSlot(result=bool)
    def openGitHub(self):
        opened = QDesktopServices.openUrl(QUrl("https://github.com/h0tp-ftw/ankimon"))
        if not opened:
            self._log_error(
                "Could not open Ankimon's GitHub page in the default browser."
            )
        return opened

    @pyqtSlot(result=bool)
    def openGitHubTokenPage(self):
        return QDesktopServices.openUrl(
            QUrl(
                "https://github.com/settings/personal-access-tokens/new?name=Ankimon+updates"
            )
        )

    @pyqtSlot(str)
    def setGitHubToken(self, token):
        def worker(_col):
            # A credential error must never reach the generic traceback dialog.
            try:
                return github_api.change_token(token)
            except Exception:
                return "storage"

        def done(error):
            self._send("onGitHubTokenChanged", {"error": error})
            # What a pop-up asked for in the meantime still waits for the data.
            if not error or self._prompted:
                self.loadData(refresh_developer=not error)

        if self._active_operations:
            done("busy")
            return
        self._start_query("github-token", worker, done, lambda _: done("storage"))

    @pyqtSlot()
    def unlockKeychain(self):
        # The token in use stays the same, so this neither waits for the lists
        # that load after a save nor loads them again.
        def done(_result):
            self._send("onKeychainAnswer", {})

        self._start_query(
            "keychain", lambda _col: github_api.unlock_and_save(), done, done
        )

    @pyqtSlot(str, result=bool)
    def openGitHubTarget(self, target):
        url = QUrl(target)
        path = url.path()
        if (
            not url.isValid()
            or url.scheme().lower() != "https"
            or url.host().lower() != "github.com"
            or url.userName()
            or url.password()
            or url.port(-1) not in (-1, 443)
            or not (
                path == "/h0tp-ftw/ankimon" or path.startswith("/h0tp-ftw/ankimon/")
            )
        ):
            self._log_error(f"Rejected invalid Update Manager GitHub URL: {target}")
            return False
        opened = QDesktopServices.openUrl(url)
        if not opened:
            self._log_error(f"Could not open GitHub source URL: {target}")
        return opened

    def _start_query(self, operation, worker, success, failure=None, announce=True):
        # announce=False keeps the page's busy state out of it: an operation
        # that changes nothing (a lookup) must not disable the install buttons.
        if operation in self._active_operations:
            return False
        self._active_operations.add(operation)
        if announce:
            self._send("onUpdateOperation", {"kind": operation, "busy": True})

        def finish():
            self._active_operations.discard(operation)
            if announce:
                self._send("onUpdateOperation", {"kind": operation, "busy": False})

        def on_success(result):
            finish()
            try:
                self._send("onGitHubAccess", github_api.access.status())
                success(result)
            except Exception as error:
                self._report_code_error(error)
                if failure:
                    failure(error)

        def on_failure(error):
            finish()
            self._report_code_error(error)
            if failure:
                failure(error)

        try:
            QueryOp(parent=self._window, op=worker, success=on_success).failure(
                on_failure
            ).without_collection().run_in_background()
        except Exception as error:
            finish()
            self._report_code_error(error)
            if failure:
                failure(error)
        return True

    # ---------- "Update Now" in a pop-up outside the page ----------
    def install_from_prompt(self, source_type, source_name, release, without_page):
        """Install what the player chose in a pop-up, as soon as the page can.

        It stays here until the page has loaded and is free, so that closing the
        window still calls it off. ``without_page`` installs it if the page never
        takes it: an update may be the very thing that repairs the page.
        """
        if "install" in self._active_operations:
            return
        prompted = self._prompted = {
            "source_type": source_type,
            "source_name": source_name,
            "without_page": without_page,
            "loaded": False,
        }
        self._offered = release or self._offered
        self._wait_for_page(prompted)
        # A page from earlier asks again. A new one does so by itself.
        self._window.webview_update.page().runJavaScript(
            "if (window.refreshUpdateManager) window.refreshUpdateManager();"
        )

    @pyqtSlot(result="QVariant")
    def takePrompted(self):
        """What the page has to install now, once."""
        prompted = self._prompted
        if not prompted or not prompted["loaded"]:
            return None
        self._prompted = None
        return {key: prompted[key] for key in ("source_type", "source_name")}

    def forget_prompt(self):
        """The player closed the window before the install began."""
        self._prompted = None

    def _wait_for_page(self, prompted):
        def check():
            if self._prompted is not prompted:
                return
            sprites = self._sprite_thread
            if self._active_operations or (sprites and sprites.isRunning()):
                self._wait_for_page(prompted)  # The page is there, and busy.
            else:
                self._install_without_page()

        QTimer.singleShot(_PAGE_WAIT_MS, check)

    def _install_without_page(self):
        prompted, self._prompted = self._prompted, None
        if not prompted or "install" in self._active_operations:
            return
        self._log_error(
            "The Update Manager did not load, so Ankimon updates without it."
        )
        self._active_operations.add("install")
        try:
            self._window.close()
            prompted["without_page"]()
        finally:
            self._active_operations.discard("install")

    def _is_seen(self):
        """True if the page is in front of the player, and not closed or minimized."""
        try:
            return (
                self._window.webview_update.isVisible()
                and not self._window.isMinimized()
            )
        except RuntimeError:  # Qt has deleted the window.
            return False

    def _is_on_screen(self):
        """True while the player watches an install, up to the end of its animation."""
        running = bool(self._prompted) or "install" in self._active_operations
        return self._is_seen() and (running or time.monotonic() < self._ends_at)

    def _with_offered(self, releases):
        """GitHub may not answer again, and what a pop-up offered is known already."""
        offered = self._offered
        if not offered or any(item["name"] == offered["name"] for item in releases):
            return releases
        return [offered, *releases]

    def _tell_outside_page(self, success, message):
        """Say how an install ended if the player can't see the page (#1342)."""
        if self._is_seen():
            return
        if success:
            services.ui.notify(
                "info", "Ankimon was updated. Restart Anki to use the new version."
            )
        else:
            services.ui.notify("warning", f"Ankimon could not be updated. {message}")

    @pyqtSlot(result="QVariant")
    def loadData(self, *, refresh_developer=False):
        # If the shell reopens during verification, the token operation owns
        # the next refresh. Don't race it with the previous credential.
        if "github-token" in self._active_operations:
            return {"pending": True}

        def worker(_col):
            try:
                releases = updater.fetch_releases(per_page=100)
            except Exception:
                releases = []
                releases_error = "api_error"
            else:
                releases_error = updater.consume_api_error()

            git_clone = updater.is_git_clone()
            git_info = updater.get_git_checkout_info() if git_clone else {}
            state = updater.read_update_state() or {}
            source_type = state.get("source_type") or "branch"
            source_name = str(state.get("source_name") or "main")
            if git_clone:
                local_sha = git_info.get("full_sha") or None
                source_type = "branch"
                source_name = git_info.get("branch") or "main"
                if source_name == "HEAD":
                    source_name = "main"
                state = dict(state, commit_sha=local_sha)
                # "git pull" moves the checkout without telling the updater.
                updater.recheck_source("branch", source_name)
            else:
                local_sha = state.get("commit_sha")

            try:
                main_remote_sha = updater.fetch_branch_sha("main")
            except Exception:
                main_remote_sha = None
                main_error = "api_error"
            else:
                main_error = updater.consume_api_error()
                if main_remote_sha is None and main_error is None:
                    main_error = "not_found"

            is_main_source = source_type == "branch" and source_name == "main"
            if (git_clone and source_name == "main") or is_main_source:
                main_commit_sha = local_sha
            else:
                main_commit_sha = state.get("main_commit_sha")
            if not isinstance(main_commit_sha, str):
                main_commit_sha = None
            installed_pr = None
            current_error = None
            if is_main_source:
                current_remote_sha = main_remote_sha
                current_error = main_error
            elif source_type == "pr":
                try:
                    installed_pr = updater.fetch_pull_request(source_name)
                except Exception:
                    installed_pr = None
                    current_remote_sha = None
                    current_error = "api_error"
                else:
                    current_error = updater.consume_api_error()
                    current_remote_sha = (
                        installed_pr.get("head_sha") if installed_pr else None
                    )
                    if current_remote_sha is None and current_error is None:
                        current_error = "not_found"
            else:
                try:
                    current_remote_sha = updater.fetch_source_sha(
                        source_type, source_name
                    )
                except Exception:
                    current_remote_sha = None
                    current_error = "api_error"
                else:
                    current_error = updater.consume_api_error()
                    if current_remote_sha is None and current_error is None:
                        current_error = "not_found"
            if (
                source_type in {"tag", "release"}
                and local_sha == source_name
                and current_remote_sha
            ):
                local_sha = current_remote_sha

            relation = None
            if (
                git_clone
                and local_sha
                and current_remote_sha
                and current_remote_sha != local_sha
            ):
                try:
                    # By commit, so that the list of commits below is the same request.
                    relation = updater.fetch_branch_relation(
                        local_sha, current_remote_sha
                    )
                except Exception:
                    relation = None
                state["git_relation"] = relation

            commit_date = state.get("commit_date")
            if not commit_date:
                try:
                    commit_date = (
                        updater.fetch_commit_date(local_sha) if local_sha else None
                    )
                except Exception:
                    commit_date = None
            main_commit_date = state.get("main_commit_date")
            if not main_commit_date:
                try:
                    main_commit_date = (
                        updater.fetch_commit_date(main_commit_sha)
                        if main_commit_sha
                        else None
                    )
                except Exception:
                    main_commit_date = None
            if not git_clone:
                updater.persist_update_state_commit_metadata(
                    commit_sha=local_sha,
                    commit_date=commit_date,
                    main_commit_sha=main_commit_sha,
                    main_commit_date=main_commit_date,
                )

            commit_cache = {}

            def commits_between(base_sha, head_sha):
                key = (base_sha, head_sha)
                if key not in commit_cache:
                    commit_cache[key] = (
                        updater.fetch_commits_between(*key),
                        updater.consume_api_error(),
                    )
                return commit_cache[key]

            main_commits_error = None
            try:
                if (
                    main_commit_sha
                    and main_remote_sha
                    and main_commit_sha != main_remote_sha
                ):
                    main_commits, main_commits_error = commits_between(
                        main_commit_sha, main_remote_sha
                    )
                elif main_remote_sha and not main_commit_sha:
                    main_commits = updater.fetch_branch_commits("main")
                    main_commits_error = updater.consume_api_error()
                else:
                    main_commits = []
            except Exception:
                main_commits = []
                main_commits_error = "api_error"
            try:
                if local_sha and current_remote_sha and local_sha != current_remote_sha:
                    current_commits, _ = commits_between(local_sha, current_remote_sha)
                else:
                    current_commits = []
            except Exception:
                current_commits = []

            latest_release = releases[0] if releases else None
            latest_release_sha = None
            release_lost_commits = []
            if latest_release and is_main_source and main_commit_sha:
                try:
                    latest_release_sha = updater.fetch_source_sha(
                        "release", latest_release["name"]
                    )
                except Exception:
                    latest_release_sha = None
                if latest_release_sha and latest_release_sha != main_commit_sha:
                    try:
                        release_lost_commits, _ = commits_between(
                            latest_release_sha, main_commit_sha
                        )
                    except Exception:
                        release_lost_commits = []

            installed_at = state.get("installed_at")
            if not isinstance(installed_at, (int, float)) or not installed_at:
                try:
                    path = updater.get_update_state_path()
                    installed_at = path.stat().st_mtime if path.exists() else None
                except OSError:
                    installed_at = None

            sprite_state = self._sprite_state()

            active_branch = (
                "detached"
                if git_clone and git_info.get("branch") == "HEAD"
                else source_name
            )
            if source_type == "pr":
                active_branch = (
                    f"PR #{source_name} — {installed_pr.get('head_ref')}"
                    if installed_pr and installed_pr.get("head_ref")
                    else f"PR #{source_name}"
                )
            elif source_type in {"tag", "release"}:
                active_branch = f"{source_type.capitalize()}: {source_name}"
            show_branch_views = bool(
                not git_clone and not is_main_source and state.get("source_type")
            )
            return {
                "releases": releases,
                "releases_error": releases_error,
                "state": state,
                "git_clone": git_clone,
                "git_info": git_info,
                "active_branch": active_branch,
                "query_branch": source_name,
                "local_sha": local_sha,
                "remote_sha": current_remote_sha,
                "branch_error": current_error,
                "main_remote_sha": main_remote_sha,
                "main_commit_sha": main_commit_sha,
                "main_error": main_error,
                "main_commits": main_commits,
                "main_commits_error": main_commits_error,
                "current_commits": current_commits,
                "compared_release": latest_release["name"]
                if latest_release_sha
                else None,
                "release_lost_commits": release_lost_commits,
                "show_branch_views": show_branch_views,
                "installed_pr": installed_pr,
                "source_type": source_type,
                "source_name": source_name,
                "relation": relation,
                "commit_date": commit_date,
                "main_commit_date": main_commit_date,
                "installed_at": installed_at,
                "sprite_snoozed": sprite_state["paused"],
                "sprites_updated_at": sprite_state["updated_at"],
            }

        def done(data):
            try:
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                version = (
                    manifest.get("version") if isinstance(manifest, dict) else None
                )
                if not isinstance(version, str) or not version:
                    raise ValueError("manifest.json has no valid version")
            except (OSError, ValueError) as error:
                self._log_error(
                    f"Could not read the installed Ankimon version: {error}"
                )
                version = "unknown"
            self._releases = self._with_offered(data["releases"])
            self._git_clone = data["git_clone"]
            self._active_branch = data["active_branch"]
            self._installed_pr = data.get("installed_pr")
            if self._prompted:
                self._prompted["loaded"] = True
            channel = updater.get_update_channel(
                installed_version=version if version != "unknown" else None
            )
            self._send(
                "onUpdateData",
                {
                    **data,
                    "releases": _release_options(self._releases, version),
                    "version": version,
                    "experimental_build": (
                        updater.channel_of_tag(version) == updater.CHANNEL_EXPERIMENTAL
                    ),
                    "channel": channel,
                    "skip_until": (data["state"] or {}).get("skip_until"),
                    "sprite_check_up_to_date": self._sprite_check_up_to_date,
                    "animations": self._section_animations(),
                },
            )
            followed = "branch" if channel == updater.CHANNEL_MAIN else "releases"
            if not data[f"{followed}_error"]:
                self._loaded = (version, data["releases"], data["remote_sha"])
                self._mark_version()
            self.show_waiting_updates()
            if refresh_developer:
                self.loadDeveloperData()

        def failed(error):
            self._send("onUpdateLoadFailed", {"message": str(error)})
            if refresh_developer:
                self.loadDeveloperData()
            self._install_without_page()

        self._start_query("load", worker, done, failed)
        return {"pending": True}

    @staticmethod
    def _sprite_state():
        """When the sprites were last updated, and whether their mark is paused."""
        try:
            path = Path(user_path_sprites).parent / "sprites_update_state.json"
            state = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            state = None
        state = state if isinstance(state, dict) else {}
        until, updated_at = state.get("snooze_until"), state.get("updated_at")
        return {
            "paused": isinstance(until, (int, float)) and time.time() < until,
            "updated_at": updated_at if isinstance(updated_at, (int, float)) else None,
        }

    def _mark_version(self):
        """Mark a newer version in the menus, or take the mark away."""
        if self._loaded:
            version, releases, remote_sha = self._loaded
            channel = updater.get_update_channel(
                installed_version=version if version != "unknown" else None
            )
            update_notice.set_waiting(
                "version",
                updater.is_version_waiting(channel, version, releases, remote_sha),
            )

    def _mark_sprites(self):
        found = self._sprite_diff
        hidden = not found or not found.get("new") or self._sprite_state()["paused"]
        update_notice.set_waiting("sprites", None if hidden else found)

    def show_waiting_updates(self):
        """Tell the page what waits. New sprites can be installed right away then."""
        waiting = update_notice.waiting()
        self._sprite_diff = waiting.get("sprites") or self._sprite_diff
        self._send(
            "onWaitingUpdates",
            {
                "version": bool(waiting.get("version")),
                "sprites": waiting.get("sprites"),
            },
        )

    @pyqtSlot(result="QVariant")
    def loadDeveloperData(self):
        release_order = list(self._releases)

        def worker(_col):
            tags = updater.fetch_tags(per_page=100)
            tag_error = updater.consume_api_error()
            ordered_releases = release_order
            if not ordered_releases:
                try:
                    ordered_releases = updater.fetch_releases(per_page=100)
                    updater.consume_api_error()
                except Exception as error:
                    self._log_error(
                        f"Could not load release order for Update Manager tags: {error}"
                    )
            branches = updater.fetch_branches()
            branch_error = updater.consume_api_error()
            prs = updater.fetch_open_prs()
            pr_error = updater.consume_api_error()
            return {
                "tags": updater.order_tags_by_release_order(tags, ordered_releases),
                "branches": branches,
                "prs": prs,
                "errors": {
                    "tag": tag_error,
                    "branch": branch_error,
                    "pr": pr_error,
                },
            }

        def done(data):
            self._tags = data["tags"]
            self._branches = data["branches"]
            # A pull request found by number stays installable after a reload;
            # when the reload lists it too, the reloaded (fresher) entry wins.
            loaded = {str(entry.get("number")) for entry in data["prs"]}
            self._prs = [
                *data["prs"],
                *(
                    entry
                    for number, entry in self._looked_up_prs.items()
                    if number not in loaded
                ),
            ]
            self._send("onDeveloperData", data)

        def failed(error):
            self._send("onDeveloperLoadFailed", {"message": str(error)})

        self._start_query("developer", worker, done, failed)
        return {"pending": True}

    def _remember_pull_request(self, entry):
        number = str(entry["number"])
        self._looked_up_prs[number] = entry
        prs = [item for item in self._prs if str(item.get("number")) != number]
        self._prs = [*prs, entry]

    @pyqtSlot(str, result="QVariant")
    def lookupPullRequest(self, number):
        """Find one pull request by number, for a search the loaded list misses.

        Replies through window.onPullRequestLookup({number, status, pr?}). The
        status is "open" (pr holds the entry, now installable), "closed",
        "merged", "not_found", "rate_limited", "connection" or "api_error".
        """
        match = (
            _PR_NUMBER_RE.fullmatch(number.strip()) if isinstance(number, str) else None
        )
        if not match or int(match.group(1)) < 1:
            self._send("onPullRequestLookup", {"number": number, "status": "invalid"})
            return {"success": False, "message": "Enter a pull request number."}
        number = str(int(match.group(1)))

        def worker(_col):
            request = updater.fetch_pull_request(number)
            return request, updater.consume_api_error()

        def done(result):
            request, error = result
            reply = {"number": int(number)}
            if not request:
                reply["status"] = (
                    error
                    if error in _PR_LOOKUP_ERRORS
                    else ("not_found" if error is None else "api_error")
                )
            elif request.get("state") == "open":
                entry = _pull_request_entry(number, request)
                self._remember_pull_request(entry)
                reply.update(status="open", pr=entry)
            else:
                reply["status"] = "merged" if request.get("merged") else "closed"
            self._send("onPullRequestLookup", reply)

        def failed(_error):
            self._send(
                "onPullRequestLookup",
                {"number": int(number), "status": "api_error"},
            )

        # One operation per number: a second number is looked up alongside
        # the first, and the same number again waits for the reply already
        # on its way.
        self._start_query(f"pr-lookup:{number}", worker, done, failed, announce=False)
        return {"pending": True}

    def _read_flag(self, key):
        """A yes or no that the player's save remembers. A missing one is no."""
        database = services.db
        if database is None:
            self._log_error(f"Could not read {key}: Ankimon database is unavailable.")
            return False
        try:
            return database.get_user_data(key) in (1, True, "1", "true")
        except Exception as error:
            self._report_code_error(error)
            return False

    def _save_flag(self, key, value):
        database = services.db
        if database is None:
            self._log_error(f"Could not save {key}: Ankimon database is unavailable.")
            return False
        try:
            database.set_user_data(key, 1 if value else 0)
        except Exception as error:
            self._report_code_error(error)
            return False
        return True

    @pyqtSlot(result=bool)
    def getDeveloperWarningHidden(self):
        return self._read_flag("hide_developer_warning")

    @pyqtSlot(bool, result=bool)
    def setDeveloperWarningHidden(self, hidden):
        return self._save_flag("hide_developer_warning", hidden)

    def _section_animations(self):
        """The animation of every section, which stays the same until Anki restarts."""
        if self._animations is None:
            try:
                self._animations = services.db.next_update_animations(
                    _ANIMATIONS, _OPENING_ANIMATIONS
                )
            except Exception as error:
                # An animation is never worth an error message to the player.
                self._log_error(f"Could not read the update animations: {error}")
                self._animations = dict(_OPENING_ANIMATIONS)
        return self._animations

    @pyqtSlot(str)
    def animationPlayed(self, name):
        """Count a turn, so that another animation has the next one after a restart."""
        if name in _ANIMATIONS:
            try:
                services.db.record_update_animation(name)
            except Exception as error:
                self._log_error(f"Could not save the update animations: {error}")

    @pyqtSlot(result=str)
    def getPreReleaseStep(self):
        """The playful step to show before this pre-release install, or ""."""
        state = updater.read_update_state() or {}
        on_main = (state.get("source_type"), state.get("source_name")) == (
            "branch",
            "main",
        )
        return _due_pre_release_step(self._read_pre_release_steps(), on_main)

    @pyqtSlot(str, result=bool)
    def finishPreReleaseStep(self, name):
        """The player went through a step, so it never shows again."""
        steps = self._read_pre_release_steps()
        if name not in _PRE_RELEASE_STEPS or name in steps["seen"]:
            return False
        return self._save_pre_release_steps(
            {**steps, "seen": [*steps["seen"], name], "last": steps["installs"]}
        )

    def _read_pre_release_steps(self):
        saved = None
        if services.db is not None:
            try:
                saved = services.db.get_user_data("pre_release_steps")
            except Exception as error:
                self._report_code_error(error)
        return _checked_pre_release_steps(saved)

    def _save_pre_release_steps(self, steps):
        if services.db is None:
            return False
        try:
            services.db.set_user_data("pre_release_steps", steps)
        except Exception as error:
            self._report_code_error(error)
            return False
        return True

    @pyqtSlot(str, result=bool)
    def setChannel(self, channel):
        # Settings.set updates its cache even when a DB write fails. Verify
        # this choice before the page promises to follow a different channel.
        key = "misc.update_channel"
        if services.db is None:
            return updater.set_update_channel(channel)
        if services.settings is None:
            return False
        config = services.settings.config
        previous = config.get(key)
        if not updater.set_update_channel(channel):
            return False
        try:
            saved = services.db.get_config_value(key) == channel
        except Exception as error:
            saved = False
            self._log_error(f"Could not verify update channel: {error}")
        if saved:
            self._mark_version()
            return True
        if previous is None:
            config.pop(key, None)
        else:
            config[key] = previous
        return False

    @pyqtSlot(bool, result=bool)
    def setBranchSnooze(self, snoozed):
        try:
            updater.set_update_skip_until(time.time() + 604800 if snoozed else 0)
        except Exception as error:
            self._report_code_error(error)
            return False
        if snoozed:
            update_notice.set_waiting("version", False)
        else:
            self._mark_version()
        return True

    @pyqtSlot(bool, result=bool)
    def setSpriteSnooze(self, snoozed):
        state_path = Path(user_path_sprites).parent / "sprites_update_state.json"
        state_data = {}
        if state_path.exists():
            try:
                state_data = json.loads(state_path.read_text(encoding="utf-8"))
            except Exception:
                state_data = {}
        state_data["snooze_until"] = time.time() + 7 * 24 * 60 * 60 if snoozed else 0
        try:
            state_path.write_text(json.dumps(state_data, indent=2), encoding="utf-8")
        except Exception as error:
            self._report_code_error(error)
            return False
        self._mark_sprites()
        return True

    def _resolve_source(self, source_type, source_name):
        source_name = str(source_name or "")
        if source_type == "installed":
            state = updater.read_update_state() or {}
            installed_type = state.get("source_type")
            installed_name = str(state.get("source_name") or "")
            if (
                installed_type == "branch"
                and installed_name
                and installed_name != "main"
            ):
                return {
                    "source_type": "branch",
                    "source_name": installed_name,
                    "label": f"latest {installed_name}",
                }
            if installed_type == "pr" and installed_name.isdigit():
                entry = self._installed_pr or next(
                    (
                        item
                        for item in self._prs
                        if str(item.get("number")) == installed_name
                    ),
                    None,
                )
                if entry:
                    return {
                        "source_type": "pr",
                        "source_name": installed_name,
                        "label": f"PR #{installed_name} ({entry.get('title', '')})",
                        "entry": entry,
                    }
            if installed_type in {"tag", "release"} and installed_name:
                choices = self._releases if installed_type == "release" else self._tags
                entry = next(
                    (item for item in choices if item.get("name") == installed_name),
                    None,
                ) or {
                    "name": installed_name,
                    "zipball_url": (
                        f"https://github.com/h0tp-ftw/ankimon/archive/"
                        f"refs/tags/{quote(installed_name, safe='')}.zip"
                    ),
                }
                return {
                    "source_type": installed_type,
                    "source_name": installed_name,
                    "label": f"latest {installed_type} {installed_name}",
                    "entry": entry,
                }
            raise ValueError("The installed source is not available to update.")
        if source_type == "current" and self._git_clone:
            return {
                "source_type": "current",
                "source_name": "current",
                "label": "current Git branch",
            }
        if source_type == "branch":
            allowed = {entry.get("name") for entry in self._branches}
            if source_name not in allowed and source_name not in {
                "main",
                self._active_branch,
            }:
                raise ValueError("Select a branch from the loaded list.")
            # The label is display only ("Downloading <label>..."). Users know
            # main as "the pre-release"; a Git checkout keeps the branch name.
            if source_name == "main" and not self._git_clone:
                label = (
                    "the latest pre-release"
                    if source_name == self._active_branch
                    else "the pre-release"
                )
            elif source_name == self._active_branch:
                label = f"latest {source_name}"
            else:
                label = f"branch {source_name}"
            return {
                "source_type": "branch",
                "source_name": source_name,
                "label": label,
            }
        if source_type in ("release", "tag"):
            choices = self._releases if source_type == "release" else self._tags
            entry = next(
                (item for item in choices if item.get("name") == source_name),
                None,
            )
            if entry:
                return {
                    "source_type": source_type,
                    "source_name": source_name,
                    "label": f"{source_type} {source_name}",
                    "entry": entry,
                }
        if source_type == "pr":
            entry = next(
                (item for item in self._prs if str(item.get("number")) == source_name),
                None,
            )
            if entry:
                return {
                    "source_type": "pr",
                    "source_name": source_name,
                    "label": f"PR #{entry['number']} ({entry['title']})",
                    "entry": entry,
                }
        raise ValueError("Select a valid update source.")

    @pyqtSlot(str, str, result="QVariant")
    def installUpdate(self, source_type, source_name):
        try:
            # Loaded before the install replaces the files it comes from.
            from .sprite_updater import refresh_sprites, update_sprites_with_version

            source = self._resolve_source(source_type, source_name)
        except ValueError as error:
            return {"success": False, "message": str(error)}
        except Exception as error:
            self._report_code_error(error)
            return {"success": False, "message": str(error)}

        def send_percent(percent):
            self._send_from_worker("onUpdateProgress", {"percent": int(percent)})

        def install():
            source_type = source["source_type"]
            source_name = source["source_name"]
            commit_sha = None
            published_at = None
            previous_state = updater.read_update_state() or {}
            main_commit_sha = previous_state.get("main_commit_sha")
            main_commit_date = previous_state.get("main_commit_date")
            if source_type == "pr":
                entry = source["entry"]
                commit_sha = entry["head_sha"]
                download = lambda progress: updater._download_pr_zip(
                    entry["head_sha"], progress
                )
            elif source_type in ("release", "tag"):
                entry = source["entry"]
                commit_sha = updater.fetch_source_sha(source_type, source_name)
                if not commit_sha:
                    commit_sha = source_name
                published_at = (
                    entry.get("published_at")
                    if source_type == "release"
                    else updater.published_at_for_tag(source_name, self._releases)
                )
                download = lambda progress: updater._download_zip_to_temp(
                    entry["zipball_url"], progress
                )
            elif source_type in ("branch", "current"):
                if source_type == "branch":
                    commit_sha = updater.fetch_branch_sha(source_name)
                download = lambda progress: updater._download_branch_zip(
                    self._active_branch if source_type == "current" else source_name,
                    progress,
                )
            else:
                raise ValueError("Unsupported update source.")

            if source_type == "branch" and source_name == "main":
                main_commit_sha = commit_sha
                main_commit_date = (
                    updater.fetch_commit_date(commit_sha) if commit_sha else None
                )
            elif not main_commit_sha:
                if (
                    previous_state.get("source_type") == "branch"
                    and previous_state.get("source_name") == "main"
                ):
                    main_commit_sha = previous_state.get("commit_sha")
                    main_commit_date = main_commit_date or previous_state.get(
                        "commit_date"
                    )
                else:
                    try:
                        main_commit_sha = updater.fetch_branch_sha("main")
                    except Exception:
                        main_commit_sha = None
                    if main_commit_sha:
                        try:
                            main_commit_date = updater.fetch_commit_date(
                                main_commit_sha
                            )
                        except Exception:
                            main_commit_date = None

            if self._git_clone:
                messages = []

                def status(message):
                    messages.append(message)
                    self._send_from_worker("onUpdateStatus", {"message": message})
                    if message.startswith("Fetching "):
                        percent = 12
                    elif message.startswith(("Fast-forwarding ", "Checking out ")):
                        percent = 60
                    elif message == "Updating submodules...":
                        percent = 85
                    else:
                        return
                    send_percent(percent * _VERSION_SHARE)

                success, message = updater.git_checkout_source(
                    source_type,
                    source_name,
                    status_cb=status,
                )
                return success, message, messages, None

            def progress(current, total):
                if total > 0:
                    send_percent(current / total * 40 * _VERSION_SHARE)

            messages = []

            def status(message):
                messages.append(message)
                if message.startswith("__PROGRESS__"):
                    try:
                        current, total = message[len("__PROGRESS__") :].split("|", 1)
                        total = int(total)
                        percent = int(int(current) / total * 100) if total > 0 else 0
                        send_percent(
                            (40 + min(100, max(0, percent)) * 0.6) * _VERSION_SHARE
                        )
                    except (TypeError, ValueError):
                        pass
                else:
                    self._send_from_worker("onUpdateStatus", {"message": message})

            zip_path = download(progress)
            if not zip_path:
                return (
                    False,
                    "Download failed. Check your internet connection.",
                    [],
                    None,
                )

            success, message, pending_mod = updater.apply_update(
                zip_path,
                source_type,
                source_name,
                commit_sha,
                published_at,
                status_cb=status,
                main_commit_sha=main_commit_sha,
                main_commit_date=main_commit_date,
            )
            return success, message, messages, pending_mod

        def worker(_col):
            result = install()
            sprites = None
            if result[0]:
                self._run_on_main(lambda: installed(result[3]))
                sprites = update_sprites_with_version(
                    lambda percent: send_percent(
                        100 * _VERSION_SHARE + percent * (1 - _VERSION_SHARE)
                    ),
                    lambda message: self._send_from_worker(
                        "onUpdateStatus", {"message": message}
                    ),
                )
            return *result, sprites

        def installed(pending_mod):
            # The sprites can take long, and Anki may close before they are done.
            updater.resume_sounds_after_update()
            if pending_mod:
                updater.stamp_addon_mod(pending_mod)
            self._loaded = None
            update_notice.set_waiting("version", False)
            if not self._git_clone and (
                source["source_type"],
                source["source_name"],
            ) == ("branch", "main"):
                steps = self._read_pre_release_steps()
                self._save_pre_release_steps(
                    {**steps, "installs": steps["installs"] + 1}
                )

        def done(result):
            self._ends_at = time.monotonic() + _ENDING_SECONDS
            success, message, messages, _pending_mod, sprites = result
            if not success:
                updater.resume_sounds_after_update()
            if sprites is not None:
                refresh_sprites()
            if success and sprites is not False:
                self._sprite_diff = None
                self._mark_sprites()
            self._send(
                "onUpdateFinished",
                {
                    "success": success,
                    "message": message,
                    "status": messages[-1] if messages else message,
                    "sprites": sprites,
                    "git": self._git_clone,
                },
            )
            if success:
                self.loadData()
            self._tell_outside_page(success, message)

        def failed(error):
            self._ends_at = time.monotonic() + _ENDING_SECONDS
            updater.resume_sounds_after_update()
            self._send(
                "onUpdateFinished",
                {"success": False, "unexpected": True, "message": str(error)},
            )
            self._tell_outside_page(False, error)

        if "install" in self._active_operations:
            return {
                "success": False,
                "message": "An update is already in progress.",
            }
        self._send(
            "onUpdateInstallStarted",
            {"label": source["label"]},
        )
        # Windows cannot remove a sound file the player still has open.
        updater.pause_sounds_for_update()
        if not self._start_query("install", worker, done, failed):
            return {
                "success": False,
                "message": "An update is already in progress.",
            }
        return {"pending": True}

    @pyqtSlot()
    def checkSprites(self):
        try:
            from .sprite_updater import calculate_sprite_diff
        except Exception as error:
            self._report_code_error(error)
            return

        dest_dir = Path(user_path_sprites)

        def worker(_col):
            return calculate_sprite_diff(
                dest_dir,
                silent=False,
                ignore_snooze=True,
                progress_callback=lambda percent, message: self._send_from_worker(
                    "onSpritesCheckProgress",
                    {"percent": percent, "message": message},
                ),
            )

        def done(result):
            global _sprite_check_up_to_date
            self._sprite_diff = (
                result if result.get("status") == "update_available" else None
            )
            self._sprite_check_up_to_date = result.get("status") == "up_to_date"
            _sprite_check_up_to_date = self._sprite_check_up_to_date
            self._send("onSpritesChecked", result)
            if result.get("status") in ("update_available", "up_to_date"):
                self._mark_sprites()

        def failed(error):
            global _sprite_check_up_to_date
            self._sprite_check_up_to_date = False
            _sprite_check_up_to_date = False
            self._send("onSpritesCheckFailed", {"message": str(error)})

        self._start_query("sprites-check", worker, done, failed)

    @pyqtSlot(result="QVariant")
    def installSprites(self):
        if self._sprite_thread is not None and self._sprite_thread.isRunning():
            return {"success": False, "message": "A sprite update is already running."}
        if not self._sprite_diff:
            return {"success": False, "message": "Check for sprite updates first."}

        try:
            from .sprite_updater import SpriteUpdateDiffThread

            data = self._sprite_diff
            completion = {}
            thread = SpriteUpdateDiffThread(
                data.get("added", []),
                data.get("modified", []),
                data.get("deleted", []),
                data.get("remote_sha"),
                Path(user_path_sprites),
            )
            self._sprite_thread = thread
            self._send(
                "onUpdateOperation",
                {"kind": "sprites-install", "busy": True},
            )
            thread.progress_signal.connect(
                lambda value: self._send_from_worker(
                    "onSpriteProgress", {"percent": value}
                )
            )
            thread.status_signal.connect(
                lambda message: self._send_from_worker(
                    "onSpriteStatus", {"message": message}
                )
            )
            thread.finished_signal.connect(
                lambda success, message: completion.update(
                    success=success, message=message
                ),
                Qt.ConnectionType.DirectConnection,
            )
            thread.finished.connect(
                lambda: mw.taskman.run_on_main(
                    lambda: self._finish_sprite_update(thread, completion)
                )
            )
            thread.start()
        except Exception as error:
            self._sprite_thread = None
            self._send(
                "onUpdateOperation",
                {"kind": "sprites-install", "busy": False},
            )
            self._report_code_error(error)
            return {"success": False, "message": str(error)}
        return {"pending": True}

    def defer_close_for_sprite_update(self):
        thread = self._sprite_thread
        if thread is None or not thread.isRunning():
            return False
        self._close_after_sprite_update = True
        thread.cancel()
        self._send("onSpriteStatus", {"message": "Cancelling sprite update..."})
        return True

    def _finish_sprite_update(self, thread, completion):
        success = completion.get("success", False)
        message = completion.get(
            "message", "Sprite update stopped unexpectedly. Please try again."
        )
        try:
            from .sprite_updater import refresh_sprites

            refresh_sprites()
        except Exception as error:
            self._report_code_error(error)
        if success:
            try:
                manifest_path = (
                    Path(user_path_sprites).parent / "sprites_local_manifest.json"
                )
                if manifest_path.exists():
                    manifest_path.unlink()
            except OSError as error:
                self._report_code_error(error)
            self._sprite_diff = None
            self._mark_sprites()
        try:
            self._send(
                "onSpritesFinished",
                {"success": success, "message": message},
            )
        finally:
            if self._sprite_thread is thread:
                self._sprite_thread = None
            self._send(
                "onUpdateOperation",
                {"kind": "sprites-install", "busy": False},
            )
            if self._close_after_sprite_update:
                self._close_after_sprite_update = False
                self._window.close()
