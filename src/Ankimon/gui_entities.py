import markdown
import json
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (
    QLabel,
    QVBoxLayout,
    QTextEdit,
    QCheckBox,
    QPushButton,
    QMessageBox,
    QWidget,
    QScrollArea,
    QGridLayout,
    QTextBrowser,
)
from aqt import mw
from aqt.qt import QDialog, qconnect
from aqt.utils import showWarning, showInfo, tooltip
from PyQt6.QtCore import Qt

from .resources import (
    icon_path,
    addon_dir,
    addon_ver,
    eff_chart_html_path,
    table_gen_id_html_path,
    nature_chart_html_path,
    mypokemon_path,
)
from .texts import terms_text, pokedex_html_template
from .utils import (
    read_local_file,
    read_github_file,
    compare_files,
    write_local_file,
    read_html_file,
)
from .pyobj.error_handler import show_warning_with_traceback
from .services import services
from .functions.gui_functions import set_window_icon
from .pyobj.animation import Animation


class MovieSplashLabel(QLabel):
    def __init__(self, gif_path, parent=None):
        super().__init__(parent)
        self.movie = Animation(gif_path, self)
        self.movie.jumpToFrame(0)
        self.setMovie(self.movie)
        self.movie.frameChanged.connect(self.repaint)

    def showEvent(self, event):
        # During widget/interpreter teardown the QMovie's underlying C++ object can
        # already be deleted when a show/hide event fires, which raises
        # "wrapped C/C++ object of type QMovie has been deleted" and aborts on
        # Anki shutdown. Guard both so a normal close is clean.
        try:
            self.movie.start()
        except RuntimeError:
            pass

    def hideEvent(self, event):
        try:
            self.movie.stop()
        except RuntimeError:
            pass


class UpdateNotificationWindow(QDialog):
    """Custom Dialog class with enhanced features."""

    def __init__(self, content, is_markdown=False):
        super().__init__()
        self.setWindowTitle("Ankimon Notifications")
        self.setGeometry(100, 100, 600, 400)

        layout = QVBoxLayout()
        self.text_browser = QTextBrowser()
        self.text_browser.setOpenExternalLinks(True)  # Enable clickable links
        self.text_browser.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOn
        )
        self.text_browser.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )

        # If content is markdown, convert to HTML
        if is_markdown:
            import markdown

            html_content = markdown.markdown(content)
        else:
            html_content = content

        self.text_browser.setHtml(html_content)
        layout.addWidget(self.text_browser)
        self.setWindowIcon(QIcon(str(icon_path)))
        self.setLayout(layout)

    def open(self):
        self.exec()


class AgreementDialog(QDialog):
    def __init__(self):
        super().__init__()
        set_window_icon(self)
        self.setWindowTitle("Ankimon")

        # Setup the dialog layout
        layout = QVBoxLayout()
        # Add a label with the warning message
        title = QLabel(
            """Please agree to the terms before downloading the information:"""
        )
        subtitle = QLabel("""Terms and Conditions Clause""")
        terms = QLabel(terms_text)
        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addWidget(terms)
        # Ensure the terms QLabel is readable and scrolls if necessary
        terms.setWordWrap(True)
        terms.setAlignment(Qt.AlignmentFlag.AlignLeft)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        # Add a checkbox for the user to agree to the terms
        self.checkbox = QCheckBox("I agree to the above named terms.")
        layout.addWidget(self.checkbox)

        # Add a button to proceed
        proceed_button = QPushButton("Proceed")
        proceed_button.clicked.connect(self.on_proceed_clicked)
        layout.addWidget(proceed_button)

        self.setLayout(layout)

    def on_proceed_clicked(self):
        if self.checkbox.isChecked():
            self.accept()  # Close the dialog and return success
        else:
            QMessageBox.warning(
                self, "Agreement Required", "You must agree to the terms to proceed."
            )


