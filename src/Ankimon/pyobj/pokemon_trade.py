"""Trading Pokémon by codes and passwords.

The Monthly Challenge used to live beside it here; it has moved to
``monthly_challenge/monthly_challenge_window/``, which imports ``_should_use_gif`` back
from this module.
"""

import json
import hashlib
from html import escape
from aqt.utils import showWarning, showInfo
from aqt import mw
from PyQt6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QHBoxLayout,
    QFrame,
    QCheckBox,
    QSizePolicy,
)
from PyQt6.QtGui import QPixmap, QFont, QColor
from PyQt6.QtCore import QSize, Qt
from ..resources import pokeapi_db_path, moves_file_path, pokedex_path
from ..functions.sprite_functions import get_sprite_path
from datetime import datetime
import uuid
from ..functions.pokedex_functions import get_base_experience, get_growth_rate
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

    def open_trade_window(self):
        parent = self.parent_window if self.parent_window is not None else mw
        window = self.trade_window = QDialog(parent)
        window.setWindowTitle(f"Trade Pokémon: {self.display_name}")
        set_window_icon(window)
        window.setWindowModality(Qt.WindowModality.ApplicationModal)
        window.setMinimumSize(380, 450)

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
        from PyQt6.QtGui import QImage, QPixmap

        your_pokemon_sprite_label = QLabel()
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

            your_pokemon_movie = Animation(your_pokemon_gif_path)

            def set_bw_frame():
                frame = your_pokemon_movie.currentImage()
                if not frame.isNull():
                    gray = QImage(frame.size(), QImage.Format.Format_ARGB32)
                    for y in range(frame.height()):
                        for x in range(frame.width()):
                            color = frame.pixelColor(x, y)
                            alpha = color.alpha()
                            gray_value = int(
                                0.299 * color.red()
                                + 0.587 * color.green()
                                + 0.114 * color.blue()
                            )
                            gray.setPixelColor(
                                x, y, QColor(gray_value, gray_value, gray_value, alpha)
                            )
                    scaled = QPixmap.fromImage(gray).scaled(
                        sprite_size,
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                    your_pokemon_sprite_label.setPixmap(scaled)

            your_pokemon_movie.frameChanged.connect(lambda _: set_bw_frame())
            your_pokemon_sprite_label.setMovie(your_pokemon_movie)
            your_pokemon_movie.start()
            set_bw_frame()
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
                QPixmap(":/icons/pokeball.png").scaled(
                    sprite_size,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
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
        from PyQt6.QtGui import QPixmap

        try:
            sprite_size = QSize(64, 64)
            self.other_pokemon_sprite_label.clear()

            # Only show sprites if the setting allows
            show_sprites = self._should_show_sprites()
            if not show_sprites:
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

            self.other_pokemon_sprite_label.setPixmap(QPixmap())
            self.other_pokemon_name_label.setText("")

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

                if (
                    hasattr(self, "_other_pokemon_movie")
                    and self._other_pokemon_movie is not None
                ):
                    self._other_pokemon_movie.stop()
                    self._other_pokemon_movie.deleteLater()
                    self._other_pokemon_movie = None
                other_pokemon_movie = Animation(sprite_path)
                self._other_pokemon_movie = other_pokemon_movie

                def set_other_frame():
                    frame = other_pokemon_movie.currentImage()
                    if not frame.isNull():
                        scaled = QPixmap.fromImage(frame).scaled(
                            sprite_size,
                            Qt.AspectRatioMode.KeepAspectRatio,
                            Qt.TransformationMode.SmoothTransformation,
                        )
                        self.other_pokemon_sprite_label.setPixmap(scaled)

                other_pokemon_movie.frameChanged.connect(lambda _: set_other_frame())
                self.other_pokemon_sprite_label.setMovie(other_pokemon_movie)
                other_pokemon_movie.start()
                set_other_frame()
            else:
                self.other_pokemon_sprite_label.setPixmap(
                    QPixmap(":/icons/pokeball.png").scaled(
                        QSize(64, 64),
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                )
                self.other_pokemon_name_label.setText("")
        except Exception:
            if self._should_show_sprites():
                self.other_pokemon_sprite_label.setPixmap(
                    QPixmap(":/icons/pokeball.png").scaled(
                        QSize(64, 64),
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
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

    def find_move_by_num(self, move_num):
        with open(self.moves_file_path, "r", encoding="utf-8") as file:
            moves_data = json.load(file)
            return next(
                (move for move in moves_data.values() if move.get("num") == move_num),
                {"name": "Unknown Move"},
            )

    def find_move_by_name(self, move_name):
        with open(self.moves_file_path, "r", encoding="utf-8") as file:
            moves_data = json.load(file)
            name = move_name.lower()
            move = moves_data.get(name)
            if move:
                return move["num"]
            # Older trades may carry punctuated display names such as King's Shield.
            move = next(
                (
                    move
                    for move in moves_data.values()
                    if move.get("name").lower() == name
                ),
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

            # Like a catch, the received species can complete the Pokédex.
            maybe_grant_shiny_charm(services.db)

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
