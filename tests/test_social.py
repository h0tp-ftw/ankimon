"""Tests for Ankimon's social client, storage, sprite loader, and sidebar guards.
This file uses *stubs*, so we do not connect to my databse."""

from __future__ import annotations

import hashlib
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from Ankimon.social.client import (
    PROD_BASE_URL,
    PROD_CLIENT_HEADER,
    SocialApiError,
    SocialClient,
    solve_pow,
)
from Ankimon.social.sprites import build_sprite_map
from Ankimon.social.storage import SocialStorage

TEST_HEADER = "test-suite-header"


# ---------------------------------------------------------------------------
# Guardrail: fail immediately if any test tries to use prod URL/header
# ---------------------------------------------------------------------------
@pytest.fixture(autouse=True)
def block_prod_social(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANKIMON_SOCIAL_URL", "http://127.0.0.1:1")
    monkeypatch.setenv("ANKIMON_CLIENT_HEADER", TEST_HEADER)


# ---------------------------------------------------------------------------
# In-process stub HTTP server (exercises real urllib.request + headers)
# ---------------------------------------------------------------------------
class _StubBackend:
    def __init__(self) -> None:
        self.requests: list[dict[str, Any]] = []
        self.responses: dict[tuple[str, str], Any] = {}
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), self._make_handler())
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    @property
    def base_url(self) -> str:
        host, port = self._server.server_address
        return f"http://{host}:{port}"

    def route(self, method: str, path: str, handler: Any) -> None:
        self.responses[(method.upper(), path)] = handler

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(timeout=2)

    def _make_handler(self):
        parent = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:
                pass  # Silence stdout during pytest

            def _handle(self) -> None:
                length = int(self.headers.get("Content-Length", "0") or 0)
                raw_body = self.rfile.read(length) if length else b""
                body = json.loads(raw_body.decode("utf-8")) if raw_body else None

                # Hard assert: tests must NEVER send the production header
                assert self.headers.get("X-Ankimon-Client") != PROD_CLIENT_HEADER

                req_record = {
                    "method": self.command,
                    "path": self.path,
                    "headers": dict(self.headers),
                    "body": body,
                }
                parent.requests.append(req_record)

                responder = parent.responses.get((self.command, self.path))
                if responder is None:
                    self.send_response(404)
                    self.end_headers()
                    return

                result = responder(req_record) if callable(responder) else responder
                status, extra_headers, payload = result
                self.send_response(status)
                for k, v in extra_headers.items():
                    self.send_header(k, v)
                if payload is not None:
                    encoded = json.dumps(payload).encode("utf-8")
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(encoded)))
                    self.end_headers()
                    self.wfile.write(encoded)
                else:
                    self.end_headers()

            do_GET = _handle
            do_POST = _handle
            do_PATCH = _handle
            do_DELETE = _handle

        return Handler


@pytest.fixture
def stub_backend():
    server = _StubBackend()
    try:
        yield server
    finally:
        server.close()


# ---------------------------------------------------------------------------
# 1. PoW Solver
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("bits", [0, 4, 8, 12])
def test_solve_pow_meets_leading_zero_bits(bits: int) -> None:
    challenge = "ankimon-test-challenge"
    nonce = solve_pow(challenge, bits)
    digest = hashlib.sha256(f"{challenge}:{nonce}".encode()).digest()
    value = int.from_bytes(digest, "big")
    if bits > 0:
        assert value >> (256 - bits) == 0


# ---------------------------------------------------------------------------
# 2. SocialClient HTTP contract, ETag, encoding, and error tracking
# ---------------------------------------------------------------------------
def test_client_register_solves_pow_and_sets_bearer(stub_backend: _StubBackend) -> None:
    stub_backend.route(
        "GET",
        "/v1/auth/challenge",
        (200, {}, {"challenge": "ch123", "difficulty_bits": 8}),
    )

    def handle_register(req: dict[str, Any]):
        assert req["headers"]["X-Ankimon-Client"] == TEST_HEADER
        assert "Authorization" not in req["headers"]
        body = req["body"]
        assert body["display_name"] == "liwoe"
        digest = hashlib.sha256(f"ch123:{body['pow_nonce']}".encode()).digest()
        assert digest[0] == 0
        return (
            200,
            {},
            {
                "user_id": "u-1",
                "display_name": "liwoe",
                "tag_code": "0420",
                "bearer_token": "tok-abc",
            },
        )

    stub_backend.route("POST", "/v1/auth/register", handle_register)

    client = SocialClient(base_url=stub_backend.base_url, client_header=TEST_HEADER)
    data = client.register("liwoe")
    assert data["bearer_token"] == "tok-abc"
    assert client.bearer_token == "tok-abc"


