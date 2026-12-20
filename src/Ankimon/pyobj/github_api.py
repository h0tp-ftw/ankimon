"""GitHub authentication shared by the add-on and sprite updaters."""

import re
import threading
import urllib.error
import urllib.request
import uuid

from ..resources import user_path
from .credential_store import credential


ANKIMON_API = "https://api.github.com/repos/h0tp-ftw/ankimon"
SPRITES_API = "https://api.github.com/repos/h0tp-ftw/ankimon-sprites"
_TOKEN = re.compile(r"[A-Za-z0-9_.-]{1,255}")


class UpdateToken:
    """Only an opaque credential ID lives in user_files, outside the save."""

    def __init__(self, marker):
        self.marker = marker
        self._lock = threading.Lock()
        self._token = None
        self._status = {"state": "anonymous"}

    def _set(self, token, state):
        self._token = token
        self._status = {"state": state}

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
        with self._lock:
            if self._token is not None:
                return self._token
            try:
                account = self._account()
                token = credential(account) if account else ""
                if account and not _TOKEN.fullmatch(token):
                    raise ValueError("Missing credential")
                self._set(token, "saved" if token else "anonymous")
            except Exception:
                self._set("", "unavailable")
            return self._token

    def replace(self, token):
        with self._lock:
            try:
                account = self._account()
            except ValueError:
                # A corrupt ID cannot identify a credential. Allow recovery.
                self.marker.unlink()
                account = None
            if account:
                # Never claim a replacement succeeded if the old credential
                # would come back on restart.
                credential(account, token)
                if not token:
                    self._set("", "anonymous")
                    self.marker.unlink(missing_ok=True)
                    return
            elif token:
                account = uuid.uuid4().hex
                try:
                    self.marker.parent.mkdir(parents=True, exist_ok=True)
                    with self.marker.open("x", encoding="ascii") as out:
                        out.write(account)
                except FileExistsError:
                    raise
                except OSError:
                    self._set(token, "session")
                    return
                try:
                    credential(account, token)
                except Exception:
                    self.marker.unlink(missing_ok=True)
                    self._set(token, "session")
                    return
            self._set(token, "saved" if token else "anonymous")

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
                self._status = {"state": self._status["state"], **quota}

    def status(self):
        # Workers publish a new public snapshot on each change. The Qt thread
        # must never wait on a lock held by a password manager prompt.
        return self._status.copy()


access = UpdateToken(user_path / "github_token.id")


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
            return "connection"
        except Exception:
            return "connection"
    try:
        access.replace(token)
    except Exception:
        return "storage"
    return ""


def open_update(request, timeout):
    # Archive URLs can come from release data. Only authenticate the initial
    # request to this repository, never a redirect (including codeload).
    if not request.full_url.startswith(ANKIMON_API + "/"):
        return urllib.request.urlopen(request, timeout=timeout)

    def send(token):
        try:
            response = urllib.request.urlopen(request, timeout=timeout)
        except urllib.error.HTTPError as error:
            access.observe(token, error.headers)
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


def get_sprite_metadata(endpoint, timeout):
    import requests

    url = f"{SPRITES_API}/{endpoint}"
    token = access.current()
    if token:
        response = requests.get(
            url,
            headers={"Authorization": f"Bearer {token}"},
            timeout=timeout,
            allow_redirects=False,
        )
        if response.status_code == 401:
            access.rejected(token)
        elif not response.is_redirect:
            access.observe(token, response.headers)
            return response
        response.close()
    response = requests.get(url, timeout=timeout)
    access.observe("", getattr(response, "headers", None))
    return response
