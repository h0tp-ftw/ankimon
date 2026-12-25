from contextlib import ExitStack, contextmanager
import fnmatch
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import time
import threading
import urllib.request
import urllib.error
from urllib.parse import quote
import zipfile
from pathlib import Path
from typing import Optional

from aqt import mw
from aqt.operations import QueryOp

from .. import engine_install
from ..resources import addon_dir
from ..save_import import (
    _fsync_directory,
    _is_file_lock_error,
    _is_link,
    _retry_on_file_lock,
)
from . import github_api

REPO_OWNER = "h0tp-ftw"
REPO_NAME = "ankimon"
GITHUB_API = github_api.ANKIMON_API
GIT_REMOTE_URL = f"https://github.com/{REPO_OWNER}/{REPO_NAME}.git"
DOWNLOAD_TIMEOUT = 30
USER_AGENT = "Ankimon-Updater (https://github.com/h0tp-ftw/ankimon)"
# The engine commit this version uses. An install reads it from the version it
# downloaded when GitHub cannot be asked, so a test keeps it equal to the submodule.
DEFAULT_SUBMODULE_SHA = "f3092b03fbe1e37d1788ef802dee98906d621e36"
# The in-app updater shipped in v2.0. Installing an older release would strip the
# updater out (older versions predate it), so pre-2.0 versions are filtered from
# the release/tag pickers — going back would break the update feature itself.
MIN_UPDATER_VERSION = (2, 0)
# Refs that may be interpolated into an API path. Tags are version-shaped and
# always match; branch names often do not (``add/foo``, ``agent/bar``), and are
# deliberately refused rather than requested — the branch paths resolve a commit
# SHA first, so rejecting the name only costs an undated install, never a wrong one.
_SAFE_REF_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
_api_request_state = threading.local()


def _rate_limit_response(status, headers, body):
    headers = headers or {}
    remaining = headers.get("X-RateLimit-Remaining", "")
    body_text = body.lower()
    return (
        status == 429
        or (status == 403 and remaining == "0")
        or "rate limit" in body_text
        or "secondary rate" in body_text
    )


def consume_api_error() -> Optional[str]:
    """Return and clear the current thread's last GitHub API error category."""
    error = getattr(_api_request_state, "error", None)
    _api_request_state.error = None
    return error


def _is_safe_ref(ref: Optional[str]) -> bool:
    """Whether ``ref`` may be interpolated into an API path.

    The character class above still admits the dot segments ``.`` and ``..``,
    which a URL normaliser resolves away *before* the request is sent — so
    ``commits/..`` would address the repo endpoint rather than a commit. No real
    Git ref can contain either (``git check-ref-format`` rejects a component
    starting with ``.`` and any ``..``), so refusing them costs nothing and lets
    the guard actually mean what it says: anything not plainly a ref fails
    closed, and the install goes undated rather than mis-dated.
    """
    if not ref or not _SAFE_REF_RE.match(ref):
        return False
    return not ref.startswith(".") and ".." not in ref


def _is_safe_branch_ref(ref: Optional[str]) -> bool:
    if not isinstance(ref, str) or not ref or len(ref) > 255 or "\\" in ref:
        return False
    if any(ord(char) < 32 for char in ref):
        return False
    return all(part not in {"", ".", ".."} for part in ref.split("/"))


# Auto-update channels (user-selectable in the update dialog). "stable" and
# "experimental" are release channels told apart by the tag suffix — an
# experimental release tag ends in "-E" (e.g. "2.02-E"), a stable one does not
# (e.g. "2.03"). "main" tracks the main branch HEAD via the branch-SHA poll.
CHANNEL_STABLE = "stable"
CHANNEL_EXPERIMENTAL = "experimental"
CHANNEL_MAIN = "main"
UPDATE_CHANNELS = (CHANNEL_STABLE, CHANNEL_EXPERIMENTAL, CHANNEL_MAIN)


def _git_repo_root() -> Optional[Path]:
    """Return the root of the Ankimon git checkout that contains the addon, else None.

    For a GitHub clone the addon is ``src/Ankimon`` nested in the repo, so the
    ``.git`` directory sits two levels *above* ``addon_dir`` at the repo root —
    hence the upward parent walk. ``resolve()`` first follows the dev symlink
    from ``addons21/`` into the repo so those parents land on the real repo root.

    A ``.git`` alone is not enough: the repo must actually be an Ankimon checkout,
    i.e. its ``src/Ankimon`` must be this very addon directory. Anki's data folder
    (or a user's home) can itself be under an unrelated git repo, and running
    ``git fetch``/``git checkout`` of Ankimon's history inside *that* repo would
    replace its working tree. Such installs are plain installs: the archive
    updater serves them and the release polls stay on.
    """
    try:
        base = Path(addon_dir).resolve()
    except Exception:
        base = Path(addon_dir)
    for d in [base, *list(base.parents)[:3]]:
        # .exists() rather than .is_dir(): in git worktrees and some submodule
        # layouts ".git" is a *file* (containing "gitdir: ..."), not a directory.
        if not (d / ".git").exists():
            continue
        # samefile (inode identity) rather than comparing resolved path strings:
        # resolve() does not fold case, so a mis-cased symlink on macOS/Windows
        # would compare unequal and hand a real checkout to the archive updater.
        try:
            if os.path.samefile(d / "src" / "Ankimon", base):
                return d
        except OSError:
            pass
        return None
    return None


def is_git_clone() -> bool:
    """True if Ankimon runs from a git working tree.

    Git detection is independent of developer mode: the archive installer must
    never overwrite a checkout. The updater dialog stays available for clones,
    but routes selections through safe Git operations instead.
    """
    return _git_repo_root() is not None


def get_git_checkout_info() -> dict:
    """Return lightweight display information for the updater's Git mode."""
    root = _git_repo_root()
    info = {
        "is_git": root is not None,
        "branch": "",
        "sha": "",
        "full_sha": "",
        "dirty": False,
    }
    if root is None or shutil.which("git") is None:
        return info

    # Called synchronously while the updater dialog is being built, so the three
    # probes share ONE 10s budget: on a timeout the banner shows "unknown" and the
    # checkout helpers re-run their own (authoritative) checks before touching
    # anything.
    deadline = time.monotonic() + 10

    def _git(*args):
        return subprocess.run(
            ["git", "-C", str(root), *args],
            capture_output=True,
            text=True,
            timeout=max(0.5, deadline - time.monotonic()),
        )

    try:
        branch = _git("rev-parse", "--abbrev-ref", "HEAD")
        sha = _git("rev-parse", "HEAD")
        status = _git("status", "--porcelain", "--untracked-files=no")
        if branch.returncode == 0:
            info["branch"] = branch.stdout.strip()
        if sha.returncode == 0:
            info["full_sha"] = sha.stdout.strip()
            info["sha"] = info["full_sha"][:7]
        if status.returncode == 0:
            info["dirty"] = bool(status.stdout.strip())
    except (OSError, subprocess.SubprocessError):
        pass
    return info


