"""Animated sprites that play from memory."""

from pathlib import Path

from PyQt6.QtCore import QBuffer, QIODevice
from PyQt6.QtGui import QMovie


class Animation(QMovie):
    """A GIF whose file does not stay open while it plays, or after.

    Windows can't delete an open file, and an update replaces the sprites that ship
    with the add-on. One that the PC had shown made the update fail.
    """

    def __init__(self, path, parent=None):
        super().__init__(parent)
        self._data = QBuffer(self)
        try:
            self._data.setData(Path(path).read_bytes())
        except OSError:
            return  # Nothing to play, as with a missing file.
        self._data.open(QIODevice.OpenModeFlag.ReadOnly)
        self.setDevice(self._data)

    def start(self):
        # Qt would look for the format where the stopped one had been read to, so an
        # animation that was hidden and shown again would stand still.
        if self.state() == QMovie.MovieState.NotRunning and self._data.isOpen():
            self._data.seek(0)
            self.setDevice(self._data)
        super().start()
