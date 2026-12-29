"""The ``notice`` bridge: what the notice page can do.

This window is not part of the shared web shell, so it registers only this
one bridge (see ``channel_policy.SCREEN_BRIDGE_NAMES``). The page shows one
notice and may only dismiss itself through :meth:`close`.
"""

from PyQt6.QtCore import QObject, pyqtSlot


class MonthlyNoticeBridge(QObject):
    """Everything the page can do: report readiness and size, dismiss."""

    def __init__(self, window):
        super().__init__()
        self._w = window

    @pyqtSlot()
    def ready(self):
        self._w.page_ready()

    @pyqtSlot(int, int)
    def fit(self, width, height):
        self._w.fit(width, height)

    @pyqtSlot()
    def close(self):
        """The page's one button: dismiss the notice."""
        self._w.close_notice()