def git_checkout_source(
    source_type: str,
    source_name: Optional[str] = None,
    status_cb=None,
) -> tuple[bool, str]:
    """Safely move a Git checkout to a branch, PR, tag, or release.

    Every source is fetched from the official Ankimon repository (not the
    checkout's own ``origin``, which for a contributor is their fork), so what the
    dialog compared against is what gets installed. ``"current"`` means the
    checked-out branch and is refused on a detached HEAD.

    Existing local branches and commits are never reset. An existing local branch
    is reattached and fast-forwarded; that is refused up front, before HEAD moves,
    when the local branch has commits the remote lacks. PRs, tags, releases, and
    branches without a local counterpart are checked out detached. A dirty working
    tree is refused before any checkout, and submodules are synced.
    """

    def log(msg):
        if status_cb:
            status_cb(msg)

    root = _git_repo_root()
    if root is None:
        return False, "Ankimon is not running from a git checkout."
    if shutil.which("git") is None:
        return False, "git wasn't found on Anki's PATH."

    def _git(*args, timeout=180):
        return subprocess.run(
            ["git", "-C", str(root), *args],
            capture_output=True,
            text=True,
            timeout=timeout,
        )

    try:
        if source_type == "current":
            head = _git("rev-parse", "--abbrev-ref", "HEAD", timeout=30)
            branch = (head.stdout or "").strip() if head.returncode == 0 else ""
            if not branch or branch == "HEAD":
                return False, (
                    "This checkout is detached. Select a branch, release, tag, or PR "
                    "in the updater instead of updating the current checkout."
                )
            source_type, source_name = "branch", branch

        # Only tracked modifications count as "dirty": untracked files (scratch
        # scripts, editor droppings) can't be committed or stashed as the message
        # below asks, and git itself refuses to overwrite them on a checkout.
        status = _git("status", "--porcelain", "--untracked-files=no", timeout=30)
        if status.returncode != 0:
            return False, (
                status.stderr or status.stdout or "git status failed"
            ).strip()
        if status.stdout.strip():
            return False, (
                "Your Ankimon checkout has local changes. Commit, stash, or discard "
                "them before switching versions in the updater."
            )

        if not source_name:
            return False, "No Git target was selected."

        if source_type == "pr":
            remote_ref = f"refs/pull/{source_name}/head"
            display = f"PR #{source_name}"
        elif source_type == "branch":
            remote_ref = f"refs/heads/{source_name}"
            display = f"branch '{source_name}'"
        elif source_type in {"tag", "release"}:
            remote_ref = f"refs/tags/{source_name}"
            display = f"{source_type} '{source_name}'"
        else:
            return False, f"Unsupported Git source type: {source_type}"

        log(f"Fetching {display} from the Ankimon repository...")
        fetch = _git("fetch", "--force", GIT_REMOTE_URL, remote_ref)
        if fetch.returncode != 0:
            return False, (
                f"Could not fetch {display}.\n\n"
                + (fetch.stderr or fetch.stdout or "Unknown git fetch error").strip()
            )

        checkout_ref = "FETCH_HEAD"
        if source_type == "branch":
            local_branch = _git(
                "show-ref",
                "--verify",
                "--quiet",
                f"refs/heads/{source_name}",
                timeout=30,
            )
            if local_branch.returncode == 0:
                # Prove the fast-forward BEFORE moving HEAD: a refusal must leave
                # the checkout exactly as it was, not parked on another branch
                # with an "Update Failed" box on screen.
                ancestor = _git(
                    "merge-base",
                    "--is-ancestor",
                    f"refs/heads/{source_name}",
                    checkout_ref,
                    timeout=30,
                )
                if ancestor.returncode == 1:
                    return False, (
                        f"Local branch '{source_name}' has commits that are not on "
                        "the Ankimon repository, so it cannot be fast-forwarded. "
                        "Nothing was changed. Push or rebase it, or pick another source."
                    )
                if ancestor.returncode != 0:
                    return False, (
                        f"Could not compare local branch '{source_name}' with the "
                        "Ankimon repository. Nothing was changed.\n\n"
                        + (
                            ancestor.stderr or ancestor.stdout or "Unknown git error"
                        ).strip()
                    )
                checkout = _git("checkout", source_name)
                if checkout.returncode != 0:
                    return False, (
                        f"Could not check out local branch '{source_name}'.\n\n"
                        + (
                            checkout.stderr
                            or checkout.stdout
                            or "Unknown git checkout error"
                        ).strip()
                    )
                log(f"Fast-forwarding local branch '{source_name}'...")
                merge = _git("merge", "--ff-only", checkout_ref)
                if merge.returncode != 0:
                    # Can only happen if the tree changed under us between the
                    # ancestry check and here; say exactly where HEAD is now.
                    return False, (
                        f"Branch '{source_name}' is now checked out but could not be "
                        "fast-forwarded; its commits were left unchanged.\n\n"
                        + (
                            merge.stderr or merge.stdout or "Unknown git merge error"
                        ).strip()
                    )
                checkout_ref = None

        if checkout_ref is not None:
            log(f"Checking out {display}...")
            checkout = _git("checkout", "--detach", checkout_ref)
            if checkout.returncode != 0:
                return False, (
                    f"Could not check out {display}.\n\n"
                    + (
                        checkout.stderr
                        or checkout.stdout
                        or "Unknown git checkout error"
                    ).strip()
                )

        operation = "Updated" if checkout_ref is None else "Checked out"
        log("Updating submodules...")
        sub = _git("submodule", "update", "--init", "--recursive")
        if sub.returncode != 0:
            return True, (
                f"{operation} {display}, but the submodule update failed. Run "
                "'git submodule update --init --recursive' manually.\n\n"
                + (sub.stderr or sub.stdout or "").strip()
            )

        sha = _git("rev-parse", "--short", "HEAD", timeout=30)
        sha_text = sha.stdout.strip() if sha.returncode == 0 else "the selected commit"
        return True, (
            f"{operation} {display} at {sha_text}. Local commits were not rewritten."
        )
    except subprocess.TimeoutExpired:
        return False, "git timed out while switching the Ankimon checkout."
    except Exception as e:
        return False, f"git checkout failed: {e}"


def _parse_version(name: str) -> Optional[tuple]:
    """Coarse (major, minor) parse for the MIN_UPDATER_VERSION threshold gate ONLY.

    Returns None for non-version names ('sprites', 'nightly-release', 'archive/*').

    This is deliberately NOT a total ordering. It stops at minor and reads each
    component as an int, so '2.01' and '2.1' both parse to (2, 1) and a '2.0.1'
    patch is dropped. That is harmless for the `>= (2, 0)` threshold but WRONG for
    sorting or equality: do not pass it to sorted()/max() or use it to compare two
    releases. "Latest" is resolved by GitHub API order (newest first, see
    fetch_releases / update_dialog), never by this function.
    """
    m = re.match(r"v?(\d+)(?:\.(\d+))?", name.strip())
    if not m:
        return None
    return (int(m.group(1)), int(m.group(2) or 0))


def _is_supported_version(name: str) -> bool:
    """True for parseable version names >= MIN_UPDATER_VERSION. Non-version names
    (the 'sprites' asset release, 'nightly-release', 'archive/*', …) return False
    and are excluded from the pickers."""
    v = _parse_version(name)
    return v is not None and v >= MIN_UPDATER_VERSION


def _version_key(name: str) -> tuple:
    """Normalize compact major.minorpatch and dotted major.minor.patch tags.

    For example, 2.33 means 2.3.3, 2.330 means 2.3.30, and both 2.330 and
    2.3.30 produce the same key. Components after the minor are compared as
    integers. Dotted tags keep the whole minor component, so 2.10.0 follows
    2.9.0. Single-dot tags retain the legacy compact interpretation (2.10
    means 2.1.0); use a patch component for an unambiguous two-digit minor.
    Either experimental suffix, "-E" or "E", is ignored.
    """
    m = re.fullmatch(
        r"v?(\d+)(?:\.(\d+(?:\.\d+)*))?(?:-?E)?",
        name.strip(),
        re.IGNORECASE,
    )
    if not m:
        return (-1, -1, ())
    major = int(m.group(1))
    version_tail = m.group(2) or ""
    if not version_tail:
        return (major, 0, ())

    components = version_tail.split(".")
    if len(components) > 1:
        minor = int(components[0])
        patches = [int(component) for component in components[1:]]
    else:
        minor_digits = components[0]
        minor = int(minor_digits[0])
        patches = [int(minor_digits[1:])] if len(minor_digits) > 1 else []
    while patches and patches[-1] == 0:
        patches.pop()
    return (major, minor, tuple(patches))


def channel_of_tag(tag: str) -> str:
    """Which release channel a tag belongs to: experimental if it ends in E,
    optionally preceded by a hyphen. Main is a branch, never a tag."""
    return (
        CHANNEL_EXPERIMENTAL
        if re.search(r"-?E$", tag.strip(), re.IGNORECASE)
        else CHANNEL_STABLE
    )


