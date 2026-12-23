"""Shared parts of the small windows and messages that open over a card.

They look like part of Anki: its window color and the round buttons that it has below a
card, with the pixel UI's font, cursor and colors on top. Don't add frames or dark boxes.
They follow Anki's theme, not the Color theme setting.
"""

from functools import lru_cache
from pathlib import Path

from PyQt6.QtCore import QEvent, QPointF, QRect, QRectF, QSize, Qt
from PyQt6.QtGui import (
    QAction,
    QColor,
    QFont,
    QFontDatabase,
    QFontMetrics,
    QIcon,
    QPainter,
    QPen,
    QPixmap,
    QRegion,
    qGray,
)
from PyQt6.QtWidgets import (
    QApplication,
    QDialog,
    QLabel,
    QLineEdit,
    QPushButton,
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


def is_dark(color):
    return qGray(color.rgb()) < 128


def window_color():
    """Anki's window color. A theme add-on can make it dark in light mode, or the
    reverse. Then the text can't be read on it, so use Anki's usual color."""
    color, dark = QApplication.palette().window().color(), night_mode()
    if is_dark(color) != dark:
        color = QColor("#2c2c2c" if dark else "#f5f5f5")
    return color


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


def keep_size(label, size):
    """Keep out the font size and the padding of an add-on's style sheet for all of
    Anki. The rows and columns here have fixed sizes."""
    label.setStyleSheet(f"font-size: {size}px; padding: 0;")


def pixel_label(text="", size=14, color="text-main", bold=False):
    """One piece of plain text for a ``PixelDialog``. ``color`` is a color's name."""
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setFont(pixel_font(size, bold))
    keep_size(label, size)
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
        size = 13 if self._height(text) <= self.room else 11
        self.setFont(pixel_font(size))
        keep_size(self, size)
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


class RoundButton(QPushButton):
    """A button like the ones that Anki has below a card. "−" and "+" are circles.

    Anki's windows have square ones, and the system's look different again, so it
    paints itself.
    """

    HEIGHT = 26
    # Anki's fill, under the pointer, pressed, border and text, light and dark.
    COLORS = (
        ("#ffffff", "#f4f4f4", "#e4e4e4", "#c4c4c4", "#020202"),
        ("#606060", "#6c6c6c", "#505050", "#202020", "#eeeeee"),
    )
    FOCUS = "#3b82f6"  # In both themes

    def __init__(self, text):
        super().__init__(text)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        # The Mac would add a square ring around the round one.
        self.setAttribute(Qt.WidgetAttribute.WA_MacShowFocusRect, False)

    def sizeHint(self):
        width = self.HEIGHT
        if self.text() not in ("−", "+"):
            width = self.fontMetrics().horizontalAdvance(self.text()) + 32
        return QSize(width + 2, self.HEIGHT + 3)  # And room for the shadow

    minimumSizeHint = sizeHint

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        fill, hover, pressed, border, ink = self.COLORS[night_mode()]
        if self.isDown():
            fill = pressed
        elif self.underMouse() and self.isEnabled():
            fill = hover
        if not self.isEnabled():
            painter.setOpacity(0.45)
        round_ = self.HEIGHT / 2
        shape = QRectF(1.5, 1.5, self.width() - 3, self.HEIGHT - 1)
        painter.setPen(Qt.PenStyle.NoPen)
        if self.isEnabled():
            painter.setBrush(QColor(20, 20, 20, 24))
            painter.drawRoundedRect(shape.translated(0, 1.5), round_, round_)
        # Return presses the default button.
        edge = self.FOCUS if self.isDefault() or self.hasFocus() else border
        painter.setPen(QPen(QColor(edge), 2 if self.hasFocus() else 1))
        painter.setBrush(QColor(fill))
        painter.drawRoundedRect(shape, round_, round_)
        if self.text() in ("−", "+"):
            # Drawn, because a font puts them off the middle.
            painter.setPen(QPen(QColor(ink), 1.5))
            center = shape.center()
            painter.drawLine(center - QPointF(4, 0), center + QPointF(4, 0))
            if self.text() == "+":
                painter.drawLine(center - QPointF(0, 4), center + QPointF(0, 4))
            return
        painter.setPen(QColor(ink))
        painter.drawText(shape, Qt.AlignmentFlag.AlignCenter, self.text())


GRAY = "#8a8a8a"  # For icons, in both themes


def _clear_icon():
    """A round gray cross. Qt's own is a hard black."""
    picture = QPixmap(64, 64)
    picture.fill(Qt.GlobalColor.transparent)
    painter = QPainter(picture)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(4, 4)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(GRAY))
    painter.drawEllipse(QRectF(1.5, 1.5, 13, 13))
    painter.setPen(QPen(Qt.GlobalColor.white, 1.4, cap=Qt.PenCapStyle.RoundCap))
    painter.drawLine(QPointF(5.8, 5.8), QPointF(10.2, 10.2))
    painter.drawLine(QPointF(10.2, 5.8), QPointF(5.8, 10.2))
    painter.end()
    return QIcon(picture)


class SearchField(QLineEdit):
    """A round field with a magnifier. ``PixelDialog`` gives it the buttons' colors."""

    HEIGHT = 32
    ICON, SIZE = 11, 11  # Where the magnifier is
    TEXT = ICON + SIZE + 7 - 3  # Qt adds the border and 2 pixels

    def __init__(self, hint):
        super().__init__()
        self.setPlaceholderText(hint)
        self.setAccessibleName(hint)
        self.setFixedHeight(self.HEIGHT)
        self.setAttribute(Qt.WidgetAttribute.WA_MacShowFocusRect, False)
        self.setClearButtonEnabled(True)
        clear = self.findChild(QAction, "_q_qlineeditclearaction")
        if clear is not None:
            clear.setIcon(_clear_icon())

    def paintEvent(self, event):
        # An icon that Qt places is too far from the text, and not equally far on
        # every system.
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.translate(self.ICON, (self.HEIGHT - self.SIZE) / 2)
        painter.setPen(QPen(QColor(GRAY), 1.6, cap=Qt.PenCapStyle.RoundCap))
        painter.drawEllipse(QRectF(0.8, 0.8, 7.6, 7.6))
        painter.drawLine(QPointF(7.4, 7.4), QPointF(10.2, 10.2))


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
        sheet = (
            f"QDialog {{ background: {window_color().name()}; }}"
            f"QLabel {{ font-family: '{FONT}'; color: {palette['text-main']};"
            " background: transparent; }"
        )
        for ink in ("text-bright", "text-muted"):
            sheet += f"QLabel[ink='{ink}'] {{ color: {palette[ink]}; }}"
        fill, border, focused = (
            ("#3a3a3a", "#202020", "#6c6c6c")
            if night_mode()
            else ("#ffffff", "#c4c4c4", "#999999")
        )
        sheet += (
            f"QLineEdit {{ font-family: '{FONT}'; font-size: 14px;"
            f" padding: 0 8px 0 {SearchField.TEXT}px;"
            f" color: {palette['text-bright']}; background: {fill};"
            f" border: 1px solid {border}; border-radius: {SearchField.HEIGHT // 2}px; }}"
            f"QLineEdit:focus {{ border: 1px solid {focused}; }}"
        )
        if sheet != self._sheet:
            self._sheet = sheet
            self.setStyleSheet(sheet)

    def changeEvent(self, event):
        # Anki changes the application's palette when its theme changes.
        if event.type() in (QEvent.Type.PaletteChange, QEvent.Type.StyleChange):
            self._paint()
        super().changeEvent(event)
