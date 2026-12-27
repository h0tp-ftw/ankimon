"""How often the updaters ask GitHub, and what they do once it refuses.

Without a token, everyone on a network shares 60 GitHub API requests an hour. A
stand-in for GitHub counts what the real updater code sends. No network is used.
"""

import io
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile
from email.message import Message
from email.utils import formatdate
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import Mock

import pytest
import requests

from Ankimon import changelog
from Ankimon.pyobj import sprite_updater
from test_update_manager_web import _QueryOp, web

api = web.github_api
updater = web.updater
API = api.ANKIMON_API + "/"
REPO = Path(__file__).parent.parent
OLD, NEW, RELEASED, SPRITES = ("a" * 40, "b" * 40, "c" * 40, "d" * 40)
ENGINE = "e" * 40


def _commit(sha):
    return {
        "sha": sha,
        "commit": {"message": "Change", "committer": {"date": "2026-12-01T00:00:00Z"}},
    }


class GitHub:
    """Answers the updater's requests and lists the ones that use up the limit."""

    def __init__(self):
        self.sent = []
        self.limited = False
        self.clock_ahead = 0
        self.answers = {
            "releases?per_page=100": [
                {
                    "tag_name": "2.6.0-E",
                    "body": "Notes",
                    "zipball_url": f"{API}zipball/2.6.0-E",
                    "published_at": "2026-12-01T00:00:00Z",
                }
            ],
            "branches/main": {"commit": {"sha": NEW}},
            "branches": [{"name": "main"}],
            "tags?per_page=100": [
                {"name": "2.6.0-E", "zipball_url": f"{API}zipball/refs/tags/2.6.0-E"}
            ],
            "pulls?state=open&per_page=100": [],
            "commits/2.6.0-E": _commit(RELEASED),
            "releases/tags/2.6.0-E": {"tag_name": "2.6.0-E", "body": "Notes"},
            f"compare/{OLD}...{NEW}": {"status": "ahead", "commits": [_commit(NEW)]},
            f"compare/{RELEASED}...{OLD}": {"status": "ahead", "commits": []},
            **{f"commits/{sha}": _commit(sha) for sha in (OLD, NEW, RELEASED)},
            "sprites/commits/main": _commit(SPRITES),
            f"sprites/git/trees/{SPRITES}?recursive=1": {"tree": []},
        }

    def headers(self, remaining):
        headers = Message()
        # GitHub's clock, which can differ from the computer's.
        now = time.time() + self.clock_ahead
        headers["Date"] = formatdate(now, usegmt=True)
        headers["X-RateLimit-Limit"] = "60"
        headers["X-RateLimit-Remaining"] = str(remaining)
        headers["X-RateLimit-Reset"] = str(int(now) + 1800)
        return headers

    def _answer(self, endpoint):
        self.sent.append(endpoint)
        if self.limited:
            return 403, {"message": "API rate limit exceeded"}
        if endpoint in self.answers:
            return 200, self.answers[endpoint]
        return 404, {"message": "Not Found"}

    def urlopen(self, request, timeout=None):
        url = request.full_url
        assert url.startswith(API), f"not an API request: {url}"
        status, data = self._answer(url[len(API) :])
        body = io.BytesIO(json.dumps(data).encode())
        headers = self.headers(0 if self.limited else 50)
        if status != 200:
            raise urllib.error.HTTPError(url, status, "", headers, body)
        body.headers = headers
        return body

    def get(self, url, headers=None, timeout=None, allow_redirects=True):
        assert url.startswith(api.SPRITES_API + "/"), url
        status, data = self._answer("sprites/" + url[len(api.SPRITES_API) + 1 :])
        response = requests.Response()
        response.status_code, response.url = status, url
        response._content = json.dumps(data).encode()
        response.headers.update(self.headers(0 if self.limited else 50))
        return response

    def take(self):
        sent, self.sent = self.sent, []
        return sent