def test_client_get_state_handles_etag_and_304(stub_backend: _StubBackend) -> None:
    def handle_state(req: dict[str, Any]):
        if req["headers"].get("If-None-Match") == '"v1"':
            return (304, {"ETag": '"v1"'}, None)
        return (200, {"ETag": '"v1"'}, {"friends": [], "state_version": 1})

    stub_backend.route("GET", "/v1/social/state", handle_state)
    client = SocialClient(
        base_url=stub_backend.base_url,
        client_header=TEST_HEADER,
        bearer_token="tok-1",
    )

    etag, state = client.get_social_state()
    assert etag == '"v1"'
    assert state == {"friends": [], "state_version": 1}

    etag2, state2 = client.get_social_state(etag=etag)
    assert etag2 == '"v1"'
    assert state2 is None


def test_client_remove_friend_url_encodes_id(stub_backend: _StubBackend) -> None:
    stub_backend.route("DELETE", "/v1/friends/..%2Fadmin%231", (204, {}, None))
    client = SocialClient(
        base_url=stub_backend.base_url,
        client_header=TEST_HEADER,
        bearer_token="tok-1",
    )
    client.remove_friend("../admin#1")
    assert stub_backend.requests[-1]["path"] == "/v1/friends/..%2Fadmin%231"


def test_client_401_attaches_used_token(stub_backend: _StubBackend) -> None:
    stub_backend.route("GET", "/v1/social/state", (401, {}, {"error": "expired"}))
    client = SocialClient(
        base_url=stub_backend.base_url,
        client_header=TEST_HEADER,
        bearer_token="tok-old",
    )
    with pytest.raises(SocialApiError) as exc_info:
        client.get_social_state()
    assert exc_info.value.status == 401
    assert exc_info.value.used_token == "tok-old"
    assert exc_info.value.message == "expired"


def test_client_rejects_authed_call_without_token(stub_backend: _StubBackend) -> None:
    client = SocialClient(base_url=stub_backend.base_url, client_header=TEST_HEADER)
    with pytest.raises(SocialApiError) as exc_info:
        client.send_gift("u-2")
    assert exc_info.value.status == 401
    assert stub_backend.requests == []


# ---------------------------------------------------------------------------
# 3. SocialStorage isolation & corruption safety
# ---------------------------------------------------------------------------
def test_storage_isolates_profiles_by_base_url(tmp_path: Path) -> None:
    dev = SocialStorage(tmp_path, "http://127.0.0.1:8080")
    prod = SocialStorage(tmp_path, PROD_BASE_URL)

    dev.save_registration(
        {"user_id": "d1", "display_name": "dev", "tag_code": "0001", "bearer_token": "dev-tok"}
    )
    prod.save_registration(
        {"user_id": "p1", "display_name": "prod", "tag_code": "9999", "bearer_token": "prod-tok"}
    )

    assert dev.bearer_token == "dev-tok"
    assert prod.bearer_token == "prod-tok"

    dev.clear_auth()
    assert dev.bearer_token is None
    assert prod.bearer_token == "prod-tok"


def test_storage_backs_up_corrupt_json_before_overwriting(tmp_path: Path) -> None:
    storage = SocialStorage(tmp_path, "http://127.0.0.1:8080")
    storage.path.write_text("{not valid json", encoding="utf-8")

    # Reading fails gracefully without crashing startup
    assert storage.bearer_token is None

    # Writing backs up the corrupt file instead of silently discarding it
    storage.save_state_cache('"v2"', {"friends": []})
    backups = list(tmp_path.glob("social_auth.json.corrupt-*"))
    assert len(backups) == 1
    assert backups[0].read_text(encoding="utf-8") == "{not valid json"
    assert storage.etag == '"v2"'


