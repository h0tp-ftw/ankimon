import json
import hashlib
import weakref
from html import escape
import requests
from PyQt6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QHBoxLayout,
    QFrame,
    QCheckBox,
    QTextBrowser,
    QSizePolicy,
)
from PyQt6 import sip
from PyQt6.QtGui import QPixmap, QFont, QIcon, QImage, QMovie, QPainter
from PyQt6.QtCore import QSize, Qt
from aqt.utils import showWarning, showInfo
from aqt import mw, utils
from ..resources import pokeapi_db_path, moves_file_path, pokedex_path, icon_path
from ..functions.sprite_functions import get_sprite_path
from datetime import datetime
import uuid
from ..functions.pokedex_functions import (
    get_base_experience,
    get_growth_rate,
    maybe_grant_shiny_charm,
)
from ..utils import get_tier_by_id
from .error_handler import show_warning_with_traceback


def _should_use_gif() -> bool:
    try:
        from ..services import services

        if services.settings:
            return services.settings.get("gui.gif_in_collection", True)
    except Exception:
        pass
    return True


def _local_species_name(internal_name, pokedex_id):
    """Localized species name for the current language, English fallback."""
    from ..functions.pokedex_functions import get_pretty_name_for_name

    fallback = get_pretty_name_for_name(internal_name or "?")
    try:
        from ..services import services
        from ..functions.pokedex_functions import get_pokemon_diff_lang_name

        lang = int(services.settings.get("misc.language", 9))
        if lang != 9 and pokedex_id:
            loc = get_pokemon_diff_lang_name(int(pokedex_id), lang)
            if loc and loc != "No Translation in this language":
                return loc
    except Exception:
        pass
    return fallback


from ..services import services
from ..events import events
from ..background_ops import call_when_anki_idle, run_in_background
import os
from ..functions.collection_repair import add_missing_fields
from ..functions.gift_codes import why_not_traded
from ..functions.gift_lock import (
    UNLOCK_LEVEL,
    is_unlock_level,
    saved_trainer_level,
    unlock_level,
)
from ..functions.gui_functions import set_window_icon
from .animation import Animation
from ..functions.mobile_sync import MobileSyncBusy, mobile_sync_guard


class MonthlyChallengeDialog(QDialog):
    """Dialog that ignores Escape key to prevent accidental rejection."""

    def __init__(self, parent=None):
        super().__init__(parent)
        set_window_icon(self)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            event.accept()  # Ignore Escape
        else:
            super().keyPressEvent(event)


def _challenge_palette():
    """Return the theme-specific colour palette for challenge dialogs."""
    from aqt.theme import theme_manager

    is_dark = theme_manager.night_mode
    if is_dark:
        return {
            "bg": "#0d1117",
            "bg_darker": "#161b22",
            "bg_card_hover": "#252d3f",
            "border": "#2d3748",
            "text": "#f0f6fc",
            "accent_blue": "#58a6ff",
            "accent_green": "#3fb950",
            "blue_solid": "#2474a8",
            "btn_bg": "rgba(88, 166, 255, 0.08)",
            "btn_hover": "rgba(88, 166, 255, 0.18)",
            "btn_primary_bg": "#3fb950",
            "btn_primary_hover": "#2ea043",
            "update_btn_text": "#0d1117",
        }
    else:
        return {
            "bg": "#ffffff",
            "bg_darker": "#f0f2f5",
            "bg_card_hover": "#e9ecef",
            "border": "#d0d7de",
            "text": "#24292f",
            "accent_blue": "#0969da",
            "accent_green": "#2da44e",
            "blue_solid": "#1a6fb0",
            "btn_bg": "rgba(9, 105, 218, 0.08)",
            "btn_hover": "rgba(9, 105, 218, 0.18)",
            "btn_primary_bg": "#2da44e",
            "btn_primary_hover": "#2ea043",
            "update_btn_text": "#e6ffea",
        }


_MAX_CACHED_MOVIE_FRAMES = 256


def _stop_movie(movie, label=None):
    """Stop a QMovie, disconnect its signals, detach from its label, and schedule deletion."""
    if movie is None or sip.isdeleted(movie):
        return
    if label is not None and not sip.isdeleted(label):
        try:
            if label.movie() is movie:
                label.setMovie(None)
        except RuntimeError:
            pass
    try:
        movie.stop()
    except RuntimeError:
        pass
    try:
        movie.frameChanged.disconnect()
    except (TypeError, RuntimeError):
        pass
    try:
        movie.deleteLater()
    except RuntimeError:
        pass


def _cleanup_dialog_movies(dialog):
    """Stop and release all QMovie children owned by a finished dialog."""
    if dialog is None or sip.isdeleted(dialog):
        return
    movies = dialog.findChildren(QMovie)
    if not movies:
        return
    for label in dialog.findChildren(QLabel):
        if sip.isdeleted(label):
            continue
        try:
            if label.movie() is not None:
                label.setMovie(None)
        except RuntimeError:
            pass
    for movie in movies:
        _stop_movie(movie)


def _bind_dialog_movie_cleanup(dialog):
    """Ensure animated sprites created inside a dialog stop when it finishes."""
    dialog_ref = weakref.ref(dialog)
    dialog.finished.connect(
        lambda _result, ref=dialog_ref: _cleanup_dialog_movies(ref())
    )


def _to_grayscale_pixmap(frame, sprite_size):
    """Convert a QImage frame to grayscale with alpha preserved, then scale."""
    src = (
        frame
        if frame.format() in (QImage.Format.Format_ARGB32, QImage.Format.Format_RGB32)
        else frame.convertToFormat(QImage.Format.Format_ARGB32)
    )
    gray = src.convertToFormat(QImage.Format.Format_Grayscale8).convertToFormat(
        QImage.Format.Format_ARGB32_Premultiplied
    )
    if src.hasAlphaChannel():
        painter = QPainter(gray)
        painter.setCompositionMode(
            QPainter.CompositionMode.CompositionMode_DestinationIn
        )
        painter.drawImage(0, 0, src)
        painter.end()
    return QPixmap.fromImage(gray).scaled(
        sprite_size,
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )


