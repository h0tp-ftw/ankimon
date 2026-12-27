"""
Tests for the updater's git-clone safety guard (is_git_clone + apply_update).

Loading note: sibling test modules (test_database_manager, test_encounter_functions)
replace sys.modules['Ankimon'] / ['Ankimon.pyobj'] / ['Ankimon.resources'] with
bare or mock objects at import time. A plain `from Ankimon.pyobj import
update_manager` here therefore breaks depending on pytest collection order. We
rebuild a real namespace and exec the module from source so the test is
order-independent. (Removing the need for this kind of global stubbing is exactly
what the services-registry refactor targets.)
"""

import hashlib
import importlib.util
import io
import json
import os
import stat
import subprocess
import sys
import time
import types
import urllib.error
import zipfile
from email.message import Message
from contextlib import nullcontext
from pathlib import Path

import pytest

_SRC = Path(__file__).parent.parent / "src"


def _load_update_manager():
    # This runs at collection time and temporarily overwrites global sys.modules
    # entries to exec update_manager from source in isolation. Snapshot every key
    # we touch and RESTORE it in a finally, so collecting this file does not leak a
    # bare 'Ankimon' namespace / 'aqt' stub into sibling tests (e.g. it would break
    # test_addon_integrity's import walk -> tip_of_the_day NameError on QDialog).
    # The returned module object stays valid for the test functions regardless.
    # (Removing the need for this global stubbing is what the #437 service-registry
    # refactor targets.)
    _keys = (
        "aqt",
        "aqt.operations",
        "Ankimon",
        "Ankimon.pyobj",
        "Ankimon.resources",
        "Ankimon.save_import",
        "Ankimon.pyobj.update_manager",
    )
    _saved = {k: sys.modules.get(k) for k in _keys}
    try:
        # update_manager imports these at module load; only stub if nothing else has.
        if "aqt" not in sys.modules:
            aqt = types.ModuleType("aqt")
            aqt.mw = None
            sys.modules["aqt"] = aqt
        if "aqt.operations" not in sys.modules:
            ops = types.ModuleType("aqt.operations")
            ops.QueryOp = object
            sys.modules["aqt.operations"] = ops

        # Force real namespace packages (siblings may have replaced them with mocks).
        for name, path in [
            ("Ankimon", _SRC / "Ankimon"),
            ("Ankimon.pyobj", _SRC / "Ankimon" / "pyobj"),
        ]:
            ns = types.ModuleType(name)
            ns.__path__ = [str(path)]
            sys.modules[name] = ns

        # Load real resources (provides addon_dir) then update_manager, from disk.
        for modname, relpath in [
            ("Ankimon.resources", "resources.py"),
            ("Ankimon.pyobj.update_manager", "pyobj/update_manager.py"),
        ]:
            spec = importlib.util.spec_from_file_location(
                modname, _SRC / "Ankimon" / relpath
            )
            module = importlib.util.module_from_spec(spec)
            sys.modules[modname] = module
            spec.loader.exec_module(module)

        return sys.modules["Ankimon.pyobj.update_manager"]
    finally:
        # Restore the global module table so this collection-time load can't
        # corrupt other test modules.
        for _k, _v in _saved.items():
            if _v is None:
                sys.modules.pop(_k, None)
            else:
                sys.modules[_k] = _v


um = _load_update_manager()


def test_is_git_clone_true_when_repo_root_has_dot_git(tmp_path, monkeypatch):
    # Mirror the real layout: <repo>/src/Ankimon, with .git at the repo root.
    addon = tmp_path / "repo" / "src" / "Ankimon"
    addon.mkdir(parents=True)
    monkeypatch.setattr(um, "addon_dir", addon)

    assert um.is_git_clone() is False  # no .git anywhere yet

    (tmp_path / "repo" / ".git").mkdir()  # repo root, two levels up
    assert um.is_git_clone() is True


