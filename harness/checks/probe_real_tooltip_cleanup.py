"""Tier-2 regression probe: battle tooltip widgets must not accumulate.

Run after sourcing the base Tier-2 environment::

    source .tier2/env.sh
    python -m harness.checks.probe_real_tooltip_cleanup
"""

from __future__ import annotations

import gc
import json
import sys
from pathlib import Path
from unittest.mock import Mock, patch

from PyQt6.QtCore import QCoreApplication, QEvent, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QLabel, QPushButton, QVBoxLayout, QWidget

from harness.fixtures import set_enemy
from harness.real_driver import RealDriver


def _custom_labels(app: QApplication):
    return [
        widget for widget in app.allWidgets() if type(widget).__name__ == "CustomLabel"
    ]


def _settle():
    """Show the messages of a turn, then let the window make room for them."""
    QApplication.processEvents()
    QApplication.processEvents()


def _find(messages, text):
    return next(label for label in messages if label.text() == text)


def check_hp_changes(driver):
    """Real turns name the Pokémon that was hurt or healed, on its own side."""
    from Ankimon import battle_loop

    main, enemy = driver.services.main_pokemon, driver.services.enemy_pokemon
    shown = []
    sides = set()
    with patch.object(
        battle_loop,
        "tooltipWithColour",
        lambda message, color, x=0: shown.append((message, color, x)),
    ):
        for turn in range(100):
            if turn % 10 == 0:
                # Not a Ghost, which the starter can't hurt.
                wild = {"species": "Pidgey", "level": 5, "moves": ["tackle"]}
                set_enemy(driver.services, driver.events, wild)
            names = {-1: main.display_name, 1: enemy.display_name}
            shown.clear()
            driver.answer("good" if turn % 2 else "again")
            for message, color, x in shown:
                if not x:
                    continue
                side = 1 if x > 0 else -1
                name, amount = message.removesuffix(" HP").rsplit(" ", 1)
                assert name == names[side], (message, names)
                assert color == ("#68FA94" if amount[0] == "+" else "#F06060")
                assert amount[0] in "+−" and amount[1:].isdigit(), message
                sides.add(side)
            if len(sides) == 2:
                return
    raise AssertionError(f"100 turns only showed HP changes for {sides}")


