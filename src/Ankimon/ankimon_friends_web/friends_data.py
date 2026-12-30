"""Data, caching, profile sync, and reward logic for the Friends web screen (aqt-free).

All network calls are triggered strictly on user demand (opening the Friends
screen or clicking an action inside it) — never on Anki startup.
"""

from __future__ import annotations

import json
import os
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


def _default_api_url() -> str:
    env_url = os.environ.get("ANKIMON_FRIENDS_API_URL", "").strip()
    return env_url or PRODUCTION_API_URL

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
META_SYNCED_PROFILE = "friends_synced_profile"

SENSITIVE_METADATA_KEYS = (
    META_CACHED_STATE,
    META_ETAG,
    META_ACTIVE_INVITES,
    META_SENT_TODAY,
    META_REWARD_LOG,
    META_SYNCED_PROFILE,
)

MAX_REWARD_LOG = 20
_DISPLAY_NAME_RE = re.compile(r"^[A-Za-z0-9_ -]{2,24}$")
_SPRITE_NAME_RE = re.compile(r"^[A-Za-z0-9_-]{1,48}$")
_POKEMON_NAME_RE = re.compile(r"[^A-Za-z0-9 _.'♀♂-]")

# Fallback client-side gift reward pools (used only if an older backend returns {}).
# Every item identifier is verified against ``data_files/items.csv``.
_DAILY_GIFT_POOLS = {
    "standard": (
        ("item", "poke-ball", 1, "1× Poké Ball", "common"),
        ("item", "oran-berry", 1, "1× Oran Berry", "common"),
        ("item", "potion", 1, "1× Potion", "uncommon"),
        ("cash", None, 25, "25¥", "common"),
    ),
    "streak_7": (
        ("item", "great-ball", 1, "1× Great Ball", "uncommon"),
        ("item", "sitrus-berry", 1, "1× Sitrus Berry", "common"),
        ("item", "super-potion", 1, "1× Super Potion", "rare"),
        ("cash", None, 35, "35¥", "common"),
    ),
    "streak_30": (
        ("item", "ultra-ball", 1, "1× Ultra Ball", "rare"),
        ("item", "rare-candy", 1, "1× Rare Candy", "jackpot"),
        ("item", "hyper-potion", 1, "1× Hyper Potion", "rare"),
        ("cash", None, 55, "55¥", "common"),
    ),
}

HYPER_FRIEND_BUNDLE = (
    ("item", "master-ball", 1, "1× Master Ball", "jackpot"),
    ("item", "rare-candy", 3, "3× Rare Candy", "rare"),
    ("cash", None, 2500, "2,500¥", "uncommon"),
)

