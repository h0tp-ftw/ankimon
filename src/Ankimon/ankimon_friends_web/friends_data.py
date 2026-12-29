"""Data, caching, and reward logic for the Friends web screen (aqt-free).

All network calls are triggered strictly on user demand (opening the Friends
screen or clicking an action inside it) — never on Anki startup.
"""

from __future__ import annotations

import json
import random
import re
from datetime import datetime, timezone
from typing import Any, Callable, Optional

from ..events import events
from ..services import services
from .friends_client import (
    DEFAULT_CLIENT_HEADER,
    DEFAULT_LOCAL_API_URL,
    PRODUCTION_API_URL,
    FriendsApiClient,
    FriendsApiError,
    normalize_base_url,
)

# Settings keys persisted in Ankimon's Settings table.
# ``friends.bearer_token`` and identity fields are stripped on portable save
# export/import in save_transfer.py and save_import.py.
KEY_API_URL = "friends.api_url"
KEY_CLIENT_HEADER = "friends.client_header"
KEY_BEARER_TOKEN = "friends.bearer_token"
KEY_USER_ID = "friends.user_id"
KEY_DISPLAY_NAME = "friends.display_name"
KEY_TAG_CODE = "friends.tag_code"

SENSITIVE_CONFIG_KEYS = (
    KEY_BEARER_TOKEN,
    KEY_USER_ID,
    KEY_DISPLAY_NAME,
    KEY_TAG_CODE,
)

# Metadata keys stored in Ankimon's SQLite ``metadata`` table (JSON blobs).
META_CACHED_STATE = "friends_cached_state"
META_ETAG = "friends_etag"
META_ACTIVE_INVITES = "friends_active_invites"
META_SENT_TODAY = "friends_sent_today"
META_REWARD_LOG = "friends_reward_log"

SENSITIVE_METADATA_KEYS = (
    META_CACHED_STATE,
    META_ETAG,
    META_ACTIVE_INVITES,
    META_SENT_TODAY,
    META_REWARD_LOG,
)

MAX_REWARD_LOG = 20
_DISPLAY_NAME_RE = re.compile(r"^[A-Za-z0-9_ -]{2,24}$")

# Client-side gift reward pools (used while backend returns reward == {}).
# Every item identifier is verified against ``data_files/items.csv``.
_DAILY_GIFT_POOLS = {
    "standard": (
        ("item", "poke-ball", 2, "2× Poké Ball"),
        ("item", "poke-ball", 3, "3× Poké Ball"),
        ("item", "great-ball", 1, "1× Great Ball"),
        ("item", "super-potion", 1, "1× Super Potion"),
        ("item", "oran-berry", 2, "2× Oran Berry"),
        ("cash", None, 150, "150¥"),
        ("cash", None, 250, "250¥"),
    ),
    "streak_7": (
        ("item", "great-ball", 2, "2× Great Ball"),
        ("item", "ultra-ball", 1, "1× Ultra Ball"),
        ("item", "hyper-potion", 1, "1× Hyper Potion"),
        ("item", "sitrus-berry", 2, "2× Sitrus Berry"),
        ("cash", None, 350, "350¥"),
        ("cash", None, 500, "500¥"),
    ),
    "streak_30": (
        ("item", "ultra-ball", 2, "2× Ultra Ball"),
        ("item", "rare-candy", 1, "1× Rare Candy"),
        ("item", "hyper-potion", 2, "2× Hyper Potion"),
        ("item", "sitrus-berry", 3, "3× Sitrus Berry"),
        ("cash", None, 750, "750¥"),
    ),
}

HYPER_FRIEND_BUNDLE = (
    ("item", "master-ball", 1, "1× Master Ball"),
    ("item", "rare-candy", 3, "3× Rare Candy"),
    ("cash", None, 2500, "2,500¥"),
)


def _utc_today_str() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_iso(ts: str) -> Optional[datetime]:
    if not ts:
        return None
    try:
        return datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    except ValueError:
        return None