@pytest.mark.skipif(os.name == "nt", reason="chmod permissions differ on Windows")
def test_storage_refuses_write_if_existing_file_unreadable(tmp_path: Path) -> None:
    storage = SocialStorage(tmp_path, "http://127.0.0.1:8080")
    storage.save_registration(
        {"user_id": "u1", "display_name": "a", "tag_code": "1111", "bearer_token": "keep-me"}
    )
    storage.path.chmod(0o000)
    try:
        with pytest.raises(OSError):
            storage.save_state_cache('"v3"', {"friends": []})
    finally:
        storage.path.chmod(0o600)

    assert storage.bearer_token == "keep-me"


# ---------------------------------------------------------------------------
# 4. Sprite loader security & resolution
# ---------------------------------------------------------------------------
_TINY_PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


def test_sprites_rejects_traversal_and_oversized_files(tmp_path: Path) -> None:
    addon_dir = tmp_path / "addon"
    user_dir = tmp_path / "user"
    trainers = addon_dir / "addon_sprites" / "trainers"
    pkmn = addon_dir / "addon_sprites" / "pokemon" / "front_default"
    trainers.mkdir(parents=True)
    pkmn.mkdir(parents=True)

    (trainers / "acetrainer-gen3.png").write_bytes(_TINY_PNG)
    (trainers / "huge.png").write_bytes(b"\x00" * (300 * 1024))
    (pkmn / "4.png").write_bytes(_TINY_PNG)
    (tmp_path / "secret.png").write_bytes(_TINY_PNG)

    state = {
        "friends": [
            {
                "trainer_sprite": "../../secret",
                "buddy_pokemon": {"species_id": 4, "shiny": False},
            },
            {
                "trainer_sprite": "huge",
                "buddy_pokemon": {"species_id": 99999, "shiny": False},
            },
        ]
    }
    sprites = build_sprite_map(state, addon_dir, user_dir)

    assert "../../secret" not in sprites["trainers"]
    assert "acetrainer-gen3" in sprites["trainers"]
    assert sprites["trainers"]["huge"] == sprites["trainers"]["acetrainer-gen3"]
    assert "4:0" in sprites["pokemon"]
    assert "99999:0" not in sprites["pokemon"]


# ---------------------------------------------------------------------------
# 5. Stale 401 & unwired reward claim safety (no Qt required)
# ---------------------------------------------------------------------------
def test_stale_401_does_not_clear_replacement_token(tmp_path: Path) -> None:
    pytest.importorskip("aqt")
    from Ankimon.social.sidebar import SocialSidebarDock

    pushed: list[tuple[str, Any]] = []
    storage = SocialStorage(tmp_path, "http://127.0.0.1:8080")
    storage.save_registration(
        {"user_id": "u2", "display_name": "new", "tag_code": "2222", "bearer_token": "tok-new"}
    )
    client = SocialClient(
        base_url="http://127.0.0.1:8080",
        client_header=TEST_HEADER,
        bearer_token="tok-new",
    )

    # Construct bare instance without Qt widgets to unit-test _push_error directly
    dock = SocialSidebarDock.__new__(SocialSidebarDock)
    dock.storage = storage
    dock.client = client
    dock._etag = '"v5"'
    dock.push_to_js = lambda event, payload: pushed.append((event, payload))

    # Delayed 401 from old token must be ignored
    dock._push_error(SocialApiError(401, "expired", used_token="tok-old"))
    assert client.bearer_token == "tok-new"
    assert storage.bearer_token == "tok-new"
    assert pushed == []

    # 401 from the CURRENT token must clear auth and notify UI
    dock._push_error(SocialApiError(401, "revoked", used_token="tok-new"))
    assert client.bearer_token is None
    assert storage.bearer_token is None
    assert pushed[0][0] == "social:unregistered"
