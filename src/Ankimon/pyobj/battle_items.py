"""Single-use item picker for the reviewer. The bag owns all item effects."""

import csv
from functools import lru_cache, partial

from PyQt6.QtCore import (
    QEvent,
    QItemSelectionModel,
    QKeyCombination,
    QRect,
    QRectF,
    QSize,
    Qt,
    QTimer,
)
from PyQt6.QtGui import QColor, QFontMetrics, QIcon, QKeySequence, QPainter, QShortcut
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QLayout,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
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
    RoundButton,
    SearchField,
    draw_cursor,
    draw_text,
    pixel_font,
    pixel_label,
    window_color,
)
from .settings import shortcut_labels_visible

_PAGE_KEYS = "1234567890"
_TYPED = {"-": -1, "+": 1, "=": 1}  # Which way a key turns the page
_CHORD = (
    Qt.KeyboardModifier.ControlModifier
    | Qt.KeyboardModifier.AltModifier
    | Qt.KeyboardModifier.MetaModifier
)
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

    ROW, KEY, SPRITE, GAP = 30, 10, 26, 12

    def __init__(self, show_keys, sprites):
        super().__init__()
        self.sprites = sprites
        self.setColumnCount(4)
        self.setColumnHidden(0, not show_keys)
        self.header().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.setHeaderHidden(True)
        self.setRootIsDecorated(False)
        self.setUniformRowHeights(True)
        self.setStyleSheet(
            "QTreeWidget { background: transparent; border: 0; }"
            "QTreeWidget::item { padding: 0; }"
        )
        self.setAttribute(Qt.WidgetAttribute.WA_MacShowFocusRect, False)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setMouseTracking(True)
        self.itemEntered.connect(self.point_at)
        # Qt only redraws some of the columns, but a row is drawn as one piece.
        self.currentItemChanged.connect(lambda: self.viewport().update())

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
            draw_cursor(painter, 0, middle)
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


class _AgainHint(QWidget):
    """ "① Press again to equip", with the number in a circle like the buttons."""

    BADGE, GAP = 18, 6

    def __init__(self, show_key):
        super().__init__()
        self.show_key = show_key
        self.setFixedHeight(RoundButton.HEIGHT + 3)
        self.clear()

    def clear(self):
        self.key = self.text = ""
        self.setAccessibleName("")
        self.setFixedWidth(0)

    def show_for(self, key, text):
        self.key, self.text = key if self.show_key else "", text
        self.setAccessibleName(text)
        badge = self.BADGE + self.GAP if self.key else 0
        text_width = QFontMetrics(pixel_font(12)).horizontalAdvance(text) + 2
        self.setFixedWidth(min(150, badge + text_width))
        self.update()

    def paintEvent(self, event):
        if not self.text:
            return
        painter = QPainter(self)
        rest = self.rect()
        if self.key:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            badge = QRectF(0, (self.height() - self.BADGE) / 2, self.BADGE, self.BADGE)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(RoundButton.FOCUS))
            painter.drawEllipse(badge)
            painter.setPen(QColor("#ffffff"))
            painter.setFont(pixel_font(12, bold=True))
            painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, self.key)
            rest.setLeft(self.BADGE + self.GAP)
        draw_text(painter, rest, self.text, "text-muted", size=12)


class _Shade(QWidget):
    """Dims Anki behind the item box. A click on it closes the box."""

    def __init__(self, box):
        super().__init__(box.parentWidget())
        self.box = box
        self.parentWidget().installEventFilter(self)
        self.setGeometry(self.parentWidget().rect())
        self.show()
        self.raise_()

    def paintEvent(self, event):
        QPainter(self).fillRect(self.rect(), QColor(0, 0, 0, 60))

    def mousePressEvent(self, event):
        event.accept()
        self.box.reject()

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.Type.Resize, QEvent.Type.Move):
            self.setGeometry(watched.rect())
            # The box has no title bar to drag it back with, so keep all of it on the
            # screen, even if Anki's window is smaller.
            place = self.box.rect()
            place.moveCenter(watched.mapToGlobal(watched.rect().center()))
            screen = self.box.screen().availableGeometry()
            place.moveRight(min(place.right(), screen.right()))
            place.moveBottom(min(place.bottom(), screen.bottom()))
            place.moveLeft(max(place.left(), screen.left()))
            place.moveTop(max(place.top(), screen.top()))
            self.box.move(place.topLeft())
        elif event.type() == QEvent.Type.WindowActivate and self.box.isVisible():
            # A click on Anki's title bar doesn't reach this widget. The keys must
            # not go to the card while the box is open.
            QTimer.singleShot(0, self._take_back)
        return super().eventFilter(watched, event)

    def _take_back(self):
        self.box.activateWindow()


