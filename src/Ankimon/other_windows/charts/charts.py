"""The Ankimon Charts window — one QDialog, three charts, one web page.

Ankimon > Charts opens this window. The three reference charts (Type
Effectiveness, Natures, Generations) are three sections of a single web page;
the dropdown behind the window title switches between them (the same
px-places menu the unified web shell uses). The page is aqt-free data pushed
from :func:`build_charts_data` via ``window.initializeCharts`` — the Ankidex
pattern — so this module stays independent of the web shell
(``ankimon_items_web/shop_obj.py``): own page class, own profile, own theme
wiring.

The three original Qt chart windows (:class:`TableWidget`,
:class:`IDTableWidget`, :class:`NatureTableWidget`) moved here unchanged from
``gui_entities.py`` — same lazy initUI-on-show, same shipped HTML assets — and
are still reachable through the ``eff_chart`` / ``gen_id_chart`` /
``nature_chart`` lazy names in ``singletons.py``.
"""

import json
import os

from aqt import QDialog, QWebEnginePage, QWebEngineView, gui_hooks
from aqt.qt import QFrame, QTimer, QUrl, Qt, QWebEngineProfile, QWebEngineScript
from aqt.theme import theme_manager
from PyQt6.QtGui import QColor, QDesktopServices, QIcon
from PyQt6.QtWidgets import QLabel, QScrollArea, QVBoxLayout, QWidget

from ...ankimon_items_web import web_theme
from ...functions.gui_functions import set_window_icon
from ...resources import (
    addon_dir,
    effectiveness_chart_file_path,
    eff_chart_html_path,
    icon_path,
    nature_chart_html_path,
    table_gen_id_html_path,
)
from ...services import services
from ...utils import read_html_file


# ---------------------------------------------------------------------------
# Chart data (widget-free, aqt-free). The matchups grid comes from the same
# ``addon_files/eff_chart.json`` the battle engine uses; the nature and
# generation tables mirror the shipped ``nature_chart.html`` /
# ``table_gen_id.html`` assets the legacy windows below render.
# ---------------------------------------------------------------------------

# Every nature, alphabetical like the asset. raised/lowered are the stat
# labels the games use; None means a neutral nature (5 of the 25).
NATURES = [
    {"name": "Adamant", "raised": "Attack", "lowered": "Sp. Atk"},
    {"name": "Bashful", "raised": None, "lowered": None},
    {"name": "Bold", "raised": "Defense", "lowered": "Attack"},
    {"name": "Brave", "raised": "Attack", "lowered": "Speed"},
    {"name": "Calm", "raised": "Sp. Def", "lowered": "Attack"},
    {"name": "Careful", "raised": "Sp. Def", "lowered": "Sp. Atk"},
    {"name": "Docile", "raised": None, "lowered": None},
    {"name": "Gentle", "raised": "Sp. Def", "lowered": "Defense"},
    {"name": "Hardy", "raised": None, "lowered": None},
    {"name": "Hasty", "raised": "Speed", "lowered": "Defense"},
    {"name": "Impish", "raised": "Defense", "lowered": "Sp. Atk"},
    {"name": "Jolly", "raised": "Speed", "lowered": "Sp. Atk"},
    {"name": "Lax", "raised": "Defense", "lowered": "Sp. Def"},
    {"name": "Lonely", "raised": "Attack", "lowered": "Defense"},
    {"name": "Mild", "raised": "Sp. Atk", "lowered": "Defense"},
    {"name": "Modest", "raised": "Sp. Atk", "lowered": "Attack"},
    {"name": "Naive", "raised": "Speed", "lowered": "Sp. Def"},
    {"name": "Naughty", "raised": "Attack", "lowered": "Sp. Def"},
    {"name": "Quiet", "raised": "Sp. Atk", "lowered": "Speed"},
    {"name": "Quirky", "raised": None, "lowered": None},
    {"name": "Rash", "raised": "Sp. Atk", "lowered": "Sp. Def"},
    {"name": "Relaxed", "raised": "Defense", "lowered": "Speed"},
    {"name": "Sassy", "raised": "Sp. Def", "lowered": "Speed"},
    {"name": "Serious", "raised": None, "lowered": None},
    {"name": "Timid", "raised": "Speed", "lowered": "Attack"},
]

