import re
import time
from typing import Union

from aqt import gui_hooks, mw
from aqt.utils import showWarning

from .resources import addon_ver, addon_dir
from .utils import read_github_file, read_local_file, compare_files, write_local_file
from .pyobj.error_handler import show_warning_with_traceback
from . import update_notice
from .services import services
from .background_ops import call_when_anki_idle, run_query

update_infos_md = addon_dir / "updateinfos.md"


def _log_info(message: str) -> None:
    """Log through the services registry when a logger is wired (production);
    stay silent headless / in tests where ``services.logger`` is None."""
    logger = services.logger
    if logger is not None:
        logger.log("info", message)


_REPO_URL = "https://github.com/h0tp-ftw/ankimon"

# Returned by download_changelog when the release lookup failed transiently:
# show nothing and leave updateinfos.md alone (see download_changelog).
SKIP_CHANGELOG = object()

# Segments of a release body that must pass through untouched: fenced and inline
# code, Markdown links/images, <autolinks>, and bare URLs (group 1, which get
# wrapped as <autolinks> since python-markdown doesn't link bare URLs).
_PROTECTED_RE = re.compile(
    r"```.*?```"
    r"|`[^`\n]*`"
    r"|!?\[[^\]\n]*\]\([^)\n]*\)"
    r"|<[^>\n]*>"
    r"|(https?://[^\s<>()\[\]]*[^\s<>()\[\].,;:!?'\"])",
    re.DOTALL,
)
# GitHub autolinks @user and #123 in release notes; python-markdown doesn't.
_MENTION_RE = re.compile(
    r"(?<![\w@/.])@([A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?)\b"
)
_ISSUE_REF_RE = re.compile(r"(?<![\w/&#])#(\d+)\b")
# The release workflow appends a download link the installed add-on doesn't
# need (the shared notes pipeline cuts it at the same line).
_DOWNLOAD_LINE_RE = re.compile(r"(?im)^\s*(?:\*{1,3})?Download(?:\*{1,3})?:")


def _linkify_github_refs(text: str) -> str:
    text = _MENTION_RE.sub(lambda m: f"[@{m[1]}](https://github.com/{m[1]})", text)
    return _ISSUE_REF_RE.sub(lambda m: f"[#{m[1]}]({_REPO_URL}/issues/{m[1]})", text)


def release_body_to_markdown(body: str) -> str:
    """Turn a GitHub release body into the Markdown the notification renders.

    Keeps the text exactly as published on the release page (#1135) and only
    restores what GitHub's renderer adds on its own: links for ``@user``,
    ``#123`` and bare URLs. The trailing download link is dropped.
    """
    text = body.replace("\r\n", "\n").replace("\r", "\n")
    download = _DOWNLOAD_LINE_RE.search(text)
    if download:
        text = text[: download.start()].rstrip()
        # Drop the horizontal rule the workflow put in front of the link.
        text = re.sub(r"\n\s*(?:\*{3,}|-{3,}|_{3,})\s*$", "", text).rstrip()

    out, last = [], 0
    for match in _PROTECTED_RE.finditer(text):
        out.append(_linkify_github_refs(text[last : match.start()]))
        out.append(f"<{match[1]}>" if match[1] else match[0])
        last = match.end()
    out.append(_linkify_github_refs(text[last:]))
    return "".join(out) + "\n"


def _download_changelog_file():
    github_url = f"https://raw.githubusercontent.com/h0tp-ftw/ankimon/refs/heads/main/assets/changelogs/{addon_ver}.md"
    github_content = read_github_file(github_url)
    if github_content is None:
        github_url = "https://raw.githubusercontent.com/h0tp-ftw/ankimon/refs/heads/main/assets/changelogs/unknown.md"
        github_content = read_github_file(github_url)
    return github_content


