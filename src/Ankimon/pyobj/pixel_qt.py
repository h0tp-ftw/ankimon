"""Shared parts of the small windows and messages that open over a card.

They look like part of Anki: its window color, its buttons and its search field, with
the pixel UI's font, cursor and colors on top. Don't add frames or dark boxes. They
follow Anki's theme, not the Color theme setting.
"""

from functools import lru_cache
from pathlib import Path

from PyQt6.QtCore import QEvent, QRect, Qt
from PyQt6.QtGui import (
    QColor,
    QFont,
    QFontDatabase,
    QFontMetrics,
    QIcon,
    QPainter,
    QRegion,
)
from PyQt6.QtWidgets import (
    QDialog,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from ..pixel_theme import FONT, colors
from ..resources import icon_path

_FONTS = Path(__file__).parent.parent / "web" / "fonts"

WIDTH, EDGE = 460, 26  # Of a window, and the space beside what is in it.
GUTTER = 18  # The part of the left edge that belongs to the cursor.


def night_mode():
    """Anki's resolved theme. "Follow system" already takes the system into account."""
    from aqt.theme import theme_manager

    return bool(theme_manager.night_mode)


def theme():
    """The palette that matches Anki now: ``theme()["cursor"]``."""
    return colors(night_mode())


@lru_cache(maxsize=1)
def _load_font():
    # The web pages' variable font can't be used: Qt draws it at its thinnest.
    for weight in ("medium", "bold"):
        QFontDatabase.addApplicationFont(str(_FONTS / f"outfit-latin-{weight}.ttf"))


def pixel_font(size, bold=False):
    """The pixel UI's font. Other scripts fall back to the system's font."""
    _load_font()
    font = QFont()
    font.setFamilies([FONT, *QFont().families()])
    font.setPixelSize(size)
    font.setBold(bold)
    return font


def pixel_label(text="", size=14, color="text-main", bold=False):
    """One piece of plain text for a ``PixelDialog``. ``color`` is a color's name."""
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setFont(pixel_font(size, bold))
    label.setProperty("ink", color)
    return label


def draw_text(painter, rect, text, color, *, size=14, bold=False, right=False):
    """Paint one line in the middle of ``rect``, cut with "…" if it is too long."""
    painter.setFont(pixel_font(size, bold))
    painter.setPen(QColor(theme()[color]))
    side = Qt.AlignmentFlag.AlignRight if right else Qt.AlignmentFlag.AlignLeft
    painter.drawText(
        rect,
        side | Qt.AlignmentFlag.AlignVCenter,
        painter.fontMetrics().elidedText(
            text, Qt.TextElideMode.ElideRight, rect.width()
        ),
    )


def draw_cursor(painter, x, center):
    """Paint the gold cursor. ``x`` is its left edge, ``center`` its middle."""
    for column, half in enumerate((7, 5, 3)):
        painter.fillRect(
            QRect(x + 3 * column, center - half, 3, 2 * half), QColor(theme()["cursor"])
        )


class About(QLabel):
    """What the current row is. It has room for the longest of ``texts``, so that no
    row moves when another one is explained."""

    def __init__(self, texts=()):
        super().__init__()
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setWordWrap(True)
        self.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.setFixedWidth(WIDTH - 2 * EDGE)
        line = QFontMetrics(pixel_font(13)).lineSpacing()
        self.room = min(3 * line, max([line, *map(self._height, texts)]))
        self.setFixedHeight(self.room + 2)

    def _height(self, text):
        return (
            QFontMetrics(pixel_font(13))
            .boundingRect(QRect(0, 0, self.width(), 0), Qt.TextFlag.TextWordWrap, text)
            .height()
        )

    def explain(self, text):
        # The longest texts of the games only fit in a smaller size.
        self.setFont(pixel_font(13 if self._height(text) <= self.room else 11))
        self.setText(text)


class PixelBar(QWidget):
    """An HP bar like the reviewer HUD's: no frame, and what is lost is faint."""

    def __init__(self, value, maximum, parent=None):
        super().__init__(parent)
        self.level = min(1.0, max(0.0, value / max(1, maximum)))
        self.setFixedHeight(8)

    def paintEvent(self, event):
        # Bright in both themes, except for the red of a low bar.
        name, palette = "danger", theme()
        if self.level > 0.25:
            name, palette = "hp" if self.level > 0.5 else "hp-half", colors(True)
        bar = self.rect()
        painter = QPainter(self)
        painter.setClipRegion(  # The corners are stepped.
            QRegion(bar.adjusted(0, 2, 0, -2)) | QRegion(bar.adjusted(2, 0, -2, 0))
        )
        color = QColor(palette[name])
        color.setAlphaF(0.25)
        painter.fillRect(bar, color)
        # A Pokémon that hasn't fainted always has something left.
        bar.setWidth(max(5, round(bar.width() * self.level)) if self.level else 0)
        painter.fillRect(bar, QColor(palette[name]))


class PixelDialog(QDialog):
    """A window over the card, with Anki's own look and the Poké Ball icon."""

    _sheet = ""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowIcon(QIcon(str(icon_path)))
        self.setFixedWidth(WIDTH)
        self._paint()
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(EDGE - GUTTER, 16, EDGE, 14)
        self.body.setSpacing(8)

    def add_block(self, spacing=10):
        """A column that starts where the rows' names do, right of the cursor."""
        block = QVBoxLayout()
        block.setContentsMargins(GUTTER, 0, 0, 0)
        block.setSpacing(spacing)
        self.body.addLayout(block)
        return block

    def _paint(self):
        """Take the colors of Anki's theme."""
        palette = theme()
        # Name the family here: Anki's own style sheet stops a window's font from
        # reaching the labels inside it.
        sheet = f"QLabel {{ font-family: '{FONT}'; color: {palette['text-main']}; }}"
        for ink in ("text-bright", "text-muted"):
            sheet += f"QLabel[ink='{ink}'] {{ color: {palette[ink]}; }}"
        if sheet != self._sheet:
            self._sheet = sheet
            self.setStyleSheet(sheet)

    def changeEvent(self, event):
        # Anki changes the application's palette when its theme changes.
        if event.type() in (QEvent.Type.PaletteChange, QEvent.Type.StyleChange):
            self._paint()
        super().changeEvent(event)
