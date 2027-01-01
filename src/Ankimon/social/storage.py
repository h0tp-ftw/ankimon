# src/Ankimon/social/storage.py
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any


class SocialStorage:
    """Persists bearer token, identity metadata, and ETag cache per backend URL."""

    def __init__(self, user_path: Path, base_url: str) -> None:
        self.path = Path(user_path) / "social_auth.json"
        self.base_url = base_url.rstrip("/")

    def _load_root(self, *, strict: bool = False) -> dict[str, Any]:
        if not self.path.exists():
            return {}
        try:
            raw_text = self.path.read_text(encoding="utf-8")
        except OSError:
            if strict:
                raise
            return {}
        try:
            raw = json.loads(raw_text)
            if isinstance(raw, dict):
                return raw
            raise ValueError("social_auth.json root is not a JSON object")
        except (json.JSONDecodeError, ValueError):
            if strict:
                backup = self.path.with_name(f"{self.path.name}.corrupt-{int(time.time())}")
                try:
                    self.path.replace(backup)
                except OSError:
                    pass
                return {}
            return {}

    def _save_root(self, root: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(root, indent=2), encoding="utf-8")
        tmp.replace(self.path)

    def load(self) -> dict[str, Any]:
        root = self._load_root()
        profiles = root.get("profiles")
        if isinstance(profiles, dict):
            entry = profiles.get(self.base_url)
            return entry if isinstance(entry, dict) else {}
        return {}

    def save(self, data: dict[str, Any]) -> None:
        root = self._load_root(strict=True)
        profiles = root.get("profiles")
        if not isinstance(profiles, dict):
            profiles = {}
        profiles[self.base_url] = data
        self._save_root({"profiles": profiles})

    def clear_auth(self) -> None:
        root = self._load_root()
        profiles = root.get("profiles")
        if isinstance(profiles, dict) and self.base_url in profiles:
            del profiles[self.base_url]
            self._save_root({"profiles": profiles})

    @property
    def bearer_token(self) -> str | None:
        tok = self.load().get("bearer_token")
        return tok if isinstance(tok, str) and tok.strip() else None

    @property
    def etag(self) -> str | None:
        return self.load().get("etag")

    def save_registration(self, payload: dict[str, Any]) -> None:
        data = self.load()
        data.update(
            {
                "user_id": payload["user_id"],
                "display_name": payload["display_name"],
                "tag_code": payload["tag_code"],
                "bearer_token": payload["bearer_token"],
            }
        )
        self.save(data)

    def save_state_cache(self, etag: str | None, state: dict[str, Any]) -> None:
        data = self.load()
        if etag:
            data["etag"] = etag
        data["cached_state"] = state
        self.save(data)

    def get_cached_state(self) -> dict[str, Any] | None:
        cached = self.load().get("cached_state")
        return cached if isinstance(cached, dict) else None
