from copy import deepcopy
from datetime import datetime
import random
import uuid
from pathlib import Path
from typing import Optional

from aqt import mw
from aqt.operations import QueryOp
from aqt.qt import (
    QFont,
    QLabel,
    QPainter,
    QPixmap,
    QVBoxLayout,
    QWidget,
    QDialog,
    QTimer,
    qconnect,
)
from PyQt6.QtCore import QBuffer, QByteArray, QIODevice, QSize
from PyQt6.QtGui import QColor, QImage, QMovie, QPen
from PyQt6.QtWidgets import (
    QPushButton,
)

from ..services import services
from ..functions.evolution_requirements import (
    NINCADA,
    NINJASK,
    SHEDINJA,
    TEAM_SIZE,
)
from ..functions.item_evolution import save_item_evolution
from ..functions.burmy import evolution_in_cloak, is_same_burmy
from ..functions.sprite_functions import get_sprite_path, SUBSTITUTE_PATH
from ..functions.auto_move_replacement import (
    MAX_MOVES,
    auto_move_replacement_enabled,
    saved_moves,
)
from ..functions.gift_lock import why_locked
from ..functions.move_locks import LAST_CHANGE, change_moves
from ..functions.trainer_functions import (
    auto_learn_moves,
    learned_moves_message,
    show_learned_moves,
)
from ..utils import load_custom_font, is_alive
from ..functions.pokedex_functions import (
    add_form_to_name,
    check_evolution_by_item,
    evolution_required_time,
    evolution_time_allows,
    get_base_experience,
    get_growth_rate,
    return_id_for_item_name,
    return_name_for_id,
    search_pokedex,
    search_pokedex_by_id,
    maybe_grant_shiny_charm,
)
from ..functions.pokemon_functions import (
    get_evolution_moves_for_pokemon,
    get_levelup_move_for_pokemon,
)
from ..move_names import format_move_name
from ..functions.battle_functions import calculate_hp
from ..functions.update_main_pokemon import (
    update_main_pokemon,
)
from ..functions.badges_functions import check_for_badge, receive_badge
from ..pyobj.attack_dialog import AttackDialog
from ..pyobj.settings import Settings
from ..pyobj.pokemon_obj import PokemonObject
from ..pyobj.InfoLogger import ShowInfoLogger
from ..pyobj.translator import Translator
from ..pyobj.test_window import TestWindow
from ..pyobj.reviewer_obj import Reviewer_Manager
from ..pyobj.error_handler import show_warning_with_traceback
from ..business import calculate_cp_from_dict
from ..resources import (
    addon_dir,
    evolve_image_path,
)
from ..functions.gui_functions import set_window_icon


def _load_evolution_sprite(
    pokemon_id: int, is_shiny: bool, show_gifs: bool = False
) -> tuple[bytes, bool]:
    """Resolve and read an evolution sprite on a worker."""
    sprite_type = "gif" if show_gifs else "png"
    path = get_sprite_path("front", sprite_type, pokemon_id, is_shiny, "N")
    if is_shiny and path == SUBSTITUTE_PATH:
        path = get_sprite_path("front", sprite_type, pokemon_id, False, "N")
    try:
        sprite = Path(path).read_bytes()
    except FileNotFoundError:
        if show_gifs:
            return _load_evolution_sprite(pokemon_id, is_shiny)
        # A partial sprite pack may lack even the substitute. Qt can still draw
        # the background/text, and a concurrent download may supply it later.
        return b"", False
    return sprite, Path(path).suffix.lower() == ".gif"


def _moves_gained_on_evolution(species_name, level):
    """Level-up moves for *level* plus the moves granted by evolving, deduped."""
    moves = get_levelup_move_for_pokemon(species_name, level)
    for move in get_evolution_moves_for_pokemon(species_name, level):
        if move not in moves:
            moves.append(move)

    return moves


def _shown_name(pokemon_id, fallback) -> str:
    """The name the player knows it by, never an internal one like "wormadam-sandy"."""
    from ..functions.pokedex_functions import get_pretty_name_for_id

    name = get_pretty_name_for_id(pokemon_id)
    return name if name != "Pokémon not found" else str(fallback).capitalize()


def _prepare_evolution_moves(pokemon, offered):
    """Return the moves to keep and any offers left for the manual dialogs.

    The moves are a copy, or None if the saved ones can't be read. Those stay as
    they are, because a guess here would overwrite them.
    """
    attacks = saved_moves(pokemon)
    if attacks is None:
        return None, ()
    if auto_move_replacement_enabled(services.settings):
        chosen = auto_learn_moves(pokemon, attacks, offered)
        if chosen is not None:
            return chosen, ()
    return attacks, offered


