import json
import hashlib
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
from PyQt6.QtGui import QPixmap, QFont, QIcon, QColor
from PyQt6.QtCore import QSize, Qt
from aqt.utils import showWarning, showInfo
from aqt import mw, utils
from ..resources import pokeapi_db_path, moves_file_path, pokedex_path, icon_path
from ..functions.sprite_functions import get_sprite_path
from datetime import datetime
import uuid
from ..functions.pokedex_functions import get_base_experience, get_growth_rate, maybe_grant_shiny_charm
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