def _render_cached_movie_frame(
    movie, label, cache, sprite_size, frame_number=None, grayscale=False
):
    """Render a QMovie frame into a QLabel using a per-frame scaled QPixmap cache."""
    if movie is None or sip.isdeleted(movie) or label is None or sip.isdeleted(label):
        return
    idx = movie.currentFrameNumber() if frame_number is None else frame_number
    if idx >= 0:
        cached = cache.get(idx)
        if cached is not None:
            label.setPixmap(cached)
            return
    frame = movie.currentImage()
    if frame.isNull():
        return
    pixmap = (
        _to_grayscale_pixmap(frame, sprite_size)
        if grayscale
        else QPixmap.fromImage(frame).scaled(
            sprite_size,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
    )
    if idx >= 0 and len(cache) < _MAX_CACHED_MOVIE_FRAMES:
        cache[idx] = pixmap
    label.setPixmap(pixmap)


def _build_sprite_box(container_size, sprite_size, challenge_pokemon, show_sprites):
    """Build a sprite box QFrame with the given dimensions and Pokémon data."""
    from PyQt6.QtWidgets import QSizePolicy
    from PyQt6.QtGui import QImageReader

    sprite_box = QFrame()
    sprite_box.setObjectName("spriteBox")
    sprite_box.setFixedSize(container_size, container_size)
    sprite_box_layout = QVBoxLayout(sprite_box)
    sprite_box_layout.setContentsMargins(0, 0, 0, 0)
    sprite_box_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

    sprite_label = QLabel()
    sprite_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    sprite_label.setFixedSize(sprite_size, sprite_size)
    sprite_label.setScaledContents(False)
    sprite_label.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    if show_sprites and challenge_pokemon is not None:
        pokemon_id = challenge_pokemon.get("id", 25)
        pokemon_name = challenge_pokemon.get("name", "Pikachu")
        shiny = challenge_pokemon.get("shiny", False)
        gender = challenge_pokemon.get("gender", "N")

        try:
            from ..functions.sprite_functions import get_sprite_path

            sprite_path = get_sprite_path(
                side="front",
                sprite_type="gif" if _should_use_gif() else "png",
                id=pokemon_id,
                shiny=shiny,
                gender=gender,
                pokemon_name=pokemon_name,
                individual=challenge_pokemon,
                wait=True,
            )

            if os.path.exists(sprite_path):
                movie = Animation(sprite_path, sprite_label)
                # Read dimensions without decoding into QMovie: caching its
                # first frame before setting the scale leaves that frame full-size.
                frame_size = QImageReader(sprite_path).size()
                if frame_size.isValid():
                    movie.setScaledSize(
                        frame_size.scaled(
                            sprite_label.size(), Qt.AspectRatioMode.KeepAspectRatio
                        )
                    )
                sprite_label.setMovie(movie)
                movie.start()
        except Exception:
            pass

    sprite_box_layout.addWidget(sprite_label)
    return sprite_box


# --- Module-level functions for Monthly Challenges ---


def create_monthly_challenge_pokemon(pokemon_data, make_shiny=False):
    """Creates a Pokémon dictionary from monthly challenge data."""
    base_stats = pokemon_data.get("stats")
    if not isinstance(base_stats, dict):
        base_stats = {}
    ev = pokemon_data.get("ev")
    if not isinstance(ev, dict):
        ev = {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0}
    iv = pokemon_data.get("iv")
    if not isinstance(iv, dict):
        iv = {"hp": 15, "atk": 15, "def": 15, "spa": 15, "spd": 15, "spe": 15}
    level = max(1, int(pokemon_data.get("level", 1)))
    # The same formula the database clamps saved HP against, so a fresh
    # award's "full" HP can never disagree with its stored max.
    from .database_manager import AnkimonDB

    hp = (
        AnkimonDB._pokemon_max_hp(
            {
                "id": pokemon_data.get("id"),
                "name": pokemon_data.get("name"),
                "level": level,
                "base_stats": {"hp": base_stats.get("hp", 1)},
                "ev": ev,
                "iv": iv,
            }
        )
        or 1
    )
    return {
        "name": pokemon_data["name"],
        "nickname": pokemon_data.get("nickname", ""),
        "id": pokemon_data["id"],
        "level": level,
        "ability": pokemon_data.get("ability", "No Ability"),
        "type": pokemon_data.get("type", ["Normal"]),
        "stats": base_stats,
        "base_stats": base_stats,
        "ev": ev,
        "iv": iv,
        "attacks": pokemon_data.get("attacks", ["Tackle"]),
        "growth_rate": pokemon_data.get("growth_rate", "medium"),
        "base_experience": pokemon_data.get("base_experience", 64),
        "gender": pokemon_data.get("gender", "N"),
        "shiny": pokemon_data.get("shiny", False) or make_shiny,
        "xp": pokemon_data.get("xp", 0),
        "current_hp": hp,
        "friendship": pokemon_data.get("friendship", 0),
        "pokemon_defeated": pokemon_data.get("pokemon_defeated", 0),
        "everstone": pokemon_data.get("everstone", False),
        "mega": pokemon_data.get("mega", False),
        "special_form": pokemon_data.get("special_form", None),
        "tier": pokemon_data.get("tier", "Normal"),
        "captured_date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "individual_id": pokemon_data["individual_id"],
        "is_favorite": pokemon_data.get("is_favorite", False),
        "held_item": pokemon_data.get("held_item", None),
    }


def _refresh_collection(refresh_callback=None, parent_window=None):
    """Refresh presentation independently of the already committed award."""
    try:
        if refresh_callback:
            refresh_callback()
    except Exception as e:
        show_warning_with_traceback(
            parent=parent_window,
            exception=e,
            message="Error refreshing Pokemon collection",
        )
    _refresh_shell()


def _refresh_shell():
    """Bring an open Ankimon screen, such as the Pokémon PC, up to date."""
    try:
        from ..singletons import notify_stats_changed

        notify_stats_changed()
    except Exception:
        pass


def add_pokemon_to_collection(
    new_pokemon,
    refresh_callback=None,
    parent_window=None,
    *,
    refresh=True,
    accept_monthly_challenge=False,
    db_manager=None,
):
    """Return whether persistence succeeded; presentation cannot undo a save.

    Monthly awards save the Pokemon and accepted decision in one transaction.
    The failure dialog can run an event loop, so callers must recheck their
    session before doing any further database work.
    """
    try:
        db = db_manager if db_manager is not None else services.db
        if not db.save_pokemon(
            new_pokemon, accept_monthly_challenge=accept_monthly_challenge
        ):
            return False
    except Exception as e:
        show_warning_with_traceback(
            parent=parent_window,
            exception=e,
            message="Error adding Pokemon to collection",
        )
        return False

    # add shiny charm if trade completed pokedex.
    maybe_grant_shiny_charm(db)

    if refresh:
        _refresh_collection(refresh_callback, parent_window)
    return True


def show_monthly_challenge_dialog(challenge_pokemon, description, parent_window=None):
    """
    Display the main monthly challenge dialog asking the user to accept or reject the Pokémon.

    This function creates and shows a modal dialog that presents the monthly challenge
    Pokémon to the user with options to accept or reject it. The dialog includes:
    - A title showing the Pokémon's name with a "(Shiny!!)" indicator if applicable
    - An informational subtitle
    - A sprite of the Pokémon on the left (if sprites are enabled and available)
    - A description of the challenge on the right
    - A Discord link for more information
    - "Accept Pokémon" and "Reject" buttons

    This is the primary user interface for the monthly challenge feature and is
    called when a new monthly challenge Pokémon is available to claim.

    Side Effects:
        - Displays a modal QDialog with:
            - A fixed-size sprite container (160x160) with a blue background
            - A sprite scaled to 120x120 with aspect ratio preserved
            - A description box with the challenge text
            - A Discord link with custom styling
            - "Accept Pokémon" (green) and "Reject" (transparent) buttons
        - The dialog uses the application's theme manager for dark/light mode support
        - Sprites are conditionally displayed based on user settings
        - The dialog is modal and blocks interaction with parent windows
        - No application state or database is modified by this function

    Notes:
        - The dialog window is set to be application modal, preventing interaction
          with other windows until the user makes a choice
        - The window close button is disabled to force the user to accept or reject
        - Sprites are loaded as QMovie objects to support animated GIFs
        - The sprite path is resolved using get_sprite_path() with the appropriate
          parameters for side, sprite_type, ID, shiny status, and gender
        - If a sprite fails to load, the sprite area remains blank (no fallback)
        - The description text is HTML-escaped to prevent XSS issues
        - The Discord link uses the accent color from the theme and opens externally
        - The "Accept Pokémon" button is set as the default button (Enter key)
    """

    from PyQt6.QtWidgets import QSizePolicy
    from PyQt6.QtGui import QMovie, QPixmap
    from PyQt6.QtCore import QSize

    parent = parent_window if parent_window is not None else mw
    window = MonthlyChallengeDialog(parent)
    window.setWindowTitle("Monthly Challenge Begins!")
    _bind_dialog_movie_cleanup(window)
    window.setWindowModality(Qt.WindowModality.ApplicationModal)
    window.setWindowFlag(Qt.WindowType.WindowCloseButtonHint, False)
    window.setMinimumWidth(620)
    window.setMinimumHeight(380)

    # Check if sprites should be shown
    show_sprites = True
    try:
        from ..services import services

        settings_obj = services.settings
        if settings_obj is not None:
            show_sprites = settings_obj.get("gui.show_sprites_across_ankimon", True)
    except Exception:
        pass

    palette = _challenge_palette()
    bg = palette["bg"]
    bg_card_hover = palette["bg_card_hover"]
    border = palette["border"]
    text = palette["text"]
    accent_blue = palette["accent_blue"]
    blue_solid = palette["blue_solid"]
    accent_green = palette["accent_green"]
    btn_bg = palette["btn_bg"]
    btn_hover = palette["btn_hover"]
    update_btn_text = palette["update_btn_text"]

    window.setStyleSheet(f"""
        QDialog {{
            background-color: {bg};
            color: {text};
            font-family: 'Outfit', -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
        }}
        QLabel {{
            color: {text};
            background: transparent;
        }}
        QLabel#descLabel {{
            color: #ffffff;
            font-size: 0.95rem;
            font-weight: 700;
            line-height: 1.6;
            background: transparent;
            padding: 0;
        }}
        QFrame#spriteBox {{
            background-color: {blue_solid};
            border-radius: 16px;
        }}
        QFrame#descBox {{
            background-color: {blue_solid};
            border-radius: 12px;
        }}
        QPushButton {{
            padding: 8px 20px;
            border: 1px solid {border};
            border-radius: 8px;
            background: {btn_bg};
            color: {text};
            font-size: 0.85rem;
            font-weight: 600;
            font-family: 'Outfit', -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
            min-width: 100px;
        }}
        QPushButton:hover {{
            background: {btn_hover};
            border-color: {accent_blue};
        }}
        QPushButton#acceptBtn {{
            background: {accent_green};
            border: none;
            color: {update_btn_text};
            font-weight: 700;
        }}
        QPushButton#acceptBtn:hover {{
            background: #2ea043;
        }}
        QPushButton#rejectBtn {{
            background: transparent;
            border: 1px solid {border};
            color: {text};
        }}
        QPushButton#rejectBtn:hover {{
            background: {bg_card_hover};
            border-color: {text};
        }}
    """)

    layout = QVBoxLayout(window)
    layout.setContentsMargins(24, 22, 24, 20)
    layout.setSpacing(16)

    shiny_text = " (Shiny !!)" if challenge_pokemon.get("shiny", False) else ""
    title_label = QLabel(
        f"<span style='font-size: 1.2rem; font-weight: 800; letter-spacing: -0.3px; color: {text};'>"
        f"!! Monthly Challenge Pokémon is here!: "
        f"<b>{escape(challenge_pokemon['name'])}{shiny_text}</b></span>"
    )
    title_label.setWordWrap(True)
    layout.addWidget(title_label)

    info_label = QLabel("This special Pokémon is yours to keep and train!")
    info_label.setStyleSheet(f"color: {text}; font-size: 0.88rem;")
    info_label.setWordWrap(True)
    layout.addWidget(info_label)

    content_layout = QHBoxLayout()
    content_layout.setSpacing(16)
    content_layout.setContentsMargins(0, 8, 0, 8)

    sprite_box = _build_sprite_box(160, 120, challenge_pokemon, show_sprites)
    content_layout.addWidget(sprite_box, alignment=Qt.AlignmentFlag.AlignTop)

    desc_box = QFrame()
    desc_box.setObjectName("descBox")
    desc_box.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
    desc_box_layout = QVBoxLayout(desc_box)
    desc_box_layout.setContentsMargins(20, 14, 20, 14)
    desc_box_layout.setSpacing(0)
    desc_box_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

    if description:
        desc_label = QLabel()
        desc_label.setObjectName("descLabel")
        desc_label.setWordWrap(True)
        desc_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        desc_label.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum
        )
        desc_text = escape(description).replace(chr(10), "<br>")
        desc_label.setText(
            f"<div style='margin: 0; padding: 0;'><b>{desc_text}</b></div>"
        )
        desc_box_layout.addWidget(desc_label)
    else:
        placeholder = QLabel("A special Pokémon awaits you!")
        placeholder.setObjectName("descLabel")
        placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        placeholder.setStyleSheet(
            "color: #ffffff; font-size: 0.95rem; font-weight: 700; padding: 0; margin: 0;"
        )
        desc_box_layout.addWidget(placeholder)

    content_layout.addWidget(desc_box)
    layout.addLayout(content_layout)

    discord_label = QLabel(
        f"For more information, please check the "
        f'<a href="https://discord.gg/hcq53X5mcu" style="color: {accent_blue}; text-decoration: none;">Ankimon Discord</a>!'
    )
    discord_label.setWordWrap(True)
    discord_label.setStyleSheet(f"color: {text}; font-size: 0.85rem;")
    discord_label.setOpenExternalLinks(True)
    layout.addWidget(discord_label)

    button_layout = QHBoxLayout()
    button_layout.addStretch()

    reject_button = QPushButton("Reject")
    reject_button.setObjectName("rejectBtn")
    reject_button.setMinimumWidth(100)
    button_layout.addWidget(reject_button)

    accept_button = QPushButton("Accept Pokémon")
    accept_button.setObjectName("acceptBtn")
    accept_button.setMinimumWidth(120)
    accept_button.setDefault(True)
    button_layout.addWidget(accept_button)

    layout.addLayout(button_layout)

    accept_button.clicked.connect(window.accept)
    reject_button.clicked.connect(window.reject)

    return window.exec() == QDialog.DialogCode.Accepted


def show_monthly_acceptance_dialog(parent_window=None, challenge_pokemon=None):
    """
    Display a confirmation dialog when a user successfully claims a monthly challenge Pokémon.

    This function creates and shows a modal dialog that congratulates the user
    on receiving their monthly challenge Pokémon. The dialog includes:
    - A sprite of the claimed Pokémon (if available)
    - The Pokémon's name and level displayed in bold
    - A tip about checking progress in the Ankimon menu
    - A "Let's go!" button to close the dialog

    This is intended to be called after the Pokémon has been successfully
    added to the user's collection and the database has been updated.

    Side Effects:
        - Displays a modal QDialog with:
            - A blue rounded rectangle containing the Pokémon sprite
            - A congratulatory message with the Pokémon name and level in bold
            - A tip message with "Ankimon > Profile > Monthly Challenge" in bold
            - A "Let's go!" button
        - The dialog uses the application's theme manager for dark/light mode support
        - Sprites are conditionally displayed based on user settings
        - The dialog is modal and blocks interaction with parent windows
        - No application state or database is modified by this function

    Notes:
        - The dialog is purely informational and provides no user input options
          other than closing the dialog
        - The message uses HTML formatting for bold text (<b> tags)
        - Line breaks are handled with <br> tags to ensure proper rendering
        - If the sprite file is missing or show_sprites is False, the sprite
          container remains empty (no fallback sprite is shown)
        - This function should be called after successful Pokémon addition,
          not as part of the addition process itself
    """

    from PyQt6.QtWidgets import QSizePolicy
    from PyQt6.QtGui import QMovie
    from PyQt6.QtCore import QSize
    import os

    parent = parent_window if parent_window is not None else mw
    window = QDialog(parent)
    window.setWindowTitle("Monthly Challenge Accepted!")
    _bind_dialog_movie_cleanup(window)
    window.setWindowIcon(QIcon(str(icon_path)))
    window.setWindowModality(Qt.WindowModality.ApplicationModal)
    window.setMinimumWidth(520)
    window.setMinimumHeight(200)

    # Check if sprites should be shown
    show_sprites = True
    try:
        from ..services import services

        settings_obj = services.settings
        if settings_obj is not None:
            show_sprites = settings_obj.get("gui.show_sprites_across_ankimon", True)
    except Exception:
        pass

    palette = _challenge_palette()
    bg = palette["bg"]
    bg_darker = palette["bg_darker"]
    bg_card_hover = palette["bg_card_hover"]
    border = palette["border"]
    text = palette["text"]
    accent_blue = palette["accent_blue"]
    accent_green = palette["accent_green"]
    blue_solid = palette["blue_solid"]
    btn_bg = palette["btn_bg"]
    btn_hover = palette["btn_hover"]
    btn_primary_bg = palette["btn_primary_bg"]
    btn_primary_hover = palette["btn_primary_hover"]

    window.setStyleSheet(f"""
        QDialog {{
            background-color: {bg};
            color: {text};
            font-family: 'Outfit', -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
        }}
        QLabel {{
            color: {text};
            background: transparent;
            font-size: 0.95rem;
            line-height: 1.5;
        }}
        QFrame#spriteBox {{
            background-color: {blue_solid};
            border-radius: 12px;
        }}
        QPushButton {{
            padding: 8px 24px;
            border: 1px solid {border};
            border-radius: 8px;
            background: {btn_primary_bg};
            color: {bg};
            font-size: 0.85rem;
            font-weight: 700;
            font-family: 'Outfit', -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
            min-width: 100px;
            border: none;
        }}
        QPushButton:hover {{
            background: {btn_primary_hover};
        }}
    """)

    layout = QVBoxLayout(window)
    layout.setContentsMargins(24, 22, 24, 20)
    layout.setSpacing(16)

    message_layout = QHBoxLayout()
    message_layout.setSpacing(12)

    sprite_box = _build_sprite_box(80, 64, challenge_pokemon, show_sprites)
    message_layout.addWidget(sprite_box)

    pokemon_name = (
        challenge_pokemon.get("name", "Pokémon") if challenge_pokemon else "Pokémon"
    )
    pokemon_level = challenge_pokemon.get("level", 1) if challenge_pokemon else 1

    message_text = (
        f"Congrats, you've successfully received <b>{escape(str(pokemon_name))}</b> <b>Lvl. {escape(str(pokemon_level))}</b>!<br><br>"
        f"Tip: Check your progress at <b>Ankimon → Profile → Monthly Challenge</b> to see your dedication in action!"
    )

    message = QLabel(message_text)
    message.setWordWrap(True)
    message.setStyleSheet(
        f"color: {text}; font-size: 0.95rem; line-height: 1.6; padding: 4px 0;"
    )
    message_layout.addWidget(message)
    layout.addLayout(message_layout)

    button_layout = QHBoxLayout()
    button_layout.addStretch()

    letsgo_button = QPushButton("Let's go!")
    letsgo_button.setMinimumWidth(120)
    letsgo_button.clicked.connect(window.accept)
    button_layout.addWidget(letsgo_button)

    layout.addLayout(button_layout)

    window.exec()


