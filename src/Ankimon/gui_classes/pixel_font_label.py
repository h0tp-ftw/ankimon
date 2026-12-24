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
single 1px underline 1px below that baseline, whatever fonts the text uses.

Text Early GameBoy has no glyph for (Korean and Chinese names, the gender
signs, the shiny star) is drawn in a fallback font, which can be taller.
Each run is measured with QTextLayout, which sees those fallback fonts, as
QLabel's own layout does, so the label is tall enough for them.
"""

import math

from PyQt6.QtCore import QPointF, QRectF, QSize, Qt
from PyQt6.QtGui import QFontMetricsF, QPainter, QTextLayout
from PyQt6.QtWidgets import QFrame, QLabel

from ..resources import font_path
from ..utils import load_custom_font

_EARLY_GAMEBOY_BRACKETS = "()[]"

# Rows between the baseline and the underline. Early GameBoy's own underline
# is on its letters' bottom row; the name's always had a clear row above it.
_UNDERLINE_OFFSET = 1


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


def _layout_line(run, font):
    """The QTextLine of `run` laid out in `font`, fallback fonts included."""
    layout = QTextLayout(run, font)
    layout.beginLayout()
    line = layout.createLine()
    layout.endLayout()
    # The line is only valid while its layout lives.
    return layout, line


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
            self._full_text = text
            self._fonts = (font, bracket_font)
            self._set_runs(text)
            # The size to ask for, also while a shortened text is shown.
            self._full_width = self._width
        else:
            font.setUnderline(underline)
        self.setFont(font)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setText(text)

    def _set_runs(self, text):
        """Paint `text` from now on, each bracket in PKMN Western."""
        font, bracket_font = self._fonts
        self._runs = [
            (run, bracket_font if run in _EARLY_GAMEBOY_BRACKETS else font)
            for run in _split_brackets(text)
        ]
        self._measure()

    def resizeEvent(self, event):
        """Shorten a self-painted text that is wider than the label.

        It is one line and cannot wrap, so it would lose both ends."""
        super().resizeEvent(event)
        if self._runs is None:
            return
        room = self.contentsRect().width() - 2 * self.margin()
        self._set_runs(self._full_text)
        kept = len(self._full_text)
        while self._width > room and kept > 1:
            kept -= 1
            self._set_runs(self._full_text[:kept].rstrip() + "...")
        self.update()

    def _measure(self):
        """Work out the runs' advances, the line's ascent and descent, and
        the blank space PKMN Western leaves beside a bracket at either end of
        the text.

        "[" and "(" are drawn at the right of their cell and "]" and ")" at
        the left, so that space would push the underline and the centering
        off the drawn text; it is trimmed."""
        ascent = descent = 0.0
        self._advances = []
        for run, font in self._runs:
            _layout, line = _layout_line(run, font)
            self._advances.append(line.horizontalAdvance())
            ascent = max(ascent, line.ascent())
            descent = max(descent, line.descent())
        self._ascent = math.ceil(ascent)
        # Room for the underline's row too.
        self._descent = max(math.ceil(descent), _UNDERLINE_OFFSET + 1)

        # A bracket is always in PKMN Western itself, never a fallback, so
        # its own bearings hold. (A glyph run's bounding rect would not do:
        # it is the whole cell, blank space included.)
        lead = trail = 0.0
        first_run, first_font = self._runs[0]
        if first_run in _EARLY_GAMEBOY_BRACKETS:
            lead = max(0.0, QFontMetricsF(first_font).leftBearing(first_run))
        last_run, last_font = self._runs[-1]
        if last_run in _EARLY_GAMEBOY_BRACKETS:
            trail = max(0.0, QFontMetricsF(last_font).rightBearing(last_run))
        self._lead = lead
        self._width = sum(self._advances) - lead - trail

    def sizeHint(self):
        if self._runs is None:
            return super().sizeHint()
        margins = self.contentsMargins()
        return QSize(
            math.ceil(self._full_width)
            + 2 * self.margin()
            + margins.left()
            + margins.right(),
            self._ascent
            + self._descent
            + 2 * self.margin()
            + margins.top()
            + margins.bottom(),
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
        width, height = self._width, self._ascent + self._descent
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
            top = rect.bottom() + 1 - height
        else:
            top = rect.top() + (rect.height() - height) // 2
        x = round(x)
        baseline = top + self._ascent

        painter = QPainter(self)
        color = self.palette().color(self.foregroundRole())
        painter.setPen(color)
        pen_x = x - self._lead
        for (run, font), advance in zip(self._runs, self._advances):
            painter.setFont(font)
            painter.drawText(QPointF(pen_x, baseline), run)
            pen_x += advance
        if self._underline:
            # The end is floored, as Qt does.
            painter.fillRect(
                QRectF(x, baseline + _UNDERLINE_OFFSET, math.floor(x + width) - x, 1),
                color,
            )
        painter.end()