@pytest.fixture
def github(tmp_path, monkeypatch):
    server = GitHub()
    # Other test files load their own copies. In Anki there is only one.
    monkeypatch.setitem(sys.modules, "Ankimon.pyobj.github_api", api)
    monkeypatch.setitem(sys.modules, "Ankimon.pyobj.update_manager", updater)
    monkeypatch.setattr(sprite_updater, "get_sprite_metadata", api.get_sprite_metadata)
    monkeypatch.setattr(urllib.request, "urlopen", server.urlopen)
    monkeypatch.setattr(requests, "get", server.get)
    monkeypatch.setattr(api, "access", api.UpdateToken(tmp_path / "github_token.id"))
    monkeypatch.setattr(web, "QueryOp", _QueryOp)
    monkeypatch.setattr(web, "user_path_sprites", tmp_path / "sprites")
    monkeypatch.setattr(updater, "is_git_clone", lambda: False)
    monkeypatch.setattr(
        updater, "get_update_state_path", lambda: tmp_path / "update_state.json"
    )
    (tmp_path / "update_state.json").write_text(
        json.dumps(
            {
                "source_type": "branch",
                "source_name": "main",
                "commit_sha": OLD,
                "addon_version": changelog.addon_ver,
            }
        )
    )
    monkeypatch.setattr(changelog, "addon_ver", "2.6.0-E")
    (tmp_path / "sprites").mkdir()
    return server


def restart():
    """Anki was closed and opened: only what is on disk is left."""
    api.answers = api.SavedAnswers(api.answers.folder)
    api.access._paused_until.clear()


def later(monkeypatch, seconds):
    now = time.time() + seconds
    monkeypatch.setattr(api.time, "time", lambda: now)


def start(tmp_path):
    """The GitHub lookups of one Anki start on the main channel."""
    changelog.download_changelog()
    sha = updater.fetch_branch_sha("main")
    commits = updater.fetch_branch_commits(sha, OLD) if sha else []
    sprites = sprite_updater.calculate_sprite_diff(tmp_path / "sprites", silent=True)
    return sha, commits, sprites["status"]


def open_update_manager():
    sent = {}
    bridge = web.UpdateManagerBridge(window=None)
    bridge._send = lambda name, payload: sent.update({name: payload})
    bridge.loadData()
    bridge.loadDeveloperData()
    return sent


def test_a_busy_hour_stays_far_below_the_limit(github, tmp_path, monkeypatch):
    """Restarting Anki and reopening the Update Manager used to repeat it all."""
    began = time.time()
    for minutes in range(0, 60, 6):
        monkeypatch.setattr(api.time, "time", lambda: began + minutes * 60)
        restart()
        assert start(tmp_path) == (
            NEW,
            [{"sha": "b" * 7, "message": "Change"}],
            "up_to_date",
        )
        for _ in range(3):
            page = open_update_manager()
            assert page["onUpdateData"]["remote_sha"] == NEW
            assert page["onUpdateData"]["releases"][0]["name"] == "2.6.0-E"
            assert page["onDeveloperData"]["branches"] == [{"name": "main"}]
    # 10 starts and 30 visits: 6 lookups that can change, four times each, and
    # one each for the 7 that cannot.
    assert len(github.sent) <= 6 * 4 + 7
    assert github.sent.count(f"compare/{OLD}...{NEW}") == 1
    assert github.sent.count(f"commits/{OLD}") == 1


def test_a_second_start_asks_nothing_and_a_later_one_only_what_can_change(
    github, tmp_path, monkeypatch
):
    start(tmp_path)
    assert len(github.take()) == 5
    restart()
    start(tmp_path)
    assert github.take() == []
    restart()
    later(monkeypatch, 16 * 60)
    start(tmp_path)
    assert github.take() == ["branches/main", "sprites/commits/main"]


def test_token_answers_are_never_written_to_disk_or_shown_without_it(github):
    """A maintainer's token also sees releases that are not published yet."""
    api.access._set("maintainer", "session")
    github.answers["releases"] = [{"tag_name": "9.9", "draft": True}]
    assert updater._api_get("releases")[0]["tag_name"] == "9.9"
    assert updater._api_get("releases")[0]["tag_name"] == "9.9"
    assert github.take() == ["releases"]
    assert not api.answers.folder.exists()

    api.access._set("", "anonymous")
    github.answers["releases"] = []
    assert updater._api_get("releases") == []
    assert github.take() == ["releases"]


