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
        QVBoxLayout,
        QWidget,
    )

    from harness.real_driver import RealDriver

    # The harness suppresses all blocking dialogs at boot. Re-enable this one.
    native_exec = QDialog.exec
    driver = RealDriver(first_encounter=False)
    from Ankimon.gui_presenter import QtPresenter
    from Ankimon.pyobj.reviewer_messages import SyncWarning
    from Ankimon.sync_code import format_pairing_code

    presenter = QtPresenter()
    sample = (
        "Trainer <b>Test</b>\nLv 10 · 105 XP · ¥455\n\n"
        "These saves have different histories. Choose one complete game. "
        "If you're unsure, cancel and check both computers before playing again."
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
            assert box.button(QDialogButtonBox.StandardButton.Cancel).isDefault()
            confirm = box.button(QDialogButtonBox.StandardButton.Ok)
            if len(choices) > 1:
                assert not confirm.isEnabled()  # focus alone is not selection
                actions = dialog.findChild(QListWidget)
                assert not actions.horizontalScrollBar().isVisible()
                assert (actions.verticalScrollBar().maximum() > 0) == (len(choices) > 6)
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

    code = format_pairing_code("01" * 16)

    def copy_code():
        dialog = driver.env.app.activeModalWidget()
        try:
            assert code in [label.text() for label in dialog.findChildren(QLabel)]
            box = dialog.findChild(QDialogButtonBox)
            standard = QDialogButtonBox.StandardButton
            cancel = box.button(standard.Cancel if first else standard.Close)
            assert cancel.isDefault()
            if first:
                assert cancel.text() == "Sync later"
                assert box.button(standard.Ok).text() == "Sync now"
            copy = next(b for b in box.buttons() if b.text() == "Copy code")
            QTest.mouseClick(copy, Qt.MouseButton.LeftButton)
            clipboard.return_value.setText.assert_called_once_with(code)
            assert dialog.isVisible()
            QTest.keyClick(dialog, Qt.Key.Key_Return)
            assert not dialog.isVisible()
        except Exception as exc:
            errors.append(exc)
            dialog.reject()

    # Simulate the available area of an 800px screen with 150% scaling.
    screen = SimpleNamespace(availableGeometry=lambda: QRect(0, 0, 533, 533))
    details = "Use incoming\nTrainer details · 748 Pokémon · 40 badges · 1,097 items · 205 pending reviews"
    with (
        patch.object(QDialog, "exec", lambda dialog: native_exec(dialog)),
        patch.object(QDialog, "screen", return_value=screen),
    ):
        for choices, conflict in (
            (["Use this save"], False),
            (["Use incoming", "Publish local"], False),
            ([details, "Publish local"], True),
            ([details] * 8 + ["Publish local"], True),
        ):
            for key in (Qt.Key.Key_Return, Qt.Key.Key_Escape, None):
                QTimer.singleShot(10, act)
                selected = presenter.choose_sync(
                    "Test", sample, choices, conflict=conflict
                )
                if errors:
                    raise errors[0]
                assert selected == (len(choices) - 1 if key is None else None)
                driver.env.app.processEvents()
        for first in (True, False):
            with patch.object(QApplication, "clipboard") as clipboard:
                QTimer.singleShot(10, copy_code)
                options = ["Sync now"] if first else []
                selected = presenter.choose_sync(
                    "Pairing code", sample, options, pairing_code=code
                )
                if errors:
                    raise errors[0]
                assert selected is None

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
