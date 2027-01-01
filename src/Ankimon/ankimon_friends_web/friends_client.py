"""Stdlib-only HTTP client for the Ankimon Friends backend (``ankimon-api``).

Matches the v1 contract in ``liwoe/ankimon-friends-backend``:
- Required headers: ``User-Agent: Ankimon-Addon/1.0`` and ``X-Ankimon-Client``
- Registration via HMAC-signed SHA-256 Proof-of-Work challenge
- ETag / ``If-None-Match`` conditional sync on ``GET /v1/social/state``
- Invite-only friendships, daily gifts, and 100-day Hyper-Friend rewards

This module is strictly ``aqt``/Qt-free so it stays headless-importable and easy
to test against either mocked transports or a local ``ankimon-api`` server.
"""

from __future__ import annotations

import hashlib
import json
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any, Optional

DEFAULT_LOCAL_API_URL = "http://127.0.0.1:8080"
PRODUCTION_API_URL = "https://ankimon-backend.nozomi-home.art"
DEFAULT_CLIENT_HEADER = "dev-local"
USER_AGENT = "Ankimon-Addon/1.0"
DEFAULT_TIMEOUT_SECONDS = 12
MAX_RESPONSE_BYTES = 1_048_576  # 1 MiB cap against runaway/malicious responses
_LOCAL_HTTP_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


