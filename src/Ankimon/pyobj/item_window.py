import copy
import random
import csv
import time
from typing import Any, Optional

from aqt import mw
from aqt.qt import (
    QGridLayout,
    QPixmap,
    Qt,
)
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
    QHBoxLayout,
    QComboBox,
    QLineEdit,
    QScrollArea,
    QInputDialog,
)

from ..pyobj.evolution_window import EvoWindow
from ..pyobj.InfoLogger import ShowInfoLogger
from ..pyobj.pokemon_obj import PokemonObject
from ..pyobj.settings import Settings
from ..pyobj.starter_window import StarterWindow

from ..business import get_id_and_description_by_item_name
from ..functions.pokedex_functions import (
    get_capture_rate,
    get_pretty_name_for_id,
    get_pretty_name_for_name,
    get_species_id,
    get_time_of_day,
    safe_int,
    search_pokedex,
    search_pokedex_by_id,
    return_id_for_item_name,
    check_evolution_by_item,
    find_details_move,
    item_evolution_time_requirement,
)

from ..resources import icon_path, csv_file_items_cost, poke_evo_path
from ..functions.badges_functions import (
    HEALING_BADGE,
    check_for_badge,
    receive_badge,
)
from ..functions.encounter_data import FOSSIL_HALVES, FOSSIL_PAIRS, FOSSILS
from ..functions import rotom
from ..functions.poke_balls import POKE_BALLS, catch_chance, chance_text
from ..functions.pokemon_functions import save_fossil_pokemon
from ..functions.encounter_persistence import (
    changes_encounter,
    encounter_to_dict,
    has_live_encounter,
)
from ..functions.ev_items import (
    VITAMINS,
    WINGS,
    MOCHI,
    CANDIES,
    EV_REDUCING_BERRIES,
    FRESH_START_MOCHI,
    apply_ev_item,
    apply_ev_reducing_berry,
    is_ev_reducing_berry,
)
from ..functions.hp_recovery import HEAL_ITEMS, USER_ACTION_WAIT_MS, heal_item_amount
from ..functions.item_usage import (
    BAG_ONLY_ITEMS,
    is_non_holdable,
    is_unavailable_in_picker,
)
from ..functions.status_cures import (
    STATUS_CURE_ITEMS,
    STATUS_NAMES,
    curable_statuses,
    cures_status,
    item_key,
    status_cure_summary,
)
from ..localized_text import item_name as localized_item_name
from ..move_names import format_move_name
from ..services import services
from ..utils import get_item_sprite_path, play_effect_sound, is_alive
from .error_handler import show_warning_with_traceback

# At the moment when I write this line, "UserRole" is defined as UserRole 1000 in the Ankimon __init__.py file. IDK what it's about.
UserRole = 1000


def _item_title(item_name: str) -> str:
    return item_name.replace("-", " ").title()


_STAT_LABELS = {
    "hp": "HP",
    "atk": "Attack",
    "def": "Defense",
    "spa": "Sp. Atk",
    "spd": "Sp. Def",
    "spe": "Speed",
}


def _shown_name(item_name: str) -> str:
    return localized_item_name(item_name, _item_title(item_name))


