"""Single-use item picker for the reviewer. The bag owns all item effects."""

import csv
from functools import lru_cache, partial

from PyQt6.QtCore import (
    QEvent,
    QItemSelectionModel,
    QKeyCombination,
    QPoint,
    QPointF,
    QRect,
    QRectF,
    QSize,
    Qt,
    QTimer,
)
from PyQt6.QtGui import (
    QColor,
    QFontMetrics,
    QGuiApplication,
    QIcon,
    QKeySequence,
    QPainter,
    QPainterPath,
    QPen,
    QShortcut,
)
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QLayout,
    QSizePolicy,
    QTreeWidget,
    QTreeWidgetItem,
    QWidget,
)

from ..functions.battle_item_priority import BattleItemChoice, rank_battle_items
from ..functions.hp_recovery import heal_item_amount, heal_item_summary
from ..functions.item_usage import (
    bottle_cap_summary,
    is_non_holdable,
    is_unavailable_in_picker,
)
from ..functions.poke_balls import chance_text
from ..functions.status_cures import curable_statuses, status_cure_summary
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
from ..utils import get_item_sprite_path, is_alive
from .database_manager import coerce_item_quantity
from .pixel_qt import (
    GUTTER,
    WIDTH,
    About,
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
# What the button does with an item. It uses all others.
_VERBS = {"heal": "use", "equip": "equip", "equipped": "unequip"}
EFFECT = 190  # The most room that a row has for what the item does


def _battle_items(bag, main, enemy, battle=None):
    """Take one battle snapshot so page keys stay stable until the picker closes."""
    missing = max(0, main.max_hp - main.current_hp) if main.current_hp > 0 else 0
    held = main.held_item or ""
    equipped = [BattleItemChoice(held, item_name(held), 0, "equipped")] if held else []
    choices = []
    for entry in bag.read_items_file():
        key = entry["item"]
        quantity = coerce_item_quantity(entry["quantity"])
        if not isinstance(key, str) or not key.strip() or not quantity:
            continue
        if entry["type"] == "TM":
            choices.append(
                BattleItemChoice(key, f"TM {move_name(key)}", quantity, "tm")
            )
            continue
        action = bag.battle_item_action(key, entry.get("category_id"))
        is_ball = action in ("ball", "ball_wait")
        if key.lower() == held.lower() and not (
            is_ball or action in ("heal", "cure", "escape")
        ):
            # More of what it holds, which has no other use here. One row is enough.
            more = equipped[0].quantity + quantity
            equipped = [equipped[0]._replace(quantity=more)]
            continue
        amount = heal_item_amount(key.lower(), main.max_hp) if action == "heal" else 0
        heal = min(missing, amount)
        choices.append(
            BattleItemChoice(
                key,
                item_name(key),
                quantity,
                action,
                heal,
                amount - heal,
                chance=bag.catch_chance(key) if is_ball else 0,
                cures=tuple(curable_statuses(key, main)) if main.current_hp > 0 else (),
            )
        )

    size = _page_size(choices)
    choices = rank_battle_items(choices, main, enemy, len(_PAGE_KEYS), battle)
    # What it holds isn't what the player opens the menu for, but has a fixed place:
    # the top of the second page.
    return choices[:size] + equipped + choices[size:]


def _page_size(choices):
    """How many rows a page has: ten, or what there is besides the equipped item."""
    others = sum(choice.action != "equipped" for choice in choices)
    return min(len(_PAGE_KEYS), max(1, others))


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
    held = choice.action == "equipped"
    if choice.action == "unavailable" or (held and is_unavailable_in_picker(key)):
        return services.translator.translate("item_effect_unavailable")
    if held and is_non_holdable(key):  # In an older save
        return services.translator.translate("item_only_from_bag")
    if choice.action == "tm":
        return move_description(key, _tm_move(key).get("shortDesc", ""))
    if choice.action in ("heal", "cure"):
        # The games' own texts promise other amounts, such as 20 HP for a Potion.
        summary = heal_item_summary(key.lower()) if current_lang_code() == "en" else ""
        return status_cure_summary(key) or summary
    row = load_items_cost_index().get(normalize_item_identifier(key), {})
    return (
        bottle_cap_summary(key)
        or item_description(key)
        or _english_descriptions().get(row.get("id"), "")
    )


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
        equipped = row.data(0, Qt.ItemDataRole.UserRole).action == "equipped"
        draw_text(painter, effect, row.text(3), "hp" if equipped else ink, right=True)
        quantity = _text_width(row.text(2))
        rest.setRight(effect.x() - self.GAP - quantity - 6)
        name = row.text(1)
        color = "text-active" if current and usable else ink
        draw_text(painter, rest, name, color, bold=current)
        width = QFontMetrics(pixel_font(14, current)).horizontalAdvance(name)
        rest.setLeft(rest.x() + min(width, rest.width()) + 8)
        rest.setWidth(quantity)
        draw_text(painter, rest, row.text(2), "text-muted" if usable else ink)


class _FooterNote(QWidget):
    """What the Pokémon is holding, small and green beside the main button. Once an item
    is picked, "① Press again to equip" is there instead."""

    MARK, GAP = 18, 6

    def __init__(self, held, icon, show_key):
        super().__init__()
        self.held, self.icon, self.show_key = held, icon, show_key
        self.setFixedHeight(RoundButton.HEIGHT + 3)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.clear()

    def clear(self):
        self.again = False
        self._show("", self.held)

    def ask_again(self, key, text):
        self.again = True
        self._show(key if self.show_key else "", text)

    def _show(self, key, text):
        self.key, self.text = key, text
        self.setAccessibleName(text)
        self.update()

    def paintEvent(self, event):
        if not self.text:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        icon = None if self.again or self.icon.isNull() else self.icon
        room = self.MARK + self.GAP if self.key or icon else 0
        font = QFontMetrics(pixel_font(12))
        rest = self.rect()
        rest.setLeft(
            max(0, self.width() - room - font.horizontalAdvance(self.text) - 2)
        )
        top = (self.height() - self.MARK) // 2
        mark = QRect(rest.x(), top, self.MARK, self.MARK)
        if icon:
            icon.paint(painter, mark)
        elif self.key:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(RoundButton.FOCUS))
            painter.drawEllipse(mark)
            painter.setPen(QColor("#ffffff"))
            painter.setFont(pixel_font(12, bold=True))
            painter.drawText(mark, Qt.AlignmentFlag.AlignCenter, self.key)
        rest.setLeft(rest.x() + room)
        # Green like "Equipped" in the list, and not blue, which looks like a button.
        color = "text-muted" if self.again else "hp"
        draw_text(painter, rest, self.text, color, size=12)