def download_changelog():
    """The notes for the installed version, from its published GitHub release.

    The release page is the copy maintainers edit after publishing, so it is the
    source of truth (#1135). The repo's ``assets/changelogs/<ver>.md`` is only the
    fallback for a version with no published release (dev builds, drafts).

    A transient API failure (rate limit, offline) returns ``SKIP_CHANGELOG``
    rather than falling back: the popup shows whenever the text differs from the
    last one shown, so alternating between the two sources would re-pop it.
    """
    try:
        from .pyobj.update_manager import consume_api_error, fetch_release_by_tag

        release = fetch_release_by_tag(addon_ver)
        error = consume_api_error()
        if release is not None:
            body = release.get("body") or ""
            if body.strip():
                return release_body_to_markdown(body)
        elif error != "not_found":
            _log_info(f"Changelog: release lookup failed ({error}); skipping")
            return SKIP_CHANGELOG
        return _download_changelog_file()
    except Exception as e:
        return e


def check_and_show_changelog(online_connectivity: bool, ssh: bool, no_more_news: bool):
    if not (online_connectivity and ssh):
        return

    profile_col = getattr(mw, "col", None)
    generation = getattr(services, "_background_generation", 0)

    def display(result: Union[Exception, str, None]):
        if result is SKIP_CHANGELOG:
            return
        if isinstance(result, Exception):
            show_warning_with_traceback(
                parent=mw, exception=result, message="Error connecting to GitHub:"
            )
            return
        if result is None:
            showWarning("Failed to retrieve Ankimon content from GitHub.")
            return
        local_content = read_local_file(update_infos_md)
        if not compare_files(local_content, result):
            write_local_file(update_infos_md, result)
            # The notification window is Qt — unavailable (nor needed) in the
            # headless tier, so it stays a lazy import. The markdown text goes
            # in raw: the window renders it with the same notes pipeline as
            # the update prompt.
            from .dialog_boxes.update_and_version.update_and_version import (
                UpdateNotificationWindow,
            )

            dialog = UpdateNotificationWindow(result, is_markdown=True)
            if not no_more_news:
                dialog.exec()

    def done(result):
        if generation == getattr(services, "_background_generation", 0) and (
            profile_col is None or mw.col is profile_col
        ):
            call_when_anki_idle(
                lambda: display(result), reason="changelog notification"
            )

    run_query(download_changelog, done, done)


# How long an update pop-up waits for Ankimon to start.
_START_WAIT_SECONDS = 60


def _offer_update(show, reason: str) -> None:
    """Open an update pop-up as soon as Ankimon can also install the update.

    Start-up builds the window that installs it. If that fails or never ends, the
    pop-up comes anyway, because the update may be what repairs it.
    """
    started = time.monotonic()

    def check():
        ready = getattr(services, "startup_finished", False)
        if not (
            ready
            or getattr(services, "_start_failed", False)
            or time.monotonic() - started >= _START_WAIT_SECONDS
        ):
            call_when_anki_idle(check, reason=reason, delay_ms=250)
        # It may have been installed in the Update Manager by now.
        elif update_notice.waiting().get("version"):
            show()

    call_when_anki_idle(check, reason=reason)


def _is_snoozed(state: dict) -> bool:
    """True while a weekly ``skip_until`` snooze (set from either the branch or
    release update prompt) is still active. ``skip_until`` lives in the
    user-editable ``update_state.json``, so a null/non-numeric value must not
    crash the comparison — it's simply treated as "not snoozed"."""
    skip_until = state.get("skip_until")
    return isinstance(skip_until, (int, float)) and time.time() < skip_until


def open_help_window():
    try:
        from .pyobj.help_window import HelpWindow

        help_dialog = HelpWindow()
        help_dialog.exec()
    except Exception as e:
        show_warning_with_traceback(
            parent=mw, exception=e, message="Error in opening Help Guide:"
        )


