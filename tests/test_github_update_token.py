"""Exercise the real updater and bridge with disposable credentials and no network."""

import io
import json
import threading
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from email.message import Message
from pathlib import Path
from unittest.mock import Mock

import pytest

from test_update_manager_web import _HeldQueryOp, _QueryOp, web

api = web.github_api
updater = web.updater
TOKEN = "test-token-for-ankimon"


@pytest.fixture(autouse=True)
def vault(tmp_path, monkeypatch):
    saved = {}

    def credential(account, value=None):
        if value is None:
            return saved.get(account, "")
        if value:
            saved[account] = value
        else:
            saved.pop(account, None)

    monkeypatch.setattr(api, "credential", credential)
    monkeypatch.setattr(api, "access", api.UpdateToken(tmp_path / "github_token.id"))
    monkeypatch.setattr(urllib.request, "urlopen", lambda *_a, **_kw: response())
    return saved


def response(data=None):
    body = io.BytesIO(json.dumps(data or {}).encode())
    body.status = 200
    body.geturl = lambda: api.ANKIMON_API
    body.headers = Message()
    body.headers["X-RateLimit-Remaining"] = "4940"
    body.headers["X-RateLimit-Limit"] = "5000"
    body.headers["X-RateLimit-Reset"] = "1800000000"
    return body


def http_error(code):
    return urllib.error.HTTPError(
        api.ANKIMON_API, code, "test", {}, io.BytesIO(b'{"message":"test"}')
    )


def test_anonymous_by_default_does_not_touch_credentials(monkeypatch):
    store = Mock()
    monkeypatch.setattr(api, "credential", store)
    send = Mock(return_value=response())
    monkeypatch.setattr(urllib.request, "urlopen", send)
    updater._api_get("branches")
    assert not send.call_args.args[0].has_header("Authorization")
    store.assert_not_called()
    assert not api.access.marker.exists()


def test_save_reopen_replace_and_remove(vault, monkeypatch):
    assert api.change_token(" " + TOKEN + "\n") == ""
    marker = api.access.marker
    assert vault == {marker.read_text(): TOKEN}
    assert TOKEN not in marker.read_text()
    assert api.access.status() == {"state": "saved"}
    monkeypatch.setattr(api, "access", api.UpdateToken(marker))
    assert api.access.current() == TOKEN
    assert api.change_token("replacement") == ""
    assert vault == {marker.read_text(): "replacement"}
    assert api.change_token("") == ""
    assert vault == {}
    assert not marker.exists()
    assert api.access.current() == ""
    assert api.access.status() == {"state": "anonymous"}


@pytest.mark.parametrize(
    "text", ["  ", "Bearer key", "a\r\nInjected: foo", "🙂", "x" * 256]
)
def test_invalid_input_never_reaches_github_or_clears_token(text, monkeypatch):
    api.access.replace(TOKEN)
    send = Mock()
    monkeypatch.setattr(urllib.request, "urlopen", send)
    assert api.change_token(text) == "format"
    send.assert_not_called()
    assert api.access.current() == TOKEN


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (http_error(401), "invalid"),
        (http_error(403), "denied"),
        (http_error(429), "denied"),
        (TimeoutError(TOKEN), "connection"),
    ],
)
def test_failed_verification_keeps_existing_credential(monkeypatch, error, expected):
    api.access.replace("original")
    monkeypatch.setattr(urllib.request, "urlopen", Mock(side_effect=error))
    assert api.change_token(TOKEN) == expected
    assert api.UpdateToken(api.access.marker).current() == "original"


def test_no_plaintext_fallback_when_os_store_unavailable(monkeypatch):
    monkeypatch.setattr(api, "credential", Mock(side_effect=OSError(TOKEN)))
    assert api.change_token(TOKEN) == ""
    assert api.access.current() == TOKEN
    assert api.access.status() == {"state": "session"}
    assert not list(api.access.marker.parent.iterdir())
    assert api.UpdateToken(api.access.marker).current() == ""


