"""Unit and contract tests for the Ankimon Friends client, data layer, and XSS guards."""

from __future__ import annotations

import hashlib
import json
import random
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import pytest

from Ankimon.ankimon_friends_web.friends_client import (
    FriendsApiError,
    SyncResult,
    normalize_base_url,
    solve_pow,
)
from Ankimon.ankimon_friends_web.friends_data import (
    KEY_API_URL,
    KEY_BEARER_TOKEN,
    KEY_CLIENT_HEADER,
    KEY_DISPLAY_NAME,
    KEY_TAG_CODE,
    KEY_USER_ID,
    META_ETAG,
    FriendsData,
)
from Ankimon.services import services


class _FakeSettings:
    def __init__(self, initial=None):
        self.data = {"trainer.name": "Morganite", "trainer.cash": 100}
        if initial:
            self.data.update(initial)

    def get(self, key, default=None):
        return self.data.get(key, default)

    def set(self, key, value):
        self.data[key] = value


class _FakeDB:
    def __init__(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.execute("CREATE TABLE metadata (key TEXT PRIMARY KEY, value TEXT)")
        self.items: dict[str, int] = {}

    def execute_query(self, query, params=(), fetch=None, commit=False):
        cur = self.conn.execute(query, params)
        if commit:
            self.conn.commit()
        if fetch == "one":
            return cur.fetchone()
        if fetch == "all":
            return cur.fetchall()
        return None

    def add_item(self, item_name: str, quantity: int = 1, **_kwargs):
        self.items[item_name] = self.items.get(item_name, 0) + quantity
        return True


class _FakeApiClient:
    def __init__(self):
        self.etag = '"v1-2026-12-29"'
        self.state = {
            "user_id": "11111111-2222-3333-4444-555555555555",
            "display_name": "Morganite",
            "tag_code": "1337",
            "state_version": 1,
            "gifts_sent_today": 0,
            "daily_gift_send_cap": 5,
            "friends": [
                {
                    "user_id": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
                    "display_name": "Alice",
                    "tag_code": "4812",
                    "streak_days": 8,
                    "is_hyper_friend": False,
                }
            ],
            "unclaimed_gifts": [
                {
                    "gift_id": "99999999-8888-7777-6666-555555555555",
                    "sender_id": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
                    "utc_day": "2026-12-29",
                    "created_at": "2026-12-29T10:00:00Z",
                    "streak_expires_at": "2026-12-30T10:00:00Z",
                }
            ],
            "unclaimed_hyper_rewards": 1,
        }
        self.sync_etags_seen: list[str | None] = []

    def register(self, display_name: str):
        return {
            "user_id": self.state["user_id"],
            "display_name": display_name,
            "tag_code": "1337",
            "bearer_token": "a" * 64,
        }

    def get_social_state(self, _token: str, *, if_none_match=None):
        self.sync_etags_seen.append(if_none_match)
        if if_none_match == self.etag:
            return SyncResult(not_modified=True, etag=self.etag, state=None)
        return SyncResult(not_modified=False, etag=self.etag, state=dict(self.state))

    def create_invite(self, _token: str):
        return {
            "invite_code": "K7M9P2X4Q8",
            "expires_at": "2099-12-30T15:16:00Z",
        }

    def redeem_invite(self, _token: str, _code: str):
        self.etag = '"v2-2026-12-29"'
        self.state["state_version"] = 2

    def send_gift(self, _token: str, _recipient_id: str):
        self.etag = '"v3-2026-12-29"'
        self.state["state_version"] = 3
        self.state["gifts_sent_today"] = 1
        return {
            "gifts_sent_today": 1,
            "daily_gift_send_cap": 5,
            "streak_days": 9,
            "hyper_unlocked": False,
        }

    def claim_gifts(self, _token: str):
        self.etag = '"v4-2026-12-29"'
        self.state["state_version"] = 4
        self.state["unclaimed_gifts"] = []
        return {
            "claimed": [
                {
                    "gift_id": "99999999-8888-7777-6666-555555555555",
                    "sender_id": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
                    "reward": {},
                    "new_streak": 9,
                    "streak_broken": False,
                    "hyper_unlocked": False,
                }
            ]
        }

    def claim_hyper_rewards(self, _token: str):
        self.etag = '"v5-2026-12-29"'
        self.state["state_version"] = 5
        self.state["unclaimed_hyper_rewards"] = 0
        return {"rewards": [{}]}

    def remove_friend(self, _token: str, friend_id: str):
        self.etag = '"v6-2026-12-29"'
        self.state["state_version"] = 6
        self.state["friends"] = [
            f for f in self.state["friends"] if f["user_id"] != friend_id
        ]


def test_solve_pow_produces_valid_leading_zero_bits():
    challenge = "deadbeef:1900000000:10:abcdef"
    nonce = solve_pow(challenge, 10)
    digest = hashlib.sha256(f"{challenge}:{nonce}".encode("utf-8")).digest()
    assert digest[0] == 0
    assert (digest[1] & 0xC0) == 0
    assert solve_pow(challenge, 0) == "0"


def test_normalize_base_url_rejects_non_http_schemes():
    assert normalize_base_url("http://127.0.0.1:8080/") == "http://127.0.0.1:8080"
    assert normalize_base_url("http://localhost:8080") == "http://localhost:8080"
    assert (
        normalize_base_url("https://ankimon-backend.nozomi-home.art")
        == "https://ankimon-backend.nozomi-home.art"
    )
    for bad in (
        "",
        "ftp://example.com",
        "file:///etc/passwd",
        "not-a-url",
        "http://example.com",
        "https://user:pass@ankimon-backend.nozomi-home.art",
    ):
        with pytest.raises(FriendsApiError):
            normalize_base_url(bad)


def test_friends_data_end_to_end_flow_and_rewards(monkeypatch):
    fake_settings = _FakeSettings()
    fake_db = _FakeDB()
    fake_tc = SimpleNamespace(cash=100)
    fake_api = _FakeApiClient()

    monkeypatch.setattr(services, "settings", fake_settings)
    monkeypatch.setattr(services, "db", fake_db)
    monkeypatch.setattr(services, "trainer_card", fake_tc)

    fd = FriendsData(
        client_factory=lambda _u, _h: fake_api,
        rng=random.Random(42),
    )

    # 1. Register
    snap = fd.register("Morganite", "http://127.0.0.1:8080", "dev-local")
    assert snap["ok"] is True
    assert snap["registered"] is True
    assert snap["account"]["full_tag"] == "Morganite#1337"
    assert fake_settings.get(KEY_BEARER_TOKEN) == "a" * 64
    assert fake_settings.get(KEY_API_URL) == "http://127.0.0.1:8080"
    assert fake_settings.get(KEY_CLIENT_HEADER) == "dev-local"

    # 2. Conditional ETag sync returns 304 without clobbering cache
    snap2 = fd.sync_state(force=False)
    assert fake_api.sync_etags_seen[-1] == '"v1-2026-12-29"'
    assert snap2["message"] == "Up to date."
    assert len(snap2["state"]["friends"]) == 1

    # 3. Create & redeem invite
    inv_snap = fd.create_invite()
    assert inv_snap["created_invite"]["invite_code"] == "K7M9P2X4Q8"
    assert inv_snap["active_invites"][0]["invite_code"] == "K7M9P2X4Q8"
    redeem_snap = fd.redeem_invite("K7M9P2X4Q8")
    assert redeem_snap["ok"] is True

    # 4. Send gift records recipient in sent_today_ids
    friend_id = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
    sent_snap = fd.send_gift(friend_id)
    assert sent_snap["ok"] is True
    assert friend_id in sent_snap["state"]["sent_today_ids"]
    assert sent_snap["state"]["gifts_sent_today"] == 1

    # 5. Claim daily gift grants an item or cash reward
    claim_snap = fd.claim_gifts()
    assert claim_snap["ok"] is True
    assert claim_snap["state"]["unclaimed_gifts"] == []
    assert len(claim_snap["reward_log"]) == 1
    assert fake_db.items or fake_settings.get("trainer.cash") > 100

    # 6. Claim Hyper-Friend reward grants Master Ball + 3x Rare Candy + 2500 cash
    cash_before = fake_settings.get("trainer.cash")
    hyper_snap = fd.claim_hyper_rewards()
    assert hyper_snap["ok"] is True
    assert fake_db.items.get("master-ball", 0) >= 1
    assert fake_db.items.get("rare-candy", 0) >= 3
    assert fake_settings.get("trainer.cash") == cash_before + 2500

    # 7. Remove friend & reset local account
    rm_snap = fd.remove_friend(friend_id)
    assert rm_snap["state"]["friends"] == []
    reset_snap = fd.reset_local_account()
    assert reset_snap["registered"] is False
    assert fake_settings.get(KEY_BEARER_TOKEN) == ""
    assert fake_settings.get(KEY_USER_ID) == ""
    assert fake_settings.get(KEY_DISPLAY_NAME) == ""
    assert fake_settings.get(KEY_TAG_CODE) == ""
    assert fd._meta_get(META_ETAG) is None


def test_friends_js_never_uses_html_injection_sinks():
    js_path = (
        Path(__file__).resolve().parents[1]
        / "src"
        / "Ankimon"
        / "ankimon_friends_web"
        / "friends.js"
    )
    source = js_path.read_text(encoding="utf-8")
    for sink in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write"):
        assert sink not in source


def test_friends_pr1_profile_sync_server_rewards_and_lucky_claim(monkeypatch):
    fake_settings = _FakeSettings(
        {"trainer.name": "Morgan", "trainer.sprite": "steven-gen3", "trainer.cash": 50}
    )
    fake_db = _FakeDB()
    fake_tc = SimpleNamespace(cash=50)
    fake_main = SimpleNamespace(id=448, name="Lucario", level=52, shiny=True)

    monkeypatch.setattr(services, "settings", fake_settings)
    monkeypatch.setattr(services, "db", fake_db)
    monkeypatch.setattr(services, "trainer_card", fake_tc)
    monkeypatch.setattr(services, "main_pokemon", fake_main)

    class _PR1FakeApi(_FakeApiClient):
        def __init__(self):
            super().__init__()
            self.profile_patches: list[dict] = []
            self.state["unclaimed_lucky_rewards"] = 1
            self.state["friends"] = [
                {
                    "user_id": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
                    "display_name": "Alice",
                    "tag_code": "1337",
                    "trainer_sprite": "rosa-masters3",
                    "buddy_pokemon": {
                        "species_id": 197,
                        "name": "Umbreon",
                        "shiny": True,
                        "level": 64,
                    },
                    "streak_days": 104,
                    "friendship_days": 104,
                    "friendship_tier": "hyper",
                    "flame_days": 19,
                    "flame_at_risk": False,
                    "is_hyper_friend": True,
                    "is_lucky_friend": True,
                    "gift_sent_today": False,
                }
            ]

        def update_profile(self, _token: str, **kwargs):
            self.profile_patches.append(kwargs)
            return {
                "user_id": self.state["user_id"],
                "display_name": kwargs.get("display_name", self.state["display_name"]),
                "tag_code": self.state["tag_code"],
                "trainer_sprite": kwargs.get("trainer_sprite"),
                "buddy_pokemon": kwargs.get("buddy_pokemon"),
            }

        def claim_gifts(self, _token: str):
            self.state["unclaimed_gifts"] = []
            return {
                "claimed": [
                    {
                        "gift_id": "g1",
                        "sender_id": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
                        "reward": {
                            "tier": "hyper",
                            "rarity": "common",
                            "item": None,
                            "quantity": 0,
                            "cash": 60,
                        },
                        "new_streak": 105,
                        "friendship_days": 105,
                        "friendship_tier": "hyper",
                        "flame_days": 20,
                        "streak_broken": False,
                        "hyper_unlocked": False,
                        "lucky_unlocked": False,
                    },
                    {
                        "gift_id": "g2",
                        "sender_id": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
                        "reward": {
                            "tier": "hyper",
                            "rarity": "jackpot",
                            "item": "rare-candy",
                            "quantity": 1,
                            "cash": 0,
                        },
                        "new_streak": 105,
                        "friendship_days": 105,
                        "friendship_tier": "hyper",
                        "flame_days": 20,
                        "streak_broken": False,
                        "hyper_unlocked": False,
                        "lucky_unlocked": False,
                    },
                ]
            }

        def claim_lucky_rewards(self, _token: str):
            self.state["unclaimed_lucky_rewards"] = 0
            return {
                "rewards": [
                    {
                        "reward_id": "lr1",
                        "partner_id": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
                        "reward": {
                            "rarity": "lucky",
                            "items": [{"item": "ultra-ball", "quantity": 2}],
                            "cash": 75,
                        },
                    }
                ]
            }

    api = _PR1FakeApi()
    fd = FriendsData(client_factory=lambda _u, _h: api)

    # Registration automatically syncs local trainer sprite & main Buddy Pokemon.
    snap = fd.register("Morgan", "http://127.0.0.1:8080", "dev-local")
    assert snap["ok"] is True
    assert len(api.profile_patches) == 1
    assert api.profile_patches[0]["trainer_sprite"] == "steven-gen3"
    assert api.profile_patches[0]["buddy_pokemon"]["species_id"] == 448
    assert api.profile_patches[0]["buddy_pokemon"]["shiny"] is True
    assert snap["account"]["buddy_pokemon"]["name"] == "Lucario"

    # Friend normalization preserves PR #1 fields.
    alice = snap["state"]["friends"][0]
    assert alice["friendship_tier"] == "hyper"
    assert alice["flame_days"] == 19
    assert alice["is_lucky_friend"] is True
    assert alice["buddy_pokemon"]["name"] == "Umbreon"

    # Claiming gifts honors server-side reward payloads and emits compact reward chips.
    claim_snap = fd.claim_gifts()
    assert claim_snap["ok"] is True
    assert fake_settings.get("trainer.cash") == 110
    assert fake_db.items.get("rare-candy") == 1
    chips = claim_snap["claimed_rewards"]
    assert any(c["kind"] == "cash" and c["short"] == "60" for c in chips)
    assert any(c["kind"] == "item" and c["item"] == "rare-candy" and c["short"] == "1×" for c in chips)

    # Claiming Lucky-Friend rewards grants items + cash and returns chips.
    lucky_snap = fd.claim_lucky_rewards()
    assert lucky_snap["ok"] is True
    assert fake_settings.get("trainer.cash") == 185
    assert fake_db.items.get("ultra-ball") == 2
    assert lucky_snap["state"]["unclaimed_lucky_rewards"] == 0


def test_friends_real_ankimon_db_metadata_and_official_default(tmp_path, monkeypatch):
    """Verify FriendsData works with real AnkimonDB (no execute_query) and defaults to official server."""
    from Ankimon.ankimon_friends_web.friends_client import PRODUCTION_API_URL
    from Ankimon.ankimon_friends_web.friends_data import FriendsData
    from Ankimon.pyobj.database_manager import AnkimonDB
    from Ankimon.services import services

    class _MemSettings:
        def __init__(self):
            self._d = {"trainer.name": "Morgan", "trainer.cash": 0}

        def get(self, k, default=None):
            return self._d.get(k, default)

        def set(self, k, v):
            self._d[k] = v

    class _ErrSpyLogger:
        def __init__(self):
            self.errors = []

        def log(self, level, msg):
            if level == "error":
                self.errors.append(msg)

    logger = _ErrSpyLogger()
    db = AnkimonDB(logger=logger, db_path=tmp_path / "ankimon.db")
    settings = _MemSettings()
    monkeypatch.delenv("ANKIMON_FRIENDS_API_URL", raising=False)
    monkeypatch.setattr(services, "db", db)
    monkeypatch.setattr(services, "settings", settings)
    monkeypatch.setattr(services, "logger", logger)

    try:
        fd = FriendsData()

        # Default server for players is the official backend.
        snap = fd.snapshot()
        assert snap["config"]["api_url"] == PRODUCTION_API_URL

        # Optional env override for local dev testing.
        monkeypatch.setenv("ANKIMON_FRIENDS_API_URL", "http://127.0.0.1:8080")
        assert fd.snapshot()["config"]["api_url"] == "http://127.0.0.1:8080"
        monkeypatch.delenv("ANKIMON_FRIENDS_API_URL", raising=False)

        # Creating an invite persists cleanly in real AnkimonDB.metadata and survives re-read.
        inv_snap = fd.apply_create_invite(
            {"invite_code": "ABCDE12345", "expires_at": "2099-01-01T00:00:00Z"}
        )
        assert inv_snap["created_invite"]["invite_code"] == "ABCDE12345"
        assert inv_snap["active_invites"][0]["invite_code"] == "ABCDE12345"
        assert fd.snapshot()["active_invites"][0]["invite_code"] == "ABCDE12345"
        assert logger.errors == []

        # Reset clears metadata cleanly without errors.
        cleared = fd.reset_local_account()
        assert cleared["active_invites"] == []
        assert logger.errors == []
    finally:
        db.close()


def test_friends_security_header_and_reward_clamping(monkeypatch):
    """Header control characters are rejected and server rewards are validated/clamped."""
    from Ankimon.ankimon_friends_web.friends_client import FriendsApiClient
    from Ankimon.ankimon_friends_web.friends_data import FriendsData
    from Ankimon.services import services

    with pytest.raises(FriendsApiError):
        FriendsApiClient("http://127.0.0.1:8080", "bad\r\nX-Injected: 1")

    fake_settings = _FakeSettings()
    fake_db = _FakeDB()
    monkeypatch.setattr(services, "settings", fake_settings)
    monkeypatch.setattr(services, "db", fake_db)
    monkeypatch.setattr(services, "trainer_card", SimpleNamespace(cash=0))

    fd = FriendsData()
    # Path-traversal item slug is ignored; excessive cash/quantity are clamped.
    _, entries = fd._grant_daily_gift_reward(
        10, {"item": "../../etc/passwd", "quantity": 999999, "cash": 999999}
    )
    assert fake_db.items == {}
    assert fake_settings.get("trainer.cash") == 5100
    assert entries == [{"kind": "cash", "amount": 5000, "rarity": "common"}]



