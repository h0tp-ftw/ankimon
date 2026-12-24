"""Exercise the real updater and bridge with disposable credentials and no network."""

import ctypes
import io
import json
import ssl
import sys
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
store = sys.modules[api.StoreError.__module__]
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


def test_a_locked_store_keeps_what_it_has_and_the_new_token_works_until_restart(
    vault, monkeypatch
):
    api.access.replace("original")
    before = dict(vault)
    unlocked = api.credential
    monkeypatch.setattr(api, "credential", Mock(side_effect=OSError(TOKEN)))
    monkeypatch.setattr(api, "access", api.UpdateToken(api.access.marker))
    assert api.access.current() == ""
    assert api.access.status() == {"state": "unavailable"}
    assert api.change_token(TOKEN) == ""
    assert api.access.current() == TOKEN
    assert api.access.status() == {"state": "session"}
    # Removing must not claim success while the old token can still come back.
    assert api.change_token("") == "storage"
    monkeypatch.setattr(api, "credential", unlocked)
    assert vault == before
    assert api.UpdateToken(api.access.marker).current() == "original"


def test_the_entry_of_another_build_of_anki_is_replaced_for_good(vault, monkeypatch):
    """macOS lets any program change or delete an entry, but only the one that
    made it can read it without asking."""
    api.access.replace("original")
    foreign = set(vault)
    plain = api.credential

    def credential(account, value=None):
        if value is None and account in foreign:
            raise store.StoreError("Keychain error -25293")
        return plain(account, value)

    monkeypatch.setattr(api, "credential", credential)
    monkeypatch.setattr(api, "access", api.UpdateToken(api.access.marker))
    assert api.access.current() == ""
    assert api.change_token(TOKEN) == ""
    assert api.UpdateToken(api.access.marker).current() == TOKEN
    assert vault == {api.access.marker.read_text(): TOKEN}


def test_saved_means_that_the_token_can_be_read_back(vault, monkeypatch):
    plain = api.credential
    monkeypatch.setattr(api, "credential", lambda *a: "" if len(a) == 1 else plain(*a))
    assert api.change_token(TOKEN) == ""
    assert api.access.status() == {
        "state": "session",
        "reason": "it could not be read back",
    }
    assert vault == {}
    assert not list(api.access.marker.parent.iterdir())


def test_a_marker_that_cannot_be_written_leaves_no_entry_behind(vault, monkeypatch):
    api.access.replace("original")
    before = dict(vault)
    monkeypatch.setattr(Path, "replace", Mock(side_effect=PermissionError))
    assert api.change_token(TOKEN) == ""
    assert api.access.status() == {"state": "session"}
    assert vault == before
    assert [path.name for path in api.access.marker.parent.iterdir()] == [
        api.access.marker.name
    ]


def test_two_ankis_that_save_at_once_leave_a_token_that_works(vault, monkeypatch):
    other, move = api.UpdateToken(api.access.marker), Path.replace

    def interrupted(path, target):
        monkeypatch.setattr(Path, "replace", move)
        other.replace("other-token")
        return move(path, target)

    monkeypatch.setattr(Path, "replace", interrupted)
    api.access.replace(TOKEN)
    assert api.access.status() == {"state": "saved"}
    assert vault[api.access.marker.read_text()] == TOKEN
    assert [path.name for path in api.access.marker.parent.iterdir()] == [
        api.access.marker.name
    ]


def test_the_reason_is_shown_and_logged_without_the_token(monkeypatch):
    logged = Mock()
    monkeypatch.setattr(api.services, "logger", logged)
    refused = store.StoreError("Keychain error -25293")
    monkeypatch.setattr(api, "credential", Mock(side_effect=refused))
    assert api.change_token(TOKEN) == ""
    # GitHub's answers update the quota, and must not wipe the reason.
    api.access.observe(TOKEN, response().headers)
    status = api.access.status()
    assert (status["state"], status["reason"]) == ("session", "Keychain error -25293")
    monkeypatch.setattr(api, "credential", Mock(side_effect=RuntimeError(TOKEN)))
    assert api.change_token(TOKEN) == ""
    assert "reason" not in api.access.status()
    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        Mock(side_effect=urllib.error.URLError(ssl.SSLCertVerificationError(TOKEN))),
    )
    assert api.change_token(TOKEN) == "connection"
    assert [call.args for call in logged.log.call_args_list] == [
        ("error", "Could not save the GitHub token: Keychain error -25293"),
        ("error", "Could not save the GitHub token: RuntimeError"),
        ("error", "Could not verify the GitHub token: SSLCertVerificationError"),
    ]


