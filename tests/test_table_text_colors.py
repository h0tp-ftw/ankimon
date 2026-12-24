"""Text on a fixed dark background needs a fixed light color.

Without one it takes the black text of Anki's light theme (#1302, #1303).
"""

from pathlib import Path

import pytest

QtGui = pytest.importorskip("PyQt6.QtGui")

ADDON = Path(__file__).resolve().parents[1] / "src" / "Ankimon"


def _colors(html, background):
    """Return {text: contrast with the background, or None if the theme picks the color}."""
    document = QtGui.QTextDocument()
    document.setHtml(html)
    found = {}
    block = document.begin()
    while block.isValid():
        fragments = block.begin()
        while not fragments.atEnd():
            fragment = fragments.fragment()
            style = fragment.charFormat()
            fixed = style.hasProperty(QtGui.QTextFormat.Property.ForegroundBrush)
            color = style.foreground().color().name()
            if fragment.text().strip():
                found[fragment.text()] = _contrast(color, background) if fixed else None
            fragments += 1
        block = block.next()
    return found


def _contrast(first, second):
    def light(color):
        channels = [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
        red, green, blue = (
            c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
            for c in channels
        )
        return 0.2126 * red + 0.7152 * green + 0.0722 * blue

    low, high = sorted((light(first), light(second)))
    return (high + 0.05) / (low + 0.05)


@pytest.mark.parametrize("name", ["table_gen_id.html", "nature_chart.html"])
def test_charts_can_be_read_in_both_themes(name, qapp):
    html = (ADDON / "addon_files" / name).read_text(encoding="utf-8")
    colors = _colors(html, "#2c2c2c")  # Both windows in gui_entities.py paint this.
    assert len(colors) > 25
    faint = {text: ratio for text, ratio in colors.items() if (ratio or 0) < 4.5}
    assert not faint, faint


@pytest.mark.parametrize("prefix", ["", "remember_"])
def test_move_tables_can_be_read_in_both_themes(prefix, qapp):
    from Ankimon import texts

    row = "<tr><td class='move-name'>Swift</td><td class='basePower'>60</td><td class='no-accuracy'>95</td></tr>"
    template = f"{prefix}attack_details_window_template"
    html = getattr(texts, template) + row + getattr(texts, f"{template}_end")
    colors = _colors(html, "#040d12")
    headings = "Name Type Category Power Accuracy PP Description".split()
    assert all((colors[heading] or 0) >= 4.5 for heading in headings), colors
    # The cells have the window's own background, so the theme picks their color.
    assert [colors[cell] for cell in ("Swift", "60", "95")] == [None] * 3, colors