def show_monthly_rejection_dialog(parent_window=None, challenge_pokemon=None):
    """
    Display a confirmation dialog when a user rejects a monthly challenge Pokémon.

    This function creates and shows a modal dialog that informs the user their
    rejection was recorded and explains how they can reclaim the Pokémon later.
    The dialog includes a sprite of the rejected Pokémon (if available) and
    provides instructions for accessing the monthly challenge feature through
    the Ankimon menu.

    Notes:
        - The dialog's message informs users they can reclaim the Pokémon later
          via Ankimon → Profile → Monthly Challenge
        - The close button is labeled "Alright!" and simply closes the dialog
        - The function does not modify any application state or database
        - This is designed to be called after the rejection decision has been recorded
          in the database, not as the rejection decision itself
    """

    from PyQt6.QtWidgets import QSizePolicy
    from PyQt6.QtGui import QMovie
    from PyQt6.QtCore import QSize
    import os

    parent = parent_window if parent_window is not None else mw
    window = QDialog(parent)
    window.setWindowTitle("Monthly Challenge Rejected!")
    _bind_dialog_movie_cleanup(window)
    window.setWindowIcon(QIcon(str(icon_path)))
    window.setWindowModality(Qt.WindowModality.ApplicationModal)
    window.setMinimumWidth(520)
    window.setMinimumHeight(160)

    # Check if sprites should be shown
    show_sprites = True
    try:
        from ..services import services

        settings_obj = services.settings
        if settings_obj is not None:
            show_sprites = settings_obj.get("gui.show_sprites_across_ankimon", True)
    except Exception:
        pass

    palette = _challenge_palette()
    bg = palette["bg"]
    bg_darker = palette["bg_darker"]
    bg_card_hover = palette["bg_card_hover"]
    border = palette["border"]
    text = palette["text"]
    accent_blue = palette["accent_blue"]
    accent_green = palette["accent_green"]
    blue_solid = palette["blue_solid"]
    btn_bg = palette["btn_bg"]
    btn_hover = palette["btn_hover"]
    btn_primary_bg = palette["btn_primary_bg"]
    btn_primary_hover = palette["btn_primary_hover"]

    window.setStyleSheet(f"""
        QDialog {{
            background-color: {bg};
            color: {text};
            font-family: 'Outfit', -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
        }}
        QLabel {{
            color: {text};
            background: transparent;
            font-size: 0.95rem;
            line-height: 1.5;
        }}
        QFrame#spriteBox {{
            background-color: {blue_solid};
            border-radius: 12px;
        }}
        QPushButton {{
            padding: 8px 24px;
            border: 1px solid {border};
            border-radius: 8px;
            background: {btn_primary_bg};
            color: {bg};
            font-size: 0.85rem;
            font-weight: 700;
            font-family: 'Outfit', -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
            min-width: 100px;
            border: none;
        }}
        QPushButton:hover {{
            background: {btn_primary_hover};
        }}
    """)

    layout = QVBoxLayout(window)
    layout.setContentsMargins(24, 22, 24, 20)
    layout.setSpacing(16)

    message_layout = QHBoxLayout()
    message_layout.setSpacing(12)

    sprite_box = _build_sprite_box(80, 64, challenge_pokemon, show_sprites)
    message_layout.addWidget(sprite_box)

    message = QLabel(
        "No problem! If you ever change your mind or decide to take the Tauros by "
        "the horns, head to <b>Ankimon → Profile → Monthly Challenge</b> to reclaim this month's Pokémon. Happy Ankimoning!"
    )
    message.setWordWrap(True)
    message.setStyleSheet(
        f"color: {text}; font-size: 0.95rem; line-height: 1.6; padding: 4px 0;"
    )
    message_layout.addWidget(message)
    layout.addLayout(message_layout)

    # Button
    button_layout = QHBoxLayout()
    button_layout.addStretch()

    alright_button = QPushButton("Alright!")
    alright_button.setMinimumWidth(120)
    alright_button.clicked.connect(window.accept)
    button_layout.addWidget(alright_button)

    layout.addLayout(button_layout)

    window.exec()


# --- Manual Monthly Challenge window (Profile menu) ------------------------
# Distinct from show_monthly_challenge_dialog (the pop-up window): the
# manual window is the explicit "check my monthly challenge" surface opened by
# Ankimon > Profile > Monthly Challenge.


def _monthly_challenge_tip_html(species_name, individual_id):
    """Return one of two tips at 50/50. The Discord variant is a clickable link."""
    import random

    if random.random() < 0.5:
        short_id = str(individual_id)[:5]
        return (
            f"<b>Tip: Look for the {escape(str(species_name))} with the ID "
            f"{escape(short_id)}... It's the unique one that'll count "
            f"towards your Monthly Challenge progress!</b>"
        )
    return (
        f"<b>Tip: For more information, please check the "
        f'<a href="https://discord.gg/hcq53X5mcu" style="text-decoration: none;">'
        f"Ankimon Discord</a>!</b>"
    )


def _confirm_monthly_accept(species_name, parent_window=None):
    """Confirmation shown by the manual window when Accept is pressed."""
    parent = parent_window if parent_window is not None else mw
    window = QDialog(parent)
    window.setWindowTitle("Monthly Challenge")
    _bind_dialog_movie_cleanup(window)
    window.setWindowIcon(QIcon(str(icon_path)))
    window.setWindowModality(Qt.WindowModality.ApplicationModal)
    window.setMinimumWidth(480)

    palette = _challenge_palette()
    bg = palette["bg"]
    border = palette["border"]
    text = palette["text"]
    btn_primary_bg = palette["btn_primary_bg"]
    btn_primary_hover = palette["btn_primary_hover"]

    window.setStyleSheet(f"""
        QDialog {{
            background-color: {bg};
            color: {text};
            font-family: 'Outfit', -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
        }}
        QLabel {{ color: {text}; background: transparent; font-size: 0.95rem; }}
        QPushButton {{
            padding: 8px 24px;
            border: none;
            border-radius: 8px;
            background: {btn_primary_bg};
            color: {bg};
            font-size: 0.85rem;
            font-weight: 700;
            font-family: 'Outfit', -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
            min-width: 100px;
        }}
        QPushButton:hover {{ background: {btn_primary_hover}; }}
    """)

    layout = QVBoxLayout(window)
    layout.setContentsMargins(24, 22, 24, 20)
    layout.setSpacing(16)

    message = QLabel(
        f"Accept this month's challenge? <b>{escape(str(species_name))}</b> will be "
        f"added to your collection."
    )
    message.setWordWrap(True)
    layout.addWidget(message)

    button_layout = QHBoxLayout()
    button_layout.addStretch()
    letsgo_button = QPushButton("Let's go!")
    letsgo_button.setMinimumWidth(120)
    letsgo_button.clicked.connect(window.accept)
    button_layout.addWidget(letsgo_button)
    layout.addLayout(button_layout)

    return window.exec() == QDialog.DialogCode.Accepted


def _confirm_monthly_reject(species_name, parent_window=None):
    """Confirmation shown by the manual window when Reject is pressed.

    Returns True only if the user clicks 'Yes'. Closing the dialog or clicking
    'Absolutely not!' returns False.
    """
    parent = parent_window if parent_window is not None else mw
    window = QDialog(parent)
    window.setWindowTitle("Monthly Challenge")
    _bind_dialog_movie_cleanup(window)
    window.setWindowIcon(QIcon(str(icon_path)))
    window.setWindowModality(Qt.WindowModality.ApplicationModal)
    window.setMinimumWidth(520)

    palette = _challenge_palette()
    bg = palette["bg"]
    bg_card_hover = palette["bg_card_hover"]
    border = palette["border"]
    text = palette["text"]
    accent_blue = palette["accent_blue"]
    btn_bg = palette["btn_bg"]
    btn_hover = palette["btn_hover"]

    window.setStyleSheet(f"""
        QDialog {{
            background-color: {bg};
            color: {text};
            font-family: 'Outfit', -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
        }}
        QLabel {{ color: {text}; background: transparent; font-size: 0.95rem; }}
        QPushButton {{
            padding: 8px 20px;
            border: 1px solid {border};
            border-radius: 8px;
            background: {btn_bg};
            color: {text};
            font-size: 0.85rem;
            font-weight: 600;
            font-family: 'Outfit', -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
            min-width: 100px;
        }}
        QPushButton:hover {{ background: {btn_hover}; border-color: {accent_blue}; }}
    """)

    layout = QVBoxLayout(window)
    layout.setContentsMargins(24, 22, 24, 20)
    layout.setSpacing(16)

    message = QLabel(
        f"Reject this month's Monthly Challenge? "
        f"<b>{escape(str(species_name))}</b> will be removed from your collection, "
        f"and all progress will be lost."
    )
    message.setWordWrap(True)
    layout.addWidget(message)

    button_layout = QHBoxLayout()
    button_layout.addStretch()

    absolutely_not = QPushButton("Absolutely not!")
    absolutely_not.setMinimumWidth(140)
    absolutely_not.clicked.connect(window.reject)
    button_layout.addWidget(absolutely_not)

    yes_button = QPushButton("Yes")
    yes_button.setMinimumWidth(100)
    yes_button.clicked.connect(window.accept)
    button_layout.addWidget(yes_button)

    layout.addLayout(button_layout)

    return window.exec() == QDialog.DialogCode.Accepted