def test_is_git_clone_follows_dev_symlink_into_repo(tmp_path, monkeypatch):
    # The dev setup symlinks addons21/Ankimon -> <repo>/src/Ankimon. The walk
    # must resolve the link first so the repo root is found through it.
    addon = tmp_path / "repo" / "src" / "Ankimon"
    addon.mkdir(parents=True)
    (tmp_path / "repo" / ".git").mkdir()
    link = tmp_path / "addons21" / "Ankimon"
    link.parent.mkdir()
    try:
        link.symlink_to(addon, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks unavailable")
    monkeypatch.setattr(um, "addon_dir", link)

    assert um.is_git_clone() is True
    assert um._git_repo_root() == (tmp_path / "repo").resolve()


def test_is_git_clone_stays_true_in_dev_mode(tmp_path, monkeypatch):
    addon = tmp_path / "repo" / "src" / "Ankimon"
    addon.mkdir(parents=True)
    (tmp_path / "repo" / ".git").mkdir()
    monkeypatch.setattr(um, "addon_dir", addon)

    # Developer naming must not disable the checkout safety guard.
    assert um.is_git_clone() is True


def test_is_git_clone_false_when_enclosing_repo_is_not_ankimon(tmp_path, monkeypatch):
    # Anki's data folder (or $HOME) can itself be a git repo. That is a plain
    # install: the archive updater must keep serving it, and above all the Git
    # checkout helpers must never fetch Ankimon's history into that repo.
    addon = tmp_path / "Anki2" / "addons21" / "1908235722"
    addon.mkdir(parents=True)
    (tmp_path / "Anki2" / ".git").mkdir()
    monkeypatch.setattr(um, "addon_dir", addon)

    assert um.is_git_clone() is False
    assert um._git_repo_root() is None

    ok, msg = um.git_checkout_source("pr", "123")
    assert ok is False
    assert "not running from a git checkout" in msg.lower()


def test_is_git_clone_false_when_repo_has_a_different_ankimon(tmp_path, monkeypatch):
    # A .git above the addon whose src/Ankimon is some *other* directory is not
    # the checkout this addon runs from.
    addon = tmp_path / "repo" / "vendor" / "Ankimon"
    addon.mkdir(parents=True)
    (tmp_path / "repo" / "src" / "Ankimon").mkdir(parents=True)
    (tmp_path / "repo" / ".git").mkdir()
    monkeypatch.setattr(um, "addon_dir", addon)

    assert um.is_git_clone() is False


def test_is_git_clone_false_for_plain_install(tmp_path, monkeypatch):
    addon = tmp_path / "addons21" / "ankimon"
    addon.mkdir(parents=True)
    monkeypatch.setattr(um, "addon_dir", addon)

    assert um.is_git_clone() is False


def test_apply_update_refuses_on_git_clone_and_cleans_zip(tmp_path, monkeypatch):
    monkeypatch.setattr(um, "is_git_clone", lambda: True)
    dummy_zip = tmp_path / "update.zip"
    dummy_zip.write_bytes(b"PK\x03\x04")

    ok, msg, pending_mod = um.apply_update(str(dummy_zip))

    assert ok is False
    assert pending_mod is None
    assert "git" in msg.lower()
    assert not dummy_zip.exists()  # guard cleaned up the downloaded archive


# --- git helpers fakes -------------------------------------------------------


class _FakeProc:
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


def _fake_git(responses):
    """Fake subprocess.run dispatching on the git subcommand (cmd[3])."""

    def _run(cmd, **kwargs):
        return responses.get(cmd[3], _FakeProc(0))

    return _run


# --- git_checkout_source -----------------------------------------------------


def test_git_checkout_source_refuses_dirty_tree(tmp_path, monkeypatch):
    monkeypatch.setattr(um, "_git_repo_root", lambda: tmp_path)
    monkeypatch.setattr(um.shutil, "which", lambda _name: "/usr/bin/git")
    monkeypatch.setattr(
        um.subprocess,
        "run",
        _fake_git({"status": _FakeProc(0, " M src/Ankimon/example.py\n")}),
    )

    ok, msg = um.git_checkout_source("pr", "123")

    assert ok is False
    assert "local changes" in msg.lower()


def test_git_checkout_source_fetches_pr_detached(tmp_path, monkeypatch):
    monkeypatch.setattr(um, "_git_repo_root", lambda: tmp_path)
    monkeypatch.setattr(um.shutil, "which", lambda _name: "/usr/bin/git")
    calls = []

    def _run(cmd, **kwargs):
        calls.append(cmd[3:])
        if cmd[3] == "status":
            return _FakeProc(0, "")
        if cmd[3] == "rev-parse" and "--abbrev-ref" in cmd:
            return _FakeProc(0, "main\n")
        if cmd[3] == "rev-parse" and "--short" in cmd:
            return _FakeProc(0, "abc1234\n")
        return _FakeProc(0, "")

    monkeypatch.setattr(um.subprocess, "run", _run)

    ok, msg = um.git_checkout_source("pr", "123")

    assert ok is True
    assert "PR #123" in msg
    assert [
        "fetch",
        "--force",
        um.GIT_REMOTE_URL,
        "refs/pull/123/head",
    ] in calls
    assert ["checkout", "--detach", "FETCH_HEAD"] in calls
    assert ["submodule", "update", "--init", "--recursive"] in calls


def test_git_checkout_source_reattaches_existing_branch(tmp_path, monkeypatch):
    monkeypatch.setattr(um, "_git_repo_root", lambda: tmp_path)
    monkeypatch.setattr(um.shutil, "which", lambda _name: "/usr/bin/git")
    calls = []

    def _run(cmd, **kwargs):
        calls.append(cmd[3:])
        if cmd[3] == "status":
            return _FakeProc(0, "")
        if cmd[3] == "rev-parse" and "--abbrev-ref" in cmd:
            return _FakeProc(0, "HEAD\n")
        if cmd[3] == "rev-parse" and "--short" in cmd:
            return _FakeProc(0, "def5678\n")
        if cmd[3] == "show-ref":
            return _FakeProc(0, "")
        return _FakeProc(0, "")

    monkeypatch.setattr(um.subprocess, "run", _run)

    ok, msg = um.git_checkout_source("branch", "main")

    assert ok is True
    assert "branch 'main'" in msg
    assert ["checkout", "main"] in calls
    assert ["merge", "--ff-only", "FETCH_HEAD"] in calls
    assert ["checkout", "--detach", "FETCH_HEAD"] not in calls
    # The fast-forward is proven before HEAD moves, not discovered after.
    ancestry = ["merge-base", "--is-ancestor", "refs/heads/main", "FETCH_HEAD"]
    assert ancestry in calls
    assert calls.index(ancestry) < calls.index(["checkout", "main"])


def test_git_checkout_source_refuses_unfastforwardable_branch_before_moving_head(
    tmp_path, monkeypatch
):
    # Local main has commits the canonical repo lacks (diverged or ahead). The
    # refusal must come BEFORE any checkout: the user is on 'feature' and must
    # still be on 'feature' when the "Update Failed" box appears.
    monkeypatch.setattr(um, "_git_repo_root", lambda: tmp_path)
    monkeypatch.setattr(um.shutil, "which", lambda _name: "/usr/bin/git")
    calls = []

    def _run(cmd, **kwargs):
        calls.append(cmd[3:])
        if cmd[3] == "merge-base":
            return _FakeProc(1, "")  # not an ancestor
        if cmd[3] == "show-ref":
            return _FakeProc(0, "")
        return _FakeProc(0, "")

    monkeypatch.setattr(um.subprocess, "run", _run)

    ok, msg = um.git_checkout_source("branch", "main")

    assert ok is False
    assert "nothing was changed" in msg.lower()
    assert not any(c and c[0] in ("checkout", "merge") for c in calls)


def test_git_checkout_source_reports_head_position_if_merge_fails_late(
    tmp_path, monkeypatch
):
    # Ancestry said fast-forward is fine, checkout happened, then the merge
    # failed anyway (tree changed under us). The message must not claim
    # nothing changed: HEAD is now on the branch.
    monkeypatch.setattr(um, "_git_repo_root", lambda: tmp_path)
    monkeypatch.setattr(um.shutil, "which", lambda _name: "/usr/bin/git")
    monkeypatch.setattr(
        um.subprocess,
        "run",
        _fake_git(
            {
                "show-ref": _FakeProc(0, ""),
                "merge": _FakeProc(
                    1, "", "fatal: Not possible to fast-forward, aborting."
                ),
            }
        ),
    )

    ok, msg = um.git_checkout_source("branch", "main")

    assert ok is False
    assert "now checked out" in msg.lower()
    assert "nothing was changed" not in msg.lower()


def test_git_checkout_source_current_fetches_canonical_branch(tmp_path, monkeypatch):
    # "current" is the checked-out branch fetched from the OFFICIAL repository,
    # not `git pull` against the checkout's own origin (a contributor's fork):
    # the dialog compared HEAD against the official branch, so that is what
    # must be installed.
    monkeypatch.setattr(um, "_git_repo_root", lambda: tmp_path)
    monkeypatch.setattr(um.shutil, "which", lambda _name: "/usr/bin/git")
    calls = []

    def _run(cmd, **kwargs):
        calls.append(cmd[3:])
        if cmd[3] == "rev-parse" and "--abbrev-ref" in cmd:
            return _FakeProc(0, "feature\n")
        if cmd[3] == "rev-parse":
            return _FakeProc(0, "abc1234\n")
        return _FakeProc(0, "")

    monkeypatch.setattr(um.subprocess, "run", _run)

    ok, msg = um.git_checkout_source("current", "current")

    assert ok is True
    assert "branch 'feature'" in msg
    assert ["fetch", "--force", um.GIT_REMOTE_URL, "refs/heads/feature"] in calls
    assert ["merge", "--ff-only", "FETCH_HEAD"] in calls
    assert not any(c and c[0] == "pull" for c in calls)


def test_git_checkout_source_current_refuses_detached_head(tmp_path, monkeypatch):
    monkeypatch.setattr(um, "_git_repo_root", lambda: tmp_path)
    monkeypatch.setattr(um.shutil, "which", lambda _name: "/usr/bin/git")
    calls = []

    def _run(cmd, **kwargs):
        calls.append(cmd[3:])
        if cmd[3] == "rev-parse" and "--abbrev-ref" in cmd:
            return _FakeProc(0, "HEAD\n")
        return _FakeProc(0, "")

    monkeypatch.setattr(um.subprocess, "run", _run)

    ok, msg = um.git_checkout_source("current", "current")

    assert ok is False
    assert "detached" in msg.lower()
    assert not any(c and c[0] in ("fetch", "checkout", "merge") for c in calls)


def test_git_checkout_source_reattach_is_atomic_against_real_git(tmp_path, monkeypatch):
    # Real repositories, no fakes: 'main' diverged locally from the canonical
    # repo. The refusal must leave HEAD on the branch the user was on.
    import subprocess as sp

    if not um.shutil.which("git"):
        pytest.skip("git not installed")

    # Hermetic: a contributor's global config (commit.gpgsign, hooks, default
    # branch) must not be able to fail this test.
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")

    def git(cwd, *args):
        return sp.run(
            ["git", "-C", str(cwd), *args], capture_output=True, text=True, check=True
        )

    canonical = tmp_path / "canonical"
    canonical.mkdir()
    git(canonical, "init", "-q")
    git(canonical, "symbolic-ref", "HEAD", "refs/heads/main")
    git(
        canonical,
        "-c",
        "user.email=t@example.com",
        "-c",
        "user.name=t",
        "commit",
        "-q",
        "--allow-empty",
        "-m",
        "base",
    )
    clone = tmp_path / "clone"
    git(tmp_path, "clone", "-q", str(canonical), str(clone))
    git(
        clone,
        "-c",
        "user.email=t@example.com",
        "-c",
        "user.name=t",
        "commit",
        "-q",
        "--allow-empty",
        "-m",
        "local only",
    )
    git(clone, "checkout", "-q", "-b", "feature")
    git(
        canonical,
        "-c",
        "user.email=t@example.com",
        "-c",
        "user.name=t",
        "commit",
        "-q",
        "--allow-empty",
        "-m",
        "upstream moved",
    )

    monkeypatch.setattr(um, "_git_repo_root", lambda: clone)
    monkeypatch.setattr(um, "GIT_REMOTE_URL", str(canonical))

    ok, msg = um.git_checkout_source("branch", "main")

    assert ok is False
    assert "nothing was changed" in msg.lower()
    assert git(clone, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip() == "feature"


# --- pre-v2.0 version filtering ----------------------------------------------


def test_version_filter_keeps_2_0_and_above():
    assert um._is_supported_version("2.01-E") is True
    assert um._is_supported_version("2.0-E") is True
    assert um._is_supported_version("v2.0") is True


def test_version_filter_drops_pre_2_0_and_non_versions():
    for name in [
        "1.52-E",
        "1.931-E",
        "1.3962-E",
        "sprites",
        "nightly-release",
        "archive/h0tp/x",
    ]:
        assert um._is_supported_version(name) is False, name


def test_fetch_releases_filters_pre_2_0(monkeypatch):
    monkeypatch.setattr(
        um,
        "_api_get",
        lambda _ep: [
            {"tag_name": "sprites", "zipball_url": "z", "body": ""},
            {"tag_name": "2.01-E", "zipball_url": "z", "body": ""},
            {"tag_name": "1.52-E", "zipball_url": "z", "body": ""},
        ],
    )
    assert [r["name"] for r in um.fetch_releases()] == ["2.01-E"]


def test_api_rate_limit_error_is_available_to_the_calling_operation(monkeypatch):
    headers = Message()
    headers["X-RateLimit-Remaining"] = "0"
    error = urllib.error.HTTPError(
        "https://api.github.com/repos/h0tp-ftw/ankimon/branches/main",
        403,
        "rate limited",
        headers,
        io.BytesIO(b'{"message":"API rate limit exceeded"}'),
    )

    def rate_limited_request(*_args, **_kwargs):
        raise error

    monkeypatch.setattr(um.urllib.request, "urlopen", rate_limited_request)

    assert um._api_get("branches/main") is None
    assert um.consume_api_error() == "rate_limited"
    assert um.consume_api_error() is None


def test_order_tags_by_release_order_matches_release_picker():
    tags = [
        {"name": "2.5-E"},
        {"name": "2.02-E"},
        {"name": "2.1-E"},
        {"name": "2.31-E"},
        {"name": "2.4-E"},
    ]
    releases = [
        {"name": "2.31-E"},
        {"name": "2.1-E"},
        {"name": "2.02-E"},
        {"name": "2.5-E"},
    ]

    ordered = um.order_tags_by_release_order(tags, releases)

    assert [tag["name"] for tag in ordered] == [
        "2.31-E",
        "2.1-E",
        "2.02-E",
        "2.5-E",
        "2.4-E",
    ]


def test_fetch_tags_filters_pre_2_0(monkeypatch):
    monkeypatch.setattr(
        um,
        "_api_get",
        lambda _ep: [
            {"name": "nightly-release", "zipball_url": "z"},
            {"name": "2.0-E", "zipball_url": "z"},
            {"name": "1.3962-E", "zipball_url": "z"},
        ],
    )
    assert [t["name"] for t in um.fetch_tags()] == ["2.0-E"]


def test_fetch_releases_and_tags_can_request_the_latest_100(monkeypatch):
    endpoints = []
    monkeypatch.setattr(
        um, "_api_get", lambda endpoint: endpoints.append(endpoint) or []
    )

    um.fetch_releases(per_page=100)
    um.fetch_tags(per_page=100)

    assert endpoints == ["releases?per_page=100", "tags?per_page=100"]


def test_fetch_open_prs_requests_100_and_maps_entries(monkeypatch):
    endpoints = []
    monkeypatch.setattr(
        um,
        "_api_get",
        lambda endpoint: (
            endpoints.append(endpoint)
            or [
                {
                    "number": 123,
                    "title": "Example PR",
                    "head": {"ref": "feature", "sha": "abc123"},
                },
            ]
        ),
    )

    assert um.fetch_open_prs() == [
        {
            "number": 123,
            "title": "Example PR",
            "head_ref": "feature",
            "head_sha": "abc123",
        },
    ]
    assert endpoints == ["pulls?state=open&per_page=100"]


# --- dating the installed build ------------------------------------------------
#
# Anki decides an addon is out of date by comparing meta.json's "mod" against
# AnkiWeb's listing timestamp, not by comparing version numbers. The in-app
# updater copies files in place and never goes through AddonManager.install(),
# which is the only thing that normally writes "mod" -- so without an explicit
# stamp the value keeps describing whichever build Anki last installed, and
# AnkiWeb's copy looks newer than a GitHub build that is actually ahead of it.


def _meta_at(tmp_path, monkeypatch, content=None):
    """Point the updater at a throwaway meta.json (never the real addon dir)."""
    path = tmp_path / "meta.json"
    if content is not None:
        path.write_text(content, encoding="utf-8")
    monkeypatch.setattr(um, "get_meta_json_path", lambda: path)
    return path


def test_parse_iso8601_handles_github_timestamps():
    assert um._parse_iso8601("1970-01-01T00:00:00Z") == 0
    assert um._parse_iso8601("2026-08-08T11:02:30Z") == 1786186950
    assert um._parse_iso8601(None) is None
    assert um._parse_iso8601("not a date") is None


def test_fetch_releases_keeps_published_at(monkeypatch):
    monkeypatch.setattr(
        um,
        "_api_get",
        lambda _ep: [
            {
                "tag_name": "2.4",
                "zipball_url": "z",
                "body": "",
                "published_at": "2026-08-08T11:02:30Z",
            },
        ],
    )
    assert um.fetch_releases()[0]["published_at"] == "2026-08-08T11:02:30Z"


def test_fetch_releases_falls_back_to_created_at(monkeypatch):
    """A draft promoted later can carry a null published_at."""
    monkeypatch.setattr(
        um,
        "_api_get",
        lambda _ep: [
            {
                "tag_name": "2.4",
                "zipball_url": "z",
                "body": "",
                "published_at": None,
                "created_at": "2026-07-01T09:00:00Z",
            },
        ],
    )
    assert um.fetch_releases()[0]["published_at"] == "2026-07-01T09:00:00Z"


def test_published_at_for_tag_matches_the_named_release():
    releases = [
        {"name": "2.3-E", "published_at": "2026-08-08T11:02:30Z"},
        {"name": "2.4", "published_at": "2026-09-01T10:00:00Z"},
    ]
    assert um.published_at_for_tag("2.4", releases) == "2026-09-01T10:00:00Z"


def test_published_at_for_tag_returns_none_when_unknown():
    releases = [{"name": "2.3-E", "published_at": "2026-08-08T11:02:30Z"}]
    assert um.published_at_for_tag("9.9", releases) is None
    assert um.published_at_for_tag("2.3-E", []) is None
    assert um.published_at_for_tag("", releases) is None
    assert um.published_at_for_tag("2.3-E", None) is None


def test_published_at_for_tag_tolerates_malformed_entries():
    """The picker's list is whatever the API returned; don't trust its shape."""
    releases = [None, "junk", {}, {"name": "2.4"}]
    assert um.published_at_for_tag("2.4", releases) is None


def test_fetch_ref_date_resolves_a_tag_name(monkeypatch):
    """The reason this function exists: commits/<tag> works, and dates a release."""
    seen = []

    def _api(endpoint):
        seen.append(endpoint)
        return {"commit": {"committer": {"date": "2026-08-08T11:02:30Z"}}}

    monkeypatch.setattr(um, "_api_get", _api)
    assert um.fetch_ref_date("2.3-E") == "2026-08-08T11:02:30Z"
    assert seen == ["commits/2.3-E"]


def test_fetch_source_sha_resolves_a_pull_request_head(monkeypatch):
    seen = []

    def api_get(endpoint):
        seen.append(endpoint)
        return {
            "number": 42,
            "title": "test PR",
            "state": "closed",
            "head": {"ref": "feature/test", "sha": "abc123456789"},
        }

    monkeypatch.setattr(um, "_api_get", api_get)
    assert um.fetch_source_sha("pr", "42") == "abc123456789"
    assert seen == ["pulls/42"]


@pytest.mark.parametrize(
    ("fields", "state", "merged"),
    (
        ({"state": "open", "merged": False, "merged_at": None}, "open", False),
        ({"state": "closed", "merged": False, "merged_at": None}, "closed", False),
        (
            {"state": "closed", "merged": True, "merged_at": "2026-11-01T10:00:00Z"},
            "closed",
            True,
        ),
        # Only merged_at: still merged.
        ({"state": "closed", "merged_at": "2026-11-01T10:00:00Z"}, "closed", True),
    ),
)
def test_fetch_pull_request_tells_merged_from_closed(
    monkeypatch, fields, state, merged
):
    monkeypatch.setattr(
        um,
        "_api_get",
        lambda _endpoint: {
            "number": 42,
            "title": "test PR",
            "head": {"ref": "feature/test", "sha": "abc123456789"},
            **fields,
        },
    )
    assert um.fetch_pull_request("42") == {
        "number": 42,
        "title": "test PR",
        "head_ref": "feature/test",
        "head_sha": "abc123456789",
        "state": state,
        "merged": merged,
    }


def test_fetch_source_sha_resolves_tag_and_quotes_branch_name(monkeypatch):
    seen = []

    def api_get(endpoint):
        seen.append(endpoint)
        if endpoint == "commits/2.31-E":
            return {"sha": "tag123456789"}
        return {"commit": {"sha": "branch123456789"}}

    monkeypatch.setattr(um, "_api_get", api_get)
    assert um.fetch_source_sha("tag", "2.31-E") == "tag123456789"
    assert um.fetch_source_sha("branch", "feature/test") == "branch123456789"
    assert seen == ["commits/2.31-E", "branches/feature%2Ftest"]


def test_fetch_commits_between_uses_commit_shas(monkeypatch):
    seen = []
    monkeypatch.setattr(
        um,
        "_api_get",
        lambda endpoint: (
            seen.append(endpoint)
            or {
                "commits": [
                    {"sha": "newcommit123", "commit": {"message": "new update\nbody"}},
                    {"sha": "oldcommit123", "commit": {"message": "older update"}},
                ]
            }
        ),
    )
    assert um.fetch_commits_between("ba5e1234567", "cafe12345678") == [
        {"sha": "oldcomm", "message": "older update"},
        {"sha": "newcomm", "message": "new update"},
    ]
    assert seen == ["compare/ba5e1234567...cafe12345678"]


def test_save_update_state_preserves_and_advances_main_commit(tmp_path, monkeypatch):
    state_path = tmp_path / "update_state.json"
    monkeypatch.setattr(um, "get_update_state_path", lambda: state_path)
    state_path.write_text(
        json.dumps(
            {
                "source_type": "branch",
                "source_name": "main",
                "commit_sha": "main123456",
                "skip_until": 1234567890,
            }
        ),
        encoding="utf-8",
    )

    um.save_update_state(
        "pr",
        "42",
        "pr123456",
        commit_date="2026-11-07T08:30:00Z",
        main_commit_sha="main123456",
        main_commit_date="2026-11-06T08:30:00Z",
    )
    installed_pr = json.loads(state_path.read_text(encoding="utf-8"))
    assert installed_pr["commit_sha"] == "pr123456"
    assert installed_pr["commit_date"] == "2026-11-07T08:30:00Z"
    assert installed_pr["main_commit_sha"] == "main123456"
    assert installed_pr["main_commit_date"] == "2026-11-06T08:30:00Z"
    assert installed_pr["skip_until"] == 1234567890

    um.save_update_state(
        "branch",
        "main",
        "main987654",
        commit_date="2026-11-08T08:30:00Z",
    )
    installed_main = json.loads(state_path.read_text(encoding="utf-8"))
    assert installed_main["commit_sha"] == "main987654"
    assert installed_main["commit_date"] == "2026-11-08T08:30:00Z"
    assert installed_main["main_commit_sha"] == "main987654"
    assert installed_main["main_commit_date"] == "2026-11-08T08:30:00Z"


def test_persist_commit_metadata_does_not_change_install_time(tmp_path, monkeypatch):
    state_path = tmp_path / "update_state.json"
    monkeypatch.setattr(um, "get_update_state_path", lambda: state_path)
    original = {
        "source_type": "pr",
        "source_name": "42",
        "commit_sha": "oldsha123456",
        "installed_at": 123.0,
    }
    state_path.write_text(json.dumps(original), encoding="utf-8")

    um.persist_update_state_commit_metadata(
        commit_sha="newsha123456",
        commit_date="2026-11-07T08:30:00Z",
        main_commit_sha="mainsha123456",
        main_commit_date="2026-11-06T08:30:00Z",
    )

    saved = json.loads(state_path.read_text(encoding="utf-8"))
    assert saved["commit_sha"] == "newsha123456"
    assert saved["commit_date"] == "2026-11-07T08:30:00Z"
    assert saved["main_commit_sha"] == "mainsha123456"
    assert saved["main_commit_date"] == "2026-11-06T08:30:00Z"
    assert saved["installed_at"] == 123.0


def test_fetch_ref_date_falls_back_to_author_date(monkeypatch):
    monkeypatch.setattr(
        um,
        "_api_get",
        lambda _ep: {"commit": {"author": {"date": "2026-01-02T03:04:05Z"}}},
    )
    assert um.fetch_ref_date("abc1234def") == "2026-01-02T03:04:05Z"


def test_fetch_ref_date_refuses_unsafe_refs(monkeypatch):
    seen = []
    monkeypatch.setattr(um, "_api_get", lambda ep: seen.append(ep))
    assert um.fetch_ref_date("../../../etc/passwd") is None
    assert um.fetch_ref_date("feature/slashes") is None
    assert um.fetch_ref_date("") is None
    assert seen == []  # nothing unsafe reached the API


def test_fetch_ref_date_refuses_dot_segments(monkeypatch):
    """The character class alone admits ".." — a URL normaliser eats it, and
    ``commits/..`` then addresses the repo rather than a commit."""
    seen = []
    monkeypatch.setattr(um, "_api_get", lambda ep: seen.append(ep))
    for ref in ("..", ".", "...", "..%2f", "2.0..2.1", ".hidden"):
        assert um.fetch_ref_date(ref) is None, ref
    assert seen == []


def test_is_safe_ref_still_accepts_real_tags():
    """The tags and SHAs the pickers actually offer must keep resolving."""
    for ref in ("2.03", "2.02-E", "v1.9.1", "abc1234def", "main", "some_branch"):
        assert um._is_safe_ref(ref) is True, ref


def test_fetch_commit_date_still_rejects_non_hex(monkeypatch):
    seen = []
    monkeypatch.setattr(um, "_api_get", lambda ep: seen.append(ep))
    assert um.fetch_commit_date("not-a-sha") is None
    assert um.fetch_commit_date("") is None
    assert seen == []


def test_resolve_build_mtime_prefers_release_published_at(monkeypatch):
    called = []
    monkeypatch.setattr(um, "fetch_ref_date", lambda ref: called.append(ref))
    ts = um.resolve_build_mtime("release", "2.4", "2.4", "2026-08-08T11:02:30Z")
    assert ts == 1786186950
    assert called == []  # a release needs no extra round trip


def test_resolve_build_mtime_falls_back_to_commit_date(monkeypatch):
    monkeypatch.setattr(
        um,
        "fetch_ref_date",
        lambda ref: "2026-01-02T03:04:05Z" if ref == "abc1234def" else None,
    )
    assert um.resolve_build_mtime("branch", "main", "abc1234def") == 1767323045


def test_resolve_build_mtime_dates_a_tag_by_its_name(monkeypatch):
    monkeypatch.setattr(
        um,
        "fetch_ref_date",
        lambda ref: "2026-01-02T03:04:05Z" if ref == "2.4" else None,
    )
    assert um.resolve_build_mtime("tag", "2.4", None) == 1767323045


def test_resolve_build_mtime_returns_none_when_unresolvable(monkeypatch):
    monkeypatch.setattr(um, "fetch_ref_date", lambda _ref: None)
    assert um.resolve_build_mtime("branch", "main", "deadbeef1") is None


def test_stamp_addon_mod_writes_when_newer(tmp_path, monkeypatch):
    path = _meta_at(
        tmp_path,
        monkeypatch,
        '{"mod": 100, "config": {"a": 1}, "disabled": false, "name": "Ankimon"}',
    )
    assert um.stamp_addon_mod(500) is True
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["mod"] == 500
    # Anki owns every other key in this file; none of them may be lost.
    assert data["config"] == {"a": 1}
    assert data["disabled"] is False
    assert data["name"] == "Ankimon"


def test_stamp_addon_mod_stamps_when_key_absent(tmp_path, monkeypatch):
    path = _meta_at(tmp_path, monkeypatch, '{"name": "Ankimon"}')
    assert um.stamp_addon_mod(500) is True
    assert json.loads(path.read_text(encoding="utf-8"))["mod"] == 500


def test_stamp_addon_mod_never_moves_backwards(tmp_path, monkeypatch):
    """A deliberate downgrade keeps the build the user chose.

    Anki compares ``installed_at >= server_mtime``, so lowering ``mod`` is what
    surfaces an AnkiWeb build. Refusing to lower it means installing an older tag
    does not invite Anki to put the AnkiWeb copy straight back over the top, and
    it keeps the stamp monotonic so it can never leave a user worse off.
    """
    path = _meta_at(tmp_path, monkeypatch, '{"mod": 900}')
    assert um.stamp_addon_mod(500) is False
    assert json.loads(path.read_text(encoding="utf-8"))["mod"] == 900


def test_stamp_addon_mod_is_a_noop_when_unchanged(tmp_path, monkeypatch):
    _meta_at(tmp_path, monkeypatch, '{"mod": 500}')
    assert um.stamp_addon_mod(500) is False


def test_stamp_addon_mod_leaves_missing_meta_alone(tmp_path, monkeypatch):
    """No meta.json means Anki is not managing this install (clone / hand-unzip)."""
    path = _meta_at(tmp_path, monkeypatch)
    assert um.stamp_addon_mod(500) is False
    assert not path.exists()


def test_stamp_addon_mod_leaves_unparseable_meta_untouched(tmp_path, monkeypatch):
    path = _meta_at(tmp_path, monkeypatch, "{not json")
    assert um.stamp_addon_mod(500) is False
    assert path.read_text(encoding="utf-8") == "{not json"


def test_write_json_atomic_leaves_no_temp_file_behind(tmp_path):
    """The temp file must be renamed away on success and removed on failure."""
    path = tmp_path / "meta.json"
    um._write_json_atomic(path, {"mod": 1})
    assert json.loads(path.read_text(encoding="utf-8")) == {"mod": 1}
    assert list(tmp_path.iterdir()) == [path]

    class _Unserialisable:
        pass

    with pytest.raises(TypeError):
        um._write_json_atomic(path, {"mod": _Unserialisable()})
    # the original survives and the aborted temp file is gone
    assert json.loads(path.read_text(encoding="utf-8")) == {"mod": 1}
    assert list(tmp_path.iterdir()) == [path]


def test_stamp_addon_mod_rejects_nonpositive(tmp_path, monkeypatch):
    path = _meta_at(tmp_path, monkeypatch, '{"mod": 100}')
    assert um.stamp_addon_mod(0) is False
    assert um.stamp_addon_mod(-1) is False
    assert json.loads(path.read_text(encoding="utf-8"))["mod"] == 100


def test_resolve_build_mtime_dates_a_tag_by_its_release(monkeypatch):
    """Tags name published releases and install identical code, so they share a date."""
    called = []
    monkeypatch.setattr(um, "fetch_ref_date", lambda ref: called.append(ref))
    ts = um.resolve_build_mtime("tag", "2.4", "2.4", "2026-08-08T11:02:30Z")
    assert ts == 1786186950
    assert called == []


def test_resolve_build_mtime_clamps_a_future_commit_date(monkeypatch):
    """A skewed clock or a crafted committer date must not pin mod into the future.

    stamp_addon_mod never moves backwards, so an unclamped future value would
    suppress every AnkiWeb update until that date actually arrived.
    """
    monkeypatch.setattr(um, "fetch_ref_date", lambda _ref: "2099-01-01T00:00:00Z")
    before = int(time.time())
    ts = um.resolve_build_mtime("pr", "123", "abc1234def")
    assert ts is not None
    assert before <= ts <= int(time.time())


def test_resolve_build_mtime_does_not_repeat_a_failed_lookup(monkeypatch):
    """commit_sha and source_name are the same string on the tag/release paths."""
    called = []
    monkeypatch.setattr(um, "fetch_ref_date", lambda ref: called.append(ref))
    assert um.resolve_build_mtime("tag", "2.4", "2.4") is None
    assert called == ["2.4"]


# --- apply_update end to end ---------------------------------------------------


def _staged_install(tmp_path, monkeypatch, *, mock_engine=True):
    """Set apply_update up to run past the git-clone guard against a temp dir."""
    addon = tmp_path / "addon"
    addon.mkdir()
    (addon / "old.py").write_text("old", encoding="utf-8")
    (addon / "meta.json").write_text(
        json.dumps({"mod": 100, "config": {"k": 1}, "disabled": False}),
        encoding="utf-8",
    )
    zip_path = tmp_path / "update.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr("ankimon-main/src/Ankimon/__init__.py", "new")
        zf.writestr("ankimon-main/src/Ankimon/new.py", "new")

    monkeypatch.setattr(um, "addon_dir", addon)
    monkeypatch.setattr(um, "is_git_clone", lambda: False)
    monkeypatch.setattr(um, "_get_gitignore_patterns", lambda: [])
    monkeypatch.setattr(um, "_fetch_submodule_sha", lambda _ref: None)
    if mock_engine:
        monkeypatch.setattr(um, "_engine_files", lambda *a, **k: nullcontext({}))
    monkeypatch.setattr(um, "save_update_state", lambda *a, **k: None)
    monkeypatch.setattr(um, "get_meta_json_path", lambda: addon / "meta.json")
    monkeypatch.setattr(um, "fetch_ref_date", lambda _ref: None)  # no network
    return addon, zip_path


def test_apply_update_returns_the_release_date_to_stamp(tmp_path, monkeypatch):
    """The published_at threaded from the dialog comes back as pending_mod."""
    addon, zip_path = _staged_install(tmp_path, monkeypatch)

    seen = {}
    real_resolve = um.resolve_build_mtime

    def _spy(source_type, source_name, commit_sha, published_at=None):
        seen["args"] = (source_type, source_name, commit_sha, published_at)
        return real_resolve(source_type, source_name, commit_sha, published_at)

    monkeypatch.setattr(um, "resolve_build_mtime", _spy)

    # Distinct values in every slot, so a transposed argument cannot pass.
    ok, _msg, pending_mod = um.apply_update(
        str(zip_path), "release", "rel-name", "sha-value", "2026-08-08T11:02:30Z"
    )

    assert ok is True
    assert seen["args"] == ("release", "rel-name", "sha-value", "2026-08-08T11:02:30Z")
    assert pending_mod == 1786186950
    # and the install really happened
    assert (addon / "new.py").exists()
    assert not (addon / "old.py").exists()


def test_apply_update_never_writes_meta_json_itself(tmp_path, monkeypatch):
    """The structural half of the concurrency fix.

    apply_update runs in a QueryOp worker. meta.json is Anki's file and Anki
    read-modify-writes it from the main thread, so the worker must not touch it
    at all — it resolves the timestamp and hands it back. If this assertion ever
    fails, the read-modify-write has crept back onto the worker thread and the
    lost-update race is live again.
    """
    addon, zip_path = _staged_install(tmp_path, monkeypatch)
    before = (addon / "meta.json").read_text(encoding="utf-8")

    ok, _msg, pending_mod = um.apply_update(
        str(zip_path), "release", "2.4", "2.4", "2026-08-08T11:02:30Z"
    )

    assert ok is True
    assert pending_mod == 1786186950  # resolved, but deliberately not written
    assert (addon / "meta.json").read_text(encoding="utf-8") == before


def test_a_concurrent_config_write_survives_the_stamp(tmp_path, monkeypatch):
    """The regression this worker/main-thread split exists for.

    Anki keeps running while the updater worker installs. If the worker had
    snapshotted meta.json and written it back, a config Anki wrote in between —
    the add-on config dialog, an enable/disable toggle — would be reverted to
    that snapshot. Resolving in the worker and writing on the main thread means
    the write reads whatever is actually on disk at the moment it runs.
    """
    addon, zip_path = _staged_install(tmp_path, monkeypatch)
    meta_path = addon / "meta.json"

    # --- worker thread: install, resolve the date, touch nothing else ---
    ok, _msg, pending_mod = um.apply_update(
        str(zip_path), "release", "2.4", "2.4", "2026-08-08T11:02:30Z"
    )
    assert ok is True and pending_mod == 1786186950

    # --- main thread, meanwhile: Anki writes a config change ---
    meta_path.write_text(
        json.dumps({"mod": 100, "config": {"k": 2, "added": True}, "disabled": True}),
        encoding="utf-8",
    )

    # --- main thread: the stamp, reading current state rather than a snapshot ---
    assert um.stamp_addon_mod(pending_mod) is True

    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    assert meta["mod"] == 1786186950
    # The change that a stale snapshot would have silently discarded.
    assert meta["config"] == {"k": 2, "added": True}
    assert meta["disabled"] is True


def test_apply_update_does_not_stamp_when_the_install_rolls_back(tmp_path, monkeypatch):
    """A late failure restores the old build, so meta.json must not claim the new one.

    Returning a timestamp here would have the caller date restored old code as
    the new build -- Anki would read it as current and suppress the update that
    repairs it. The guard is that the rollback path returns None, and the
    dialog's success callback only stamps when the install actually succeeded.
    """
    addon, zip_path = _staged_install(tmp_path, monkeypatch)

    def explode(msg):
        if "Update complete" in msg:
            raise RuntimeError("taskman gone")

    ok, msg, pending_mod = um.apply_update(
        str(zip_path),
        "release",
        "2.4",
        "2.4",
        "2026-08-08T11:02:30Z",
        status_cb=explode,
    )

    assert ok is False
    assert pending_mod is None  # nothing for the caller to stamp
    assert not (addon / "new.py").exists()
    assert "original code files were restored" in msg.lower()
    assert (addon / "old.py").read_text(encoding="utf-8") == "old"
    # ...and meta.json still describes the build that is actually on disk
    assert json.loads((addon / "meta.json").read_text(encoding="utf-8"))["mod"] == 100


def _file_contents(directory):
    return {
        path.relative_to(directory).as_posix(): path.read_bytes()
        for path in directory.rglob("*")
        if path.is_file()
    }


def _backups(addon):
    return list(
        (addon / "user_files" / "update_backups").glob("ankimon_update_backup_*")
    )


@pytest.fixture
def recovery_install(tmp_path, monkeypatch):
    real_save_state = um.save_update_state
    addon, archive = _staged_install(tmp_path, monkeypatch)
    (addon / "nested").mkdir()
    (addon / "nested/legacy.py").write_bytes(b"old nested code")
    # These files must survive every outcome. Try to overwrite them from the
    # archive as well, including children of directories pruned during backup.
    preserved = [
        "user_files/ankimon.db",
        "user_files/update_backups/previous/old.py",
        "cache.log/file.py",
        "another/cache.env/file.py",
        "HelpInfos.html/file.py",
    ]
    with zipfile.ZipFile(archive, "a") as package:
        for name in preserved:
            path = addon / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"keep")
            package.writestr("ankimon-main/src/Ankimon/" + name, b"replacement")
    monkeypatch.setattr(um, "_get_gitignore_patterns", lambda: ["*.log", "*.env"])
    monkeypatch.setattr(um, "save_update_state", real_save_state)
    resources = types.ModuleType("Ankimon.resources")
    resources.addon_ver = "2.5"
    monkeypatch.setitem(sys.modules, resources.__name__, resources)

    yield addon, archive
    assert all((addon / name).read_bytes() == b"keep" for name in preserved)
    assert not archive.exists()


@pytest.mark.parametrize("obstacle", ["user_files", "user_files/update_backups"])
def test_unavailable_backup_storage_aborts(tmp_path, monkeypatch, obstacle):
    addon, archive = _staged_install(tmp_path, monkeypatch)
    path = addon / obstacle
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"keep")
    before = _file_contents(addon)
    ok, message, _ = um.apply_update(str(archive))
    assert not ok and "before addon files were changed" in message
    assert _file_contents(addon) == before and not archive.exists()