def is_newer_version(candidate: str, installed: str) -> bool:
    """True if ``candidate`` is strictly newer than ``installed`` under the
    decimal-minor scheme (channel suffix ignored). Used to decide whether to
    prompt: a same-or-older latest release never nags."""
    return _version_key(candidate) > _version_key(installed)


def latest_release_for_channel(
    channel: str, *, releases: Optional[list[dict]] = None
) -> Optional[dict]:
    """Newest supported release (>= MIN_UPDATER_VERSION) on ``channel``.
    stable = tags without "-E", experimental = tags ending in "-E". Returns the
    release dict from ``fetch_releases`` (name/body/zipball_url) or None. "main"
    returns None — it's a branch, handled by the branch-SHA poll, not releases."""
    if channel == CHANNEL_MAIN:
        return None
    if releases is None:
        releases = fetch_releases()
    matches = (r for r in releases if channel_of_tag(r["name"]) == channel)
    return max(matches, key=lambda r: _version_key(r["name"]), default=None)


def _get_settings():
    """The addon's settings service, or None if unavailable (headless tests,
    or the registry not yet populated)."""
    try:
        from ..services import services

        return services.settings
    except Exception:
        return None


def get_update_channel(*, installed_version: Optional[str] = None) -> str:
    """Follow the installed build until the user selects a notification channel.

    The updater can read a new manifest before Anki restarts. The startup poll
    uses the build flag from the running process.
    """
    settings = _get_settings()
    raw = None
    if settings is not None:
        try:
            raw = settings.get("misc.update_channel")
        except Exception:
            raw = None
    if raw in UPDATE_CHANNELS:
        return raw
    state = read_update_state()
    if state and state.get("source_type") == "branch":
        return CHANNEL_MAIN
    if installed_version:
        return channel_of_tag(installed_version)
    from ..resources import IS_EXPERIMENTAL_BUILD

    return CHANNEL_EXPERIMENTAL if IS_EXPERIMENTAL_BUILD else CHANNEL_STABLE


def set_update_channel(channel: str) -> bool:
    """Save a notification preference without changing the installed build."""
    if channel not in UPDATE_CHANNELS:
        return False
    settings = _get_settings()
    if settings is None:
        return False
    try:
        settings.set("misc.update_channel", channel)
    except Exception as e:
        print(f"Ankimon Updater: Failed to save update channel: {e}")
        return False
    return True


def _make_request(
    url: str, accept: str = "application/vnd.github.v3+json"
) -> urllib.request.Request:
    req = urllib.request.Request(url)
    req.add_header("Accept", accept)
    req.add_header("User-Agent", USER_AGENT)
    return req


# While GitHub refuses requests, an answer up to this old is better than none: it
# keeps the release list, and with it installing, available.
_LIMITED_MAX_AGE = 24 * 60 * 60


def _api_get(endpoint: str) -> Optional[dict]:
    """A GitHub API answer, from ``github_api.answers`` when it is recent enough."""
    url = f"{GITHUB_API}/{endpoint}"
    _api_request_state.error = None
    saved = github_api.answers.get(url, github_api.access.current())
    if saved is not None:
        status, data = saved
        if status == 404:
            _api_request_state.error = "not_found"
        return data
    req = _make_request(url)
    try:
        with github_api.open_update(req, timeout=DOWNLOAD_TIMEOUT) as resp:
            data = json.loads(resp.read().decode())
        github_api.answers.put(url, github_api.sent_with(req), 200, data)
        return data
    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8", errors="replace")
        if _rate_limit_response(error.code, error.headers, body):
            # Not for pull requests: the answer names the commit to install, and
            # a tester must not get yesterday's code without knowing.
            if not endpoint.startswith("pulls"):
                saved = github_api.answers.get(
                    url, github_api.access.current(), _LIMITED_MAX_AGE
                )
                if saved is not None and saved[0] == 200:
                    return saved[1]
            _api_request_state.error = "rate_limited"
        elif error.code == 404:
            _api_request_state.error = "not_found"
            github_api.answers.put(url, github_api.sent_with(req), 404, None)
        else:
            _api_request_state.error = "api_error"
        return None
    except (urllib.error.URLError, TimeoutError, OSError):
        _api_request_state.error = "connection"
        return None
    except Exception:
        _api_request_state.error = "api_error"
        return None


def _fetch_gitignore_patterns() -> list[str]:
    url = f"https://raw.githubusercontent.com/{REPO_OWNER}/{REPO_NAME}/main/.gitignore"
    try:
        with urllib.request.urlopen(url, timeout=DOWNLOAD_TIMEOUT) as resp:
            lines = resp.read().decode().splitlines()
        patterns = []
        for line in lines:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            cleaned = line.replace("src/Ankimon/", "").strip("/")
            if cleaned:
                patterns.append(cleaned)
        return patterns
    except Exception:
        return []


def _should_preserve(rel_path: str, gitignore_patterns: list[str]) -> bool:
    root = rel_path.partition("/")[0]
    if root.casefold() == "user_files" or root in {
        "HelpInfos.html",
        "updateinfos.md",
        "meta.json",
    }:
        return True
    # A directory excluded from the backup must keep all of its descendants.
    while rel_path:
        for pattern in gitignore_patterns:
            pattern = pattern.rstrip("/")
            if rel_path == pattern:
                return True
            if "*" in pattern and (
                fnmatch.fnmatch(rel_path, pattern)
                or fnmatch.fnmatch(os.path.basename(rel_path), pattern)
            ):
                return True
        rel_path = rel_path.rpartition("/")[0]
    return False


def _paged_endpoint(endpoint: str, per_page: Optional[int]) -> str:
    if per_page is None:
        return endpoint
    if isinstance(per_page, bool) or not 1 <= per_page <= 100:
        raise ValueError("per_page must be between 1 and 100")
    return f"{endpoint}?per_page={per_page}"


def fetch_tags(per_page: Optional[int] = None) -> list[dict]:
    data = _api_get(_paged_endpoint("tags", per_page))
    if not data:
        return []
    return [
        {"name": t["name"], "zipball_url": t["zipball_url"]}
        for t in data
        if _is_supported_version(t["name"])
    ]


def fetch_releases(per_page: Optional[int] = None) -> list[dict]:
    data = _api_get(_paged_endpoint("releases", per_page))
    if not data:
        return []
    return [
        {
            "name": r["tag_name"],
            "body": r.get("body", ""),
            "zipball_url": r["zipball_url"],
            # When the release went public, which is the timestamp AnkiWeb's own
            # listing is compared against. Not the same as the tag's commit date.
            "published_at": r.get("published_at") or r.get("created_at"),
        }
        for r in data
        # A maintainer's token can also see unpublished drafts.
        if not r.get("draft") and _is_supported_version(r["tag_name"])
    ]


def fetch_release_by_tag(tag: str) -> Optional[dict]:
    """The raw GitHub release published for ``tag``, or None.

    On None, :func:`consume_api_error` (same thread) tells a definitive
    ``"not_found"`` (no published release; drafts 404 for anonymous callers)
    apart from a transient failure. A tag unsafe to put in an API path is
    reported as ``"not_found"`` — it can't name a release either.
    """
    if not _is_safe_ref(tag):
        _api_request_state.error = "not_found"
        return None
    data = _api_get(f"releases/tags/{tag}")
    if isinstance(data, dict) and data.get("draft"):
        _api_request_state.error = "not_found"
        return None
    return data if isinstance(data, dict) else None


def order_tags_by_release_order(tags: list[dict], releases: list[dict]) -> list[dict]:
    """Keep tag picker entries in the same newest-first order as the releases."""
    release_order = {
        release["name"]: index
        for index, release in enumerate(releases)
        if isinstance(release, dict) and isinstance(release.get("name"), str)
    }
    return sorted(
        tags,
        key=lambda tag: release_order.get(tag.get("name"), len(release_order)),
    )


def fetch_branches() -> list[dict]:
    data = _api_get("branches")
    if not data:
        return []
    return [{"name": b["name"]} for b in data]