def _monthly_challenge_info_window(
    challenge_pokemon, description, owned_pokemon=None, parent_window=None
):
    """Manual Monthly Challenge window (Ankimon > Profile > Monthly Challenge).

    Returns "accept", "reject", or None (Close / cancelled). The auto-pop-up
    (show_monthly_challenge_dialog) is a separate surface and is untouched.

    Button semantics (manual path only):
        - Accept is enabled iff the challenge has not yet been accepted, and
          raises its own accept confirmation when pressed.
        - Reject is enabled iff the challenge Mon is already owned, and raises
          its own reject confirmation when pressed.
        - Close is always enabled and returns None (no decision recorded).
    The confirmation dialogs are raised here (single source of truth), so the
    call sites in check_and_award_monthly_pokemon do not re-run them.
    """
    parent = parent_window if parent_window is not None else mw
    window = QDialog(parent)
    window.setWindowTitle("Monthly Challenge")
    _bind_dialog_movie_cleanup(window)
    window.setWindowIcon(QIcon(str(icon_path)))
    window.setWindowModality(Qt.WindowModality.ApplicationModal)
    window.setMinimumWidth(620)
    window.setMinimumHeight(360)

    show_sprites = True
    try:
        settings_obj = services.settings
        if settings_obj is not None:
            show_sprites = settings_obj.get("gui.show_sprites_across_ankimon", True)
    except Exception:
        pass

    palette = _challenge_palette()
    bg = palette["bg"]
    bg_card_hover = palette["bg_card_hover"]
    border = palette["border"]
    text = palette["text"]
    accent_blue = palette["accent_blue"]
    blue_solid = palette["blue_solid"]
    btn_bg = palette["btn_bg"]
    btn_hover = palette["btn_hover"]

    window.setStyleSheet(f"""
        QDialog {{
            background-color: {bg};
            color: {text};
            font-family: 'Outfit', -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
        }}
        QLabel {{ color: {text}; background: transparent; }}
        QFrame#spriteBox {{ background-color: {blue_solid}; border-radius: 16px; }}
        QFrame#descBox {{ background-color: {blue_solid}; border-radius: 12px; }}
        QLabel#descLabel {{
            color: #ffffff; font-size: 0.95rem; font-weight: 700;
            line-height: 1.6; background: transparent; padding: 0;
        }}
        QPushButton {{
            padding: 8px 20px;
            border: 1px solid {border};
            border-radius: 8px;
            background: {btn_bg};
            color: {text};
            font-size: 0.85rem;
            font-weight: 600;
            font-family: 'Outfit', -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
            min-width: 100px;
        }}
        QPushButton:hover {{ background: {btn_hover}; border-color: {accent_blue}; }}
        QPushButton:disabled {{
            background: {btn_bg}; color: {border};
            border: 1px solid {border};
        }}
    """)

    layout = QVBoxLayout(window)
    layout.setContentsMargins(24, 22, 24, 20)
    layout.setSpacing(16)

    now = datetime.now()
    month_names = [
        "January",
        "February",
        "March",
        "April",
        "May",
        "June",
        "July",
        "August",
        "September",
        "October",
        "November",
        "December",
    ]
    current_month_str = f"{month_names[now.month - 1]} {now.year}"
    species_name = challenge_pokemon.get("name", "Pokémon")
    pokedex_id = challenge_pokemon.get("id")

    header = QLabel(
        f"<span style='font-size: 1.2rem; font-weight: 800; letter-spacing: -0.3px; color: {text};'>"
        f"It's {escape(current_month_str)}! This month's Pokémon is... "
        f"<b>{escape(str(species_name))}!!</b></span>"
    )
    header.setWordWrap(True)
    layout.addWidget(header)

    content_layout = QHBoxLayout()
    content_layout.setSpacing(16)
    content_layout.setContentsMargins(0, 8, 0, 8)

    sprite_pokemon = owned_pokemon if owned_pokemon is not None else challenge_pokemon
    sprite_box = _build_sprite_box(160, 120, sprite_pokemon, show_sprites)
    content_layout.addWidget(sprite_box, alignment=Qt.AlignmentFlag.AlignTop)

    body_box = QFrame()
    body_box.setObjectName("descBox")
    body_box.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
    body_layout = QVBoxLayout(body_box)
    body_layout.setContentsMargins(20, 14, 20, 14)
    body_layout.setSpacing(6)

    if owned_pokemon is not None:
        owned_name = owned_pokemon.get("name", species_name)
        owned_level = owned_pokemon.get("level", 1)
        owned_defeated = owned_pokemon.get("pokemon_defeated", 5)
        owned_id = owned_pokemon.get(
            "individual_id", challenge_pokemon.get("individual_id")
        )
        shiny_suffix = " (Shiny)!" if owned_pokemon.get("shiny", False) else "!"
        owned_text = (
            f"You already have this month's <b>{escape(str(owned_name))}</b>{shiny_suffix}<br><br>"
            f"ID: <b>{escape(str(owned_id))}</b><br>"
            f"Level: <b>{escape(str(owned_level))}</b><br>"
            f"Pokémon Defeated: <b>{escape(str(owned_defeated))}</b>"
        )
        owned_label = QLabel(f"<div style='margin:0;padding:0;'>{owned_text}</div>")
        owned_label.setObjectName("descLabel")
        owned_label.setWordWrap(True)
        owned_label.setAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )
        body_layout.addWidget(owned_label)
    else:
        if description:
            desc_label = QLabel()
            desc_label.setObjectName("descLabel")
            desc_label.setWordWrap(True)
            desc_label.setAlignment(
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
            )
            desc_text = escape(description).replace(chr(10), "<br>")
            desc_label.setText(
                f"<div style='margin:0;padding:0;'><b>{desc_text}</b></div>"
            )
            body_layout.addWidget(desc_label)
        else:
            placeholder = QLabel("A special Pokémon awaits you!")
            placeholder.setObjectName("descLabel")
            placeholder.setAlignment(
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
            )
            body_layout.addWidget(placeholder)

    tip_label = QLabel(
        _monthly_challenge_tip_html(
            species_name, challenge_pokemon.get("individual_id")
        )
    )
    tip_label.setWordWrap(True)
    tip_label.setOpenExternalLinks(True)
    tip_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    tip_label.setStyleSheet(
        f"font-size: 0.85rem; background: transparent; padding-top: 6px;"
    )
    body_layout.addWidget(tip_label)

    content_layout.addWidget(body_box)
    layout.addLayout(content_layout)

    button_layout = QHBoxLayout()
    button_layout.setSpacing(8)

    accept_button = QPushButton("Accept Pokémon")
    accept_button.setObjectName("acceptBtn")
    accept_button.setMinimumWidth(130)

    reject_button = QPushButton("Reject Pokémon")
    reject_button.setObjectName("rejectBtn")
    reject_button.setMinimumWidth(130)

    accept_button.setEnabled(owned_pokemon is None)
    reject_button.setEnabled(owned_pokemon is not None)

    button_layout.addWidget(accept_button)
    button_layout.addWidget(reject_button)
    button_layout.addStretch()

    close_button = QPushButton("Close")
    close_button.setMinimumWidth(100)
    button_layout.addWidget(close_button)

    layout.addLayout(button_layout)

    result = {"choice": None}

    def _on_accept():
        if not accept_button.isEnabled():
            return
        if _confirm_monthly_accept(species_name, parent_window=window):
            result["choice"] = "accept"
            window.accept()

    def _on_reject():
        if not reject_button.isEnabled():
            return
        if _confirm_monthly_reject(species_name, parent_window=window):
            result["choice"] = "reject"
            window.accept()

    accept_button.clicked.connect(_on_accept)
    reject_button.clicked.connect(_on_reject)
    close_button.clicked.connect(window.reject)

    window.exec()
    return result["choice"]


