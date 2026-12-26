"""The red strip above the grading buttons while the save is out of sync.

It is a native widget because it has to show even when the battle graphics are off.
"""

from aqt.qt import QColor, QFontMetrics, QPainter, QSizePolicy, Qt, QWidget

from ..pixel_theme import colors
from .pixel_qt import pixel_font

TITLE = "Out of sync"
TIP = "What you do here from now on is lost if you pick the other save."
HEIGHT, GAP, EDGE = 32, 10, 12


class SyncWarning(QWidget):
    """Stays until the saves match. It never takes the focus from the card."""

    def __init__(self, parent=None, on_click=None):
        super().__init__(parent)
        self._on_click = on_click
        self._hint = ""
        self.setFixedHeight(HEIGHT)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(TIP)
        self.setAccessibleDescription(TIP)

    def set_hint(self, hint):
        """What the player can do about it, such as "Choose which save to keep"."""
        self._hint = hint
        self.setAccessibleName(f"{TITLE}. {hint}.")
        self.update()

    def enterEvent(self, event):
        self.update()

    def leaveEvent(self, event):
        self.update()

    def mousePressEvent(self, event):
        event.accept()

    def mouseReleaseEvent(self, event):
        event.accept()
        if (
            event.button() == Qt.MouseButton.LeftButton
            and self.rect().contains(event.position().toPoint())
            and self._on_click is not None
        ):
            self._on_click()

    def paintEvent(self, event):
        painter = QPainter(self)
        # White is only readable on the red of the light palette, so both themes use it.
        red = QColor(colors(False)["danger"])
        painter.fillRect(self.rect(), red.lighter(118) if self.underMouse() else red)
        painter.setPen(QColor(colors(False)["type-paper"]))
        parts = [(TITLE, pixel_font(14, True)), (self._hint, pixel_font(14))]
        widths = [QFontMetrics(font).horizontalAdvance(text) for text, font in parts]
        if sum(widths) + GAP > self.width() - 2 * EDGE:
            del parts[1], widths[1]  # A narrow window has the rest in the tip.
        x = (self.width() - sum(widths) - GAP * (len(parts) - 1)) // 2
        for (text, font), width in zip(parts, widths):
            painter.setFont(font)
            painter.drawText(
                x,
                0,
                width + 2,
                self.height(),
                int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft),
                text,
            )
            x += width + GAP
