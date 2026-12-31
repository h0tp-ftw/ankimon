# src/Ankimon/social/sidebar.py
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

from aqt import mw
from aqt.operations import QueryOp
from aqt.qt import (
    QColor,
    QDockWidget,
    QFont,
    QHBoxLayout,
    QPainter,
    QPen,
    QPushButton,
    QRect,
    Qt,
    QWidget,
)
from aqt.theme import theme_manager
from aqt.webview import AnkiWebView

from .client import SocialApiError, SocialClient
from .sprites import build_sprite_map
from .storage import SocialStorage

SIDEBAR_WIDTH = 290


class VerticalTabButton(QPushButton):
    """Paints a sleek rotated 'Collapse' / 'Friends' handle matching Anki's theme."""

    def __init__(self, label: str = "▼  Collapse", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._label = label
        self._hovered = False
        self.setFixedSize(22, 92)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_label(self, label: str) -> None:
        self._label = label
        self.update()

    def enterEvent(self, event: Any) -> None:
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event: Any) -> None:
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, _event: Any) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        dark = theme_manager.night_mode

        if dark:
            bg = QColor("#2a2621" if self._hovered else "#221f1c")
            border = QColor("#3d3830")
            fg = QColor("#d6cdc0")
        else:
            bg = QColor("#ebe4d7" if self._hovered else "#f2ede3")
            border = QColor("#dfd7c8")
            fg = QColor("#5c5246")

        rect = self.rect().adjusted(0, 0, -1, -1)
        p.setBrush(bg)
        p.setPen(QPen(border, 1))
        p.drawRoundedRect(rect.adjusted(-6, 0, 0, 0), 7, 7)

        p.save()
        p.translate(self.width() / 2, self.height() / 2)
        p.rotate(90)
        p.setPen(fg)
        font = QFont("Sans Serif", 9)
        font.setWeight(QFont.Weight.Medium)
        p.setFont(font)
        p.drawText(QRect(-44, -10, 88, 20), Qt.AlignmentFlag.AlignCenter, self._label)
        p.restore()