class ItemWindow(QWidget):
    def __init__(
        self,
        logger: ShowInfoLogger,
        settings_obj: Settings,
        main_pokemon: PokemonObject,
        enemy_pokemon: PokemonObject,
        achievements: dict[str, bool],
        starter_window: StarterWindow,
        evo_window: EvoWindow,
    ):
        super().__init__()
        self.logger: ShowInfoLogger = logger
        self.settings_obj: Settings = settings_obj
        self.main_pokemon: PokemonObject = main_pokemon
        self.enemy_pokemon: PokemonObject = enemy_pokemon
        self.achievements: dict[str, bool] = achievements
        self.starter_window: StarterWindow = starter_window
        self.evo_window: EvoWindow = evo_window
        self._item_action_in_progress = False
        self._pokemon_choices_cache = None
        self.initUI()

    def initUI(self):
        # Flat amounts only; Check_Heal_Item scales them to the Pokémon's max HP.
        self.hp_heal_items = {name: flat for name, (flat, _) in HEAL_ITEMS.items()}

        self.fossil_pokemon = dict(FOSSILS)

        # Vitamins/wings/mochi/candies/EV berries: covered by functions.ev_items,
        # not a literal dict here — this set is only for the "is it one of these"
        # branch below.
        self.ev_items = (
            set(VITAMINS)
            | set(WINGS)
            | set(MOCHI)
            | set(CANDIES)
            | set(EV_REDUCING_BERRIES)
            | {FRESH_START_MOCHI}
        )

        self.poke_balls = set(POKE_BALLS)

        self.escape_items = {
            "poke-doll": True,
            "poke-toy": True,
            "smoke-ball": True,
            "fluffy-tail": True,
        }

        self.evolution_items = set()
        self.load_evolution_items()

        self.setWindowIcon(QIcon(str(icon_path)))  # Add a Pokeball icon
        self.setWindowTitle("Itembag")
        self.layout = QVBoxLayout()  # Main layout is now a QVBoxLayout

        # Search Filter
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Search Items...")
        self.search_edit.returnPressed.connect(self.filter_items)
        self.search_button = QPushButton("Search")
        self.search_button.clicked.connect(self.filter_items)

        # Add dropdown menu for generation filtering
        self.category = QComboBox()
        self.category.addItem("All")
        self.category.addItems(["Fossils", "TMs and HMs", "Heal", "Evolution Items"])
        self.category.currentIndexChanged.connect(self.filter_items)

        # Add widgets to layout
        filter_layout = QHBoxLayout()
        filter_layout.addWidget(self.search_edit)
        filter_layout.addWidget(self.search_button)
        filter_layout.addWidget(self.category)
        self.layout.addLayout(filter_layout)

        # Create the scroll area and its properties
        self.scrollArea = QScrollArea(self)
        self.scrollArea.setWidgetResizable(True)

        # Create a widget and layout for content inside the scroll area
        self.contentWidget = QWidget()
        self.contentLayout = QGridLayout()  # The layout for items

        # FIX 1: Set equal column stretches for consistent column widths
        self.contentLayout.setColumnStretch(0, 1)  # Column 0 gets stretch factor 1
        self.contentLayout.setColumnStretch(1, 1)  # Column 1 gets stretch factor 1
        self.contentLayout.setColumnStretch(2, 1)  # Column 2 gets stretch factor 1

        # FIX 2: Set minimum column widths to ensure consistent sizing
        min_column_width = 200  # Adjust this value as needed
        self.contentLayout.setColumnMinimumWidth(0, min_column_width)
        self.contentLayout.setColumnMinimumWidth(1, min_column_width)
        self.contentLayout.setColumnMinimumWidth(2, min_column_width)

        # Set uniform spacing
        self.contentLayout.setHorizontalSpacing(10)
        self.contentLayout.setVerticalSpacing(10)

        self.contentWidget.setLayout(self.contentLayout)

        # Add the content widget to the scroll area
        self.scrollArea.setWidget(self.contentWidget)

        # Add the scroll area to the main layout
        self.layout.addWidget(self.scrollArea)
        self.setLayout(self.layout)

        # FIX 3: Increase initial window size to better accommodate 3 columns
        # Calculate appropriate width: 3 columns * min_width + spacing + margins
        initial_width = (
            3 * min_column_width + 2 * 10 + 40
        )  # 3 cols + 2 spacings + margins
        initial_height = 600  # Increased from 500
        self.resize(initial_width, initial_height)

    def renewWidgets(self):
        if not is_alive(self.contentLayout):
            return
        # Clear the existing widgets from the content layout
        for i in reversed(range(self.contentLayout.count())):
            widget = self.contentLayout.itemAt(i).widget()
            if widget:
                widget.deleteLater()
        row, col = 0, 0
        max_items_per_row = 3

        itembag_list = self._normalize_item_entries(self.read_items_file())
        if not itembag_list:  # Simplified check
            empty_label = QLabel("You don't own any items yet.")
            self.contentLayout.addWidget(empty_label, 1, 1)
        else:
            for item in itembag_list:
                try:
                    item_widget = self.ItemLabel(
                        item["item"], item["quantity"], item.get("type")
                    )
                    item_widget.setMinimumWidth(180)
                    self.contentLayout.addWidget(item_widget, row, col)
                    col += 1
                    if col >= max_items_per_row:
                        row += 1
                        col = 0
                except Exception as e:
                    self.logger.log("error", f"Skipping invalid item '{item}': {e}")

    def filter_items(self):
        # Same stale-cached-window-after-reload guard as renewWidgets(): a search
        # box / category-dropdown callback can fire against a window whose C++
        # contentLayout was already deleted, so bail before touching it.
        if not is_alive(self.contentLayout):
            return
        search_text = self.search_edit.text().lower()
        category_index = self.category.currentIndex()
        # Clear the existing widgets from the content layout
        for i in reversed(range(self.contentLayout.count())):
            widget = self.contentLayout.itemAt(i).widget()
            if widget:
                widget.deleteLater()
        row, col = 0, 0
        max_items_per_row = 3

        filtered_items = self._normalize_item_entries(self.read_items_file())
        if not filtered_items:
            empty_label = QLabel("You don't own any items yet.")
            self.contentLayout.addWidget(empty_label, 1, 1)
            return

        try:
            # The normalized rows have string names. Keep the original spelling
            # for ItemLabel and the eventual case-sensitive inventory charge.
            categories = {
                1: FOSSIL_HALVES.union(self.fossil_pokemon),
                3: self.hp_heal_items.keys() | STATUS_CURE_ITEMS.keys(),
                4: self.evolution_items,
                5: self.poke_balls,
            }
            if category_index == 2:
                filtered_items = [
                    item for item in filtered_items if item.get("type") == "TM"
                ]
            elif category_index in categories:
                members = categories[category_index]
                # Old stacks of healing items can have the display name.
                fold = item_key if category_index == 3 else str.lower
                filtered_items = [
                    item for item in filtered_items if fold(item["item"]) in members
                ]

            # Now filter by search
            filtered_items = list(
                filter(lambda item: search_text in item["item"].lower(), filtered_items)
            )
        except Exception as e:
            filtered_items = []
            self.logger.log_and_showinfo("error", f"Error filtering items: {e}")

        if not filtered_items:
            empty_label = QLabel("Empty Search")
            self.contentLayout.addWidget(empty_label, 1, 1)
            return

        for item in filtered_items:
            try:
                item_widget = self.ItemLabel(
                    item["item"], item["quantity"], item.get("type")
                )
                item_widget.setMinimumWidth(180)
                self.contentLayout.addWidget(item_widget, row, col)
                col += 1
                if col >= max_items_per_row:
                    row += 1
                    col = 0
            except Exception as e:
                self.logger.log("error", f"Skipping invalid item '{item}': {e}")

    def give_held_item(self, comboBox, item_name):
        individual_id = comboBox.itemData(comboBox.currentIndex(), role=UserRole)
        self._give_held_item_by_id(individual_id, item_name)

    def _give_held_item_by_id(self, individual_id, item_name):
        if is_non_holdable(item_name):
            self.logger.log_and_showinfo(
                "error", f"{item_name} cannot be given to a pokemon"
            )
            return

        if not individual_id:
            self.logger.log_and_showinfo("error", "No Pokemon selected.")
            return
        try:
            db = services.db
            target_pokemon_data = db.get_pokemon(individual_id)

            if target_pokemon_data:
                pokemon_obj = PokemonObject.from_dict(target_pokemon_data)
                pokemon_obj.give_held_item(item_name)

                # Sync the main_pokemon singleton if it's the target
                if (
                    self.main_pokemon
                    and self.main_pokemon.individual_id == individual_id
                ):
                    self.main_pokemon.held_item = item_name

                self.logger.log_and_showinfo(
                    "info",
                    f"{item_name} was given to {get_pretty_name_for_name(target_pokemon_data.get('name'))}.",
                )
                self.renewWidgets()
                self._refresh_shell()
            else:
                self.logger.log_and_showinfo("error", "Could not find Pokemon data.")

        except Exception as e:
            self.logger.log_and_showinfo("error", f"Error giving item: {e}")

    @staticmethod
    def _refresh_shell():
        """Bring an open Ankimon screen, such as the Pokémon PC, up to date."""
        try:
            from ..singletons import notify_stats_changed

            notify_stats_changed()
        except Exception:
            pass

    def ItemLabel(self, item_name: str, quantity: int, item_type: Optional[str]):
        item_frame = QVBoxLayout()  # itemframe
        info_item_button = QPushButton("More Info")
        info_item_button.clicked.connect(lambda: self.more_info_button_act(item_name))

        from ..localized_text import item_name as _item_name, move_name as _move_name

        if item_type == "TM":
            # TM labels are "TM: <Move Name>" — localize the move.
            item_name_for_label = f"TM: {_move_name(item_name, item_name.replace('-', ' ').title())} x{quantity}"
        else:
            _pretty = item_name.replace("-", " ").capitalize()
            item_name_for_label = f"{_item_name(item_name, _pretty)} x{quantity}"
        item_name_label = QLabel(item_name_for_label)
        item_name_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        if item_type == "TM":
            details = find_details_move(item_name)
            if not details or "type" not in details:
                self.logger.log_and_showinfo(
                    "error",
                    f"Report the following: Missing details for item: {item_name!r}",
                )
                tm_type = "normal"
            else:
                tm_type = details["type"].lower()

            item_file_path = get_item_sprite_path(f"Bag_TM_{tm_type}_SV_Sprite")
        else:
            item_file_path = get_item_sprite_path(item_name)
        item_picture_pixmap = QPixmap(str(item_file_path))
        item_picture_pixmap_scaled = item_picture_pixmap.scaled(
            96,
            96,
            Qt.AspectRatioMode.KeepAspectRatio,  # Important: Keeps the image from stretching
        )
        item_picture_label = QLabel()
        item_picture_label.setPixmap(item_picture_pixmap_scaled)
        item_picture_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        item_frame.addWidget(item_picture_label)
        item_frame.addWidget(item_name_label)

        # Lookup tables use lowercase identifiers. Click handlers need the
        # exact inventory key, including the case of sprite-derived drops.
        name = item_name.lower()
        if item_key(name) in self.hp_heal_items or cures_status(name):
            use_item_button = QPushButton("Heal Mainpokemon")
            hp_heal = self.hp_heal_items.get(item_key(name), 0)
            # Resolve the main Pokemon inside the handler, not in the lambda:
            # ``self.main_pokemon.name`` here is evaluated on click and raises
            # before the no-main guard in Check_Heal_Item can report anything.
            use_item_button.clicked.connect(
                lambda: self._heal_main_pokemon(item_name, hp_heal)
            )
        elif name in self.fossil_pokemon:
            fossil_id = self.fossil_pokemon[name]
            fossil_pokemon_name = search_pokedex_by_id(fossil_id)
            use_item_button = QPushButton(
                f"Evolve Fossil to {fossil_pokemon_name.capitalize()}"
            )
            use_item_button.clicked.connect(
                lambda: self.Evolve_Fossil(item_name, fossil_id, fossil_pokemon_name)
            )
        elif name in FOSSIL_HALVES:
            use_item_button = QPushButton("Combine with another fossil")
            use_item_button.clicked.connect(lambda: self._show_fossil_pair(item_name))
        elif name == rotom.CATALOG:
            use_item_button = QPushButton("Change a Rotom's form")
            use_item_button.clicked.connect(self._show_rotom_change)
        elif name in self.escape_items:
            use_item_button = QPushButton("Escape from battle")
            use_item_button.clicked.connect(lambda: self.Handle_EscapeItem(item_name))
        elif name in self.poke_balls:
            use_item_button = QPushButton("Try catching wild Pokemon")
            use_item_button.clicked.connect(lambda: self.Handle_Pokeball(item_name))
        elif item_type == "TM":
            use_item_button = QLabel()

            # FIX: Remove indentation by using textwrap.dedent() or reformatting the string
            import textwrap

            description_text = f"""Allows the user to teach {item_name.replace("-", " ").title()} to Pokémon that can learn this move.\n\nTeaching the move doesn't consume the TM."""

            info_item_button = QLabel(textwrap.dedent(description_text).strip())

            # Enable word wrapping for TM description
            info_item_button.setWordWrap(True)
            # Optional: Set alignment for better appearance
            info_item_button.setAlignment(Qt.AlignmentFlag.AlignTop)

        elif name in self.evolution_items:
            use_item_button = QPushButton("Evolve Pokemon")
            use_item_button.clicked.connect(
                lambda: self._prompt_and_check_evo_item(item_name)
            )
        elif item_key(name) in self.ev_items:
            key = item_key(name)
            if key == FRESH_START_MOCHI:
                label = "Reset EVs"
            elif is_ev_reducing_berry(name):
                label = "Lower EV & Raise Friendship"
            else:
                label = "Train Mainpokemon's EVs"
            use_item_button = QPushButton(label)
            use_item_button.clicked.connect(lambda: self._use_ev_item(item_name))
        elif is_unavailable_in_picker(name):
            use_item_button = QLabel(
                services.translator.translate("battle_item_unavailable")
            )
            use_item_button.setAlignment(Qt.AlignmentFlag.AlignCenter)
        elif name == "shiny-charm":
            use_item_button = QLabel("Passive (Key Item)")
            use_item_button.setAlignment(Qt.AlignmentFlag.AlignCenter)
        else:
            use_item_button = QPushButton("Give Item To Pokemon")
            use_item_button.clicked.connect(
                lambda: self._prompt_and_give_held_item(item_name)
            )

        item_frame.addWidget(use_item_button)
        item_frame.addWidget(info_item_button)
        item_frame_widget = QWidget()
        item_frame_widget.setLayout(item_frame)

        return item_frame_widget

    def battle_item_action(self, item_name, category_id=None):
        """Classify bag rows for the reviewer without opening the full bag."""
        from ..functions.pokedex_functions import (
            load_items_cost_index,
            normalize_item_identifier,
        )

        name = item_name.lower()
        if category_id == 37:
            return "bag"
        if item_key(name) in self.hp_heal_items:
            return "heal"
        if cures_status(name):
            return "cure"
        if name in self.escape_items or name in self.poke_balls:
            if not has_live_encounter(services.db, self.enemy_pokemon):
                return "unavailable"
            if name in self.escape_items:
                return "escape"
            return "ball_wait" if self.enemy_pokemon.ball_thrown else "ball"
        if is_unavailable_in_picker(name):
            return "unavailable"
        if name == "shiny-charm":
            return "passive"
        if item_key(name) in BAG_ONLY_ITEMS:
            return "bag"
        # Legacy and mixed-case drops may lack category metadata. Use the
        # catalogue to distinguish equipment from e.g. Revives and TMs.
        if not isinstance(category_id, int):
            row = load_items_cost_index().get(normalize_item_identifier(name), {})
            category_id = int(row.get("category_id") or 0)
        # items.csv groups held items in 12–19. Battle items (including X
        # items), scarves, Mega Stones, memories and held Z-Crystals have
        # separate categories. Equipping never invokes an evolution.
        if category_id in (1, 36, 43, 44, 45, 46) or 12 <= category_id <= 19:
            return "equip"
        return "bag"

    def _equip_for_battle(self, item_name):
        """Swap the active companion's held item without a second target picker.

        With None it gives its item back to the bag and holds nothing.
        """
        from ..battle_loop import _state
        from ..events import events
        from ..poke_engine_hooks import sync_active_pokemon_item
        from ..functions.item_wishlist import drop_reached_goal
        from ..functions.mobile_sync import mobile_sync_guard
        from ..functions.pokedex_functions import (
            load_items_cost_index,
            normalize_item_identifier,
        )
        from ..singletons import notify_stats_changed

        main, db = self.main_pokemon, services.db
        with mobile_sync_guard():
            identity = db.identity_token()
            saved = db.get_main_pokemon()
            if not saved or saved.get("individual_id") != main.individual_id:
                return False
            old = saved.get("held_item") or ""
            if old != (main.held_item or "") or old.lower() == (item_name or "").lower():
                return False
            returned = None
            if old:
                # The last copy may have left the bag when it was equipped.
                # Reuse cached catalogue data when recreating the stack.
                row = load_items_cost_index().get(normalize_item_identifier(old), {})
                returned = {
                    key: int(row[key]) if row.get(key) else None
                    for key in (
                        "id",
                        "category_id",
                        "cost",
                        "fling_power",
                        "fling_effect_id",
                    )
                }
                returned["item_name"] = old
            everstone = (item_name or "").lower() == "everstone"
            if not db.consume_item_and_save_main_pokemon(
                item_name,
                dict(saved, held_item=item_name, everstone=everstone),
                expected_pokemon_data=saved,
                expected_db_identity=identity,
                return_held_item=returned,
            ):
                return False
            main.held_item = item_name
            main.everstone = everstone
        if old:
            drop_reached_goal(old)
        try:
            sync_active_pokemon_item(_state.new_state, main)
            events.emit(
                "stats_changed",
                source="held_item",
                pokemon=main.individual_id,
                item=item_name,
            )
            done = f"equipped {item_name}" if item_name else f"gave back {old}"
            self._report_item_use(f"{get_pretty_name_for_name(main.name)} {done}.", True)
            notify_stats_changed()
            services.reviewer.refresh_hud()
        except Exception as exc:
            self.logger.log(
                "warning", f"Item equipped but the display could not refresh: {exc}"
            )
        return True

    def unequip_for_battle(self):
        """Put the active companion's held item back in the bag."""
        try:
            return self._equip_for_battle(None)
        except Exception as exc:
            self.logger.log("error", f"Could not take the held item back: {exc}")
            return False

    def dispatch_use(
        self,
        item_name: str,
        item_type: Optional[str] = None,
        *,
        from_reviewer: bool = False,
        expected_chance: Optional[float] = None,
    ) -> dict:
        """Invoke the right use-action for an item without requiring the bag UI
        to be visible. Returns {ok, message} for callers that want to surface
        a result (e.g. the web Items window's toast). A ball, an escape and a heal
        leave it to them, so the player doesn't read the same thing twice.

        The reviewer can heal, escape, throw a ball or equip the current
        companion without another dialog. Other bag entry points keep their
        prompts and popups. A reviewer throw must match the odds the player saw.
        """
        name = (item_name or "").lower()
        if item_type == "TM":
            return {
                "ok": False,
                "message": "TMs are taught from the move-learning flow, not used directly.",
            }
        try:
            if from_reviewer:
                entry = services.db.get_item(item_name)
                if not entry or (entry.get("extra_data") or {}).get("type") == "TM":
                    return {"ok": False, "message": "Item unavailable."}
                action = self.battle_item_action(item_name, entry["category_id"])
                if action == "equip":
                    return {"ok": self._equip_for_battle(item_name), "message": ""}
                if action not in ("heal", "cure", "escape", "ball"):
                    return {"ok": False, "message": "Cannot use this item in battle."}
            restores_hp = item_key(name) in self.hp_heal_items
            if restores_hp or cures_status(name):
                if not self.main_pokemon:
                    return {"ok": False, "message": "No active Pokémon to heal."}
                hp_heal = self.hp_heal_items.get(item_key(name), 0)
                # Healing can be refused for HP, inventory, or save failures.
                # Check_Heal_Item reports the specific reason to the player.
                if not self.Check_Heal_Item(
                    self.main_pokemon.name,
                    hp_heal,
                    item_name,
                    self.achievements,
                    quiet=True,
                ):
                    return {
                        "ok": False,
                        "message": f"Could not use {_item_title(name)}. No item was consumed.",
                    }
                verb = "Healed" if restores_hp else "Cured"
                return {
                    "ok": True,
                    "message": f"{verb} {get_pretty_name_for_name(self.main_pokemon.name)} with {_item_title(name)}.",
                }
            if name in self.fossil_pokemon:
                fossil_id = self.fossil_pokemon[name]
                fossil_pokemon_name = search_pokedex_by_id(fossil_id)
                # Evolve_Fossil returns False both on a real revival error AND when
                # it no-ops because another item action is already running. Check
                # the busy flag first so a rapid double-use reports "in progress"
                # instead of a false "Failed to revive".
                if self._item_action_in_progress:
                    return {
                        "ok": False,
                        "message": "Another item action is already in progress.",
                    }
                if self.Evolve_Fossil(item_name, fossil_id, fossil_pokemon_name):
                    return {"ok": True, "message": f"Revived {fossil_pokemon_name}."}
                return {
                    "ok": False,
                    "message": f"Failed to revive {fossil_pokemon_name}.",
                }
            if name in FOSSIL_HALVES:
                return self._combine_fossils(item_name)
            if name == rotom.CATALOG:
                return self._prompt_and_change_rotom()
            if name in self.escape_items:
                message = self._got_away_message()
                if self.Handle_EscapeItem(item_name, quiet=True):
                    return {"ok": True, "message": message}
                return {
                    "ok": False,
                    "message": f"Could not escape using {_shown_name(item_name)}.",
                }
            if name in self.poke_balls:
                return self.Handle_Pokeball(
                    item_name,
                    quiet=True,
                    from_reviewer=from_reviewer,
                    expected_chance=expected_chance,
                )
            if name in self.evolution_items:
                self._prompt_and_check_evo_item(item_name)
                return {"ok": True, "message": ""}
            if item_key(name) in self.ev_items:
                key = item_key(name)
                if not self.main_pokemon:
                    return {"ok": False, "message": "No active Pokémon to train."}
                spent, granted = self._use_ev_item(item_name)
                if key == FRESH_START_MOCHI:
                    # The shared action shows the result. Cancelling is silent.
                    return {"ok": spent, "message": ""}
                if is_ev_reducing_berry(name):
                    if not spent:
                        return {
                            "ok": False,
                            "message": getattr(self, "_last_ev_message", "")
                            or f"Could not use {_shown_name(item_name)}. Your item and Pokémon were unchanged.",
                        }
                    return {
                        "ok": True,
                        "message": getattr(self, "_last_ev_message", ""),
                    }
                if not spent:
                    return {
                        "ok": False,
                        "message": f"Could not use {name}. Your item and Pokémon were unchanged.",
                    }
                if granted > 0:
                    return {
                        "ok": True,
                        "message": f"Trained {get_pretty_name_for_name(self.main_pokemon.name)}'s EVs with {name}! (+{granted} EV)",
                    }
                return {
                    "ok": True,
                    "message": f"Used {name}, but it had no effect on {get_pretty_name_for_name(self.main_pokemon.name)}.",
                }
            if name == "shiny-charm":  # we check on bottom having shiny charm is rare.
                return {
                    "ok": False,
                    "message": "The Shiny Charm works automatically while in your bag.",
                }
            if is_unavailable_in_picker(name):
                return {"ok": False, "message": "This item isn't usable yet."}
            self._prompt_and_give_held_item(item_name)
            return {"ok": True, "message": ""}
        except Exception as e:
            return {"ok": False, "message": f"Use failed: {e}"}

    def PokemonList(self, comboBox):
        try:
            db = services.db
            pokemon_list = db.execute(
                "SELECT name, individual_id, pokedex_id FROM captured_pokemon"
            ).fetchall()
            if pokemon_list:
                for pokemon in pokemon_list:
                    pokemon_name = pokemon[0]
                    individual_id = pokemon[1]
                    id_ = pokemon[2]
                    if individual_id and id_:  # Ensure the ID exists
                        # Add Pokémon name to comboBox
                        comboBox.addItem(pokemon_name)
                        # Store both individual_id and id as separate data using roles
                        comboBox.setItemData(
                            comboBox.count() - 1, individual_id, role=UserRole
                        )
                        comboBox.setItemData(
                            comboBox.count() - 1, id_, role=UserRole + 1
                        )
        except Exception as e:
            self.logger.log_and_showinfo("error", f"Error loading Pokémon list: {e}")

    def _load_pokemon_choices(self):
        if self._pokemon_choices_cache is not None:
            return self._pokemon_choices_cache
        choices = []
        try:
            db = services.db
            rows = db.execute(
                "SELECT name, individual_id, pokedex_id FROM captured_pokemon"
            ).fetchall()
            for row in rows:
                name, individual_id, poke_id = row[0], row[1], row[2]
                if name and individual_id and poke_id:
                    label = f"{get_pretty_name_for_name(name)} ({individual_id[:8]})"
                    choices.append((label, individual_id, poke_id))
        except Exception as e:
            self.logger.log("error", f"Error loading Pokemon list: {e}")
        self._pokemon_choices_cache = choices
        return choices

    def _select_pokemon(self, title: str, ids=None):
        """Ask for one of the player's Pokémon, or one with these Pokédex ids."""
        choices = [
            choice
            for choice in self._load_pokemon_choices()
            if ids is None or choice[2] in ids
        ]
        if not choices:
            self.logger.log_and_showinfo("error", "No Pokemon available.")
            return None
        labels = [c[0] for c in choices]
        selected_label, ok = QInputDialog.getItem(
            self, title, "Select Pokemon:", labels, 0, False
        )
        if not ok:
            return None
        for label, individual_id, poke_id in choices:
            if label == selected_label:
                return individual_id, poke_id
        return None

    def _prompt_and_give_held_item(self, item_name: str):
        selected = self._select_pokemon("Give Item")
        if not selected:
            return
        individual_id, _ = selected
        self._give_held_item_by_id(individual_id, item_name)

    def _prompt_and_check_evo_item(self, item_name: str):
        selected = self._select_pokemon("Use Evolution Item")
        if not selected:
            return
        individual_id, prevo_id = selected
        self.Check_Evo_Item(individual_id, prevo_id, item_name)

    def _show_rotom_change(self):
        """The old bag has no place for the answer, so show it in a popup."""
        result = self._prompt_and_change_rotom()
        if result["message"]:
            self.logger.log_and_showinfo("info", result["message"])

    def _prompt_and_change_rotom(self) -> dict:
        selected = self._select_pokemon("Rotom Catalog", rotom.DEVICES)
        if not selected:
            return {"ok": False, "message": ""}
        return self.change_rotom(selected[0])

    def change_rotom(self, individual_id: str) -> dict:
        """Ask for a device and put this Rotom in it. The catalog is not used up."""
        from ..functions.mobile_sync import MobileSyncBusy, mobile_sync_guard

        db = services.db
        identity = db.identity_token()
        before = db.get_pokemon(individual_id)
        if not before or before.get("id") not in rotom.DEVICES:
            return {"ok": False, "message": "The catalog only works on a Rotom."}
        forms = [form for form in rotom.DEVICES if form != before["id"]]
        labels = [
            f"{rotom.DEVICES[form][0]} "
            f"({'/'.join(search_pokedex(search_pokedex_by_id(form), 'types'))})"
            for form in forms
        ]
        choice = services.ui.choose_sync(
            "Rotom Catalog", "Which device should Rotom hop into?", labels
        )
        if choice is None:
            return {"ok": False, "message": ""}
        form, forget = forms[choice], None
        device, move = rotom.DEVICES[form]
        if rotom.must_forget_a_move(before, form):
            moves = list(before["attacks"])
            choice = services.ui.choose_sync(
                f"Rotom can learn {format_move_name(move)}",
                "It already knows four moves. Which one should it forget?",
                [format_move_name(known) for known in moves]
                + [f"Don't learn {format_move_name(move)}"],
            )
            if choice is None:
                return {"ok": False, "message": ""}
            forget = moves[choice] if choice < len(moves) else None

        main = self.main_pokemon
        is_main = main is not None and main.individual_id == individual_id
        try:
            with mobile_sync_guard():
                # The save or this Rotom can change while the questions are open.
                record = db.get_pokemon(individual_id)
                if (
                    services.db is not db
                    or db.identity_token() != identity
                    or not record
                    or record.get("id") != before["id"]
                    or record.get("attacks") != before.get("attacks")
                ):
                    return {"ok": False, "message": "Rotom changed. Try again."}
                rotom.change_form(record, form, forget)
                if is_main:
                    record["current_hp"] = main.current_hp
                if not db.save_pokemon(record):
                    return {"ok": False, "message": "Rotom could not be saved."}
                if is_main:
                    main.update_stats(
                        **{
                            field: record[field]
                            for field in (
                                "id",
                                "name",
                                "type",
                                "attacks",
                                "base_stats",
                                "base_experience",
                            )
                        }
                    )
                    main.invalidate_cp_cache()
        except MobileSyncBusy as busy:
            return {"ok": False, "message": str(busy)}
        self._pokemon_choices_cache = None
        self._refresh_after_rotom_change(individual_id, is_main)
        return {"ok": True, "message": f"Rotom changed its form: {device}."}

    def _refresh_after_rotom_change(self, individual_id, is_main):
        try:
            from ..events import events
            from ..singletons import notify_stats_changed

            events.emit(
                "stats_changed",
                source="form",
                pokemon=individual_id,
                item=rotom.CATALOG,
            )
            notify_stats_changed()
            if is_main and services.reviewer is not None:
                services.reviewer.refresh_hud()
        except Exception as exc:
            self.logger.log(
                "warning", f"Rotom changed but the display could not refresh: {exc}"
            )

    def _show_fossil_pair(self, item_name: str):
        """The old bag has no place for the answer, so show it in a popup."""
        result = self._combine_fossils(item_name)
        if not result["ok"] and result["message"]:
            self.logger.log_and_showinfo("info", result["message"])

    def _fossil_partners(self, item_name: str) -> dict:
        """What this half can become: ``{Pokémon id: the other half in the bag}``.

        The other half has its exact inventory name, or None if there is none.
        """
        bag = {
            row["item_name"].lower(): row["item_name"]
            for row in services.db.get_all_items()
            if safe_int(row.get("quantity")) > 0
        }
        name = item_name.lower()
        return {
            pokemon_id: bag.get(pair[1] if name == pair[0] else pair[0])
            for pokemon_id, pair in FOSSIL_PAIRS.items()
            if name in pair and name in bag
        }

    def _combine_fossils(self, item_name: str) -> dict:
        """Let the player pick what to revive from this half and another one."""
        if self._item_action_in_progress:
            return {
                "ok": False,
                "message": "Another item action is already in progress.",
            }
        partners = {
            pokemon_id: other
            for pokemon_id, other in self._fossil_partners(item_name).items()
            if other
        }
        if not partners:
            name = item_name.lower()
            needed = " or ".join(
                f"a {_item_title(half)}"
                for pair in FOSSIL_PAIRS.values()
                if name in pair
                for half in pair
                if half != name
            )
            return {"ok": False, "message": f"It's only half. You also need {needed}."}
        ids = list(partners)
        names = [get_pretty_name_for_id(pokemon_id) for pokemon_id in ids]
        labels = [
            f"{name} (with {_item_title(partners[pokemon_id])})"
            for name, pokemon_id in zip(names, ids)
        ]
        choice = services.ui.choose_sync(
            "Which Pokémon do you want to revive?"
            if len(ids) > 1
            else f"Revive {names[0]}?",
            f"This uses up {_item_title(item_name)} and the other fossil."
            if len(ids) > 1
            else f"This uses up {_item_title(item_name)} and "
            f"{_item_title(partners[ids[0]])}.",
            labels if len(ids) > 1 else ["Revive"],
        )
        if choice is None:
            return {"ok": False, "message": ""}
        pokemon_id, name = ids[choice], names[choice]
        other = partners[pokemon_id]
        # The bag can change while the question is open.
        if self._fossil_partners(item_name).get(pokemon_id) != other:
            return {"ok": False, "message": "One of the fossils is gone."}
        if self.Evolve_Fossil(item_name, pokemon_id, name, other_half=other):
            return {"ok": True, "message": f"Revived {name}."}
        return {"ok": False, "message": f"Failed to revive {name}."}

    def Evolve_Fossil(
        self,
        item_name: str,
        fossil_id: int,
        fossil_poke_name: str,
        *,
        other_half: Optional[str] = None,
    ) -> bool:
        """Revive a fossil into its corresponding Pokémon. Returns True on
        success, False if another item action is already running or revival
        threw. Existing PyQt button callers ignore the return value."""
        if self._item_action_in_progress:
            return False
        self._item_action_in_progress = True
        try:
            if not isinstance(fossil_id, int):
                raise ValueError(f"Invalid fossil id: {fossil_id}")
            save_fossil_pokemon(fossil_id)
            self._pokemon_choices_cache = None
            self.delete_item(item_name)
            if other_half:
                self.delete_item(other_half)
            # Re-fetch the starter window if its C++ side was deleted (mirrors the
            # evo_window guard in Check_Evo_Item); a cached-but-dead reference would
            # raise RuntimeError inside display_fossil_pokemon.
            if not is_alive(self.starter_window):
                from ..singletons import get_starter_window

                self.starter_window = get_starter_window()
            self.starter_window.display_fossil_pokemon(fossil_id, fossil_poke_name)
            self._refresh_shell()
            return True
        except Exception as e:
            show_warning_with_traceback(
                parent=self,
                exception=e,
                message=f"Error using fossil item '{item_name}'",
            )
            return False
        finally:
            self._item_action_in_progress = False

    @changes_encounter
    def Handle_EscapeItem(self, item_name: str, *, quiet: bool = False) -> bool:
        """Spend an escape item, replace the encounter, and record its outcome."""
        message = self._got_away_message()
        if self.main_pokemon is None or not has_live_encounter(
            services.db, self.enemy_pokemon
        ):
            self.logger.log_and_showinfo("error", "No active battle to escape.")
            return False

        # Resolve imports and the window before spending the item. A missing
        # dependency must not leave the player with neither item nor escape.
        from ..functions.encounter_functions import new_pokemon
        from ..singletons import get_test_window, reviewer_obj

        test_window = get_test_window()
        enemy = self.enemy_pokemon
        companion = self.main_pokemon
        history = {
            "timestamp": int(time.time() * 1000),
            "enemy_id": enemy.id,
            "enemy_name": enemy.name,
            "enemy_level": enemy.level,
            "enemy_shiny": enemy.shiny,
            "companion_name": companion.name,
            "companion_level": companion.level,
            "companion_id": companion.individual_id,
            "outcome": "escaped",
            "xp_gained": 0,
            "trainer_xp_gained": 0,
            "cash_gained": 0,
        }

        item = services.db.get_item(item_name)
        token_before = getattr(enemy, "_ankimon_encounter_token", None)
        if not item or not self._consume_one(item_name):
            return False
        try:
            new_pokemon(
                enemy,
                test_window,
                services.tracker,
                reviewer_obj,
                update_hud=True,
            )
        except Exception as exc:
            # new_pokemon sets a fresh token once the enemy's stats and HP
            # have been replaced. Later scene/HUD errors must not grant a free
            # reroll or report that a completed escape failed.
            if getattr(enemy, "_ankimon_encounter_token", None) is token_before:
                self._return_item(item, item_name, "escape", exc)
                return False
            else:
                self.logger.log(
                    "warning",
                    f"Escape with {item_name} succeeded with display errors: {exc}",
                )

        if self.settings_obj.get("mobile.enabled", True):
            try:
                if not services.db.add_mobile_history_entry(history):
                    self.logger.log(
                        "warning", "Could not record the escaped encounter."
                    )
            except Exception as exc:
                self.logger.log(
                    "warning", f"Could not record the escaped encounter: {exc}"
                )
        self._report_item_use(message, quiet)
        return True

    def _got_away_message(self) -> str:
        """Made before the escape, which puts another Pokémon in its place."""
        enemy = self.enemy_pokemon
        name = getattr(enemy, "display_name", None) or getattr(enemy, "name", "")
        return services.translator.translate("flee_success", pokemon_name=name)

    def _return_item(self, item: dict, item_name: str, action: str, exc) -> None:
        """Give back an item whose effect failed, and tell the player."""
        self.logger.log("error", f"Could not {action} with {item_name}: {exc}")
        try:
            services.db.refund_item(item)
        except Exception as refund_exc:
            self.logger.log(
                "error",
                f"Could not return {item_name} after the failure: {refund_exc}",
            )
            message = (
                f"Could not {action}. Your {_shown_name(item_name)} could not be returned "
                "to your bag. Please report this problem before using "
                "another one."
            )
        else:
            message = (
                f"Could not {action}. Your {_shown_name(item_name)} was returned to your bag. "
                "Please try again."
            )
        self._refresh_bag()
        services.ui.warn(message)

    def _report_item_use(self, message: str, quiet: bool) -> None:
        # showEvent rebuilds the grid on open. Avoid building widgets for the
        # entire inventory when only the compact picker was visible.
        if not quiet or (is_alive(self) and self.isVisible()):
            self._refresh_bag()
        if quiet:
            self.logger.log("info", message)
        else:
            self.logger.log_and_showinfo("info", message)

    def catch_chance(self, item_name: str, *, at_one_hp: bool = False) -> float:
        """Percent chance that this ball catches the current wild Pokémon now, or
        once it is down to 1 HP. That takes a round, which ends a Quick Ball's bonus."""
        enemy = self.enemy_pokemon
        ball = item_name.lower()
        caught = False
        if ball == "repeat-ball":
            species = get_species_id(enemy.id)
            caught = any(
                get_species_id(id_) == species for id_ in services.db.get_caught_ids()
            )
        return catch_chance(
            ball,
            rate=get_capture_rate(enemy.id),
            hp=1 if at_one_hp else enemy.hp,
            max_hp=enemy.max_hp,
            status=enemy.battle_status,
            types=enemy.type,
            level=enemy.level,
            turns=max(1, enemy.battle_rounds) if at_one_hp else enemy.battle_rounds,
            night=get_time_of_day() == "night",
            caught=caught,
        )

    def _why_no_throw(self) -> str:
        """Why the wild Pokémon can't be thrown at now, or nothing if it can."""
        enemy = self.enemy_pokemon
        translate = services.translator.translate
        if self.main_pokemon is None or not has_live_encounter(services.db, enemy):
            return "There is no wild Pokémon to catch."
        if enemy.hp < 1:
            # Manual mode is waiting for a decision, and that catch is free.
            return translate("flee_enemy_fainted")
        if enemy.already_caught:
            return "You have already caught this Pokémon."
        return translate("ball_wait") if enemy.ball_thrown else ""

    def throw_state(self) -> dict:
        """What the web Bag shows for its balls: why none can be thrown now, the wild
        Pokémon, and the chance of each ball now and once the Pokémon has 1 HP."""
        enemy = self.enemy_pokemon
        state = {"why": self._why_no_throw(), "wild": None, "balls": {}}
        if not has_live_encounter(services.db, enemy) or enemy.hp < 1:
            return state
        state["wild"] = {
            "id": enemy.id,
            "name": enemy.display_name or get_pretty_name_for_name(enemy.name),
            "shiny": bool(enemy.shiny),
        }
        for ball in self.poke_balls:
            now = self.catch_chance(ball)
            most = max(now, self.catch_chance(ball, at_one_hp=True))
            state["balls"][ball] = {
                "now": round(now, 1),
                "most": round(most, 1),
                "text": f"{chance_text(now)}%",
            }
        return state

    @changes_encounter
    def Handle_Pokeball(
        self,
        item_name: str,
        *,
        quiet: bool = False,
        from_reviewer: bool = False,
        expected_chance: Optional[float] = None,
    ) -> dict:
        """Throw a ball at the wild Pokémon, which doesn't have to faint first.

        Each battle turn allows one throw, as in the games. A ``quiet`` one leaves
        the message to the caller. Returns {ok, message, caught}. A throw that misses is still ``ok``: it
        used up the ball.
        """

        def refuse(message, failed=False):
            show = self.logger.log if quiet else self.logger.log_and_showinfo
            show("error", message)
            if failed and from_reviewer:
                # Not a tooltip, which the player can turn off.
                services.ui.warn(message)
                message = ""
            return {"ok": False, "message": message, "caught": False}

        enemy = self.enemy_pokemon
        why = self._why_no_throw()
        if why:
            return refuse(why)
        if not self._in_stock(item_name):
            return refuse(f"You have no {_shown_name(item_name)} left.")

        # Resolve imports before spending the ball, as for an escape item.
        from .. import reviewer_ui
        from ..functions.encounter_functions import catch_pokemon, new_pokemon
        from ..hook_registry import run_catch_hooks
        from ..singletons import get_test_window, reviewer_obj, show_ball_odds

        test_window = get_test_window()
        tracker = services.tracker
        translate = services.translator.translate
        name = enemy.display_name or get_pretty_name_for_name(enemy.name)
        chance = self.catch_chance(item_name)
        # A Dusk Ball can lose its bonus while the picker is open, even if
        # neither combatant changed. Let the player choose again before rolling.
        if expected_chance is not None and chance != expected_chance:
            return {"ok": False, "caught": False, "message": "", "new_chance": chance}

        if random.random() * 100 >= chance:
            try:
                saved = services.db.save_ball_miss(
                    dict(encounter_to_dict(enemy), ball_thrown=True),
                    spend_item=item_name,
                )
            except Exception as exc:
                self.logger.log("error", f"Could not save the missed throw: {exc}")
                return refuse(
                    "Could not save the throw. No ball was used. Please try again.",
                    failed=True,
                )
            if not saved:
                return refuse(f"You have no {_shown_name(item_name)} left.")
            enemy.ball_thrown = True
            message = translate("ball_missed", pokemon_name=name)
            show_ball_odds()  # The Bag can be open behind the reviewer's list.
            self._report_item_use(message, quiet)
            return {"ok": True, "message": message, "caught": False}

        error = None
        try:
            # The ball is paid in the same commit that saves the Pokémon.
            catch_pokemon(
                enemy,
                tracker,
                self.logger,
                "",
                reviewer_ui._collected_pokemon_ids,
                self.achievements,
                spend_item=item_name,
                announce=from_reviewer,  # Or it would repeat our message.
            )
        except Exception as exc:
            error = exc
        if not enemy.already_caught:
            tracker.caught = 0  # Or the next catch would count as a repeat.
            self.logger.log("error", f"Could not catch {name}: {error}")
            return refuse(
                f"Could not catch {name}. No ball was used. Please try again.",
                failed=True,
            )
        if error is not None:
            # A badge or the PC grid can fail after the save. It is still caught.
            self.logger.log("error", f"Error after saving {name}: {error}")

        self.main_pokemon.reset_bonuses()
        enemy.ball_thrown = True  # new_pokemon saves it with the next one.
        try:
            new_pokemon(enemy, test_window, tracker, reviewer_obj, update_hud=True)
        except Exception as exc:
            # If this one is still here, the next battle round replaces it.
            self.logger.log("error", f"Error after catching {name}: {exc}")
        run_catch_hooks()
        message = translate("caught_wild_pokemon", enemy_pokemon_name=name)
        self._report_item_use(message, quiet)
        return {"ok": True, "message": message, "caught": True}

    def _refresh_bag(self):
        """Redraw the bag grid, absorbing any failure while doing so.

        This runs *after* the effect an item paid for has been applied, and it
        walks the whole inventory: one unreadable row, a missing sprite or a
        window whose C++ side has gone away must not raise on a code path where
        the item has already left the bag.
        """
        try:
            self.renewWidgets()
        except Exception as exc:
            self.logger.log("error", f"Could not refresh the item bag: {exc}")

    def _in_stock(self, item_name: str) -> bool:
        """Whether the bag holds one. A malformed row counts as none."""
        try:
            item = services.db.get_item(item_name)
            quantity = int((item or {}).get("quantity") or 0)
        except (TypeError, ValueError, AttributeError) as exc:
            self.logger.log("error", f"Could not read {item_name} from the bag: {exc}")
            return False
        if quantity <= 0:
            self.logger.log(
                "warning", f"No {item_name} left in the bag; nothing consumed."
            )
            return False
        return True

    def _consume_one(self, item_name: str) -> bool:
        """Spend one ``item_name`` from the bag. Returns True if one was spent.

        Database only -- deliberately no UI work, so that nothing fallible sits
        between the payment and the effect it pays for. Callers redraw with
        ``_refresh_bag`` once that effect has landed.

        Authorization is ``consume_item``'s answer, not the read below it:
        ``get_item`` and any later write are two separate statements, and the
        row can empty in between (a second click, a background writer), which
        ``update_item_quantity`` reports as the same 0 it uses for "the item was
        never there". ``consume_item`` decrements under a ``quantity >= 1``
        condition in a single statement and reports whether that matched.

        The read is kept because it is still worth something: it keeps a
        malformed row ("quantity": "lots") out of the write path, which SQL
        would otherwise happily compare and decrement.
        """
        if not self._in_stock(item_name):
            return False

        if not services.db.consume_item(item_name):
            # The read above said there was stock; by the time the bag was
            # charged there was not. Distinct wording so the log tells the two
            # apart.
            self.logger.log(
                "warning",
                f"The last {item_name} was gone before the bag could be charged; "
                "nothing consumed.",
            )
            return False
        return True

    def delete_item(self, item_name: str) -> bool:
        """Consume one unit of ``item_name`` and redraw the bag.

        Returns True if one was removed. This is the entry point for the paths
        whose effect has already happened by the time they pay (the fossil
        revival); ``Check_Heal_Item`` calls ``_consume_one``
        itself so that it can redraw only once the HP has been granted.
        """
        if not self._consume_one(item_name):
            return False
        self._refresh_bag()
        return True

    def Check_Heal_Item(
        self,
        prevo_name: str,
        heal_points: int,
        item_name: str,
        achievements,
        *,
        quiet: bool = False,
    ) -> bool:
        """Heal the main Pokemon with ``item_name``, consuming one from the bag.

        The item restores HP, cures status conditions, or both (Full Restore).
        Returns True only when the item was actually spent AND had an effect.

        The database transaction charges the item and writes current_hp together,
        so a stale bag or a concurrent update cannot grant a free heal.
        """
        if self.main_pokemon is None:
            self.logger.log_and_showinfo("error", "No active Pokemon to heal.")
            return False

        prevo_name = get_pretty_name_for_name(prevo_name)
        db = services.db
        try:
            expected = db.get_main_pokemon() if db is not None else None
        except Exception as exc:
            self.logger.log("error", f"Could not load active Pokémon HP: {exc}")
            self.logger.log_and_showinfo(
                "error", "Could not load saved HP; no item was used."
            )
            return False
        individual_id = getattr(self.main_pokemon, "individual_id", None)
        if (
            not expected
            or not individual_id
            or str(expected.get("individual_id")) != str(individual_id)
        ):
            self.logger.log_and_showinfo(
                "error", "The active Pokémon changed or is missing from the database."
            )
            return False

        # A busy background writer can defer the HUD's HP save. Flush the live
        # value before using saved HP as the potion's starting point, or damage
        # since the last successful repaint would become an extra free heal.
        try:
            if not db.update_pokemon_current_hp(
                str(individual_id),
                self.main_pokemon.current_hp,
                wait_ms=USER_ACTION_WAIT_MS,
            ):
                raise RuntimeError("Current battle HP could not be saved")
            expected = db.get_main_pokemon()
            if not expected or str(expected.get("individual_id")) != str(individual_id):
                raise RuntimeError("The active Pokémon changed")
        except Exception as exc:
            self.logger.log("error", f"Could not save current battle HP: {exc}")
            self.logger.log_and_showinfo(
                "error",
                "Could not save current HP; no item was used. Please try again.",
            )
            return False

        try:
            current_hp = int(expected.get("current_hp"))
        except (TypeError, ValueError, OverflowError):
            self.logger.log_and_showinfo(
                "error", "The active Pokémon has invalid saved HP; no item was used."
            )
            return False
        max_hp = db._derived_max_hp(expected)
        if max_hp is None:
            max_hp = getattr(self.main_pokemon, "max_hp", None)
        try:
            max_hp = int(max_hp)
        except (TypeError, ValueError, OverflowError):
            self.logger.log_and_showinfo(
                "error", "The active Pokémon has no valid maximum HP; no item was used."
            )
            return False
        current_hp = max(0, min(current_hp, max_hp))
        if current_hp == 0:
            self.logger.log_and_showinfo(
                "info", f"{prevo_name} has fainted and cannot use this item."
            )
            return False
        cured = curable_statuses(item_name, self.main_pokemon)
        restores_hp = item_key(item_name) in self.hp_heal_items
        if not cured and not restores_hp:
            self.logger.log_and_showinfo(
                "info",
                f"{prevo_name} has no condition that {_item_title(item_name)} cures.",
            )
            return False
        if not cured and current_hp >= max_hp:
            self.logger.log_and_showinfo("info", f"{prevo_name} is already at full HP.")
            return False

        heal_points = heal_item_amount(item_name.lower(), max_hp, flat=heal_points)
        healed_hp = min(current_hp + heal_points, max_hp)
        actual_heal = healed_hp - current_hp
        if actual_heal <= 0 and not cured:
            self.logger.log_and_showinfo("info", f"{prevo_name} cannot be healed.")
            return False

        updated = dict(expected)
        updated.pop("hp", None)
        updated["current_hp"] = healed_hp
        try:
            saved = db.consume_item_and_save_main_pokemon(
                item_name, updated, expected_pokemon_data=expected
            )
        except Exception as exc:
            self.logger.log("error", f"Could not heal {prevo_name}: {exc}")
            self.logger.log_and_showinfo(
                "error", "Could not save the heal; no item was used. Please try again."
            )
            return False
        if not saved:
            self.logger.log_and_showinfo(
                "info",
                f"Could not use {_item_title(item_name)}: it is unavailable or the active Pokémon changed.",
            )
            return False

        self.main_pokemon.hp = healed_hp
        self.main_pokemon.current_hp = healed_hp
        self.main_pokemon.max_hp = max_hp

        # Keep an ongoing encounter's engine state aligned with the committed heal.
        try:
            from ..battle_loop import _state
            from ..poke_engine_hooks import sync_active_pokemon_hp

            sync_active_pokemon_hp(_state.new_state, self.main_pokemon)
        except Exception as exc:
            self.logger.log("warning", f"Could not refresh healed battle HP: {exc}")

        self._cure_main_pokemon(cured)

        # Existing reviewer HUD code updates the Shadow-DOM HUD through eval;
        # this repaints it immediately without requiring a reviewer reload.
        reviewer = services.reviewer
        if reviewer is not None:
            reviewer.refresh_hud()

        # Everything below is bookkeeping and presentation, and runs only once
        # the HP is safely granted. The badge is for using a healing item, so it is
        # awarded here rather than before the heal: an item was really spent.
        check = check_for_badge(achievements, HEALING_BADGE)
        if check is False:
            receive_badge(HEALING_BADGE, achievements)
        play_effect_sound(self.settings_obj, "HpHeal")
        effects = [f"healed for {actual_heal} HP"] if actual_heal > 0 else []
        if cured:
            names = " and ".join(STATUS_NAMES[status] for status in cured)
            effects.append(f"cured of {names}")
        self._report_item_use(f"{prevo_name} was {' and '.join(effects)}.", quiet)
        return True

    def _cure_main_pokemon(self, cured: list[str]) -> None:
        """End the ``cured`` conditions, in the ongoing battle too.

        A save holds no status, so only the live state changes here.
        """
        if not cured:
            return
        from ..battle_loop import _state
        from ..events import events
        from ..poke_engine_hooks import clear_active_pokemon_confusion
        from .pokemon_obj import cure_status

        main = self.main_pokemon
        for status in cured:
            if status == "confusion":
                main.volatile_status.discard(status)
                try:
                    clear_active_pokemon_confusion(_state.new_state, main)
                except Exception as exc:
                    self.logger.log("warning", f"Could not end the confusion: {exc}")
            else:
                cure_status(main.individual_id, main)
            events.emit("status_cured", pokemon=main.name, status=status)

    def _heal_main_pokemon(self, item_name: str, heal_points: int) -> bool:
        """Bag-button entry point for a healing item.

        The "Heal Mainpokemon" button used to bind ``self.main_pokemon.name``
        inside its own lambda, and a lambda body is evaluated at click time: with
        no main Pokemon that raised AttributeError before ``Check_Heal_Item``
        was even entered, so the no-main guard added there never got the chance
        to speak. Resolve the name defensively and let that guard answer.
        """
        return self.Check_Heal_Item(
            getattr(self.main_pokemon, "name", "your Pokemon"),
            heal_points,
            item_name,
            self.achievements,
        )

    def _use_ev_item(self, item_name: str) -> tuple[bool, int]:
        """Commit one item and its EV change together, then update live state.

        Serialize with mobile rewards, and verify the persisted snapshot under
        the writer lock before charging. Preparing a copy recalculates maximum
        HP without changing the live companion. A failed transaction needs no
        refund and leaves both the save and live combat state untouched.
        Items still cost one unit when the EV caps prevent any gain.
        """
        self._last_ev_message = ""
        main = self.main_pokemon
        if main is None:
            self.logger.log_and_showinfo("error", "No active Pokemon to train.")
            return False, 0
        identifier = item_key(item_name)
        if identifier not in self.ev_items:
            return False, 0

        db = services.db
        main_id = main.individual_id
        confirmed_evs = None
        confirmed_save = None
        if identifier == FRESH_START_MOCHI:
            # The modal runs a nested Qt event loop. Remember exactly what the
            # player approved, then recheck under the lock before spending.
            confirmed_evs = dict(main.ev)
            if not any(confirmed_evs.values()):
                self.logger.log_and_showinfo(
                    "info", "This Pokémon already has zero EVs."
                )
                return False, 0
            confirmed_save = db.identity_token()
            name = getattr(main, "nickname", None) or get_pretty_name_for_name(
                main.name
            )
            if not services.ui.confirm_ev_reset(name, confirmed_evs):
                return False, 0
            if (
                services.db is not db
                or db.identity_token() != confirmed_save
                or self.main_pokemon is not main
                or main.individual_id != main_id
                or main.ev != confirmed_evs
            ):
                self.logger.log_and_showinfo(
                    "info",
                    "The save, active Pokémon, or its EVs changed. Please confirm again.",
                )
                return False, 0

        from ..functions.mobile_sync import _mobile_sync_lock

        # A bulk resolution may own the writer lock for a long time. Refuse
        # promptly instead of freezing Qt or snapshotting half-published rewards.
        if not _mobile_sync_lock.acquire(blocking=False):
            self.logger.log_and_showinfo(
                "info",
                "Mobile reviews are being resolved. Please try again when they finish.",
            )
            return False, 0
        try:
            try:
                expected = db.get_main_pokemon()
                if (
                    not expected
                    or expected.get("individual_id") != main_id
                    or (
                        confirmed_evs is not None
                        and expected.get("ev") != confirmed_evs
                    )
                ):
                    saved = False
                else:
                    candidate = copy.copy(main)
                    # Preserve the latest saved progress/metadata while retaining
                    # combat HP and status, which may be newer than the saved row.
                    candidate.update_stats(
                        **{
                            **expected,
                            "current_hp": main.current_hp,
                            "battle_status": main.battle_status,
                            "stat_stages": main.stat_stages,
                            "volatile_status": main.volatile_status,
                        }
                    )
                    friendship_gain = 0
                    if is_ev_reducing_berry(identifier):
                        new_ev, granted, new_friendship, friendship_gain = (
                            apply_ev_reducing_berry(
                                dict(candidate.ev),
                                getattr(candidate, "friendship", 0),
                                identifier,
                            )
                        )
                        if granted == 0 and friendship_gain == 0:
                            pretty = get_pretty_name_for_name(main.name)
                            message = f"It won't have any effect on {pretty}."
                            self._last_ev_message = message
                            self.logger.log_and_showinfo("info", message)
                            return False, 0
                        candidate.update_stats(ev=new_ev, friendship=new_friendship)
                    else:
                        new_ev, granted = apply_ev_item(dict(candidate.ev), identifier)
                        candidate.update_stats(ev=new_ev)
                    candidate_data = candidate.to_dict()
                    pokemon_data = {**expected, **candidate_data}
                    saved = db.consume_item_and_save_main_pokemon(
                        item_name,
                        pokemon_data,
                        expected_pokemon_data=expected,
                        expected_db_identity=confirmed_save,
                    )
            except Exception as exc:
                self.logger.log(
                    "error", f"Could not train {main.name} with {item_name}: {exc}"
                )
                self.logger.log_and_showinfo(
                    "error",
                    f"Could not train {get_pretty_name_for_name(main.name)}'s EVs. Your {item_name} and Pokémon "
                    "were unchanged; please try again.",
                )
                return False, 0
            if not saved:
                self.logger.log_and_showinfo(
                    "info",
                    f"Could not use {item_name}: the item is unavailable or the active "
                    "Pokémon changed. Please refresh your bag and try again.",
                )
                return False, 0

            # The save is durable. A publication failure must not be reported as
            # a rejected spend; keep the mobile lock through this live update.
            try:
                main.update_stats(**candidate_data)
            except Exception as exc:
                self.logger.log(
                    "warning",
                    f"EV training was saved but the live Pokémon did not update: {exc}",
                )
        finally:
            _mobile_sync_lock.release()

        self._refresh_ev_training_state(main, item_name, granted)
        self._refresh_bag()
        if is_ev_reducing_berry(identifier):
            pretty = get_pretty_name_for_name(main.name)
            stat_label = _STAT_LABELS.get(EV_REDUCING_BERRIES[identifier], "stat")
            if granted < 0 and friendship_gain > 0:
                message = (
                    f"{pretty}'s {stat_label} EV fell by {-granted}, "
                    f"and its friendship rose by {friendship_gain}!"
                )
            elif granted < 0:
                message = f"{pretty}'s {stat_label} EV fell by {-granted}!"
            else:
                message = f"{pretty}'s friendship rose by {friendship_gain}!"
            self._last_ev_message = message
        try:
            play_effect_sound(self.settings_obj, "HpHeal")
            if identifier == FRESH_START_MOCHI:
                self.logger.log_and_showinfo(
                    "info", f"Reset all six EVs. Removed {-granted} EVs."
                )
            elif is_ev_reducing_berry(identifier):
                self.logger.log_and_showinfo("info", self._last_ev_message)
            elif granted > 0:
                self.logger.log_and_showinfo(
                    "info", f"{get_pretty_name_for_name(main.name)}'s stats rose! (+{granted} EV)"
                )
            else:
                self.logger.log_and_showinfo(
                    "info", f"It won't have any effect on {get_pretty_name_for_name(main.name)}."
                )
        except Exception as exc:
            self.logger.log(
                "warning", f"EV training succeeded with a display error: {exc}"
            )
        return True, granted

    def _refresh_ev_training_state(self, main, item_name, granted):
        """Publish committed training without resetting an ongoing encounter."""
        try:
            from ..battle_loop import _state
            from ..poke_engine_hooks import (
                sync_active_pokemon_stats,
            )

            sync_active_pokemon_stats(_state.new_state, main)
        except Exception as exc:
            self.logger.log("warning", f"Could not refresh trained battle stats: {exc}")
        try:
            if services.reviewer is not None:
                services.reviewer.refresh_hud()
        except Exception as exc:
            self.logger.log(
                "warning", f"Could not refresh the trained Pokémon HUD: {exc}"
            )
        try:
            from ..events import events

            events.emit(
                "stats_changed",
                source="ev_item",
                pokemon=main.individual_id,
                item=item_name,
                granted=max(0, granted),
                removed=max(0, -granted),
            )
            from ..singletons import notify_stats_changed

            notify_stats_changed()
        except Exception as exc:
            self.logger.log(
                "warning", f"Could not refresh trained Pokémon views: {exc}"
            )

    def Check_Evo_Item(
        self,
        individual_id: str,
        prevo_id: str,
        item_name: str,
        pokemon_data: Optional[dict] = None,
    ):
        """Offer the item evolution for ``individual_id``, gender gate included.

        ``pokemon_data`` is the stored record for ``individual_id`` when the
        caller already holds one (the web bag loads it to resolve ``prevo_id``);
        it is read here only when omitted, so that path costs one query, not two.
        """
        try:
            item_id = return_id_for_item_name(item_name)
            # Gate on the SELECTED Pokémon's gender, not the active battle one:
            # the user can pick any Pokémon from their collection here, and
            # gender-gated evolutions from pokemon_evolution.csv (Gallade =
            # male Kirlia, Froslass = female Snorunt) would otherwise evaluate
            # unrelated state.
            #
            # A record that simply carries no gender still degrades to the
            # historical no-check behavior (legacy saves predate the column) —
            # but a record we could not READ must not: check_evolution_by_item
            # treats gender=None as "unrestricted", so reporting a failed lookup
            # that way would hand a female Kirlia the male-only Gallade the one
            # time the database is busy. Refuse instead; the player can retry.
            if pokemon_data is None:
                try:
                    pokemon_data = services.db.get_pokemon(individual_id)
                except Exception as e:
                    self.logger.log_and_showinfo(
                        "error",
                        f"Could not look up that Pokemon, so the item was not "
                        f"used: {e}",
                    )
                    return
            if not isinstance(pokemon_data, dict):
                self.logger.log_and_showinfo(
                    "error", "Could not find that Pokemon; the item was not used."
                )
                return
            gender = pokemon_data.get("gender")
            evo_id = check_evolution_by_item(prevo_id, item_id, gender=gender)
            if evo_id:
                # Perform your action when the item matches the Pokémon's evolution item
                self.logger.log_and_showinfo("info", "Pokemon Evolution is fitting !")
                if not is_alive(self.evo_window):
                    from ..singletons import get_evo_window

                    self.evo_window = get_evo_window()
                self.evo_window.ask_pokemon_evo(
                    individual_id, prevo_id, evo_id, item_name=item_name
                )
            else:
                # Distinguish the wrong time from the wrong item.
                required_time = item_evolution_time_requirement(
                    prevo_id, item_id, gender=gender
                )
                if required_time:
                    self.logger.log_and_showinfo(
                        "info",
                        f"This Pokemon evolves with this item, but only during "
                        f"the {required_time}. Try again then.",
                    )
                else:
                    self.logger.log_and_showinfo(
                        "info", "This Pokemon does not need this item."
                    )
        except Exception as e:
            show_warning_with_traceback(parent=self, exception=e, message=f"{e}")

    def load_evolution_items(self):
        try:
            evolution_item_ids = set()
            with open(
                poke_evo_path, mode="r", newline="", encoding="utf-8"
            ) as evo_file:
                reader = csv.DictReader(evo_file)
                for row in reader:
                    # Use-item evolutions (trigger 3) consume trigger_item_id.
                    if row.get("evolution_trigger_id") == "3":
                        item_id = row.get("trigger_item_id")
                        if item_id:
                            evolution_item_ids.add(item_id)
                    # Trade-with-held-item evolutions (trigger 2) need held_item_id.
                    # Ankimon has no trading, so surface the held item as usable
                    # (e.g. Metal Coat -> Steelix/Scizor, Deep Sea Tooth/Scale ->
                    # Huntail/Gorebyss, Dragon Scale -> Kingdra, King's Rock ->
                    # Politoed/Slowking).
                    elif row.get("evolution_trigger_id") == "2":
                        item_id = row.get("held_item_id")
                        if item_id:
                            evolution_item_ids.add(item_id)

            with open(
                csv_file_items_cost, mode="r", newline="", encoding="utf-8"
            ) as items_file:
                reader = csv.DictReader(items_file)
                for row in reader:
                    if row["id"] in evolution_item_ids:
                        self.evolution_items.add(row["identifier"])

        except Exception as e:
            self.logger.log_and_showinfo("error", f"Error loading evolution items: {e}")

    def write_items_file(self, itembag_list: list[Any]):
        """Writes items to the database. Legacy method kept for compatibility."""
        db = services.db
        for item in itembag_list:
            item_id = item.get("id")
            item_name = item.get("item") or item.get("item_name", "")
            quantity = item.get("quantity", 1)
            # Pass cached metadata back to database
            db.save_item(
                item_id,
                item_name,
                quantity,
                extra_data=item,
                category_id=item.get("category_id"),
                cost=item.get("cost"),
                fling_power=item.get("fling_power"),
                fling_effect_id=item.get("fling_effect_id"),
            )

    def read_items_file(self):
        """
        Reads the item list from the database.
        Returns items in the expected format for the UI, using SQL columns for efficiency.
        """
        try:
            db = services.db
            items = db.get_all_items()
            # Convert database format to UI format
            result = []
            for item in items:
                # Prioritize SQL columns over JSON blob
                cat_id = item.get("category_id")
                item_type = (
                    "TM"
                    if cat_id == 37
                    or (item.get("extra_data") or {}).get("type") == "TM"
                    else None
                )

                # Combine database columns into the UI dictionary (preserving extra_data for legacy)
                item_dict = {
                    "id": item.get("id"),
                    "item": item.get("item_name"),
                    "quantity": item.get("quantity", 1),
                    "type": item_type,
                    "category_id": cat_id,
                    "cost": item.get("cost"),
                    "fling_power": item.get("fling_power"),
                    "fling_effect_id": item.get("fling_effect_id"),
                }

                # Merge with any existing extra_data for backward compatibility
                if item.get("extra_data"):
                    for k, v in item["extra_data"].items():
                        if k not in item_dict:
                            item_dict[k] = v

                result.append(item_dict)
            return result
        except Exception as e:
            self.logger.log("error", f"Error reading items from database: {e}")
            return []

    def _normalize_item_entries(self, items_data):
        if not isinstance(items_data, list):
            return []
        normalized = []
        for raw in items_data:
            if not isinstance(raw, dict):
                continue
            name = raw.get("item")
            if not isinstance(name, str) or not name.strip():
                continue
            quantity = raw.get("quantity", 1)
            try:
                quantity = int(quantity)
            except Exception:
                quantity = 1
            if quantity < 1:
                continue
            normalized.append(
                {
                    **raw,
                    "item": name.strip(),
                    "quantity": quantity,
                }
            )
        return normalized

    def clear_layout(self, layout):
        if not is_alive(layout):
            return
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()

    def showEvent(self, event):
        self._pokemon_choices_cache = None
        self.renewWidgets()

    def show_window(self):
        # Get the geometry of the main screen
        main_screen_geometry = mw.geometry()

        # Calculate the position to center the ItemWindow on the main screen
        x = int(main_screen_geometry.center().x() - self.width() // 2)
        y = int(main_screen_geometry.center().y() - self.height() // 2)

        # Move the ItemWindow to the calculated position
        self.move(x, y)

        self.show()

    def more_info_button_act(self, item_name: str):
        from ..localized_text import item_description

        if is_unavailable_in_picker(item_name):
            self.logger.log_and_showinfo(
                "info", services.translator.translate("item_effect_unavailable")
            )
            return
        if cures_status(item_name):
            self.logger.log_and_showinfo("info", status_cure_summary(item_name))
            return
        description = item_description(
            item_name, get_id_and_description_by_item_name(item_name) or ""
        )
        self.logger.log_and_showinfo("info", f"{description}")
