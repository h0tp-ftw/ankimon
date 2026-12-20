"""Single-use item picker for the reviewer. The bag owns all item effects."""

from functools import partial
from typing import NamedTuple

from PyQt6.QtCore import QEvent, QSize, Qt
from PyQt6.QtGui import QIcon, QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
)

from ..functions.ankimon_hooks_to_poke_engine import battle_item_boosts
from ..functions.battle_abilities import traps_player
from ..functions.hp_recovery import heal_item_amount
from ..functions.pokedex_functions import normalize_item_identifier
from ..localized_text import item_name, move_name
from ..resources import icon_path
from ..reviewer_notifications import reviewer_tooltip
from ..services import services
from ..utils import get_item_sprite_path
from .database_manager import coerce_item_quantity
from .settings import shortcut_labels_visible

_PAGE_KEYS = "1234567890"


class _Choice(NamedTuple):
    key: str
    label: str
    quantity: int
    action: str
    heal: int = 0
    waste: int = 0
    boosted_move: str = ""

    @property
    def usable(self):
        return self.action in ("escape", "equip") or self.heal > 0

    def heal_order(self):
        # Restore as much as possible, wasting as little as possible. Break
        # equal-strength ties by spending from the larger stack first.
        return (-self.heal, self.waste, -self.quantity, self.label.casefold(), self.key)


def _battle_items(bag, main, enemy):
    """Take one battle snapshot so page keys stay stable until the picker closes."""
    missing = max(0, main.max_hp - main.current_hp) if main.current_hp > 0 else 0
    held = (main.held_item or "").lower()
    choices = []
    for entry in bag.read_items_file():
        key = entry["item"]
        quantity = coerce_item_quantity(entry["quantity"])
        if not isinstance(key, str) or not key.strip() or not quantity:
            continue
        if entry["type"] == "TM":
            choices.append(_Choice(key, f"TM · {move_name(key)}", quantity, "tm"))
            continue
        action = bag.battle_item_action(key, entry.get("category_id"))
        if action == "equip" and key.lower() == held:
            action = "equipped"
        amount = heal_item_amount(key.lower(), main.max_hp) if action == "heal" else 0
        heal = min(missing, amount)
        choices.append(
            _Choice(key, item_name(key), quantity, action, heal, amount - heal)
        )

    trapped = traps_player(enemy, main)
    best_heal = min(
        (c for c in choices if c.heal), key=_Choice.heal_order, default=None
    )
    recovery = {"leftovers"}
    if any(t.lower() == "poison" for t in main.type or ()):
        recovery.add("black-sludge")
    if held in recovery:
        recovery.clear()
    boosts = battle_item_boosts(
        main, enemy, [c.key for c in choices if c.action == "equip"]
    )

    def priority(choice):
        if not choice.usable:
            return (8,)
        if choice.action == "escape":
            return (0 if trapped else 5,)
        if choice is best_heal:
            return (1,)
        if choice.heal:
            return (6, choice.heal_order())
        if choice.key.lower() in recovery:
            return (2 if missing else 4,)
        if choice.key in boosts:
            return (3, -boosts[choice.key][0])
        return (7,)

    choices.sort(key=lambda c: (priority(c), c.label.casefold(), c.key))
    return [
        c._replace(boosted_move=boosts[c.key][1]) if c.key in boosts else c
        for c in choices
    ]


