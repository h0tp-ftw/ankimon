"""The ``announcement`` bridge: what the announcement page can do.

This window is not part of the shared web shell, so it registers only this
one bridge (see ``channel_policy.SCREEN_BRIDGE_NAMES``). The page never
decides anything: it shows the offer it was given, and its Accept and
Reject confirmations are the ones that may answer through :meth:`decide`.
"""

from PyQt6.QtCore import QObject, QUrl, pyqtSlot
from PyQt6.QtGui import QDesktopServices

from ..monthly_challenge_window.monthly_challenge import DISCORD_URL


class MonthlyAnnouncementBridge(QObject):
    """Everything the page can do: report readiness and size, answer."""

    def __init__(self, window):
        super().__init__()
        self._w = window

    @pyqtSlot()
    def ready(self):
        self._w.page_ready()

    @pyqtSlot(int, int)
    def fit(self, width, height):
        self._w.fit(width, height)

    @pyqtSlot(str)
    def decide(self, choice):
        """One of "accept" or "reject", from the page's own confirmation.

        The window checks the decision against what the offer allows, so a
        stale page cannot answer twice.
        """
        self._w.decide(str(choice))

    @pyqtSlot(result="QVariant")
    def openDiscord(self):
        """Where the offer is talked about. The page only says when."""
        if QDesktopServices.openUrl(QUrl(DISCORD_URL)):
            return {"ok": True}
        address = DISCORD_URL.removeprefix("https://")
        return {"ok": False, "message": f"Your browser didn't open. Go to {address}"}
