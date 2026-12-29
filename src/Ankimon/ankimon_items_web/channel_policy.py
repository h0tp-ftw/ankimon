"""Least-privilege QWebChannel registration for the unified web shell.

Each shell page receives the navigation bridge plus only the feature bridge it
uses.  Keeping this policy free of Qt makes the security boundary cheap to test
without booting Anki or a web engine.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any


SCREEN_BRIDGE_NAMES = {
    "items": ("bridge", "nav"),
    "ankidex": ("dex", "nav"),
    "settings": ("settings", "nav"),
    "profile": ("trainer", "gift", "nav"),
    "team": ("team", "nav"),
    "pc": ("pc", "nav"),
    "mobile": ("mobile", "nav"),
    "history": ("mobile", "nav"),
    "backup_manager": ("backup", "nav"),
    "update_manager": ("update", "nav"),
    # The Item Wishlist pop-up is not a place in the shell: it can only close
    # itself or ask for the Item Shop.
    "wishlist_popup": ("popup",),
    # Neither is the window about updating Anki, which only opens at the start.
    "anki_update": ("anki",),
    # Nor is the AnkiSync window, which only answers the question that it shows.
    "ankisync": ("sync",),
    # Nor the Monthly Challenge window, which answers with one decision.
    "monthly_challenge": ("monthly",),
    # Nor its "Monthly Challenge Begins!" announcement, which answers too.
    "monthly_announcement": ("announcement",),
    # Nor the accepted/rejected notices, which only dismiss themselves.
    "monthly_notice": ("notice",),
}


def register_screen_bridges(
    channel: Any, screen_id: str, available_bridges: Mapping[str, Any]
) -> tuple[str, ...]:
    """Register only the bridge objects required by ``screen_id``.

    Unknown screens are rejected instead of receiving a permissive default. A
    missing required bridge is likewise surfaced during shell construction.
    The returned names are useful for diagnostics and focused tests.
    """

    try:
        names = SCREEN_BRIDGE_NAMES[screen_id]
    except KeyError as exc:
        raise ValueError(f"unknown web-shell screen: {screen_id!r}") from exc

    missing = tuple(name for name in names if name not in available_bridges)
    if missing:
        raise KeyError(
            f"missing bridge(s) for web-shell screen {screen_id!r}: "
            f"{', '.join(missing)}"
        )

    for name in names:
        channel.registerObject(name, available_bridges[name])
    return names