def test_existing_locked_store_cannot_silently_replace_or_remove(monkeypatch):
    api.access.replace("original")
    monkeypatch.setattr(api, "credential", Mock(side_effect=OSError(TOKEN)))
    monkeypatch.setattr(api, "access", api.UpdateToken(api.access.marker))
    assert api.access.current() == ""
    assert api.access.status() == {"state": "unavailable"}
    assert api.change_token(TOKEN) == "storage"
    assert api.change_token("") == "storage"
    assert api.access.marker.exists()


def test_public_status_does_not_block_on_password_prompt(monkeypatch):
    prompting = threading.Event()
    unlocked = threading.Event()

    def ask_for_access(*_args):
        prompting.set()
        assert unlocked.wait(5)

    monkeypatch.setattr(api, "credential", ask_for_access)
    with ThreadPoolExecutor(2) as workers:
        saving = workers.submit(api.change_token, TOKEN)
        try:
            assert prompting.wait(2)
            status = workers.submit(api.access.status)
            assert status.result(timeout=2) == {"state": "anonymous"}
        finally:
            unlocked.set()
        assert saving.result() == ""
        assert api.access.status() == {"state": "saved"}


def test_stale_failure_cannot_disable_a_replacement():
    api.access.replace("old")
    api.access.replace(TOKEN)
    api.access.rejected("old")
    api.access.observe("old", response().headers)
    assert api.access.current() == TOKEN
    assert api.access.status() == {"state": "saved"}


def test_damaged_id_can_be_cleared_and_replaced():
    api.access.marker.write_bytes(b"truncated")
    assert api.access.current() == ""
    assert api.access.status() == {"state": "unavailable"}
    assert api.change_token("") == ""
    assert not api.access.marker.exists()
    assert api.change_token(TOKEN) == ""
    assert api.UpdateToken(api.access.marker).current() == TOKEN


def test_token_only_on_initial_api_requests(monkeypatch):
    seen = []

    def send(req, timeout):
        seen.append(req)
        return response({"type": "submodule", "sha": "1234567"})

    monkeypatch.setattr(urllib.request, "urlopen", send)
    assert api.change_token(TOKEN) == ""
    updater._api_get("branches")
    assert updater._fetch_submodule_sha("main") == "1234567"
    assert len(seen) == 3
    # Archives come from github.com, outside the API and its rate limit.
    Path(updater._download_pr_zip("1234567")).unlink()
    archive = seen.pop()
    assert archive.host == "github.com"
    assert not archive.has_header("Authorization")
    for req in seen:
        assert req.get_header("Authorization") == "Bearer " + TOKEN
        assert TOKEN not in req.full_url
        redirect = urllib.request.HTTPRedirectHandler().redirect_request(
            req, None, 302, "Found", {}, "https://codeload.github.com/repo"
        )
        assert not redirect.has_header("Authorization")
    assert api.access.status() == {
        "state": "saved",
        "remaining": 4940,
        "limit": 5000,
        "reset": 1800000000,
    }


@pytest.mark.parametrize(
    "url",
    [
        "https://github.com/h0tp-ftw/ankimon/archive/main.zip",
        "https://raw.githubusercontent.com/h0tp-ftw/ankimon/main/.gitignore",
        "https://api.github.com.example.org/repos/h0tp-ftw/ankimon/tags",
        "https://api.github.com@elsewhere.example/repos/h0tp-ftw/ankimon/tags",
        "http://api.github.com/repos/h0tp-ftw/ankimon/pulls",
        "https://api.github.com/repos/h0tp-ftw/ankimon-other/zipball/main",
        "https://api.github.com/repos/other/repo/zipball/main",
    ],
)
def test_untrusted_archive_url_is_always_anonymous(url, monkeypatch):
    api.access.replace(TOKEN)
    send = Mock(return_value=response())
    monkeypatch.setattr(urllib.request, "urlopen", send)
    Path(updater._download_zip_to_temp(url)).unlink()
    assert not send.call_args.args[0].has_header("Authorization")