def fetch_open_prs() -> list[dict]:
    data = _api_get("pulls?state=open&per_page=100")
    if not data:
        return []
    return [
        {
            "number": pr["number"],
            "title": pr["title"],
            "head_ref": pr["head"]["ref"],
            "head_sha": pr["head"]["sha"],
        }
        for pr in data
    ]


def fetch_branch_sha(branch: str) -> Optional[str]:
    if not _is_safe_branch_ref(branch):
        return None
    data = _api_get(f"branches/{quote(branch, safe='')}")
    if isinstance(data, dict) and isinstance(data.get("commit"), dict):
        return data["commit"].get("sha")
    return None


def fetch_ref_sha(ref: str) -> Optional[str]:
    if not _is_safe_ref(ref):
        return None
    data = _api_get(f"commits/{quote(ref, safe='')}")
    return data.get("sha") if isinstance(data, dict) else None


def fetch_pull_request(number: str) -> Optional[dict]:
    if (
        not isinstance(number, str)
        or not re.fullmatch(r"\d{1,12}", number)
        or int(number) < 1
    ):
        return None
    data = _api_get(f"pulls/{int(number)}")
    if not isinstance(data, dict):
        return None
    head = data.get("head")
    if not isinstance(head, dict) or not isinstance(head.get("sha"), str):
        return None
    return {
        "number": data.get("number"),
        "title": data.get("title", ""),
        "head_ref": head.get("ref", ""),
        "head_sha": head["sha"],
        "state": data.get("state", ""),
        # A merged pull request is also "closed"; this tells the two apart.
        "merged": bool(data.get("merged") or data.get("merged_at")),
    }


def fetch_source_sha(source_type: str, source_name: str) -> Optional[str]:
    if source_type == "branch":
        return fetch_branch_sha(source_name)
    if source_type in {"tag", "release"}:
        return fetch_ref_sha(source_name)
    if source_type == "pr":
        request = fetch_pull_request(source_name)
        return request.get("head_sha") if request else None
    return None


def _source_url(source_type: Optional[str], source_name: Optional[str]) -> str:
    """Where GitHub says which commit a branch or pull request is at, or ""."""
    if source_type == "branch" and _is_safe_branch_ref(source_name):
        return f"{GITHUB_API}/branches/{quote(source_name, safe='')}"
    if source_type == "pr" and re.fullmatch("[0-9]{1,12}", str(source_name)):
        return f"{GITHUB_API}/pulls/{int(source_name)}"
    return ""


def forget_source(source_type: Optional[str], source_name: Optional[str]) -> None:
    """Drop the saved commit of a source, because the installed code changed.

    It may be older than that code, and would then be offered as an update.
    """
    github_api.answers.forget(_source_url(source_type, source_name))


def recheck_source(source_type: Optional[str], source_name: Optional[str]) -> None:
    """Ask GitHub for the commit of a source the next time. The saved one is only
    used if GitHub refuses."""
    github_api.answers.recheck(_source_url(source_type, source_name))


def fetch_ref_date(ref: str) -> Optional[str]:
    """Committer date (ISO 8601) of whatever ``ref`` resolves to — SHA or tag.

    Deliberately narrow about what it will put in a URL: the tags and branches
    the pickers offer are version-shaped, so anything stranger fails closed
    (no date, hence no timestamp stamped) rather than being sent to the API.
    """
    if not _is_safe_ref(ref):
        return None
    data = _api_get(f"commits/{ref}")
    commit = data.get("commit") if isinstance(data, dict) else None
    if isinstance(commit, dict):
        committer = commit.get("committer") or {}
        author = commit.get("author") or {}
        return committer.get("date") or author.get("date")
    return None


def fetch_commit_date(sha: str) -> Optional[str]:
    """Committer date (ISO 8601) of a commit SHA, or None.

    Narrower than ``fetch_ref_date``: the argument must look like a SHA (hex,
    at least the 7 characters GitHub's short form uses), so a branch or tag name
    is refused here even though the endpoint would accept it. Callers that hold
    a name rather than a SHA want ``fetch_ref_date``.
    """
    if not sha or len(sha) < 7 or not all(c in "0123456789abcdefABCDEF" for c in sha):
        return None
    return fetch_ref_date(sha)


def fetch_branch_relation(local_sha: str, branch: str) -> Optional[str]:
    """How the remote ``branch`` tip relates to ``local_sha`` (GitHub compare API).

    ``"ahead"``: the remote has commits the local commit lacks (an update is
    available); ``"behind"``: the local commit is ahead of the remote;
    ``"identical"``; ``"diverged"``. ``None`` when the comparison is unavailable,
    which includes a local commit GitHub has never seen (unpushed work).
    """
    is_sha = (
        isinstance(branch, str)
        and len(branch) >= 7
        and all(char in "0123456789abcdefABCDEF" for char in branch)
    )
    if not local_sha or not (is_sha or _is_safe_branch_ref(branch)):
        return None
    data = _api_get(f"compare/{local_sha}...{quote(branch, safe='')}")
    status = data.get("status") if isinstance(data, dict) else None
    return status if status in {"ahead", "behind", "identical", "diverged"} else None


def fetch_commits_between(local_sha: str, remote_sha: str) -> list[dict]:
    if not all(
        isinstance(sha, str)
        and len(sha) >= 7
        and all(char in "0123456789abcdefABCDEF" for char in sha)
        for sha in (local_sha, remote_sha)
    ):
        return []
    data = _api_get(f"compare/{local_sha}...{remote_sha}")
    commits = data.get("commits") if isinstance(data, dict) else None
    if not isinstance(commits, list):
        return []
    result = []
    for commit in reversed(commits):
        if not isinstance(commit, dict):
            continue
        metadata = commit.get("commit")
        if not isinstance(metadata, dict):
            continue
        lines = (metadata.get("message") or "").splitlines()
        sha = commit.get("sha")
        if isinstance(sha, str):
            result.append({"sha": sha[:7], "message": lines[0] if lines else ""})
    return result


def fetch_branch_commits(branch: str, local_sha: Optional[str] = None) -> list[dict]:
    def entry(c: dict) -> dict:
        # Commit messages can be empty — splitlines() on "" yields [].
        lines = (c["commit"]["message"] or "").splitlines()
        return {"sha": c["sha"][:7], "message": lines[0] if lines else ""}

    try:
        if (
            isinstance(local_sha, str)
            and len(local_sha) >= 7
            and all(c in "0123456789abcdefABCDEF" for c in local_sha)
        ):
            # Try to use the compare API
            data = _api_get(f"compare/{local_sha}...{branch}")
            if isinstance(data, dict) and isinstance(data.get("commits"), list):
                return [entry(c) for c in reversed(data["commits"])]

        # Fallback: get the last 5 commits of the branch
        data = _api_get(f"commits?sha={branch}&per_page=5")
        if isinstance(data, list):
            return [entry(c) for c in data]
    except Exception:
        pass
    return []


def get_update_state_path() -> Path:
    return addon_dir / "user_files" / "update_state.json"


def get_meta_json_path() -> Path:
    """Anki's metadata file for this add-on.

    Anki's, not ours — it also holds ``config``, ``disabled`` and the rest, so
    anything writing here edits only the key it owns. Indirected through a
    function so tests can point it at a temp directory.
    """
    return addon_dir / "meta.json"


def _write_json_atomic(path: Path, data: dict) -> None:
    """Write ``data`` as JSON via temp file + ``os.replace``.

    meta.json belongs to Anki, and a half-written file makes ``addonMeta()``
    fall back to an empty dict, silently discarding ``config``, ``disabled`` and
    ``mod``. Anki's own writer (``AddonManager.writeAddonMeta``) is a plain
    truncating ``open(..., "w")``, so a crash mid-write can do exactly that;
    replacing the file in one step means a reader sees either the old metadata
    or the new one.
    """
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    try:
        tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        os.replace(tmp, path)
    except Exception:
        try:
            tmp.unlink()
        except Exception:
            pass
        raise