class BattleItemsDialog(QDialog):
    def __init__(self, bag, parent):
        super().__init__(parent)
        self.bag = bag
        main = services.main_pokemon
        self.companion_id = main.individual_id
        self.held = main.held_item or ""
        self.save_identity = services.db.identity_token()
        self.encounter = getattr(
            services.enemy_pokemon, "_ankimon_encounter_token", None
        )
        self.tr_text = services.translator.translate
        self.setWindowTitle(self.tr_text("battle_items"))
        self.setWindowIcon(QIcon(str(icon_path)))
        layout = QVBoxLayout(self)
        self._add_health(layout, main)
        cancel = QDialogButtonBox.StandardButton.Cancel
        buttons = QDialogButtonBox(cancel)
        buttons.button(cancel).setText(self.tr_text("battle_item_cancel"))
        buttons.rejected.connect(self.reject)
        self.choices = _battle_items(bag, main, services.enemy_pokemon)
        if not self.choices:
            layout.addWidget(QLabel(self.tr_text("battle_items_empty")))
            layout.addWidget(buttons)
            return

        self.search = QLineEdit()
        find = QKeySequence(QKeySequence.StandardKey.Find)
        hint = find.toString(QKeySequence.SequenceFormat.NativeText)
        self.search.setPlaceholderText(f"{self.tr_text('battle_item_search')} ({hint})")
        self.search.setAccessibleName(self.tr_text("battle_item_search"))
        self.search.setClearButtonEnabled(True)
        self.search.installEventFilter(self)
        layout.addWidget(self.search)
        self.show_keys = shortcut_labels_visible("items")
        self.items = QTreeWidget()
        self._setup_list()
        layout.addWidget(self.items)
        if self.show_keys:
            hint = QLabel(self.tr_text("battle_item_keys"))
            hint.setWordWrap(True)
            layout.addWidget(hint)
        footer = QHBoxLayout()
        previous = self.tr_text("battle_item_previous")
        following = self.tr_text("battle_item_next")
        self.previous = QPushButton(f"−  {previous}" if self.show_keys else previous)
        self.next = QPushButton(f"{following}  =" if self.show_keys else following)
        self.page_label = QLabel()
        for button, step in ((self.previous, -1), (self.next, 1)):
            button.setAutoDefault(False)
            button.clicked.connect(partial(self._turn_page, step))
        footer.addWidget(self.previous)
        footer.addWidget(self.page_label)
        footer.addWidget(self.next)
        footer.addStretch()
        self.use = buttons.addButton(
            self.tr_text("battle_item_use"), QDialogButtonBox.ButtonRole.AcceptRole
        )
        footer.addWidget(buttons)
        layout.addLayout(footer)
        # Set the default after parenting the buttons. Otherwise Return can
        # activate Cancel while the list has focus.
        self.use.setDefault(True)
        self.items.currentItemChanged.connect(self._selection_changed)
        self.items.itemActivated.connect(self._use_selected)
        buttons.accepted.connect(self._use_selected)
        self.search.textChanged.connect(self._filter)
        self._shortcut(find, self._focus_search)
        self._shortcut("-", partial(self._turn_page, -1))
        self._shortcut("=", partial(self._turn_page, 1))
        for index, key in enumerate(_PAGE_KEYS):
            self._shortcut(key, partial(self._use_number, index))
        self._filter("")
        self.items.setFocus()
        rows = min(len(_PAGE_KEYS), len(self.choices))
        self.resize(
            max(440, self.minimumSizeHint().width()),
            self.sizeHint().height()
            - self.items.sizeHint().height()
            + self.items.sizeHintForRow(0) * rows
            + 2 * self.items.frameWidth(),
        )

    def _add_health(self, layout, main):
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
            QLabel(self.tr_text("battle_item_hp", current=hp, maximum=maximum))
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
        if self.held:
            held = QLabel()
            held.setTextFormat(Qt.TextFormat.PlainText)
            held.setText(self.tr_text("battle_item_holding", item=item_name(self.held)))
            layout.addWidget(held)

    def _setup_list(self):
        tree = self.items
        tree.setColumnCount(4)
        tree.setColumnHidden(0, not self.show_keys)
        tree.setHeaderHidden(True)
        tree.setRootIsDecorated(False)
        tree.setAlternatingRowColors(True)
        tree.setUniformRowHeights(True)
        tree.setAllColumnsShowFocus(True)
        tree.setIconSize(QSize(28, 28))
        tree.setStyleSheet("QTreeWidget::item { padding: 4px; }")
        # Sprites have different aspect ratios. Reserve the full icon height
        # even on pages that start with a shorter sprite or a missing icon.
        self.row_size = QSize(
            30, max(tree.iconSize().height(), tree.fontMetrics().height()) + 10
        )
        columns = tree.header()
        columns.setStretchLastSection(False)
        columns.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        for column in (0, 2, 3):
            columns.setSectionResizeMode(
                column, QHeaderView.ResizeMode.ResizeToContents
            )

    def _shortcut(self, key, callback):
        # Window-local shortcuts leave Anki's grade and bury keys alone.
        shortcut = QShortcut(QKeySequence(key), self)
        shortcut.setAutoRepeat(False)
        shortcut.activated.connect(callback)

    def _focus_search(self):
        self.search.setFocus()
        self.search.selectAll()

    def eventFilter(self, watched, event):
        # While typing, digits and hyphens belong to the query. Return or
        # Down takes the user into the results without spending anything.
        if watched is self.search and event.type() == QEvent.Type.KeyPress:
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Down):
                self.items.setFocus()
                return True
        return super().eventFilter(watched, event)

    def _filter(self, text):
        query = normalize_item_identifier(text)
        self.matches = [
            c
            for c in self.choices
            if not query
            or query in normalize_item_identifier(c.label)
            or query in normalize_item_identifier(c.key)
        ]
        self.page = 0
        self._show_page()

    def _turn_page(self, step):
        page = self.page + step
        if 0 <= page * len(_PAGE_KEYS) < len(self.matches):
            self.page = page
            self._show_page()
        self.items.setFocus()

    def _show_page(self):
        self.items.clear()
        self.use.setEnabled(False)
        size = len(_PAGE_KEYS)
        start = self.page * size
        pages = (len(self.matches) + size - 1) // size
        self.previous.setEnabled(self.page > 0)
        self.next.setEnabled(self.page + 1 < pages)
        self.page_label.setText(f"{self.page + 1} / {pages}" if pages else "0 / 0")
        if not self.matches:
            # The shortcut column can be hidden, even for a spanning row.
            row = QTreeWidgetItem(["", self.tr_text("battle_item_no_matches")])
            row.setSizeHint(1, self.row_size)
            self.items.addTopLevelItem(row)
            row.setDisabled(True)
            return
        sprites = services.settings.get("gui.show_sprites_across_ankimon", True)
        for digit, choice in zip(_PAGE_KEYS, self.matches[start : start + size]):
            action = choice.action
            if action == "heal":
                effect = self.tr_text("battle_item_heal", amount=choice.heal)
            else:
                effect = self.tr_text(
                    "battle_item_bag" if action == "tm" else f"battle_item_{action}"
                )
            row = QTreeWidgetItem([digit, choice.label, f"×{choice.quantity}", effect])
            if choice.boosted_move:
                hint = f"{effect} · ↑ {move_name(choice.boosted_move)}"
                row.setToolTip(3, hint)
                row.setText(
                    3,
                    self.items.fontMetrics().elidedText(
                        hint, Qt.TextElideMode.ElideRight, 155
                    ),
                )
            row.setSizeHint(0 if self.show_keys else 1, self.row_size)
            font = row.font(0)
            font.setBold(True)
            row.setFont(0, font)
            row.setToolTip(1, choice.label)
            row.setData(0, Qt.ItemDataRole.UserRole, choice)
            if sprites and action != "tm":
                row.setIcon(1, QIcon(str(get_item_sprite_path(choice.key.lower()))))
            row.setTextAlignment(0, Qt.AlignmentFlag.AlignCenter)
            row.setTextAlignment(
                3, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )
            self.items.addTopLevelItem(row)
            row.setDisabled(not choice.usable)
            if not row.isDisabled() and self.items.currentItem() is None:
                self.items.setCurrentItem(row)

    def _selection_changed(self, row, previous):
        enabled = row is not None and not row.isDisabled()
        self.use.setEnabled(enabled)
        equip = enabled and row.data(0, Qt.ItemDataRole.UserRole).action == "equip"
        self.use.setText(
            self.tr_text("battle_item_equip" if equip else "battle_item_use")
        )

    def _use_number(self, index):
        row = self.items.topLevelItem(index)
        if row is not None and not row.isDisabled():
            self.items.setCurrentItem(row)
            self._use_selected()

    def _use_selected(self):
        row = self.items.currentItem()
        if not self.isVisible() or row is None or row.isDisabled():
            return
        choice = row.data(0, Qt.ItemDataRole.UserRole)
        # Both combatants are mutated in place. Never spend on a new encounter
        # or a different companion if the review advanced with the picker open.
        enemy = services.enemy_pokemon
        if (
            getattr(self.parent(), "state", None) != "review"
            or enemy.hp <= 0
            or getattr(enemy, "_ankimon_encounter_token", None) is not self.encounter
            or services.main_pokemon.individual_id != self.companion_id
            or (services.main_pokemon.held_item or "") != self.held
            or services.db.identity_token() != self.save_identity
        ):
            self.reject()
            return
        # Close before dispatch. A second activation (even from a nested event
        # loop in an item handler) cannot spend another unit.
        self.accept()
        result = self.bag.dispatch_use(choice.key, from_reviewer=True)
        message = (
            "battle_item_equipped_now"
            if choice.action == "equip"
            else "battle_item_used"
        )
        if not result["ok"]:
            message = "battle_item_failed"
        reviewer_tooltip(self.tr_text(message, item=choice.label))
