from PyQt6.QtWidgets import (
    QApplication,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QGridLayout,
    QSpacerItem,
    QSizePolicy,
    QGroupBox,
    QScrollArea,
)
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QFont
from aqt import mw


def _is_night_mode() -> bool:
    """Return Anki's current night-mode flag, falling back to False if unavailable."""
    try:
        from aqt.theme import theme_manager

        return bool(theme_manager.night_mode)
    except Exception:
        return False


class _TrackerWidget(QWidget):
    """Top-level tracker widget that pauses updates when hidden or closed."""

    def __init__(self, tracker_window, parent=None):
        super().__init__(parent)
        self._tracker_window = tracker_window

    def showEvent(self, event):
        super().showEvent(event)
        tracker = self._tracker_window
        # create_gui() already filled the labels for the first show.
        if tracker.timer is not None:
            tracker.update_stats()
        tracker.start_real_time_updates()

    def hideEvent(self, event):
        self._tracker_window.stop_real_time_updates()
        super().hideEvent(event)

    def closeEvent(self, event):
        self._tracker_window.stop_real_time_updates()
        super().closeEvent(event)


class AnkimonTrackerWindow:
    _FALLBACK_WIDTH = 900
    _FALLBACK_HEIGHT = 650
    _SCREEN_FRACTION = 0.8

    def __init__(self, tracker):
        self.tracker = tracker
        self.mw = mw
        self.window = None
        self.scroll_area = None
        self.layout = None
        self.timer = None
        self.stats_labels = {}
        self.title_label = None  # To store the title label for dynamic updates
        self.previous_stats = {}  # Dictionary to store previous stats for comparison

    def get_text_color(self, night_mode=None):
        """Returns the appropriate text color based on Anki's theme."""
        if night_mode is None:
            night_mode = _is_night_mode()
        return "white" if night_mode else "black"

    def _apply_initial_size(self):
        """Cap the opening window size to a fraction of the available screen."""
        if not self.window:
            return
        screen = self.window.screen() or QApplication.primaryScreen()
        if screen is not None:
            avail = screen.availableGeometry()
            if avail.isValid() and avail.width() > 0 and avail.height() > 0:
                max_w = max(320, int(avail.width() * self._SCREEN_FRACTION))
                max_h = max(240, int(avail.height() * self._SCREEN_FRACTION))
            else:
                max_w, max_h = self._FALLBACK_WIDTH, self._FALLBACK_HEIGHT
        else:
            max_w, max_h = self._FALLBACK_WIDTH, self._FALLBACK_HEIGHT

        hint = self.window.sizeHint()
        pref_w = min(self._FALLBACK_WIDTH, max_w)
        pref_h = min(self._FALLBACK_HEIGHT, max_h)
        target_w = min(max(hint.width(), pref_w), max_w)
        target_h = min(max(hint.height(), pref_h), max_h)
        self.window.resize(target_w, target_h)

    def create_gui(self):
        """Creates and sets up the GUI layout for the tracker stats."""
        if not self.window:  # Only create window once
            parent = (
                self.mw
                if isinstance(QWidget, type) and isinstance(self.mw, QWidget)
                else None
            )
            self.window = _TrackerWidget(self, parent)
            outer_layout = QVBoxLayout(self.window)

            self.scroll_area = QScrollArea(self.window)
            self.scroll_area.setWidgetResizable(True)
            content_widget = QWidget()
            self.layout = QVBoxLayout(content_widget)

            text_color = self.get_text_color()

            # Set up a horizontal layout to split the window
            main_layout = QHBoxLayout()

            # Left column: general stats
            left_layout = QVBoxLayout()

            # Title label
            self.title_label = QLabel("Ankimon Tracker Stats")  # Store the title label
            self.title_label.setFont(QFont("Arial", 20, QFont.Weight.Bold))
            self.title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.title_label.setStyleSheet(f"color: {text_color}; padding: 2px;")
            left_layout.addWidget(self.title_label)

            # Create a label for each stat (non-Pokémon stats)
            stats = self.tracker.get_stats()
            for key, value in stats.items():
                if key not in ['main_pokemon', 'enemy_pokemon']:
                    # Add the label to both the layout and self.stats_labels for easy updating
                    label = QLabel(f"{key.capitalize()}: {value}")
                    label.setFont(QFont("Arial", 12))
                    label.setWordWrap(True)
                    label.setStyleSheet(f"color: {text_color}; padding: 2px;")
                    left_layout.addWidget(label)
                    self.stats_labels[key] = label  # Store label in self.stats_labels

            # Add the left layout to the main layout
            main_layout.addLayout(left_layout, 1)

            # Right column for Pokémon stats
            right_layout = QVBoxLayout()

            # Main Pokémon stats
            main_pokemon_stats = self.tracker.get_main_pokemon_stats()
            if main_pokemon_stats:
                stats_box = QGroupBox(f"Main Pokémon: {self.tracker.main_pokemon.name}")
                stats_box.setFont(QFont("Arial", 14, QFont.Weight.Bold))
                stats_box.setStyleSheet(f"color: {text_color}; padding: 2px; QGroupBox::title {{ color: {text_color}; }}")
                stats_layout = QGridLayout()
                row, col = 0, 0
                for key, value in main_pokemon_stats.items():
                    label = QLabel(f"{key.capitalize()}: {value if value is not None else 'N/A'}")
                    label.setWordWrap(True)
                    label.setStyleSheet(f"color: {text_color}; padding: 2px;")
                    stats_layout.addWidget(label, row, col)
                    self.stats_labels[f"main_pokemon_{key}"] = label
                    col += 1
                    if col == 3:
                        col = 0
                        row += 1
                for c in range(3):
                    stats_layout.setColumnStretch(c, 1)
                stats_box.setLayout(stats_layout)
                right_layout.addWidget(stats_box)

            # Enemy Pokémon stats
            enemy_pokemon_stats = self.tracker.get_enemy_pokemon_stats()
            if enemy_pokemon_stats:
                stats_box_enemy = QGroupBox(f"Enemy Pokémon: {self.tracker.enemy_pokemon.name}")
                stats_box_enemy.setFont(QFont("Arial", 14, QFont.Weight.Bold))
                stats_box_enemy.setStyleSheet(f"color: {text_color}; padding: 3px; QGroupBox::title {{ color: {text_color}; }}")
                enemy_stats_layout = QGridLayout()
                row, col = 0, 0
                for key, value in enemy_pokemon_stats.items():
                    label = QLabel(f"{key.capitalize()}: {value if value is not None else 'N/A'}")
                    label.setWordWrap(True)
                    label.setStyleSheet(f"color: {text_color}; padding: 2px;")
                    enemy_stats_layout.addWidget(label, row, col)
                    self.stats_labels[f"enemy_pokemon_{key}"] = label
                    col += 1
                    if col == 3:
                        col = 0
                        row += 1
                for c in range(3):
                    enemy_stats_layout.setColumnStretch(c, 1)
                stats_box_enemy.setLayout(enemy_stats_layout)
                right_layout.addWidget(stats_box_enemy)

            main_layout.addLayout(right_layout, 2)
            self.layout.addLayout(main_layout)

            # Add spacing
            self.layout.addItem(QSpacerItem(20, 40, QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum))
            self.scroll_area.setWidget(content_widget)
            outer_layout.addWidget(self.scroll_area)

            self.window.setWindowTitle("Ankimon Tracker Stats")
            self.window.setWindowFlag(Qt.WindowType.Tool)
            self._apply_initial_size()
            self.window.show()

    def update_stats(self):
        """Forcefully updates all displayed stats, regardless of change."""
        text_color = self.get_text_color()

        # Update the title label color
        if self.title_label:
            self.title_label.setStyleSheet(f"color: {text_color}; padding: 2px;")

        stats = self.tracker.get_stats()
        main_pokemon_stats = self.tracker.get_main_pokemon_stats()
        enemy_pokemon_stats = self.tracker.get_enemy_pokemon_stats()

        # Combine all stats into a single dictionary
        current_stats = {
            **{f"{k}": v for k, v in stats.items() if k not in ['main_pokemon', 'enemy_pokemon']},
            **{f"main_pokemon_{k}": v for k, v in (main_pokemon_stats or {}).items()},
            **{f"enemy_pokemon_{k}": v for k, v in (enemy_pokemon_stats or {}).items()},
        }

        # Force update all labels
        for key, current_value in current_stats.items():
            if key in self.stats_labels:
                # Update the label for this stat unconditionally
                if key.startswith("main_pokemon_") or key.startswith("enemy_pokemon_"):
                    # For Pokémon stats, split on "_" and capitalize the last part
                    stat_name = key.split("_", 2)[-1].capitalize()
                    self.stats_labels[key].setText(f"{stat_name}: {current_value}")
                    self.stats_labels[key].setStyleSheet(f"color: {text_color}; padding: 2px;")
                else:
                    # For other stats, use the key as is
                    self.stats_labels[key].setText(f"{key.capitalize()}: {current_value}")
                    self.stats_labels[key].setStyleSheet(f"color: {text_color}; padding: 2px;")
            else:
                # If label doesn't exist, create and add it to stats_labels
                if key.startswith("main_pokemon_") or key.startswith("enemy_pokemon_"):
                    # For Pokémon stats, split on "_" and capitalize the last part
                    stat_name = key.split("_", 2)[-1].capitalize()
                    label = QLabel(f"{stat_name}: {current_value}")
                else:
                    # For other stats, use the key as is
                    label = QLabel(f"{key.capitalize()}: {current_value}")

                label.setFont(QFont("Arial", 12))
                label.setWordWrap(True)
                label.setStyleSheet(f"color: {text_color}; padding: 2px;")
                self.stats_labels[key] = label  # Store label for future updates
                if self.layout is not None:
                    self.layout.addWidget(label)  # Add it to layout

    def start_real_time_updates(self):
        """Starts real-time updates for stats using a timer."""
        if self.timer is None:
            self.timer = QTimer(self.window)
            self.timer.timeout.connect(self.update_stats)
        if not self.timer.isActive():
            self.timer.start(1000)  # Check for updates every second

    def stop_real_time_updates(self):
        """Stops real-time updates if the timer is running."""
        if self.timer is not None and self.timer.isActive():
            self.timer.stop()

    def toggle_window(self):
        """Toggles the visibility of the main window."""
        if self.window and self.window.isVisible():
            # Stop updates and close the main window if it's open
            self.stop_real_time_updates()
            self.window.close()
        else:
            if not self.window:
                # Create and show the main window if it's not already created
                self.create_gui()
            else:
                # Show the window without starting a new event loop
                self.window.show()
            self.start_real_time_updates()
