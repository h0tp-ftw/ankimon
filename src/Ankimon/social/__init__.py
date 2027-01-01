from __future__ import annotations

from typing import TYPE_CHECKING, Any

from .client import SocialApiError, SocialClient, resolve_social_config
from .storage import SocialStorage

if TYPE_CHECKING:
    from .sidebar import SocialSidebarDock, mount_social_sidebar, teardown_social_sidebar

__all__ = [
    "SocialApiError",
    "SocialClient",
    "SocialSidebarDock",
    "SocialStorage",
    "mount_social_sidebar",
    "resolve_social_config",
    "teardown_social_sidebar",
]


def __getattr__(name: str) -> Any:
    if name in ("SocialSidebarDock", "mount_social_sidebar", "teardown_social_sidebar"):
        from . import sidebar

        return getattr(sidebar, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