def check_reviewer_position(driver):
    from Ankimon.functions.drawing_utils import tooltipWithColour
    from Ankimon.pyobj.reviewer_messages import BattleMessage, ReviewerMessages
    from Ankimon.reviewer_notifications import reviewer_tooltip, show_battle_info
    from Ankimon.singletons import get_settings_window

    mw = driver.aqt.mw
    mw.state = "review"
    central = QWidget()
    mw.setCentralWidget(central)
    mw.mainLayout = QVBoxLayout(central)
    card = QLabel("Question text")
    mw.web = card
    card.setAlignment(Qt.AlignmentFlag.AlignCenter)
    mw.mainLayout.addWidget(card, 1)
    mw.bottomWeb = QPushButton("Show Answer")
    mw.mainLayout.addWidget(mw.bottomWeb)
    mw.show()
    mw.activateWindow()
    _settle()
    driver.set_setting("gui.reviewer_text_message_box_time", 3)
    mw.resize(800, 600)
    _settle()

    # A profile with no saved choice floats messages over the card (classic).
    # Nothing is added between the card and the answer buttons.
    settings = get_settings_window()
    position = settings.input_widgets["gui.battle_log_position"]
    assert position.currentData() == "overlay"
    assert driver.services.settings.get("gui.battle_log_position") == "overlay"
    card_rect = card.geometry()
    tooltipWithColour("Classic by default", "#F0B27A")
    _settle()
    floating = card.findChild(ReviewerMessages)
    assert floating and floating.isVisible()
    assert mw.mainLayout.count() == 2 and card.geometry() == card_rect

    # Choosing Below card in Settings moves the next message into its own row.
    position.setCurrentIndex(position.findData("below"))
    settings.on_save()
    assert driver.services.settings.get("gui.battle_log_position") == "below"
    tooltipWithColour("2.0x Multiplier\nBulbasaur used Tackle!", "#F0B27A")
    tooltipWithColour("Pidgeot −5 HP", "#F06060", x=200)
    tooltipWithColour("Bulbasaur grew to level 6!", "#6A4DAC")
    tooltipWithColour("Bulbasaur gained 64 XP!", "#a17cf7")
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    _settle()
    assert not card.findChildren(ReviewerMessages)
    row = mw.findChild(ReviewerMessages)
    assert row and row.isVisible()
    labels = {label.text(): label for label in row.findChildren(BattleMessage)}
    assert len(labels) == 4
    assert [change.text() for change in row.changes] == ["Pidgeot −5 HP"]
    level = labels["Bulbasaur grew to level 6!"]
    xp = labels["Bulbasaur gained 64 XP!"]
    assert level.isVisible() and xp.isVisible()
    assert level.geometry().bottom() < xp.geometry().top()
    # Three tones of text: normal, reward and problem.
    assert [m.tone for m in row.messages()] == ["text-bright", "value", "value"]
    assert row.changes[0].tone == "danger"
    assert not _custom_labels(QApplication.instance())

    tooltipWithColour("\n".join(["A long turn log"] * 30), "#F0B27A")
    for width, height in [(800, 600), (800, 240), (360, 240), (360, 600)]:
        mw.resize(width, height)
        _settle()
        assert row.height() == mw.height() // 4
        assert row.box.bar.maximum() > 0 and not row.box.bar.isVisible()
        assert card.geometry().bottom() < row.geometry().top()
        assert row.geometry().bottom() < mw.bottomWeb.geometry().top()

    QTest.mouseClick(level, Qt.MouseButton.LeftButton)
    _settle()
    assert xp in row.messages() and len(row.messages()) == 3
    assert xp.isVisible()
    for label in row.findChildren(BattleMessage):
        if label.isVisible():
            QTest.mouseClick(label, Qt.MouseButton.LeftButton)
    _settle()
    assert row.isHidden()

    driver.set_setting("gui.reviewer_text_message_box_time", 0)
    tooltipWithColour("Next turn", "#D2B4DE")
    _settle()
    assert row.isHidden() and not row.changes and not row.messages()

    driver.set_setting("gui.reviewer_text_message_box", False)
    tooltipWithColour("Disabled", "#F0B27A")
    assert row.isHidden() and not row.changes and not row.messages()

    driver.set_setting("gui.reviewer_text_message_box", True)
    driver.set_setting("gui.reviewer_text_message_box_time", 3)
    driver.set_setting("gui.show_reviewer_popups", False)
    tooltipWithColour("Muted battle log", "#F0B27A")
    tooltipWithColour("Muted floating label", "#F06060", parent=mw)
    assert row.isHidden() and not row.changes and not row.messages()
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
    pending_measurement = check_overlay(driver, row)
    driver.set_setting("gui.battle_log_position", "below")
    tooltipWithColour("End of session", "#F0B27A")
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    _settle()
    assert not card.findChildren(ReviewerMessages)
    pending_measurement([[80, 700], None])  # Chromium may answer after the overlay was deleted.
    row = mw.findChild(ReviewerMessages)
    assert row.isVisible() and card.geometry().bottom() < row.geometry().top()
    assert row.box.isVisible() and row.rect().contains(row.box.geometry())
    # The row continues the card's own background.
    assert row.grab().toImage().pixelColor(1, 1).getRgb()[:3] == (12, 34, 56)
    battle_window = driver.services.test_window
    battle_window.show()
    battle_window.activateWindow()
    _settle()
    assert QApplication.activeWindow() is battle_window
    tooltipWithColour("Caught!", "#6A4DAC")
    assert len(row.messages()) == 1
    assert any(
        label.parentWidget() is battle_window and label.text() == "Caught!"
        for label in _custom_labels(QApplication.instance())
    )
    driver.gui_hooks.reviewer_will_end()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert not mw.findChildren(ReviewerMessages)
    assert not mw.findChildren(BattleMessage)