class Version_Dialog(QDialog):
    """Show the installed version even before the first changelog download."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"Ankimon {addon_ver}")
        self.setGeometry(100, 100, 600, 400)
        layout = QVBoxLayout()
        self.text_browser = QTextBrowser()
        self.text_browser.setOpenExternalLinks(True)  # Enable clickable links
        self.text_browser.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOn
        )
        self.text_browser.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        layout.addWidget(self.text_browser)
        self.setWindowIcon(QIcon(str(icon_path)))
        self.setLayout(layout)
        self.loaded = False

    def open(self):
        if not self.loaded:
            self.local_file_path = addon_dir / "updateinfos.md"
            self.local_content = read_local_file(self.local_file_path) or ""
            if self.local_content.strip():
                self.html_content = markdown.markdown(self.local_content)
                self.text_browser.setHtml(self.html_content)
                self.loaded = True
            else:
                # Retry on the next open if the background fetch was still running.
                self.text_browser.setHtml(
                    f"<p>Ankimon {addon_ver}</p>"
                    "<p>No release notes downloaded yet. "
                    '<a href="https://github.com/h0tp-ftw/ankimon/releases">'
                    "Read them on GitHub</a></p>"
                )
        self.exec()


class License(QWidget):
    def __init__(self):
        super().__init__()
        set_window_icon(self)
        self.initialized = False

    def initUI(self):
        self.setWindowTitle("Ankimon License")

        # Create a label and set HTML content
        label = QLabel()
        html_content = self.read_html_file(
            f"{addon_dir}/license.html"
        )  # Replace with the path to your HTML file
        # Create a QScrollArea to enable scrolling
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)

        # Create a layout for the scroll area using QGridLayout
        scroll_layout = QGridLayout()

        # Create a widget to hold the layout
        container = QWidget()

        label.setText(html_content)  # 'html_table' contains the HTML table string
        label.setWordWrap(True)

        # layout = QVBoxLayout()
        scroll_layout.addWidget(label)
        # Set the widget for the scroll area
        scroll_area.setWidget(container)

        # Set the layout for the container
        container.setLayout(scroll_layout)

        # Set the widget for the scroll area
        scroll_area.setWidget(container)

        # Add the scroll area to the dialog
        window_layout = QVBoxLayout()
        window_layout.addWidget(scroll_area)
        self.setLayout(window_layout)
        self.initialized = True

    def read_html_file(self, file_path):
        """Reads an HTML file and returns its content as a string."""
        with open(file_path, "r", encoding="utf-8") as file:
            return file.read()

    def show_window(self):
        if not self.initialized:
            self.initUI()
        self.show()


class Credits(QWidget):
    def __init__(self):
        super().__init__()
        set_window_icon(self)
        self.initialized = False

    def initUI(self):
        self.setWindowTitle("Ankimon Credits")

        # Create a label and set HTML content
        label = QLabel()
        html_content = self.read_html_file(
            f"{addon_dir}/credits.html"
        )  # Replace with the path to your HTML file
        # Create a QScrollArea to enable scrolling
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)

        # Create a layout for the scroll area using QGridLayout
        scroll_layout = QGridLayout()

        # Create a widget to hold the layout
        container = QWidget()

        label.setText(html_content)  # 'html_table' contains the HTML table string
        label.setWordWrap(True)

        # layout = QVBoxLayout()
        scroll_layout.addWidget(label)
        # Set the widget for the scroll area
        scroll_area.setWidget(container)

        # Set the layout for the container
        container.setLayout(scroll_layout)

        # Set the widget for the scroll area
        scroll_area.setWidget(container)

        # Add the scroll area to the dialog
        window_layout = QVBoxLayout()
        window_layout.addWidget(scroll_area)
        self.setLayout(window_layout)
        self.initialized = True

    def read_html_file(self, file_path):
        """Reads an HTML file and returns its content as a string."""
        with open(file_path, "r", encoding="utf-8") as file:
            return file.read()

    def show_window(self):
        if not self.initialized:
            self.initUI()
        self.show()


class HelpWindow(QDialog):
    def __init__(self, online_connectivity):
        super().__init__()
        html_content = " "
        help_local_file_path = addon_dir / "HelpInfos.html"
        try:
            if online_connectivity != False:
                # URL of the file on GitHub
                help_local_file_path = addon_dir / "HelpInfos.html"
                help_github_url = "https://raw.githubusercontent.com/Unlucky-Life/ankimon/main/src/Ankimon/HelpInfos.html"
                # Path to the local file
                local_content = read_local_file(help_local_file_path)
                # Read content from GitHub
                github_content = read_github_file(help_github_url)
                if local_content is not None and compare_files(
                    local_content, github_content
                ):
                    html_content = github_content
                else:
                    # Download new content from GitHub
                    if github_content is not None:
                        # Write new content to the local file
                        write_local_file(help_local_file_path, github_content)
                        html_content = github_content
                    elif local_content is not None:
                        # GitHub unreachable — fall back to the cached local copy
                        html_content = local_content
            else:
                help_local_file_path = addon_dir / "HelpInfos.html"
                local_content = read_local_file(help_local_file_path)
                html_content = local_content
        except Exception as e:
            show_warning_with_traceback(
                parent=mw,
                exception=e,
                message="Failed to retrieve Ankimon HelpGuide from GitHub.",
            )
            local_content = read_local_file(help_local_file_path)
            html_content = local_content
        self.setWindowTitle("Ankimon HelpGuide")
        self.setGeometry(100, 100, 600, 400)

        layout = QVBoxLayout()
        self.text_edit = QTextEdit()
        self.text_edit.setReadOnly(True)
        self.text_edit.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self.text_edit.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.text_edit.setHtml(html_content)
        layout.addWidget(self.text_edit)
        self.setWindowIcon(QIcon(str(icon_path)))
        self.setLayout(layout)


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


class Pokedex_Widget(QWidget):
    def __init__(self):
        super().__init__()
        set_window_icon(self)
        self.read_poke_coll()
        self.initUI()

    def read_poke_coll(self):
        db = services.db
        self.available_pokedex_ids = db.get_all_pokemon_ids()

    def initUI(self):
        self.setWindowTitle("Pokédex")

        # Create a label and set HTML content
        label = QLabel()
        # Use the already fetched set of existing ids
        # (self.available_pokedex_ids is fetched in read_poke_coll)

        # Now we generate the HTML rows for each Pokémon in the range 1-898, graying out those not in the JSON file
        table_rows = [
            self.generate_table_row(i, i not in self.available_pokedex_ids)
            for i in range(1, 899)
        ]

        # Combine the HTML template with the generated rows
        html_content = pokedex_html_template.replace(
            "<!-- Table Rows Will Go Here -->", "".join(table_rows)
        )

        # html_content = self.read_html_file(f"{pokedex_html_path}")  # Replace with the path to your HTML file
        label.setText(html_content)  # 'html_table' contains the HTML table string
        label.setWordWrap(True)

        # Layout
        layout = QVBoxLayout()
        layout.addWidget(label)
        self.setLayout(layout)

    # Helper function to generate table rows
    def generate_table_row(self, pokedex_number, is_gray):
        name = f"Pokemon #{pokedex_number}"  # Placeholder, actual name should be fetched from a database or API
        image_class = "pokemon-gray" if is_gray else ""
        return f'''
        <tr>
            <td>{pokedex_number}</td>
            <td>{name}</td>
            <td><img src="{pokedex_number}.png" alt="{name}" class="pokemon-image {image_class}" /></td>
        </tr>
        '''

    def show_pokedex(self):
        self.read_poke_coll()
        self.show()


class CheckFiles(QDialog):
    def __init__(self):
        super().__init__()
        set_window_icon(self)
        self.setWindowTitle("Ankimon Files Checker")
        check_files_message = (
            "Some sprite files are missing.\n"
            "Open Ankimon → Tools → Download Resources, then restart Anki "
            "when the download finishes."
        )

        # Create a QLabel instance
        self.label = QLabel(f"{check_files_message}", self)

        # Create a QVBoxLayout instance
        self.layout = QVBoxLayout()

        # Add the QLabel to the layout
        self.layout.addWidget(self.label)

        # Set the dialog's layout
        self.setLayout(self.layout)
