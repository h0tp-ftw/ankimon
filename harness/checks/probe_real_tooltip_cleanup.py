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
from types import SimpleNamespace
from unittest.mock import Mock, patch

from PyQt6.QtCore import QCoreApplication, QEvent, QRect, Qt
from PyQt6.QtGui import QColor, qGray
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
    """Real turns name the Pokémon that was hurt or healed, on its own side, and know
    which lines are moves."""
    from Ankimon import battle_loop

    main, enemy = driver.services.main_pokemon, driver.services.enemy_pokemon
    shown = []
    sides = set()
    turns_with_moves = 0
    with patch.object(
        battle_loop,
        "tooltipWithColour",
        lambda message, color, x=0, lines=None: shown.append(
            (message, color, x, lines)
        ),
    ):
        for turn in range(100):
            if turn % 10 == 0:
                # Not a Ghost, which the starter can't hurt.
                wild = {"species": "Pidgey", "level": 5, "moves": ["tackle"]}
                set_enemy(driver.services, driver.events, wild)
            names = {-1: main.display_name, 1: enemy.display_name}
            shown.clear()
            driver.answer("good" if turn % 2 else "again")
            for message, color, x, lines in shown:
                if lines is not None:
                    moves = [line for line in lines if line.move]
                    assert all(" used " in move and move.short for move in moves), lines
                    turns_with_moves += bool(moves)
                if not x:
                    continue
                side = 1 if x > 0 else -1
                name, amount = message.removesuffix(" HP").rsplit(" ", 1)
                assert name == names[side], (message, names)
                assert color == ("#68FA94" if amount[0] == "+" else "#F06060")
                assert amount[0] in "+−" and amount[1:].isdigit(), message
                sides.add(side)
            if len(sides) == 2 and turns_with_moves:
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
    # There is no HUD here, so the change has the name of the Pokémon.
    mine, wild = row.sides
    assert wild.text() == "Pidgeot −5 HP" and wild.isVisible() and mine.isHidden()
    level = labels["Bulbasaur grew to level 6!"]
    xp = labels["Bulbasaur gained 64 XP!"]
    assert level.isVisible() and xp.isVisible()
    assert level.geometry().bottom() < xp.geometry().top()
    # Three tones of text: normal, reward and problem.
    assert [m.tone for m in row.messages()] == ["text-bright", "value", "value"]
    assert [tone for _, _, tone in wild.rows()] == ["danger"]
    assert wild.geometry().bottom() < row.box.y()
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
    for label in row.findChildren(BattleMessage):
        if label.isVisible():
            QTest.mouseClick(label, Qt.MouseButton.LeftButton)
    _settle()
    assert row.isHidden()

    driver.set_setting("gui.reviewer_text_message_box_time", 0)
    tooltipWithColour("Next turn", "#D2B4DE")
    _settle()
    assert row.isHidden() and not row.something_left()

    driver.set_setting("gui.reviewer_text_message_box", False)
    tooltipWithColour("Disabled", "#F0B27A")
    assert row.isHidden() and not row.something_left()

    driver.set_setting("gui.reviewer_text_message_box", True)
    driver.set_setting("gui.reviewer_text_message_box_time", 3)
    driver.set_setting("gui.show_reviewer_popups", False)
    tooltipWithColour("Muted battle log", "#F0B27A")
    tooltipWithColour("Muted floating label", "#F06060", parent=mw)
    assert row.isHidden() and not row.something_left()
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
    pending_measurement(
        [[80, 700], None, None]
    )  # Chromium may answer after the overlay was deleted.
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
    from Ankimon.functions.battle_functions import BattleLine
    from Ankimon.pyobj.reviewer_messages import (
        APART,
        NEAR,
        PAD,
        BattleMessage,
        ReviewerMessages,
        Side,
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
    measurements, scripts, cleared = [], [], []
    # Both Pokémon in the HUD, their HP changes beside numbers whose centers are 60 and
    # 72 CSS pixels from the middle of the card.
    center = card.width() / 1.25 / 2
    in_hud = [[True, True, center - 60], [True, True, center + 72]]
    hud = [side[:] for side in in_hud]

    def measure_hud(script, callback):
        assert "battleLogPlace" in script and "cardColor" in script
        measurements.append(callback)
        scripts.append(script)
        callback([[48, 700], color[0], hud])

    card.evalWithCallback = measure_hud
    color = ["rgb(12, 34, 56)"]
    card.eval = cleared.append
    page_color = QColor("#f5f5f5")
    card.page = lambda: SimpleNamespace(backgroundColor=lambda: page_color)
    driver.set_setting("gui.reviewer_text_message_box_time", 60)
    card.zoomFactor = lambda: 1.25
    tooltipWithColour("Over the card", "#F0B27A")
    tooltipWithColour("Pidgeot −5 HP", "#F06060", x=200)
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    QTest.qWait(100)  # Removing the old row resizes the webview.
    overlay = card.findChild(ReviewerMessages)
    assert overlay and overlay.isVisible()
    assert len(cleared) == 1  # By the old row, when it closed.
    cleared.clear()
    assert mw.mainLayout.count() == 2
    assert card.geometry() == card_rect
    assert mw.bottomWeb.geometry() == controls_rect
    assert overlay.geometry().center().x() == card.rect().center().x()
    assert overlay.y() > card.height() // 2
    bottom_gap = card.height() - overlay.geometry().bottom() - 1
    # Both messages share one measurement. It is made again once, because the page
    # said that the HUD has room for the HP change.
    assert len(measurements) == 2 and "hpChanges" in scripts[-1]
    assert '[], ["\\u22125"]' in scripts[-1], scripts[-1]
    assert bottom_gap == 60 + 14
    assert overlay.width() < card.width()
    assert len(overlay.messages()) == 1
    assert not _custom_labels(QApplication.instance())
    for widget in [overlay, *overlay.findChildren(QWidget)]:
        assert widget.focusPolicy() == Qt.FocusPolicy.NoFocus
    # It asks again while it is up, because the HUD can change under it.
    QTest.qWait(300)
    assert len(measurements) == 3

    assert overlay.card_color.getRgb()[:3] == (12, 34, 56)

    # A turn: each side has its own Pokémon's part, without the name, beside its HP.
    turn = [
        BattleLine("0.8x Multiplier"),
        BattleLine(
            "Pidgeot used Gust!", "opponent", short="Gust", headline=True, move=True
        ),
        BattleLine("Espeon used Bite!", "user", short="Bite", headline=True, move=True),
        BattleLine("Pidgeot is still burned!", "opponent", short=""),
        BattleLine("Espeon's Speed decreased!", "user", short="Speed fell"),
        BattleLine("It is still raining!", "opponent"),
    ]

    def play(turn=turn):
        tooltipWithColour("\n".join(turn), "#F0B27A", lines=turn)
        tooltipWithColour("Espeon −30 HP", "#F06060", x=-100)
        tooltipWithColour("Pidgeot −41 HP", "#F06060", x=100)
        tooltipWithColour("Espeon +12 HP", "#68FA94", x=-250)
        QTest.qWait(60)

    mine, wild = overlay.sides
    play()
    assert (
        mine.text() == "Bite\nSpeed fell"
        and wild.text() == "Gust\nIt is still raining!"
    )
    assert (mine.amounts(), wild.amounts()) == (["−30", "+12"], ["−41"])
    assert mine.y() == wild.y() > overlay.box.geometry().bottom()

    # Each is centered over its HP number, and a little above it.
    def off_center(side):
        """How far the side is from the middle of the card."""
        return (
            overlay.x() + side.x() + side.width() / 2 - card.width() / 2
            if overlay.isVisible() and side.isVisible()
            else None
        )

    assert abs(off_center(mine) + 60 * 1.25) <= 0.5, off_center(mine)
    assert abs(off_center(wild) - 72 * 1.25) <= 0.5, off_center(wild)
    assert card.height() - overlay.geometry().bottom() - 1 == 60 + NEAR
    # The move stands out, and what came of it is small.
    assert [tone for *_, tone in mine.rows()] == ["text-bright", "text-muted"]

    # The card decides about light and dark text, not Anki's theme. Without a color of
    # its own, it shows Anki's.
    def looks(shown):
        color[0] = shown
        play()
        picture = overlay.grab().toImage()
        area = mine.geometry()
        area = QRect(
            area.topLeft() * picture.devicePixelRatio(),
            area.size() * picture.devicePixelRatio(),
        )
        text = picture.copy(area)
        grays = [
            qGray(text.pixel(x, y))
            for x in range(text.width())
            for y in range(text.height())
        ]
        return overlay.card_color.name(), max(grays) - min(grays)

    for shown, name in (
        ("rgb(255, 255, 255)", "#ffffff"),
        ("rgb(20, 20, 20)", "#141414"),
        ("rgb(230, 230, 0)", "#e6e600"),
        (None, "#f5f5f5"),
    ):
        assert looks(shown)[0] == name
        assert looks(shown)[1] > 120, (shown, "the text can hardly be read")
    page_color = QColor(0, 0, 0, 0)
    play()
    assert overlay.card_color is None  # A see-through webview
    page_color = QColor("#f5f5f5")
    color[0] = "rgb(12, 34, 56)"
    play()
    # Over the card, only the text has a background.
    for side in (mine, wild):
        area = side.geometry()
        own = side.width_in(1000)
        assert any(
            part.width() == own + 2 * PAD and part.intersects(area)
            for part in overlay._covered()
        ), (own, overlay._covered())
    # Another turn replaces the last one instead of adding to it.
    play()
    assert mine.amounts() == ["−30", "+12"] and len(mine.lines) == 2

    # Long details wrap under the move. Only a name that is too wide itself moves
    # out, so that the two sides never touch.
    long_turn = [
        BattleLine(
            "Pidgeot used it!",
            "opponent",
            short="Supersonic Skystrike " * 2,
            headline=True,
            move=True,
        ),
        BattleLine("Espeon used Cut!", "user", short="Cut", headline=True, move=True),
        BattleLine("Espeon is hurt by the sandstorm that is still raging!", "user"),
    ]
    play(long_turn)
    assert abs(off_center(mine) + 60 * 1.25) <= 0.5, off_center(mine)
    assert mine.height() == mine.height_for(mine.width()) > wild.height()
    assert off_center(wild) > 72 * 1.25 + 10, off_center(wild)
    middle = card.width() / 2 - overlay.x()
    assert abs(wild.x() - middle - APART / 2) <= 1
    assert mine.geometry().right() < middle - APART / 2 + 1
    # Without the moves, the details still have room if a number is near the middle.
    details = [
        BattleLine("Pidgeot avoided the attack!", "opponent"),
        BattleLine("It is still raining!", "user"),
    ]
    hud[:] = [[True, True, center - 30], [True, True, center + 3]]
    play(details)
    for side in (mine, wild):
        assert side.isVisible() and side.width() >= 40, side.geometry()
        assert side.height() == side.height_for(side.width()) <= 3 * 16
    assert mine.geometry().right() < wild.x()
    # Both sides are equally far out if a number isn't there, or if it is on the other
    # side of the middle, as in a narrow battle view.
    for numbers in ((None, None), (center + 200, center - 200)):
        hud[:] = [[True, False, number] for number in numbers]
        play()
        assert abs(off_center(mine) + off_center(wild)) <= 1, numbers
        assert abs(wild.x() - mine.geometry().right() - 1 - APART) <= 60, numbers
    hud[:] = [side[:] for side in in_hud]
    play()

    # Moves and Effects each leave out their own part, and never anything else.
    logger = driver.services.logger
    logged = []

    def shown():
        play()
        tooltipWithColour("Espeon grew to level 53!", "#6A4DAC")
        QTest.qWait(60)
        news = [label for label in overlay.messages() if "grew" in label.text()]
        assert len(news) == 1 and overlay.isVisible() and overlay.box.isVisible()
        QTest.mouseClick(news[0], Qt.MouseButton.LeftButton)
        _settle()
        # The game log has the whole turn.
        assert logged[:2] == ["\n".join(turn), "Espeon −30 HP"], logged
        logged.clear()
        # With nothing to show, a side takes no room.
        assert mine.isVisible() == bool(mine.text() and mine.rows())
        assert wild.isVisible() == bool(wild.text() and wild.rows())
        return (
            [text for text, *_ in mine.rows()],
            [text for text, *_ in wild.rows()],
            mine.amounts() + wild.amounts(),
        )

    with patch.multiple(
        logger,
        log_and_showinfo=lambda _, message: logged.append(message),
        game_log=logged.append,
    ):
        details = ["Speed fell"], ["It is still raining!"]
        hits = ["−30", "+12", "−41"]
        assert shown() == (["Bite", *details[0]], ["Gust", *details[1]], hits)
        driver.set_setting("gui.battle_log_effects", False)
        assert shown() == (["Bite"], ["Gust"], [])
        driver.set_setting("gui.battle_log_moves", False)
        assert shown() == ([], [], [])
        driver.set_setting("gui.battle_log_effects", True)
        assert shown() == (*details, hits)
        # The next turn has only moves, so the last one's effects go.
        tooltipWithColour(turn[1], "#F0B27A", lines=turn[1:3])
        QTest.qWait(60)
        assert mine.isHidden() and wild.isHidden()
        assert not (mine.amounts() or wild.amounts())
        driver.set_setting("gui.battle_log_moves", True)
    cleared.clear()
    play()

    # Without room beside the number, the change comes first here.
    hud[0][1] = False
    play()
    assert mine.text() == "−30 HP\n+12 HP\nBite\nSpeed fell"
    assert [tone for *_, tone in mine.rows()][:2] == ["danger", "hp"]
    # Without the HUD, everything has its name again.
    hud[:] = [[False, False, None], [False, False, None]]
    play()
    assert mine.text().split("\n") == [
        "Espeon −30 HP",
        "Espeon +12 HP",
        "Espeon used Bite!",
        "Espeon's Speed decreased!",
    ]
    assert wild.text().split("\n")[1:] == [
        "Pidgeot used Gust!",
        "Pidgeot is still burned!",
        "It is still raining!",
    ]
    assert "Multiplier" not in mine.text() + wild.text()
    # At the narrowest size, both still fit and wrap on their own side.
    mw.resize(420, 640)
    QTest.qWait(80)
    assert overlay.rect().contains(mine.geometry() | wild.geometry())
    assert mine.geometry().right() < wild.x()
    for side in (mine, wild):
        assert side.height() == side.height_for(side.width())
    mw.resize(800, 600)
    QTest.qWait(80)

    # A new wild Pokémon takes the old one's part with it, but not yours.
    hud[:] = in_hud
    play()
    overlay.new_opponent(healed=False)
    QTest.qWait(60)
    assert wild.isHidden() and not wild.amounts() and mine.isVisible()
    assert mine.amounts() == ["−30", "+12"]
    play()
    overlay.new_opponent(healed=True)  # Yours fainted and is well again.
    QTest.qWait(60)
    assert mine.isVisible() and not mine.amounts()

    # Every language's wording still splits into a name and an amount.
    languages = sorted((Path(battle_loop.__file__).parent / "lang").glob("*_text.json"))
    assert len(languages) == 11
    for path in languages:
        words = json.loads(path.read_text(encoding="utf-8"))
        change = words["battle_hp_change"].format(pokemon_name="Mr. Mime", amount="−30")
        amount = Side.CHANGE.fullmatch(change)
        assert amount and "Mime" not in amount[1] and "−30" in amount[1], path.name
        for key in ("stat_rose_short", "stat_fell_short"):
            assert "{stat}" in words[key], (path.name, key)

    # A click closes one side.
    play()
    QTest.mouseClick(wild, Qt.MouseButton.LeftButton)
    _settle()
    assert wild.isHidden() and mine.isVisible()
    QTest.mouseClick(mine, Qt.MouseButton.LeftButton)
    QTest.qWait(60)
    assert mine.isHidden() and overlay.isVisible()
    assert not cleared, cleared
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
    measurements[0](
        [[100, 700], None, None]
    )  # Ignore a stale measurement for the previous size.
    assert card.height() - overlay.geometry().bottom() - 1 == bottom_gap
    assert overlay.geometry().center().x() == card.rect().center().x()
    assert card.rect().contains(overlay.geometry())
    assert overlay.box.bar.maximum() > 0
    long_log = overlay.messages()[1]
    assert long_log.height() >= long_log.heightForWidth(long_log.width())
    QTest.mouseClick(long_log, Qt.MouseButton.LeftButton)
    _settle()
    assert len(overlay.messages()) == 1
    assert overlay.box.bar.maximum() == 0
    mw.resize(1280, 800)
    QTest.qWait(100)
    assert card.height() - overlay.geometry().bottom() - 1 == bottom_gap
    assert overlay.geometry().center().x() == card.rect().center().x()
    measurements[-1]([[0, 700], None, None])  # Hidden HUD
    assert card.height() - overlay.geometry().bottom() - 1 == 14

    driver.set_setting("gui.reviewer_text_message_box_time", 0)
    tooltipWithColour("Expires immediately", "#F06060", x=-200)
    _settle()
    assert len(overlay.messages()) == 1 and not (mine.changes or wild.changes)
    driver.set_setting("gui.reviewer_text_message_box_time", 3)
    driver.set_setting("gui.show_reviewer_popups", False)
    tooltipWithColour("Muted", "#F06060")
    driver.set_setting("gui.show_reviewer_popups", True)
    driver.set_setting("gui.reviewer_text_message_box", False)
    tooltipWithColour("Battle log off", "#F06060")
    assert len(overlay.messages()) == 1 and not (mine.changes or wild.changes)
    # Every message that closed is gone, along with its timer.
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    widgets = QApplication.instance().allWidgets()
    left = {w for w in widgets if isinstance(w, BattleMessage)}
    assert not cleared
    QTest.mouseClick(overlay.messages()[0], Qt.MouseButton.LeftButton)
    _settle()
    # The HUD forgets the changes when the last message closes.
    assert overlay.isHidden() and "hpChanges?.([], [])" in cleared[-1]
    assert len(left) == 3 and {mine, wild} < left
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