def check_branch_update(online_connectivity: bool, ssh: bool):
    """Poll GitHub for new commits on the branch this install came from.

    Only acts when ``update_state.json`` records a branch install (defaulting
    to main on fresh installs); honors the weekly ``skip_until`` snooze. On a
    new remote SHA it shows the update prompt with the pending commit feed.
    """
    _log_info(
        f"check_branch_update triggered: online_connectivity={online_connectivity}, ssh={ssh}"
    )
    if not ssh:
        _log_info("check_branch_update exited early: ssh is False")
        return

    from .pyobj.update_manager import read_update_state
    from .resources import addon_ver

    state = read_update_state()
    _log_info(f"check_branch_update: read_update_state={state}")
    if not state or state.get("addon_version") != addon_ver:
        from .pyobj.update_manager import is_git_clone

        if is_git_clone():
            _log_info("check_branch_update exited early: git clone detected")
            return

        # Only branch installs poll a branch SHA. A pre-existing release/tag/PR
        # install has a source_name that is NOT a branch, so fetch_branch_sha
        # would 404 and never persist addon_version — repeating the wasted GitHub
        # round-trip every startup (and risking a release->branch source_type
        # coercion if a tag happened to share a branch name). Fresh installs
        # (no state) still fall through and default to the main branch.
        if state and state.get("source_type") != "branch":
            _log_info(
                "check_branch_update: skipping branch init for non-branch install"
            )
            return

        branch_name = (state.get("source_name") if state else None) or "main"

        # Initialize branch check tracking silently
        def bg_init():
            try:
                from .pyobj.update_manager import (
                    fetch_branch_sha,
                    forget_source,
                    save_update_state,
                )

                # Recorded as the installed commit, so a saved one is too old.
                forget_source("branch", branch_name)
                remote_sha = fetch_branch_sha(branch_name)
                if remote_sha:
                    save_update_state("branch", branch_name, remote_sha)
                return remote_sha
            except Exception as e:
                return e

        run_query(
            bg_init,
            lambda res: _log_info(
                f"Initialized update_state.json for {branch_name} branch: {res}"
            ),
            lambda error: _log_info(
                f"Could not initialize branch update state: {error}"
            ),
        )
        return

    _log_info(
        f"check_branch_update: skip_until={state.get('skip_until')}, current_time={time.time()}"
    )
    # update_state.json is user-editable: a null/non-numeric skip_until must not
    # crash the comparison (keep in sync with UpdateDialog._populate_brrr_ui).
    if _is_snoozed(state):
        _log_info("check_branch_update exited early: skip_until active")
        return

    source_type = state.get("source_type")
    source_name = state.get("source_name") or "main"
    local_sha = state.get("commit_sha")
    _log_info(
        f"check_branch_update: source_type={source_type}, source_name={source_name}, local_sha={local_sha}"
    )

    if source_type != "branch":
        _log_info("check_branch_update exited early: source_type is not branch")
        return

    def bg():
        try:
            from .pyobj.update_manager import fetch_branch_sha, fetch_branch_commits

            remote_sha = fetch_branch_sha(source_name)
            commits = []
            if remote_sha and local_sha != remote_sha:
                # By commit: that answer never changes, so it is only asked for once.
                commits = fetch_branch_commits(remote_sha, local_sha)
            return remote_sha, commits
        except Exception as e:
            return e

    profile_col = getattr(mw, "col", None)
    generation = getattr(services, "_background_generation", 0)

    def done(result):
        if (
            profile_col is None
            or mw.col is not profile_col
            or generation != getattr(services, "_background_generation", 0)
        ):
            return
        if isinstance(result, Exception) or not result:
            return

        remote_sha, commits = result
        if not remote_sha:
            return

        update_notice.set_waiting("version", local_sha != remote_sha)
        if local_sha != remote_sha:
            from .dialog_boxes.update_and_version.update_and_version import (
                show_branch_update_prompt,
            )

            _offer_update(
                lambda: show_branch_update_prompt(source_name, remote_sha, commits),
                reason="branch update notification",
            )

    run_query(bg, done, lambda error: _log_info(f"Branch update check failed: {error}"))


