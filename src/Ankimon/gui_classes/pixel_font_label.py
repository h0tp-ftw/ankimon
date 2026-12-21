"""A QLabel for the addon's pixel fonts that can draw brackets.

Early GameBoy, the pixel font for every language but Japanese (1), draws
game icons where the bracket characters should be ("[" is a Poke Ball, "("
a clock, "|" the Nintendo logo...) and has no real bracket anywhere in it.
PKMN Western has proper ones, so PixelFontLabel draws each bracket in PKMN
Western and everything else in Early GameBoy.

Qt rich text could mix the two fonts, but it cannot draw the underline
right: it puts one underline under the whole line at the lowest position
any of the line's fonts asks for, and PKMN Western's lies below the label.
So this label paints the text itself, on one shared baseline, and draws a
single underline where Qt draws Early GameBoy's own.
"""

import math

from PyQt6.QtCore import QPointF, QRectF, QSize, Qt
from PyQt6.QtGui import QFontMetricsF, QPainter
from PyQt6.QtWidgets import QFrame, QLabel

from ..resources import font_path
from ..utils import load_custom_font

_EARLY_GAMEBOY_BRACKETS = "()[]"


def _split_brackets(text):
    """Split text into runs, each bracket a run of its own."""
    runs, current = [], ""
    for ch in text:
        if ch in _EARLY_GAMEBOY_BRACKETS:
            if current:
                runs.append(current)
            runs.append(ch)
            current = ""
        else:
            current += ch
    if current:
        runs.append(current)
    return runs


class PixelFontLabel(QLabel):
    """A label in the font load_custom_font(font_size, language) picks.

    When that font is Early GameBoy and the text has a bracket, the label
    paints the text itself (see the module docstring). Otherwise it is an
    ordinary QLabel with that font."""

    def __init__(self, text, font_size, language, underline=False, parent=None):
        super().__init__(parent)
        self._underline = underline
        font = load_custom_font(font_size, language)
        self._runs = None
        if (
            language != 1
            and (font_path / "pkmn_w.ttf").exists()
            and any(ch in _EARLY_GAMEBOY_BRACKETS for ch in text)
        ):
            # The size PKMN Western is drawn at beside Early GameBoy
            # elsewhere for the same requested size.
            bracket_font = load_custom_font(font_size, 1)
            self._runs = [
                (run, bracket_font if run in _EARLY_GAMEBOY_BRACKETS else font)
                for run in _split_brackets(text)
            ]
            self._base_font = font
        else:
            font.setUnderline(underline)
        self.setFont(font)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setText(text)

    def _text_metrics(self):
        """The runs' visible width, ascent and descent, and the blank space
        (lead) before the first one's ink.

        PKMN Western draws "[" and "(" at the right of their cell and "]"
        and ")" at the left, so a bracket at either end of the text would
        leave empty space that the underline and the centering would count.
        That space is trimmed."""
        width = ascent = descent = 0.0
        for run, font in self._runs:
            metrics = QFontMetricsF(font)
            width += metrics.horizontalAdvance(run)
            ascent = max(ascent, metrics.ascent())
            descent = max(descent, metrics.descent())
        lead = trail = 0.0
        first_run, first_font = self._runs[0]
        if first_run in _EARLY_GAMEBOY_BRACKETS:
            lead = max(0.0, QFontMetricsF(first_font).leftBearing(first_run))
        last_run, last_font = self._runs[-1]
        if last_run in _EARLY_GAMEBOY_BRACKETS:
            trail = max(0.0, QFontMetricsF(last_font).rightBearing(last_run))
        return width - lead - trail, math.ceil(ascent), math.ceil(descent), lead

    def sizeHint(self):
        if self._runs is None:
            return super().sizeHint()
        width, ascent, descent, _lead = self._text_metrics()
        margins = self.contentsMargins()
        return QSize(
            math.ceil(width) + 2 * self.margin() + margins.left() + margins.right(),
            ascent + descent + 2 * self.margin() + margins.top() + margins.bottom(),
        )

    def minimumSizeHint(self):
        if self._runs is None:
            return super().minimumSizeHint()
        return self.sizeHint()

    def paintEvent(self, event):
        if self._runs is None:
            super().paintEvent(event)
            return
        # The frame and stylesheet background, without QLabel's own text.
        QFrame.paintEvent(self, event)
        width, ascent, descent, lead = self._text_metrics()
        rect = self.contentsRect().adjusted(
            self.margin(), self.margin(), -self.margin(), -self.margin()
        )
        align = self.alignment()
        if align & Qt.AlignmentFlag.AlignHCenter:
            x = rect.left() + (rect.width() - width) / 2
        elif align & Qt.AlignmentFlag.AlignRight:
            x = rect.right() + 1 - width
        else:
            x = rect.left()
        if align & Qt.AlignmentFlag.AlignTop:
            top = rect.top()
        elif align & Qt.AlignmentFlag.AlignBottom:
            top = rect.bottom() + 1 - (ascent + descent)
        else:
            top = rect.top() + (rect.height() - (ascent + descent)) // 2
        x = round(x)
        baseline = top + ascent

        painter = QPainter(self)
        color = self.palette().color(self.foregroundRole())
        painter.setPen(color)
        pen_x = x - lead
        for run, font in self._runs:
            painter.setFont(font)
            painter.drawText(QPointF(pen_x, baseline), run)
            pen_x += QFontMetricsF(font).horizontalAdvance(run)
        if self._underline:
            metrics = QFontMetricsF(self._base_font)
            # 1px below the baseline, with a clear row above it. That is
            # where the name's underline always sat: Early GameBoy's own
            # position is on the letters' bottom row, but the gender sign
            # comes from a fallback font, whose lower underline Qt used for
            # the whole line. The end is floored, as Qt does.
            painter.fillRect(
                QRectF(
                    x,
                    baseline + 1,
                    math.floor(x + width) - x,
                    max(1.0, metrics.lineWidth()),
                ),
                color,
            )
        painter.end()
