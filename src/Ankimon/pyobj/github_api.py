"""GitHub access shared by the add-on and sprite updaters.

Someone without a token gets 60 API requests an hour, shared by everyone on the
same network, and GitHub charges for a "not modified" reply too (only a token
makes those free). So the way to save requests is not to send them:

* ``answers`` uses a recent answer again, across screens and Anki restarts.
* ``access`` stops asking once GitHub refuses, until the time GitHub gave.
"""

import gzip
import hashlib
import io
import json
import re
import threading
import time
import urllib.error
import urllib.request
import uuid
from email.utils import parsedate_to_datetime

from ..resources import user_path
from ..services import services
from .credential_store import (
    KEYCHAIN_REFUSED,
    StoreError,
    credential,
    unlock_keychain,
)


ANKIMON_API = "https://api.github.com/repos/h0tp-ftw/ankimon"
SPRITES_API = "https://api.github.com/repos/h0tp-ftw/ankimon-sprites"
_TOKEN = re.compile(r"[A-Za-z0-9_.-]{1,255}")

_DAY = 24 * 60 * 60
# How long an answer is used again, in seconds. A token has 5,000 requests an
# hour, so its owner gets news sooner.
_RECHECK = 15 * 60
_RECHECK_WITH_TOKEN = 60
# Nothing is kept for longer than this, not even what can never change.
_KEEP = 30 * _DAY
_SHA = "[0-9a-f]{40}"
# Named by full commit IDs only, so the answer can never change.
_FIXED = re.compile(
    rf"commits/{_SHA}|compare/{_SHA}\.\.\.{_SHA}|git/trees/{_SHA}(\?recursive=1)?"
    rf"|contents/[^?]+\?ref={_SHA}|commits\?sha={_SHA}&per_page=\d+"
)
# A published version: its notes are rarely edited and its tag does not move.
_PUBLISHED = re.compile(r"releases/tags/[^/?]+|commits/\d+\.[\w.-]+")
# GitHub never asks for more than an hour. A wrong clock must not either.
_LONGEST_PAUSE = 60 * 60
_PAUSED = "Not sent: waiting for the GitHub rate limit to reset"


def _max_age(url, status, token):
    """How old an answer may be, in seconds, before GitHub is asked again."""
    endpoint = url.partition("/repos/h0tp-ftw/")[2].partition("/")[2]
    if status == 200:
        if _FIXED.fullmatch(endpoint):
            return _KEEP
        if endpoint.startswith("contents/"):
            # Decides which engine is installed, so a moving name is not kept.
            return 0
        if _PUBLISHED.fullmatch(endpoint):
            return _DAY
    return _RECHECK_WITH_TOKEN if token else _RECHECK