def _parse_iso8601(value: Optional[str]) -> Optional[int]:
    """GitHub's ``2026-08-08T11:02:30Z`` as epoch seconds, or None."""
    if not value:
        return None
    try:
        from datetime import datetime, timezone

        parsed = datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
        return int(parsed.replace(tzinfo=timezone.utc).timestamp())
    except Exception:
        return None


def resolve_build_mtime(
    source_type: Optional[str],
    source_name: Optional[str],
    commit_sha: Optional[str],
    published_at: Optional[str] = None,
) -> Optional[int]:
    """Epoch seconds describing the build about to be installed.

    A release — or a tag naming one — is dated by when that release went public,
    because that is the timestamp AnkiWeb's listing is compared against. The
    tag's own commit is typically minutes older, and under the AnkiWeb-first
    release order that gap is enough for the AnkiWeb upload to land in between,
    which would re-offer the identical version as an "update".

    Anything else is dated by the commit it was built from, and *that* value is
    capped at the present: a commit dated in the future (a skewed clock, or a
    crafted committer date on a PR build) would otherwise be written to ``mod``
    and, because the stamp never moves backwards, suppress AnkiWeb updates until
    that date arrived. The cap is deliberately not applied to ``published_at`` —
    that comes from GitHub's clock, not the committer's, so capping it against a
    slow local clock could only corrupt a value that was already correct.

    None means "could not tell", and the caller leaves ``mod`` alone.
    """
    import time

    if source_type in ("release", "tag"):
        published = _parse_iso8601(published_at)
        if published:
            return published
    # Try the resolved commit first, then the source ref for older state files
    # that stored a tag name in commit_sha.
    for ref in dict.fromkeys(r for r in (commit_sha, source_name) if r):
        resolved = _parse_iso8601(fetch_ref_date(ref))
        if resolved:
            return min(resolved, int(time.time()))
    return None


def published_at_for_tag(tag: str, releases: list) -> Optional[str]:
    """The publish date of the release this tag names, if we already have it.

    Every tag the picker offers names a published release and installs
    byte-identical code, so a tag install should be dated exactly like the
    equivalent release install. Returns None when the tag names no release we
    know about, and the caller falls back to the tag's commit date.
    """
    if not tag or not releases:
        return None
    for release in releases:
        if isinstance(release, dict) and release.get("name") == tag:
            return release.get("published_at")
    return None


def stamp_addon_mod(timestamp: int) -> bool:
    """Record ``timestamp`` as meta.json's ``mod`` — the field Anki dates the
    installed build by. Returns whether anything was written.

    **Call this on Anki's main thread only.** meta.json is Anki's file, not
    ours: ``writeConfig``, ``toggleEnabled`` and ``write_addon_meta`` all
    read-modify-write the whole dict, and all of them run on the main thread.
    This function does the same read-modify-write, so running it from the
    updater worker would race them — the worker's snapshot, taken before a
    concurrent ``config`` write, would be replaced over the top of that write
    and silently revert it. Atomic replacement prevents a *torn* file; it does
    nothing about a *stale* one. Being on the main thread is what makes the
    read and the write one indivisible step relative to Anki's own. That is why
    ``apply_update`` resolves the timestamp in the worker but hands it back for
    the ``QueryOp`` success callback to stamp.

    Anki's ``AddonManager.write_addon_meta`` is the obvious alternative and is
    deliberately not used: it re-derives ``disabled``, ``conflicts``,
    ``min_point_version``, ``max_point_version``, ``branch_index`` and
    ``update_enabled`` from an ``AddonMeta`` dataclass, so it rewrites six
    fields we have no business touching, and it writes non-atomically. Editing
    the single key we own, atomically, on the same thread Anki writes from is
    strictly narrower.

    Anki decides an add-on is out of date with ``installed_at >= server_mtime``,
    where ``installed_at`` is this key (``AddonMeta.is_latest``). Only
    ``AddonManager.install()`` ever writes it, and the in-app updater bypasses
    that machinery entirely — so left alone the value keeps describing whichever
    build Anki last installed, and AnkiWeb's copy looks newer than a GitHub
    build that is in fact ahead of it. That is the accidental-downgrade prompt.

    Never moves ``mod`` backwards. Note what that does and does not buy: since
    Anki compares ``installed_at >= server_mtime``, a *lower* ``mod`` is what
    surfaces an AnkiWeb build, so refusing to lower it means a deliberate
    downgrade keeps the build the user chose instead of having AnkiWeb's silently
    offered back over the top. It also makes the stamp monotonic, so introducing
    it can never leave a user worse off than the un-stamped behaviour they have
    today. A meta.json that Anki did not create is left alone, as is one that no
    longer parses as a JSON object.
    """
    try:
        if not timestamp or timestamp <= 0:
            return False
        path = get_meta_json_path()
        if not path.exists():
            # No meta.json means Anki is not managing this install (git clone,
            # hand-unzipped copy); inventing one would fabricate metadata.
            return False
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return False
        if not isinstance(data, dict):
            return False
        current = data.get("mod")
        if isinstance(current, (int, float)) and timestamp <= current:
            return False
        data["mod"] = int(timestamp)
        _write_json_atomic(path, data)
        return True
    except Exception as e:
        print(f"Ankimon Updater: Failed to stamp meta.json mod: {e}")
        return False


def save_update_state(
    source_type: str,
    source_name: str,
    commit_sha: str,
    skip_until: Optional[float] = None,
    commit_date: Optional[str] = None,
    main_commit_sha: Optional[str] = None,
    main_commit_date: Optional[str] = None,
):
    try:
        import time
        from ..resources import addon_ver

        path = get_update_state_path()
        path.parent.mkdir(parents=True, exist_ok=True)

        old_state = {}
        if skip_until is None and path.exists():
            try:
                loaded_state = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(loaded_state, dict):
                    old_state = loaded_state
            except Exception:
                pass

        if not commit_date:
            if old_state.get("commit_sha") == commit_sha:
                commit_date = old_state.get("commit_date")
            if not commit_date and commit_sha:
                try:
                    commit_date = fetch_commit_date(commit_sha)
                except Exception:
                    commit_date = None
            if not commit_date and source_name:
                try:
                    commit_date = fetch_ref_date(source_name)
                except Exception:
                    commit_date = None

        if source_type == "branch" and source_name == "main":
            main_commit_sha = commit_sha
            main_commit_date = commit_date
        else:
            if not main_commit_sha:
                main_commit_sha = old_state.get("main_commit_sha")
            if not main_commit_date:
                main_commit_date = old_state.get("main_commit_date")
            if not main_commit_sha and (
                old_state.get("source_type") == "branch"
                and old_state.get("source_name") == "main"
            ):
                main_commit_sha = old_state.get("commit_sha")
                main_commit_date = main_commit_date or old_state.get("commit_date")

        state = {
            "source_type": source_type,
            "source_name": source_name,
            "commit_sha": commit_sha,
            "commit_date": commit_date or "",
            "main_commit_sha": main_commit_sha or "",
            "main_commit_date": main_commit_date or "",
            "installed_at": time.time(),
            "addon_version": addon_ver,
        }
        if skip_until is not None:
            state["skip_until"] = skip_until
        elif old_state.get("skip_until") is not None:
            state["skip_until"] = old_state["skip_until"]

        _write_json_atomic(path, state)
    except Exception as e:
        print(f"Ankimon Updater: Failed to save update state: {e}")


def is_version_waiting(
    channel: str, installed: str, releases: list[dict], remote_sha: Optional[str]
) -> bool:
    """Is there something newer on the channel the player follows? Not while they
    paused it, and not in a git checkout, which updates with ``git pull``."""
    state = read_update_state() or {}
    skip_until = state.get("skip_until")
    paused = isinstance(skip_until, (int, float)) and time.time() < skip_until
    if paused or is_git_clone():
        return False
    if channel == CHANNEL_MAIN:
        followed = state.get("source_type") == "branch"
        return bool(followed and remote_sha and state.get("commit_sha") != remote_sha)
    newest = latest_release_for_channel(channel, releases=releases)
    return bool(newest) and is_newer_version(newest["name"], installed)


