"""Run directly to exercise AnkiSync's real Qt choices, including keyboard defaults."""

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


def run_proof():
    from PyQt6.QtCore import QRect, Qt, QTimer
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import (
        QApplication,
        QDialog,
        QDialogButtonBox,
        QLabel,
        QListWidget,
        QPushButton,
        QVBoxLayout,
        QWidget,
    )

    from harness.real_driver import RealDriver

    # The harness suppresses all blocking dialogs at boot. Re-enable this one.
    native_exec = QDialog.exec
    driver = RealDriver(first_encounter=False)
    from Ankimon.gui_presenter import QtPresenter
    from Ankimon.pyobj import ankiweb_pairing
    from Ankimon.pyobj.reviewer_messages import SyncWarning
    from Ankimon.sync_code import format_pairing_code

    presenter = QtPresenter()
    sample = (
        "This computer · based on 3438e9ef\nTrainer <b>Test</b> · Lv 10 · 105 XP · ¥455\n"
        "eevee Lv 28 · 1 Pokémon · 3 badges · 4 items\n\n"
        "These saves have different histories. Choose one complete game. "
        "Progress cannot be combined. If you’re unsure, cancel and check both computers before playing again."
    )
    errors = []

    def act():
        dialog = driver.env.app.activeModalWidget()
        try:
            label = next(w for w in dialog.findChildren(QLabel) if sample in w.text())
            assert label.textFormat() == Qt.TextFormat.PlainText
            assert label.height() >= label.heightForWidth(label.width())
            if conflict:
                assert dialog.findChild(SyncWarning).isVisible()
                assert dialog.height() <= dialog.screen().availableGeometry().height()
            box = dialog.findChild(QDialogButtonBox)
            assert box.geometry().bottom() < dialog.height()
            assert box.button(QDialogButtonBox.StandardButton.Cancel).isDefault()
            confirm = box.button(QDialogButtonBox.StandardButton.Ok)
            if len(choices) > 1:
                assert not confirm.isEnabled()  # focus alone is not selection
                actions = dialog.findChild(QListWidget)
                assert not actions.horizontalScrollBar().isVisible()
                assert (actions.verticalScrollBar().maximum() > 0) == (len(choices) > 6)
                if conflict:
                    # Wrapped descriptions must fit the viewport even after
                    # the vertical scroll bar takes part of the row width.
                    item = actions.item(len(choices) - 2)
                    actions.scrollToItem(item)
                    assert (
                        actions.viewport().rect().contains(actions.visualItemRect(item))
                    )
                actions.setCurrentRow(len(choices) - 1)
                actions.scrollToItem(actions.currentItem())
                assert (
                    actions.viewport()
                    .rect()
                    .contains(actions.visualItemRect(actions.currentItem()).center())
                )
            assert confirm.isEnabled()
            if key is None:
                QTest.mouseClick(confirm, Qt.MouseButton.LeftButton)
            else:
                QTest.keyClick(dialog, key)
        except Exception as exc:
            errors.append(exc)
            dialog.reject()

    from unittest.mock import patch

    code = format_pairing_code("0ab75a47cde2bf32")

    def copy_code():
        dialog = driver.env.app.activeModalWidget()
        try:
            grid = dialog.findChild(ankiweb_pairing.PairingWords)
            assert [entry.text() for entry in grid.entries] == code.split()
            assert all(entry.isReadOnly() for entry in grid.entries)
            box = dialog.findChild(QDialogButtonBox)
            standard = QDialogButtonBox.StandardButton
            sync = box.button(standard.Ok)
            assert box.buttons() == [sync]
            assert sync.text() == "Sync now" and sync.isDefault()
            copy = next(
                b for b in dialog.findChildren(QPushButton) if b.text() == "Copy code"
            )
            if key == Qt.Key.Key_Return:
                QTest.keyClick(sync, Qt.Key.Key_Tab)
                assert copy.hasFocus()
                QTest.keyClick(copy, Qt.Key.Key_Return)
                QTest.keyClick(copy, Qt.Key.Key_Tab)
                assert sync.hasFocus()
            else:
                QTest.mouseClick(copy, Qt.MouseButton.LeftButton)
            clipboard.return_value.setText.assert_called_once_with(code)
            assert dialog.isVisible()
            if key is None:
                QTest.mouseClick(sync, Qt.MouseButton.LeftButton)
            else:
                QTest.keyClick(dialog, key)
            assert not dialog.isVisible()
        except Exception as exc:
            errors.append(exc)
            dialog.reject()

    def join():
        dialog = driver.env.app.activeModalWidget()
        try:
            fields = dialog.words.entries
            assert len(fields) == 6 and fields[0].hasFocus()
            assert dialog.join.text() == "Apply code"
            assert "first computer" in dialog.feedback.text()
            assert not dialog.join.isEnabled()
            if action == "type":
                for index, word in enumerate(code.split()):
                    field = fields[index]
                    assert field.hasFocus()
                    QTest.keyClicks(field, word.upper())
                    if index < 5:
                        QTest.keyClick(field, Qt.Key.Key_Tab)
                QTest.keyClick(fields[5], Qt.Key.Key_Backtab)
                assert fields[4].hasFocus()
                QTest.keyClick(fields[4], Qt.Key.Key_Tab)
                assert fields[5].hasFocus()
                fields[5].selectAll()
                QTest.keyClicks(fields[5], "typo")
                assert "word 6" in dialog.feedback.text()
                assert not dialog.join.isEnabled()
                fields[5].selectAll()
                QTest.keyClicks(fields[5], code.split()[-1])
                QTest.keyClick(fields[5], Qt.Key.Key_Tab)
                assert dialog.join.hasFocus()
            elif action == "paste":
                fields[3].insert("one two three")
                assert not dialog.join.isEnabled()
                assert "one word per box" in dialog.feedback.text()
                fields[3].selectAll()
                fields[3].insert(code.upper())
                assert [item.text() for item in fields] == code.split()
            elif action == "older":
                dialog.switch.click()
                assert dialog.legacy.hasFocus()
                dialog.legacy.insert("01" * 16)
            elif action == "legacy_paste":
                fields[0].insert(format_pairing_code("02" * 16))
                assert dialog.legacy.isVisible()
            else:
                QTest.keyClick(fields[0], Qt.Key.Key_Escape)
                return
            assert dialog.join.isEnabled()
            QTest.mouseClick(dialog.join, Qt.MouseButton.LeftButton)
        except Exception as exc:
            errors.append(exc)
            dialog.reject()

    # Simulate the available area of an 800px screen with 150% scaling.
    screen = SimpleNamespace(availableGeometry=lambda: QRect(0, 0, 533, 533))
    details = (
        "Use Rowan · Lv 95 · 857,900 XP · ¥578,299 · 00000002\n"
        "typhlosion Lv 100 · 748 Pokémon · 40 badges · 1,097 items · 205 pending reviews"
    )
    with (
        patch.object(QDialog, "exec", lambda dialog: native_exec(dialog)),
        patch.object(QDialog, "screen", return_value=screen),
    ):
        for action, expected in (
            ("type", " ".join(code.split())),
            ("paste", " ".join(code.split())),
            ("older", "01" * 16),
            ("legacy_paste", format_pairing_code("02" * 16)),
            ("cancel", None),
        ):
            QTimer.singleShot(10, join)
            result = presenter.enter_sync_code()
            if errors:
                raise errors[0]
            assert result == expected
            driver.env.app.processEvents()
        font = driver.env.app.font()
        font.setPointSize(11)
        driver.env.app.setFont(font)
        for choices, conflict in (
            (["Use this save"], False),
            (["Use incoming", "Publish local"], False),
            ([details, "Publish local"], True),
            ([details] * 8 + ["Publish local"], True),
        ):
            for key in (Qt.Key.Key_Return, Qt.Key.Key_Escape, None):
                QTimer.singleShot(10, act)
                selected = presenter.choose_sync(
                    "Compare AnkiSync saves", sample, choices, conflict=conflict
                )
                if errors:
                    raise errors[0]
                assert selected == (len(choices) - 1 if key is None else None)
                driver.env.app.processEvents()
        for key in (Qt.Key.Key_Escape, Qt.Key.Key_Return, None):
            with patch.object(QApplication, "clipboard") as clipboard:
                QTimer.singleShot(10, copy_code)
                selected = presenter.choose_sync(
                    "Pair your computers", sample, ["Sync now"], pairing_code=code
                )
                if errors:
                    raise errors[0]
                assert selected == (None if key == Qt.Key.Key_Escape else 0)

    # Lay out the native warning alongside a real Qt card and answer row.
    mw = driver.aqt.mw
    window = QWidget()
    mw.mainLayout = QVBoxLayout(window)
    card, mw.bottomWeb = QWidget(), QWidget()
    mw.mainLayout.addWidget(card)
    mw.mainLayout.addWidget(mw.bottomWeb)
    window.resize(380, 280)
    window.show()
    mw.state = "review"
    reviewer = driver.services.reviewer
    target = driver.services.db.db_path
    sync = SimpleNamespace(out_of_sync_targets={target.with_name("other.db")})
    driver.services._save_sync = sync
    reviewer.refresh_sync_warning()
    assert mw.mainLayout.count() == 2
    sync.out_of_sync_targets.add(target)
    reviewer.refresh_sync_warning()
    reviewer.refresh_sync_warning()
    driver.env.app.processEvents()
    assert mw.mainLayout.count() == 3
    warning = mw.mainLayout.itemAt(1).widget()
    assert isinstance(warning, SyncWarning) and warning.isVisible()
    assert "OUT OF SYNC" in warning.text()
    assert "irrecoverable data loss" in warning.toolTip()
    assert warning.focusPolicy() == Qt.FocusPolicy.NoFocus
    assert card.geometry().bottom() < warning.y()
    assert warning.geometry().bottom() < mw.bottomWeb.y()
    reviewer.reviewer_reset_life_bar_inject()
    assert warning.isHidden()
    reviewer.refresh_sync_warning()
    sync.out_of_sync_targets.clear()
    reviewer.refresh_sync_warning()
    assert all(w.isHidden() for w in window.findChildren(SyncWarning))
    window.close()
    assert not any(event["type"] == "error" for event in driver.drain_events())
    print(
        "Real Qt: safe defaults, pairing, conflict selection and reviewer warning passed"
    )
    return True


if __name__ == "__main__":
    run_proof()
