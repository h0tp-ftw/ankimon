# src/Ankimon/social/client.py
from __future__ import annotations

import hashlib
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Literal

# MHMM so maybe someone comes up with a better solution than a bool.
# We *do not* want to run local tests against my server
# Also no manual tests.
PROD_BASE_URL = "https://ankimon-backend.nozomi-home.art"
PROD_CLIENT_HEADER = "612acd5ad5eaa3c8c2a6dc49dae7de5b"

DEV_BASE_URL = "http://127.0.0.1:8080"
DEV_CLIENT_HEADER = "dev-local"

def resolve_social_config(
    env: Literal["prod", "dev"] | None = None,
) -> tuple[str, str]:
    """Resolve (base_url, client_header). Fails safe to dev unless prod is selected."""
    selected = (os.environ.get("ANKIMON_SOCIAL_ENV") or env or "dev").strip().lower()
    is_prod = selected == "prod"

    env_url = os.environ.get("ANKIMON_SOCIAL_URL", "").strip()
    base_url = (env_url or (PROD_BASE_URL if is_prod else DEV_BASE_URL)).rstrip("/")

    env_header = os.environ.get("ANKIMON_CLIENT_HEADER", "").strip()
    if env_header:
        client_header = env_header
    elif base_url == PROD_BASE_URL:
        client_header = PROD_CLIENT_HEADER
    else:
        # Avoid sending the production header to a local or custom URL by default
        client_header = DEV_CLIENT_HEADER

    return base_url, client_header


class SocialApiError(Exception):
    def __init__(self, status: int, message: str, *, used_token: str | None = None,) -> None:
        super().__init__(f"HTTP {status}: {message}")
        self.status = status
        self.message = message
        self.used_token = used_token


def solve_pow(challenge: str, difficulty_bits: int) -> str:
    if difficulty_bits == 0:
        return "0"
    full_bytes, rem_bits = divmod(difficulty_bits, 8)
    mask = (0xFF << (8 - rem_bits)) & 0xFF
    prefix = f"{challenge}:".encode()
    n = 0
    while True:
        nonce = str(n)
        digest = hashlib.sha256(prefix + nonce.encode()).digest()
        if all(b == 0 for b in digest[:full_bytes]) and (
            rem_bits == 0 or (digest[full_bytes] & mask) == 0
        ):
            return nonce
        n += 1


class SocialClient:
    def __init__(
        self,
        base_url: str,
        client_header: str,
        bearer_token: str | None = None,
        timeout: float = 10.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.client_header = client_header
        self.bearer_token = bearer_token
        self.timeout = timeout

    def _request(
        self,
        method: str,
        path: str,
        body: dict[str, Any] | None = None,
        *,
        auth: bool = True,
        if_none_match: str | None = None,
    ) -> tuple[int, dict[str, str], Any]:
        headers = {
            "User-Agent": "Ankimon-Addon/1.0",
            "X-Ankimon-Client": self.client_header,
            "Content-Type": "application/json",
        }
        used_token: str | None = None
        if auth:
            used_token = self.bearer_token
            if not used_token:
                raise SocialApiError(401, "Not registered yet", used_token=None)
            headers["Authorization"] = f"Bearer {used_token}"
        if if_none_match:
            headers["If-None-Match"] = if_none_match

        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(
            f"{self.base_url}{path}", data=data, headers=headers, method=method
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read()
                parsed = json.loads(raw.decode("utf-8")) if raw else None
                return resp.status, dict(resp.headers), parsed
        except urllib.error.HTTPError as e:
            if e.code == 304:
                return 304, dict(e.headers), None
            raw = e.read()
            msg = ""
            if raw:
                try:
                    msg = str(json.loads(raw.decode("utf-8")).get("error", ""))
                except Exception:
                    msg = raw.decode("utf-8", errors="replace").strip()
            if not msg:
                if e.code == 404:
                    msg = "Server rejected request (check client header or invite code)"
                elif e.code == 429:
                    msg = "Too many requests — please wait a moment and try again"
                elif e.code == 409:
                    msg = "Action already completed or limit reached"
                else:
                    msg = f"HTTP {e.code}"
            raise SocialApiError(e.code, msg, used_token=used_token) from e
        except urllib.error.URLError as e:
            raise SocialApiError(0, f"Cannot reach {self.base_url}") from e
        except TimeoutError as e:
            raise SocialApiError(0, f"Timed out contacting {self.base_url}") from e

    # --- Auth ---
    def register(self, display_name: str) -> dict[str, Any]:
        _, _, ch = self._request("GET", "/v1/auth/challenge", auth=False)
        nonce = solve_pow(ch["challenge"], ch["difficulty_bits"])
        _, _, data = self._request(
            "POST",
            "/v1/auth/register",
            {
                "display_name": display_name,
                "pow_challenge": ch["challenge"],
                "pow_nonce": nonce,
            },
            auth=False,
        )
        self.bearer_token = data["bearer_token"]
        return data

    # --- State & Profile ---
    def get_social_state(
        self, etag: str | None = None
    ) -> tuple[str | None, dict[str, Any] | None]:
        status, headers, data = self._request(
            "GET", "/v1/social/state", if_none_match=etag
        )
        if status == 304:
            return etag, None
        return headers.get("ETag") or headers.get("etag"), data

    def update_profile(
        self,
        display_name: str | None = None,
        trainer_sprite: str | None = None,
        buddy_pokemon: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        payload = {
            k: v
            for k, v in {
                "display_name": display_name,
                "trainer_sprite": trainer_sprite,
                "buddy_pokemon": buddy_pokemon,
            }.items()
            if v is not None
        }
        _, _, data = self._request("PATCH", "/v1/profile", payload)
        return data

    # --- Friends ---
    def create_invite(self) -> dict[str, Any]:
        _, _, data = self._request("POST", "/v1/friends/invite")
        return data

    def redeem_invite(self, invite_code: str) -> None:
        self._request("POST", "/v1/friends/redeem", {"invite_code": invite_code})

    def remove_friend(self, friend_id: str) -> None:
        encoded = urllib.parse.quote(friend_id, safe="")
        self._request("DELETE", f"/v1/friends/{encoded}")

    # --- Gifts & Rewards ---
    def send_gift(self, recipient_id: str) -> dict[str, Any]:
        _, _, data = self._request(
            "POST", "/v1/gifts/send", {"recipient_id": recipient_id}
        )
        return data

    def claim_gifts(self) -> dict[str, Any]:
        _, _, data = self._request("POST", "/v1/gifts/claim")
        return data

    def claim_hyper_rewards(self) -> dict[str, Any]:
        _, _, data = self._request("POST", "/v1/hyper/claim")
        return data

    def claim_lucky_rewards(self) -> dict[str, Any]:
        _, _, data = self._request("POST", "/v1/lucky/claim")
        return data