@pytest.mark.skipif(os.name != "nt", reason="requires Windows read-only attributes")
def test_windows_readonly_code_refused_before_backup(recovery_install):
    addon, archive = recovery_install
    original = addon / "old.py"
    before = _file_contents(addon)
    original.chmod(stat.S_IREAD)
    try:
        ok, message, stamp = um.apply_update(str(archive))
        assert (
            not ok and stamp is None and "read-only" in message and "old.py" in message
        )
        assert _file_contents(addon) == before
        assert not _backups(addon)
    finally:
        original.chmod(stat.S_IWRITE)


def test_unreadable_inventory_aborts(recovery_install, monkeypatch):
    addon, archive = recovery_install
    before = _file_contents(addon)

    def walk(path, *, onerror):
        onerror(PermissionError("unreadable code directory"))

    with monkeypatch.context() as patch:
        patch.setattr(um.os, "walk", walk)
        ok, message, _ = um.apply_update(str(archive))
    assert not ok and "unreadable code directory" in message
    assert _file_contents(addon) == before


@pytest.mark.parametrize("phase", ["backup", "restore"])
@pytest.mark.parametrize("fault", ["copy error", "short copy", "mkdir"])
def test_copy_failures_preserve_recoverable_originals(
    recovery_install, monkeypatch, phase, fault
):
    addon, archive = recovery_install
    before = _file_contents(addon)
    backup_root = addon / "user_files/update_backups"
    real_copy = um.shutil.copy2
    real_mkdir = Path.mkdir

    def targeted(path):
        return path.is_relative_to(backup_root) == (phase == "backup")

    def copy(source, destination):
        if (
            destination.name == "legacy.py"
            and targeted(destination)
            and fault != "mkdir"
        ):
            destination.write_bytes(b"short")
            if fault == "copy error":
                raise PermissionError("copy blocked")
            return
        return real_copy(source, destination)

    def mkdir(path, *args, **kwargs):
        if fault == "mkdir" and path.name == "nested" and targeted(path):
            raise PermissionError("mkdir blocked")
        return real_mkdir(path, *args, **kwargs)

    def status(message):
        if message == "__PROGRESS__100|100" or message.startswith("Update failed:"):
            raise RuntimeError("status window closed")

    monkeypatch.setattr(um.shutil, "copy2", copy)
    monkeypatch.setattr(Path, "mkdir", mkdir)
    ok, message, stamp = um.apply_update(str(archive), status_cb=status)
    assert not ok and stamp is None
    if phase == "backup":
        assert "before addon files were changed" in message
        assert _file_contents(addon) == before and not _backups(addon)
    else:
        (backup,) = _backups(addon)
        assert "Rollback incomplete" in message and "status window closed" in message
        assert "nested/legacy.py" in message and str(backup) in message
        assert _file_contents(backup) == {
            "old.py": b"old",
            "nested/legacy.py": b"old nested code",
        }
        assert (addon / "old.py").read_bytes() == b"old"
        if os.name == "posix":
            assert backup.stat().st_mode & 0o777 == 0o700