# The generation list of the shipped table_gen_id.html: one entry per game
# group, so a generation with remakes/expansions spans several rows.
GENERATIONS = [
    {
        "gen": "I",
        "years": "1996–1999",
        "entries": [
            {"region": "Kanto", "titles": "Red, Green, Blue and Yellow", "total": 151},
        ],
    },
    {
        "gen": "II",
        "years": "1999–2002",
        "entries": [
            {
                "region": "Johto, Kanto",
                "titles": "Gold, Silver and Crystal",
                "total": 251,
            },
        ],
    },
    {
        "gen": "III",
        "years": "2002–2006",
        "entries": [
            {
                "region": "Hoenn",
                "titles": "Ruby, Sapphire and Emerald",
                "total": 386,
            },
        ],
    },
    {
        "gen": "IV",
        "years": "2006–2010",
        "entries": [
            {
                "region": "Sinnoh",
                "titles": "Diamond, Pearl and Platinum",
                "total": 493,
            },
        ],
    },
    {
        "gen": "V",
        "years": "2010–2013",
        "entries": [
            {"region": "Unova", "titles": "Black and White", "total": 649},
        ],
    },
    {
        "gen": "VI",
        "years": "2013–2016",
        "entries": [
            {"region": "Kalos", "titles": "X and Y", "total": 721},
        ],
    },
    {
        "gen": "VII",
        "years": "2016–2019",
        "entries": [
            {"region": "Alola", "titles": "Sun and Moon", "total": 809},
            {
                "region": "Alola",
                "titles": "Ultra Sun and Ultra Moon",
                "total": 809,
            },
            {
                "region": "Kanto",
                "titles": "Let's Go, Pikachu! and Let's Go, Eevee!",
                "total": 809,
            },
        ],
    },
    {
        "gen": "VIII",
        "years": "2019–2022",
        "entries": [
            {"region": "Galar", "titles": "Sword and Shield", "total": 905},
            {
                "region": "Galar",
                "titles": "The Isle of Armor expansion",
                "total": 905,
            },
            {
                "region": "Galar",
                "titles": "The Crown Tundra expansion",
                "total": 905,
            },
            {
                "region": "Sinnoh",
                "titles": "Brilliant Diamond and Shining Pearl",
                "total": 905,
            },
            {"region": "Hisui", "titles": "Legends: Arceus", "total": 905},
        ],
    },
    {
        "gen": "IX",
        "years": "2022–present",
        "entries": [
            {"region": "Paldea", "titles": "Scarlet and Violet", "total": 1025},
            {
                "region": "Paldea",
                "titles": "The Teal Mask expansion",
                "total": 1025,
            },
            {
                "region": "Paldea",
                "titles": "The Indigo Disk expansion",
                "total": 1025,
            },
        ],
    },
]


def _matchup_rows():
    """The type grid of ``eff_chart.json``: (type order, row-per-attacker)."""
    with open(effectiveness_chart_file_path, "r", encoding="utf-8") as f:
        chart = json.load(f)
    order = list(next(iter(chart.values())).keys())
    rows = [[float(chart[attack][defend]) for defend in order] for attack in order]
    return order, rows


def build_charts_data():
    """Everything the Charts page shows, as plain JSON-able data.

    Widget-free and aqt-free so it can be checked without Qt (the web page
    calls ``window.initializeCharts`` with this once, on load). The matchups
    grid is the one chart with a file behind it; a file that cannot be read
    or parsed leaves it out, so the natures and the generations — which do
    not use it — still render, and the page says so instead of the grid.
    """
    try:
        types, rows = _matchup_rows()
        matchups = {"types": types, "rows": rows}
    except (OSError, ValueError, KeyError, TypeError) as error:
        matchups = None
        logger = services.logger
        if logger is not None:
            logger.log("warning", f"Type Effectiveness chart unavailable: {error}")
    return {
        "matchups": matchups,
        "natures": NATURES,
        "generations": GENERATIONS,
    }