def check_and_award_monthly_pokemon(logger, defer=True, *, reclaim=False):
    """
    Check for and award the current month's challenge Pokémon to the user.

    ``reclaim=True`` is the explicit Profile menu action: it may offer a
    previously rejected reward, or show progress for an owned reward. It never
    clears a rejection before a replacement decision is successfully saved.
    One request per active session stays pending through all modal dialogs.


    This function handles the complete monthly challenge workflow including:
    1. Verifying the user has rated the addon (required for eligibility)
    2. Fetching the current month's challenge data from a remote JSON source
    3. Checking if the Pokémon has already been claimed or rejected
    4. Handling edge cases where database tracking values are out of sync
    5. Determining shiny eligibility based on previous challenge performance
    6. Restoring an accepted Pokémon that has gone missing, or presenting the
       challenge dialog when the user has not decided yet
    7. Recording the user's decision (accept/reject) in the database
    8. Adding the Pokémon to the user's collection if accepted

    Side Effects:
        - Reads/writes user_data in the database:
            - 'rate_this': Read to check eligibility
            - 'monthly_challenge_id': Read/write to track current challenge
            - 'monthly_challenge': Read/write (0=unclaimed, 1=accepted, 2=rejected)
        - Fetches data from a remote GitHub URL (monthly_challenges.json)
        - May add a new Pokémon to the user's collection via add_pokemon_to_collection()
        - May display modal dialogs (show_monthly_challenge_dialog,
          show_monthly_acceptance_dialog, show_monthly_rejection_dialog)
        - Logs all major events and errors via the provided logger

    Notes:
        - Threading: with defer=True only the HTTP request, JSON parsing and
          validation run on the background thread. Every database read and
          write, the dialogs and the award run in the GUI-thread callback.
          The database identity and the open Anki collection are captured
          before dispatch and checked when the result arrives and again after
          the decision dialog closes; if the database was switched or the
          profile closed in between, the result is dropped.
        - Accepted (1) with the Pokémon missing re-awards it without asking
          again. A failed re-award keeps the status at 1, so the next check
          retries the restore instead of prompting.
        - Shiny eligibility: If a previous challenge Pokémon exists and has
          defeated at least the threshold number of Pokémon, the current
          challenge Pokémon will be shiny
        - Edge case handling: If the Pokémon exists in the collection but the
          database tracking values are missing (last_challenge_id is None) or
          stale (monthly_challenge == 0), the function reconciles the state
          by setting monthly_challenge_id to the current ID and
          monthly_challenge to 1 (accepted)
        - The function returns early without errors if the monthly challenges
          JSON cannot be fetched (handles offline scenarios gracefully)
        - All exceptions are caught, logged, and swallowed to prevent
          interrupting the user's Anki session
    """

    generation = getattr(services, "_background_generation", 0)

    def _fetch_monthly_data(current_month_str):
        """Fetch and validate this month's challenge. Returns dict or None.

        Runs on the background thread, so it must not touch the database: the
        active save can be switched while the request is in flight.
        """
        try:
            monthly_data_url = "https://raw.githubusercontent.com/h0tp-ftw/ankimon/refs/heads/main/assets/challenges/monthly_challenges.json"

            try:
                response = requests.get(monthly_data_url, timeout=2)
                response.raise_for_status()
                monthly_challenges = response.json()
            except requests.exceptions.RequestException as e:
                logger.log(
                    "error",
                    f"Could not fetch monthly challenges; likely no internet connection. Details: {e}",
                )
                return None

            if not isinstance(monthly_challenges, list):
                logger.log("warning", "Monthly challenge data is not a list.")
                return None

            current_challenge = next(
                (
                    c
                    for c in monthly_challenges
                    if isinstance(c, dict) and c.get("month") == current_month_str
                ),
                None,
            )

            if not current_challenge:
                logger.log(
                    "info", f"No monthly challenge found for {current_month_str}."
                )
                return None

            challenge_pokemon_data = current_challenge.get("pokemon")
            if not isinstance(challenge_pokemon_data, dict):
                logger.log(
                    "warning",
                    f"Monthly challenge for {current_month_str} is missing 'pokemon' data.",
                )
                return None

            raw_pokemon_id = challenge_pokemon_data.get("id")
            if isinstance(raw_pokemon_id, bool):
                raw_pokemon_id = None
            try:
                pokemon_id = int(raw_pokemon_id)
            except (TypeError, ValueError):
                pokemon_id = 0
            if pokemon_id <= 0:
                logger.log(
                    "warning",
                    f"Monthly challenge for {current_month_str} has an invalid Pokémon id.",
                )
                return None

            pokemon_name = challenge_pokemon_data.get("name")
            if not isinstance(pokemon_name, str) or not pokemon_name.strip():
                logger.log(
                    "warning",
                    f"Monthly challenge for {current_month_str} has an invalid Pokémon name.",
                )
                return None

            challenge_pokemon_data = dict(challenge_pokemon_data)
            challenge_pokemon_data["id"] = pokemon_id

            challenge_individual_id = challenge_pokemon_data.get("individual_id")
            if not challenge_individual_id:
                logger.log(
                    "warning",
                    f"Monthly challenge for {current_month_str} is missing 'individual_id' in 'pokemon' data.",
                )
                return None

            return {
                "current_challenge": current_challenge,
                "challenge_pokemon_data": challenge_pokemon_data,
            }

        except Exception as e:
            logger.log(
                "error",
                f"An unexpected error occurred while fetching monthly data: {e}",
            )
            return None

    def _session_unchanged(db, db_token, col):
        """Return True while the database and Anki profile are the ones seen at dispatch."""
        try:
            return (
                services.db is db
                and mw.col is col
                and db.identity_token() == db_token
                and generation == getattr(services, "_background_generation", 0)
            )
        except Exception:
            return False

    def _process_on_main_thread(
        result_data, db, db_token, col, current_month_str, reclaim
    ):
        """Apply the fetched challenge to the database on the main thread."""
        if not _session_unchanged(db, db_token, col):
            logger.log(
                "info",
                "Discarded the monthly challenge result: the Ankimon database or Anki profile changed while it was being fetched.",
            )
            return

        if result_data is None:
            if reclaim:
                services.ui.notify(
                    "warning",
                    "No monthly challenge could be loaded. Please try again later.",
                )
            return

        current_challenge = result_data["current_challenge"]
        challenge_pokemon_data = result_data["challenge_pokemon_data"]
        challenge_individual_id = challenge_pokemon_data["individual_id"]

        last_challenge_id = db.get_user_data("monthly_challenge_id")
        monthly_status = db.get_user_data("monthly_challenge", 0)
        try:
            monthly_status = int(monthly_status)
        except (TypeError, ValueError):
            monthly_status = 0

        # Edge case: Pokémon exists in collection but database tracking values are missing or stale
        pokemon_in_collection = db.get_pokemon(challenge_individual_id) is not None

        if reclaim and pokemon_in_collection:
            owned = db.get_pokemon(challenge_individual_id)
            choice = _monthly_challenge_info_window(
                challenge_pokemon_data,
                current_challenge.get("description", ""),
                owned_pokemon=owned,
                parent_window=mw,
            )
            if not _session_unchanged(db, db_token, col):
                logger.log(
                    "warning",
                    "Discarded the manual monthly challenge decision: the Ankimon database or Anki profile changed while the window was open.",
                )
                return
            if choice is None:
                logger.log(
                    "info",
                    "User closed the manual monthly challenge window without deciding.",
                )
                return
            if choice == "reject":
                if not _session_unchanged(db, db_token, col):
                    return
                live_main = services.main_pokemon
                if live_main is not None and str(
                    getattr(live_main, "individual_id", None)
                ) == str(challenge_individual_id):
                    services.ui.notify(
                        "warning",
                        "Choose another main Pokémon before rejecting this Pokémon.",
                    )
                    return
                try:
                    rejected = db.reject_monthly_challenge(challenge_individual_id)
                except ValueError as exc:
                    services.ui.notify("warning", str(exc))
                    return
                if not rejected:
                    logger.log(
                        "info",
                        "Discarded a stale manual monthly challenge rejection: "
                        "the Pokémon was no longer in the collection.",
                    )
                    return
                settings_obj = services.settings
                if settings_obj is not None and str(
                    settings_obj.get("trainer.xp_share")
                ) == str(challenge_individual_id):
                    settings_obj.set("trainer.xp_share", None)
                events.emit(
                    "monthly_challenge",
                    decision="rejected",
                    individual_id=challenge_individual_id,
                )
                _refresh_shell()
                logger.log(
                    "info",
                    f"User rejected the owned monthly challenge Pokémon {challenge_pokemon_data.get('name')} and it was removed from the collection.",
                )
                return
            return

        # RECONCILE FIRST: If Pokémon exists in collection, sync tracking before any reset
        if pokemon_in_collection:
            needs_reconciliation = (
                last_challenge_id is None
                or str(last_challenge_id) != str(challenge_individual_id)
                or monthly_status == 0
            )
            if needs_reconciliation:
                db.set_monthly_challenge_state(challenge_individual_id, 1)
                logger.log(
                    "info",
                    f"Reconciled monthly challenge tracking: Pokémon {challenge_pokemon_data.get('name')} exists in collection, set monthly_challenge_id={challenge_individual_id}, monthly_challenge=1",
                )
                return

        if last_challenge_id is None or str(last_challenge_id) != str(
            challenge_individual_id
        ):
            db.set_monthly_challenge_state(challenge_individual_id, 0)
            monthly_status = 0

        if monthly_status == 2 and not reclaim:
            logger.log(
                "info", f"Monthly challenge for {current_month_str} was rejected."
            )
            return

        if monthly_status == 1 and pokemon_in_collection:
            logger.log(
                "info",
                f"User already has the Pokémon for {current_month_str} (ID: {challenge_individual_id}).",
            )
            return

        logger.log(
            "info",
            f"Awarding Pokémon for {current_month_str}: {challenge_pokemon_data.get('name')}",
        )
        make_shiny = False
        prev_id = current_challenge.get("previous_challenge_individual_id")
        threshold = current_challenge.get("defeat_threshold")

        if prev_id and threshold:
            logger.log(
                "info",
                f"Checking for shiny eligibility: prev_id={prev_id}, threshold={threshold}",
            )
            previous_challenge_pokemon = db.get_pokemon(prev_id)
            if previous_challenge_pokemon:
                try:
                    meets_threshold = int(
                        previous_challenge_pokemon.get("pokemon_defeated", 0)
                    ) >= int(threshold)
                except (ValueError, TypeError):
                    meets_threshold = False
                if meets_threshold:
                    logger.log(
                        "info",
                        f"Shiny criteria met for {challenge_pokemon_data.get('name')}.",
                    )
                    make_shiny = True

        new_pokemon = create_monthly_challenge_pokemon(
            challenge_pokemon_data, make_shiny=make_shiny
        )
        shiny_text = " (Shiny)" if new_pokemon["shiny"] else ""

        def award(show_congrats=True):
            # No refresh or informational dialog until both the Pokemon and
            # its accepted decision are committed. A failed save may show an
            # error dialog, but never triggers a "rollback" into another save.
            success = add_pokemon_to_collection(
                new_pokemon,
                parent_window=mw,
                refresh=False,
                accept_monthly_challenge=True,
                db_manager=db,
            )
            if not _session_unchanged(db, db_token, col):
                return
            if not success:
                logger.log(
                    "error",
                    f"Failed to award {new_pokemon['name']}; keeping the previous challenge decision for a retry.",
                )
                return
            events.emit(
                "monthly_challenge",
                decision="accepted",
                individual_id=challenge_individual_id,
                restored=monthly_status == 1,
            )
            logger.log(
                "info", f"Successfully awarded {new_pokemon['name']}{shiny_text}."
            )
            _refresh_collection(parent_window=mw)
            if show_congrats and _session_unchanged(db, db_token, col):
                show_monthly_acceptance_dialog(
                    parent_window=mw, challenge_pokemon=new_pokemon
                )

        if monthly_status == 1:
            award()
            return

        if reclaim:
            choice = _monthly_challenge_info_window(
                new_pokemon,
                current_challenge.get("description", ""),
                owned_pokemon=None,
                parent_window=mw,
            )
            if not _session_unchanged(db, db_token, col):
                logger.log(
                    "warning",
                    "Discarded the manual monthly challenge decision: the Ankimon database or Anki profile changed while the window was open.",
                )
                return
            if choice is None:
                logger.log(
                    "info",
                    "User closed the manual monthly challenge window without deciding.",
                )
                return
            if choice == "accept":
                if not _session_unchanged(db, db_token, col):
                    return
                if db.get_pokemon(challenge_individual_id) is not None:
                    logger.log(
                        "info",
                        "Discarded a stale manual monthly challenge decision: the collection changed while the dialog was open.",
                    )
                    return
                award(show_congrats=False)
            return

        # Other UI (or sync) may change the decision/collection while exec()
        # runs. Keep the exact offered state so a stale prompt cannot overwrite
        # another decision or replace an owned Pokemon's progress.
        offered_state = (
            db.get_user_data("monthly_challenge_id"),
            db.get_user_data("monthly_challenge", 0),
        )
        description = current_challenge.get("description", "")
        accepted = show_monthly_challenge_dialog(
            new_pokemon, description, parent_window=mw
        )
        if not _session_unchanged(db, db_token, col):
            logger.log(
                "warning",
                "Discarded the monthly challenge decision: the Ankimon database or Anki profile changed while the dialog was open.",
            )
            return
        if db.get_user_data("rate_this") not in (True, "true"):
            logger.log(
                "info",
                "Discarded the monthly challenge decision: rating eligibility changed while the dialog was open.",
            )
            return
        current_state = (
            db.get_user_data("monthly_challenge_id"),
            db.get_user_data("monthly_challenge", 0),
        )
        if (
            current_state != offered_state
            or db.get_pokemon(challenge_individual_id) is not None
        ):
            logger.log(
                "info",
                "Discarded a stale monthly challenge decision: the decision or collection changed while the dialog was open.",
            )
            return

        if accepted:
            award()
        else:
            db.set_monthly_challenge_state(challenge_individual_id, 2)
            events.emit(
                "monthly_challenge",
                decision="rejected",
                individual_id=challenge_individual_id,
            )
            show_monthly_rejection_dialog(
                parent_window=mw, challenge_pokemon=new_pokemon
            )
            logger.log("info", f"User rejected {new_pokemon['name']}{shiny_text}.")

    try:
        db = services.db
        if db.get_user_data("rate_this") not in (True, "true"):
            logger.log(
                "info", "Monthly Pokemon check skipped: user has not rated the addon."
            )
            if reclaim:
                services.ui.notify(
                    "info",
                    "Please rate the addon before claiming a monthly challenge Pokémon.",
                )
            return
        # Captured on the main thread before the worker starts, so the
        # callback can tell whether the database was switched or the profile
        # closed under it. Every Anki profile shares the Ankimon DB, so the
        # collection object is what marks a profile session.
        db_token = db.identity_token()
        col = mw.col
        if col is None:
            return
    except Exception as e:
        logger.log(
            "error",
            f"An unexpected error occurred while starting the monthly check: {e}",
        )
        return

    pending = getattr(services, "_monthly_challenge_request", None)
    if (
        pending is not None
        and pending["db"] is db
        and pending["token"] == db_token
        and pending["col"] is col
    ):
        # A menu click during the fetch upgrades the automatic check. Once
        # processing starts, nested requests share its existing dialog.
        if pending["fetching"] and reclaim:
            pending["reclaim"] = True
        return
    # Registry storage survives module reloads. Identity-based cleanup keeps
    # an old completion from releasing a newer session's pending request.
    request = {
        "db": db,
        "token": db_token,
        "col": col,
        "reclaim": reclaim,
        "fetching": True,
    }
    services._monthly_challenge_request = request

    def release():
        if getattr(services, "_monthly_challenge_request", None) is request:
            services._monthly_challenge_request = None

    def _complete(result_data):
        try:
            request["fetching"] = False
            _process_on_main_thread(
                result_data, db, db_token, col, current_month_str, request["reclaim"]
            )
        except Exception as e:
            logger.log("error", f"Error completing monthly check: {e}")
        finally:
            release()

    try:
        logger.log("info", "Checking for monthly challenge Pokemon award.")
        now = datetime.now()
        month_names = [
            "January",
            "February",
            "March",
            "April",
            "May",
            "June",
            "July",
            "August",
            "September",
            "October",
            "November",
            "December",
        ]
        current_month_str = f"{month_names[now.month - 1]} {now.year}"
        if defer:

            def on_done(future):
                try:
                    result_data = future.result()
                except Exception as e:
                    release()
                    logger.log("error", f"Error completing monthly check: {e}")
                    return
                if not _session_unchanged(db, db_token, col):
                    release()
                    return
                if request["reclaim"]:
                    _complete(result_data)
                else:
                    call_when_anki_idle(
                        lambda: _complete(result_data),
                        reason="monthly challenge notification",
                        on_cancel=release,
                    )

            run_in_background(
                lambda: _fetch_monthly_data(current_month_str),
                on_done,
                taskman=mw.taskman,
            )
        else:
            _complete(_fetch_monthly_data(current_month_str))
    except Exception as e:
        release()
        logger.log("error", f"Error starting monthly check: {e}")