class SavedAnswers:
    """GitHub answers that are used again instead of being asked for twice.

    Kept per credential, because a maintainer's token also sees unpublished
    drafts. Only anonymous answers are written to disk, where every profile
    shares them: the limit is per network, not per profile.
    """

    def __init__(self, folder):
        self.folder = folder
        # (token, url) -> the same compressed bytes a file holds. The sprite
        # list is several megabytes when unpacked.
        self._packed = {}
        self._due = set()
        self._tidied = False

    def _file(self, url):
        return self.folder / f"{hashlib.sha256(url.encode()).hexdigest()[:32]}.json.gz"

    def get(self, url, token, max_age=None):
        """(status, data) of a recent enough answer, or None."""
        if max_age is None and url in self._due:
            return None
        packed = self._packed.get((token, url))
        try:
            if packed is None:
                if token:
                    return None
                packed = self._file(url).read_bytes()
            saved = json.loads(gzip.decompress(packed))
            status = saved["status"]
            if max_age is None:
                max_age = _max_age(url, status, token)
            # An answer from the future means that the clock was changed.
            if saved["url"] != url or not 0 <= time.time() - saved["at"] < max_age:
                return None
            self._packed[(token, url)] = packed
            return status, saved["data"]
        except Exception:
            # Missing, damaged or from another version: ask GitHub.
            return None

    def put(self, url, token, status, data):
        if not _max_age(url, status, token):
            return
        if isinstance(data, dict):
            # The patches in a commit or comparison are large and never read.
            data = {key: value for key, value in data.items() if key != "files"}
        saved = {"url": url, "at": time.time(), "status": status, "data": data}
        try:
            packed = gzip.compress(json.dumps(saved, separators=(",", ":")).encode())
        except (TypeError, ValueError):
            return
        self._packed[(token, url)] = packed
        self._due.discard(url)
        if not token:
            self._write(self._file(url), packed)

    def _write(self, path, packed):
        # Several workers can save at once, so each needs its own temporary file.
        temporary = path.with_name(f"{path.name}.{uuid.uuid4().hex}.tmp")
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            self._tidy()
            temporary.write_bytes(packed)
            temporary.replace(path)
        except OSError:
            # A read-only or full disk only costs the next start a request.
            try:
                temporary.unlink()
            except OSError:
                pass

    def _tidy(self):
        if self._tidied:
            return
        self._tidied = True
        for path in tuple(self.folder.iterdir()):
            try:
                if time.time() - path.stat().st_mtime > _KEEP:
                    path.unlink()
            except OSError:
                pass

    def recheck(self, url):
        """Ask GitHub the next time, but keep the answer in case it refuses."""
        self._due.add(url)

    def forget(self, url):
        """Never use this answer again, whoever asks."""
        for key in [key for key in tuple(self._packed) if key[1] == url]:
            self._packed.pop(key, None)
        try:
            self._file(url).unlink()
        except OSError:
            pass


def _log(message):
    if services.logger is not None:
        services.logger.log("error", message)


def _why(action, error):
    """Log why the password store failed, and return what may be shown.

    Only a ``StoreError`` is known not to contain the token.
    """
    reason = str(error) if isinstance(error, StoreError) else ""
    _log(f"Could not {action} the GitHub token: {reason or type(error).__name__}")
    return reason


