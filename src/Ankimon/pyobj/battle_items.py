"""Single-use item picker for the reviewer. The bag owns all item effects."""

import csv
from functools import lru_cache, partial

from PyQt6.QtCore import QEvent, QItemSelectionModel, QRect, QSize, Qt
from PyQt6.QtGui import QFontMetrics, QIcon, QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
)

from ..functions.battle_item_priority import BattleItemChoice, rank_battle_items
from ..functions.hp_recovery import heal_item_amount, heal_item_summary
from ..functions.pokedex_functions import (
    _load_moves_cache,
    load_items_cost_index,
    normalize_item_identifier,
)
from ..localized_text import (
    ability_name,
    current_lang_code,
    item_description,
    item_name,
    move_description,
    move_name,
    stat_name,
)
from ..move_names import normalize_move_id
from ..resources import csv_file_descriptions
from ..reviewer_notifications import reviewer_tooltip
from ..services import services
from ..utils import get_item_sprite_path
from .database_manager import coerce_item_quantity
from .pixel_qt import (
    GUTTER,
    About,
    PixelBar,
    PixelDialog,
    draw_cursor,
    draw_text,
    pixel_font,
    pixel_label,
)
from .settings import shortcut_labels_visible

_PAGE_KEYS = "1234567890"
EFFECT = 190  # The most room that a row has for what the item does


def _battle_items(bag, main, enemy, battle=None):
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
            choices.append(
                BattleItemChoice(key, f"TM · {move_name(key)}", quantity, "tm")
            )
            continue
        action = bag.battle_item_action(key, entry.get("category_id"))
        if action == "equip" and key.lower() == held:
            action = "equipped"
        amount = heal_item_amount(key.lower(), main.max_hp) if action == "heal" else 0
        heal = min(missing, amount)
        choices.append(
            BattleItemChoice(key, item_name(key), quantity, action, heal, amount - heal)
        )

    return rank_battle_items(choices, main, enemy, len(_PAGE_KEYS), battle)


@lru_cache(maxsize=1)
def _english_descriptions():
    """The newest text by item ID. The other languages have files of their own."""
    with open(csv_file_descriptions, newline="", encoding="utf-8") as file:
        return {
            item: " ".join(text.split())
            for item, _version, language, text in csv.reader(file)
            if language == "9"
        }


def _tm_move(key):
    return _load_moves_cache().get(normalize_move_id(key), {})


def _describe(choice):
    key = choice.key
    if choice.action == "unavailable":
        return services.translator.translate("item_effect_unavailable")
    if choice.action == "tm":
        return move_description(key, _tm_move(key).get("shortDesc", ""))
    if choice.action == "heal":
        # The games' own texts promise other amounts, such as 20 HP for a Potion.
        return heal_item_summary(key.lower()) if current_lang_code() == "en" else ""
    row = load_items_cost_index().get(normalize_item_identifier(key), {})
    return item_description(key) or _english_descriptions().get(row.get("id"), "")


def _sprite(choice):
    if choice.action == "tm":
        kind = _tm_move(choice.key).get("type", "normal").lower()
        return QIcon(str(get_item_sprite_path(f"Bag_TM_{kind}_SV_Sprite")))
    return QIcon(str(get_item_sprite_path(choice.key.lower())))


def _text_width(text):
    return QFontMetrics(pixel_font(14)).horizontalAdvance(text) + 2