def split_lock(code):
    """The normal code in that of a locked gift, and the trainer level it needs, or 0.

    A locked one has "-201,<level>," in place of "-200,". Older versions of Ankimon can't
    read that. They would not notice another number at the end, and lose the lock.
    """
    start, _, rest = str(code).strip().partition(",")
    level, _, rest = rest.partition(",")
    if start.strip() == "-201" and level.strip().isdecimal():
        if is_unlock_level(int(level)):
            return f"-200,{rest}", int(level)
    return code, 0


def _with_lock(name, level):
    """A name, and the lock of a gift in words that are true for both players."""
    if not level:
        return name
    return f"{name}\nIts owner needs trainer\nlevel {level} to use it."


def parse_to_canonical(code_str):
    """The numbers of a code in one order, or None. The last one of a locked gift is its
    trainer level, so that the passwords only fit if both players see the same lock."""
    if not code_str:
        return None
    code_str, lock = split_lock(code_str)
    parts = [p.strip() for p in code_str.strip().split(",") if p.strip()]
    if not parts:
        return None
    try:
        if parts[0] == "-201":  # With a level that can't be
            return None
        if parts[0] == "-200":
            if len(parts) < 18:
                return None
            species_id = int(parts[1])
            level = int(parts[2])
            gender = int(parts[3])
            shiny = int(parts[4])
            evs = [int(x) for x in parts[5:11]]
            ivs = [int(x) for x in parts[11:17]]
            nature = int(parts[17])
            attacks = [int(x) for x in parts[18:]]
        else:
            if len(parts) < 16:
                return None
            species_id = int(parts[0])
            level = int(parts[1])
            gender = int(parts[2])
            shiny = int(parts[3])
            evs = [int(x) for x in parts[4:10]]
            ivs = [int(x) for x in parts[10:16]]
            nature = 12  # Default to Serious
            attacks = [int(x) for x in parts[16:]]

        while len(attacks) < 4:
            attacks.append(33)
        attacks = attacks[:4]

        canonical = [species_id, level, gender, shiny] + evs + ivs + [nature] + attacks
        if lock:
            canonical.append(lock)
        return ",".join(map(str, canonical))
    except Exception:
        return None