class BattleItemsDialog(PixelDialog):
    """It isn't modal: the system would swallow the clicks beside a modal window."""

    def __init__(self, bag, parent):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.silentlyClose = True  # Anki may close it along with the profile.
        self.shade = None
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
        cancel = RoundButton(self.tr_text("battle_item_cancel"))
        self._shortcut("Esc", self.reject)
        cancel.clicked.connect(self.reject)
        footer = QHBoxLayout()
        if not self.choices:
            top.addWidget(pixel_label(self.tr_text("battle_items_empty")))
            footer.addStretch()
            footer.addWidget(cancel)
            top.addLayout(footer)
            return

        self.search = SearchField(self.tr_text("battle_item_search"))
        self.search.installEventFilter(self)
        top.addWidget(self.search)
        show_keys = shortcut_labels_visible("items")
        self.items = _ItemList(
            show_keys, services.settings.get("gui.show_sprites_across_ankimon", True)
        )
        self.items.setAccessibleName(self.windowTitle())
        self.body.addWidget(self.items)
        bottom = self.add_block()
        self.about = About(map(self._explain, self.choices))
        bottom.addWidget(self.about)
        self.previous, self.next = RoundButton("−"), RoundButton("+")
        self.page_label = pixel_label(color="text-bright")
        for button, step, name in (
            (self.previous, -1, "battle_item_previous"),
            (self.next, 1, "battle_item_next"),
        ):
            button.setAccessibleName(self.tr_text(name))
            button.setToolTip(self.tr_text(name))
            button.clicked.connect(partial(self._turn_page, step))
        for part in (self.previous, self.page_label, self.next):
            footer.addWidget(part)
        footer.addStretch()
        self.again = _AgainHint(show_keys)
        footer.addWidget(self.again)
        footer.addSpacing(4)
        footer.addWidget(cancel)
        self.use = RoundButton(self.tr_text("battle_item_equip"))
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
        self.items.itemClicked.connect(self._pick)
        self.picked = None  # The row that was chosen once. Again uses it.
        self.use.clicked.connect(self._use_selected)
        self.search.textChanged.connect(self._filter)
        self._shortcut(QKeySequence.StandardKey.Find, self._find)
        # For when a button has the focus. While the player types, eventFilter
        # takes these keys.
        for key in (*_TYPED, *_PAGE_KEYS):
            self._shortcut(key, partial(self._press, key))
        self._filter("")
        self.search.setFocus()
        # The window always has the size of what is in it.
        self.body.setSizeConstraint(QLayout.SizeConstraint.SetFixedSize)
        self._fit(self.screen().availableGeometry().height() - 60)

    def _fit(self, available):
        """Show all the rows. On a low screen the list is shorter and scrolls."""
        rows = min(len(_PAGE_KEYS), len(self.choices))
        self.items.setFixedHeight(rows * self.items.ROW)
        spare = min(0, available - self.sizeHint().height())
        # Whole rows only, and at least three.
        rows = max(min(rows, 3), rows + spare // self.items.ROW)
        self.items.setFixedHeight(rows * self.items.ROW)

    def event(self, event):
        # A modal window would block the shortcuts that Anki and other add-ons have for
        # the whole application. F11, for one, would make this box full screen.
        if event.type() == QEvent.Type.ShortcutOverride and not self._has_key(event):
            event.accept()
            return True
        return super().event(event)

    def _has_key(self, event):
        # Digits can come from the keypad, and some keyboards need Shift for them.
        also = Qt.KeyboardModifier.KeypadModifier | Qt.KeyboardModifier.ShiftModifier
        key = QKeyCombination(event.modifiers() & ~also, Qt.Key(event.key()))
        return QKeySequence(key) in [s.key() for s in self.findChildren(QShortcut)]

    def showEvent(self, event):
        if self.shade is None and self.parentWidget() is not None:
            self.shade = _Shade(self)
        super().showEvent(event)

    def hideEvent(self, event):
        if self.shade is not None:
            self.shade.hide()
            self.shade.deleteLater()
            self.shade = None
        super().hideEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QColor(128, 128, 128, 110))
        painter.setBrush(window_color())
        edge = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        painter.drawRoundedRect(edge, 12, 12)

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
        header.addWidget(pixel_label(amount, 13))
        layout.addLayout(header)
        layout.addWidget(PixelBar(hp, maximum))

    def _shortcut(self, key, callback):
        # Window-local shortcuts leave Anki's grade and bury keys alone.
        shortcut = QShortcut(QKeySequence(key), self)
        shortcut.setAutoRepeat(False)
        shortcut.activated.connect(callback)

    def _find(self):
        self.search.setFocus()
        self.search.selectAll()

    def _press(self, key):
        """A number picks that row, and − and + turn the page."""
        if key in _TYPED:
            self._turn_page(_TYPED[key])
            return
        row = self.items.topLevelItem(_PAGE_KEYS.index(key))
        if row is not None and row.data(0, Qt.ItemDataRole.UserRole):
            self._pick(row)

    def _pick(self, row):
        """The first number or click moves the cursor to the row. The same one again
        uses the item, which closes the box."""
        if row is self.picked:
            self._use_selected()
            return
        self.items.point_at(row)
        choice = row.data(0, Qt.ItemDataRole.UserRole)
        if choice and choice.usable:
            self.picked = row
            equip = "equip" if choice.action == "equip" else "use"
            self.again.show_for(row.text(0), self.tr_text(f"battle_item_again_{equip}"))

    def _forget_pick(self):
        self.picked = None
        self.again.clear()

    def eventFilter(self, watched, event):
        # The player types into the search field, but the keys of the list work there
        # too. Return presses Use, which is the default button.
        if watched is self.search and event.type() == QEvent.Type.KeyPress:
            if event.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down):
                self.items.keyPressEvent(event)
                return True
            key = event.text()
            if not key and not event.modifiers() & _CHORD:
                # Some tools send a digit's key without its text.
                key = {ord(digit): digit for digit in _PAGE_KEYS}.get(event.key(), "")
            if key in _TYPED or key in tuple(_PAGE_KEYS):
                # Holding a number down must not use the item.
                if not event.isAutoRepeat():
                    self._press(key)
                return True
        return super().eventFilter(watched, event)

    def _filter(self, text):
        # Without spaces and hyphens: "-" turns the page, so it can't be typed.
        def plain(name):
            return normalize_item_identifier(name).replace("-", "")

        query = plain(text)
        self.matches = [
            c
            for c in self.choices
            if not query or query in plain(c.label) or query in plain(c.key)
        ]
        self.page = 0
        self._show_page()

    def _turn_page(self, step):
        page = self.page + step
        if 0 <= page * len(_PAGE_KEYS) < len(self.matches):
            self.page = page
            self._show_page()
        self.search.setFocus()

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
        if row is not self.picked:  # Another column of the same row also counts.
            self._forget_pick()
        choice = row and row.data(0, Qt.ItemDataRole.UserRole)
        usable = bool(choice and choice.usable)
        if not usable and self.use.hasFocus():
            self.search.setFocus()
        self.use.setEnabled(usable)
        equip = choice and choice.action == "equip"
        self.use.setText(
            self.tr_text("battle_item_equip" if equip else "battle_item_use")
        )
        self.about.explain(self._explain(choice) if choice else "")

    def _explain(self, choice):
        about, effect = _describe(choice), self._effect(choice)
        if not about:
            return effect
        # An effect that is too long for its row
        return f"{effect}\n{about}" if _text_width(effect) > EFFECT else about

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