class SocialSidebarDock(QDockWidget):
    def __init__(
        self,
        client: SocialClient,
        storage: SocialStorage,
        addon_pkg: str,
        addon_dir: Path,
        user_path: Path,
        on_rewards_claimed: Callable[[list[dict[str, Any]]], None] | None = None,
    ) -> None:
        super().__init__(mw)
        self.client = client
        self.storage = storage
        self.addon_pkg = addon_pkg
        self.addon_dir = Path(addon_dir)
        self.user_path = Path(user_path)
        self.on_rewards_claimed = on_rewards_claimed
        self._collapsed = False
        self._etag: str | None = storage.etag

        # Seamless dock: no native Qt title bar or floating chrome
        self.setObjectName("AnkimonSocialSidebarDock")
        self.setTitleBarWidget(QWidget(self))
        self.setFeatures(QDockWidget.DockWidgetFeature.NoDockWidgetFeatures)
        self.setAllowedAreas(Qt.DockWidgetArea.LeftDockWidgetArea)
        self.setStyleSheet("QDockWidget { border: none; background: transparent; }")

        container = QWidget(self)
        layout = QHBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.web = AnkiWebView(parent=container)
        self.web.setFixedWidth(SIDEBAR_WIDTH)
        self.web.set_bridge_command(self._on_bridge_cmd, self)
        layout.addWidget(self.web)

        self.toggle_btn = VerticalTabButton("▼  Collapse", container)
        self.toggle_btn.clicked.connect(self.toggle_collapse)
        layout.addWidget(self.toggle_btn, alignment=Qt.AlignmentFlag.AlignVCenter)

        self.setWidget(container)
        self._load_ui()

    def _load_ui(self) -> None:
        base = f"/_addons/{self.addon_pkg}/social/web"
        body = f"""
        <div id="app"></div>
        <script type="module" src="{base}/social.js"></script>
        """
        head = f'<link rel="stylesheet" href="{base}/social.css">'
        self.web.stdHtml(body, head=head, context=self)

    def toggle_collapse(self) -> None:
        self._collapsed = not self._collapsed
        self.web.setVisible(not self._collapsed)
        self.toggle_btn.set_label("▲  Friends" if self._collapsed else "▼  Collapse")
        if not self._collapsed and self.client.bearer_token:
            self.refresh_state()

    # --- Sprite hydration (runs off the Qt main thread) ---
    def _with_sprites(self, state: dict[str, Any]) -> dict[str, Any]:
        return {
            **state,
            "sprites": build_sprite_map(state, self.addon_dir, self.user_path),
        }

    # --- Python -> Svelte ---
    def push_to_js(self, event: str, payload: Any) -> None:
        data = json.dumps(payload)
        self.web.eval(
            f"window.dispatchEvent(new CustomEvent({json.dumps(event)}, {{ detail: {data} }}));"
        )

    def _push_error(self, exc: Exception) -> None:
        msg = exc.message if isinstance(exc, SocialApiError) else str(exc)
        self.push_to_js("social:error", {"message": msg})

    # --- Svelte -> Python ---
    def _on_bridge_cmd(self, cmd: str) -> Any:
        if not cmd.startswith("social:"):
            return None
        action, _, raw_arg = cmd.removeprefix("social:").partition(":")
        arg = json.loads(raw_arg) if raw_arg else {}

        if action == "ready":
            if not self.client.bearer_token:
                self.push_to_js("social:unregistered", {})
            else:
                cached = self.storage.get_cached_state()
                if cached:
                    self._run_async(
                        lambda: self._with_sprites(cached),
                        on_success=lambda hydrated: self.push_to_js("social:state", hydrated),
                    )
                self.refresh_state()
        elif action == "collapse":
            self.toggle_collapse()
        elif action == "refresh":
            self.refresh_state()
        elif action == "register":
            self._run_async(
                lambda: self.client.register(arg["display_name"]),
                on_success=self._on_registered,
            )
        elif action == "update_profile":
            self._run_async(
                lambda: self.client.update_profile(
                    display_name=arg.get("display_name"),
                    trainer_sprite=arg.get("trainer_sprite"),
                    buddy_pokemon=arg.get("buddy_pokemon"),
                ),
                on_success=lambda _: self.refresh_state(force=True),
            )
        elif action == "create_invite":
            self._run_async(
                lambda: self.client.create_invite(),
                on_success=lambda res: self.push_to_js("social:invite", res),
            )
        elif action == "redeem_invite":
            self._run_async(
                lambda: self.client.redeem_invite(arg["invite_code"].strip().upper()),
                on_success=lambda _: (
                    self.push_to_js("social:toast", {"message": "Friend added!"}),
                    self.refresh_state(force=True),
                ),
            )
        elif action == "remove_friend":
            self._run_async(
                lambda: self.client.remove_friend(arg["friend_id"]),
                on_success=lambda _: self.refresh_state(force=True),
            )
        elif action == "send_gift":
            self._run_async(
                lambda: self.client.send_gift(arg["recipient_id"]),
                on_success=lambda res: (
                    self.push_to_js("social:gift_sent", res),
                    self.refresh_state(force=True),
                ),
            )
        elif action == "claim_gifts":
            self._run_async(
                lambda: self.client.claim_gifts(),
                on_success=self._on_gifts_claimed,
            )
        elif action == "claim_hyper":
            self._run_async(
                lambda: self.client.claim_hyper_rewards(),
                on_success=self._on_bonus_claimed,
            )
        elif action == "claim_lucky":
            self._run_async(
                lambda: self.client.claim_lucky_rewards(),
                on_success=self._on_bonus_claimed,
            )
        return True

    def _on_registered(self, data: dict[str, Any]) -> None:
        self.storage.save_registration(data)
        self.push_to_js(
            "social:toast",
            {"message": f"Welcome, {data['display_name']}#{data['tag_code']}!"},
        )
        self.refresh_state(force=True)

    def _on_gifts_claimed(self, res: dict[str, Any]) -> None:
        claimed = res.get("claimed", [])
        if self.on_rewards_claimed and claimed:
            self.on_rewards_claimed([c.get("reward", {}) for c in claimed])
        self.push_to_js("social:claimed", res)
        self.refresh_state(force=True)

    def _on_bonus_claimed(self, res: dict[str, Any]) -> None:
        rewards = res.get("rewards", [])
        if self.on_rewards_claimed and rewards:
            self.on_rewards_claimed(rewards)
        self.push_to_js("social:claimed", res)
        self.refresh_state(force=True)

    def refresh_state(self, *, force: bool = False) -> None:
        if not self.client.bearer_token:
            return
        etag = None if force else self._etag

        def op() -> tuple[str | None, dict[str, Any] | None, dict[str, Any] | None]:
            new_etag, raw_state = self.client.get_social_state(etag=etag)
            if raw_state is None:
                return new_etag, None, None
            return new_etag, raw_state, self._with_sprites(raw_state)

        def on_success(
            res: tuple[str | None, dict[str, Any] | None, dict[str, Any] | None],
        ) -> None:
            new_etag, raw_state, hydrated = res
            self._etag = new_etag
            if raw_state is not None and hydrated is not None:
                self.storage.save_state_cache(new_etag, raw_state)
                self.push_to_js("social:state", hydrated)

        self._run_async(op, on_success=on_success)

    def _run_async(self, fn: Callable[[], Any], on_success: Callable[[Any], None]) -> None:
        QueryOp(
            parent=mw,
            op=lambda _col: fn(),
            success=on_success,
        ).failure(self._push_error).without_collection().run_in_background()


def teardown_social_sidebar(services: Any) -> None:
    """Reload-safe cleanup so Ctrl+Shift+R never stacks duplicate docks."""
    old: SocialSidebarDock | None = getattr(services, "_social_sidebar_dock", None)
    if old is not None:
        try:
            mw.removeDockWidget(old)
            old.close()
            old.deleteLater()
        except Exception:
            pass
        services._social_sidebar_dock = None


def mount_social_sidebar(
    services: Any,
    addon_dir: Path,
    user_path: Path,
    addon_pkg: str,
    on_rewards_claimed: Callable[[list[dict[str, Any]]], None] | None = None,
) -> SocialSidebarDock:
    teardown_social_sidebar(services)
    storage = SocialStorage(user_path)
    client = SocialClient(bearer_token=storage.bearer_token)
    dock = SocialSidebarDock(
        client=client,
        storage=storage,
        addon_pkg=addon_pkg,
        addon_dir=addon_dir,
        user_path=user_path,
        on_rewards_claimed=on_rewards_claimed,
    )
    mw.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, dock)
    services._social_sidebar_dock = dock
    return dock