def set_update_skip_until(skip_until: float):
    try:
        state = read_update_state() or {}
        state["skip_until"] = skip_until
        path = get_update_state_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(state, indent=2), encoding="utf-8")
    except Exception as e:
        print(f"Ankimon Updater: Failed to set skip_until: {e}")


def read_update_state() -> Optional[dict]:
    try:
        path = get_update_state_path()
        if path.exists():
            # update_state.json lives in user_files/ and is user-editable, so
            # anything a text editor can produce must come back as None here.
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
    except Exception:
        pass
    return None


def persist_update_state_commit_metadata(
    commit_sha: Optional[str] = None,
    commit_date: Optional[str] = None,
    main_commit_sha: Optional[str] = None,
    main_commit_date: Optional[str] = None,
) -> None:
    """Persist resolved commit metadata without changing the install timestamp."""
    path = get_update_state_path()
    state = read_update_state()
    if not state:
        return
    changed = False
    for key, value in (
        ("commit_sha", commit_sha),
        ("commit_date", commit_date),
        ("main_commit_sha", main_commit_sha),
        ("main_commit_date", main_commit_date),
    ):
        if value and state.get(key) != value:
            state[key] = value
            changed = True
    if changed:
        try:
            _write_json_atomic(path, state)
        except OSError as error:
            print(f"Ankimon Updater: Failed to persist commit metadata: {error}")


def _archive_url(url: str) -> str:
    """The github.com address of an archive that the API would redirect to.

    Release data gives an API address, which GitHub refuses once the rate limit
    is used up. The archive itself is not part of that limit.
    """
    prefix = f"{GITHUB_API}/zipball/"
    if not url.startswith(prefix):
        return url
    ref = url[len(prefix) :]
    if not ref.startswith("refs/") and not re.fullmatch("[0-9a-f]{40}", ref):
        ref = f"refs/tags/{ref}"
    return f"https://github.com/{REPO_OWNER}/{REPO_NAME}/archive/{ref}.zip"


def _download_zip_to_temp(url: str, progress_cb=None) -> Optional[str]:
    req = _make_request(_archive_url(url))
    try:
        with github_api.open_update(req, timeout=DOWNLOAD_TIMEOUT) as resp:
            total = int(resp.headers.get("Content-Length", 0))

            # Create a named temporary file that persists after closing the object
            # but is cleaned up by our manual logic later.
            tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".zip")
            tmp_path = tmp.name

            try:
                downloaded = 0
                chunk_size = 128 * 1024  # 128KB chunks
                while True:
                    chunk = resp.read(chunk_size)
                    if not chunk:
                        break
                    tmp.write(chunk)
                    downloaded += len(chunk)
                    if progress_cb and total > 0:
                        progress_cb(downloaded, total)
                tmp.close()
                return tmp_path
            except Exception:
                tmp.close()
                if os.path.exists(tmp_path):
                    os.unlink(tmp_path)
                raise
    except Exception:
        return None


def _download_branch_zip(branch: str, progress_cb=None) -> Optional[str]:
    url = f"https://github.com/{REPO_OWNER}/{REPO_NAME}/archive/refs/heads/{branch}.zip"
    return _download_zip_to_temp(url, progress_cb)


def _download_pr_zip(head_sha: str, progress_cb=None) -> Optional[str]:
    url = f"https://github.com/{REPO_OWNER}/{REPO_NAME}/archive/{head_sha}.zip"
    return _download_zip_to_temp(url, progress_cb)


def _get_gitignore_patterns() -> list[str]:
    patterns = _fetch_gitignore_patterns()
    if not patterns:
        patterns = [
            "user_files/mypokemon.json",
            "user_files/mainpokemon.json",
            "user_files/badges.json",
            "user_files/items.json",
            "user_files/data.json",
            "user_files/team.json",
            "user_files/config.obf",
            "user_files/pokemon_history.json",
            "user_files/rate_this.json",
            "user_files/backups",
            "user_files/todays_shop.json",
            "user_files/meta.json",
            "user_files/download_complete.flag",
            "user_files/ankimon.db",
            "user_files/json/*",
            "user_files/sprites/",
            "user_files/sprites_update_state.json",
            "user_files/sprites_local_manifest.json",
            "meta.json",
            "*.pyc",
            "*.log",
        ]
    return patterns


def _find_src_prefix(names: list[str]) -> Optional[str]:
    for name in names:
        if name.endswith("src/Ankimon/"):
            return name
    for name in names:
        if "src/Ankimon/__init__.py" in name:
            return name.rsplit("src/Ankimon/__init__.py", 1)[0] + "src/Ankimon/"
    return None


def _collect_code_files(gitignore_patterns: list[str]) -> dict[str, Path]:
    def raise_walk_error(error):
        # An incomplete inventory cannot establish that every old file is safe.
        raise error

    code_files = {}
    for root, dirs, files in os.walk(addon_dir, onerror=raise_walk_error):
        dirs[:] = [
            name
            for name in dirs
            if not _should_preserve(
                (Path(root) / name).relative_to(addon_dir).as_posix(),
                gitignore_patterns,
            )
        ]
        for name in dirs:
            if _is_link(Path(root) / name):
                raise OSError(f"Cannot safely back up linked code directory: {name}")
        for fname in files:
            full_path = Path(root) / fname
            rel = full_path.relative_to(addon_dir).as_posix()
            if not _should_preserve(rel, gitignore_patterns):
                info = full_path.lstat()
                if _is_link(full_path) or not stat.S_ISREG(info.st_mode):
                    raise OSError(f"Cannot safely back up this code file: {rel}")
                # Windows cannot remove a read-only original or its copy2 backup.
                if (
                    getattr(info, "st_file_attributes", 0)
                    & stat.FILE_ATTRIBUTE_READONLY
                ):
                    raise PermissionError(
                        f"Clear the read-only attribute before updating: {rel}"
                    )
                code_files[rel] = full_path
    return code_files


def _same_contents(archive: zipfile.ZipFile, name: str, path: Path) -> bool:
    if archive.getinfo(name).file_size != path.stat().st_size:
        return False
    return archive.read(name) == path.read_bytes()


def _copy_verified(source: Path, destination: Path, *, durable=False) -> None:
    """Copy a recovery file and check its bytes before relying on it."""
    shutil.copy2(source, destination)
    # Windows needs a writable handle for FlushFileBuffers. POSIX can also
    # flush a read-only file, including one whose permissions copy2 preserved.
    mode = "r+b" if durable and os.name == "nt" else "rb"
    with source.open("rb") as original, destination.open(mode) as copied:
        while chunk := original.read(1024 * 1024):
            if copied.read(len(chunk)) != chunk:
                raise OSError(f"Recovery copy verification failed: {destination}")
        if copied.read(1):
            raise OSError(f"Recovery copy verification failed: {destination}")
        if durable:
            os.fsync(copied.fileno())


def _extract_ref_from_prefix(src_prefix: str) -> str:
    # src_prefix is e.g. "ankimon-main/src/Ankimon/" or "h0tp-ftw-ankimon-a1b2c3d/src/Ankimon/"
    parts = src_prefix.strip("/").replace("\\", "/").split("/")
    if not parts:
        return "main"
    root_dir = parts[0]
    # Remove repo name prefix if present
    if root_dir.startswith("ankimon-"):
        ref = root_dir[len("ankimon-") :]
        return ref if ref else "main"
    elif "ankimon-" in root_dir:
        # e.g. h0tp-ftw-ankimon-a1b2c3d -> a1b2c3d
        ref = root_dir.split("ankimon-")[-1]
        return ref if ref else "main"
    return "main"


def _archive_commit(archive: zipfile.ZipFile) -> Optional[str]:
    """The commit an archive was built from. Git writes it in the ZIP comment."""
    commit = archive.comment.decode("ascii", errors="replace")
    return commit if re.fullmatch("[0-9a-f]{40}", commit) else None


