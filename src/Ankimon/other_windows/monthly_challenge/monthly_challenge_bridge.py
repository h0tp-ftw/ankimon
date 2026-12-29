"""The ``monthly`` bridge: what the Monthly Challenge page can ask for and do.

This window is not part of the shared web shell, so it registers only this
one bridge (see ``channel_policy.SCREEN_BRIDGE_NAMES``). The page never
decides anything: it shows the payload it was given, and its Accept and
Reject pop-ups are the ones that may answer through :meth:`decide`.
"""

from PyQt6.QtCore import QObject, QUrl, pyqtSlot
from PyQt6.QtGui import QDesktopServices

from .monthly_challenge import DISCORD_URL


class MonthlyChallengeBridge(QObject):
    """Everything the page can do: report readiness and size, answer, close."""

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

        The window checks the decision against what the challenge allows, so
        a stale page cannot accept an owned reward or reject a missing one.
        """
        self._w.decide(str(choice))

    @pyqtSlot()
    def close(self):
        """The page's Close button: leave the window without a decision."""
        self._w.close_window()

    @pyqtSlot(str)
    def openStar(self, individual_id):
        """The page's star link: see this Pokémon in the Pokémon PC."""
        self._w.open_star(str(individual_id))

    @pyqtSlot(result="QVariant")
    def openDiscord(self):
        """Where the challenge is talked about. The page only says when."""
        if QDesktopServices.openUrl(QUrl(DISCORD_URL)):
            return {"ok": True}
        address = DISCORD_URL.removeprefix("https://")
        return {"ok": False, "message": f"Your browser didn't open. Go to {address}"}