def check_for_update(online_connectivity: bool, ssh: bool):
    """Channel-aware update poll — the profile-open entry point.

    Routes to the right check for the user's selected channel (see update_manager):
    ``main`` reuses the branch-SHA commit poll (:func:`check_branch_update`);
    ``stable`` / ``experimental`` poll the newest release tag *without* / *with*
    the ``-E`` suffix. Kept as a thin dispatcher so the branch poll — and its
    tests — stay exactly as they were.
    """
    if not ssh:
        return

    from .pyobj.update_manager import get_update_channel, CHANNEL_MAIN

    channel = get_update_channel()
    _log_info(f"check_for_update: channel={channel}")
    if channel == CHANNEL_MAIN:
        check_branch_update(online_connectivity, ssh)
    else:
        _poll_release_channel(channel)


def _poll_release_channel(channel: str):
    """Prompt when the newest release on a release channel (stable/experimental)
    is strictly newer than the installed version.

    The installed ``addon_ver`` is the baseline — no per-channel state is needed,
    so once the user updates the same release stops prompting. Dev clones (which
    update via ``git pull``) and the weekly ``skip_until`` snooze are honored.
    """
    from .pyobj.update_manager import (
        is_git_clone,
        latest_release_for_channel,
        is_newer_version,
        read_update_state,
    )

    if is_git_clone():
        _log_info("_poll_release_channel exited early: git clone (use git pull)")
        return

    state = read_update_state() or {}
    if _is_snoozed(state):
        _log_info("_poll_release_channel exited early: skip_until active")
        return

    def bg():
        try:
            return latest_release_for_channel(channel)
        except Exception as e:
            return e

    profile_col = getattr(mw, "col", None)
    generation = getattr(services, "_background_generation", 0)

    def done(result):
        if (
            profile_col is None
            or mw.col is not profile_col
            or generation != getattr(services, "_background_generation", 0)
        ):
            return
        if isinstance(result, Exception) or not result:
            return
        release = result
        tag = release.get("name")
        is_newer = bool(tag) and is_newer_version(tag, addon_ver)
        update_notice.set_waiting("version", is_newer)
        if is_newer:
            from .dialog_boxes.update_and_version.update_and_version import (
                show_release_update_prompt,
            )

            # The prompt's notes go through the same pipeline as the version
            # notes, so the body arrives as the same normalized markdown:
            # GitHub's shortcuts linked, the download boilerplate cut.
            shown = {
                **release,
                "body": release_body_to_markdown(release.get("body") or ""),
            }
            _offer_update(
                lambda: show_release_update_prompt(channel, shown),
                reason="release update notification",
            )

    run_query(
        bg, done, lambda error: _log_info(f"Release update check failed: {error}")
    )


def schedule_branch_update_check(online_connectivity: bool, ssh: bool):
    """Schedule the branch-update poll for after the profile opens.

    Boot scheduling goes through the gui_hooks seam (profile-open path)
    rather than running as a module-level side effect at addon import time.
    The branch updater retains its connectivity gate. The sprite updater runs
    without it because its background request path handles network failures.
    Neither runs when "Allow Background Checks" (``ssh``) is off.
    """

    def _on_profile_open() -> None:
        # Prevent modal dialog collisions on macOS during startup.
        # If the database needs migration, the MigrationDialog is currently
        # blocking the main thread. Spawning update/sprite modals simultaneously
        # will cause a UI deadlock.
        from .services import services

        if services.db is not None and not services.db.is_migrated():
            _log_info("Skipping update checks: Database migration is pending.")
            return

        if online_connectivity:
            try:
                check_for_update(online_connectivity, ssh)
            except Exception as e:
                _log_info(f"Failed to start update check: {e}")
        if not ssh:
            return
        try:
            from .pyobj.sprite_updater import check_for_new_sprites

            check_for_new_sprites()
        except Exception as e:
            _log_info(f"Failed to start sprite update check: {e}")

    gui_hooks.profile_did_open.append(_on_profile_open)
    return _on_profile_open