def _archive_engine_sha(archive: zipfile.ZipFile, src_prefix: str) -> Optional[str]:
    """The ``DEFAULT_SUBMODULE_SHA`` of the version inside an archive."""
    try:
        source = archive.read(f"{src_prefix}pyobj/update_manager.py").decode()
    except (KeyError, UnicodeDecodeError):
        return None
    match = re.search(r'^DEFAULT_SUBMODULE_SHA = "([0-9a-f]{40})"', source, re.M)
    return match[1] if match else None


def _fetch_submodule_sha(ref: str) -> Optional[str]:
    data = _api_get(f"contents/src/Ankimon/poke_engine?ref={quote(ref, safe='')}")
    if isinstance(data, dict) and data.get("type") == "submodule":
        return data.get("sha")
    return None


def _target_engine(archive, prefix, ref):
    """Use the target's checksums, even when the engine changes between releases."""
    sha = _fetch_submodule_sha(ref) or _archive_engine_sha(archive, prefix)
    try:
        manifest = archive.read(prefix + engine_install.MANIFEST)
    except KeyError:
        # A downgrade to an older release may still use the same engine.
        sha = sha or DEFAULT_SUBMODULE_SHA
        try:
            pin = engine_install.engine_manifest()
        except FileNotFoundError:
            return sha, None
        return sha, pin["files"] if pin["commit"] == sha else None

    pin = engine_install.engine_manifest(manifest)
    if sha and pin["commit"] != sha:
        raise ValueError("The update's battle engine manifest is out of date.")
    # A new engine can retire modules. An unchanged Git commit cannot.
    if pin["commit"] == DEFAULT_SUBMODULE_SHA and not engine_install.REQUIRED.issubset(
        pin["files"]
    ):
        raise ValueError("The update's battle engine manifest is incomplete.")
    return pin["commit"], pin["files"]


@contextmanager
def _engine_files(sha, hashes, patterns, progress_cb):
    """Keep a verified ZIP open until its files have been installed."""
    url = f"https://github.com/ArdentRoe/poke-engine/archive/{sha}.zip"
    zip_path = _download_zip_to_temp(url, progress_cb=progress_cb)
    if not zip_path:
        raise OSError("Failed to download the battle engine (poke_engine).")

    try:
        with zipfile.ZipFile(zip_path) as archive:
            commit = _archive_commit(archive)
            if commit and commit != sha:
                raise ValueError("The poke_engine archive has the wrong version.")
            files = {}
            root = None
            for member in archive.infolist():
                if member.is_dir():
                    continue
                folder, _, name = member.filename.partition("/")
                rel = "poke_engine/" + name
                engine_install.check_member_path(rel)
                if not folder or (root and root != folder) or rel in files:
                    raise ValueError("Invalid poke_engine archive layout.")
                root = folder
                if _should_preserve(rel, patterns):
                    continue
                # Read every member now to catch bad CRCs before removing any
                # code. Older releases do not provide per-file checksums.
                data = archive.read(member)
                if hashes is None and not data and name in engine_install.REQUIRED:
                    raise ValueError(f"Empty engine file: {rel}")
                if (
                    hashes is not None
                    and hashes.get(name) != hashlib.sha256(data).hexdigest()
                ):
                    raise ValueError(f"Unexpected or damaged engine file: {rel}")
                files[rel] = (archive, member.filename)
            for name in hashes or engine_install.REQUIRED:
                if "poke_engine/" + name not in files:
                    raise ValueError(f"Missing engine file: poke_engine/{name}")
            yield files
    finally:
        try:
            os.unlink(zip_path)
        except OSError:
            pass


def _log_failed_update(message: str) -> None:
    """Keep the reason. The window that shows it may already be closed."""
    try:
        from ..services import services

        services.logger.log("error", message)
    except Exception:
        print(f"Ankimon Updater: {message}")


def _locked_file_advice(error: BaseException) -> str:
    """What a player can do when Windows would not let go of a file."""
    if not _is_file_lock_error(error):
        return ""
    return (
        ".\n\nAnki or another program may be using this file. To update anyway, download "
        f"Ankimon.ankiaddon from https://github.com/{REPO_OWNER}/{REPO_NAME}/releases, "
        "close Anki, and then open the downloaded file."
    )


def pause_sounds_for_update() -> None:
    """Close the add-on's sound files. Call on the GUI thread before an update.

    Windows refuses to delete a file that is still open, and the sound player
    keeps the last effect it played open. Left alone, removing the old code
    fails on that file and the update is rolled back. Sounds stay off until
    ``resume_sounds_after_update``, so a card answered during the download
    cannot open the file again.
    """
    try:
        from ..utils import suspend_audio

        suspend_audio()
    except Exception as error:
        print(f"Ankimon Updater: Could not close sound files: {error}")


def resume_sounds_after_update() -> None:
    """Undo ``pause_sounds_for_update`` once the update has finished or failed."""
    try:
        from ..utils import resume_audio

        resume_audio()
    except Exception as error:
        print(f"Ankimon Updater: Could not resume sounds: {error}")