class UpdateToken:
    """Only an opaque credential ID lives in user_files, outside the save."""

    def __init__(self, marker):
        self.marker = marker
        self._lock = threading.Lock()
        self._token = None
        self._status = {"state": "anonymous"}
        self._paused_until = {}

    def _set(self, token, state, reason=""):
        # GitHub's count belongs to the token, however it is kept.
        quota = (
            ("remaining", "limit", "reset") if token and token == self._token else ()
        )
        kept = {key: self._status[key] for key in quota if key in self._status}
        self._token = token
        self._status = {"state": state, **kept}
        if reason:
            self._status["reason"] = reason

    def _account(self):
        try:
            with self.marker.open(encoding="ascii") as source:
                account = source.read(33)
        except FileNotFoundError:
            return None
        if not re.fullmatch("[0-9a-f]{32}", account):
            raise ValueError("Invalid credential ID")
        return account

    def current(self):
        # Called from network workers only. Never open a password store for
        # installations that haven't opted in, or prompt once per API call.
        # A known token needs no lock: macOS may be asking for a password.
        token = self._token
        if token is not None:
            return token
        with self._lock:
            if self._token is not None:
                return self._token
            try:
                account = self._account()
                token = credential(account) if account else ""
                if account and not _TOKEN.fullmatch(token):
                    raise StoreError("no usable entry")
                self._set(token, "saved" if token else "anonymous")
            except Exception as error:
                self._set("", "unavailable", _why("read", error))
            return self._token

    def replace(self, token):
        with self._lock:
            try:
                saved = self._account()
            except ValueError:
                # A corrupt ID cannot identify a credential. Allow recovery.
                self.marker.unlink()
                saved = None
            if not token:
                if saved:
                    # Never claim that a credential is gone if it would come
                    # back on restart.
                    credential(saved, "")
                self._set("", "anonymous")
                self.marker.unlink(missing_ok=True)
                return
            self._save(token, saved)

    def unlock(self):
        """Open the Mac's keychain, then save the token that it refused."""
        # Locking it affects every app. The page warns of that, but only when
        # the keychain has refused although it is open.
        warned = self._status.get("reason") == KEYCHAIN_REFUSED
        if self._unlock_and_save() and warned:
            self._unlock_and_save(lock_first=True)

    def _unlock_and_save(self, lock_first=False):
        """Returns whether the keychain opened and still refused the token."""
        token = self._token
        if self._status["state"] != "session":
            return False
        failure = None
        try:
            # Not under the lock: macOS waits for the password as long as it
            # takes, and update checks must not wait with it.
            unlock_keychain(lock_first)
        except Exception as error:
            failure = error
        with self._lock:
            if self._token != token or self._status["state"] != "session":
                return False  # Replaced or removed in the meantime.
            if failure:
                self._set(token, "session", _why("save", failure))
                return False
            self._save(token, self._account())
            return self._status.get("reason") == KEYCHAIN_REFUSED

    def _save(self, token, saved):
        try:
            self._store(token)
        except Exception as error:
            # What was saved before is untouched, and used on restart.
            self._set(token, "session", _why("save", error))
            return
        self._set(token, "saved")
        if saved:
            self._discard(saved)

    def _store(self, token):
        """Save under a new ID, so nothing about an older entry can get in the
        way, and name it in the marker only once it can be read back."""
        account = uuid.uuid4().hex
        credential(account, token)
        # Another Anki may be saving too, so the file needs a name of its own.
        temporary = self.marker.with_name(f"{self.marker.name}.{account}.tmp")
        try:
            if credential(account) != token:
                raise StoreError("it could not be read back")
            self.marker.parent.mkdir(parents=True, exist_ok=True)
            temporary.write_text(account, encoding="ascii")
            temporary.replace(self.marker)
        except Exception:
            self._discard(account)
            try:
                temporary.unlink()
            except OSError:
                pass
            raise

    def _discard(self, account):
        try:
            credential(account, "")
        except Exception as error:
            _why("remove an unused entry of", error)

    def rejected(self, token):
        with self._lock:
            if self._token == token:
                self._set("", "rejected")

    def observe(self, token, headers):
        try:
            quota = {
                key: int(headers[f"X-RateLimit-{key}"])
                for key in ("remaining", "limit", "reset")
            }
        except (TypeError, ValueError, KeyError):
            return
        with self._lock:
            if token == self._token:
                self._status = {**self._status, **quota}

    def answered(self, token, status, headers):
        """Pause when GitHub refuses, for as long as it asks. Any other answer
        ends the pause: it can outlast a change to another network.

        Only GitHub's own headers count. A refusal for another reason, such as
        a token without access, must not stop the other requests.
        """
        if status not in (403, 429):
            self._paused_until.pop(token, None)
            return
        try:
            if headers.get("Retry-After"):
                wait = int(headers["Retry-After"])
            elif headers.get("X-RateLimit-Remaining") == "0":
                wait = int(headers["X-RateLimit-Reset"]) - _sent_at(headers)
            else:
                return
        except (AttributeError, KeyError, TypeError, ValueError):
            return
        self._paused_until[token] = time.time() + min(max(wait, 0), _LONGEST_PAUSE)

    def paused(self, token):
        """Whether GitHub is still refusing this credential."""
        left = self._paused_until.get(token, 0) - time.time()
        return 0 < left <= _LONGEST_PAUSE

    def status(self):
        # Workers publish a new public snapshot on each change. The Qt thread
        # must never wait on a lock held by a password manager prompt.
        return self._status.copy()


def _sent_at(headers):
    """When GitHub sent this, by its own clock. The computer's can be wrong."""
    try:
        return parsedate_to_datetime(headers["Date"]).timestamp()
    except Exception:
        return time.time()