class _Outside(QWidget):
    """All of Anki's window around the item box. A click on it closes the box."""

    def __init__(self, box):
        super().__init__(box.parentWidget())
        self.box = box
        self.parentWidget().installEventFilter(self)
        self.setGeometry(self.parentWidget().rect())
        self.show()
        self.raise_()

    def mousePressEvent(self, event):
        event.accept()
        self.box.reject()

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.Type.Resize, QEvent.Type.Move):
            self.setGeometry(watched.rect())
            self.box.follow.start(60)  # The bottom bar has to lay itself out first.
        elif event.type() == QEvent.Type.WindowActivate and self.box.isVisible():
            # A click on Anki's title bar doesn't reach this widget. The keys must
            # not go to the card while the box is open.
            QTimer.singleShot(0, self._take_back)
        return super().eventFilter(watched, event)

    def _take_back(self):
        self.box.activateWindow()


# The middle of the top edge of the Items button, if it is shown
_BUTTON = """(() => {
    const button = document.querySelector("#ankimon-battle [data-binding=items]");
    const box = button?.getBoundingClientRect();
    return box?.width ? [box.left + box.width / 2, box.top] : null;
})()"""


class BattleItemsDialog(PixelDialog):
    """A quick menu that points at the Items button and goes away after one use.

    It isn't modal: the system would swallow the clicks beside a modal window.
    """

    SHADOW = 16  # The space for it, all around
    ARROW = 8

    def __init__(self, bag, parent):
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.Dialog
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.NoDropShadowWindowHint  # It has its own.
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedWidth(WIDTH + 2 * self.SHADOW)
        margins = self.body.contentsMargins()
        self.body.setContentsMargins(
            margins.left() + self.SHADOW,
            margins.top() + self.SHADOW - 2,
            margins.right() + self.SHADOW,
            margins.bottom() + self.SHADOW - 2,
        )
        self.silentlyClose = True  # Anki may close it along with the profile.
        self.outside = None
        self.arrow = None  # How far from the left it points at the button
        self.follow = QTimer(self)
        self.follow.setSingleShot(True)
        self.follow.timeout.connect(self._ask_bar)
        # For when the bottom bar doesn't answer, such as while it reloads.
        self._fallback = QTimer(self)
        self._fallback.setSingleShot(True)
        self._fallback.timeout.connect(self._place)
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
        from ..battle_loop import _state

        self.choices = _battle_items(bag, main, services.enemy_pokemon, _state)
        self._shortcut("Esc", self.reject)
        show_keys = shortcut_labels_visible("items")
        sprites = services.settings.get("gui.show_sprites_across_ankimon", True)
        held, icon = "", QIcon()
        if self.held:
            held = self.tr_text("battle_item_holding", item=item_name(self.held))
            if sprites:
                icon = QIcon(str(get_item_sprite_path(self.held.lower())))
        self.note = _FooterNote(held, icon, show_keys)
        footer = QHBoxLayout()
        if not self.choices:
            footer.addWidget(pixel_label(self.tr_text("battle_items_empty")))
            footer.addWidget(self.note)
            top.addLayout(footer)
            return

        self.search = SearchField(self.tr_text("battle_item_search"))
        self.search.installEventFilter(self)
        top.addWidget(self.search)
        self.items = _ItemList(show_keys, sprites)
        self.items.setAccessibleName(self.windowTitle())
        self.body.addWidget(self.items)
        # Further from the rows than they are from each other, so that it isn't read as
        # one more, and as far from the buttons.
        self.body.addSpacing(6)
        bottom = self.add_block(spacing=14)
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
        footer.addWidget(self.note)
        footer.addSpacing(4)
        self.use = RoundButton("")
        widths = []
        for verb in _VERBS.values():
            self.use.setText(self.tr_text(f"battle_item_{verb}"))
            widths.append(self.use.sizeHint().width())
        # Keep the note in its place when the button's word changes.
        self.use.setFixedWidth(max(widths))
        footer.addWidget(self.use)
        bottom.addLayout(footer)
        # Set the default after parenting the buttons. Otherwise Return can turn the
        # page while the list has focus.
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

    def _fit(self, available):
        """Show all the rows. On a low screen the list is shorter and scrolls."""
        rows = _page_size(self.choices)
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
        super().showEvent(event)
        if self.outside is None and self.parentWidget() is not None:
            self.outside = _Outside(self)
            # It takes the keys at once, but is only seen in its place.
            self.setWindowOpacity(0)
            self._ask_bar()

    def hideEvent(self, event):
        self.follow.stop()
        self._fallback.stop()
        if self.outside is not None:
            self.outside.hide()
            self.outside.deleteLater()
            self.outside = None
        super().hideEvent(event)

    def _bar(self):
        """Anki's bottom bar, unless it is hidden. Then Anki keeps it 1 pixel high."""
        bar = getattr(self.parentWidget(), "bottomWeb", None)
        if not isinstance(bar, QWidget) or not bar.isVisible():
            return None
        return None if getattr(bar, "hidden", False) else bar

    def _ask_bar(self):
        """Ask the bottom bar where its Items button is, then go there."""
        bar = self._bar()
        if not hasattr(bar, "evalWithCallback"):
            self._place()
            return
        self._fallback.start(150)
        bar.evalWithCallback(
            _BUTTON, lambda spot: self._place(spot) if is_alive(self) else None
        )

    def _place(self, spot=None):
        """Open above ``spot`` in the bottom bar, or else above the middle of it."""
        self._fallback.stop()
        if not self.isVisible():
            return
        window, bar = self.parentWidget(), self._bar()
        inside = QRect(window.mapToGlobal(QPoint(0, 0)), window.size())
        if spot and bar:
            zoom = bar.zoomFactor()
            target = bar.mapToGlobal(QPoint(*(round(value * zoom) for value in spot)))
        else:
            spot = None
            target = QPoint(inside.center().x(), inside.bottom())
            if bar:
                target = bar.mapToGlobal(QPoint(bar.width() // 2, 0))
        # All of it stays on the screen. It can be higher than Anki's window, and goes
        # down over the button if there is no room above it.
        screen = window.screen().availableGeometry()
        wanted = target.y() - self.ARROW - 3
        bottom = min(wanted, screen.bottom()) + self.SHADOW
        if self.choices:
            self._fit(screen.height() + self.SHADOW)
        self.body.activate()
        size = self.sizeHint() if self.choices else self.size()
        place = QRect(QPoint(0, 0), size)
        place.moveBottom(bottom)
        place.moveLeft(target.x() - size.width() // 2)
        for area in (inside, screen):  # In Anki's window if that is wide enough
            if area.width() >= size.width():
                place.moveRight(min(place.right(), area.right()))
                place.moveLeft(max(place.left(), area.left()))
        place.moveTop(max(place.top(), screen.top()))
        self.arrow = None
        # Wayland decides itself where a window goes.
        wayland = QGuiApplication.platformName().startswith("wayland")
        if spot and place.bottom() == wanted + self.SHADOW and not wayland:
            corner = self.SHADOW + 12 + self.ARROW
            self.arrow = min(
                max(target.x() - place.left(), corner), size.width() - corner
            )
        self.move(place.topLeft())
        self.setWindowOpacity(1)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        space = self.SHADOW - 0.5
        box = QRectF(self.rect()).adjusted(space, space, -space, -space)
        shape = QPainterPath()
        shape.addRoundedRect(box, 12, 12)
        if self.arrow is not None:
            tip = QPointF(self.arrow, box.bottom() + self.ARROW)
            side = QPointF(self.ARROW + 1, self.ARROW + 1)
            arrow = QPainterPath(tip)
            arrow.lineTo(tip - side)
            arrow.lineTo(tip.x() + side.x(), tip.y() - side.y())
            arrow.closeSubpath()
            shape = shape.united(arrow)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        # Softer and softer. The arrow has none, because the button is right below it.
        for width in range(2, 2 * self.SHADOW - 2, 4):
            painter.setPen(QPen(QColor(0, 0, 0, 7), width))
            painter.drawRoundedRect(box.translated(0, 1), 12, 12)
        painter.setPen(QColor(128, 128, 128, 110))
        painter.setBrush(window_color())
        painter.drawPath(shape)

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
            verb = _VERBS.get(choice.action, "use")
            self.note.ask_again(row.text(0), self.tr_text(f"battle_item_again_{verb}"))

    def _forget_pick(self):
        self.picked = None
        self.note.clear()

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
        if 0 <= page * _page_size(self.choices) < len(self.matches):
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
        if choice.cures and not choice.heal:
            return self.tr_text("battle_item_cure")
        if action == "cure":
            return ""  # There is nothing for it to cure now.
        if action == "heal":
            return self.tr_text("battle_item_heal", amount=choice.heal)
        if action == "ball":
            return self.tr_text("battle_item_ball", chance=chance_text(choice.chance))
        if choice.match:
            return self._equipment_hint(choice)  # The button says "Equip".
        return self.tr_text(
            "battle_item_bag" if action == "tm" else f"battle_item_{action}"
        )

    def _show_page(self):
        self.items.clear()
        size = _page_size(self.choices)
        start = self.page * size
        pages = (len(self.matches) + size - 1) // size
        self.previous.setEnabled(self.page > 0)
        self.next.setEnabled(self.page + 1 < pages)
        self.page_label.setText(f"{self.page + 1} / {pages}" if pages else "0 / 0")
        rows = []
        for digit, choice in zip(_PAGE_KEYS, self.matches[start : start + size]):
            row = QTreeWidgetItem(
                [
                    digit,
                    choice.label,
                    f"×{choice.quantity}" if choice.quantity else "",
                    self._effect(choice),
                ]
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
        verb = _VERBS.get(choice and choice.action, "use")
        self.use.setText(self.tr_text(f"battle_item_{verb}"))
        self.about.explain(self._explain(choice) if choice else "")

    def _explain(self, choice):
        if choice.action == "ball_wait":
            return self.tr_text("ball_wait")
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
        if choice.action == "equipped":
            done = self.bag.unequip_for_battle()
        else:
            result = self.bag.dispatch_use(
                choice.key,
                from_reviewer=True,
                expected_chance=choice.chance if choice.action == "ball" else None,
            )
            if "new_chance" in result:
                failed = self.tr_text("battle_item_failed", item=choice.label)
                updated = self._effect(choice._replace(chance=result["new_chance"]))
                reviewer_tooltip(f"{failed} {updated}")
                return
            done = result["ok"]
            if choice.action == "ball":
                # A catch has shown its own message already.
                if not result.get("caught") and result["message"]:
                    reviewer_tooltip(result["message"])
                return
        message = {
            "equip": "battle_item_equipped_now",
            "equipped": "battle_item_unequipped_now",
        }.get(choice.action, "battle_item_used")
        if not done:
            message = "battle_item_failed"
        reviewer_tooltip(self.tr_text(message, item=choice.label))