# ---------------------------------------------------------------------------
# The web window (Ankidex pattern: one QWebEngineView, data pushed as JS).
# ---------------------------------------------------------------------------


class ChartsWebEnginePage(QWebEnginePage):
    """A page that logs console messages and opens outside links in the browser.

    The Charts page is a local file; a clicked credit link (Bulbapedia,
    Wikipedia) must open the user's browser, never navigate this view away.
    """

    def __init__(self, profile, logger, parent=None):
        super().__init__(profile, parent)
        self.logger = logger

    def javaScriptConsoleMessage(self, level, message, line, source):
        try:
            if self.logger is not None:
                name = {
                    QWebEnginePage.JavaScriptConsoleMessageLevel.InfoMessageLevel: "info",
                    QWebEnginePage.JavaScriptConsoleMessageLevel.WarningMessageLevel: "warning",
                }.get(level, "error")
                self.logger.log(name, f"[JS:charts] {message}")
        except Exception:
            pass  # A logging hiccup must never break the window.

    def acceptNavigationRequest(self, url, navigation_type, is_main_frame):
        # The page itself is local; any attempt to take the main frame onto
        # the web (the credit links) goes to the user's browser instead.
        if is_main_frame and url.scheme() in ("http", "https"):
            QDesktopServices.openUrl(url)
            return False
        return super().acceptNavigationRequest(url, navigation_type, is_main_frame)


