"""The ``friends`` WebChannel bridge: async HTTP off the Qt GUI thread.

Pure HTTP + PoW work runs in a daemon worker thread, then marshals results back
onto the Qt main thread via a ``pyqtSignal`` so all SQLite, Settings, reward,
and WebView updates stay strictly on the GUI thread.
"""

from __future__ import annotations

import threading
from typing import Any, Callable

from PyQt6.QtCore import QObject, pyqtSignal, pyqtSlot
from PyQt6.QtWidgets import QApplication

from ..utils import is_alive
from .friends_client import FriendsApiError
from .friends_data import _DISPLAY_NAME_RE


class FriendsBridge(QObject):
    """Bridge exposed as ``friends`` on the Friends Web Shell screen."""

    _task_finished = pyqtSignal(str, bool, object)

    def __init__(self, window):
        super().__init__(window)
        self._w = window
        self._data = window.friends_data
        self._pending_callbacks: dict[str, Callable[[bool, Any], dict[str, Any]]] = {}
        self._seq = 0
        self._task_finished.connect(self._on_task_finished)

    def _dispatch(
        self,
        action: str,
        worker: Callable[[], Any],
        on_main: Callable[[bool, Any], dict[str, Any]],
    ) -> dict[str, Any]:
        self._seq += 1
        token = f"{action}:{self._seq}"
        self._pending_callbacks[token] = on_main

        def _safe_emit(ok: bool, res: Any) -> None:
            if not is_alive(self):
                return
            try:
                self._task_finished.emit(token, ok, res)
            except RuntimeError:
                pass

        def run():
            try:
                result = worker()
                _safe_emit(True, result)
            except FriendsApiError as exc:
                _safe_emit(False, exc)
            except Exception as exc:
                _safe_emit(False, FriendsApiError(0, f"Unexpected error: {exc}"))

        threading.Thread(target=run, daemon=True, name=f"ankimon-friends-{action}").start()
        return {"pending": True, "action": action}

    @pyqtSlot(str, bool, object)
    def _on_task_finished(self, token: str, ok: bool, result: Any):
        callback = self._pending_callbacks.pop(token, None)
        if callback is None or not is_alive(self._w):
            return
        action = token.split(":", 1)[0]
        try:
            payload = callback(ok, result)
        except Exception as exc:
            payload = self._data.snapshot(error=f"Unexpected error: {exc}")
        payload["action"] = action
        self._w.push_friends_data(payload)

    # ------------------------------------------------------------------
    # Synchronous local slots
    # ------------------------------------------------------------------
    @pyqtSlot(result="QVariant")
    def getCachedState(self):
        return self._data.snapshot()

    @pyqtSlot(str, str, result="QVariant")
    def saveConnection(self, api_url: str, client_header: str):
        payload = self._data.save_connection(api_url, client_header)
        payload["action"] = "save_connection"
        return payload

    @pyqtSlot(result="QVariant")
    def resetLocalAccount(self):
        payload = self._data.reset_local_account()
        payload["action"] = "reset_account"
        return payload

    @pyqtSlot(str, result="QVariant")
    def copyText(self, text: str):
        cleaned = str(text or "").strip()
        if not cleaned:
            return {"ok": False, "message": "Nothing to copy."}
        app = QApplication.instance()
        if app is not None:
            app.clipboard().setText(cleaned)
        return {"ok": True, "message": f"Copied {cleaned}."}

    # ------------------------------------------------------------------
    # Async network slots (return immediately; push result via JS)
    # ------------------------------------------------------------------
    @pyqtSlot(bool, result="QVariant")
    def syncState(self, force: bool = False):
        if not self._data.snapshot()["registered"]:
            return self._data.snapshot()
        try:
            ctx = self._data.request_context(force=bool(force))
        except FriendsApiError as exc:
            return self._data.snapshot(error=exc.message)

        client = self._data.build_client(ctx["api_url"], ctx["client_header"])
        token = ctx["token"]
        etag = ctx["etag"]
        pending_profile = ctx.get("pending_profile")

        def worker():
            synced_profile = None
            req_etag = etag
            if pending_profile:
                try:
                    client.update_profile(token, **pending_profile)
                    synced_profile = pending_profile
                    req_etag = None
                except FriendsApiError:
                    pass
            res = client.get_social_state(token, if_none_match=req_etag)
            return res, synced_profile

        def on_main(ok: bool, result: Any):
            if not ok:
                return self._data.snapshot(error=result.message)
            res, synced_profile = result
            return self._data.apply_sync(res, synced_profile=synced_profile)

        return self._dispatch("sync", worker, on_main)

    @pyqtSlot(str, str, str, result="QVariant")
    def registerTrainer(self, display_name: str, api_url: str, client_header: str):
        cleaned_name = (display_name or "").strip()
        if not _DISPLAY_NAME_RE.match(cleaned_name):
            return self._data.snapshot(
                error="Display name must be 2–24 characters using letters, numbers, spaces, '_' or '-'."
            )
        try:
            ctx = self._data.request_context(
                api_url=api_url, client_header=client_header, force=True
            )
        except FriendsApiError as exc:
            return self._data.snapshot(error=exc.message)

        client = self._data.build_client(ctx["api_url"], ctx["client_header"])
        local_profile = ctx.get("local_profile") or {}

        def worker():
            reg = client.register(cleaned_name)
            token = str(reg["bearer_token"])
            synced_profile = None
            if local_profile:
                try:
                    client.update_profile(token, **local_profile)
                    synced_profile = local_profile
                except FriendsApiError:
                    pass
            initial_sync = client.get_social_state(token)
            return reg, initial_sync, synced_profile

        def on_main(ok: bool, result: Any):
            if not ok:
                return self._data.snapshot(error=result.message)
            reg, initial_sync, synced_profile = result
            return self._data.apply_register(
                reg,
                api_url=ctx["api_url"],
                client_header=ctx["client_header"],
                initial_sync=initial_sync,
                synced_profile=synced_profile,
            )

        return self._dispatch("register", worker, on_main)

    @pyqtSlot(str, result="QVariant")
    def updateProfile(self, display_name: str):
        cleaned = (display_name or "").strip()
        if cleaned and not _DISPLAY_NAME_RE.match(cleaned):
            return self._data.snapshot(
                error="Display name must be 2–24 characters using letters, numbers, spaces, '_' or '-'."
            )
        try:
            ctx = self._data.request_context(force=True)
        except FriendsApiError as exc:
            return self._data.snapshot(error=exc.message)
        if not ctx["token"]:
            return self._data.snapshot(error="Register your Friends profile first.")

        client = self._data.build_client(ctx["api_url"], ctx["client_header"])
        token = ctx["token"]
        local_profile = ctx.get("local_profile") or {}
        kwargs = dict(local_profile)
        if cleaned:
            kwargs["display_name"] = cleaned
        if not kwargs:
            return self._data.snapshot(message="Profile is already up to date.")

        def worker():
            prof = client.update_profile(token, **kwargs)
            sync_result = client.get_social_state(token)
            return prof, sync_result

        def on_main(ok: bool, result: Any):
            if not ok:
                return self._data.snapshot(error=result.message)
            prof, sync_result = result
            return self._data.apply_profile_update(
                prof, sync_result, synced_profile=local_profile or None
            )

        return self._dispatch("update_profile", worker, on_main)

    @pyqtSlot(result="QVariant")
    def createInvite(self):
        try:
            ctx = self._data.request_context()
        except FriendsApiError as exc:
            return self._data.snapshot(error=exc.message)
        if not ctx["token"]:
            return self._data.snapshot(error="Register your Friends profile first.")

        client = self._data.build_client(ctx["api_url"], ctx["client_header"])
        token = ctx["token"]

        def worker():
            return client.create_invite(token)

        def on_main(ok: bool, result: Any):
            if not ok:
                return self._data.snapshot(error=result.message)
            return self._data.apply_create_invite(result)

        return self._dispatch("create_invite", worker, on_main)

    @pyqtSlot(str, result="QVariant")
    def redeemInvite(self, invite_code: str):
        try:
            ctx = self._data.request_context(force=True)
        except FriendsApiError as exc:
            return self._data.snapshot(error=exc.message)
        if not ctx["token"]:
            return self._data.snapshot(error="Register your Friends profile first.")

        client = self._data.build_client(ctx["api_url"], ctx["client_header"])
        token = ctx["token"]
        code = (invite_code or "").strip().upper()

        def worker():
            client.redeem_invite(token, code)
            return client.get_social_state(token)

        def on_main(ok: bool, result: Any):
            if not ok:
                return self._data.snapshot(error=result.message)
            return self._data.apply_sync(result, message="Friend added!")

        return self._dispatch("redeem_invite", worker, on_main)

    @pyqtSlot(str, result="QVariant")
    def removeFriend(self, friend_id: str):
        try:
            ctx = self._data.request_context(force=True)
        except FriendsApiError as exc:
            return self._data.snapshot(error=exc.message)
        if not ctx["token"]:
            return self._data.snapshot(error="Register your Friends profile first.")

        client = self._data.build_client(ctx["api_url"], ctx["client_header"])
        token = ctx["token"]

        def worker():
            client.remove_friend(token, friend_id)
            return client.get_social_state(token)

        def on_main(ok: bool, result: Any):
            if not ok:
                return self._data.snapshot(error=result.message)
            return self._data.apply_sync(result, message="Friend removed.")

        return self._dispatch("remove_friend", worker, on_main)

    @pyqtSlot(str, result="QVariant")
    def sendGift(self, recipient_id: str):
        try:
            ctx = self._data.request_context(force=True)
        except FriendsApiError as exc:
            return self._data.snapshot(error=exc.message)
        if not ctx["token"]:
            return self._data.snapshot(error="Register your Friends profile first.")

        client = self._data.build_client(ctx["api_url"], ctx["client_header"])
        token = ctx["token"]

        def worker():
            res = client.send_gift(token, recipient_id)
            sync_result = client.get_social_state(token)
            return res, sync_result

        def on_main(ok: bool, result: Any):
            if not ok:
                if getattr(result, "status", 0) == 409 and "already sent" in result.message.lower():
                    self._data._record_sent_today(recipient_id)
                return self._data.snapshot(error=result.message)
            res, sync_result = result
            return self._data.apply_send_gift(recipient_id, res, sync_result)

        return self._dispatch("send_gift", worker, on_main)

    @pyqtSlot(result="QVariant")
    def claimGifts(self):
        try:
            ctx = self._data.request_context(force=True)
        except FriendsApiError as exc:
            return self._data.snapshot(error=exc.message)
        if not ctx["token"]:
            return self._data.snapshot(error="Register your Friends profile first.")

        client = self._data.build_client(ctx["api_url"], ctx["client_header"])
        token = ctx["token"]

        def worker():
            res = client.claim_gifts(token)
            sync_result = client.get_social_state(token)
            return res, sync_result

        def on_main(ok: bool, result: Any):
            if not ok:
                return self._data.snapshot(error=result.message)
            res, sync_result = result
            return self._data.apply_claim_gifts(res, sync_result)

        return self._dispatch("claim_gifts", worker, on_main)

    @pyqtSlot(result="QVariant")
    def claimHyperRewards(self):
        try:
            ctx = self._data.request_context(force=True)
        except FriendsApiError as exc:
            return self._data.snapshot(error=exc.message)
        if not ctx["token"]:
            return self._data.snapshot(error="Register your Friends profile first.")

        client = self._data.build_client(ctx["api_url"], ctx["client_header"])
        token = ctx["token"]

        def worker():
            res = client.claim_hyper_rewards(token)
            sync_result = client.get_social_state(token)
            return res, sync_result

        def on_main(ok: bool, result: Any):
            if not ok:
                return self._data.snapshot(error=result.message)
            res, sync_result = result
            return self._data.apply_claim_hyper_rewards(res, sync_result)

        return self._dispatch("claim_hyper", worker, on_main)

    @pyqtSlot(result="QVariant")
    def claimLuckyRewards(self):
        try:
            ctx = self._data.request_context(force=True)
        except FriendsApiError as exc:
            return self._data.snapshot(error=exc.message)
        if not ctx["token"]:
            return self._data.snapshot(error="Register your Friends profile first.")

        client = self._data.build_client(ctx["api_url"], ctx["client_header"])
        token = ctx["token"]

        def worker():
            res = client.claim_lucky_rewards(token)
            sync_result = client.get_social_state(token)
            return res, sync_result

        def on_main(ok: bool, result: Any):
            if not ok:
                return self._data.snapshot(error=result.message)
            res, sync_result = result
            return self._data.apply_claim_lucky_rewards(res, sync_result)

        return self._dispatch("claim_lucky", worker, on_main)
