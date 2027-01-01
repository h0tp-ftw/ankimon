# src/Ankimon/social/sidebar.py
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable, Literal

from aqt import gui_hooks, mw
from aqt.operations import QueryOp
from aqt.qt import (
    QApplication,
    QColor,
    QEvent,
    QFont,
    QObject,
    QPainter,
    QPen,
    QPushButton,
    QRect,
    Qt,
    QTimer,
    QWidget,
)
from aqt.theme import theme_manager
from aqt.webview import AnkiWebView

from .client import SocialApiError, SocialClient, resolve_social_config
from .sprites import build_sprite_map
from .storage import SocialStorage

SIDEBAR_WIDTH = 296
TAB_WIDTH = 24
TAB_HEIGHT = 96


class _GlobalZoomSync(QObject):
    """Keeps Anki's main WebView and the Friends sidebar zooming in lockstep."""

    def __init__(self, sidebar_web: AnkiWebView, on_zoom_changed: Callable[[float], None]) -> None:
        super().__init__(sidebar_web)
        self._sidebar_web = sidebar_web
        self._on_zoom_changed = on_zoom_changed
        self._app = QApplication.instance()
        if self._app is not None:
            self._app.installEventFilter(self)

    def teardown(self) -> None:
        if self._app is not None:
            try:
                self._app.removeEventFilter(self)
            except Exception:
                pass

    @staticmethod
    def _is_descendant(obj: QObject, ancestor: QWidget | None) -> bool:
        if ancestor is None or not isinstance(obj, QWidget):
            return False
        return obj is ancestor or ancestor.isAncestorOf(obj)

    def _apply_step(self, step: float | None) -> None:
        main_web = getattr(mw, "web", None)
        if main_web is None:
            return
        if step is None:
            target_zoom = 1.0
        else:
            target_zoom = max(0.6, min(2.0, round(main_web.zoomFactor() + step, 2)))
        main_web.setZoomFactor(target_zoom)
        self._sidebar_web.setZoomFactor(target_zoom)
        self._on_zoom_changed(target_zoom)

    def sync_from_anki(self) -> None:
        main_web = getattr(mw, "web", None)
        if main_web is None:
            return
        z = max(0.6, min(2.0, round(main_web.zoomFactor(), 2)))
        if abs(self._sidebar_web.zoomFactor() - z) > 0.01:
            self._sidebar_web.setZoomFactor(z)
        self._on_zoom_changed(z)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        etype = event.type()
        if etype not in (QEvent.Type.Wheel, QEvent.Type.KeyPress):
            return False

        mods = event.modifiers()  # type: ignore[attr-defined]
        if not (mods & Qt.KeyboardModifier.ControlModifier):
            return False

        in_sidebar = self._is_descendant(watched, self._sidebar_web)
        in_main = self._is_descendant(watched, getattr(mw, "web", None))
        if not (in_sidebar or in_main):
            return False

        if etype == QEvent.Type.Wheel:
            delta = event.angleDelta().y()  # type: ignore[attr-defined]
            if delta != 0:
                self._apply_step(0.1 if delta > 0 else -0.1)
                return True
            return False

        # KeyPress with Ctrl
        key = event.key()  # type: ignore[attr-defined]
        if key in (Qt.Key.Key_Plus, Qt.Key.Key_Equal):
            self._apply_step(0.1)
            return True
        if key == Qt.Key.Key_Minus:
            self._apply_step(-0.1)
            return True
        if key == Qt.Key.Key_0:
            self._apply_step(None)
            return True

        return False