class PokemonTrade:
    TRADE_VERSION = "02"
    # With a locked gift. Older versions refuse it and ask for an update.
    LOCKED_TRADE_VERSION = "03"

    def __init__(
        self,
        name,
        id,
        level,
        ability,
        iv,
        ev,
        gender,
        attacks,
        individual_id,
        shiny,
        logger,
        refresh_callback,
        parent_window=None,
        nature="serious",
    ):
        self.name = name
        self.display_name = _local_species_name(name, id)
        self.id = id
        self.level = level
        self.ability = ability
        self.iv = iv
        self.ev = ev
        self.gender = gender
        self.attacks = attacks
        self.individual_id = individual_id
        self.shiny = shiny
        self.nature = nature
        self.refresh_callback = refresh_callback
        self.logger = logger
        self.parent_window = parent_window
        self.pokeapi_db_path = pokeapi_db_path
        self.moves_file_path = moves_file_path
        self.pokedex_path = pokedex_path
        # The trainer level that this Pokémon needs. Also for who gets it.
        self.unlock_level = unlock_level(services.db.get_pokemon(individual_id) or {})
        self.trade_version = self.TRADE_VERSION
        self.check_and_trade()

    def _should_show_sprites(self) -> bool:
        """Check if sprites should be shown based on the setting."""
        try:
            settings_obj = services.settings
            if settings_obj is not None:
                return settings_obj.get("gui.show_sprites_across_ankimon", True)
            return True
        except Exception:
            return True

    def load_pokemon_data(self):
        """Load main pokemon data from database."""
        try:
            db = services.db
            main_pokemon = db.get_main_pokemon()
            return [main_pokemon] if main_pokemon else []
        except Exception as e:
            show_warning_with_traceback(
                parent=self.parent_window,
                exception=e,
                message="Error loading main Pokémon!",
            )
            return []

    def check_and_trade(self):
        if not self._refuse_main_or_gift():
            self.open_trade_window()

    def _refuse_main_or_gift(self):
        if any(map(self._match_main_pokemon, self.load_pokemon_data())):
            reason = (
                "You can't trade your Main Pokémon!\n"
                "Please pick a different Main Pokémon."
            )
        else:
            reason = why_not_traded(services.db.get_pokemon(self.individual_id) or {})
            if "<" in reason or "&" in reason:  # The message box could show it as HTML.
                reason = f"<p>{escape(reason, quote=False)}</p>"
        if reason:
            self.logger.log_and_showinfo("warning", reason)
        return bool(reason)

    def _match_main_pokemon(self, pokemon):
        # Not by level, EVs or moves: a battle changes them while the PC is open.
        return str(pokemon.get("individual_id")) == str(self.individual_id)

    def _stop_your_movie(self):
        movie = getattr(self, "_your_pokemon_movie", None)
        label = getattr(self, "_your_pokemon_sprite_label", None)
        self._your_pokemon_movie = None
        cache = getattr(self, "_your_frame_cache", None)
        if cache is not None:
            cache.clear()
        _stop_movie(movie, label)

    def _stop_other_movie(self):
        movie = getattr(self, "_other_pokemon_movie", None)
        label = getattr(self, "other_pokemon_sprite_label", None)
        self._other_pokemon_movie = None
        self._other_sprite_path = None
        cache = getattr(self, "_other_frame_cache", None)
        if cache is not None:
            cache.clear()
        _stop_movie(movie, label)

    def _cleanup_movies(self):
        self._stop_your_movie()
        self._stop_other_movie()

    def _get_pokeball_pixmap(self, sprite_size):
        pixmap = getattr(self, "_pokeball_pixmap", None)
        if pixmap is None:
            raw = QPixmap(":/icons/pokeball.png")
            pixmap = (
                raw.scaled(
                    sprite_size,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                if not raw.isNull()
                else QPixmap()
            )
            self._pokeball_pixmap = pixmap
        return pixmap

    def open_trade_window(self):
        self._cleanup_movies()
        self._your_frame_cache = {}
        self._other_frame_cache = {}
        self._other_sprite_path = None

        parent = self.parent_window if self.parent_window is not None else mw
        window = self.trade_window = QDialog(parent)
        window.setWindowTitle(f"Trade Pokémon: {self.display_name}")
        set_window_icon(window)
        window.setWindowModality(Qt.WindowModality.ApplicationModal)
        window.setMinimumSize(380, 450)
        self_ref = weakref.ref(self)
        window_ref = weakref.ref(window)
        window.finished.connect(
            lambda _result, sr=self_ref, wr=window_ref: (
                sr()._cleanup_movies()
                if sr() is not None and sr().trade_window is wr()
                else None
            )
        )

        main_layout = QVBoxLayout(window)
        main_layout.setContentsMargins(20, 20, 20, 20)
        main_layout.setSpacing(15)

        title_label = QLabel(f"Trading Away: {self.display_name}")
        title_label.setFont(QFont("Arial", 18, QFont.Weight.Bold))
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        main_layout.addWidget(title_label)

        sprites_layout = QHBoxLayout()
        sprites_layout.setSpacing(20)

        your_pokemon_layout = QVBoxLayout()
        your_pokemon_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        your_pokemon_sprite_label = QLabel()
        self._your_pokemon_sprite_label = your_pokemon_sprite_label
        sprite_size = QSize(64, 64)
        your_pokemon_sprite_label.setMaximumSize(sprite_size)
        your_pokemon_sprite_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        your_pokemon_sprite_label.setScaledContents(False)
        your_pokemon_sprite_label.setSizePolicy(
            QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed
        )

        # Only load and display sprite if setting allows
        show_sprites = self._should_show_sprites()
        if show_sprites:
            your_pokemon_gif_path = get_sprite_path(
                side="front",
                sprite_type="gif" if _should_use_gif() else "png",
                id=self.id,
                shiny=getattr(self, "shiny", False),
                gender=self.gender,
                pokemon_name=self.name,
                individual=self,
                wait=True,
            )

            your_pokemon_movie = Animation(your_pokemon_gif_path, window)
            self._your_pokemon_movie = your_pokemon_movie
            your_frame_cache = self._your_frame_cache

            your_pokemon_movie.frameChanged.connect(
                lambda frame_number,
                m=your_pokemon_movie,
                lbl=your_pokemon_sprite_label,
                c=your_frame_cache: (
                    _render_cached_movie_frame(
                        m,
                        lbl,
                        c,
                        sprite_size,
                        frame_number=frame_number,
                        grayscale=True,
                    )
                )
            )
            your_pokemon_movie.start()
            _render_cached_movie_frame(
                your_pokemon_movie,
                your_pokemon_sprite_label,
                your_frame_cache,
                sprite_size,
                grayscale=True,
            )
        else:
            # Display a transparent placeholder when sprites are hidden to preserve layout geometry
            transparent_pixmap = QPixmap(64, 64)
            transparent_pixmap.fill(Qt.GlobalColor.transparent)
            your_pokemon_sprite_label.setPixmap(transparent_pixmap)

        your_pokemon_name_label = QLabel(
            _with_lock(self.display_name, self.unlock_level)
        )
        your_pokemon_name_label.setFont(QFont("Arial", 12))
        your_pokemon_layout.addWidget(your_pokemon_sprite_label)
        your_pokemon_layout.addWidget(your_pokemon_name_label)
        sprites_layout.addLayout(your_pokemon_layout)

        trade_icon_label = QLabel("->")
        trade_icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sprites_layout.addWidget(trade_icon_label)

        other_pokemon_layout = QVBoxLayout()
        other_pokemon_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.other_pokemon_sprite_label = QLabel()
        self.other_pokemon_sprite_label.setMaximumSize(sprite_size)
        self.other_pokemon_sprite_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.other_pokemon_sprite_label.setScaledContents(False)
        self.other_pokemon_sprite_label.setSizePolicy(
            QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed
        )

        if show_sprites:
            self.other_pokemon_sprite_label.setPixmap(
                self._get_pokeball_pixmap(sprite_size)
            )
        else:
            # Use transparent 64x64 placeholder to preserve layout geometry
            transparent_pixmap = QPixmap(64, 64)
            transparent_pixmap.fill(Qt.GlobalColor.transparent)
            self.other_pokemon_sprite_label.setPixmap(transparent_pixmap)

        self.other_pokemon_name_label = QLabel("")
        self.other_pokemon_name_label.setFont(QFont("Arial", 12))
        other_pokemon_layout.addWidget(self.other_pokemon_sprite_label)
        other_pokemon_layout.addWidget(self.other_pokemon_name_label)
        sprites_layout.addLayout(other_pokemon_layout)

        main_layout.addLayout(sprites_layout)

        separator = QFrame()
        separator.setFrameShape(QFrame.Shape.HLine)
        separator.setFrameShadow(QFrame.Shadow.Sunken)
        main_layout.addWidget(separator)

        self.trade_code_layout = QVBoxLayout()
        self.trade_code_layout.setSpacing(5)

        self.legacy_checkbox = QCheckBox(
            "Legacy Mode (Trade with older Ankimon versions)"
        )
        self.legacy_checkbox.setFont(QFont("Arial", 10))
        self.trade_code_layout.addWidget(self.legacy_checkbox)
        # An older version can't know about the lock. Never show it here: it has no parent
        # yet, and would be a window of its own.
        if self.unlock_level:
            self.legacy_checkbox.hide()

        self.your_code_label = QLabel("Your Trade Code:")
        self.your_code_label.setFont(QFont("Arial", 11, QFont.Weight.Bold))
        self.trade_code_layout.addWidget(self.your_code_label)

        self.code_display_layout = QHBoxLayout()
        self.trade_code_display = QLineEdit()
        self.trade_code_display.setReadOnly(True)
        self.trade_code_display.setFont(QFont("Courier New", 10))
        self.code_display_layout.addWidget(self.trade_code_display)

        self.copy_button = QPushButton("Copy")
        self.copy_button.setToolTip("Copy the trade code to your clipboard")
        # Connect once and read the live display text at click time, rather than
        # disconnecting/reconnecting a fresh lambda on every checkbox toggle
        # (which is fragile and can raise TypeError/RuntimeError in PyQt).
        self.copy_button.clicked.connect(
            lambda: self.copy_to_clipboard(self.trade_code_display.text())
        )
        self.code_display_layout.addWidget(self.copy_button)
        self.trade_code_layout.addLayout(self.code_display_layout)

        def update_my_trade_code():
            if self.legacy_checkbox.isChecked():
                code = f"{self.id},{self.level},{self.format_gender()},{self.format_shiny()},{self.ev_string()},{self.iv_string()},{self.attack_ids()}"
            else:
                code = f"-200,{self.id},{self.level},{self.format_gender()},{self.format_shiny()},{self.ev_string()},{self.iv_string()},{self.format_nature()},{self.attack_ids()}"
            if self.unlock_level:
                code = code.replace("-200,", f"-201,{self.unlock_level},", 1)
            self.trade_code_display.setText(code)

        self.legacy_checkbox.stateChanged.connect(lambda _: update_my_trade_code())
        update_my_trade_code()

        main_layout.addLayout(self.trade_code_layout)

        self.their_code_label = QLabel("Enter Their Trade Code:")
        self.their_code_label.setFont(QFont("Arial", 11, QFont.Weight.Bold))
        main_layout.addWidget(self.their_code_label)

        self.trade_code_input = QLineEdit()
        self.trade_code_input.setPlaceholderText("Paste trade code here")
        self.trade_code_input.textChanged.connect(self.update_other_pokemon_sprite)
        main_layout.addWidget(self.trade_code_input)

        self.trade_button = QPushButton("Generate Trade Password")
        self.trade_button.setFont(QFont("Arial", 14, QFont.Weight.Bold))
        self.trade_button.setStyleSheet("padding: 10px;")
        self.trade_button.clicked.connect(
            lambda: self.generate_and_show_passwords(window)
        )
        main_layout.addWidget(self.trade_button)

        window.exec()

    def generate_and_show_passwords(self, window):
        code1 = self.trade_code_display.text().strip()
        code2 = self.trade_code_input.text().strip()
        if not code1 or not code2:
            showWarning("Please enter a valid trade code from the other user.")
            return

        canonical1 = parse_to_canonical(code1)
        canonical2 = parse_to_canonical(code2)

        if not canonical1 or not canonical2:
            showWarning("Invalid trade code format. Please check the code.")
            return

        # Same species check using canonical species IDs
        id1 = int(canonical1.split(",")[0])
        id2 = int(canonical2.split(",")[0])
        if id1 == id2:
            showWarning(
                "You cannot trade with a Pokémon of the same species (ID) as the one you're trading away!"
            )
            return

        self.your_code_label.hide()
        self.trade_code_display.hide()
        self.copy_button.hide()
        self.their_code_label.hide()
        self.trade_code_input.hide()
        self.trade_button.hide()

        has_lock = bool(split_lock(code1)[1] or split_lock(code2)[1])
        self.trade_version = (
            self.LOCKED_TRADE_VERSION if has_lock else self.TRADE_VERSION
        )
        # Check if we should use legacy hashing (checkbox checked OR either code is unversioned)
        is_legacy = not has_lock and (
            self.legacy_checkbox.isChecked()
            or (not code1.startswith("-200"))
            or (not code2.startswith("-200"))
        )

        if is_legacy:
            codes = sorted([code1, code2])
            combo = codes[0] + "|" + codes[1]
            hash_digest = hashlib.sha256(combo.encode()).hexdigest()
            part1 = hash_digest[: len(hash_digest) // 2]
            part2 = hash_digest[len(hash_digest) // 2 :]

            if code1 < code2:
                my_part = part1
                self._their_password_part = part2
            else:
                my_part = part2
                self._their_password_part = part1
        else:
            codes = sorted([canonical1, canonical2])
            combo = codes[0] + "|" + codes[1]
            hash_digest = hashlib.sha256(combo.encode()).hexdigest()
            part1 = hash_digest[: len(hash_digest) // 2]
            part2 = hash_digest[len(hash_digest) // 2 :]

            if canonical1 < canonical2:
                my_part = part1
                self._their_password_part = part2
            else:
                my_part = part2
                self._their_password_part = part1

        my_part += self.trade_version
        self._their_password_part += self.trade_version

        self.password_interface = QFrame()
        self.password_layout = QVBoxLayout(self.password_interface)
        self.password_layout.setSpacing(5)

        your_password_label = QLabel("Your Password (To Send to Trade Partner):")
        your_password_label.setFont(QFont("Arial", 11, QFont.Weight.Bold))
        self.password_layout.addWidget(your_password_label)

        your_password_display_layout = QHBoxLayout()
        your_password_display = QLineEdit(my_part)
        your_password_display.setReadOnly(True)
        your_password_display.setFont(QFont("Courier New", 10))
        your_password_display_layout.addWidget(your_password_display)

        copy_password_button = QPushButton("Copy")
        copy_password_button.setToolTip("Copy your password part to the clipboard")
        copy_password_button.clicked.connect(lambda: self.copy_to_clipboard(my_part))
        your_password_display_layout.addWidget(copy_password_button)
        self.password_layout.addLayout(your_password_display_layout)

        their_password_label = QLabel("Enter Trade Partner's Password:")
        their_password_label.setFont(QFont("Arial", 11, QFont.Weight.Bold))
        self.password_layout.addWidget(their_password_label)

        self.other_password_input = QLineEdit()
        self.other_password_input.setPlaceholderText(
            "Enter the other person's password part"
        )
        self.password_layout.addWidget(self.other_password_input)

        self.password_button = QPushButton("Perform Trade")
        self.password_button.setFont(QFont("Arial", 14, QFont.Weight.Bold))
        self.password_button.setStyleSheet("padding: 10px;")
        self.password_button.clicked.connect(
            lambda: self.handle_trade_with_password(window)
        )
        self.password_layout.addWidget(self.password_button)

        window.layout().addWidget(self.password_interface)

    def handle_trade_with_password(self, parent_window):
        their_part_entered = self.other_password_input.text().strip()
        if not their_part_entered:
            showWarning("Please enter the password part from the other user.")
            return

        if len(their_part_entered) < 34:
            showWarning("Incorrect password format.")
            return

        their_version = their_part_entered[-2:]
        if their_version != self.trade_version:
            showWarning(
                f"Trade incompatible due to Ankimon trade versions. \n\nYour version: {self.trade_version}, partner's version: {their_version}.\n\nPlease get the latest version of Ankimon for both users!"
            )
            return

        if their_part_entered == self._their_password_part:
            code = self.trade_code_input.text().strip()
            canonical = parse_to_canonical(code)
            if canonical:
                incoming_id = int(canonical.split(",")[0])
                if incoming_id == self.id:
                    showWarning(
                        "You cannot trade with a Pokémon of the same species (ID) as the one you're trading away!"
                    )
                    return
            self.confirm_trade(parent_window)
        else:
            showWarning("Incorrect password part. Please check with the other user.")

    def copy_to_clipboard(self, text):
        clipboard = mw.app.clipboard()
        clipboard.setText(text)
        showInfo("Trade code copied to clipboard!")

    def _name_with_lock(self, name, pokemon_id, code):
        return _with_lock(_local_species_name(name, pokemon_id), split_lock(code)[1])

    def update_other_pokemon_sprite(self, code):
        try:
            sprite_size = QSize(64, 64)

            # Only show sprites if the setting allows
            show_sprites = self._should_show_sprites()
            if not show_sprites:
                self._stop_other_movie()
                # Use transparent placeholder to preserve layout
                transparent_pixmap = QPixmap(64, 64)
                transparent_pixmap.fill(Qt.GlobalColor.transparent)
                self.other_pokemon_sprite_label.setPixmap(transparent_pixmap)
                self.other_pokemon_name_label.setText("")
                # Still attempt to parse and display the Pokémon name even without sprites
                canonical = parse_to_canonical(code)
                if canonical:
                    parts = canonical.split(",")
                    pokemon_id = int(parts[0])
                    other_name = self.get_pokemon_name_by_id(pokemon_id)
                    self.other_pokemon_name_label.setText(
                        self._name_with_lock(other_name, pokemon_id, code)
                    )
                return

            canonical = parse_to_canonical(code)
            if canonical:
                parts = canonical.split(",")
                pokemon_id = int(parts[0])
                gender_id = parts[2]
                shiny_val = int(parts[3])

                gender_map = {"0": "M", "1": "F", "2": "N"}
                other_gender = gender_map.get(gender_id, "M")
                other_shiny = shiny_val == 1

                other_name = self.get_pokemon_name_by_id(pokemon_id)
                self.other_pokemon_name_label.setText(
                    self._name_with_lock(other_name, pokemon_id, code)
                )

                sprite_path = get_sprite_path(
                    side="front",
                    sprite_type="gif" if _should_use_gif() else "png",
                    id=pokemon_id,
                    shiny=other_shiny,
                    gender=other_gender,
                    pokemon_name=other_name,
                    individual={
                        "iv": dict(
                            zip(("hp", "atk", "def", "spa", "spd", "spe"), parts[10:16])
                        ),
                        "gender": other_gender,
                        "nature": self.nature_from_id(int(parts[16])),
                    },
                    wait=True,
                )

                existing_movie = getattr(self, "_other_pokemon_movie", None)
                if (
                    sprite_path == getattr(self, "_other_sprite_path", None)
                    and existing_movie is not None
                    and not sip.isdeleted(existing_movie)
                    and existing_movie.state() == QMovie.MovieState.Running
                ):
                    return

                self._stop_other_movie()
                self.other_pokemon_sprite_label.clear()
                self._other_frame_cache = {}
                other_frame_cache = self._other_frame_cache
                parent_dialog = getattr(self, "trade_window", None)
                if parent_dialog is not None and sip.isdeleted(parent_dialog):
                    parent_dialog = None
                other_pokemon_movie = Animation(sprite_path, parent_dialog)
                self._other_pokemon_movie = other_pokemon_movie
                self._other_sprite_path = sprite_path

                other_pokemon_movie.frameChanged.connect(
                    lambda frame_number,
                    m=other_pokemon_movie,
                    lbl=self.other_pokemon_sprite_label,
                    c=other_frame_cache: (
                        _render_cached_movie_frame(
                            m, lbl, c, sprite_size, frame_number=frame_number
                        )
                    )
                )
                other_pokemon_movie.start()
                _render_cached_movie_frame(
                    other_pokemon_movie,
                    self.other_pokemon_sprite_label,
                    other_frame_cache,
                    sprite_size,
                )
            else:
                self._stop_other_movie()
                self.other_pokemon_sprite_label.setPixmap(
                    self._get_pokeball_pixmap(sprite_size)
                )
                self.other_pokemon_name_label.setText("")
        except Exception:
            self._stop_other_movie()
            if self._should_show_sprites():
                self.other_pokemon_sprite_label.setPixmap(
                    self._get_pokeball_pixmap(QSize(64, 64))
                )
            else:
                # Use transparent 64x64 placeholder
                transparent_pixmap = QPixmap(64, 64)
                transparent_pixmap.fill(Qt.GlobalColor.transparent)
                self.other_pokemon_sprite_label.setPixmap(transparent_pixmap)
            self.other_pokemon_name_label.setText("")

    def get_pokemon_name_by_id(self, pokemon_id):
        try:
            from ..functions.pokedex_functions import _load_pokedex_cache

            # Use the in-memory pokedex cache: update_other_pokemon_sprite calls
            # this on every keystroke in the trade-code input, so re-reading and
            # re-parsing pokedex.json from disk each time stalls the GUI thread.
            pokedex = _load_pokedex_cache()
            # First pass: check actual_id for precise form match (e.g. Mega Diancie)
            for details in pokedex.values():
                if details.get("actual_id") == pokemon_id:
                    return details.get("name", str(pokemon_id))
            # Second pass fallback: check species_id
            for details in pokedex.values():
                if details.get("species_id") == pokemon_id:
                    return details.get("name", str(pokemon_id))
        except Exception as e:
            show_warning_with_traceback(
                parent=self.parent_window,
                exception=e,
                message=f"An error occurred while getting the Pokémon name for ID {pokemon_id}.",
            )
        return str(pokemon_id)

    def confirm_trade(self, parent_window):
        from PyQt6.QtWidgets import QMessageBox

        code, lock = split_lock(self.trade_code_input.text())
        name = "the other Pokémon"
        parts = [p.strip() for p in code.split(",")]
        if len(parts) > 0:
            if parts[0] == "-200":
                if len(parts) > 1 and parts[1].isdigit():
                    pokemon_id = int(parts[1])
                    name = _local_species_name(
                        self.get_pokemon_name_by_id(pokemon_id), pokemon_id
                    )
            elif parts[0].isdigit():
                pokemon_id = int(parts[0])
                name = _local_species_name(
                    self.get_pokemon_name_by_id(pokemon_id), pokemon_id
                )
        msg = QMessageBox(parent_window)
        msg.setIcon(QMessageBox.Icon.Question)
        msg.setWindowTitle("Confirm Trade")
        question = (
            f"Are you sure you want to trade your {self.display_name} for {name}?"
        )
        if lock:
            level = saved_trainer_level(services.db)
            question += (
                f"\n\nTo use {name}, you need trainer level {lock}. You are at {level}."
            )
        msg.setText(question)
        msg.setStandardButtons(
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        result = msg.exec()
        if result == QMessageBox.StandardButton.Yes:
            self.trade_pokemon_in(self.trade_code_input.text())

    def trade_pokemon_in(self, number_code):
        code, lock = split_lock(number_code.strip())
        try:
            numbers = [int(num) for num in code.split(",")]
            if len(numbers) < 16:
                showWarning("Code is incomplete.")
                return
            incoming_id = numbers[0]
            if incoming_id == -200:
                if len(numbers) < 18:
                    showWarning("Code is incomplete.")
                    return
                incoming_id = numbers[1]
            if incoming_id == self.id:
                showWarning(
                    "You cannot trade with a Pokémon of the same species (ID) as the one you're trading away!"
                )
                return
            self.process_trade(numbers, lock)
        except ValueError:
            showWarning("Please enter a valid Pokémon Code!")

    def process_trade(self, numbers, lock=0):
        from ..functions.pokedex_functions import search_pokedex, get_all_pokemon_moves
        import random

        try:
            if len(numbers) > 0 and numbers[0] == -200:
                pokemon_id, level, gender_id, shiny = (
                    numbers[1],
                    numbers[2],
                    numbers[3],
                    numbers[4],
                )
                ev_stats = dict(
                    zip(["hp", "atk", "def", "spa", "spd", "spe"], numbers[5:11])
                )
                iv_stats = dict(
                    zip(["hp", "atk", "def", "spa", "spd", "spe"], numbers[11:17])
                )
                nature_id = numbers[17]
                nature = self.nature_from_id(nature_id)
                attacks = [
                    self.find_move_by_num(attack_id)["name"]
                    for attack_id in numbers[18:]
                ]
            else:
                pokemon_id, level, gender_id, shiny = (
                    numbers[0],
                    numbers[1],
                    numbers[2],
                    numbers[3],
                )
                ev_stats = dict(
                    zip(["hp", "atk", "def", "spa", "spd", "spe"], numbers[4:10])
                )
                iv_stats = dict(
                    zip(["hp", "atk", "def", "spa", "spd", "spe"], numbers[10:16])
                )
                nature = "serious"
                attacks = [
                    self.find_move_by_num(attack_id)["name"]
                    for attack_id in numbers[16:]
                ]

            details = self.find_pokemon_by_id(pokemon_id)
            if not details:
                raise ValueError(f"Could not find Pokémon details for ID {pokemon_id}")

            base_experience = get_base_experience(details["actual_id"])

            ability = "No Ability"
            possible_abilities = search_pokedex(details["name"], "abilities")
            if possible_abilities:
                numeric_abilities = {
                    k: v for k, v in possible_abilities.items() if k.isdigit()
                }
                if numeric_abilities:
                    ability = random.choice(list(numeric_abilities.values()))

            if not attacks or any(a == "Unknown Move" for a in attacks):
                all_possible_moves = get_all_pokemon_moves(details["name"], level)
                if len(all_possible_moves) <= 4:
                    attacks = all_possible_moves
                else:
                    attacks = random.sample(all_possible_moves, 4)

            new_pokemon = {
                "name": details["name"],
                "nickname": "",
                "ability": ability,
                "id": pokemon_id,
                "tier": get_tier_by_id(pokemon_id) or "Normal",
                "gender": self.gender_from_id(gender_id),
                "level": level,
                "type": details["types"],
                "stats": details["baseStats"],
                "ev": ev_stats,
                "iv": iv_stats,
                "attacks": attacks,
                "growth_rate": get_growth_rate(details["species_id"]),
                "current_hp": self.calculate_max_hp(
                    details["baseStats"]["hp"],
                    level,
                    ev_stats,
                    iv_stats,
                    pokemon_id=pokemon_id,
                    pokemon_name=details["name"],
                ),
                "base_experience": base_experience,
                "friendship": 0,
                "pokemon_defeated": 0,
                "everstone": False,
                "shiny": bool(shiny),
                "nature": nature,
                "mega": False,
                "special_form": None,
                "captured_date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "individual_id": str(uuid.uuid4()),
            }
            if lock:
                new_pokemon[UNLOCK_LEVEL] = lock
            new_pokemon["xp"] = 0
            # Without a held item of its own, it could get a copy of another one's.
            add_missing_fields(new_pokemon)
            self.replace_pokemon(new_pokemon)
        except Exception as e:
            show_warning_with_traceback(
                parent=self.parent_window,
                exception=e,
                message="An error occurred while processing the trade.",
            )

    def calculate_max_hp(
        self, base_hp, level, ev, iv, pokemon_id=None, pokemon_name=None
    ):
        from .database_manager import is_shedinja

        if is_shedinja(pokemon_id, pokemon_name):
            return 1
        ev_value = ev["hp"] / 4
        iv_value = iv["hp"]
        return int((((2 * base_hp + iv_value + ev_value) * level) / 100) + level + 10)

    def _get_moves_data(self):
        moves_data = getattr(self, "_moves_data", None)
        if moves_data is None:
            with open(self.moves_file_path, "r", encoding="utf-8") as file:
                moves_data = json.load(file)
            self._moves_data = moves_data
        return moves_data

    def find_move_by_num(self, move_num):
        moves_data = self._get_moves_data()
        return next(
            (move for move in moves_data.values() if move.get("num") == move_num),
            {"name": "Unknown Move"},
        )

    def find_move_by_name(self, move_name):
        moves_data = self._get_moves_data()
        name = move_name.lower()
        move = moves_data.get(name)
        if move:
            return move["num"]
        # Older trades may carry punctuated display names such as King's Shield.
        move = next(
            (move for move in moves_data.values() if move.get("name").lower() == name),
            None,
        )
        if move:
            return move["num"]
        else:
            return 33

    def find_pokemon_by_id(self, pokemon_id):
        from ..functions.pokedex_functions import _load_pokedex_cache

        # Use the in-memory pokedex cache instead of re-reading/parsing
        # pokedex.json from disk on the GUI thread for every trade lookup.
        # _load_pokedex_cache() swallows a missing/corrupt pokedex.json and
        # returns {} rather than raising, so surface that specific failure here
        # (a bare `except FileNotFoundError` around this call was unreachable).
        pokedex = _load_pokedex_cache()
        if not pokedex:
            self.logger.log_and_showinfo(
                "warning", "Pokedex file not found or failed to load."
            )
            return None
        # First pass: check actual_id for precise form match (e.g. Mega Diancie)
        for details in pokedex.values():
            if details.get("actual_id") == pokemon_id:
                return details
        # Second pass fallback: check species_id
        for details in pokedex.values():
            if details.get("species_id") == pokemon_id:
                return details
        self.logger.log_and_showinfo(
            "warning", f"No Pokémon found with ID: {pokemon_id}"
        )
        return None

    def gender_from_id(self, gender_id):
        return {0: "M", 1: "F", 2: "N"}.get(gender_id, "N/A")

    def replace_pokemon(self, new_pokemon):
        """Swap the traded Pokémon for the new one, then close the trade window.

        If the trade was not saved, say so and leave everything as it was.
        """
        # It can have become the main Pokémon while this window was open.
        if self._refuse_main_or_gift():
            return
        try:
            with mobile_sync_guard():
                saved = services.db.replace_pokemon(new_pokemon, self.individual_id)
        except MobileSyncBusy as busy:
            self.logger.log_and_showinfo("info", str(busy))
            return
        except Exception as e:
            show_warning_with_traceback(
                parent=self.parent_window,
                exception=e,
                message="The trade was not saved, so nothing changed.",
            )
            return
        if not saved:
            self.logger.log_and_showinfo(
                "warning",
                "The trade was not saved, so nothing changed.\n\n"
                f"Check that {self.display_name} is still in your PC.",
            )
            return

        try:
            # The traded-away Pokémon's individual_id is now gone from the DB
            # (it was swapped for new_pokemon's fresh id). If it was the
            # XP-Share target, clear the setting so xp_share_gain_exp doesn't
            # later look up a missing Pokémon and crash. str() guards against
            # any id type mismatch in the compare.
            settings_obj = services.settings
            if settings_obj is not None and str(
                settings_obj.get("trainer.xp_share")
            ) == str(self.individual_id):
                settings_obj.set("trainer.xp_share", None)

            self.logger.log_and_showinfo(
                "warning",
                "Successfully traded for "
                f"{_local_species_name(new_pokemon['name'], new_pokemon.get('id'))}!",
            )
            self.refresh_callback()
        except Exception as e:
            show_warning_with_traceback(
                parent=self.parent_window,
                exception=e,
                message="The trade was saved, but an error occurred afterwards.",
            )
        # The Pokémon this window trades away is gone, so it cannot trade again.
        self.trade_window.accept()

    def format_gender(self):
        gender_map = {"M": 0, "F": 1, "N": 2}
        return gender_map.get(self.gender, 3)

    def format_shiny(self):
        return 1 if self.shiny else 0

    def format_nature(self):
        nature_name = getattr(self, "nature", "serious").lower()
        natures = [
            "hardy",
            "lonely",
            "brave",
            "adamant",
            "naughty",
            "bold",
            "docile",
            "relaxed",
            "impish",
            "lax",
            "timid",
            "hasty",
            "serious",
            "jolly",
            "naive",
            "modest",
            "mild",
            "quiet",
            "bashful",
            "rash",
            "calm",
            "gentle",
            "sassy",
            "careful",
            "quirky",
        ]
        try:
            return natures.index(nature_name)
        except ValueError:
            return 12  # "serious"

    def nature_from_id(self, nature_id):
        natures = [
            "hardy",
            "lonely",
            "brave",
            "adamant",
            "naughty",
            "bold",
            "docile",
            "relaxed",
            "impish",
            "lax",
            "timid",
            "hasty",
            "serious",
            "jolly",
            "naive",
            "modest",
            "mild",
            "quiet",
            "bashful",
            "rash",
            "calm",
            "gentle",
            "sassy",
            "careful",
            "quirky",
        ]
        if 0 <= nature_id < len(natures):
            return natures[nature_id]
        return "serious"

    def ev_string(self):
        return ",".join(str(value) for value in self.ev.values())

    def iv_string(self):
        return ",".join(str(value) for value in self.iv.values())

    def attack_ids(self):
        return ",".join(
            [str(self.find_move_by_name(attack)) for attack in self.attacks]
        )