def test_missing_backup_does_not_prevent_other_restores(recovery_install):
    addon, archive = recovery_install

    def status(message):
        if message == "__PROGRESS__100|100":
            (backup,) = _backups(addon)
            (backup / "old.py").unlink()
            raise OSError("install interrupted")

    ok, message, _ = um.apply_update(str(archive), status_cb=status)
    (backup,) = _backups(addon)
    assert not ok and "Rollback incomplete" in message and "old.py" in message
    assert str(backup) in message
    assert (addon / "nested/legacy.py").read_bytes() == b"old nested code"


@pytest.mark.parametrize("fault", [None, "file", "directory"])
def test_backup_sync_precedes_removal(recovery_install, monkeypatch, fault):
    addon, archive = recovery_install
    before = _file_contents(addon)
    directories = []
    files = []

    def sync_file(fd):
        files.append(fd)
        assert (addon / "old.py").exists()
        if fault == "file":
            raise OSError("file sync failed")

    def sync_directory(path):
        directories.append(path)
        assert (addon / "old.py").exists()
        if fault == "directory" and path == addon:
            raise OSError("directory sync failed")

    monkeypatch.setattr(os, "fsync", sync_file)
    monkeypatch.setattr(um, "_fsync_directory", sync_directory)
    ok, message, _ = um.apply_update(str(archive))
    assert ok is (fault is None)
    if fault != "file":
        backup = directories[0].parent
        assert len(files) == 2
        assert directories == [
            backup / "nested",
            backup,
            backup.parent,
            backup.parent.parent,
            addon,
        ]
    if fault:
        assert "before addon files were changed" in message
        assert _file_contents(addon) == before