class VerticalTabButton(QPushButton):
    """Floating edge tab that sits flush against Anki when collapsed and fuses into the panel when open."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self._collapsed = False
        self._hovered = False
        self._has_badge = False
        self.setFixedSize(TAB_WIDTH, TAB_HEIGHT)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setStyleSheet("QPushButton { border: none; background: transparent; }")

    def set_collapsed(self, collapsed: bool) -> None:
        self._collapsed = collapsed
        self.setToolTip("Open Ankimon Friends" if collapsed else "Collapse Ankimon Friends")
        self.update()

    def set_badge(self, has_badge: bool) -> None:
        if self._has_badge != has_badge:
            self._has_badge = has_badge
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
            bg = QColor("#262f40" if self._hovered else "#181d26")
            border = QColor("#313c50")
            fg = QColor("#edf2f8")
        else:
            bg = QColor("#dcebff" if self._hovered else "#eef3f8")
            border = QColor("#cfd9e5")
            fg = QColor("#4e5d73")

        # Round the left side instead of the right side
        rect = self.rect().adjusted(1, 1, 0, -1)
        p.setBrush(bg)
        p.setPen(QPen(border, 1))
        p.drawRoundedRect(rect.adjusted(0, 0, 8, 0), 8, 8)

        if self._collapsed and self._has_badge:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#e05a3a"))
            p.drawEllipse(self.width() // 2 - 3, 9, 6, 6)

        label = "▲  Friends" if self._collapsed else "▼  Collapse"
        p.save()
        p.translate(
            self.width() / 2,
            self.height() / 2 + (3 if (self._collapsed and self._has_badge) else 0),
        )
        p.rotate(-90)  # Flip orientation for the right edge
        p.setPen(fg)
        font = QFont("Sans Serif", 8)
        font.setWeight(QFont.Weight.DemiBold)
        p.setFont(font)
        p.drawText(QRect(-44, -10, 88, 20), Qt.AlignmentFlag.AlignCenter, label)
        p.restore()


class SocialSidebarDock(QObject):
    """Seamless frameless overlay sidebar parented to mw.centralWidget()."""

    def __init__(
        self,
        client: SocialClient,
        storage: SocialStorage,
        addon_pkg: str,
        addon_dir: Path,
        user_path: Path,
        on_rewards_claimed: Callable[[list[dict[str, Any]]], None] | None = None,
    ) -> None:
        self._host: QWidget = mw.centralWidget() or mw
        super().__init__(self._host)

        self.client = client
        self.storage = storage
        self.addon_pkg = addon_pkg
        self.addon_dir = Path(addon_dir)
        self.user_path = Path(user_path)
        self.on_rewards_claimed = on_rewards_claimed
        self._collapsed = False
        self._etag: str | None = storage.etag
        self._zoom: float = 1.0

        self.web = AnkiWebView(parent=self._host, title="ankimon-social")
        self.web.set_bridge_command(self._on_bridge_cmd, self)
        self._zoom_sync = _GlobalZoomSync(self.web, self._on_zoom_changed)
        self.web.loadFinished.connect(lambda _ok: QTimer.singleShot(0, self._zoom_sync.sync_from_anki))

        self.toggle_btn = VerticalTabButton(self._host)
        self.toggle_btn.set_collapsed(False)
        self.toggle_btn.clicked.connect(self.toggle_collapse)

        self._host.installEventFilter(self)
        gui_hooks.theme_did_change.append(self._on_theme_changed)

        self._load_ui()
        self._zoom_sync.sync_from_anki()
        self._reposition()
        self.web.show()
        self.toggle_btn.show()

    def _on_zoom_changed(self, zoom: float) -> None:
        self._zoom = zoom
        self._reposition()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched is self._host and event.type() in (
            QEvent.Type.Resize,
            QEvent.Type.Show,
            QEvent.Type.LayoutRequest,
        ):
            self._reposition()
        return False

    def _reposition(self) -> None:
        h = max(200, self._host.height())
        w_host = max(400, self._host.width())
        panel_w = min(int(round(SIDEBAR_WIDTH * self._zoom)), int(w_host * 0.42))
        tab_y = max(12, (h - TAB_HEIGHT) // 2)
        if self._collapsed:
            self.web.hide()
            self.toggle_btn.move(w_host - TAB_WIDTH, tab_y)
        else:
            panel_x = w_host - panel_w
            self.web.setGeometry(panel_x, 0, panel_w, h)
            self.web.show()
            self.web.raise_()
            self.toggle_btn.move(panel_x - TAB_WIDTH + 1, tab_y)
        self.toggle_btn.raise_()

    def _on_theme_changed(self) -> None:
        self.toggle_btn.update()
        dark = "true" if theme_manager.night_mode else "false"
        self.web.eval(f"document.body.classList.toggle('nightMode', {dark});")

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
        self.toggle_btn.set_collapsed(self._collapsed)
        self._reposition()
        if not self._collapsed and self.client.bearer_token:
            self.refresh_state()

    def teardown(self) -> None:
        self._zoom_sync.teardown()
        try:
            self._host.removeEventFilter(self)
        except Exception:
            pass
        try:
            gui_hooks.theme_did_change.remove(self._on_theme_changed)
        except Exception:
            pass
        for widget in (self.toggle_btn, self.web):
            try:
                widget.hide()
                widget.close()
                widget.deleteLater()
            except Exception:
                pass

    def _with_sprites(self, state: dict[str, Any]) -> dict[str, Any]:
        return {
            **state,
            "sprites": build_sprite_map(state, self.addon_dir, self.user_path),
        }

    def _update_badge(self, state: dict[str, Any]) -> None:
        pending = (
            len(state.get("unclaimed_gifts", ()))
            + int(state.get("unclaimed_hyper_rewards", 0) or 0)
            + int(state.get("unclaimed_lucky_rewards", 0) or 0)
        )
        self.toggle_btn.set_badge(pending > 0)

    def push_to_js(self, event: str, payload: Any) -> None:
        data = json.dumps(payload)
        self.web.eval(
            f"window.dispatchEvent(new CustomEvent({json.dumps(event)}, {{ detail: {data} }}));"
        )

    def _push_error(self, exc: Exception) -> None:
        if isinstance(exc, SocialApiError):
            if exc.status == 401:
                if exc.used_token is not None and exc.used_token != self.client.bearer_token:
                    return  # Stale 401 from a superseded token; ignore
                self.storage.clear_auth()
                self.client.bearer_token = None
                self._etag = None
                self.push_to_js(
                    "social:unregistered",
                    {
                        "reason": "Session expired or server was reset. Create a trainer profile to reconnect."
                    },
                )
                return
            if exc.status == 0:
                self.push_to_js(
                    "social:offline",
                    {"message": exc.message, "base_url": self.client.base_url},
                )
                return
            self.push_to_js("social:error", {"message": exc.message})
            return
        self.push_to_js("social:error", {"message": str(exc)})

    def _require_auth(self) -> bool:
        if self.client.bearer_token:
            return True
        self.push_to_js("social:unregistered", {})
        return False

    def _on_bridge_cmd(self, cmd: str) -> Any:
        if not cmd.startswith("social:"):
            return None
        action, _, raw_arg = cmd.removeprefix("social:").partition(":")
        arg = json.loads(raw_arg) if raw_arg else {}

        if action == "ready":
            self._on_theme_changed()
            if not self.client.bearer_token:
                self.push_to_js("social:unregistered", {})
            else:
                cached = self.storage.get_cached_state()
                if cached:
                    self._update_badge(cached)
                    self._run_async(
                        lambda: self._with_sprites(cached),
                        on_success=lambda hydrated: self.push_to_js("social:state", hydrated),
                    )
                self.refresh_state()
        elif action == "collapse":
            self.toggle_collapse()
        elif action == "refresh":
            if self._require_auth():
                self.refresh_state(force=True)
        elif action == "register":
            self._run_async(
                lambda: self.client.register(arg["display_name"]),
                on_success=self._on_registered,
            )
        elif action == "update_profile":
            if self._require_auth():
                self._run_async(
                    lambda: self.client.update_profile(
                        display_name=arg.get("display_name"),
                        trainer_sprite=arg.get("trainer_sprite"),
                        buddy_pokemon=arg.get("buddy_pokemon"),
                    ),
                    on_success=lambda _: self.refresh_state(force=True),
                )
        elif action == "create_invite":
            if self._require_auth():
                self._run_async(
                    lambda: self.client.create_invite(),
                    on_success=lambda res: self.push_to_js("social:invite", res),
                )
        elif action == "redeem_invite":
            if self._require_auth():
                self._run_async(
                    lambda: self.client.redeem_invite(arg["invite_code"].strip().upper()),
                    on_success=lambda _: (
                        self.push_to_js("social:toast", {"message": "Friend added!"}),
                        self.refresh_state(force=True),
                    ),
                )
        elif action == "remove_friend":
            if self._require_auth():
                self._run_async(
                    lambda: self.client.remove_friend(arg["friend_id"]),
                    on_success=lambda _: self.refresh_state(force=True),
                )
        elif action == "send_gift":
            if self._require_auth():
                self._run_async(
                    lambda: self.client.send_gift(arg["recipient_id"]),
                    on_success=lambda res: (
                        self.push_to_js("social:gift_sent", res),
                        self.refresh_state(force=True),
                    ),
                )
        elif action in ("claim_gifts", "claim_hyper", "claim_lucky"):
            if self.on_rewards_claimed is None:
                self.push_to_js(
                    "social:error",
                    {"message": "Reward claiming is disabled until local inventory sync is connected."},
                )
                return True
            if self._require_auth():
                fn_map = {
                    "claim_gifts": (self.client.claim_gifts, self._on_gifts_claimed),
                    "claim_hyper": (self.client.claim_hyper_rewards, self._on_bonus_claimed),
                    "claim_lucky": (self.client.claim_lucky_rewards, self._on_bonus_claimed),
                }
                req_fn, success_fn = fn_map[action]
                self._run_async(req_fn, on_success=success_fn)
        elif action == "copy":
            text = str(arg.get("text") or "")
            label = str(arg.get("label") or "Copied")
            if text:
                cb = QApplication.clipboard()
                if cb is not None:
                    cb.setText(text)
                    self.push_to_js("social:toast", {"message": label})
                else:
                    self.push_to_js("social:error", {"message": "Clipboard unavailable"})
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
                # Try catch not that clean I know I know...
                # temp tho
                try:
                    self.storage.save_state_cache(new_etag, raw_state)
                except OSError:
                    pass
                self._update_badge(raw_state)
                self.push_to_js("social:state", hydrated)

        self._run_async(op, on_success=on_success)

    def _run_async(
        self, fn: Callable[[], Any], on_success: Callable[[Any], None]
    ) -> None:
        QueryOp(
            parent=mw,
            op=lambda _col: fn(),
            success=on_success,
        ).failure(self._push_error).without_collection().run_in_background()


def teardown_social_sidebar(services: Any) -> None:
    """Reload-safe cleanup so Ctrl+Shift+R never stacks duplicate overlays."""
    old: SocialSidebarDock | None = getattr(services, "_social_sidebar_dock", None)
    if old is not None:
        try:
            old.teardown()
        except Exception:
            pass
        services._social_sidebar_dock = None


def mount_social_sidebar(
    services: Any,
    addon_dir: Path,
    user_path: Path,
    addon_pkg: str,
    on_rewards_claimed: Callable[[list[dict[str, Any]]], None] | None = None,
    *,
    social_env: Literal["prod", "dev"] | None = None,
) -> SocialSidebarDock:
    teardown_social_sidebar(services)
    base_url, client_header = resolve_social_config(env=social_env)
    storage = SocialStorage(user_path, base_url=base_url)
    client = SocialClient(
        base_url=base_url,
        client_header=client_header,
        bearer_token=storage.bearer_token,
    )
    dock = SocialSidebarDock(
        client=client,
        storage=storage,
        addon_pkg=addon_pkg,
        addon_dir=addon_dir,
        user_path=user_path,
        on_rewards_claimed=on_rewards_claimed,
    )
    services._social_sidebar_dock = dock
    return dock