def apply_update(
    zip_path: str,
    source_type: Optional[str] = None,
    source_name: Optional[str] = None,
    commit_sha: Optional[str] = None,
    published_at: Optional[str] = None,
    status_cb=None,
    main_commit_sha: Optional[str] = None,
    main_commit_date: Optional[str] = None,
) -> tuple[bool, str, Optional[int]]:
    """Install the downloaded build. Runs in the updater's ``QueryOp`` worker.

    Returns ``(ok, message, pending_mod)``. ``pending_mod`` is the epoch second
    the install should be dated by, for the caller to pass to
    ``stamp_addon_mod`` *from the main thread* — see that function for why the
    write cannot happen here. It is None whenever nothing should be stamped:
    a failed or rolled-back install, or a build date that could not be
    resolved.
    """

    def log(msg):
        if status_cb:
            status_cb(msg)

    def send_progress(current: int, total: int, message: str = None):
        """Send progress percentage to the UI."""
        if status_cb:
            status_cb(f"__PROGRESS__{current}|{total}")
            if message:
                status_cb(message)

    def submodule_progress(current: int, total: int):
        if total > 0:
            percent = min(100, current * 100 // total)
            send_progress(
                percent // 10, 100, f"Downloading battle engine... {percent}%"
            )

    def cleanup():
        if os.path.exists(zip_path):
            try:
                os.unlink(zip_path)
            except Exception:
                pass

    # Safety guard: this overwrites every file under addon_dir (the addon =
    # src/Ankimon) with the downloaded copy. On a git clone that trashes the
    # working tree and any uncommitted/untracked changes, so refuse. (.git lives
    # above addon_dir and is untouched, but the checkout is still clobbered.)
    if is_git_clone():
        cleanup()
        return (
            False,
            (
                "Detected a git checkout of Ankimon. The in-app updater overwrites "
                "the addon's files in place and would clobber your working tree "
                "(you'd lose uncommitted changes). Update your clone with 'git pull' "
                "instead."
            ),
            None,
        )

    backup_dir = None
    recovery_needed = False
    removed_files = []
    installed_files = []
    created_dirs = []

    def ensure_install_dir(path):
        if path.is_dir():
            return
        ensure_install_dir(path.parent)
        path.mkdir()
        created_dirs.append(path)

    def install_member(archive, name, rel):
        dest = addon_dir / rel
        ensure_install_dir(dest.parent)
        with archive.open(name) as source:
            with _retry_on_file_lock(lambda: dest.open("xb")) as target:
                # Record even a half-written file if decompression or disk I/O fails.
                installed_files.append(dest)
                shutil.copyfileobj(source, target)

    try:
        log("Fetching latest .gitignore from main...")
        gitignore_patterns = _get_gitignore_patterns()
        log("Validating update archive...")
        with zipfile.ZipFile(zip_path) as zf, ExitStack() as archives:
            names = zf.namelist()
            if not names:
                return False, "ZIP archive is empty.", None

            src_prefix = _find_src_prefix(names)
            if not src_prefix:
                return False, "Could not find src/Ankimon/ in the archive.", None

            # What the archive says beats what GitHub answered earlier, which may
            # be missing or already out of date.
            archive_commit = _archive_commit(zf)
            commit_sha = archive_commit or commit_sha

            new_files = {}
            for name in names:
                if not name.startswith(src_prefix) or name == src_prefix:
                    continue
                rel_path = name[len(src_prefix) :]
                if not rel_path or rel_path.endswith("/"):
                    continue
                if rel_path.startswith("poke_engine/") or _should_preserve(
                    rel_path, gitignore_patterns
                ):
                    continue
                engine_install.check_member_path(rel_path)
                new_files[rel_path] = (zf, name)

            if not new_files:
                return False, "No addon files found in the archive.", None

            # Source ZIPs omit submodule contents. Resolve and validate the
            # engine *before* touching the live install. A process exit during
            # a second download cannot run the exception handler below (#1432).
            ref = archive_commit or _extract_ref_from_prefix(src_prefix)
            log("Checking the battle engine...")
            sub_sha, hashes = _target_engine(zf, src_prefix, ref)
            code_files = _collect_code_files(gitignore_patterns)
            # For a different revision, verify the full archive even if every
            # file listed in a truncated manifest already exists locally.
            if (
                sub_sha == DEFAULT_SUBMODULE_SHA
                and hashes
                and all("poke_engine/" + name in code_files for name in hashes)
                and engine_install.matches_engine(addon_dir / "poke_engine", hashes)
            ):
                for name in hashes:
                    del code_files["poke_engine/" + name]
            else:
                log("Downloading the battle engine...")
                new_files.update(
                    archives.enter_context(
                        _engine_files(
                            sub_sha, hashes, gitignore_patterns, submodule_progress
                        )
                    )
                )
            send_progress(10, 100, "Battle engine checked.")

            # Leave a file alone if the new version has the same one. Windows can't
            # delete a file that is in use, and one of them undoes the whole update.
            for rel_path, (archive, zip_name) in list(new_files.items()):
                if rel_path in code_files and _same_contents(
                    archive, zip_name, code_files[rel_path]
                ):
                    del new_files[rel_path], code_files[rel_path]

            log(f"Archive validated: {len(new_files)} files to install.")

            originals = len(code_files)
            total_install = len(new_files)
            total_work = 2 * originals + total_install

            # The engine check used 0–10%. Only a completed update gets 100%.
            def progress(done, message):
                send_progress(10 + 89 * done // total_work, 100, message)

            log("Backing up current addon code...")
            backup_root = addon_dir / "user_files" / "update_backups"
            if _is_link(backup_root.parent) or _is_link(backup_root):
                raise OSError(
                    f"Cannot store recovery files through a link: {backup_root}"
                )
            backup_root.mkdir(parents=True, exist_ok=True)
            backup_dir = Path(
                tempfile.mkdtemp(prefix="ankimon_update_backup_", dir=backup_root)
            )
            for backed_up, (rel, full_path) in enumerate(code_files.items(), 1):
                dest = backup_dir / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                _copy_verified(full_path, dest, durable=True)
                if backed_up % 10 == 0 or backed_up == originals:
                    progress(backed_up, f"Backing up {backed_up}/{originals} files...")
            # Publish the backup tree from its leaves to the add-on directory.
            # This includes the new attempt, update_backups and user_files entries.
            code_dirs = sorted(
                {p for rel in code_files for p in Path(rel).parents if p != Path(".")},
                key=lambda p: len(p.parts),
                reverse=True,
            )
            for rel_dir in code_dirs:
                _fsync_directory(backup_dir / rel_dir)
            for directory in (backup_dir, backup_root, backup_root.parent, addon_dir):
                _fsync_directory(directory)
            log(f"Backed up {originals} code files to {backup_dir.name}.")

            # --- Remove old addon code ---
            log("Removing old addon code...")
            recovery_needed = True
            for removed, (rel, full_path) in enumerate(code_files.items(), 1):
                _retry_on_file_lock(full_path.unlink)
                removed_files.append(rel)
                if removed % 10 == 0 or removed == originals:
                    progress(
                        originals + removed,
                        f"Removing old files {removed}/{originals}...",
                    )

            # Old package directories may become files in the new version.
            # Limit pruning to directories that held original code.
            for rel_dir in code_dirs:
                directory = addon_dir / rel_dir
                if not any(directory.iterdir()):
                    _retry_on_file_lock(directory.rmdir)

            log("Installing new files...")
            for installed, (rel_path, (archive, zip_name)) in enumerate(
                new_files.items(), 1
            ):
                install_member(archive, zip_name, rel_path)
                if installed % 5 == 0 or installed == total_install:
                    progress(
                        2 * originals + installed,
                        f"Installing {installed}/{total_install} files...",
                    )

        log(f"Update complete. Installed {total_install} files.")

        # Resolve the timestamp in the worker. Only the caller's success
        # callback may publish it to Anki's main-thread-owned meta.json.
        pending_mod = None
        try:
            pending_mod = resolve_build_mtime(
                source_type, source_name, commit_sha, published_at
            )
        except Exception as e:
            print(f"Ankimon Updater: Could not date the install: {e}")

        # Signal successful completion at 100%
        send_progress(100, 100, "Update complete.")

        # Publish the installed build only after callbacks can no longer
        # trigger rollback; restored code must keep its previous update state.
        if source_type and source_name:
            save_update_state(
                source_type,
                source_name,
                commit_sha or "",
                main_commit_sha=main_commit_sha,
                main_commit_date=main_commit_date,
            )

        recovery_needed = False
        forget_source(source_type, source_name)
        return (
            True,
            "Update applied successfully. Please restart Anki.",
            pending_mod,
        )

    except Exception as e:

        def recovery_log(message):
            # A closed UI / failed status callback must never interrupt recovery.
            try:
                log(message)
            except Exception:
                pass

        if not recovery_needed:
            message = f"Update aborted before addon files were changed: {e}"
            _log_failed_update(message)
            return False, message, None

        # --- Rollback ---
        recovery_log(f"Update failed: {e}. Restoring original code files...")
        rollback_count = 0
        restore_errors = []
        # Wait for files in use, but not for each of them if they all are.
        deadline = time.monotonic() + 15
        # Remove only paths this attempt created, youngest directories first.
        # An unrelated file appearing during the update is never swept away.
        for paths, remove in (
            (installed_files, Path.unlink),
            (created_dirs, Path.rmdir),
        ):
            for path in reversed(paths):
                try:
                    _retry_on_file_lock(lambda: remove(path), deadline)
                except FileNotFoundError:
                    pass
                except OSError as error:
                    restore_errors.append(f"{path.relative_to(addon_dir)}: {error}")

        # Files whose removal failed are still their original copies.
        for rel in removed_files:
            backup_path = backup_dir / rel
            dest = addon_dir / rel
            try:
                dest.parent.mkdir(parents=True, exist_ok=True)
                if os.path.lexists(dest):
                    raise FileExistsError(f"Restore destination is occupied: {dest}")
                _retry_on_file_lock(lambda: _copy_verified(backup_path, dest), deadline)
                rollback_count += 1
            except Exception as restore_error:
                restore_errors.append(f"{rel}: {restore_error}")
        recovery_log(f"Restored {rollback_count}/{len(removed_files)} removed files.")

        if restore_errors:
            recovery_log("Rollback incomplete: " + "; ".join(restore_errors))
            message = (
                f"Update failed: {e}. Rollback incomplete: "
                f"{len(restore_errors)} file or directory operation(s) failed. "
                f"First restore error: {restore_errors[0]}. "
                f"Recovery backup retained at: {backup_dir}. "
                "Keep this backup for manual recovery or reinstall Ankimon."
            )
            _log_failed_update(message)
            return False, message, None

        recovery_needed = False
        message = f"Update failed; original code files were restored: {e}"
        _log_failed_update(message)
        return False, message + _locked_file_advice(e), None
    finally:
        if backup_dir is not None and not recovery_needed:
            try:
                shutil.rmtree(backup_dir)
            except OSError:
                pass
        cleanup()