class _Keychain:
    """Security.framework as measured on macOS 27.2: an entry belongs to the
    program that made it, and a locked keychain can only be searched and pruned."""

    def __init__(self):
        self.entries = {}
        self.program = "this Anki"
        self.locked = False
        self.stuck = False  # Claims to be open, and refuses until it is reopened.
        self.answers = []  # What macOS returns when it asks for the password.
        self.freed = 0

    def SecKeychainGetStatus(self, where, state):
        assert where is None
        state._obj.value = 2 if self.locked else 3  # Readable, and unlocked
        return 0

    def SecKeychainLock(self, where):
        assert where is None
        self.locked, self.stuck = True, False
        return 0

    def SecKeychainUnlock(self, where, size, password, use_password):
        # The password is for macOS to ask, never for Ankimon to pass on.
        assert (where, size, password, use_password) == (None, 0, None, False)
        status = self.answers.pop(0) if self.locked else 0
        self.locked = bool(status)
        return status

    def SecKeychainAddGenericPassword(self, _where, _sn, _service, _n, account, *rest):
        size, raw, _item = rest
        assert not self.locked, "macOS would ask for the password by itself"
        if self.stuck:
            return -25293
        if account in self.entries:
            return -25299
        self.entries[account] = (self.program, raw[:size])
        return 0

    def SecKeychainFindGenericPassword(self, _where, _sn, _service, _n, account, *out):
        size, data, item = out
        if account not in self.entries:
            return -25300
        program, raw = self.entries[account]
        if data is not None:
            if self.locked or program != self.program:
                return -25293
            self.buffer = ctypes.create_string_buffer(raw)
            size._obj.value = len(raw)
            data._obj.value = ctypes.addressof(self.buffer)
        self.found = account
        item._obj.value = 1
        return 0

    def SecKeychainItemDelete(self, _item):
        del self.entries[self.found]
        return 0

    def SecKeychainItemFreeContent(self, _attributes, _data):
        return 0

    def CFRelease(self, _item):
        self.freed += 1


@pytest.fixture
def keychain(monkeypatch):
    keychain = _Keychain()
    monkeypatch.setattr(store.sys, "platform", "darwin")
    monkeypatch.setattr(store.ctypes, "CDLL", lambda _path: keychain)
    monkeypatch.setattr(api, "credential", store.credential)
    return keychain


def test_keychain_save_replace_and_remove(keychain):
    for token in (TOKEN, "replacement"):
        assert api.change_token(token) == ""
        assert api.access.status() == {"state": "saved"}
        assert api.UpdateToken(api.access.marker).current() == token
        assert len(keychain.entries) == 1
    assert api.change_token("") == ""
    assert keychain.entries == {}
    assert store.credential("missing") == store.credential("missing", "") == ""
    assert keychain.freed == 6  # Two reads for each save, and two deletions.


def test_keychain_entry_moves_to_the_anki_that_saves(keychain):
    api.change_token("original")
    keychain.program = "another build of Anki"
    api.access = api.UpdateToken(api.access.marker)
    assert api.access.current() == ""
    assert api.access.status() == {
        "state": "unavailable",
        "reason": "Keychain error -25293",
    }
    assert api.change_token(TOKEN) == ""
    assert api.UpdateToken(api.access.marker).current() == TOKEN
    assert len(keychain.entries) == 1


def test_locked_keychain_then_unlocked(keychain):
    api.change_token("original")
    keychain.locked = True
    assert api.change_token(TOKEN) == ""
    assert api.access.current() == TOKEN
    assert api.access.status()["state"] == "session"
    keychain.locked = False
    assert api.UpdateToken(api.access.marker).current() == "original"
    assert api.change_token(TOKEN) == ""
    assert api.UpdateToken(api.access.marker).current() == TOKEN
    assert len(keychain.entries) == 1


@pytest.mark.parametrize(
    ("state", "reason"),
    [("locked", "Keychain locked"), ("stuck", "Keychain error -25293")],
)
def test_unlocking_saves_the_token_that_was_refused(keychain, state, reason):
    api.change_token("original")
    setattr(keychain, state, True)
    api.change_token(TOKEN)
    assert api.access.status() == {"state": "session", "reason": reason}
    api.access.observe(TOKEN, response().headers)
    keychain.answers = [0]
    api.unlock_and_save()
    assert keychain.answers == []  # The password was asked for, and only once.
    assert api.access.status() == {
        "state": "saved",
        "remaining": 4940,
        "limit": 5000,
        "reset": 1800000000,
    }
    assert api.UpdateToken(api.access.marker).current() == TOKEN
    assert len(keychain.entries) == 1


def test_updates_do_not_wait_while_macos_asks_for_the_password(keychain, monkeypatch):
    keychain.locked = True
    api.change_token(TOKEN)
    asking, answered = threading.Event(), threading.Event()

    def ask(*_args):
        asking.set()
        assert answered.wait(5)
        return -128

    monkeypatch.setattr(keychain, "SecKeychainUnlock", ask)
    with ThreadPoolExecutor(2) as workers:
        unlocking = workers.submit(api.unlock_and_save)
        try:
            assert asking.wait(2)
            assert workers.submit(api.access.current).result(timeout=2) == TOKEN
            headers = response().headers
            workers.submit(api.access.observe, TOKEN, headers).result(timeout=2)
            assert api.access.status()["remaining"] == 4940
        finally:
            answered.set()
        unlocking.result()


