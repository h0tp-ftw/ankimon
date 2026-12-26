from PyQt6.QtGui import QIcon, QDesktopServices, QKeySequence, QShortcut
from PyQt6.QtWidgets import QVBoxLayout, QTextBrowser
from PyQt6.QtCore import QFile, QIODevice, Qt, QUrl, QObject, pyqtSlot
from aqt.qt import QDialog, QWebEngineScript
from aqt.theme import theme_manager
from aqt.utils import showWarning, QWebEngineSettings, QWebEnginePage, QWebEngineView
from PyQt6.QtWebChannel import QWebChannel  # Add this import

from ..ankimon_items_web import web_theme
from .. import older_anki
from ..background_ops import run_query
from ..resources import icon_path, addon_dir
from ..services import services
from ..utils import read_local_file, read_github_file, write_local_file

GUIDE_URL = "https://raw.githubusercontent.com/h0tp-ftw/ankimon/refs/heads/main/assets/HelpInfos/HelpInfos.html"
GUIDE_COPY = addon_dir / "HelpInfos.html"
FIRST_STEPS_URL = "https://github.com/h0tp-ftw/ankimon/blob/main/docs/HowToStart.md"

LOADING_TEXT = "<p>Downloading the guide…</p>"
FAILED_TEXT = f"""
<p>The guide could not be downloaded.</p>
<p>Check your internet connection and open the guide again.
<a class="px-link out" href="{FIRST_STEPS_URL}">Read the first steps on GitHub</a></p>
"""

class ExternalLinkWebEnginePage(QWebEnginePage):
    def acceptNavigationRequest(self, url, nav_type, isMainFrame):
        if nav_type == QWebEnginePage.NavigationType.NavigationTypeLinkClicked:
            QDesktopServices.openUrl(url)
            return False
        return super().acceptNavigationRequest(url, nav_type, isMainFrame)

    def createWindow(self, _type):
        # This catches target="_blank" and window.open
        class DummyPage(QWebEnginePage):
            def acceptNavigationRequest(self, url, nav_type, isMainFrame):
                QDesktopServices.openUrl(url)
                return False
        return DummyPage(self.parent())

class Bridge(QObject):
    def __init__(self, dialog, parent=None):
        super().__init__(parent)
        self.dialog = dialog

    @pyqtSlot()
    def closeDialog(self):
        if self.dialog:
            self.dialog.close()

class HelpWindow(QDialog):
    """
    Modern Ankimon Help Guide window that displays interactive HTML content.
    Features:
    - Uses QWebEngineView when available for full browser capabilities
    - Falls back to QTextEdit when WebEngine isn't available
    - Shows the local copy and downloads the current one from GitHub meanwhile
    - Supports direct loading of remote images
    - Interactive page navigation within the HTML
    - All links (including target="_blank" and JS window.open) open in external browser
    """
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Ankimon Guide")
        self.setWindowIcon(QIcon(str(icon_path)))
        self.setGeometry(100, 100, 1000, 700)

        # Check for QWebEngineView availability
        try:
            from PyQt6.QtWebEngineWidgets import QWebEngineView
            self.use_web_engine = True
        except ImportError:
            self.use_web_engine = False

        # Create layout
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        if self.use_web_engine:
            self._setup_web_engine_view(layout)
        else:
            self._setup_text_edit_view(layout)

        self.setLayout(layout)

        # The page has the keyboard, so the dialog itself never sees this key.
        QShortcut(QKeySequence("Esc"), self, activated=self.reject)

        # Load and display content
        self.closed = False
        self.guide = read_local_file(GUIDE_COPY)
        if self.guide:
            self._show_guide()
        else:
            self._show_text(LOADING_TEXT)
        run_query(
            lambda: read_github_file(GUIDE_URL),
            self._on_downloaded,
            self._on_download_failed,
        )

    def done(self, result):
        """Runs however the window is closed. A late download then leaves it alone."""
        self.closed = True
        super().done(result)

    def _setup_web_engine_view(self, layout):
        from PyQt6.QtWebEngineWidgets import QWebEngineView

        self.web_view = QWebEngineView()
        # Set our custom page that opens links externally
        self.web_view.setPage(ExternalLinkWebEnginePage(self.web_view))

        settings = self.web_view.settings()
        settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.AutoLoadImages, True)

        # Set up QWebChannel for JavaScript to Python communication
        self.channel = QWebChannel(self.web_view)
        self.bridge = Bridge(self)
        self.channel.registerObject('bridge', self.bridge)
        self.web_view.page().setWebChannel(self.channel)

        # Skip Tour and Finish need this file. From Qt 6.12 on, the guide can't load
        # it itself, because its address is an https one.
        source = QFile(":/qtwebchannel/qwebchannel.js")
        source.open(QIODevice.OpenModeFlag.ReadOnly)
        script = QWebEngineScript()
        script.setSourceCode(bytes(source.readAll()).decode())
        script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
        script.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
        self.web_view.page().scripts().insert(script)
        older_anki.fix_pages(self.web_view.page())

        layout.addWidget(self.web_view)

    def _setup_text_edit_view(self, layout):
        """Fallback to QTextEdit when QWebEngineView isn't available"""
        self.text_edit = QTextBrowser()
        self.text_edit.setOpenExternalLinks(True)
        self.text_edit.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self.text_edit.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        layout.addWidget(self.text_edit)

    def _show_html(self, html_content, base_url):
        if self.use_web_engine:
            self.web_view.setHtml(html_content, base_url)
            return

        # Display with warning about limited functionality
        limited_warning = """
        <div style="background-color: #ffcc00; color: black; padding: 10px; margin-bottom: 15px; border-radius: 5px;">
            <strong>Note:</strong> For the best experience, install PyQt6-WebEngine package.
            Some features like page navigation and images may not work correctly in this view.
        </div>
        """
        self.text_edit.setHtml(limited_warning + html_content)

    def _show_guide(self):
        self._show_html(self.guide, QUrl(GUIDE_URL))

    def _show_text(self, text):
        """Show a short text instead of the guide, in the look of the other screens."""
        choice = services.settings.get("gui.web_theme", web_theme.MATCH_ANKI)
        theme = web_theme.resolve_theme(choice, theme_manager.night_mode)
        self._show_html(
            f"""<!DOCTYPE html>
            <html lang="en" data-theme="{theme}">
            <head><link rel="stylesheet" href="pixel-ui.css"></head>
            <body class="pixel-ui" style="margin: 0; padding: 22px; height: 100vh;
                display: grid; place-items: center; background: var(--bg-dark)">
            <div class="px-box px-dialogue" role="status"><div>{text}</div></div>
            </body>
            </html>""",
            QUrl.fromLocalFile(str(addon_dir / "web" / "help.html")),
        )

    def _on_downloaded(self, guide):
        """Show the current guide, unless the player already reads the same text."""
        if guide and guide != self.guide:
            self.guide = guide
            if not self.closed:
                self._show_guide()
            write_local_file(GUIDE_COPY, guide)
        elif not self.guide and not self.closed:
            self._show_text(FAILED_TEXT)

    def _on_download_failed(self, error):
        services.logger.log("info", f"Could not download the Help Guide: {error}")
        self._on_downloaded(None)
