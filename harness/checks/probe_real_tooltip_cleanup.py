"""Tier-2 regression probe: battle tooltip widgets must not accumulate.

Run after sourcing the base Tier-2 environment::

    source .tier2/env.sh
    python -m harness.checks.probe_real_tooltip_cleanup
"""

from __future__ import annotations

import gc
from unittest.mock import Mock, patch

from PyQt6.QtCore import QCoreApplication, QEvent, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QLabel, QPushButton, QVBoxLayout, QWidget

from harness.real_driver import RealDriver


def _custom_labels(app: QApplication):
    return [
        widget for widget in app.allWidgets() if type(widget).__name__ == "CustomLabel"
    ]


def check_reviewer_position(driver):
    from Ankimon.functions.drawing_utils import tooltipWithColour
    from Ankimon.pyobj.reviewer_messages import BattleMessage, ReviewerMessages
    from Ankimon.reviewer_notifications import reviewer_tooltip, show_battle_info

    mw = driver.aqt.mw
    mw.state = "review"
    central = QWidget()
    mw.setCentralWidget(central)
    mw.mainLayout = QVBoxLayout(central)
    card = QLabel("Question text")
    card.setAlignment(Qt.AlignmentFlag.AlignCenter)
    mw.mainLayout.addWidget(card, 1)
    mw.bottomWeb = QPushButton("Show Answer")
    mw.mainLayout.addWidget(mw.bottomWeb)
    mw.show()
    mw.activateWindow()
    QApplication.processEvents()
    driver.set_setting("gui.reviewer_text_message_box_time", 3)
    mw.resize(800, 600)
    tooltipWithColour("2.0x Multiplier\nBulbasaur used Tackle!", "#F0B27A")
    tooltipWithColour(" -5 HP ", "#F06060", x=200)
    tooltipWithColour("Bulbasaur grew to level 6!", "#6A4DAC")
    tooltipWithColour("Bulbasaur gained 64 XP!", "#a17cf7")
    QApplication.processEvents()
    row = mw.findChild(ReviewerMessages)
    assert row and row.isVisible()
    labels = {label.text(): label for label in row.findChildren(BattleMessage)}
    assert len(labels) == 4
    level = labels["Bulbasaur grew to level 6!"]
    xp = labels["Bulbasaur gained 64 XP!"]
    assert level.isVisible() and xp.isVisible()
    assert level.geometry().bottom() < xp.geometry().top()
    assert not _custom_labels(QApplication.instance())

    tooltipWithColour("\n".join(["A long turn log"] * 30), "#F0B27A")
    for width, height in [(800, 600), (800, 240), (360, 240), (360, 600)]:
        mw.resize(width, height)
        QApplication.processEvents()
        assert row.height() == central.height() // 4
        assert row.verticalScrollBar().maximum() > 0
        assert card.geometry().bottom() < row.geometry().top()
        assert row.geometry().bottom() < mw.bottomWeb.geometry().top()

    QTest.mouseClick(level, Qt.MouseButton.LeftButton)
    QApplication.processEvents()
    assert row.columns[0].indexOf(xp) >= 0
    assert row.columns[0].count() == 3
    assert xp.isVisible()
    for label in row.findChildren(BattleMessage):
        if label.isVisible():
            QTest.mouseClick(label, Qt.MouseButton.LeftButton)
    QApplication.processEvents()
    assert row.isHidden()

    driver.set_setting("gui.reviewer_text_message_box_time", 0)
    tooltipWithColour("Next turn", "#D2B4DE")
    QApplication.processEvents()
    assert row.isHidden() and not row.columns

    driver.set_setting("gui.reviewer_text_message_box", False)
    tooltipWithColour("Disabled", "#F0B27A")
    assert row.isHidden() and not row.columns

    driver.set_setting("gui.reviewer_text_message_box", True)
    driver.set_setting("gui.reviewer_text_message_box_time", 3)
    driver.set_setting("gui.show_reviewer_popups", False)
    tooltipWithColour("Muted battle log", "#F0B27A")
    tooltipWithColour("Muted floating label", "#F06060", parent=mw)
    assert row.isHidden() and not row.columns
    assert not _custom_labels(QApplication.instance())

    logger = Mock()
    with patch("aqt.utils.tooltip") as tooltip:
        reviewer_tooltip("Switched!")
        show_battle_info(logger, "Caught!")
        tooltip.assert_not_called()
        logger.log_and_showinfo.assert_not_called()
        logger.log.assert_called_once_with("info", "Caught!")

        mw.state = "overview"
        reviewer_tooltip("Outside review")
        show_battle_info(logger, "Outside review")
        tooltip.assert_called_once_with("Outside review")
        logger.log_and_showinfo.assert_called_once_with("info", "Outside review")
        mw.state = "review"

    driver.set_setting("gui.show_reviewer_popups", True)
    tooltipWithColour("End of session", "#F0B27A")
    battle_window = driver.services.test_window
    battle_window.show()
    battle_window.activateWindow()
    QApplication.processEvents()
    assert QApplication.activeWindow() is battle_window
    tooltipWithColour("Caught!", "#6A4DAC")
    assert row.columns[0].count() == 1
    assert any(
        label.parentWidget() is battle_window and label.text() == "Caught!"
        for label in _custom_labels(QApplication.instance())
    )
    driver.gui_hooks.reviewer_will_end()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert not mw.findChildren(ReviewerMessages)
    assert not mw.findChildren(BattleMessage)


def main() -> int:
    driver = RealDriver(
        settings_overrides={
            "battle.cards_per_round": 1,
            "battle.automatic_battle": 2,
            "audio.sounds": False,
            "audio.sound_effects": False,
            "gui.reviewer_text_message_box_time": 0,
        }
    )
    app = QApplication.instance()
    assert app is not None

    for _ in range(100):
        driver.answer("good")
        app.processEvents()

    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()
    gc.collect()

    labels = _custom_labels(app)
    assert not labels, f"{len(labels)} expired battle tooltip labels are still alive"
    check_reviewer_position(driver)
    print(
        "probe_real_tooltip_cleanup: OK (100 reviews, 0 retained CustomLabel widgets)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