LUCKY_FRIEND_BUNDLE = (
    ("item", "rare-candy", 1, "1× Rare Candy", "jackpot"),
    ("cash", None, 75, "75¥", "rare"),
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


def _friendship_tier_for_days(days: int) -> str:
    if days >= 100:
        return "hyper"
    if days >= 30:
        return "ultra"
    if days >= 7:
        return "great"
    return "good"


def _pretty_item_name(item_slug: str) -> str:
    return " ".join(part.capitalize() for part in str(item_slug or "").split("-") if part) or "Item"


def _normalize_buddy(raw: Any) -> Optional[dict[str, Any]]:
    if not isinstance(raw, dict):
        return None
    try:
        species_id = int(raw.get("species_id") or 0)
    except (TypeError, ValueError):
        return None
    if species_id <= 0 or species_id > 30_000:
        return None
    name = _POKEMON_NAME_RE.sub("", str(raw.get("name") or "").strip())[:32].strip()
    if not name:
        name = f"Pokemon #{species_id}"
    try:
        level = max(1, min(100, int(raw.get("level") or 1)))
    except (TypeError, ValueError):
        level = 1
    return {
        "species_id": species_id,
        "name": name,
        "shiny": bool(raw.get("shiny", False)),
        "level": level,
    }


def _aggregate_reward_chips(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Collapse individual granted rewards into compact UI reward chips."""
    total_cash = 0
    cash_rarity = "common"
    rarity_rank = {"common": 0, "uncommon": 1, "rare": 2, "jackpot": 3, "lucky": 3}
    items: dict[str, dict[str, Any]] = {}

    for entry in entries:
        kind = entry.get("kind")
        rar = str(entry.get("rarity") or "common")
        if kind == "cash":
            amt = int(entry.get("amount") or 0)
            if amt > 0:
                total_cash += amt
                if rarity_rank.get(rar, 0) > rarity_rank.get(cash_rarity, 0):
                    cash_rarity = rar
        elif kind == "item":
            slug = str(entry.get("item") or "").strip().lower()
            qty = max(1, int(entry.get("amount") or 1))
            if not slug:
                continue
            cur = items.get(slug)
            if cur is None:
                items[slug] = {"item": slug, "amount": qty, "rarity": rar}
            else:
                cur["amount"] += qty
                if rarity_rank.get(rar, 0) > rarity_rank.get(cur["rarity"], 0):
                    cur["rarity"] = rar

    chips: list[dict[str, Any]] = []
    if total_cash > 0:
        chips.append(
            {
                "kind": "cash",
                "item": "amulet-coin",
                "amount": total_cash,
                "short": f"{total_cash}",
                "item_name": "Pokédollars",
                "label": f"{total_cash:,} Pokédollars",
                "rarity": cash_rarity,
            }
        )
    for slug, info in items.items():
        pretty = _pretty_item_name(slug)
        qty = info["amount"]
        chips.append(
            {
                "kind": "item",
                "item": slug,
                "amount": qty,
                "short": f"{qty}×",
                "item_name": pretty,
                "label": f"{qty}× {pretty}",
                "rarity": info["rarity"],
            }
        )
    return chips


class FriendsData:
    """Owns Friends persistence, API calls, ETag caching, profile sync, and reward grants."""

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
            if hasattr(db, "lease_connection"):
                with db.lease_connection() as conn:
                    row = conn.execute(
                        "SELECT value FROM metadata WHERE key = ?", (key,)
                    ).fetchone()
            elif hasattr(db, "execute_query"):
                row = db.execute_query(
                    "SELECT value FROM metadata WHERE key = ?", (key,), fetch="one"
                )
            else:
                row = db.execute(
                    "SELECT value FROM metadata WHERE key = ?", (key,)
                ).fetchone()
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
            encoded = json.dumps(value)
            if hasattr(db, "lease_connection"):
                with db.lease_connection() as conn:
                    conn.execute(
                        "INSERT OR REPLACE INTO metadata (key, value) VALUES (?, ?)",
                        (key, encoded),
                    )
                    conn.commit()
            elif hasattr(db, "execute_query"):
                db.execute_query(
                    "INSERT OR REPLACE INTO metadata (key, value) VALUES (?, ?)",
                    (key, encoded),
                    commit=True,
                )
            else:
                cur = db.execute(
                    "INSERT OR REPLACE INTO metadata (key, value) VALUES (?, ?)",
                    (key, encoded),
                )
                if hasattr(cur, "connection") and cur.connection is not None:
                    cur.connection.commit()
        except Exception as exc:
            if services.logger is not None:
                services.logger.log("error", f"Friends metadata save failed ({key}): {exc}")

    def _meta_delete(self, *keys: str) -> None:
        db = services.db
        if db is None or not keys:
            return
        try:
            placeholders = ",".join("?" for _ in keys)
            sql = f"DELETE FROM metadata WHERE key IN ({placeholders})"
            if hasattr(db, "lease_connection"):
                with db.lease_connection() as conn:
                    conn.execute(sql, tuple(keys))
                    conn.commit()
            elif hasattr(db, "execute_query"):
                db.execute_query(sql, tuple(keys), commit=True)
            else:
                cur = db.execute(sql, tuple(keys))
                if hasattr(cur, "connection") and cur.connection is not None:
                    cur.connection.commit()
        except Exception:
            pass

    def _token(self) -> str:
        return str(self._setting(KEY_BEARER_TOKEN, "") or "").strip()

    def _local_trainer_sprite(self) -> Optional[str]:
        raw = str(self._setting("trainer.sprite", "") or "").strip()
        if raw.endswith(".png"):
            raw = raw[:-4]
        return raw if _SPRITE_NAME_RE.match(raw) else None

    def _local_buddy_pokemon(self) -> Optional[dict[str, Any]]:
        mp = services.main_pokemon
        if mp is None:
            return None
        try:
            species_id = int(getattr(mp, "id", 0) or 0)
        except (TypeError, ValueError):
            return None
        if species_id <= 0 or species_id > 30_000:
            return None
        raw_name = (
            getattr(mp, "display_name", None)
            or getattr(mp, "name", None)
            or ""
        )
        name = _POKEMON_NAME_RE.sub("", str(raw_name).strip())[:32].strip()
        if not name:
            name = f"Pokemon #{species_id}"
        try:
            level = max(1, min(100, int(getattr(mp, "level", 1) or 1)))
        except (TypeError, ValueError):
            level = 1
        return {
            "species_id": species_id,
            "name": name,
            "shiny": bool(getattr(mp, "shiny", False)),
            "level": level,
        }

    def local_profile_payload(self) -> dict[str, Any]:
        """Current Ankimon trainer sprite and active buddy for PATCH /v1/profile."""
        out: dict[str, Any] = {}
        sprite = self._local_trainer_sprite()
        if sprite:
            out["trainer_sprite"] = sprite
        buddy = self._local_buddy_pokemon()
        if buddy:
            out["buddy_pokemon"] = buddy
        return out

    def pending_profile_sync(self) -> Optional[dict[str, Any]]:
        """Return fields that differ from the last synced local trainer/buddy."""
        current = self.local_profile_payload()
        if not current:
            return None
        last = self._meta_get(META_SYNCED_PROFILE, None)
        if isinstance(last, dict) and last == current:
            return None
        return current

    def mark_profile_synced(self, payload: dict[str, Any]) -> None:
        if payload:
            self._meta_set(META_SYNCED_PROFILE, payload)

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

        default_url = _default_api_url()
        api_url = str(self._setting(KEY_API_URL, default_url) or default_url)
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
        my_sprite = (
            self._local_trainer_sprite()
            or str((cached or {}).get("trainer_sprite") or "").strip()
            or "steven-gen3"
        )
        my_buddy = (
            self._local_buddy_pokemon()
            or _normalize_buddy((cached or {}).get("buddy_pokemon"))
        )

        sent_local = set(self._sent_today_ids())
        raw_friends = list((cached or {}).get("friends") or [])
        normalized_friends: list[dict[str, Any]] = []
        friend_by_id: dict[str, dict[str, Any]] = {}
        for f in raw_friends:
            if not isinstance(f, dict):
                continue
            uid = str(f.get("user_id") or "")
            days = int(f.get("friendship_days", f.get("streak_days", 0)) or 0)
            tier = str(f.get("friendship_tier") or "").lower()
            if tier not in ("good", "great", "ultra", "hyper"):
                tier = _friendship_tier_for_days(days)
            sprite = str(f.get("trainer_sprite") or "").strip()
            if sprite.endswith(".png"):
                sprite = sprite[:-4]
            if not _SPRITE_NAME_RE.match(sprite):
                sprite = ""
            gift_sent = bool(f.get("gift_sent_today", False)) or (uid in sent_local)
            if gift_sent:
                sent_local.add(uid)
            norm = {
                "user_id": uid,
                "display_name": str(f.get("display_name") or "Friend"),
                "tag_code": str(f.get("tag_code") or "0000"),
                "trainer_sprite": sprite,
                "buddy_pokemon": _normalize_buddy(f.get("buddy_pokemon")),
                "streak_days": days,
                "friendship_days": days,
                "friendship_tier": tier,
                "flame_days": int(f.get("flame_days", days) or 0),
                "flame_at_risk": bool(f.get("flame_at_risk", False)),
                "is_hyper_friend": bool(f.get("is_hyper_friend", days >= 100)),
                "is_lucky_friend": bool(f.get("is_lucky_friend", False)),
                "gift_sent_today": gift_sent,
            }
            normalized_friends.append(norm)
            friend_by_id[uid] = norm

        unclaimed_gifts = list((cached or {}).get("unclaimed_gifts") or [])
        enriched_gifts = []
        for gift in unclaimed_gifts:
            if not isinstance(gift, dict):
                continue
            sid = str(gift.get("sender_id", ""))
            sender = friend_by_id.get(sid)
            sname = sender["display_name"] if sender else (sid[:8] or "Friend")
            stag = sender["tag_code"] if sender else "0000"
            enriched_gifts.append(
                {
                    **gift,
                    "sender_name": sname,
                    "sender_sprite": sender["trainer_sprite"] if sender else "",
                    "sender_label": f"{sname}#{stag}" if sender else sname,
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
                "trainer_sprite": my_sprite,
                "buddy_pokemon": my_buddy,
            },
            "state": {
                "state_version": int((cached or {}).get("state_version", 0) or 0),
                "gifts_sent_today": int((cached or {}).get("gifts_sent_today", 0) or 0),
                "daily_gift_send_cap": int(
                    (cached or {}).get("daily_gift_send_cap", 5) or 5
                ),
                "friends": normalized_friends,
                "unclaimed_gifts": enriched_gifts,
                "unclaimed_hyper_rewards": int(
                    (cached or {}).get("unclaimed_hyper_rewards", 0) or 0
                ),
                "unclaimed_lucky_rewards": int(
                    (cached or {}).get("unclaimed_lucky_rewards", 0) or 0
                ),
                "sent_today_ids": sorted(sent_local),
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

        prev_url = str(self._setting(KEY_API_URL, _default_api_url()) or "")
        cleaned_header = (client_header or "").strip()
        self._set_setting(KEY_API_URL, normalized)
        self._set_setting(KEY_CLIENT_HEADER, cleaned_header)

        if normalized != prev_url:
            self._meta_delete(
                META_CACHED_STATE,
                META_ETAG,
                META_ACTIVE_INVITES,
                META_SENT_TODAY,
                META_SYNCED_PROFILE,
            )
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
        return self.snapshot(
            message="Local Friends profile cleared. You can register a fresh profile now."
        )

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
        default_url = _default_api_url()
        url = (
            normalize_base_url(api_url)
            if api_url is not None
            else normalize_base_url(
                str(self._setting(KEY_API_URL, default_url) or default_url)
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
            "pending_profile": self.pending_profile_sync(),
            "local_profile": self.local_profile_payload(),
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
        synced_profile: Optional[dict[str, Any]] = None,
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
        if synced_profile:
            self.mark_profile_synced(synced_profile)

        full_tag = f"{res.get('display_name', '')}#{res.get('tag_code', '')}"
        if initial_sync is not None:
            snap = self.apply_sync(initial_sync)
        else:
            snap = self.snapshot()
        snap["message"] = f"Registered as {full_tag}!"
        events.emit("friends_registered", user_id=res.get("user_id"), tag=full_tag)
        return snap

    def apply_sync(
        self,
        result: Any,
        *,
        message: Optional[str] = None,
        synced_profile: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        if synced_profile:
            self.mark_profile_synced(synced_profile)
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

    def apply_profile_update(
        self,
        profile_res: dict[str, Any],
        sync_result: Optional[Any] = None,
        synced_profile: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        if profile_res.get("display_name"):
            self._set_setting(KEY_DISPLAY_NAME, str(profile_res["display_name"]))
        if profile_res.get("tag_code"):
            self._set_setting(KEY_TAG_CODE, str(profile_res["tag_code"]))
        if synced_profile:
            self.mark_profile_synced(synced_profile)
        if sync_result is not None:
            return self.apply_sync(sync_result, message="Profile updated.")
        return self.snapshot(message="Profile updated.")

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
        days = int(res.get("friendship_days", res.get("streak_days", 0)) or 0)
        flame = int(res.get("flame_days", days) or 0)
        hyper = bool(res.get("hyper_unlocked"))
        lucky = bool(res.get("lucky_unlocked"))
        sent = int(res.get("gifts_sent_today", 0) or 0)
        cap = int(res.get("daily_gift_send_cap", 5) or 5)
        if lucky:
            msg = f"Gift sent ({sent}/{cap})! Lucky Friend triggered!"
        elif hyper:
            msg = f"Gift sent ({sent}/{cap})! Hyper Friend unlocked at {days} days!"
        elif flame > 0:
            msg = f"Gift sent ({sent}/{cap})! Streak: {flame}d."
        else:
            msg = f"Gift sent ({sent}/{cap})!"
        snap["message"] = msg
        events.emit("friends_gift_sent", recipient_id=recipient_id, streak_days=days)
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
        raw_grants: list[dict[str, Any]] = []
        sender_ids: list[str] = []
        hyper_unlocked_any = False
        lucky_unlocked_any = False

        for item in claimed:
            days = int(item.get("friendship_days", item.get("new_streak", 0)) or 0)
            sid = str(item.get("sender_id") or "")
            if sid and sid not in sender_ids:
                sender_ids.append(sid)
            if item.get("hyper_unlocked"):
                hyper_unlocked_any = True
            if item.get("lucky_unlocked"):
                lucky_unlocked_any = True
            reward_summary, grant_entries = self._grant_daily_gift_reward(
                days, item.get("reward")
            )
            granted_labels.append(reward_summary)
            raw_grants.extend(grant_entries)
            self._append_reward_log(
                {
                    "kind": "daily_gift",
                    "reward": reward_summary,
                    "new_streak": days,
                    "streak_broken": bool(item.get("streak_broken")),
                    "claimed_at": _utc_now_iso(),
                }
            )

        self._notify_stats_changed()
        snap = self.apply_sync(sync_result) if sync_result is not None else self.snapshot()
        summary = ", ".join(granted_labels[:4])
        if len(granted_labels) > 4:
            summary += f" (+{len(granted_labels) - 4} more)"
        extra = ""
        if hyper_unlocked_any:
            extra += " Hyper Friend unlocked!"
        if lucky_unlocked_any:
            extra += " Lucky Friend unlocked!"
        snap["message"] = f"Opened {len(claimed)} gift(s): {summary}.{extra}"
        snap["claimed_rewards"] = _aggregate_reward_chips(raw_grants)
        snap["claimed_sender_ids"] = sender_ids
        events.emit(
            "friends_gifts_claimed",
            count=len(claimed),
            rewards=granted_labels,
            hyper_unlocked=hyper_unlocked_any,
            lucky_unlocked=lucky_unlocked_any,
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

        raw_grants: list[dict[str, Any]] = []
        all_labels: list[str] = []
        for payload in rewards:
            labels, entries = self._grant_milestone_payload(payload, HYPER_FRIEND_BUNDLE)
            all_labels.extend(labels)
            raw_grants.extend(entries)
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
            + ", ".join(all_labels[:4])
            + "!"
        )
        snap["claimed_rewards"] = _aggregate_reward_chips(raw_grants)
        events.emit("friends_hyper_claimed", count=len(rewards))
        return snap

    def apply_claim_lucky_rewards(
        self, res: dict[str, Any], sync_result: Optional[Any] = None
    ) -> dict[str, Any]:
        rewards = list(res.get("rewards") or [])
        if not rewards:
            return (
                self.apply_sync(
                    sync_result, message="No Lucky-Friend rewards waiting right now."
                )
                if sync_result is not None
                else self.snapshot(message="No Lucky-Friend rewards waiting right now.")
            )

        raw_grants: list[dict[str, Any]] = []
        all_labels: list[str] = []
        for item in rewards:
            payload = item.get("reward") if isinstance(item, dict) else item
            labels, entries = self._grant_milestone_payload(payload, LUCKY_FRIEND_BUNDLE)
            all_labels.extend(labels)
            raw_grants.extend(entries)
            self._append_reward_log(
                {
                    "kind": "lucky_friend",
                    "reward": " + ".join(labels),
                    "claimed_at": _utc_now_iso(),
                }
            )

        self._notify_stats_changed()
        snap = self.apply_sync(sync_result) if sync_result is not None else self.snapshot()
        snap["message"] = (
            f"Claimed {len(rewards)} Lucky-Friend reward(s): "
            + ", ".join(all_labels[:4])
            + "!"
        )
        snap["claimed_rewards"] = _aggregate_reward_chips(raw_grants)
        events.emit("friends_lucky_claimed", count=len(rewards))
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
            token = str(res["bearer_token"])
            synced_profile = None
            local_profile = ctx.get("local_profile") or {}
            if local_profile and hasattr(client, "update_profile"):
                try:
                    client.update_profile(token, **local_profile)
                    synced_profile = local_profile
                except FriendsApiError:
                    pass
            initial_sync = client.get_social_state(token)
        except FriendsApiError as exc:
            return self.snapshot(error=exc.message)
        return self.apply_register(
            res,
            api_url=ctx["api_url"],
            client_header=ctx["client_header"],
            initial_sync=initial_sync,
            synced_profile=synced_profile,
        )

    def sync_state(self, *, force: bool = False) -> dict[str, Any]:
        token = self._token()
        if not token:
            return self.snapshot()
        try:
            ctx = self.request_context(force=force)
            client = self.build_client(ctx["api_url"], ctx["client_header"])
            synced_profile = None
            pending = ctx.get("pending_profile")
            etag = ctx["etag"]
            if pending and hasattr(client, "update_profile"):
                try:
                    client.update_profile(token, **pending)
                    synced_profile = pending
                    etag = None
                except FriendsApiError:
                    pass
            result = client.get_social_state(token, if_none_match=etag)
        except FriendsApiError as exc:
            return self.snapshot(error=exc.message)
        return self.apply_sync(result, synced_profile=synced_profile)

    def update_profile(self, display_name: Optional[str] = None) -> dict[str, Any]:
        token = self._token()
        if not token:
            return self.snapshot(error="Register your Friends profile first.")
        kwargs = dict(self.local_profile_payload())
        if display_name is not None:
            cleaned = display_name.strip()
            if not _DISPLAY_NAME_RE.match(cleaned):
                return self.snapshot(
                    error="Display name must be 2–24 characters using letters, numbers, spaces, '_' or '-'."
                )
            kwargs["display_name"] = cleaned
        if not kwargs:
            return self.snapshot(message="Profile is already up to date.")
        try:
            ctx = self.request_context(force=True)
            client = self.build_client(ctx["api_url"], ctx["client_header"])
            prof = client.update_profile(token, **kwargs)
            sync_result = client.get_social_state(token)
        except FriendsApiError as exc:
            return self.snapshot(error=exc.message)
        return self.apply_profile_update(
            prof, sync_result, synced_profile=self.local_profile_payload()
        )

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

    def claim_lucky_rewards(self) -> dict[str, Any]:
        token = self._token()
        if not token:
            return self.snapshot(error="Register your Friends profile first.")
        try:
            ctx = self.request_context(force=True)
            client = self.build_client(ctx["api_url"], ctx["client_header"])
            res = client.claim_lucky_rewards(token)
            sync_result = client.get_social_state(token)
        except FriendsApiError as exc:
            return self.snapshot(error=exc.message)
        return self.apply_claim_lucky_rewards(res, sync_result)

    # ------------------------------------------------------------------
    # Reward granting (honors PR #1 server-side payloads, falls back cleanly)
    # ------------------------------------------------------------------
    def _grant_daily_gift_reward(
        self, friendship_days: int, server_reward: Any = None
    ) -> tuple[str, list[dict[str, Any]]]:
        if isinstance(server_reward, dict) and server_reward:
            rarity = str(server_reward.get("rarity") or "common")
            item_name = server_reward.get("item")
            qty = min(25, max(1, int(server_reward.get("quantity", 1) or 1)))
            cash = min(5000, max(0, int(server_reward.get("cash", 0) or 0)))
            parts: list[str] = []
            entries: list[dict[str, Any]] = []
            if item_name:
                slug = str(item_name).strip().lower()
                if re.fullmatch(r"[a-z0-9-]{1,48}", slug):
                    self._grant_item(slug, qty)
                    parts.append(f"{qty}× {_pretty_item_name(slug)}")
                    entries.append(
                        {"kind": "item", "item": slug, "amount": qty, "rarity": rarity}
                    )
            if cash > 0:
                self._grant_cash(cash)
                parts.append(f"{cash:,}¥")
                entries.append({"kind": "cash", "amount": cash, "rarity": rarity})
            if parts:
                return " + ".join(parts), entries

        if friendship_days >= 30:
            pool = _DAILY_GIFT_POOLS["streak_30"]
        elif friendship_days >= 7:
            pool = _DAILY_GIFT_POOLS["streak_7"]
        else:
            pool = _DAILY_GIFT_POOLS["standard"]

        kind, item_name, amount, label, rarity = self._rng.choice(pool)
        if kind == "item" and item_name:
            self._grant_item(item_name, amount)
            return label, [
                {"kind": "item", "item": item_name, "amount": amount, "rarity": rarity}
            ]
        self._grant_cash(amount)
        return label, [{"kind": "cash", "amount": amount, "rarity": rarity}]

    def _grant_milestone_payload(
        self,
        payload: Any,
        fallback_bundle: tuple[tuple[str, Optional[str], int, str, str], ...],
    ) -> tuple[list[str], list[dict[str, Any]]]:
        if isinstance(payload, dict) and (payload.get("items") or payload.get("cash")):
            labels: list[str] = []
            entries: list[dict[str, Any]] = []
            rarity = str(payload.get("rarity") or "rare")
            for item_entry in (payload.get("items") or [])[:10]:
                if not isinstance(item_entry, dict):
                    continue
                slug = str(item_entry.get("item") or "").strip().lower()
                qty = min(25, max(1, int(item_entry.get("quantity", 1) or 1)))
                if re.fullmatch(r"[a-z0-9-]{1,48}", slug):
                    self._grant_item(slug, qty)
                    labels.append(f"{qty}× {_pretty_item_name(slug)}")
                    entries.append(
                        {"kind": "item", "item": slug, "amount": qty, "rarity": rarity}
                    )
            cash = min(5000, max(0, int(payload.get("cash", 0) or 0)))
            if cash > 0:
                self._grant_cash(cash)
                labels.append(f"{cash:,}¥")
                entries.append({"kind": "cash", "amount": cash, "rarity": rarity})
            if labels:
                return labels, entries

        labels = []
        entries = []
        for kind, item_name, amount, label, rarity in fallback_bundle:
            if kind == "item" and item_name:
                self._grant_item(item_name, amount)
                entries.append(
                    {"kind": "item", "item": item_name, "amount": amount, "rarity": rarity}
                )
            elif kind == "cash":
                self._grant_cash(amount)
                entries.append({"kind": "cash", "amount": amount, "rarity": rarity})
            labels.append(label)
        return labels, entries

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