def test_a_new_token_does_not_read_the_anonymous_answers_on_disk(github):
    """ "Save & refresh" would otherwise show the same page again."""
    updater.fetch_releases(per_page=100)
    restart()
    api.access._set("maintainer", "session")
    updater.fetch_releases(per_page=100)
    assert len(github.sent) == 2


def test_sprite_answers_for_a_token_stay_off_the_disk(github):
    api.access._set("maintainer", "session")
    for _ in range(2):
        assert api.get_sprite_metadata("commits/main", 10).json()["sha"] == SPRITES
    assert len(github.sent) == 1
    assert not api.answers.folder.exists()


def test_answer_belongs_to_the_credential_that_was_sent(github, monkeypatch):
    """Disconnecting during a request must not save its answer as anonymous."""
    api.access._set("maintainer", "session")
    send = github.urlopen

    def disconnect_meanwhile(request, timeout=None):
        response = send(request)
        api.access._set("", "anonymous")
        return response

    monkeypatch.setattr(urllib.request, "urlopen", disconnect_meanwhile)
    updater._api_get("branches/main")
    assert not api.answers.folder.exists()
    assert api.answers.get(API + "branches/main", "") is None


def test_token_owners_get_news_sooner(github, monkeypatch):
    api.access._set("token", "session")
    updater.fetch_branch_sha("main")
    later(monkeypatch, 61)
    updater.fetch_branch_sha("main")
    assert github.take() == ["branches/main"] * 2


@pytest.mark.parametrize(
    "content",
    [b"", b"not gzip", api.gzip.compress(b"[]"), api.gzip.compress(b"{")],
    # gzip writes the time in its header, so the bytes would name a new test each run.
    ids=["empty", "not-gzip", "not-an-answer", "not-json"],
)
def test_damaged_saved_answer_is_asked_for_again(github, content):
    updater.fetch_branch_sha("main")
    (saved,) = api.answers.folder.iterdir()
    saved.write_bytes(content)
    restart()
    assert updater.fetch_branch_sha("main") == NEW
    assert len(github.sent) == 2


def test_unwritable_folder_only_costs_the_next_start_a_request(github, tmp_path):
    blocked = tmp_path / "file"
    blocked.write_text("")
    api.answers = api.SavedAnswers(blocked / "github_cache")
    assert updater.fetch_branch_sha("main") == NEW
    assert updater.fetch_branch_sha("main") == NEW
    assert len(github.sent) == 1


def test_old_files_are_removed(github, monkeypatch):
    updater.fetch_branch_sha("main")
    restart()
    later(monkeypatch, 31 * 24 * 60 * 60)
    updater.fetch_branches()
    assert len(list(api.answers.folder.iterdir())) == 1


def test_missing_page_is_remembered_as_missing(github):
    for _ in range(2):
        assert updater.fetch_release_by_tag("9.9") is None
        assert updater.consume_api_error() == "not_found"
    assert len(github.sent) == 1


def test_nothing_is_sent_after_a_refusal_until_the_limit_resets(
    github, tmp_path, monkeypatch
):
    github.limited = True
    # The wait must be right even if the computer's clock is two hours off.
    github.clock_ahead = 2 * 60 * 60
    page = open_update_manager()
    assert page["onUpdateData"]["releases_error"] == "rate_limited"
    assert page["onDeveloperData"]["errors"]["pr"] == "rate_limited"
    assert len(github.take()) == 1

    # The sprites are in another repository, but share the same limit.
    result = sprite_updater.calculate_sprite_diff(tmp_path / "sprites")
    assert (result["status"], result["rate_limited"]) == ("error", True)
    assert github.take() == []

    github.limited = False
    later(monkeypatch, 31 * 60)
    assert updater.fetch_branch_sha("main") == NEW


def test_a_token_is_not_held_up_by_the_anonymous_limit(github):
    github.limited = True
    updater.fetch_branch_sha("main")
    github.limited = False
    api.access._set("token", "session")
    assert updater.fetch_branch_sha("main") == NEW