def test_the_keychain_is_only_locked_after_the_page_has_warned(keychain, monkeypatch):
    lock = Mock(side_effect=keychain.SecKeychainLock)
    monkeypatch.setattr(keychain, "SecKeychainLock", lock)
    keychain.locked = True
    api.change_token(TOKEN)
    # It opens and still refuses, which nobody has told the player about yet.
    keychain.stuck, keychain.answers = True, [0]
    api.unlock_and_save()
    assert api.access.status()["reason"] == store.KEYCHAIN_REFUSED
    lock.assert_not_called()
    # A wrong password has the same number, but is no reason to lock it.
    keychain.locked, keychain.answers = True, [-25293]
    api.unlock_and_save()
    assert keychain.answers == []
    assert api.access.status()["reason"] == "Keychain locked"
    keychain.answers = [0]
    api.unlock_and_save()
    assert api.access.status()["reason"] == store.KEYCHAIN_REFUSED
    lock.assert_not_called()
    keychain.answers = [0]
    api.unlock_and_save()
    lock.assert_called_once_with(None)
    assert api.access.status() == {"state": "saved"}


@pytest.mark.parametrize("opened_first", [True, False])
def test_a_token_that_was_replaced_while_macos_asked_is_not_brought_back(
    keychain, monkeypatch, opened_first
):
    keychain.locked = True
    api.change_token("original")

    def answer(*_args):
        keychain.locked = not opened_first
        api.change_token(TOKEN)
        keychain.locked = False
        return 0

    monkeypatch.setattr(keychain, "SecKeychainUnlock", answer)
    api.unlock_and_save()
    assert api.access.current() == TOKEN
    saved = [token for _program, token in keychain.entries.values()]
    assert saved == ([TOKEN.encode()] if opened_first else [])


def test_a_token_that_macos_does_not_delete_is_not_called_removed(
    keychain, monkeypatch
):
    api.change_token(TOKEN)
    monkeypatch.setattr(keychain, "SecKeychainItemDelete", lambda _item: -61)
    assert api.change_token("") == "storage"
    assert api.access.status() == {"state": "saved"}
    assert api.UpdateToken(api.access.marker).current() == TOKEN


def test_an_open_keychain_is_neither_locked_nor_asks(keychain, monkeypatch):
    keychain.locked = True
    api.change_token(TOKEN)
    keychain.locked = False  # Opened somewhere else in the meantime.
    monkeypatch.setattr(keychain, "SecKeychainLock", Mock())
    api.unlock_and_save()
    assert api.access.status() == {"state": "saved"}
    keychain.SecKeychainLock.assert_not_called()


def test_a_cancelled_password_is_asked_for_once_and_keeps_the_token(
    keychain, monkeypatch
):
    keychain.locked = True
    api.change_token(TOKEN)
    keychain.answers = [-128]
    api.unlock_and_save()
    status = {"state": "session", "reason": "Keychain error -128"}
    assert api.access.status() == status
    assert api.access.current() == TOKEN
    # Refusing the entry itself must not lock the keychain for every other app.
    keychain.locked = False
    monkeypatch.setattr(keychain, "SecKeychainLock", Mock())
    monkeypatch.setattr(keychain, "SecKeychainAddGenericPassword", lambda *_: -128)
    api.unlock_and_save()
    assert api.access.status() == status
    keychain.SecKeychainLock.assert_not_called()


@pytest.mark.parametrize("token", ["", TOKEN])
def test_unlocking_does_nothing_without_a_refused_token(token, monkeypatch):
    api.change_token(token)
    monkeypatch.setattr(api, "unlock_keychain", Mock())
    before = api.access.status()
    api.unlock_and_save()
    assert api.access.status() == before
    api.unlock_keychain.assert_not_called()


def test_public_status_does_not_block_on_password_prompt(monkeypatch):
    prompting = threading.Event()
    unlocked = threading.Event()

    def ask_for_access(_account, value=None):
        prompting.set()
        assert unlocked.wait(5)
        return None if value else TOKEN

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


def test_bridge_unlocks_while_the_lists_load_and_never_echoes_an_error(monkeypatch):
    monkeypatch.setattr(web, "QueryOp", _QueryOp)
    bridge = web.UpdateManagerBridge(window=None)
    bridge._send = Mock()
    bridge.loadData = Mock()
    bridge._active_operations.add("developer")
    for unlock in (Mock(), Mock(side_effect=ValueError(TOKEN))):
        monkeypatch.setattr(api.access, "unlock", unlock)
        bridge.unlockKeychain()
        unlock.assert_called_once_with()
        bridge._send.assert_called_with("onKeychainAnswer", {})
    assert TOKEN not in repr(bridge._send.call_args_list)
    bridge.loadData.assert_not_called()
    assert bridge._active_operations == {"developer"}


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