class FriendsApiError(Exception):
    """Structured error raised when an HTTP call to ``ankimon-api`` fails."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = int(status)
        self.message = str(message)


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Refuse HTTP redirects so Authorization bearer tokens cannot leak cross-origin."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise FriendsApiError(
            code, "Friends server returned a redirect; refusing to forward credentials."
        )


_HTTP_OPENER = urllib.request.build_opener(_NoRedirectHandler())


def _clean_header_value(value: str) -> str:
    cleaned = (value or "").strip()
    if "\r" in cleaned or "\n" in cleaned:
        raise FriendsApiError(0, "Invalid control characters in HTTP header value.")
    return cleaned


@dataclass(frozen=True)
class SyncResult:
    """Result of ``GET /v1/social/state``."""

    not_modified: bool
    etag: Optional[str]
    state: Optional[dict[str, Any]]


def normalize_base_url(raw_url: str) -> str:
    """Validate and normalize the backend base URL (HTTPS required except localhost)."""
    cleaned = (raw_url or "").strip().rstrip("/")
    if not cleaned:
        raise FriendsApiError(0, "Server URL cannot be empty.")
    parsed = urllib.parse.urlsplit(cleaned)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise FriendsApiError(
            0, "Server URL must start with https:// (or http:// for localhost) and include a host."
        )
    if parsed.username or parsed.password:
        raise FriendsApiError(0, "Server URL must not contain embedded credentials.")
    host = (parsed.hostname or "").lower()
    if parsed.scheme == "http" and host not in _LOCAL_HTTP_HOSTS:
        raise FriendsApiError(
            0,
            "Plaintext http:// is only allowed for localhost; use https:// for remote servers.",
        )
    return cleaned


def solve_pow(challenge: str, difficulty_bits: int) -> str:
    """Find a decimal nonce whose SHA-256(``{challenge}:{nonce}``) starts with
    ``difficulty_bits`` leading zero bits.
    """
    bits = int(difficulty_bits)
    if bits <= 0:
        return "0"
    if bits > 32:
        raise FriendsApiError(0, f"Refusing unreasonable PoW difficulty ({bits} bits).")
    full_bytes, rem_bits = divmod(bits, 8)
    mask = (0xFF << (8 - rem_bits)) & 0xFF
    prefix = f"{challenge}:".encode("utf-8")

    nonce_int = 0
    while True:
        nonce = str(nonce_int)
        digest = hashlib.sha256(prefix + nonce.encode("utf-8")).digest()
        if all(b == 0 for b in digest[:full_bytes]) and (
            rem_bits == 0 or (digest[full_bytes] & mask) == 0
        ):
            return nonce
        nonce_int += 1


class FriendsApiClient:
    """Thin synchronous client for ``ankimon-api``.

    Callers on the Qt UI thread must invoke these methods from a worker thread
    so network latency and registration PoW never stall Anki.
    """

    def __init__(
        self,
        base_url: str = PRODUCTION_API_URL,
        client_header: str = DEFAULT_CLIENT_HEADER,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
    ):
        self.base_url = normalize_base_url(base_url)
        self.client_header = _clean_header_value(client_header)
        self.timeout = float(timeout)

    def _request(
        self,
        method: str,
        path: str,
        *,
        token: Optional[str] = None,
        payload: Optional[dict[str, Any]] = None,
        if_none_match: Optional[str] = None,
    ) -> tuple[int, dict[str, str], Any]:
        headers: dict[str, str] = {"User-Agent": USER_AGENT}
        if self.client_header:
            headers["X-Ankimon-Client"] = _clean_header_value(self.client_header)
        if token:
            headers["Authorization"] = f"Bearer {_clean_header_value(token)}"
        if if_none_match:
            headers["If-None-Match"] = _clean_header_value(if_none_match)

        body: Optional[bytes] = None
        if payload is not None:
            headers["Content-Type"] = "application/json"
            body = json.dumps(payload).encode("utf-8")

        url = f"{self.base_url}{path}"
        req = urllib.request.Request(url, data=body, headers=headers, method=method)
        try:
            with _HTTP_OPENER.open(req, timeout=self.timeout) as resp:
                raw = resp.read(MAX_RESPONSE_BYTES + 1)
                if len(raw) > MAX_RESPONSE_BYTES:
                    raise FriendsApiError(0, "Friends server response exceeded size limit.")
                parsed = json.loads(raw.decode("utf-8")) if raw else None
                resp_headers = {k.lower(): v for k, v in resp.headers.items()}
                return resp.status, resp_headers, parsed
        except FriendsApiError:
            raise
        except urllib.error.HTTPError as err:
            resp_headers = {k.lower(): v for k, v in err.headers.items()}
            if err.code == 304:
                return 304, resp_headers, None
            raw = err.read(65_536)
            detail = ""
            if raw:
                try:
                    parsed_err = json.loads(raw.decode("utf-8"))
                    if isinstance(parsed_err, dict) and parsed_err.get("error"):
                        detail = str(parsed_err["error"])
                except (ValueError, UnicodeDecodeError):
                    detail = raw.decode("utf-8", errors="replace").strip()
            raise FriendsApiError(err.code, _friendly_http_error(err.code, detail)) from err
        except urllib.error.URLError as err:
            reason = getattr(err, "reason", err)
            raise FriendsApiError(
                0,
                f"Could not reach the Friends server at {self.base_url} ({reason}).",
            ) from err
        except TimeoutError as err:
            raise FriendsApiError(
                0, f"Timed out contacting {self.base_url}."
            ) from err
        except (ValueError, OSError) as err:
            raise FriendsApiError(0, f"Unexpected network error: {err}") from err

    def get_challenge(self) -> dict[str, Any]:
        status, _, data = self._request("GET", "/v1/auth/challenge")
        if status != 200 or not isinstance(data, dict) or "challenge" not in data:
            raise FriendsApiError(status, "Invalid PoW challenge response from server.")
        return data

    def register(self, display_name: str) -> dict[str, Any]:
        cleaned = (display_name or "").strip()
        if len(cleaned) < 2 or len(cleaned) > 24:
            raise FriendsApiError(400, "Display name must be between 2 and 24 characters.")
        challenge_data = self.get_challenge()
        nonce = solve_pow(
            str(challenge_data["challenge"]),
            int(challenge_data.get("difficulty_bits", 0)),
        )
        status, _, data = self._request(
            "POST",
            "/v1/auth/register",
            payload={
                "display_name": cleaned,
                "pow_challenge": str(challenge_data["challenge"]),
                "pow_nonce": nonce,
            },
        )
        if status != 201 or not isinstance(data, dict) or "bearer_token" not in data:
            raise FriendsApiError(status, "Registration failed with an unexpected response.")
        return data

    def get_social_state(
        self, token: str, *, if_none_match: Optional[str] = None
    ) -> SyncResult:
        status, headers, data = self._request(
            "GET",
            "/v1/social/state",
            token=token,
            if_none_match=if_none_match,
        )
        etag = headers.get("etag")
        if status == 304:
            return SyncResult(not_modified=True, etag=etag or if_none_match, state=None)
        if status != 200 or not isinstance(data, dict):
            raise FriendsApiError(status, "Could not read social state from server.")
        return SyncResult(not_modified=False, etag=etag, state=data)

    def create_invite(self, token: str) -> dict[str, Any]:
        status, _, data = self._request("POST", "/v1/friends/invite", token=token)
        if status != 201 or not isinstance(data, dict) or "invite_code" not in data:
            raise FriendsApiError(status, "Could not create a friend invite.")
        return data

    def redeem_invite(self, token: str, invite_code: str) -> None:
        normalized = (invite_code or "").strip().upper()
        if not normalized:
            raise FriendsApiError(400, "Enter an invite code first.")
        status, _, _ = self._request(
            "POST",
            "/v1/friends/redeem",
            token=token,
            payload={"invite_code": normalized},
        )
        if status != 204:
            raise FriendsApiError(status, "Could not redeem that invite code.")

    def remove_friend(self, token: str, friend_id: str) -> None:
        cleaned = urllib.parse.quote((friend_id or "").strip(), safe="")
        if not cleaned:
            raise FriendsApiError(400, "Missing friend ID.")
        status, _, _ = self._request(
            "DELETE", f"/v1/friends/{cleaned}", token=token
        )
        if status != 204:
            raise FriendsApiError(status, "Could not remove friend.")

    def send_gift(self, token: str, recipient_id: str) -> dict[str, Any]:
        cleaned = (recipient_id or "").strip()
        if not cleaned:
            raise FriendsApiError(400, "Missing friend ID.")
        status, _, data = self._request(
            "POST",
            "/v1/gifts/send",
            token=token,
            payload={"recipient_id": cleaned},
        )
        if status != 201 or not isinstance(data, dict):
            raise FriendsApiError(status, "Could not send gift.")
        return data

    def claim_gifts(self, token: str) -> dict[str, Any]:
        status, _, data = self._request("POST", "/v1/gifts/claim", token=token)
        if status != 200 or not isinstance(data, dict):
            raise FriendsApiError(status, "Could not claim gifts.")
        return data

    def update_profile(
        self,
        token: str,
        *,
        display_name: Optional[str] = None,
        trainer_sprite: Optional[str] = None,
        buddy_pokemon: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {}
        if display_name is not None:
            payload["display_name"] = display_name.strip()
        if trainer_sprite is not None:
            payload["trainer_sprite"] = trainer_sprite.strip()
        if buddy_pokemon is not None:
            payload["buddy_pokemon"] = buddy_pokemon
        if not payload:
            raise FriendsApiError(400, "No profile fields to update.")
        status, _, data = self._request(
            "PATCH", "/v1/profile", token=token, payload=payload
        )
        if status != 200 or not isinstance(data, dict):
            raise FriendsApiError(status, "Could not update trainer profile.")
        return data

    def claim_hyper_rewards(self, token: str) -> dict[str, Any]:
        status, _, data = self._request("POST", "/v1/hyper/claim", token=token)
        if status != 200 or not isinstance(data, dict):
            raise FriendsApiError(status, "Could not claim Hyper-Friend rewards.")
        return data

    def claim_lucky_rewards(self, token: str) -> dict[str, Any]:
        status, _, data = self._request("POST", "/v1/lucky/claim", token=token)
        if status != 200 or not isinstance(data, dict):
            raise FriendsApiError(status, "Could not claim Lucky-Friend rewards.")
        return data


def _friendly_http_error(status: int, detail: str) -> str:
    if detail:
        return detail[0].upper() + detail[1:] if len(detail) > 1 else detail
    if status == 404:
        return (
            "Server returned 404. Check the Server URL and X-Ankimon-Client header "
            "(local Docker default is 'dev-local')."
        )
    if status == 401:
        return "Your Friends token was rejected. Reset your local profile in Connection to re-register."
    if status == 429:
        return "Too many requests right now. Wait a moment and try again."
    return f"Server returned HTTP {status}."