@pytest.mark.parametrize("had_state", [False, True])
@pytest.mark.parametrize(
    "failure",
    [
        None,
        "Update complete. Installed 2 files.",
        "__PROGRESS__100|100",
        "Update complete.",
    ],
)
def test_only_completed_update_publishes_state(
    recovery_install, monkeypatch, had_state, failure
):
    addon, archive = recovery_install
    state_path = addon / "user_files/update_state.json"
    if had_state:
        state_path.write_bytes(b'{"commit_sha":"old-sha","skip_until":123}')
    before = _file_contents(addon)
    monkeypatch.setattr(um, "fetch_commit_date", lambda _sha: "2026-11-08")

    def status(message):
        if message == failure:
            raise OSError("final status failed")

    ok, message, stamp = um.apply_update(
        str(archive),
        "branch",
        "exp",
        "new-sha",
        main_commit_sha="main-sha",
        main_commit_date="2026-11-06",
        status_cb=status,
    )
    assert not _backups(addon)
    if failure:
        assert (
            not ok and stamp is None and "original code files were restored" in message
        )
        assert _file_contents(addon) == before
    else:
        assert ok and (addon / "new.py").read_bytes() == b"new"
        state = json.loads(state_path.read_bytes())
        assert state.pop("installed_at") > 0
        if had_state:
            assert state.pop("skip_until") == 123
        assert state == dict(
            source_type="branch",
            source_name="exp",
            commit_sha="new-sha",
            commit_date="2026-11-08",
            main_commit_sha="main-sha",
            main_commit_date="2026-11-06",
            addon_version="2.5",
        )