def check_overlay(driver, row):
    from Ankimon import battle_loop
    from Ankimon.functions.drawing_utils import tooltipWithColour
    from Ankimon.pyobj.reviewer_messages import (
        BattleMessage,
        HpChange,
        ReviewerMessages,
    )
    from Ankimon.singletons import get_settings_window

    mw = driver.aqt.mw
    card = mw.web
    settings = get_settings_window()
    position = settings.input_widgets["gui.battle_log_position"]
    assert position.currentData() == "below"
    mw.resize(800, 600)
    _settle()
    card_rect = card.geometry()
    controls_rect = mw.bottomWeb.geometry()
    tooltipWithColour("Below the card", "#F0B27A")
    _settle()
    assert row.isVisible()

    # Switch with a message still on screen. The next turn must release the
    # space used by the old row without requiring another review session.
    position.setCurrentIndex(position.findData("overlay"))
    assert driver.services.settings.get("gui.battle_log_position") == "below"
    settings.on_save()
    assert driver.services.settings.get("gui.battle_log_position") == "overlay"
    measurements = []

    def measure_hud(script, callback):
        assert "battleLogPlace" in script and "backgroundColor" in script
        measurements.append(callback)
        callback([[48, 700], "rgb(12, 34, 56)"])

    card.evalWithCallback = measure_hud
    card.zoomFactor = lambda: 1.25
    tooltipWithColour("Over the card", "#F0B27A")
    tooltipWithColour("Pidgeot −5 HP", "#F06060", x=200)
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    QTest.qWait(100)  # Removing the old row resizes the webview.
    overlay = card.findChild(ReviewerMessages)
    assert overlay and overlay.isVisible()
    assert mw.mainLayout.count() == 2
    assert card.geometry() == card_rect
    assert mw.bottomWeb.geometry() == controls_rect
    assert overlay.geometry().center().x() == card.rect().center().x()
    assert overlay.y() > card.height() // 2
    bottom_gap = card.height() - overlay.geometry().bottom() - 1
    assert len(measurements) == 1  # Both messages share one HUD measurement.
    assert bottom_gap == 60 + 14
    assert overlay.width() < card.width()
    assert len(overlay.findChildren(BattleMessage)) == 2
    assert not _custom_labels(QApplication.instance())
    for widget in [overlay, *overlay.findChildren(QWidget)]:
        assert widget.focusPolicy() == Qt.FocusPolicy.NoFocus
    # It asks again while it is up, because the HUD can change under it.
    QTest.qWait(300)
    assert len(measurements) == 2

    # The HP changes stand over the log, on the same middle line.
    [damage] = overlay.changes
    middle = overlay.rect().center().x()
    assert abs(damage.geometry().center().x() - middle) <= 1
    assert overlay.grab().toImage().pixelColor(1, 1).getRgb()[:3] == (12, 34, 56)
    assert damage.geometry().bottom() < overlay.box.y()
    tooltipWithColour("Espeon −30 HP", "#F06060", x=-200)
    tooltipWithColour("Espeon +12 HP", "#68FA94", x=-250)
    _settle()
    hurt, healed = (_find(overlay.changes, f"Espeon {n} HP") for n in ("−30", "+12"))
    # Yours come first, then the wild one's, all on one line.
    assert hurt.y() == healed.y() == damage.y()
    assert hurt.x() < healed.x() < damage.x()
    middle = overlay.rect().center().x()
    assert abs((hurt.x() + damage.geometry().right()) // 2 - middle) <= 1
    assert (hurt.name, hurt.amount) == ("Espeon", "−30 HP")
    # Every language's wording still splits into a name and an amount.
    languages = sorted((Path(battle_loop.__file__).parent / "lang").glob("*_text.json"))
    assert len(languages) == 11
    for path in languages:
        text = json.loads(path.read_text(encoding="utf-8"))["battle_hp_change"]
        parts = HpChange.PARTS.fullmatch(
            text.format(pokemon_name="Mr. Mime", amount="−30")
        )
        assert parts and parts[1] == "Mr. Mime" and "−30" in parts[2], path.name
    assert (hurt.tone, healed.tone) == ("danger", "hp")
    for label in (hurt, healed):
        QTest.mouseClick(label, Qt.MouseButton.LeftButton)
    _settle()
    assert overlay.changes == [damage]

    # Two long names with a loss and a heal each fit at the narrowest size.
    mw.resize(420, 640)
    _settle()
    for side, name in ((-1, "Crabominable"), (1, "Fletchinder")):
        tooltipWithColour(f"{name} −130 HP", "#F06060", x=200 * side)
        tooltipWithColour(f"{name} +112 HP", "#68FA94", x=250 * side)
    QTest.mouseClick(damage, Qt.MouseButton.LeftButton)
    _settle()
    boxes = [change.geometry() for change in overlay.changes]
    assert len(boxes) == 4
    for i, change in enumerate(overlay.changes):
        assert change.width() >= change.full_width
        assert overlay.rect().contains(boxes[i])
        assert not any(boxes[i].intersects(other) for other in boxes[i + 1 :])
    middle = overlay.rect().center().x()
    for mine, wild in zip(boxes[:2], boxes[2:]):
        assert mine.y() == wild.y() and mine.right() < wild.left()
        assert abs((mine.left() + wild.right()) // 2 - middle) <= 1
    # Quick reviews don't pile them up.
    tooltipWithColour("Fletchinder −9 HP", "#F06060", x=200)
    _settle()
    assert len(overlay.changes) == 4
    assert overlay.changes[-1].amount == "−9 HP"
    for change in list(overlay.changes):
        QTest.mouseClick(change, Qt.MouseButton.LeftButton)
    mw.resize(800, 600)
    tooltipWithColour("Pidgeot −5 HP", "#F06060", x=200)
    QTest.qWait(100)
    [damage] = overlay.changes
    assert card.height() - overlay.geometry().bottom() - 1 == bottom_gap

    # A turn reads nothing from the disk. The first message loaded the font.
    opened = []
    recording = [True]
    sys.addaudithook(
        lambda event, args: (
            opened.append(args[0]) if recording and event == "open" else None
        )
    )
    tooltipWithColour("A long turn log. " * 100, "#F0B27A")
    _settle()
    overlay.grab()
    recording.clear()
    assert not opened, opened
    assert card.height() - overlay.geometry().bottom() - 1 == bottom_gap
    mw.resize(360, 240)
    _settle()
    measurements[0]([[100, 700], None])  # Ignore a stale measurement for the previous size.
    assert card.height() - overlay.geometry().bottom() - 1 == bottom_gap
    assert overlay.geometry().center().x() == card.rect().center().x()
    assert card.rect().contains(overlay.geometry())
    assert overlay.box.bar.maximum() > 0
    assert overlay.rect().contains(damage.geometry())
    long_log = overlay.messages()[1]
    assert long_log.height() >= long_log.heightForWidth(long_log.width())
    for label in (damage, long_log):
        QTest.mouseClick(label, Qt.MouseButton.LeftButton)
    _settle()
    assert len(overlay.messages()) == 1 and not overlay.changes
    assert overlay.box.bar.maximum() == 0
    mw.resize(1280, 800)
    QTest.qWait(100)
    assert card.height() - overlay.geometry().bottom() - 1 == bottom_gap
    assert overlay.geometry().center().x() == card.rect().center().x()
    measurements[-1]([[0, 700], None])  # Hidden HUD
    assert card.height() - overlay.geometry().bottom() - 1 == 14

    driver.set_setting("gui.reviewer_text_message_box_time", 0)
    tooltipWithColour("Expires immediately", "#F06060", x=-200)
    _settle()
    assert len(overlay.messages()) == 1 and not overlay.changes
    driver.set_setting("gui.reviewer_text_message_box_time", 3)
    driver.set_setting("gui.show_reviewer_popups", False)
    tooltipWithColour("Muted", "#F06060")
    driver.set_setting("gui.show_reviewer_popups", True)
    driver.set_setting("gui.reviewer_text_message_box", False)
    tooltipWithColour("Battle log off", "#F06060")
    assert len(overlay.messages()) == 1 and not overlay.changes
    # Every message that closed is gone, along with its timer.
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    widgets = QApplication.instance().allWidgets()
    assert [w for w in widgets if isinstance(w, BattleMessage)] == overlay.messages()
    assert not _custom_labels(QApplication.instance())
    driver.set_setting("gui.reviewer_text_message_box", True)
    return measurements[-1]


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
    check_hp_changes(driver)
    check_reviewer_position(driver)
    print(
        "probe_real_tooltip_cleanup: OK (100 reviews, 0 retained CustomLabel widgets)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