@pytest.mark.parametrize(
    ("status", "headers", "paused"),
    [
        (429, {"Retry-After": "60"}, True),
        (403, {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "1"}, False),
        (
            403,
            {"X-RateLimit-Remaining": "12", "X-RateLimit-Reset": "9999999999"},
            False,
        ),
        (404, {"Retry-After": "60"}, False),
        (429, {"Retry-After": "Wed, 21 Oct 2026 07:28:00 GMT"}, False),
        (429, None, False),
    ],
)
def test_only_a_wait_that_github_asked_for_counts(status, headers, paused):
    access = api.UpdateToken(Path("unused"))
    access.answered("", status, headers)
    assert access.paused("") is paused


def test_a_wrong_reset_time_cannot_stop_updates_for_long(github, monkeypatch):
    api.access.answered("", 429, {"Retry-After": str(10**6)})
    assert api.access.paused("")
    # Set back by a day, the clock says that the pause has a day to go.
    now = time.time()
    monkeypatch.setattr(api.time, "time", lambda: now - 24 * 60 * 60)
    assert not api.access.paused("")
    monkeypatch.setattr(api.time, "time", lambda: now + 61 * 60)
    assert not api.access.paused("")


def test_answers_from_before_the_clock_was_set_back_are_not_used(github, monkeypatch):
    updater.fetch_branch_sha("main")
    later(monkeypatch, -60 * 60)
    updater.fetch_branch_sha("main")
    assert len(github.sent) == 2


def test_a_refused_sprite_check_stops_the_other_requests(github, tmp_path):
    github.limited = True
    sprite_updater.calculate_sprite_diff(tmp_path / "sprites", silent=True)
    assert github.take() == ["sprites/commits/main"]
    assert updater.fetch_branch_sha("main") is None
    assert updater.consume_api_error() == "rate_limited"
    assert github.take() == []


def test_the_check_button_ends_a_pause_from_another_network(github, tmp_path):
    github.limited = True
    updater.fetch_branch_sha("main")
    github.limited = False
    sprite_updater.calculate_sprite_diff(tmp_path / "sprites", silent=True)
    assert api.access.paused("")
    sprite_updater.calculate_sprite_diff(tmp_path / "sprites", ignore_snooze=True)
    assert updater.fetch_branch_sha("main") == NEW


@pytest.mark.parametrize(
    ("endpoint", "status", "minutes"),
    [
        ("branches/main", 200, 15),
        ("pulls?state=open&per_page=100", 200, 15),
        (f"compare/{OLD}...main", 200, 15),
        (f"commits/{OLD[:7]}", 200, 15),
        ("releases/tags/2.6.0-E", 200, 24 * 60),
        ("commits/2.6.0-E", 200, 24 * 60),
        (f"commits/{OLD}", 200, 30 * 24 * 60),
        (f"compare/{OLD}...{NEW}", 200, 30 * 24 * 60),
        (f"commits?sha={NEW}&per_page=5", 200, 30 * 24 * 60),
        (f"git/trees/{SPRITES}?recursive=1", 200, 30 * 24 * 60),
        (f"contents/src/Ankimon/poke_engine?ref={NEW}", 200, 30 * 24 * 60),
        ("contents/src/Ankimon/poke_engine?ref=main", 200, 0),
        # What is missing now can be published at any moment.
        ("releases/tags/2.6.0-E", 404, 15),
        (f"commits/{OLD}", 404, 15),
    ],
)
def test_how_long_an_answer_is_used(endpoint, status, minutes):
    assert api._max_age(API + endpoint, status, "") == minutes * 60


def test_page_keeps_working_from_saved_answers_while_limited(github, monkeypatch):
    open_update_manager()
    github.limited = True
    restart()
    later(monkeypatch, 60 * 60)
    page = open_update_manager()["onUpdateData"]
    assert page["releases"][0]["name"] == "2.6.0-E"
    assert page["releases_error"] is None

    restart()
    later(monkeypatch, 25 * 60 * 60)
    assert open_update_manager()["onUpdateData"]["releases_error"] == "rate_limited"


