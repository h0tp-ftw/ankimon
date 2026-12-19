"""Single-use item picker for the reviewer. The bag owns all item effects."""

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QProgressBar,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
)

from ..functions.hp_recovery import heal_item_amount
from ..localized_text import item_name
from ..reviewer_notifications import reviewer_tooltip
from ..services import services
from ..utils import get_item_sprite_path
from .database_manager import coerce_item_quantity


def _battle_items(bag, maximum):
    """Offer weaker heals first, then escapes. Keep case-sensitive bag keys."""
    choices = []
    for entry in bag.read_items_file():
        key = entry["item"]
        quantity = coerce_item_quantity(entry["quantity"])
        if not isinstance(key, str) or not quantity or entry["type"] == "TM":
            continue
        identifier = key.lower()
        if identifier in bag.hp_heal_items:
            heal = heal_item_amount(identifier, maximum)
        elif identifier in bag.escape_items:
            heal = None
        else:
            continue
        choices.append((key, quantity, heal))
    return sorted(choices, key=lambda row: (row[2] is None, row[2], row[0].lower()))


class BattleItemsDialog(QDialog):
    def __init__(self, bag, parent):
        super().__init__(parent)
        self.bag = bag
        main = services.main_pokemon
        self.companion_id = main.individual_id
        self.encounter = getattr(
            services.enemy_pokemon, "_ankimon_encounter_token", None
        )
        translate = services.translator.translate
        self.setWindowTitle(translate("battle_items"))
        layout = QVBoxLayout(self)

        self._add_health(layout, main)
        cancel = QDialogButtonBox.StandardButton.Cancel
        buttons = QDialogButtonBox(cancel)
        buttons.button(cancel).setText(translate("battle_item_cancel"))
        buttons.rejected.connect(self.reject)
        choices = _battle_items(bag, main.max_hp)
        if not choices:
            layout.addWidget(QLabel(translate("battle_items_empty")))
            layout.addWidget(buttons)
            return

        self.items = QTreeWidget()
        self._populate_items(choices, main.current_hp, main.max_hp)
        layout.addWidget(self.items)
        use = buttons.addButton(
            translate("battle_item_use"), QDialogButtonBox.ButtonRole.AcceptRole
        )
        # Set the default after parenting the button box to the dialog.
        # Otherwise Qt can assign Return to Cancel while the list has focus.
        layout.addWidget(buttons)
        use.setDefault(True)
        use.setEnabled(False)
        self.items.currentItemChanged.connect(
            lambda row, _: use.setEnabled(row is not None and not row.isDisabled())
        )
        self.items.itemActivated.connect(self._use_selected)
        buttons.accepted.connect(self._use_selected)
        rows = min(7, len(choices))
        self.resize(
            380,
            self.sizeHint().height()
            - self.items.sizeHint().height()
            + self.items.sizeHintForRow(0) * rows
            + 2 * self.items.frameWidth(),
        )

    def _add_health(self, layout, main):
        translate = services.translator.translate
        hp, maximum = main.current_hp, main.max_hp
        header = QHBoxLayout()
        name = QLabel()
        name.setTextFormat(Qt.TextFormat.PlainText)
        name.setStyleSheet("font-size: 15px; font-weight: bold;")
        name.ensurePolished()
        name.setText(
            name.fontMetrics().elidedText(
                main.display_name, Qt.TextElideMode.ElideRight, 240
            )
        )
        header.addWidget(name, 1)
        header.addWidget(
            QLabel(translate("battle_item_hp", current=hp, maximum=maximum))
        )
        layout.addLayout(header)
        health = QProgressBar()
        health.setRange(0, maximum)
        health.setValue(hp)
        health.setTextVisible(False)
        health.setFixedHeight(7)
        health.setStyleSheet(
            "QProgressBar { background: rgba(128, 128, 128, 0.3); border: 0; border-radius: 3px; }"
            "QProgressBar::chunk { background: palette(highlight); border-radius: 3px; }"
        )
        layout.addWidget(health)

    def _populate_items(self, choices, hp, maximum):
        translate = services.translator.translate
        self.items.setColumnCount(3)
        self.items.setHeaderHidden(True)
        self.items.setRootIsDecorated(False)
        self.items.setAlternatingRowColors(True)
        self.items.setUniformRowHeights(True)
        self.items.setIconSize(QSize(30, 30))
        self.items.setStyleSheet("QTreeWidget::item { padding: 5px; }")
        columns = self.items.header()
        columns.setStretchLastSection(False)
        columns.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for column in (1, 2):
            columns.setSectionResizeMode(
                column, QHeaderView.ResizeMode.ResizeToContents
            )
        sprites = services.settings.get("gui.show_sprites_across_ankimon", True)
        missing_hp = maximum - hp if 0 < hp < maximum else 0
        for key, quantity, heal in choices:
            if heal is None:
                effect = translate("battle_item_escape")
            else:
                amount = min(missing_hp, heal)
                effect = translate("battle_item_heal", amount=amount)
            row = QTreeWidgetItem([item_name(key), f"×{quantity}", effect])
            row.setData(0, Qt.ItemDataRole.UserRole, key)
            if sprites:
                row.setIcon(0, QIcon(str(get_item_sprite_path(key.lower()))))
            row.setTextAlignment(
                2, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )
            self.items.addTopLevelItem(row)
            row.setDisabled(heal is not None and not missing_hp)

    def _use_selected(self):
        row = self.items.currentItem()
        if not self.isVisible() or row is None or row.isDisabled():
            return
        key = row.data(0, Qt.ItemDataRole.UserRole)
        # Both combatants are mutated in place. Never spend on a new encounter
        # or a different companion if the review advanced with the picker open.
        enemy = services.enemy_pokemon
        if (
            getattr(self.parent(), "state", None) != "review"
            or enemy.hp <= 0
            or getattr(enemy, "_ankimon_encounter_token", None) is not self.encounter
            or services.main_pokemon.individual_id != self.companion_id
        ):
            self.reject()
            return
        # Close before dispatch. A second activation (even from a nested event
        # loop in an item handler) cannot spend another unit.
        self.accept()
        result = self.bag.dispatch_use(key, from_reviewer=True)
        message = "battle_item_used" if result["ok"] else "battle_item_failed"
        reviewer_tooltip(services.translator.translate(message, item=item_name(key)))