def _sanitize_default_display_name(raw: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_ -]", "", (raw or "").strip())[:24].strip()
    return cleaned if len(cleaned) >= 2 else "Trainer"


class FriendsData:
    """Owns Friends persistence, API calls, ETag caching, and reward grants."""

    def __init__(
        self,
        *,
        client_factory: Optional[Callable[[str, str], FriendsApiClient]] = None,
        rng: Optional[random.Random] = None,
    ):
        self._client_factory = client_factory or (
            lambda url, header: FriendsApiClient(base_url=url, client_header=header)
        )
        self._rng = rng or random.Random()

    # ------------------------------------------------------------------
    # Settings & SQLite metadata helpers
    # ------------------------------------------------------------------
    def _setting(self, key: str, default: Any = "") -> Any:
        settings = services.settings
        if settings is None:
            return default
        val = settings.get(key, default)
        return default if val is None else val

    def _set_setting(self, key: str, value: Any) -> None:
        settings = services.settings
        if settings is not None:
            settings.set(key, value)

    def _meta_get(self, key: str, default: Any = None) -> Any:
        db = services.db
        if db is None:
            return default
        try:
            row = db.execute_query(
                "SELECT value FROM metadata WHERE key = ?", (key,), fetch="one"
            )
            if not row:
                return default
            raw = row[0]
            return json.loads(raw) if isinstance(raw, str) else default
        except Exception:
            return default

    def _meta_set(self, key: str, value: Any) -> None:
        db = services.db
        if db is None:
            return
        try:
            db.execute_query(
                "INSERT OR REPLACE INTO metadata (key, value) VALUES (?, ?)",
                (key, json.dumps(value)),
                commit=True,
            )
        except Exception as exc:
            if services.logger is not None:
                services.logger.log("error", f"Friends metadata save failed ({key}): {exc}")

    def _meta_delete(self, *keys: str) -> None:
        db = services.db
        if db is None or not keys:
            return
        try:
            placeholders = ",".join("?" for _ in keys)
            db.execute_query(
                f"DELETE FROM metadata WHERE key IN ({placeholders})",
                tuple(keys),
                commit=True,
            )
        except Exception:
            pass

    def _client(self) -> FriendsApiClient:
        url = str(self._setting(KEY_API_URL, DEFAULT_LOCAL_API_URL) or DEFAULT_LOCAL_API_URL)
        header = str(
            self._setting(KEY_CLIENT_HEADER, DEFAULT_CLIENT_HEADER) or ""
        )
        return self._client_factory(url, header)

    def _token(self) -> str:
        return str(self._setting(KEY_BEARER_TOKEN, "") or "").strip()

    def _active_invites(self) -> list[dict[str, str]]:
        raw = self._meta_get(META_ACTIVE_INVITES, [])
        if not isinstance(raw, list):
            return []
        now = datetime.now(timezone.utc)
        kept = []
        for entry in raw:
            if not isinstance(entry, dict):
                continue
            code = str(entry.get("invite_code") or "").strip()
            exp_str = str(entry.get("expires_at") or "").strip()
            exp_dt = _parse_iso(exp_str)
            if code and (exp_dt is None or exp_dt > now):
                kept.append({"invite_code": code, "expires_at": exp_str})
        if len(kept) != len(raw):
            self._meta_set(META_ACTIVE_INVITES, kept)
        return kept

    def _sent_today_ids(self) -> list[str]:
        raw = self._meta_get(META_SENT_TODAY, {})
        today = _utc_today_str()
        if not isinstance(raw, dict) or raw.get("day") != today:
            return []
        ids = raw.get("ids")
        return [str(x) for x in ids] if isinstance(ids, list) else []

    def _record_sent_today(self, recipient_id: str) -> None:
        today = _utc_today_str()
        ids = self._sent_today_ids()
        if recipient_id not in ids:
            ids.append(recipient_id)
        self._meta_set(META_SENT_TODAY, {"day": today, "ids": ids})

    def _reward_log(self) -> list[dict[str, Any]]:
        raw = self._meta_get(META_REWARD_LOG, [])
        return raw if isinstance(raw, list) else []

    def _append_reward_log(self, entry: dict[str, Any]) -> None:
        log = self._reward_log()
        log.insert(0, entry)
        self._meta_set(META_REWARD_LOG, log[:MAX_REWARD_LOG])

    # ------------------------------------------------------------------
    # View snapshot (never hits the network)
    # ------------------------------------------------------------------
    def snapshot(self, *, message: str = "", error: str = "") -> dict[str, Any]:
        """Build the full local view payload for ``friends.js`` without I/O."""
        token = self._token()
        cached = self._meta_get(META_CACHED_STATE, None)
        if not isinstance(cached, dict):
            cached = None

        api_url = str(
            self._setting(KEY_API_URL, DEFAULT_LOCAL_API_URL) or DEFAULT_LOCAL_API_URL
        )
        client_header = str(
            self._setting(KEY_CLIENT_HEADER, DEFAULT_CLIENT_HEADER) or ""
        )
        trainer_name = _sanitize_default_display_name(
            str(self._setting("trainer.name", "Trainer") or "Trainer")
        )

        display_name = str(
            (cached or {}).get("display_name")
            or self._setting(KEY_DISPLAY_NAME, "")
            or ""
        )
        tag_code = str(
            (cached or {}).get("tag_code")
            or self._setting(KEY_TAG_CODE, "")
            or ""
        )
        user_id = str(
            (cached or {}).get("user_id")
            or self._setting(KEY_USER_ID, "")
            or ""
        )

        friends = list((cached or {}).get("friends") or [])
        unclaimed_gifts = list((cached or {}).get("unclaimed_gifts") or [])
        friend_lookup = {
            str(f.get("user_id", "")): f"{f.get('display_name', 'Friend')}#{f.get('tag_code', '0000')}"
            for f in friends
            if isinstance(f, dict)
        }
        enriched_gifts = []
        for gift in unclaimed_gifts:
            if not isinstance(gift, dict):
                continue
            sid = str(gift.get("sender_id", ""))
            enriched_gifts.append(
                {
                    **gift,
                    "sender_label": friend_lookup.get(sid, sid[:8] or "Friend"),
                }
            )

        return {
            "ok": not bool(error),
            "message": message,
            "error": error,
            "registered": bool(token),
            "config": {
                "api_url": api_url,
                "client_header": client_header,
                "local_preset": DEFAULT_LOCAL_API_URL,
                "production_preset": PRODUCTION_API_URL,
                "default_display_name": trainer_name,
            },
            "account": {
                "user_id": user_id,
                "display_name": display_name,
                "tag_code": tag_code,
                "full_tag": f"{display_name}#{tag_code}" if display_name and tag_code else "",
            },
            "state": {
                "state_version": int((cached or {}).get("state_version", 0) or 0),
                "gifts_sent_today": int((cached or {}).get("gifts_sent_today", 0) or 0),
                "daily_gift_send_cap": int(
                    (cached or {}).get("daily_gift_send_cap", 5) or 5
                ),
                "friends": friends,
                "unclaimed_gifts": enriched_gifts,
                "unclaimed_hyper_rewards": int(
                    (cached or {}).get("unclaimed_hyper_rewards", 0) or 0
                ),
                "sent_today_ids": self._sent_today_ids(),
                "etag": self._meta_get(META_ETAG, "") or "",
                "synced": cached is not None,
            },
            "active_invites": self._active_invites(),
            "reward_log": self._reward_log(),
        }

    # ------------------------------------------------------------------
    # Configuration & local reset
    # ------------------------------------------------------------------
    def save_connection(self, api_url: str, client_header: str) -> dict[str, Any]:
        try:
            normalized = normalize_base_url(api_url)
        except FriendsApiError as exc:
            return self.snapshot(error=exc.message)

        prev_url = str(self._setting(KEY_API_URL, DEFAULT_LOCAL_API_URL) or "")
        cleaned_header = (client_header or "").strip()
        self._set_setting(KEY_API_URL, normalized)
        self._set_setting(KEY_CLIENT_HEADER, cleaned_header)

        # Switching servers invalidates the old ETag/cached state (and warns if
        # an account from another server is still stored).
        if normalized != prev_url:
            self._meta_delete(META_CACHED_STATE, META_ETAG, META_ACTIVE_INVITES, META_SENT_TODAY)
            note = (
                f"Switched server to {normalized}. If your account was registered "
                "on a different server, use Reset Local Account to register here."
                if self._token()
                else f"Server set to {normalized}."
            )
            return self.snapshot(message=note)
        return self.snapshot(message="Connection settings saved.")

    def reset_local_account(self) -> dict[str, Any]:
        for key in SENSITIVE_CONFIG_KEYS:
            self._set_setting(key, "")
        self._meta_delete(*SENSITIVE_METADATA_KEYS)
        return self.snapshot(message="Local Friends profile cleared. You can register a fresh profile now.")

    # ------------------------------------------------------------------
    # Thread-safe split: capture connection context on main thread, run
    # pure HTTP on worker thread, then apply DB/settings changes on main.
    # ------------------------------------------------------------------
    def request_context(
        self,
        *,
        api_url: Optional[str] = None,
        client_header: Optional[str] = None,
        force: bool = False,
    ) -> dict[str, Any]:
        url = (
            normalize_base_url(api_url)
            if api_url is not None
            else normalize_base_url(
                str(self._setting(KEY_API_URL, DEFAULT_LOCAL_API_URL) or DEFAULT_LOCAL_API_URL)
            )
        )
        header = (
            client_header.strip()
            if client_header is not None
            else str(self._setting(KEY_CLIENT_HEADER, DEFAULT_CLIENT_HEADER) or "").strip()
        )
        return {
            "api_url": url,
            "client_header": header,
            "token": self._token(),
            "etag": None if force else (self._meta_get(META_ETAG, "") or None),
        }

    def build_client(self, api_url: str, client_header: str) -> FriendsApiClient:
        return self._client_factory(api_url, client_header)

    def apply_register(
        self,
        res: dict[str, Any],
        *,
        api_url: Optional[str] = None,
        client_header: Optional[str] = None,
        initial_sync: Optional[Any] = None,
    ) -> dict[str, Any]:
        if api_url is not None:
            self._set_setting(KEY_API_URL, normalize_base_url(api_url))
        if client_header is not None:
            self._set_setting(KEY_CLIENT_HEADER, client_header.strip())

        self._set_setting(KEY_BEARER_TOKEN, str(res["bearer_token"]))
        self._set_setting(KEY_USER_ID, str(res.get("user_id", "")))
        self._set_setting(KEY_DISPLAY_NAME, str(res.get("display_name", "")))
        self._set_setting(KEY_TAG_CODE, str(res.get("tag_code", "")))
        self._meta_delete(*SENSITIVE_METADATA_KEYS)

        full_tag = f"{res.get('display_name', '')}#{res.get('tag_code', '')}"
        if initial_sync is not None:
            snap = self.apply_sync(initial_sync)
        else:
            snap = self.snapshot()
        snap["message"] = f"Registered as {full_tag}!"
        events.emit("friends_registered", user_id=res.get("user_id"), tag=full_tag)
        return snap

    def apply_sync(self, result: Any, *, message: Optional[str] = None) -> dict[str, Any]:
        if getattr(result, "etag", None):
            self._meta_set(META_ETAG, result.etag)
        if not getattr(result, "not_modified", False) and getattr(result, "state", None) is not None:
            state = result.state
            self._meta_set(META_CACHED_STATE, state)
            self._set_setting(KEY_DISPLAY_NAME, str(state.get("display_name", "")))
            self._set_setting(KEY_TAG_CODE, str(state.get("tag_code", "")))
            self._set_setting(KEY_USER_ID, str(state.get("user_id", "")))
            if int(state.get("gifts_sent_today", 0) or 0) == 0:
                self._meta_delete(META_SENT_TODAY)
        default_msg = "Up to date." if getattr(result, "not_modified", False) else "Friends synced."
        return self.snapshot(message=default_msg if message is None else message)

    def apply_create_invite(self, inv: dict[str, Any]) -> dict[str, Any]:
        code = str(inv.get("invite_code", "")).strip()
        expires_at = str(inv.get("expires_at", "")).strip()
        invites = self._active_invites()
        invites.insert(0, {"invite_code": code, "expires_at": expires_at})
        self._meta_set(META_ACTIVE_INVITES, invites[:5])
        snap = self.snapshot(message=f"Invite code {code} created (valid 24 hours).")
        snap["created_invite"] = {"invite_code": code, "expires_at": expires_at}
        return snap

    def apply_send_gift(
        self, recipient_id: str, res: dict[str, Any], sync_result: Optional[Any] = None
    ) -> dict[str, Any]:
        self._record_sent_today(recipient_id)
        snap = self.apply_sync(sync_result) if sync_result is not None else self.snapshot()
        streak = int(res.get("streak_days", 0) or 0)
        hyper = bool(res.get("hyper_unlocked"))
        sent = int(res.get("gifts_sent_today", 0) or 0)
        cap = int(res.get("daily_gift_send_cap", 5) or 5)
        if hyper:
            msg = f"Gift sent ({sent}/{cap})! Hyper-Friend unlocked at {streak} days!"
        elif streak > 0:
            msg = f"Gift sent ({sent}/{cap})! Streak: {streak}d."
        else:
            msg = f"Gift sent ({sent}/{cap})!"
        snap["message"] = msg
        events.emit("friends_gift_sent", recipient_id=recipient_id, streak_days=streak)
        return snap

    def apply_claim_gifts(
        self, res: dict[str, Any], sync_result: Optional[Any] = None
    ) -> dict[str, Any]:
        claimed = list(res.get("claimed") or [])
        if not claimed:
            return (
                self.apply_sync(sync_result, message="No gifts waiting to claim.")
                if sync_result is not None
                else self.snapshot(message="No gifts waiting to claim.")
            )

        granted_labels: list[str] = []
        hyper_unlocked_any = False
        broken_count = 0
        for item in claimed:
            streak = int(item.get("new_streak", 0) or 0)
            if item.get("hyper_unlocked"):
                hyper_unlocked_any = True
            if item.get("streak_broken"):
                broken_count += 1
            reward_summary = self._grant_daily_gift_reward(streak, item.get("reward"))
            granted_labels.append(reward_summary)
            self._append_reward_log(
                {
                    "kind": "daily_gift",
                    "reward": reward_summary,
                    "new_streak": streak,
                    "streak_broken": bool(item.get("streak_broken")),
                    "claimed_at": _utc_now_iso(),
                }
            )

        self._notify_stats_changed()
        snap = self.apply_sync(sync_result) if sync_result is not None else self.snapshot()
        summary = ", ".join(granted_labels[:4])
        if len(granted_labels) > 4:
            summary += f" (+{len(granted_labels) - 4} more)"
        extra = " Hyper-Friend unlocked!" if hyper_unlocked_any else ""
        if broken_count:
            extra += f" ({broken_count} streak expired after 24h.)"
        snap["message"] = f"Opened {len(claimed)} gift(s): {summary}.{extra}"
        events.emit(
            "friends_gifts_claimed",
            count=len(claimed),
            rewards=granted_labels,
            hyper_unlocked=hyper_unlocked_any,
        )
        return snap

    def apply_claim_hyper_rewards(
        self, res: dict[str, Any], sync_result: Optional[Any] = None
    ) -> dict[str, Any]:
        rewards = list(res.get("rewards") or [])
        if not rewards:
            return (
                self.apply_sync(
                    sync_result, message="No Hyper-Friend rewards waiting right now."
                )
                if sync_result is not None
                else self.snapshot(message="No Hyper-Friend rewards waiting right now.")
            )

        for _ in rewards:
            labels = self._grant_hyper_bundle()
            self._append_reward_log(
                {
                    "kind": "hyper_friend",
                    "reward": " + ".join(labels),
                    "claimed_at": _utc_now_iso(),
                }
            )

        self._notify_stats_changed()
        snap = self.apply_sync(sync_result) if sync_result is not None else self.snapshot()
        snap["message"] = (
            f"Claimed {len(rewards)} Hyper-Friend reward(s): "
            "Master Ball, 3× Rare Candy, and 2,500¥ each!"
        )
        events.emit("friends_hyper_claimed", count=len(rewards))
        return snap

    # ------------------------------------------------------------------
    # Synchronous convenience methods (used by tests & headless callers)
    # ------------------------------------------------------------------
    def register(
        self,
        display_name: str,
        api_url: Optional[str] = None,
        client_header: Optional[str] = None,
    ) -> dict[str, Any]:
        cleaned_name = (display_name or "").strip()
        if not _DISPLAY_NAME_RE.match(cleaned_name):
            return self.snapshot(
                error="Display name must be 2–24 characters using letters, numbers, spaces, '_' or '-'."
            )
        try:
            ctx = self.request_context(api_url=api_url, client_header=client_header, force=True)
            client = self.build_client(ctx["api_url"], ctx["client_header"])
            res = client.register(cleaned_name)
            initial_sync = client.get_social_state(str(res["bearer_token"]))
        except FriendsApiError as exc:
            return self.snapshot(error=exc.message)
        return self.apply_register(
            res,
            api_url=ctx["api_url"],
            client_header=ctx["client_header"],
            initial_sync=initial_sync,
        )

    def sync_state(self, *, force: bool = False) -> dict[str, Any]:
        token = self._token()
        if not token:
            return self.snapshot()
        try:
            ctx = self.request_context(force=force)
            result = self.build_client(ctx["api_url"], ctx["client_header"]).get_social_state(
                token, if_none_match=ctx["etag"]
            )
        except FriendsApiError as exc:
            return self.snapshot(error=exc.message)
        return self.apply_sync(result)

    def create_invite(self) -> dict[str, Any]:
        token = self._token()
        if not token:
            return self.snapshot(error="Register your Friends profile first.")
        try:
            ctx = self.request_context()
            inv = self.build_client(ctx["api_url"], ctx["client_header"]).create_invite(token)
        except FriendsApiError as exc:
            return self.snapshot(error=exc.message)
        return self.apply_create_invite(inv)

    def redeem_invite(self, invite_code: str) -> dict[str, Any]:
        token = self._token()
        if not token:
            return self.snapshot(error="Register your Friends profile first.")
        try:
            ctx = self.request_context(force=True)
            client = self.build_client(ctx["api_url"], ctx["client_header"])
            client.redeem_invite(token, invite_code)
            sync_result = client.get_social_state(token)
        except FriendsApiError as exc:
            return self.snapshot(error=exc.message)
        return self.apply_sync(sync_result, message="Friend added!")

    def remove_friend(self, friend_id: str) -> dict[str, Any]:
        token = self._token()
        if not token:
            return self.snapshot(error="Register your Friends profile first.")
        try:
            ctx = self.request_context(force=True)
            client = self.build_client(ctx["api_url"], ctx["client_header"])
            client.remove_friend(token, friend_id)
            sync_result = client.get_social_state(token)
        except FriendsApiError as exc:
            return self.snapshot(error=exc.message)
        return self.apply_sync(sync_result, message="Friend removed.")

    def send_gift(self, recipient_id: str) -> dict[str, Any]:
        token = self._token()
        if not token:
            return self.snapshot(error="Register your Friends profile first.")
        try:
            ctx = self.request_context(force=True)
            client = self.build_client(ctx["api_url"], ctx["client_header"])
            res = client.send_gift(token, recipient_id)
            sync_result = client.get_social_state(token)
        except FriendsApiError as exc:
            if exc.status == 409 and "already sent" in exc.message.lower():
                self._record_sent_today(recipient_id)
            return self.snapshot(error=exc.message)
        return self.apply_send_gift(recipient_id, res, sync_result)

    def claim_gifts(self) -> dict[str, Any]:
        token = self._token()
        if not token:
            return self.snapshot(error="Register your Friends profile first.")
        try:
            ctx = self.request_context(force=True)
            client = self.build_client(ctx["api_url"], ctx["client_header"])
            res = client.claim_gifts(token)
            sync_result = client.get_social_state(token)
        except FriendsApiError as exc:
            return self.snapshot(error=exc.message)
        return self.apply_claim_gifts(res, sync_result)

    def claim_hyper_rewards(self) -> dict[str, Any]:
        token = self._token()
        if not token:
            return self.snapshot(error="Register your Friends profile first.")
        try:
            ctx = self.request_context(force=True)
            client = self.build_client(ctx["api_url"], ctx["client_header"])
            res = client.claim_hyper_rewards(token)
            sync_result = client.get_social_state(token)
        except FriendsApiError as exc:
            return self.snapshot(error=exc.message)
        return self.apply_claim_hyper_rewards(res, sync_result)

    # ------------------------------------------------------------------
    # Client-side reward granting (per backend v1 design split)
    # ------------------------------------------------------------------
    def _grant_daily_gift_reward(
        self, streak_days: int, server_reward: Any = None
    ) -> str:
        # Honor server-defined reward payloads when a future backend version sends them.
        if isinstance(server_reward, dict) and server_reward:
            item_name = server_reward.get("item")
            qty = max(1, int(server_reward.get("quantity", 1) or 1))
            cash = int(server_reward.get("cash", 0) or 0)
            parts = []
            if item_name:
                self._grant_item(str(item_name), qty)
                parts.append(f"{qty}× {item_name}")
            if cash > 0:
                self._grant_cash(cash)
                parts.append(f"{cash:,}¥")
            if parts:
                return " + ".join(parts)

        if streak_days >= 30:
            pool = _DAILY_GIFT_POOLS["streak_30"]
        elif streak_days >= 7:
            pool = _DAILY_GIFT_POOLS["streak_7"]
        else:
            pool = _DAILY_GIFT_POOLS["standard"]

        kind, item_name, amount, label = self._rng.choice(pool)
        if kind == "item" and item_name:
            self._grant_item(item_name, amount)
        elif kind == "cash":
            self._grant_cash(amount)
        return label

    def _grant_hyper_bundle(self) -> list[str]:
        labels = []
        for kind, item_name, amount, label in HYPER_FRIEND_BUNDLE:
            if kind == "item" and item_name:
                self._grant_item(item_name, amount)
            elif kind == "cash":
                self._grant_cash(amount)
            labels.append(label)
        return labels

    def _grant_item(self, item_name: str, quantity: int) -> None:
        db = services.db
        if db is None:
            return
        try:
            db.add_item(item_name, quantity)
        except Exception as exc:
            if services.logger is not None:
                services.logger.log("error", f"Friends reward item grant failed: {exc}")

    def _grant_cash(self, amount: int) -> None:
        if amount <= 0:
            return
        settings = services.settings
        if settings is None:
            return
        try:
            current = int(settings.get("trainer.cash", 0) or 0)
            new_cash = current + int(amount)
            settings.set("trainer.cash", new_cash)
            tc = services.trainer_card
            if tc is not None:
                tc.cash = new_cash
        except Exception as exc:
            if services.logger is not None:
                services.logger.log("error", f"Friends reward cash grant failed: {exc}")

    @staticmethod
    def _notify_stats_changed() -> None:
        try:
            from .. import singletons

            fn = getattr(singletons, "notify_stats_changed", None)
            if callable(fn):
                fn()
        except Exception:
            pass