def test_old_pull_requests_are_not_offered_while_limited(github, monkeypatch):
    """They are installed by the commit in the answer, which may be outdated."""
    entry = {"number": 12, "title": "Fix", "head": {"sha": OLD, "ref": "fix"}}
    github.answers["pulls?state=open&per_page=100"] = [entry]
    assert len(open_update_manager()["onDeveloperData"]["prs"]) == 1
    github.limited = True
    later(monkeypatch, 16 * 60)
    page = open_update_manager()["onDeveloperData"]
    assert page["prs"] == []
    assert page["errors"] == {"tag": None, "branch": None, "pr": "rate_limited"}


def test_limited_git_checkout_keeps_the_last_known_branch(github, monkeypatch):
    monkeypatch.setattr(updater, "is_git_clone", lambda: True)
    monkeypatch.setattr(
        updater, "get_git_checkout_info", lambda: {"full_sha": OLD, "branch": "main"}
    )
    open_update_manager()
    github.limited = True
    page = open_update_manager()["onUpdateData"]
    assert (page["remote_sha"], page["branch_error"]) == (NEW, None)


@pytest.mark.parametrize("limited", [False, True])
def test_first_check_after_an_ankiweb_update_uses_no_saved_commit(
    github, monkeypatch, limited
):
    """It is recorded as the installed commit, and never looked up again."""
    updater.fetch_branch_sha("main")
    path = updater.get_update_state_path()
    path.write_text(
        json.dumps({**updater.read_update_state(), "addon_version": "an older one"})
    )
    initialized = []
    monkeypatch.setattr(
        changelog, "run_query", lambda task, *_: initialized.append(task())
    )
    github.answers["branches/main"] = {"commit": {"sha": RELEASED}}
    github.limited = limited
    changelog.check_branch_update(True, True)
    # While limited, nothing is recorded and the next start tries again.
    assert initialized == [None if limited else RELEASED]
    expected = OLD if limited else RELEASED
    assert updater.read_update_state()["commit_sha"] == expected


def test_git_pull_is_noticed_at_once(github, monkeypatch):
    monkeypatch.setattr(updater, "is_git_clone", lambda: True)
    checkout = {"full_sha": OLD, "branch": "main"}
    monkeypatch.setattr(updater, "get_git_checkout_info", lambda: checkout)
    assert open_update_manager()["onUpdateData"]["relation"] == "ahead"
    checkout["full_sha"] = "f" * 40
    github.answers["branches/main"] = {"commit": {"sha": "f" * 40}}
    page = open_update_manager()["onUpdateData"]
    assert page["remote_sha"] == page["local_sha"] == "f" * 40


# --- installing ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        (f"{API}zipball/2.6.0-E", "refs/tags/2.6.0-E"),
        (f"{API}zipball/refs/tags/2.6.0-E", "refs/tags/2.6.0-E"),
        (f"{API}zipball/{NEW}", NEW),
    ],
)
def test_archives_do_not_use_the_api(url, expected):
    base = "https://github.com/h0tp-ftw/ankimon/archive/"
    assert updater._archive_url(url) == f"{base}{expected}.zip"
    assert updater._archive_url(f"{base}main.zip") == f"{base}main.zip"


def test_release_download_works_while_the_api_refuses(github, monkeypatch):
    github.limited = True
    updater._api_get("branches")
    seen = []

    def send(request, timeout):
        seen.append((request.host, request.get_header("Authorization")))
        body = io.BytesIO(b"zip")
        body.headers = Message()
        return body

    monkeypatch.setattr(urllib.request, "urlopen", send)
    Path(updater._download_zip_to_temp(f"{API}zipball/2.6.0-E")).unlink()
    assert seen == [("github.com", None)]


@pytest.fixture
def install(github, tmp_path, monkeypatch):
    """Install an archive over a disposable add-on while GitHub refuses requests."""
    addon = tmp_path / "addon"
    (addon / "user_files").mkdir(parents=True)
    (addon / "old.py").write_text("old")
    monkeypatch.setattr(updater, "addon_dir", addon)
    monkeypatch.setattr(updater, "_get_gitignore_patterns", lambda: ["user_files"])
    engine = Mock(return_value=nullcontext({}))
    monkeypatch.setattr(updater, "_engine_files", engine)

    def run(source_type="branch", name="main", sha=None, comment=NEW, pin=ENGINE):
        archive = tmp_path / "update.zip"
        with zipfile.ZipFile(archive, "w") as bundle:
            prefix = "ankimon-main/src/Ankimon/"
            bundle.writestr(prefix + "__init__.py", "")
            bundle.writestr(
                prefix + "pyobj/update_manager.py", f'DEFAULT_SUBMODULE_SHA = "{pin}"\n'
            )
            bundle.comment = comment.encode()
        success, message, _mod = updater.apply_update(
            str(archive), source_type, name, sha
        )
        assert success, message
        return updater.read_update_state(), engine.call_args.args[0]

    return run