class ChartsWindow(QDialog):
    """One window for all three charts, switched by the page's dropdown.

    The window owns the QWebEngine profile and the Anki theme wiring (Dark,
    Light, or Match Anki — the ``gui.web_theme`` setting, repainted on Anki's
    ``theme_did_change``). Chart data is pushed to the page from
    :func:`build_charts_data`, on load and on every show.
    """

    def __init__(self):
        super().__init__()
        set_window_icon(self)
        self.setWindowTitle("Ankimon Charts")
        # The chart the next push should show ('matchups'/'natures'/
        # 'generations'), set before or after the page has loaded.
        self.pending_chart = None
        self._theme = None
        self._page_loaded = False
        # A local page that failed to load is tried again, here and on show,
        # a few times — a dead page must not keep all three charts away.
        self._load_retries = 3

        # Disabled WA_TranslucentBackground to prevent heavy window-level
        # repaint flickering under Windows DWM (same as the other web windows).
        self.setWindowFlags(
            self.windowFlags()
            | Qt.WindowType.WindowMaximizeButtonHint
            | Qt.WindowType.WindowMinimizeButtonHint
        )
        self.setObjectName("ankimonCharts")
        self.resize(1060, 720)

        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.setLayout(layout)

        frame = QFrame()
        frame.setObjectName("ankimonChartsFrame")
        frame.setContentsMargins(0, 0, 0, 0)
        frame.setFrameStyle(QFrame.Shape.NoFrame)
        frame.setLayout(QVBoxLayout())
        frame.layout().setContentsMargins(0, 0, 0, 0)
        layout.addWidget(frame)

        self.profile = QWebEngineProfile()
        self.webview = QWebEngineView()
        self.webview.setPage(
            ChartsWebEnginePage(self.profile, services.logger, self.webview)
        )
        frame.layout().addWidget(self.webview)

        self.webview.loadFinished.connect(self._on_load_finished)
        self._subscribe_to_anki_theme()
        self.apply_theme()
        self.load_initial_html()

    # ------------------------------------------------------------------
    # Theme
    # ------------------------------------------------------------------
    def _subscribe_to_anki_theme(self):
        # The handler is recorded on the services registry so that a rebuilt
        # window replaces the previous window's handler (as in the web shell).
        record = "_charts_window_theme_handler"
        previous = getattr(services, record, None)
        if previous is not None:
            try:
                gui_hooks.theme_did_change.remove(previous)
            except (ValueError, AttributeError):
                pass
        gui_hooks.theme_did_change.append(self.apply_theme)
        setattr(services, record, self.apply_theme)

    def apply_theme(self):
        """Show the window in the theme chosen under Settings → General."""
        settings_obj = services.settings
        choice = (
            settings_obj.get("gui.web_theme", web_theme.MATCH_ANKI)
            if settings_obj is not None
            else web_theme.MATCH_ANKI
        )
        theme = web_theme.resolve_theme(choice, theme_manager.night_mode)
        if theme == self._theme:
            return
        self._theme = theme

        # Paint the dialog from the first frame; selected by objectName so
        # message boxes opened from here keep Anki's own palette.
        background = web_theme.WINDOW_BACKGROUND[theme]
        self.setStyleSheet(
            "#ankimonCharts, #ankimonChartsFrame "
            f"{{ background-color: {background}; }}"
        )
        source = web_theme.theme_script(theme)
        self._run_on_page_creation(source)
        self.webview.page().setBackgroundColor(QColor(background))
        if self._page_loaded:
            self.webview.page().runJavaScript(source)

    def _run_on_page_creation(self, source):
        """Run ``source`` in pages loaded from now on, before they paint."""
        scripts = self.profile.scripts()
        for script in scripts.find("ankimon-charts-theme"):
            scripts.remove(script)
        script = QWebEngineScript()
        script.setName("ankimon-charts-theme")
        script.setSourceCode(source)
        script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
        script.setWorldId(QWebEngineScript.ScriptWorldId.ApplicationWorld)
        scripts.insert(script)

    # ------------------------------------------------------------------
    # Page
    # ------------------------------------------------------------------
    def load_initial_html(self):
        file_path = os.path.join(addon_dir, "other_windows", "charts", "charts.html")
        self.webview.setUrl(QUrl.fromLocalFile(file_path.replace("\\", "/")))

    def _on_load_finished(self, ok):
        # A click on a credit link cancels its navigation and lands here too;
        # only a page that never loaded is worth another try.
        if not ok:
            if not self._page_loaded:
                self._retry_load()
            return
        self._page_loaded = True
        self.push_chart_data()

    def _retry_load(self):
        if self._load_retries <= 0:
            return
        self._load_retries -= 1
        QTimer.singleShot(1000, self.load_initial_html)

    def push_chart_data(self):
        """(Re)send the chart data and the sprite setting; consumes a pending
        chart choice, so a menu entry can open the window at one chart."""
        # The theme may have changed while the window was closed, and Settings
        # does not refresh this window: every push re-resolves it.
        self.apply_theme()
        chart, self.pending_chart = self.pending_chart, None
        data_js = json.dumps(build_charts_data())
        js = f"if (window.initializeCharts) window.initializeCharts({data_js}"
        if chart:
            js += f", {json.dumps(chart)}"
        js += ");"
        self.webview.page().runJavaScript(js)
        self.apply_sprite_visibility()

    def open_chart(self, chart):
        """Show one chart ('matchups'/'natures'/'generations') on the next push."""
        self.pending_chart = chart
        if self._page_loaded:
            self.push_chart_data()

    def apply_sprite_visibility(self):
        """Apply Show Sprites (``gui.show_sprites_across_ankimon``) to the page.

        Same mechanism as the web shell: the body class hides the window's own
        pixel icons, and a style tag hides raster images without collapsing
        their layout (the Charts page itself draws none, but stay consistent).
        """
        settings_obj = services.settings
        show_sprites = (
            settings_obj.get("gui.show_sprites_across_ankimon", True)
            if settings_obj is not None
            else True
        )
        enabled = "true" if show_sprites else "false"
        source = f"""
            (() => {{
                const show = {enabled};
                document.body.classList.toggle('ankimon-sprites-hidden', !show);
                let style = document.getElementById('ankimon-sprite-visibility');
                if (!style) {{
                    style = document.createElement('style');
                    style.id = 'ankimon-sprite-visibility';
                    document.head.appendChild(style);
                }}
                style.textContent = show ? '' : `
                    img[src*=".png"], img[src*=".gif"] {{ visibility: hidden !important; }}
                    [style*=".png"], [style*=".gif"] {{ background-image: none !important; }}
                `;
            }})()
        """
        self.webview.page().runJavaScript(source)

    def showEvent(self, event):
        # Refresh the push when the window becomes visible again — or try the
        # page once more when it never loaded.
        if self._page_loaded:
            self.push_chart_data()
        else:
            self._retry_load()
        super().showEvent(event)