@pytest.mark.parametrize("rollback", [False, True])
def test_backup_cleanup_failure_preserves_install_result(
    recovery_install, monkeypatch, rollback
):
    addon, archive = recovery_install

    def status(message):
        if rollback and message == "__PROGRESS__100|100":
            raise OSError("install interrupted")

    def blocked(*args, **kwargs):
        raise PermissionError("cleanup blocked")

    monkeypatch.setattr(um.shutil, "rmtree", blocked)
    ok, _, _ = um.apply_update(str(archive), status_cb=status)
    (backup,) = _backups(addon)
    assert ok is not rollback and (backup / "old.py").read_bytes() == b"old"
    assert (addon / "old.py").exists() is rollback
    assert (addon / "new.py").exists() is not rollback


@pytest.fixture
def engine_update(tmp_path, monkeypatch):
    """A real pair of GitHub-format ZIPs, with a small pinned engine."""
    addon, archive = _staged_install(tmp_path, monkeypatch, mock_engine=False)
    engine = addon / "poke_engine"
    hashes = {}
    for name in um.engine_install.REQUIRED:
        path = engine / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(name.encode())
        hashes[name] = hashlib.sha256(name.encode()).hexdigest()
    pin = {"commit": um.DEFAULT_SUBMODULE_SHA, "files": hashes}
    read = um.engine_install.engine_manifest
    monkeypatch.setattr(
        um.engine_install,
        "engine_manifest",
        lambda data=None: pin if data is None else read(data),
    )
    (addon / "user_files").mkdir()
    (addon / "user_files/ankimon.db").write_bytes(b"save")
    (addon / "user_files/update_state.json").write_bytes(b'{"commit_sha":"old"}')
    with zipfile.ZipFile(archive, "a") as package:
        package.writestr("ankimon-main/src/Ankimon/poke_engine/", b"")
    engine_zip = tmp_path / "engine.zip"

    def download(url, progress_cb):
        assert (addon / "old.py").exists() and not (addon / "new.py").exists()
        assert (engine / "constants.py").exists()
        assert not _backups(addon)
        progress_cb(1, 2)
        progress_cb(2, 2)
        return str(engine_zip)

    monkeypatch.setattr(um, "_download_zip_to_temp", download)
    yield addon, archive, engine_zip
    assert not archive.exists() and not engine_zip.exists()
    assert (addon / "user_files/ankimon.db").read_bytes() == b"save"