def test_rejected_token_is_not_repeated_and_rate_limits_are_preserved(monkeypatch):
    api.access.replace(TOKEN)
    headers = []

    def send(req, timeout):
        headers.append(req.get_header("Authorization"))
        raise http_error(401 if headers[-1] else 429)

    monkeypatch.setattr(urllib.request, "urlopen", send)
    for _ in range(2):
        assert updater.fetch_tags() == []
        assert updater.consume_api_error() == "rate_limited"
    assert headers == ["Bearer " + TOKEN, None, None]
    assert api.access.status()["state"] == "rejected"


def test_authenticated_rate_limit_is_not_retried(monkeypatch):
    api.access.replace(TOKEN)
    send = Mock(side_effect=http_error(429))
    monkeypatch.setattr(urllib.request, "urlopen", send)
    assert updater.fetch_tags() == []
    assert updater.consume_api_error() == "rate_limited"
    send.assert_called_once()
    assert api.access.current() == TOKEN


def test_maintainer_token_does_not_expose_draft_releases(monkeypatch):
    draft = {"tag_name": "3.1", "draft": True, "zipball_url": "draft"}
    monkeypatch.setattr(updater, "_api_get", lambda endpoint: [draft])
    assert updater.fetch_releases() == []
    monkeypatch.setattr(updater, "_api_get", lambda endpoint: draft)
    assert updater.fetch_release_by_tag("3.1") is None
    assert updater.consume_api_error() == "not_found"


@pytest.mark.parametrize("status", [302, 401])
def test_sprite_metadata_does_not_forward_credentials(monkeypatch, status):
    api.access.replace(TOKEN)
    first_response = Mock(status_code=status, is_redirect=status == 302)
    anonymous = response()
    anonymous.headers.replace_header("X-RateLimit-Limit", "60")
    anonymous.headers.replace_header("X-RateLimit-Remaining", "0")
    send = Mock(side_effect=[first_response, anonymous])
    monkeypatch.setattr("requests.get", send)
    api.get_sprite_metadata("commits/main", timeout=10)
    first, second = send.call_args_list
    assert first.args[0] == api.SPRITES_API + "/commits/main"
    assert first.kwargs["headers"] == {"Authorization": "Bearer " + TOKEN}
    assert first.kwargs["allow_redirects"] is False
    assert "headers" not in second.kwargs
    first_response.close.assert_called_once()
    if status == 401:
        assert api.access.status()["state"] == "rejected"
        assert api.access.status()["remaining"] == 0
    else:
        assert api.access.status() == {"state": "saved"}


def test_bridge_refreshes_after_success_only_and_never_echoes_token(monkeypatch):
    monkeypatch.setattr(web, "QueryOp", _QueryOp)
    bridge = web.UpdateManagerBridge(window=None)
    bridge._send = Mock()
    bridge.loadData = Mock()
    bridge.setGitHubToken(TOKEN)
    bridge.loadData.assert_called_once_with(refresh_developer=True)
    monkeypatch.setattr(api, "change_token", Mock(side_effect=ValueError(TOKEN)))
    bridge.setGitHubToken(TOKEN)
    bridge._send.assert_called_with("onGitHubTokenChanged", {"error": "storage"})
    assert TOKEN not in repr(bridge._send.call_args_list)
    assert bridge.loadData.call_count == 1


def test_reopening_during_verification_does_not_race_the_refresh(monkeypatch):
    monkeypatch.setattr(web, "QueryOp", _HeldQueryOp)
    monkeypatch.setattr(_HeldQueryOp, "started", [])
    bridge = web.UpdateManagerBridge(window=None)
    bridge._send = Mock()
    bridge.setGitHubToken(TOKEN)
    bridge.loadData()
    assert len(_HeldQueryOp.started) == 1
    assert api.access.status() == {"state": "anonymous"}
    _HeldQueryOp.started[0].finish()
    assert len(_HeldQueryOp.started) == 2
    assert api.access.status() == {"state": "saved"}