# ---------------------------------------------------------------------------
# The original chart windows, moved unchanged from gui_entities.py. Same lazy
# initUI-on-show, same shipped addon_files HTML assets.
# ---------------------------------------------------------------------------


class TableWidget(QWidget):
    def __init__(self):
        super().__init__()
        set_window_icon(self)
        self.initialized = False

    def initUI(self):
        self.setWindowTitle("Pokémon Type Effectiveness Table")
        self.setGeometry(100, 100, 800, 600)

        # Create a label and set HTML content
        label = QLabel()
        html_content = read_html_file(f"{eff_chart_html_path}")
        label.setText(html_content)
        label.setWordWrap(True)
        label.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)
        label.setStyleSheet("background-color: rgb(44,44,44); padding: 10px;")

        # Create a scroll area
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setStyleSheet("background-color: rgb(44,44,44); border: none;")

        # Container widget for the label
        container = QWidget()
        container_layout = QVBoxLayout()
        container_layout.addWidget(label)
        container.setLayout(container_layout)

        scroll_area.setWidget(container)

        # Main layout
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(scroll_area)
        self.setLayout(layout)
        self.initialized = True

    def show_eff_chart(self):
        if not self.initialized:
            self.initUI()
        self.show()


class IDTableWidget(QWidget):
    def __init__(self):
        super().__init__()
        set_window_icon(self)
        self.initialized = False

    def initUI(self):
        self.setWindowTitle("Pokémon - Generations and ID")
        self.setGeometry(100, 100, 800, 600)

        # Create a label and set HTML content
        label = QLabel()
        html_content = read_html_file(f"{table_gen_id_html_path}")
        label.setText(html_content)
        label.setWordWrap(True)
        label.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)
        label.setStyleSheet("background-color: rgb(44,44,44); padding: 10px;")

        # Create a scroll area
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setStyleSheet("background-color: rgb(44,44,44); border: none;")

        # Container widget for the label
        container = QWidget()
        container_layout = QVBoxLayout()
        container_layout.addWidget(label)
        container.setLayout(container_layout)

        scroll_area.setWidget(container)

        # Main layout
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(scroll_area)
        self.setLayout(layout)
        self.initialized = True

    def show_gen_chart(self):
        if not self.initialized:
            self.initUI()
        self.show()


class NatureTableWidget(QWidget):
    def __init__(self):
        super().__init__()
        set_window_icon(self)
        self.initialized = False

    def initUI(self):
        self.setWindowTitle("Pokémon Nature Chart")
        self.setGeometry(100, 100, 650, 500)

        # Create a label and set HTML content
        label = QLabel()
        html_content = read_html_file(f"{nature_chart_html_path}")
        label.setText(html_content)
        label.setWordWrap(True)
        label.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)
        label.setStyleSheet("background-color: rgb(44,44,44); padding: 10px;")

        # Create a scroll area
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setStyleSheet("background-color: rgb(44,44,44); border: none;")

        # Container widget for the label
        container = QWidget()
        container_layout = QVBoxLayout()
        container_layout.addWidget(label)
        container.setLayout(container_layout)

        scroll_area.setWidget(container)

        # Main layout
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(scroll_area)
        self.setLayout(layout)
        self.initialized = True

    def show_nature_chart(self):
        if not self.initialized:
            self.initUI()
        self.show()