def test_limited_install_records_the_real_commit_and_engine(install, github):
    """It saved an empty commit, so every later start offered the same update."""
    github.limited = True
    state, engine = install()
    assert state["commit_sha"] == state["main_commit_sha"] == NEW
    assert engine == ENGINE


def test_archive_corrects_an_outdated_branch_answer(install, github):
    state, _engine = install(sha=OLD)
    assert state["commit_sha"] == NEW


def test_archive_without_a_commit_keeps_the_known_one(install, github):
    state, engine = install(comment="", pin="not a commit", sha=OLD)
    assert state["commit_sha"] == OLD
    assert engine == updater.DEFAULT_SUBMODULE_SHA


def test_engine_comes_from_github_when_it_answers(install, github):
    engine = {"type": "submodule", "sha": "9" * 40}
    github.answers[f"contents/src/Ankimon/poke_engine?ref={NEW}"] = engine
    assert install()[1] == "9" * 40


def test_engine_of_a_moving_name_is_always_asked_for(github):
    endpoint = "contents/src/Ankimon/poke_engine?ref=main"
    github.answers[endpoint] = {"type": "submodule", "sha": "9" * 40}
    assert updater._fetch_submodule_sha("main") == "9" * 40
    github.limited = True
    assert updater._fetch_submodule_sha("main") is None
    assert github.sent == [endpoint] * 2


@pytest.mark.parametrize(
    ("source", "endpoint"),
    [(("branch", "main"), "branches/main"), (("pr", "12"), "pulls/12")],
)
def test_installing_forgets_where_the_source_was(install, github, source, endpoint):
    """Otherwise the saved, older commit is offered as an update."""
    github.answers["pulls/12"] = {"head": {"sha": OLD}}
    updater._api_get(endpoint)
    install(*source)
    github.take()
    restart()
    updater._api_get(endpoint)
    assert github.take() == [endpoint]


def test_bundled_engine_commit_matches_the_submodule():
    """Installs fall back to this value, so a new engine has to change both."""
    try:
        entry = subprocess.run(
            ["git", "ls-files", "-s", "src/Ankimon/poke_engine"],
            cwd=REPO,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.split()
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("not a Git checkout")
    if not entry:
        pytest.skip("not a Git checkout")
    assert updater.DEFAULT_SUBMODULE_SHA == entry[1]


# --- sprites ------------------------------------------------------------------


def test_matching_sprites_are_recorded_without_losing_the_snooze(github, tmp_path):
    state = tmp_path / "sprites_update_state.json"
    state.write_text(json.dumps({"updated_at": 5, "snooze_until": 7}))
    result = sprite_updater.calculate_sprite_diff(tmp_path / "sprites", silent=True)
    assert result["status"] == "up_to_date"
    assert json.loads(state.read_text()) == {
        "updated_at": 5,
        "snooze_until": 7,
        "commit_sha": SPRITES,
    }


def test_unknown_obsolete_sprites_are_looked_for_again(github, tmp_path):
    """The old list could not be read, so there may be files left to remove."""
    state = tmp_path / "sprites_update_state.json"
    state.write_text(json.dumps({"commit_sha": OLD}))
    result = sprite_updater.calculate_sprite_diff(tmp_path / "sprites", silent=True)
    assert result["status"] == "up_to_date"
    assert json.loads(state.read_text())["commit_sha"] == OLD


def test_the_check_button_always_asks_github(github, tmp_path):
    for _ in range(2):
        sprite_updater.calculate_sprite_diff(tmp_path / "sprites", ignore_snooze=True)
    assert github.sent.count("sprites/commits/main") == 2
    assert github.sent.count(f"sprites/git/trees/{SPRITES}?recursive=1") == 1