class _ItemList(QTreeWidget):
    """The bag as a table without lines. Pointing at a row moves the cursor there."""

    ROW, KEY, SPRITE, GAP = 34, 10, 28, 12

    def __init__(self, show_keys, sprites):
        super().__init__()
        self.sprites = sprites
        self.setColumnCount(4)
        self.setColumnHidden(0, not show_keys)
        self.header().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.setHeaderHidden(True)
        self.setRootIsDecorated(False)
        self.setUniformRowHeights(True)
        self.setStyleSheet("QTreeWidget { background: transparent; border: 0; }")
        self.setAttribute(Qt.WidgetAttribute.WA_MacShowFocusRect, False)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setMouseTracking(True)
        self.itemEntered.connect(self.point_at)

    def fit(self, rows):
        # On a low screen the list gets shorter and scrolls with the cursor.
        self.setMinimumHeight(min(rows, 3) * self.ROW)
        self.setMaximumHeight(rows * self.ROW)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)

    def sizeHint(self):
        return QSize(super().sizeHint().width(), self.maximumHeight())

    def point_at(self, row):
        """Move the cursor to a row. Unlike ``setCurrentItem``, also to a disabled one."""
        self.setCurrentItem(row, 0, QItemSelectionModel.SelectionFlag.ClearAndSelect)

    def keyPressEvent(self, event):
        # Qt skips disabled rows, but the dialogue box says why they are disabled.
        step = {Qt.Key.Key_Up: -1, Qt.Key.Key_Down: 1}.get(event.key())
        if step is None:
            super().keyPressEvent(event)
            return
        row = self.topLevelItem(self.indexOfTopLevelItem(self.currentItem()) + step)
        if row is not None:
            self.point_at(row)

    def drawRow(self, painter, option, index):
        row = self.itemFromIndex(index)
        usable, current = not row.isDisabled(), row is self.currentItem()
        ink = "text-bright" if usable else "text-disabled"
        rest = QRect(GUTTER, option.rect.y(), 0, self.ROW)
        rest.setRight(self.viewport().width() - 1)
        middle = rest.y() + self.ROW // 2
        if row.data(0, Qt.ItemDataRole.UserRole) is None:  # No matches
            draw_text(painter, rest, row.text(1), ink)
            return
        if current:
            draw_cursor(painter, 0, middle, "cursor" if self.hasFocus() else "text-off")
        if not self.isColumnHidden(0):
            key = QRect(rest.x(), rest.y(), self.KEY, self.ROW)
            number = "text-muted" if usable else ink
            draw_text(painter, key, row.text(0), number)
            rest.setLeft(rest.x() + self.KEY + self.GAP)
        if self.sprites:
            size = self.SPRITE
            painter.setOpacity(1 if usable else 0.45)
            row.icon(1).paint(painter, rest.x(), middle - size // 2, size, size)
            painter.setOpacity(1)
            rest.setLeft(rest.x() + size + self.GAP)
        effect = QRect(rest)
        effect.setLeft(rest.right() + 1 - min(EFFECT, _text_width(row.text(3))))
        draw_text(painter, effect, row.text(3), ink, right=True)
        quantity = _text_width(row.text(2))
        rest.setRight(effect.x() - self.GAP - quantity - 6)
        name = row.text(1)
        color = "text-active" if current and usable else ink
        draw_text(painter, rest, name, color, bold=current)
        width = QFontMetrics(pixel_font(14, current)).horizontalAdvance(name)
        rest.setLeft(rest.x() + min(width, rest.width()) + 8)
        rest.setWidth(quantity)
        draw_text(painter, rest, row.text(2), "text-muted" if usable else ink)


class BattleItemsDialog(PixelDialog):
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
        top = self.add_block()
        self._add_health(top, main)
        from ..battle_loop import _state

        self.choices = _battle_items(bag, main, services.enemy_pokemon, _state)
        cancel = QPushButton(self.tr_text("battle_item_cancel"))
        cancel.setAutoDefault(False)
        cancel.clicked.connect(self.reject)
        footer = QHBoxLayout()
        if not self.choices:
            top.addWidget(pixel_label(self.tr_text("battle_items_empty")))
            footer.addStretch()
            footer.addWidget(cancel)
            top.addLayout(footer)
            return

        self.search = QLineEdit()
        find = QKeySequence(QKeySequence.StandardKey.Find)
        hint = find.toString(QKeySequence.SequenceFormat.NativeText)
        self.search.setPlaceholderText(f"{self.tr_text('battle_item_search')} ({hint})")
        self.search.setAccessibleName(self.tr_text("battle_item_search"))
        self.search.setClearButtonEnabled(True)
        self.search.installEventFilter(self)
        top.addWidget(self.search)
        show_keys = shortcut_labels_visible("items")
        self.items = _ItemList(
            show_keys, services.settings.get("gui.show_sprites_across_ankimon", True)
        )
        self.items.setAccessibleName(self.windowTitle())
        self.items.fit(min(len(_PAGE_KEYS), len(self.choices)))
        self.body.addWidget(self.items)
        bottom = self.add_block()
        self.about = About()
        bottom.addWidget(self.about)
        self.previous, self.next = QPushButton("‹"), QPushButton("›")
        self.page_label = pixel_label(color="text-bright")
        for button, step, name, key in (
            (self.previous, -1, "battle_item_previous", "−"),
            (self.next, 1, "battle_item_next", "="),
        ):
            name = self.tr_text(name)
            button.setAccessibleName(name)
            button.setToolTip(f"{name} · {key}" if show_keys else name)
            button.setFixedWidth(40)
            button.clicked.connect(partial(self._turn_page, step))
        for part in (self.previous, self.page_label, self.next):
            footer.addWidget(part)
            if len(self.choices) <= len(_PAGE_KEYS):
                part.hide()
        footer.addStretch()
        footer.addWidget(cancel)
        self.use = QPushButton(self.tr_text("battle_item_equip"))
        equip_width = self.use.sizeHint().width()
        self.use.setText(self.tr_text("battle_item_use"))
        # Keep Cancel in its place when the button's word changes.
        self.use.setFixedWidth(max(equip_width, self.use.sizeHint().width()))
        footer.addWidget(self.use)
        bottom.addLayout(footer)
        # Set the default after parenting the buttons. Otherwise Return can
        # activate Cancel while the list has focus.
        self.use.setDefault(True)
        self.items.currentItemChanged.connect(self._selection_changed)
        self.items.itemActivated.connect(self._use_selected)
        self.use.clicked.connect(self._use_selected)
        self.search.textChanged.connect(self._filter)
        self._shortcut(find, self._focus_search)
        self._shortcut("-", partial(self._turn_page, -1))
        self._shortcut("=", partial(self._turn_page, 1))
        for index, key in enumerate(_PAGE_KEYS):
            self._shortcut(key, partial(self._use_number, index))
        self._filter("")
        self.items.setFocus()
        height = self.sizeHint().height()
        self.setMaximumHeight(height)
        if self.screen() is not None:
            height = min(height, self.screen().availableGeometry().height() - 40)
        self.resize(self.width(), height)

    def _add_health(self, block, main):
        hp, maximum = main.current_hp, main.max_hp
        layout = QVBoxLayout()
        layout.setSpacing(6)
        block.addLayout(layout)
        header = QHBoxLayout()
        name = pixel_label(size=18, color="text-bright", bold=True)
        name.setText(
            name.fontMetrics().elidedText(
                main.display_name, Qt.TextElideMode.ElideRight, 180
            )
        )
        header.addWidget(name)
        if self.held:
            held = self.tr_text("battle_item_holding", item=item_name(self.held))
            header.addWidget(pixel_label(held, 13, "text-muted"))
        header.addStretch()
        amount = self.tr_text("battle_item_hp", current=hp, maximum=maximum)
        header.addWidget(pixel_label(amount, 15, "text-bright", bold=True))
        layout.addLayout(header)
        layout.addWidget(PixelBar(hp, maximum))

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

    def _equipment_hint(self, choice):
        match = choice.match
        if match.kind == "attack":
            if normalize_item_identifier(choice.key) == "choice-specs":
                return f"↑ {self.tr_text('battle_item_sp_atk')}"
            return f"↑ {move_name(match.move)}"
        if match.kind == "speed":
            return f"↑ {stat_name('speed')}"
        if match.kind in ("recovery", "xp", "cash"):
            return self.tr_text(f"battle_item_{match.kind}")
        target = (
            ability_name(match.move) if match.kind == "pads" else move_name(match.move)
        )
        return self.tr_text("battle_item_against", target=target)

    def _effect(self, choice):
        action = choice.action
        if action == "heal":
            return self.tr_text("battle_item_heal", amount=choice.heal)
        effect = self.tr_text(
            "battle_item_bag" if action == "tm" else f"battle_item_{action}"
        )
        if choice.match:
            effect = f"{effect} · {self._equipment_hint(choice)}"
        return effect

    def _show_page(self):
        self.items.clear()
        size = len(_PAGE_KEYS)
        start = self.page * size
        pages = (len(self.matches) + size - 1) // size
        self.previous.setEnabled(self.page > 0)
        self.next.setEnabled(self.page + 1 < pages)
        self.page_label.setText(f"{self.page + 1} / {pages}" if pages else "0 / 0")
        rows = []
        for digit, choice in zip(_PAGE_KEYS, self.matches[start : start + size]):
            row = QTreeWidgetItem(
                [digit, choice.label, f"×{choice.quantity}", self._effect(choice)]
            )
            row.setData(0, Qt.ItemDataRole.UserRole, choice)
            if self.items.sprites:
                row.setIcon(1, _sprite(choice))
            row.setDisabled(not choice.usable)
            rows.append(row)
        if not rows:
            # The shortcut column can be hidden, so write in the next one.
            rows = [QTreeWidgetItem(["", self.tr_text("battle_item_no_matches")])]
            rows[0].setDisabled(True)
        for row in rows:
            row.setSizeHint(1, QSize(0, self.items.ROW))
        self.items.addTopLevelItems(rows)
        self.items.point_at(
            next((row for row in rows if not row.isDisabled()), rows[0])
        )

    def _selection_changed(self, row, previous):
        choice = row and row.data(0, Qt.ItemDataRole.UserRole)
        usable = bool(choice and choice.usable)
        if not usable and self.use.hasFocus():
            self.items.setFocus()  # Or else Qt moves it to the search field.
        self.use.setEnabled(usable)
        equip = choice and choice.action == "equip"
        self.use.setText(
            self.tr_text("battle_item_equip" if equip else "battle_item_use")
        )
        if not choice:
            self.about.explain("")
            return
        about, effect = _describe(choice), row.text(3)
        if not about:
            about = effect
        elif _text_width(effect) > EFFECT:  # Cut off in the row
            about = f"{effect}\n{about}"
        self.about.explain(about)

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