def test_matching_engine_is_never_removed_or_downloaded(engine_update, monkeypatch):
    addon, archive, _ = engine_update

    def unexpected_download(*args, **kwargs):
        pytest.fail("downloaded an engine we already have")

    monkeypatch.setattr(um, "_download_zip_to_temp", unexpected_download)
    refused = _lock(monkeypatch, "constants.py")
    snapshot = _file_contents(addon / "poke_engine")

    def status(message):
        if message == "Installing new files...":
            assert _file_contents(addon / "poke_engine") == snapshot

    ok, message, _ = um.apply_update(str(archive), status_cb=status)
    assert ok, message
    assert not refused and _file_contents(addon / "poke_engine") == snapshot


@pytest.mark.parametrize(
    "fault",
    [
        "interrupted",
        "offline",
        "not a zip",
        "incomplete",
        "damaged",
        "wrong commit",
        "unsafe path",
    ],
)
def test_engine_failure_leaves_live_install_untouched(
    engine_update, monkeypatch, fault
):
    addon, archive, engine_zip = engine_update
    if fault == "interrupted":
        # Even a healthy installation used to lose its entire engine here.
        monkeypatch.setattr(um, "_fetch_submodule_sha", lambda ref: "9" * 40)
    else:
        # Same revision does not guarantee a complete local installation.
        (addon / "poke_engine/objects.py").unlink()
    before = _file_contents(addon)
    if fault == "interrupted":

        def interrupt(*args, **kwargs):
            raise SystemExit("Anki quit during the engine download")

        monkeypatch.setattr(um, "_download_zip_to_temp", interrupt)
    elif fault == "offline":
        monkeypatch.setattr(um, "_download_zip_to_temp", lambda *args, **kwargs: None)
    elif fault == "not a zip":
        engine_zip.write_bytes(b"bad archive")
    else:
        with zipfile.ZipFile(engine_zip, "w") as package:
            if fault == "wrong commit":
                package.comment = b"9" * 40
            for name in um.engine_install.REQUIRED:
                if fault == "incomplete" and name == "constants.py":
                    continue
                bad = fault == "damaged" and name == "objects.py"
                package.writestr(
                    "engine-123/" + name, b"damaged" if bad else name.encode()
                )
            if fault == "unsafe path":
                package.writestr("engine-123/../new.py", b"bad")
    status = []
    if fault == "interrupted":
        with pytest.raises(SystemExit):
            um.apply_update(str(archive), status_cb=status.append)
    else:
        ok, message, stamp = um.apply_update(
            str(archive), "release", "2.8.0", status_cb=status.append
        )
        assert not ok and stamp is None
        assert "before addon files were changed" in message
    assert (
        "Removing old addon code..." not in status
        and "__PROGRESS__100|100" not in status
    )
    assert _file_contents(addon) == before and not _backups(addon)


@pytest.mark.parametrize("error", ["stale manifest", "bad contents", None])
def test_new_engine_is_checked_against_target_manifest(
    engine_update, monkeypatch, error
):
    addon, archive, engine_zip = engine_update
    before = _file_contents(addon)
    sha = "8" * 40
    hashes = um.engine_install.engine_manifest()["files"].copy()
    hashes["objects.py"] = hashlib.sha256(b"new").hexdigest()
    monkeypatch.setattr(um, "_fetch_submodule_sha", lambda _: sha)
    with zipfile.ZipFile(archive, "a") as target:
        target.writestr(
            "ankimon-main/src/Ankimon/" + um.engine_install.MANIFEST,
            json.dumps(
                {
                    "commit": "7" * 40 if error == "stale manifest" else sha,
                    "files": hashes,
                }
            ),
        )
    if error != "stale manifest":
        with zipfile.ZipFile(engine_zip, "w") as package:
            package.comment = sha.encode()
            for name in hashes:
                data = b"new" if name == "objects.py" and not error else name.encode()
                package.writestr("engine/" + name, data)
    ok, message, _ = um.apply_update(str(archive))
    if error:
        assert not ok and "before addon files were changed" in message
        assert _file_contents(addon) == before and not _backups(addon)
    else:
        assert ok and (addon / "poke_engine/objects.py").read_bytes() == b"new"


@pytest.mark.parametrize("changed_pin", [False, True])
def test_truncated_manifest_cannot_remove_a_working_module(
    engine_update, monkeypatch, changed_pin
):
    addon, archive, engine_zip = engine_update
    before = _file_contents(addon)
    sha = "8" * 40 if changed_pin else um.DEFAULT_SUBMODULE_SHA
    monkeypatch.setattr(um, "_fetch_submodule_sha", lambda _: sha)
    hashes = um.engine_install.engine_manifest()["files"].copy()
    del hashes["constants.py"]
    with zipfile.ZipFile(archive, "a") as target:
        target.writestr(
            "ankimon-main/src/Ankimon/" + um.engine_install.MANIFEST,
            json.dumps({"commit": sha, "files": hashes}),
        )
    if changed_pin:
        with zipfile.ZipFile(engine_zip, "w") as package:
            for name in um.engine_install.REQUIRED:
                package.writestr("engine/" + name, name.encode())
    ok, message, stamp = um.apply_update(str(archive))
    assert not ok and stamp is None
    assert ("constants.py" if changed_pin else "manifest") in message
    assert _file_contents(addon) == before and not _backups(addon)


def test_target_engine_may_drop_a_file_this_version_needs(engine_update, monkeypatch):
    addon, archive, engine_zip = engine_update
    sha = "8" * 40
    hashes = um.engine_install.engine_manifest()["files"].copy()
    del hashes["data/parse_smogon_stats.py"]
    hashes["objects.py"] = hashlib.sha256(b"new").hexdigest()
    monkeypatch.setattr(um, "_fetch_submodule_sha", lambda _: sha)
    with zipfile.ZipFile(archive, "a") as target:
        target.writestr(
            "ankimon-main/src/Ankimon/" + um.engine_install.MANIFEST,
            json.dumps({"commit": sha, "files": hashes}),
        )
    with zipfile.ZipFile(engine_zip, "w") as package:
        for name in hashes:
            data = b"new" if name == "objects.py" else name.encode()
            package.writestr("engine/" + name, data)
    ok, message, _ = um.apply_update(str(archive))
    assert ok, message
    assert not (addon / "poke_engine/data/parse_smogon_stats.py").exists()
    assert (addon / "poke_engine/objects.py").read_bytes() == b"new"


@pytest.mark.parametrize("changed_pin", [False, True])
def test_engine_repair_and_version_change_keep_unchanged_files(
    engine_update, monkeypatch, changed_pin
):
    addon, archive, engine_zip = engine_update
    engine = addon / "poke_engine"
    if changed_pin:
        monkeypatch.setattr(um, "_fetch_submodule_sha", lambda ref: "9" * 40)
    else:
        (engine / "objects.py").write_bytes(b"corrupt")
    expected = b"new" if changed_pin else b"objects.py"
    with zipfile.ZipFile(engine_zip, "w") as package:
        for name in um.engine_install.REQUIRED:
            package.writestr(
                "engine-123/" + name,
                expected if name == "objects.py" else name.encode(),
            )
    refused = _lock(monkeypatch, "constants.py")
    status = []
    ok, message, _ = um.apply_update(str(archive), status_cb=status.append)
    assert ok, message
    assert not refused and (engine / "objects.py").read_bytes() == expected
    assert not (addon / "old.py").exists() and (addon / "new.py").exists()
    progress = [
        int(msg.removeprefix("__PROGRESS__").split("|")[0])
        for msg in status
        if msg.startswith("__PROGRESS__")
    ]
    assert progress == sorted(progress) and progress[-2] < progress[-1] == 100


