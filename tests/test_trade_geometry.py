"""Where the trade box sits: centered over the PC window, wholly on screen.

The trade window floats over the PC window; its contents scroll when there
is no room, so nothing ever hides the box's own top and bottom frame — the
player always sees the whole pixel box, padded inside the PC window, however
the PC window sits on the screen.
"""

import pytest

pytest.importorskip("PyQt6")

from PyQt6.QtCore import QRect

from Ankimon.dialog_boxes.trading.trading_bridge import trade_geometry

PC = QRect(100, 50, 1180, 720)
SCREEN = QRect(0, 0, 1920, 1080)
NARROW_SCREEN = QRect(0, 0, 800, 600)


def test_the_box_centers_over_the_pc_window():
    geo = trade_geometry(PC, SCREEN, fit_height=480)

    assert geo.center() == PC.center()
    assert geo.width() == 690 and geo.height() == 480


def test_a_tall_content_clamps_to_the_pc_window_with_its_gap():
    geo = trade_geometry(PC, SCREEN, fit_height=2000)

    assert geo.height() == PC.height() - 2 * 24
    assert geo.top() > PC.top() and geo.bottom() < PC.bottom()
    assert geo.center() == PC.center()


def test_the_whole_box_stays_on_screen_when_the_pc_hangs_off_it():
    """A PC window that sits low on the screen cannot push the trade box
    off it: the box keeps its whole frame where the player can see it."""
    pc = PC.translated(100, 500)  # bottom at 1290, past the 1080 screen
    geo = trade_geometry(pc, SCREEN, fit_height=900)

    assert geo.top() >= SCREEN.top() + 8
    assert geo.bottom() <= SCREEN.bottom() - 8
    assert geo.left() >= SCREEN.left() + 8
    assert geo.right() <= SCREEN.right() - 8


def test_the_box_never_takes_the_whole_screen():
    geo = trade_geometry(QRect(0, 0, 400, 500), NARROW_SCREEN, fit_height=2000)

    assert geo.width() <= NARROW_SCREEN.width() - 16
    assert geo.height() <= NARROW_SCREEN.height() - 16
    assert geo.top() >= NARROW_SCREEN.top() + 8
    assert geo.bottom() <= NARROW_SCREEN.bottom() - 8


def test_a_small_content_keeps_its_own_size():
    geo = trade_geometry(PC, SCREEN, fit_height=240)

    assert geo.height() == 240 and geo.width() == 690
    assert geo.center() == PC.center()


def test_the_box_centers_on_the_screen_of_a_small_display():
    """A PC window wider than the screen still leaves a whole box on it."""
    pc = QRect(0, 0, 1180, 720)
    geo = trade_geometry(pc, NARROW_SCREEN, fit_height=900)

    assert geo.width() == 690 and geo.height() == NARROW_SCREEN.height() - 16
    assert geo.left() >= NARROW_SCREEN.left() + 8
    assert geo.right() <= NARROW_SCREEN.right() - 8
    assert geo.top() >= NARROW_SCREEN.top() + 8
    assert geo.bottom() <= NARROW_SCREEN.bottom() - 8


def test_pinned_frame_lands_exactly_where_asked(qtbot):
    """A parented window's move() is relative to its parent on some
    platforms and drifts with window state: pin_frame puts the frame on the
    asked global point regardless."""
    from PyQt6.QtCore import QPoint, Qt
    from PyQt6.QtWidgets import QDialog

    from Ankimon.dialog_boxes.trading.trading_bridge import pin_frame

    parent = QDialog()
    parent.move(60, 40)
    parent.resize(1180, 720)
    parent.show()
    qtbot.addWidget(parent)
    child = QDialog(parent)
    child.setWindowFlags(child.windowFlags() | Qt.WindowType.FramelessWindowHint)
    child.resize(690, 480)
    child.show()
    qtbot.addWidget(child)

    target = parent.mapToGlobal(QPoint(120, 30))
    child.move(target)  # a naive global move; some platforms drift from it
    pin_frame(child, target)
    assert child.mapToGlobal(QPoint(0, 0)) == target

    # And it survives the parent moving under it.
    parent.move(parent.x() + 130, parent.y() - 40)
    pin_frame(child, parent.mapToGlobal(QPoint(200, 60)))
    assert child.mapToGlobal(QPoint(0, 0)) == parent.mapToGlobal(QPoint(200, 60))
