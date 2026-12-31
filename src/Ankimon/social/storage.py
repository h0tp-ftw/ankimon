# src/Ankimon/social/storage.py
from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class SocialStorage:
    """Persists bearer token, identity metadata, and ETag cache in user_path."""

    def __init__(self, user_path: Path) -> None:
        self.path = Path(user_path) / "social_auth.json"

    def load(self) -> dict[str, Any]:
        if not self.path.exists():
            return {}
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def save(self, data: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        tmp.replace(self.path)

    @property
    def bearer_token(self) -> str | None:
        return self.load().get("bearer_token")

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
        return self.load().get("cached_state")