@pytest.mark.parametrize(
    "fault", ["partial engine file", "final callback", "cleanup blocked"]
)
def test_rollback_removes_only_files_installed_by_this_attempt(
    tmp_path, monkeypatch, fault
):
    addon, archive = _staged_install(tmp_path, monkeypatch, mock_engine=False)
    engine = addon / "poke_engine"
    engine.mkdir()
    (engine / "old.py").write_bytes(b"old engine")
    (engine / "personal.log").write_bytes(b"preserve me")
    engine_zip = tmp_path / "engine.zip"
    with zipfile.ZipFile(engine_zip, "w") as package:
        for name in um.engine_install.REQUIRED:
            package.writestr("engine-123/" + name, b"engine")
        package.writestr("engine-123/new/module.py", b"engine")
        package.writestr("engine-123/personal.log", b"replacement")
    monkeypatch.setattr(um, "_get_gitignore_patterns", lambda: ["*.log"])
    monkeypatch.setattr(um, "_fetch_submodule_sha", lambda _: "c" * 40)
    monkeypatch.setattr(um, "_download_zip_to_temp", lambda *a, **k: str(engine_zip))

    new_module = engine / "new" / "module.py"
    original_copy = um.shutil.copyfileobj
    original_unlink = Path.unlink

    def copy(source, target):
        if fault == "partial engine file" and Path(target.name) == new_module:
            target.write(b"partial")
            raise OSError("disk full")
        original_copy(source, target)

    def unlink(path, *args, **kwargs):
        if fault == "cleanup blocked" and path == new_module:
            raise PermissionError("locked")
        return original_unlink(path, *args, **kwargs)

    def status(message):
        if message == "__PROGRESS__100|100":
            (addon / "unrelated.py").write_bytes(b"created during install")
            raise RuntimeError("final callback failed")

    monkeypatch.setattr(um.shutil, "copyfileobj", copy)
    monkeypatch.setattr(Path, "unlink", unlink)
    ok, message, stamp = um.apply_update(str(archive), status_cb=status)
    assert not ok and stamp is None
    assert (addon / "old.py").read_bytes() == b"old"
    assert (engine / "old.py").read_bytes() == b"old engine"
    assert (engine / "personal.log").read_bytes() == b"preserve me"
    assert not (addon / "new.py").exists()
    assert (engine / "new").exists() is (fault == "cleanup blocked")
    if fault != "partial engine file":
        assert (addon / "unrelated.py").read_bytes() == b"created during install"
    if fault == "cleanup blocked":
        assert "Rollback incomplete" in message and "module.py" in message
        assert list((addon / "user_files" / "update_backups").glob("*/old.py"))
    else:
        assert "original code files were restored" in message


def _lock(monkeypatch, name, tries=None):
    """Make Windows refuse to delete ``name``: always, or for the first ``tries``."""
    refused = []
    unlink = Path.unlink

    def locked(path, *args, **kwargs):
        if path.name == name and (tries is None or len(refused) < tries):
            refused.append(path)
            raise PermissionError(13, "Access is denied", str(path))
        return unlink(path, *args, **kwargs)

    def is_lock(error):
        return isinstance(error, PermissionError)

    monkeypatch.setattr(Path, "unlink", locked)
    monkeypatch.setattr(um, "_is_file_lock_error", is_lock)
    retry = um._retry_on_file_lock.__globals__
    monkeypatch.setitem(retry, "_is_file_lock_error", is_lock)
    monkeypatch.setitem(
        retry,
        "time",
        types.SimpleNamespace(sleep=lambda _: None, monotonic=time.monotonic),
    )
    return refused


def test_update_leaves_unchanged_files_alone(recovery_install, monkeypatch):
    """A font that Windows won't let go of must not undo the update."""
    addon, archive = recovery_install
    (addon / "font.ttf").write_bytes(b"same font")
    (addon / "same_size.py").write_bytes(b"old!")
    with zipfile.ZipFile(archive, "a") as package:
        package.writestr("ankimon-main/src/Ankimon/font.ttf", b"same font")
        package.writestr("ankimon-main/src/Ankimon/same_size.py", b"new!")
    refused = _lock(monkeypatch, "font.ttf")

    ok, message, _ = um.apply_update(str(archive))

    assert ok, message
    assert not refused
    assert (addon / "font.ttf").read_bytes() == b"same font"
    assert (addon / "same_size.py").read_bytes() == b"new!"
    assert (addon / "new.py").exists() and not (addon / "old.py").exists()


def test_update_waits_for_a_file_that_is_briefly_in_use(recovery_install, monkeypatch):
    addon, archive = recovery_install
    refused = _lock(monkeypatch, "old.py", tries=2)

    ok, message, _ = um.apply_update(str(archive))

    assert ok, message
    assert len(refused) == 2 and not (addon / "old.py").exists()


def test_update_says_which_file_was_in_use_and_what_to_do(
    recovery_install, monkeypatch
):
    addon, archive = recovery_install
    before = _file_contents(addon)
    logged = []
    services = types.ModuleType("Ankimon.services")
    services.services = types.SimpleNamespace(
        logger=types.SimpleNamespace(log=lambda *entry: logged.append(entry))
    )
    monkeypatch.setitem(sys.modules, services.__name__, services)
    _lock(monkeypatch, "old.py")

    ok, message, stamp = um.apply_update(str(archive))

    assert not ok and stamp is None
    assert _file_contents(addon) == before
    assert "original code files were restored" in message and "old.py" in message
    assert "close Anki" in message and "/releases" in message
    ((level, entry),) = logged
    assert level == "error" and "old.py" in entry


def test_rollback_waits_for_a_file_that_is_briefly_in_use(
    recovery_install, monkeypatch
):
    addon, archive = recovery_install
    before = _file_contents(addon)
    refused = _lock(monkeypatch, "new.py", tries=2)

    def status(message):
        if message == "__PROGRESS__100|100":
            raise OSError("install interrupted")

    ok, message, _ = um.apply_update(str(archive), status_cb=status)

    assert not ok and len(refused) == 2
    assert "original code files were restored" in message
    assert _file_contents(addon) == before and not _backups(addon)


def test_gitignore_holds_back_only_the_two_fonts(monkeypatch):
    """Installed versions read .gitignore from main while they update. Whatever it
    lists is neither deleted nor installed, so a file added by accident would never
    be updated again."""
    root = _SRC.parent
    monkeypatch.setattr(
        um.urllib.request, "urlopen", lambda *a, **k: (root / ".gitignore").open("rb")
    )
    shipped = subprocess.run(
        ["git", "ls-files", "-z", "src/Ankimon"],
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    ).stdout.split("\0")
    patterns = um._fetch_gitignore_patterns()
    held_back = {
        rel
        for rel in (path[len("src/Ankimon/") :] for path in shipped if path)
        if um._should_preserve(rel, patterns)
    }
    assert held_back == {
        "addon_files/Early GameBoy.ttf",
        "addon_files/pkmn_w.ttf",
        "user_files/README.txt",
    }


def test_update_closes_and_reopens_the_sound_player(monkeypatch):
    calls = []
    utils = types.ModuleType("Ankimon.utils")
    utils.suspend_audio = lambda: calls.append("suspend")
    utils.resume_audio = lambda: calls.append("resume")
    monkeypatch.setitem(sys.modules, utils.__name__, utils)

    um.pause_sounds_for_update()
    um.resume_sounds_after_update()

    assert calls == ["suspend", "resume"]


@pytest.mark.parametrize("fault", ["missing", "raises"])
def test_sound_player_trouble_never_stops_an_update(monkeypatch, capsys, fault):
    utils = types.ModuleType("Ankimon.utils")
    if fault == "raises":

        def broken():
            raise RuntimeError("player is gone")

        utils.suspend_audio = utils.resume_audio = broken
    monkeypatch.setitem(sys.modules, utils.__name__, utils)

    um.pause_sounds_for_update()
    um.resume_sounds_after_update()

    reported = capsys.readouterr().out
    assert "Could not close sound files" in reported
    assert "Could not resume sounds" in reported