class EvoWindow(QWidget):
    def __init__(
        self,
        logger: ShowInfoLogger,
        settings_obj: Settings,
        main_pokemon: PokemonObject,
        translator: Translator,
        reviewer_obj: Reviewer_Manager,
        test_window: TestWindow,
        achievements: dict,
    ):
        super().__init__()
        set_window_icon(self)
        self._display_request = None
        self._pending_evolutions = []
        self._pending_offer_retries = {}
        self._pending_offer_request = None
        self._current_offer = None
        self._next_offer_scheduled = False
        self._evolution_movies = []
        self._evolution_canvas = None
        self._evolution_base_pixmap = None
        self._evolution_instruction = None
        self.init_ui()

        # To avoid circular imports, instead of importing those things, we
        # save a reference to them as an attribute
        self.logger = logger
        self.settings_obj = settings_obj
        self.main_pokemon = main_pokemon
        self.translator = translator
        self.reviewer_obj = reviewer_obj
        self.test_window = test_window
        self.achievements = achievements

    def init_ui(self):
        basic_layout = QVBoxLayout()
        self.setWindowTitle("Your Pokémon is about to Evolve")
        self.setLayout(basic_layout)

    def open_dynamic_window(self):
        self.show()

    def _should_show_sprites(self) -> bool:
        """Check if sprites should be shown based on the global setting."""
        if self.settings_obj is None:
            return True
        try:
            return self.settings_obj.get("gui.show_sprites_across_ankimon", True)
        except Exception:
            return True

    def _should_show_gifs(self) -> bool:
        if self.settings_obj is None:
            return True
        try:
            return self.settings_obj.get("gui.gif_in_collection", True)
        except Exception:
            return True

    @staticmethod
    def _fit_evolution_sprite_box(
        src_w: int,
        src_h: int,
        x: int,
        y: int,
        max_width: int,
        max_height: int,
        upscale: bool = False,
        center: bool = False,
    ) -> Optional[tuple[int, int, int, int]]:
        """Return ``(draw_x, draw_y, draw_w, draw_h)`` fitted inside the target box."""
        if src_w <= 0 or src_h <= 0 or max_width <= 0 or max_height <= 0:
            return None
        limit = float("inf") if upscale else 1
        scale = min(limit, max_width / src_w, max_height / src_h)
        draw_w = max(1, round(src_w * scale))
        draw_h = max(1, round(src_h * scale))
        draw_x = x + (max_width - draw_w) // 2 if center else x
        draw_y = y + (max_height - draw_h) // 2 if center else y
        return draw_x, draw_y, draw_w, draw_h

    def _add_evolution_sprite(
        self,
        parent,
        sprite,
        x,
        y,
        max_width,
        max_height,
        upscale=False,
        center=False,
    ):
        """Draw a sprite fitted into the box; ``upscale`` enlarges small ones and ``center`` centers it."""
        sprite_data, animated = sprite
        if not sprite_data or self._evolution_base_pixmap is None:
            return

        if animated:
            buffer = QBuffer(parent)
            buffer.setData(QByteArray(sprite_data))
            if buffer.open(QIODevice.OpenModeFlag.ReadOnly):
                movie = QMovie(parent)
                movie.setDevice(buffer)
                # Measure independently so QMovie decodes every frame at the
                # requested size, including the first cached frame.
                frame = QImage.fromData(sprite_data)
                fitted = (
                    self._fit_evolution_sprite_box(
                        frame.width(),
                        frame.height(),
                        x,
                        y,
                        max_width,
                        max_height,
                        upscale=upscale,
                        center=center,
                    )
                    if not frame.isNull()
                    else None
                )
                if fitted is not None:
                    draw_x, draw_y, draw_w, draw_h = fitted
                    movie.setScaledSize(QSize(draw_w, draw_h))
                    movie.setCacheMode(QMovie.CacheMode.CacheAll)
                    movie.jumpToFrame(0)
                    self._evolution_movies.append((buffer, movie, draw_x, draw_y))
                    self._evolution_canvas = parent
                    movie.frameChanged.connect(
                        lambda _frame: self._refresh_evolution_canvas()
                    )
                    self._refresh_evolution_canvas()
                    movie.start()
                    return
                movie.setDevice(None)
                buffer.close()
                movie.deleteLater()
                buffer.deleteLater()
            else:
                buffer.deleteLater()

        pixmap = QPixmap()
        if not pixmap.loadFromData(sprite_data):
            return
        fitted = self._fit_evolution_sprite_box(
            pixmap.width(),
            pixmap.height(),
            x,
            y,
            max_width,
            max_height,
            upscale=upscale,
            center=center,
        )
        if fitted is None:
            return
        draw_x, draw_y, draw_w, draw_h = fitted
        pixmap = pixmap.scaled(draw_w, draw_h)
        painter = QPainter(self._evolution_base_pixmap)
        painter.drawPixmap(draw_x, draw_y, pixmap)
        self._draw_evolution_instruction(painter)
        painter.end()
        parent.setPixmap(self._evolution_base_pixmap)

    def _refresh_evolution_canvas(self):
        if (
            self._evolution_canvas is None
            or self._evolution_base_pixmap is None
            or not is_alive(self._evolution_canvas)
        ):
            return
        pixmap = self._evolution_base_pixmap.copy()
        painter = QPainter(pixmap)
        for _buffer, movie, x, y in self._evolution_movies:
            frame = movie.currentPixmap()
            if not frame.isNull():
                painter.drawPixmap(x, y, frame)
        self._draw_evolution_instruction(painter)
        painter.end()
        self._evolution_canvas.setPixmap(pixmap)

    def _draw_evolution_instruction(self, painter):
        if self._evolution_instruction is None:
            return
        x, y, text = self._evolution_instruction
        font = QFont()
        font.setPointSize(12)
        painter.setFont(font)
        painter.setPen(QPen(QColor(255, 255, 255)))
        painter.drawText(x, y, text)

    def _stop_evolution_movies(self):
        for buffer, movie, _x, _y in self._evolution_movies:
            movie.stop()
            movie.setDevice(None)
            buffer.close()
            movie.deleteLater()
            buffer.deleteLater()
        self._evolution_movies.clear()
        self._evolution_canvas = None
        self._evolution_base_pixmap = None
        self._evolution_instruction = None

    _MAX_OFFER_READ_RETRIES = 3
    _OFFER_RETRY_DELAY_MS = 100

    def _pending_evolution_queue(self) -> list:
        queue = getattr(self, "_pending_evolutions", None)
        if not isinstance(queue, list):
            queue = []
            self._pending_evolutions = queue
        return queue

    def _pending_offer_retry_counts(self) -> dict:
        retries = getattr(self, "_pending_offer_retries", None)
        if not isinstance(retries, dict):
            retries = {}
            self._pending_offer_retries = retries
        return retries

    @staticmethod
    def _offer_key(individual_id, prevo_id, evo_id, item_name):
        return (str(individual_id), str(prevo_id), str(evo_id), item_name)

    @staticmethod
    def _current_save_context():
        db = services.db
        return (db, getattr(db, "db_path", None), getattr(mw, "col", None))

    @staticmethod
    def _same_save_context(left, right) -> bool:
        return left[0] is right[0] and left[1] == right[1] and left[2] is right[2]

    def _schedule_next_evolution(self, delay_ms: int = 0):
        queue = self._pending_evolution_queue()
        if (
            not queue
            or getattr(self, "_next_offer_scheduled", False)
            or getattr(self, "_pending_offer_request", None) is not None
        ):
            return
        self._next_offer_scheduled = True
        QTimer.singleShot(delay_ms, self._show_next_evolution)

    def _show_next_evolution(self):
        self._next_offer_scheduled = False
        if (
            not is_alive(self)
            or getattr(self, "_display_request", None) is not None
            or getattr(self, "_pending_offer_request", None) is not None
        ):
            return
        queue = self._pending_evolution_queue()
        retries = self._pending_offer_retry_counts()
        current_context = self._current_save_context()
        while queue:
            entry = queue[0]
            db, db_path, queued_col, individual_id, prevo_id, evo_id, item_name = entry
            offer_key = self._offer_key(individual_id, prevo_id, evo_id, item_name)
            if not self._same_save_context((db, db_path, queued_col), current_context):
                queue.pop(0)
                retries.pop(offer_key, None)
                continue
            if db is None:
                queue.pop(0)
                retries.pop(offer_key, None)
                continue

            request = (entry, object())
            self._pending_offer_request = request

            def load(_col, _db=db, _individual_id=individual_id):
                return _db.get_pokemon(_individual_id)

            def finish(pokemon, _exc=None):
                if getattr(self, "_pending_offer_request", None) is not request:
                    return
                self._pending_offer_request = None
                if (
                    not is_alive(self)
                    or getattr(self, "_display_request", None) is not None
                ):
                    return
                if not queue or queue[0] is not entry:
                    self._schedule_next_evolution()
                    return
                if not self._same_save_context(
                    (db, db_path, queued_col), self._current_save_context()
                ):
                    queue.pop(0)
                    retries.pop(offer_key, None)
                    self._show_next_evolution()
                    return
                if _exc is not None:
                    logger = getattr(self, "logger", None)
                    if logger is not None:
                        logger.log(
                            "warning",
                            f"Could not read queued evolution offer for {individual_id}: {_exc}",
                        )
                    attempt = retries.get(offer_key, 0) + 1
                    if attempt <= self._MAX_OFFER_READ_RETRIES:
                        retries[offer_key] = attempt
                        self._schedule_next_evolution(self._OFFER_RETRY_DELAY_MS)
                        return
                    queue.pop(0)
                    retries.pop(offer_key, None)
                    self._show_next_evolution()
                    return

                queue.pop(0)
                retries.pop(offer_key, None)
                if pokemon is None:
                    self._show_next_evolution()
                    return
                if isinstance(pokemon, dict):
                    if str(pokemon.get("id")) != str(prevo_id) and not is_same_burmy(
                        pokemon.get("id"), prevo_id
                    ):
                        self._show_next_evolution()
                        return
                    if item_name is None and (
                        pokemon.get("everstone") is True
                        or pokemon.get("evolution_rejected") is True
                    ):
                        self._show_next_evolution()
                        return
                self.ask_pokemon_evo(individual_id, prevo_id, evo_id, item_name)

            try:
                QueryOp(
                    parent=mw,
                    op=load,
                    success=lambda pokemon: finish(pokemon),
                ).failure(
                    lambda exc: finish(None, exc)
                ).without_collection().run_in_background()
            except Exception as exc:
                finish(None, exc)
            return
        retries.clear()

    def queue_pokemon_evo(
        self,
        individual_id: int,
        prevo_id: int,
        evo_id: int,
        item_name: Optional[str] = None,
    ):
        """Show an evolution offer, or queue it until the current display closes."""
        offer_key = self._offer_key(individual_id, prevo_id, evo_id, item_name)
        queue = self._pending_evolution_queue()
        context = self._current_save_context()
        display_request = getattr(self, "_display_request", None)
        if display_request is None:
            queue[:] = [
                entry
                for entry in queue
                if not (
                    self._same_save_context(entry[:3], context)
                    and self._offer_key(entry[3], entry[4], entry[5], entry[6])
                    == offer_key
                )
            ]
            self._pending_offer_retry_counts().pop(offer_key, None)
            self._pending_offer_request = None
            self.ask_pokemon_evo(individual_id, prevo_id, evo_id, item_name)
            return
        if (
            isinstance(display_request, tuple)
            and len(display_request) >= 3
            and self._same_save_context(display_request, context)
            and offer_key == getattr(self, "_current_offer", None)
        ) or any(
            self._same_save_context(entry[:3], context)
            and self._offer_key(entry[3], entry[4], entry[5], entry[6]) == offer_key
            for entry in queue
        ):
            return
        queue.append((*context, individual_id, prevo_id, evo_id, item_name))

    def _clear_active_display(self):
        self._display_request = None
        self._current_offer = None
        self._stop_evolution_movies()

    def closeEvent(self, event):
        self._clear_active_display()
        super().closeEvent(event)
        self._schedule_next_evolution()

    def hideEvent(self, event):
        # Minimize/exposure notifications can leave the widget logically
        # visible. Only an explicit hide dismisses the request, including a
        # hide() while already minimized (isMinimized() alone misses that).
        if not event.spontaneous() and self.isHidden():
            self._clear_active_display()
            super().hideEvent(event)
            self._schedule_next_evolution()
            return
        super().hideEvent(event)

    def _request_is_current(self, request) -> bool:
        """Discard callbacks/actions from closed windows or a different profile."""
        if not is_alive(self) or self._display_request is not request:
            return False
        db, db_path, collection = request
        if (
            services.db is not db
            or getattr(db, "db_path", None) != db_path
            or mw.col is not collection
        ):
            self.close()
            return False
        return True

    def _run_display_action(self, request, action):
        if self._request_is_current(request):
            action()

    def _start_display(self, load, render, width, height):
        """Prepare plain image data off-thread and keep all widget work on Qt."""
        self._stop_evolution_movies()
        self._pending_offer_request = None
        db = services.db
        request = (db, getattr(db, "db_path", None), mw.col)
        self._display_request = request
        self.setMaximumWidth(width)
        self.setMaximumHeight(height)
        # Without a color, the text would be nearly black in Anki's light mode.
        self.setStyleSheet("background-color: rgb(44,44,44); color: #f0f0f0;")
        self.clear_layout(self.layout())
        loading_label = QLabel("Loading evolution…")
        self.layout().addWidget(loading_label)
        close_button = QPushButton("Close")
        qconnect(
            close_button.clicked,
            lambda: self._run_display_action(request, self.close),
        )
        self.layout().addWidget(close_button)
        loading_label.show()
        close_button.show()
        self.show()

        def failure(exc):
            if not self._request_is_current(request):
                return
            self.logger.log("error", f"Could not load evolution screen: {exc}")
            self.clear_layout(self.layout())
            error_label = QLabel("Could not load this evolution screen.")
            self.layout().addWidget(error_label)
            retry_button = QPushButton("Retry")
            qconnect(
                retry_button.clicked,
                lambda: self._run_display_action(
                    request, lambda: self._start_display(load, render, width, height)
                ),
            )
            self.layout().addWidget(retry_button)
            close_button = QPushButton("Close")
            qconnect(
                close_button.clicked,
                lambda: self._run_display_action(request, self.close),
            )
            self.layout().addWidget(close_button)
            error_label.show()
            retry_button.show()
            close_button.show()

        def success(result):
            if not self._request_is_current(request):
                return
            try:
                render(result)
            except Exception as exc:
                # QueryOp's failure handler covers worker errors, not exceptions
                # raised by its main-thread success callback.
                failure(exc)

        if load is None:
            # No cosmetic DB/filesystem work is needed while sprites are hidden.
            success(None)
            return
        try:
            QueryOp(parent=mw, op=load, success=success).failure(
                failure
            ).without_collection().run_in_background()
        except Exception as exc:
            failure(exc)

    def display_evo_complete(self, prevo_id: int, evo_id: int, is_shiny: bool = False):
        """
        Displays the GUI notification that the given Pokemon has evolved.

        This function handles the overall display logic and calls the
        underlying layout generator to build the GUI content.

        Args:
            prevo_id (int): The identifier (National Pokedex Number) of the Pokémon to evolve.
            evo_id (int): The identifier (National Pokedex Number) of the evolved Pokémon.
            is_shiny (bool): Shiny status from the successfully saved Pokémon.
        """
        self._current_offer = None
        load = None
        if self._should_show_sprites():

            def load(_col):
                return _load_evolution_sprite(
                    evo_id, is_shiny, self._should_show_gifs()
                )
        self._start_display(
            load,
            lambda sprite: self._show_evo_complete(prevo_id, evo_id, sprite),
            500,
            300,
        )

    def _show_evo_complete(self, prevo_id, evo_id, sprite):
        self.clear_layout(self.layout())
        layout = self.layout()
        pkmn_label = self._display_evo_complete_layout(prevo_id, evo_id, sprite)
        layout.addWidget(pkmn_label)
        # Give the celebration screen an explicit way to dismiss itself instead
        # of leaving the user to find the OS window-close button (the only exit
        # this screen used to offer).
        close_button = QPushButton("Close")
        # In the color of this darker window, the button would hardly show.
        close_button.setStyleSheet("background-color: rgb(44,44,44);")
        request = self._display_request
        qconnect(
            close_button.clicked,
            lambda: self._run_display_action(request, self.close),
        )
        layout.addWidget(close_button)
        self.setStyleSheet("background-color: rgb(14,14,14); color: #f0f0f0;")
        self.setLayout(layout)
        self.setMaximumWidth(500)
        self.setMaximumHeight(300)
        self.show()

    def _display_evo_complete_layout(self, prevo_id: int, evo_id: int, sprite: bytes):
        """
        Creates the GUI layout for the successful evolution.

        This function generates the visual components (images, text, etc.)
        to inform the user that a Pokémon has evolved.

        Args:
            prevo_id (int): The identifier (National Pokedex Number) of the Pokémon to evolve.
            evo_id (int): The identifier (National Pokedex Number) of the evolved Pokémon.
        """
        bckgimage_path = addon_dir / "addon_sprites" / "starter_screen" / "bg.png"
        prevo_name = return_name_for_id(prevo_id)
        evo_name = return_name_for_id(evo_id)

        # Load the background image
        pixmap_bckg = QPixmap()
        pixmap_bckg.load(str(bckgimage_path))
        show_sprites = self._should_show_sprites()

        # Merge the background image and the Pokémon image
        merged_pixmap = QPixmap(pixmap_bckg.size())
        merged_pixmap.fill(QColor(0, 0, 0, 0))

        # merge both images together
        painter = QPainter(merged_pixmap)

        if show_sprites:
            painter.drawPixmap(0, 0, pixmap_bckg)

        # Only load and draw the Pokémon sprite if sprites are enabled
        # custom font
        custom_font = load_custom_font(20, int(self.settings_obj.get("misc.language")))
        message_box_text = (
            f"{_shown_name(prevo_id, prevo_name)} has evolved to "
            f"{_shown_name(evo_id, evo_name)} !"
        )
        self.logger.log("game", message_box_text)
        # Draw the text on top of the image
        # Adjust the font size as needed
        painter.setFont(custom_font)
        painter.setPen(QColor(255, 255, 255))  # Text color
        painter.drawText(40, 290, message_box_text)

        painter.end()
        # Set the merged image as the pixmap for the QLabel

        pkmn_label = QLabel()
        pkmn_label.setPixmap(merged_pixmap)
        pkmn_label.setFixedSize(merged_pixmap.size())
        self._evolution_base_pixmap = merged_pixmap.copy()
        if show_sprites and sprite:
            # The celebration screen has always enlarged the sprite to fill
            # its 250px box (front PNGs are only 96px).
            self._add_evolution_sprite(
                pkmn_label, sprite, 125, 10, 250, 250, upscale=True
            )
        return pkmn_label

    def ask_pokemon_evo(
        self,
        individual_id: int,
        prevo_id: int,
        evo_id: int,
        item_name: Optional[str] = None,
    ):
        """
        Displays the GUI notification that the given Pokemon is about to evolve.

        This function handles the overall display logic and calls the
        underlying layout generator to build the GUI content.

        Args:
            individual_id (int): The UUID of the Pokemon to evolve.
            prevo_id (int): The identifier (National Pokedex Number) of the Pokémon to evolve.
            evo_id (int): The identifier (National Pokedex Number) of the evolved Pokémon.
            item_name (str, optional): The evolution item (stone) used, consumed
                from the bag when the evolution is confirmed. Defaults to None.
        """

        db = services.db
        self._current_offer = self._offer_key(
            individual_id, prevo_id, evo_id, item_name
        )
        load = None
        if self._should_show_sprites():

            def load(_col):
                pokemon = db.get_pokemon(individual_id)
                if not isinstance(pokemon, dict):
                    raise LookupError(f"Pokemon {individual_id} could not be loaded")
                # A Burmy that changed its cloak since then has not evolved.
                if str(pokemon.get("id")) != str(prevo_id) and not is_same_burmy(
                    pokemon.get("id"), prevo_id
                ):
                    raise ValueError(
                        f"Pokemon {individual_id} has already changed species"
                    )
                is_shiny = bool(pokemon.get("shiny", False))
                return (
                    _load_evolution_sprite(
                        prevo_id, is_shiny, self._should_show_gifs()
                    ),
                    _load_evolution_sprite(evo_id, is_shiny, self._should_show_gifs()),
                )

        self._start_display(
            load,
            lambda sprites: self._show_evolution_prompt(
                individual_id, prevo_id, evo_id, item_name, sprites
            ),
            600,
            530,
        )

    def _show_evolution_prompt(
        self, individual_id, prevo_id, evo_id, item_name, sprites
    ):
        self.clear_layout(self.layout())
        layout = self.layout()
        pokemon_images, evolve_button, dont_evolve_button = (
            self._ask_pokemon_evo_layout(
                individual_id, prevo_id, evo_id, item_name, sprites
            )
        )
        layout.addWidget(pokemon_images)
        layout.addWidget(evolve_button)
        layout.addWidget(dont_evolve_button)
        self.setStyleSheet("background-color: rgb(44,44,44); color: #f0f0f0;")
        self.setLayout(layout)
        self.show()

    def _ask_pokemon_evo_layout(
        self,
        individual_id: int,
        prevo_id: int,
        evo_id: int,
        item_name: Optional[str] = None,
        sprites=None,
    ):
        """
        Creates the GUI layout for the upcoming evolution.

        This function generates the visual components (images, text, etc.)
        to inform the user that a Pokémon is about to evolve.

        Args:
            individual_id (int): The UUID of the Pokemon to evolve.
            prevo_id (int): The identifier (National Pokedex Number) of the Pokémon to evolve.
            evo_id (int): The identifier (National Pokedex Number) of the evolved Pokémon.
            item_name (str, optional): The evolution item (stone) used, if any.
        """

        # Update mainpokemon_evolution and handle evolution logic
        prevo_name = return_name_for_id(prevo_id)
        evo_name = return_name_for_id(evo_id)

        # Check if sprites should be shown
        show_sprites = self._should_show_sprites()

        # Load the background image
        pixmap_bckg = QPixmap()
        pixmap_bckg.load(str(evolve_image_path))

        # Merge the background image and the Pokémon image
        merged_pixmap = QPixmap(pixmap_bckg.size())
        merged_pixmap.fill(QColor(0, 0, 0, 0) if show_sprites else QColor(44, 44, 44))
        # merged_pixmap.fill(Qt.transparent)
        # merge both images together
        painter = QPainter(merged_pixmap)
        if show_sprites:
            painter.drawPixmap(0, 0, pixmap_bckg)

        # Only load, resize, and draw Pokémon sprites if sprites are enabled
        # Draw the text on top of the image
        font = QFont()
        font.setPointSize(12)  # Adjust the font size as needed
        painter.setFont(font)
        painter.setPen(QPen(QColor(255, 255, 255)))
        painter.drawText(
            150,
            35,
            f"{_shown_name(prevo_id, prevo_name)} is evolving to "
            f"{add_form_to_name(_shown_name(evo_id, evo_name), evo_id)}",
        )
        painter.drawText(
            95, 430, "Choose to evolve your Pokémon, or cancel to keep it as is"
        )
        painter.end()
        self._evolution_instruction = (
            95,
            430,
            "Choose to evolve your Pokémon, or cancel to keep it as is",
        )

        # Create buttons for catching and killing the Pokémon
        evolve_button = QPushButton("Evolve Pokémon")
        dont_evolve_button = QPushButton("Cancel Evolution")
        request = self._display_request
        qconnect(
            evolve_button.clicked,
            lambda: self._run_display_action(
                request,
                lambda: self.evolve_pokemon(
                    individual_id,
                    prevo_id,
                    prevo_name,
                    evo_id,
                    evo_name,
                    self.main_pokemon,
                    item_name,
                ),
            ),
        )
        qconnect(
            dont_evolve_button.clicked,
            lambda: self._run_display_action(
                request,
                lambda: self.cancel_evolution(individual_id, prevo_name, item_name),
            ),
        )

        # Set the merged image as the pixmap for the QLabel
        evo_image_label = QLabel()
        evo_image_label.setPixmap(merged_pixmap)
        evo_image_label.setFixedSize(merged_pixmap.size())
        self._evolution_base_pixmap = merged_pixmap.copy()
        if show_sprites and sprites:
            # Keep both sprites centered within evo_temp.jpg's (594x448) top and
            # bottom blue bands (y=66..166 and y=288..388), clear of the central
            # Evolution logo (y=167..284) and the bottom prompt text (y=430).
            self._add_evolution_sprite(
                evo_image_label,
                sprites[0],
                247,
                66,
                100,
                100,
                upscale=True,
                center=True,
            )
            self._add_evolution_sprite(
                evo_image_label,
                sprites[1],
                247,
                288,
                100,
                100,
                upscale=True,
                center=True,
            )

        return evo_image_label, evolve_button, dont_evolve_button

    def clear_layout(self, layout):
        self._stop_evolution_movies()
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()

    def _leave_shedinja(self, db, ninjask, attacks):
        """Add the Shedinja that appears when a Nincada evolves, as in the games.

        ``attacks`` are the moves Nincada knew, without those Ninjask gained.

        It shares Nincada's level, IVs, EVs, nature, moves and shininess, but is
        a Pokémon of its own: no nickname, held item, friendship or record. It
        joins the team, and does not appear when there is no free place on it. If the
        Nincada is a locked gift, it is locked too, and waits in the PC. It also goes
        there if a locked Pokémon, which the Team page doesn't show, has the last place.
        The spare Poké Ball the games also ask for is not needed.
        """

        def members(**which):
            # A released or traded Pokémon stays in the saved team, but its place
            # is free.
            return [
                member
                for member in db.get_team(**which)
                if db.get_pokemon(member["individual_id"])
            ]

        fighters, team = members(), members(with_locked=True)
        if len(fighters) >= TEAM_SIZE:
            self.logger.log_and_showinfo(
                "info",
                "A Shedinja would have appeared too, but your team has no free place.",
            )
            return
        if not fighters:
            # Without a team, the active Pokémon fights the mobile battles.
            # Shedinja must not take its place.
            active = db.get_main_pokemon()
            member = active and {"individual_id": active["individual_id"]}
            if member and member not in team:
                team.append(member)
        shedinja = deepcopy(ninjask)
        # It has Nincada's moves. The change to take back is Ninjask's.
        change_moves(shedinja, attacks)
        shedinja.pop(LAST_CHANGE, None)
        for key in ("gift_id", "gift_from"):  # Only Nincada was the gift.
            shedinja.pop(key, None)
        name = search_pokedex_by_id(SHEDINJA)
        base_stats = search_pokedex(name, "baseStats")
        shedinja.update(
            individual_id=str(uuid.uuid4()),
            id=SHEDINJA,
            name=name.capitalize(),
            nickname="",
            gender="N",
            type=search_pokedex(name, "types"),
            ability=search_pokedex(name, "abilities")["0"],
            base_stats=base_stats,
            stats=base_stats,
            current_hp=1,
            growth_rate=get_growth_rate(SHEDINJA),
            base_experience=get_base_experience(SHEDINJA),
            friendship=0,
            pokemon_defeated=0,
            held_item=None,
            everstone=False,
            is_favorite=False,
            captured_date=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        )
        shedinja["cp"] = calculate_cp_from_dict(shedinja)
        if not db.save_pokemon(shedinja):
            raise RuntimeError("the save refused it")
        why_in_pc = why_locked(shedinja, db)
        if not why_in_pc and len(team) >= TEAM_SIZE:
            why_in_pc = "A locked Pokémon has the last place on your team."
        if why_in_pc:
            self.logger.log_and_showinfo(
                "info", f"A Shedinja appeared in your PC too! {why_in_pc}"
            )
            return
        try:
            db.save_team([*team, {"individual_id": shedinja["individual_id"]}])
        except Exception as e:
            self.logger.log("error", f"Could not put Shedinja on the team: {e}")
            self.logger.log_and_showinfo(
                "warning",
                "A Shedinja appeared too, but it could not join your team. "
                "You can add it from your PC.",
            )
            return
        if services.trainer_card is not None:
            services.trainer_card.reload_team()
        self.logger.log_and_showinfo("info", "A Shedinja appeared on your team too!")

    def evolve_pokemon(
        self,
        individual_id,
        prevo_id,
        prevo_name,
        evo_id,
        evo_name,
        main_pokemon,
        item_name=None,
    ):
        """Evolve a pokemon and save to database."""
        db = services.db

        try:
            source_db_path = db.db_path if item_name else None
            pokemon = db.get_pokemon(individual_id)
            if not pokemon:
                self.logger.log(
                    "error", f"Could not find pokemon with id {individual_id}"
                )
                return

            # Guard against double-evolution: only proceed if this Pokémon is
            # still the expected pre-evolution species. A stale "Evolve now"
            # button or a re-shown evolution window could otherwise re-trigger
            # this on an already-evolved Pokémon (re-rolling its moves/ability).
            # A Burmy that changed its cloak since then has not evolved.
            if str(pokemon.get("id")) != str(prevo_id) and not is_same_burmy(
                pokemon.get("id"), prevo_id
            ):
                self.logger.log(
                    "info",
                    f"Skipping evolution for {individual_id}: already evolved "
                    f"(current id {pokemon.get('id')}, expected pre-evo {prevo_id}).",
                )
                return

            prevo_id = pokemon["id"]  # The cloak it wears now
            in_cloak = evolution_in_cloak(evo_id, prevo_id)
            if in_cloak != evo_id:
                evo_id, evo_name = in_cloak, return_name_for_id(in_cloak)

            # Detect record changes made during move dialogs’ nested event loops.
            expected_pokemon = deepcopy(pokemon) if item_name else None

            # Record the old species before replacing its only recoverable record.
            if not item_name and hasattr(db, "mark_as_caught"):
                try:
                    db.mark_as_caught(int(prevo_id))
                except Exception as e:
                    self.logger.log(
                        "error",
                        f"Failed to mark pre-evolution {prevo_id} as caught; it will "
                        f"be missing from the Pokedex: {e}",
                    )

            pokemon["name"] = evo_name.capitalize()
            pokemon["id"] = evo_id
            pokemon["type"] = search_pokedex(evo_name.lower(), "types")
            base_stats = search_pokedex(evo_name.lower(), "baseStats")
            pokemon["base_stats"] = base_stats
            pokemon["stats"] = base_stats
            moves_before = saved_moves(pokemon)
            attacks, new_attacks = _prepare_evolution_moves(
                pokemon,
                _moves_gained_on_evolution(evo_name.lower(), int(pokemon["level"])),
            )
            replaced_moves = []
            for new_attack in new_attacks:
                if new_attack not in attacks:
                    if len(attacks) < MAX_MOVES:
                        attacks.append(new_attack)
                    else:
                        # Parent to the Anki main window, not this evolution
                        # popup. EvoWindow is a separate top-level window that
                        # gets torn down/hidden mid-flow; a child dialog of it
                        # can lose its focus/taskbar cue or misbehave on macOS.
                        # Let exec() establish modality before the timer raises
                        # and activates the visible dialog.
                        dialog = AttackDialog(attacks, new_attack, parent=mw)
                        QTimer.singleShot(
                            0,
                            lambda: (
                                dialog.raise_(),
                                dialog.activateWindow(),
                            ),
                        )
                        try:
                            _accepted = dialog.exec() == QDialog.DialogCode.Accepted
                        finally:
                            dialog.deleteLater()
                        if _accepted:
                            selected_attack = dialog.selected_attack
                            try:
                                index_to_replace = attacks.index(selected_attack)
                                attacks[index_to_replace] = new_attack
                                replaced_moves.append((selected_attack, new_attack))
                            except ValueError:
                                self.logger.log_and_showinfo(
                                    "info",
                                    self.translator.translate(
                                        "selected_attack_not_found",
                                        selected_attack=format_move_name(
                                            selected_attack
                                        ),
                                    ),
                                )
                        else:
                            self.logger.log_and_showinfo(
                                "info", self.translator.translate("no_attack_selected")
                            )
            if attacks is not None:
                change_moves(
                    pokemon,
                    attacks,
                    automatic=(
                        auto_move_replacement_enabled(services.settings)
                        and not replaced_moves
                    ),
                )
            pokemon["xp"] = 0
            hp_stat = int(base_stats["hp"])
            iv = pokemon["iv"]
            ev = pokemon["ev"]
            level = pokemon["level"]
            max_hp = calculate_hp(
                hp_stat, level, ev, iv, pokemon_id=evo_id, pokemon_name=evo_name
            )
            pokemon.pop("hp", None)
            # Evolving fully heals the Pokemon to its new max HP (Ankimon's
            # long-standing behaviour, kept on purpose).
            pokemon["current_hp"] = int(max_hp)
            pokemon["battle_status"] = "fighting"
            try:
                pokemon["growth_rate"] = get_growth_rate(int(evo_id))
            except (ValueError, TypeError):
                # Regional/other forms carry 10xxx ids that aren't in
                # poke_species.csv, so get_growth_rate raises for them on this
                # base (until F17's graceful-fallback version lands). Keep the
                # pre-evolution's growth rate — a family-level trait — so the
                # evolution still completes instead of aborting. Matches F17's
                # eventual "medium" fallback for ids it cannot resolve.
                pokemon["growth_rate"] = pokemon.get("growth_rate") or "medium"
            pokemon["base_experience"] = get_base_experience(int(evo_id))
            abilities = search_pokedex(evo_name.lower(), "abilities")
            numeric_abilities = None
            try:
                numeric_abilities = {k: v for k, v in abilities.items() if k.isdigit()}
            except Exception:
                pass
            if numeric_abilities:
                abilities_list = list(numeric_abilities.values())
                pokemon["ability"] = random.choice(abilities_list)
            else:
                pokemon["ability"] = self.translator.translate("no_ability")

            # Carry the nickname across evolution: only rewrite it when the user
            # never set a custom one (empty, or still matching the pre-evolution
            # species by its CSV or pretty name). Custom nicknames are preserved.
            # Regional/hyphenated forms use the pretty pokedex name so the label
            # reads "Mr. Rime" rather than "mr-rime".
            from ..functions.pokedex_functions import get_pretty_name_for_id

            def _normalize_nick(value):
                return (
                    str(value)
                    .lower()
                    .replace(" ", "")
                    .replace("-", "")
                    .replace("'", "")
                    .replace(".", "")
                    .replace(":", "")
                )

            old_nickname = pokemon.get("nickname", "")
            prevo_pretty = get_pretty_name_for_id(prevo_id)
            norm_old = _normalize_nick(old_nickname)
            is_default = (
                not old_nickname
                or norm_old == _normalize_nick(prevo_name)
                or norm_old == _normalize_nick(prevo_pretty)
            )
            if is_default:
                pretty_evo = get_pretty_name_for_id(evo_id)
                if pretty_evo == "Pokémon not found":
                    pretty_evo = evo_name.replace("-", " ").title()
                pokemon["nickname"] = pretty_evo

            # Recompute Combat Power from the evolved base stats so the stored
            # CP isn't left stale after evolution.
            pokemon["cp"] = calculate_cp_from_dict(pokemon)

            # Evolving from a previously-rejected state clears the soft flag so
            # the auto prompt resumes for the new form's future evolutions.
            pokemon["evolution_rejected"] = False

            # A move-use count (e.g. Psyshield Bash uses) only ever counts
            # toward the evolution that has just happened.
            pokemon.pop("evo_condition", None)

            # Commit only after all move dialogs finish.
            if item_name:
                target_data = {
                    "evoCondition": search_pokedex(evo_name.lower(), "evoCondition")
                }
                if not evolution_time_allows(target_data):
                    required_time = evolution_required_time(target_data)
                    self.logger.log_and_showinfo(
                        "info",
                        f"This Pokemon evolves with this item only during the "
                        f"{required_time}. Nothing was used; try again then.",
                    )
                    return
                # The active region can have changed since the window opened. The same
                # item gives another form then.
                item_id = return_id_for_item_name(item_name)
                gives = check_evolution_by_item(prevo_id, item_id, pokemon.get("gender"))
                if gives != int(evo_id):
                    self.logger.log_and_showinfo(
                        "info",
                        "This Pokemon doesn't evolve into that with this item anymore. "
                        "Nothing was used.",
                    )
                    return
                try:
                    committed = (
                        services.db is db
                        and db.db_path == source_db_path
                        and save_item_evolution(
                            db, expected_pokemon, pokemon, item_name
                        )
                    )
                except Exception as e:
                    # Persistence failures roll back; log the cause and offer a retry.
                    self.logger.log(
                        "error", f"Item evolution could not be committed: {e}"
                    )
                    committed = False
                if not committed:
                    self.logger.log_and_showinfo(
                        "warning",
                        "Evolution could not be completed because the Pokémon, "
                        "item, or profile changed, or the database was busy. "
                        "Nothing was used — please try again.",
                    )
                    return
            elif not db.save_pokemon(pokemon):
                self.logger.log(
                    "error", f"Failed to save evolved pokemon {individual_id}"
                )
                return

            if int(prevo_id) == NINCADA and int(evo_id) == NINJASK:
                try:
                    self._leave_shedinja(db, pokemon, moves_before or [])
                except Exception as e:
                    # Ninjask is saved already, so finish its evolution.
                    self.logger.log("error", f"Could not add Shedinja: {e}")
                    self.logger.log_and_showinfo(
                        "warning",
                        "A Shedinja should have appeared too, but it could not be saved.",
                    )

            # Evolving cures its status (saved as "fighting" above): the
            # lasting status a benched Pokémon would bring back in, and the
            # live one of the active Pokémon, which its reload keeps.
            from .pokemon_obj import cure_status

            cure_status(individual_id, main_pokemon)

            # add shiny charm if evolution completed pokedex.
            maybe_grant_shiny_charm(db)

            if (
                auto_move_replacement_enabled(services.settings)
                and moves_before is not None
                and not replaced_moves
            ):
                show_learned_moves(
                    learned_moves_message(pokemon["nickname"], moves_before, attacks)
                )
            for selected_attack, new_attack in replaced_moves:
                self.logger.log_and_showinfo(
                    "info",
                    self.translator.translate(
                        "replaced_attack",
                        selected_attack=format_move_name(selected_attack),
                        new_attack=format_move_name(new_attack),
                    ),
                )

            # The item charge has committed; refresh any open item windows.
            if item_name:
                from ..singletons import get_item_window, get_items_window

                item_w = get_item_window()
                if item_w is not None and is_alive(item_w):
                    item_w.renewWidgets()

                web_item_w = get_items_window()
                if web_item_w is not None and is_alive(web_item_w):
                    web_item_w.update_ui_data()

            # Award Badge 19 (Fossil) immediately after successful persistence
            # and item consumption, before any UI notifications that could fail
            # and skip the achievement.
            try:
                from ..resources import POKEMON_TIERS

                if int(evo_id) in POKEMON_TIERS.get("Fossil", []):
                    check_fossil = check_for_badge(self.achievements, 19)
                    if check_fossil is False:
                        # receive_badge sets the in-memory achievement only after
                        # save_badges succeeds, so a persistence failure will not
                        # leave achievements marked as awarded.
                        receive_badge(19, self.achievements)
            except Exception as e:
                self.logger.log("error", f"Error checking Badge 19 (Fossil): {e}")

            self.logger.log_and_showinfo(
                "info",
                self.translator.translate(
                    "mainpokemon_has_evolved",
                    prevo_name=_shown_name(prevo_id, prevo_name),
                    evo_name=_shown_name(evo_id, evo_name),
                ),
            )

        except Exception as e:
            show_warning_with_traceback(
                parent=mw, exception=e, message="Error occured in evolving pokemon"
            )
            self.logger.log("error", f"{e}")
            return

        try:  # Update Main Pokemon Object and sync with file
            if main_pokemon is not None and main_pokemon.individual_id == individual_id:
                # Update the in-memory main_pokemon object with the evolved data                # Call update_main_pokemon to ensure file and object are in sync (this will also save to disk)
                main_pokemon, _ = update_main_pokemon(main_pokemon)

                # Update UI as before
                class Container(object):
                    pass

                reviewer = Container()
                reviewer.web = mw.reviewer.web
                self.reviewer_obj.update_life_bar(reviewer, 0, 0)
                if self.test_window.isVisible() is True:
                    self.test_window.display_first_encounter()
        except Exception as e:
            show_warning_with_traceback(
                parent=mw,
                exception=e,
                message="Error occured in updating main_pokemon obj",
            )
        self.display_evo_complete(prevo_id, evo_id, bool(pokemon.get("shiny", False)))
        check = check_for_badge(self.achievements, 16)
        if check is False:
            receive_badge(16, self.achievements)

        try:
            from ..singletons import show_in_pc

            show_in_pc(individual_id)
        except Exception as e:
            self.logger.log("warning", f"Could not show the evolution in the PC: {e}")

    def cancel_evolution(self, individual_id, prevo_name, item_name=None):
        """Cancel evolution and save changes to database."""
        db = services.db

        try:
            pokemon_to_update = db.get_pokemon(individual_id)
            if not pokemon_to_update:
                self.logger.log(
                    "error",
                    f"Could not find pokemon with individual_id {individual_id} to cancel evolution.",
                )
                return

            # A no to an item changes nothing. Its evolutions by level and friendship are
            # still offered, and the moves below belong to a level-up.
            if item_name:
                name = _shown_name(pokemon_to_update.get("id"), prevo_name)
                self.logger.log_and_showinfo(
                    "info", f"{name} didn't evolve. You still have the item."
                )
                self.close()
                return

            # Add logic to learn new moves
            attacks = saved_moves(pokemon_to_update)
            level = pokemon_to_update.get("level", 1)
            # Level-up moves only: the Pokemon stays as prevo_name, so the
            # evolution-only ("9L0") moves must not be granted here.
            new_attacks = get_levelup_move_for_pokemon(prevo_name.lower(), int(level))
            if attacks is None or auto_move_replacement_enabled(services.settings):
                # The level-up already chose from these. Choosing again could
                # only undo what the player changed in the PC since then. Moves
                # that can't be read stay as they are.
                new_attacks = ()

            for new_attack in new_attacks:
                if new_attack not in attacks:
                    if len(attacks) < MAX_MOVES:
                        attacks.append(new_attack)
                    else:
                        # Parent to the Anki main window, not this evolution
                        # popup. EvoWindow is a separate top-level window that
                        # gets torn down/hidden mid-flow; a child dialog of it
                        # can lose its focus/taskbar cue or misbehave on macOS.
                        # Let exec() establish modality before the timer raises
                        # and activates the visible dialog.
                        dialog = AttackDialog(attacks, new_attack, parent=mw)
                        QTimer.singleShot(
                            0,
                            lambda: (
                                dialog.raise_(),
                                dialog.activateWindow(),
                            ),
                        )
                        try:
                            _accepted = dialog.exec() == QDialog.DialogCode.Accepted
                        finally:
                            dialog.deleteLater()
                        if _accepted:
                            selected_attack = dialog.selected_attack
                            try:
                                index_to_replace = attacks.index(selected_attack)
                                attacks[index_to_replace] = new_attack
                                self.logger.log_and_showinfo(
                                    "info",
                                    self.translator.translate(
                                        "replaced_attack",
                                        selected_attack=format_move_name(
                                            selected_attack
                                        ),
                                        new_attack=format_move_name(new_attack),
                                    ),
                                )
                            except ValueError:
                                self.logger.log_and_showinfo(
                                    "info",
                                    self.translator.translate(
                                        "selected_attack_not_found",
                                        selected_attack=format_move_name(
                                            selected_attack
                                        ),
                                    ),
                                )
                        else:
                            self.logger.log_and_showinfo(
                                "info", self.translator.translate("no_attack_selected")
                            )

            if attacks is not None:
                change_moves(pokemon_to_update, attacks)
            pokemon_to_update["evolution_rejected"] = True

            # Save to database
            db.save_pokemon(pokemon_to_update)

            # If the main pokemon was the one, update its object in memory
            if self.main_pokemon and self.main_pokemon.individual_id == individual_id:
                self.main_pokemon, _ = update_main_pokemon(self.main_pokemon)

            try:
                from ..singletons import notify_stats_changed

                notify_stats_changed()
            except Exception as e:
                self.logger.log("warning", f"Could not refresh the open screen: {e}")

            self.logger.log_and_showinfo(
                "info",
                f"Evolution rejected for {_shown_name(pokemon_to_update.get('id'), prevo_name)}. You can still evolve it anytime from the Pokémon PC.",
            )
            self.close()

        except Exception as e:
            show_warning_with_traceback(
                parent=mw,
                exception=e,
                message="Error occurred while canceling evolution",
            )
            self.logger.log("error", f"Error in cancel_evolution: {e}")