access = UpdateToken(user_path / "github_token.id")
answers = SavedAnswers(user_path / "github_cache")


def change_token(value):
    """Validate before replacing a working token. Empty explicitly disconnects."""
    token = value.strip()
    if value and not _TOKEN.fullmatch(token):
        return "format"
    if token:
        request = urllib.request.Request(ANKIMON_API)
        request.add_unredirected_header("Authorization", f"Bearer {token}")
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                if response.geturl() != ANKIMON_API or response.status != 200:
                    return "connection"
        except urllib.error.HTTPError as error:
            error.close()
            if error.code == 401:
                return "invalid"
            if error.code in (403, 429):
                return "denied"
            _log(f"Could not verify the GitHub token: HTTP {error.code}")
            return "connection"
        except Exception as error:
            # Its type is enough to tell a certificate problem from no network.
            cause = type(getattr(error, "reason", error)).__name__
            _log(f"Could not verify the GitHub token: {cause}")
            return "connection"
    try:
        access.replace(token)
    except Exception as error:
        _why("change", error)
        return "storage"
    return ""


def unlock_and_save():
    """Save the token that is in use. ``access.status()`` tells how it went."""
    try:
        access.unlock()
    except Exception as error:
        _why("save", error)


def sent_with(request):
    """The token that ``open_update`` last sent this request with, or ""."""
    return request.get_header("Authorization", "")[len("Bearer ") :]


def open_update(request, timeout):
    # Archive URLs can come from release data. Only authenticate the initial
    # request to this repository, never a redirect (including codeload).
    if not request.full_url.startswith(ANKIMON_API + "/"):
        return urllib.request.urlopen(request, timeout=timeout)

    def send(token):
        if access.paused(token):
            raise urllib.error.HTTPError(
                request.full_url, 429, _PAUSED, {}, io.BytesIO(_PAUSED.encode())
            )
        try:
            response = urllib.request.urlopen(request, timeout=timeout)
        except urllib.error.HTTPError as error:
            access.observe(token, error.headers)
            access.answered(token, error.code, error.headers)
            raise
        access.observe(token, response.headers)
        return response

    token = access.current()
    if token:
        request.add_unredirected_header("Authorization", f"Bearer {token}")
    try:
        return send(token)
    except urllib.error.HTTPError as error:
        if not token or error.code != 401:
            raise
        error.close()
        access.rejected(token)
        request.remove_header("Authorization")
        return send("")


def _local_response(url, status, content):
    """What ``requests`` would have returned, without asking GitHub."""
    import requests

    response = requests.Response()
    response.url = url
    response.status_code = status
    response.encoding = "utf-8"
    response._content = content.encode()
    return response


def get_sprite_metadata(endpoint, timeout, fresh=False):
    """``fresh`` is for when the player asks: it uses no saved answer, and tries
    once even if GitHub refused before, as the network may have changed."""
    import requests

    url = f"{SPRITES_API}/{endpoint}"

    def saved_or_refused(token):
        if fresh:
            return None
        saved = answers.get(url, token)
        if saved is not None:
            return _local_response(url, 200, json.dumps(saved[1]))
        if access.paused(token):
            return _local_response(url, 429, _PAUSED)
        return None

    def received(token, response):
        headers = getattr(response, "headers", None)
        status = getattr(response, "status_code", None)
        access.observe(token, headers)
        access.answered(token, status, headers)
        if status == 200:
            try:
                answers.put(url, token, status, response.json())
            except ValueError:
                pass
        return response

    token = access.current()
    if token:
        response = saved_or_refused(token)
        if response is not None:
            return response
        response = requests.get(
            url,
            headers={"Authorization": f"Bearer {token}"},
            timeout=timeout,
            allow_redirects=False,
        )
        if response.status_code == 401:
            access.rejected(token)
        elif not response.is_redirect:
            return received(token, response)
        response.close()
    response = saved_or_refused("")
    if response is not None:
        return response
    return received("", requests.get(url, timeout=timeout))
