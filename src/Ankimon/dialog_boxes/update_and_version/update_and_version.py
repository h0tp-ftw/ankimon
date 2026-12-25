"""The update windows, on one pixel-UI web page.

Three small windows live here:

* :class:`UpdateWindow` — the update prompt for a new release (release
  channels) or new commits (branch installs), shown with its release notes or
  the pending commit feed. Like the sprite updater's dialog, the progress bar
  waits at the bottom of the SAME window: Update Now hides the actions and
  runs the download and installation right there. No second window.
* :class:`UpdateNotificationWindow` — the release-notes popup for the version
  that just changed (:mod:`Ankimon.changelog`).
* :class:`Version_Dialog` — Help → Version & Release Notes.

Everything a person looks at uses the Ankimon pixel UI: the page is
``update_and_version.html`` + ``update_and_version.css`` + ``update_and_version.js``
in this folder, driven through a private web channel bridge
(:class:`UpdateAndVersionBridge`). Python owns the flow and pushes the state
in; the page only reports clicks.

The window *mechanisms* are unchanged from their Qt-dialog days: the QueryOp
download/install flow with its 0-40% download / 40-100% install scaling, the
weekly snooze on either prompt, the sound pause/resume around an install,
stamping Anki's meta.json from the main thread only, and the translated
release-prompt labels. The QtWebEngine import happens in the window
constructors, so importing this module never boots the web engine (and stays
possible where PyQt6-WebEngine is not installed).

The legacy :class:`UpdateDialog` (the tabbed manager window that the Update
Manager web screen replaced) also lives here, untouched.
"""

import json
import re
import time
from html import escape as _escape
from html.parser import HTMLParser
from pathlib import Path

from aqt import mw
from aqt.operations import QueryOp
from PyQt6.QtCore import QObject, QUrl, pyqtSlot
from PyQt6.QtGui import QColor, QDesktopServices

from aqt.qt import (
    Qt,
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QComboBox,
    QProgressBar,
    QTabWidget,
    QWidget,
    QMessageBox,
    QGroupBox,
    QFrame,
    QSizePolicy,
    QSpacerItem,
    QTextBrowser,
    QCheckBox,
)

from aqt.theme import theme_manager

try:
    from aqt.qt import QIcon
except ImportError:
    from PyQt6.QtGui import QIcon

from ...pyobj.update_manager import (
    fetch_releases,
    fetch_tags,
    fetch_branches,
    fetch_open_prs,
    apply_update,
    is_git_clone,
    get_git_checkout_info,
    git_checkout_source,
    _download_zip_to_temp,
    _download_branch_zip,
    _download_pr_zip,
    read_update_state,
    fetch_branch_sha,
    published_at_for_tag,
    stamp_addon_mod,
    pause_sounds_for_update,
    resume_sounds_after_update,
)

from ... import update_notice
from ...resources import addon_ver, addon_dir, IS_EXPERIMENTAL_BUILD
from ...services import services
from ...ankimon_items_web import web_theme
from ...utils import is_alive, read_local_file

try:
    from ...resources import icon_path
except ImportError:
    icon_path = None

from ...functions.gui_functions import set_window_icon

_PAGE_DIR = Path(__file__).resolve().parent
_PAGE_URL = _PAGE_DIR / "update_and_version.html"


def _start_query_op(parent, op, success, failure):
    try:
        QueryOp(parent=parent, op=op, success=success).failure(
            failure
        ).without_collection().run_in_background()
    except Exception as exc:
        # Submission happens on the Qt thread, so synchronous failures can use
        # the same UI-safe cleanup callback as background worker failures.
        failure(exc)


def _format_inline(text: str) -> str:
    """
    Apply inline formatting (bold, italic, strikethrough) to text.
    """

    text = re.sub(r"\*\*(.*?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"\*(.*?)\*", r"<i>\1</i>", text)
    text = re.sub(r"~~(.*?)~~", r"<s>\1</s>", text)

    return text


def markdown_to_html(text: str) -> str:
    """
    Convert basic Markdown to clean HTML for display in the update windows.
    Preserves all line breaks from the original text while cleaning formatting.
    Makes all links clickable - both [text](url) format and plain URLs.
    Truncates content right before the "Download:" line (handles bold formatting).
    """
    if not text:
        return ""

    text = _escape(text)

    # Look for patterns like "Download:", "**Download:**", "**Download**:", etc.
    download_match = re.search(
        r"(?im)^\s*(?:\*{1,3})?Download(?:\*{1,3})?:",
        text,
    )
    if download_match:
        text = text[: download_match.start()]
        text = text.rstrip()

    # Keep generated links opaque until all Markdown formatting is complete.
    # Input (including URL quotes and ampersands) has already been escaped once.
    links = []
    link_prefix = "\x00ankimon-link:"
    while link_prefix in text:
        link_prefix += ":"

    def store_link(url, label):
        token = f"{link_prefix}{len(links)}\x00"
        links.append(f'<a href="{url}">{label}</a>')
        return token

    def fix_markdown_link(match):
        """
        Handle Markdown links: [text](url) - convert to HTML links
        """
        text_content = match.group(1)
        url = match.group(2)
        # Only allow http/https schemes for security
        if not re.match(r"https?://", url, re.IGNORECASE):
            return match.group(0)
        return store_link(url, _format_inline(text_content))

    text = re.sub(r"\[(.*?)\]\((.*?)\)", fix_markdown_link, text)

    def fix_plain_url(match):
        """
        Handle plain URLs - convert to clickable links
        """
        url = match.group(0)
        if not re.match(r"https?://", url, re.IGNORECASE):
            return url
        return store_link(url, url)

    # Markdown links are placeholders, so plain URL matching cannot relink them.
    url_pattern = r'https?://[^\s<>"\'()\x00]+'
    text = re.sub(url_pattern, fix_plain_url, text)

    lines = text.split("\n")
    processed_lines = []

    for line in lines:
        stripped = line.rstrip()

        if not stripped:
            processed_lines.append("")
            continue

        # Headers
        if re.match(r"^###\s+", stripped):
            content = re.sub(r"^###\s+", "", stripped)
            processed_lines.append(f"<b>{_format_inline(content)}</b>")
            continue
        elif re.match(r"^##\s+", stripped):
            content = re.sub(r"^##\s+", "", stripped)
            processed_lines.append(f"<b>{_format_inline(content)}</b>")
            continue
        elif re.match(r"^#\s+", stripped):
            content = re.sub(r"^#\s+", "", stripped)
            processed_lines.append(f"<b>{_format_inline(content)}</b>")
            continue

        # Horizontal rules
        if stripped in ["---", "___", "***"]:
            # var(--line-soft) reads the palette of the web page the notes
            # render in; the literal was tuned for the old QTextBrowser.
            processed_lines.append(
                '<hr style="border: none; border-top: 2px solid var(--line-soft, #2a3543); margin: 4px 0;">'
            )
            continue

        # Bullet points
        bullet_match = re.match(r"^[-*•]\s+(.*)$", stripped)
        if bullet_match:
            content = bullet_match.group(1)
            # Apply inline formatting to bullet content
            content = _format_inline(content)
            # Bold any "feat:" or "fix:" labels
            content = re.sub(
                r"(feat\([^)]*\)|fix\([^)]*\)|add\([^)]*\)|update\([^)]*\)):",
                r"<b>\1:</b>",
                content,
            )
            processed_lines.append(f"• {content}")
            continue

        # Regular text
        line_text = _format_inline(stripped)

        processed_lines.append(line_text)

    html = "\n".join(processed_lines)

    lines = html.split("\n")
    collapsed_lines = []
    prev_empty = False
    for line in lines:
        if line == "":
            if not prev_empty:
                collapsed_lines.append("")
                prev_empty = True
        else:
            collapsed_lines.append(line)
            prev_empty = False
    html = "\n".join(collapsed_lines)

    html = html.replace("\n\n", "<br><br>")
    html = html.replace("\n", "<br>")

    # Clean up excessive breaks - maximum of two consecutive <br> tags
    html = re.sub(r"(<br>){3,}", "<br><br>", html)

    def add_link_style(match):
        """
        Add styles to all links in the HTML - but only if they don't already have styles
        """
        href = match.group(1)
        text_content = match.group(2)
        # Check if style already exists
        if "style=" in match.group(0):
            return match.group(0)
        # var(--value) reads the page palette (the pixel UI) instead of the
        # hard-coded blue the QTextBrowser needed.
        return f'<a href="{href}" style="color: var(--value, #1A73E8); text-decoration: none;">{text_content}</a>'

    for index, link in enumerate(links):
        html = html.replace(f"{link_prefix}{index}\x00", link)
    html = re.sub(r'<a href="(.*?)">(.*?)</a>', add_link_style, html)

    return html


def _resolve_theme():
    """The palette for the update page: the saved web theme, or Anki's."""
    settings = getattr(services, "settings", None)
    choice = (
        settings.get("gui.web_theme", web_theme.MATCH_ANKI)
        if settings is not None
        else web_theme.MATCH_ANKI
    )
    return web_theme.resolve_theme(choice, theme_manager.night_mode)


def _webengine_ready():
    """True when a web view can be built right now.

    Anki imports QtWebEngine before its application exists, so production is
    always ready. A process that created its application without QtWebEngine
    (some headless harness scenarios) can never import it afterwards; asking
    here turns that hard failure into the plain-text fallback below.
    """
    try:
        from PyQt6.QtWebEngineWidgets import QWebEngineView  # noqa: F401

        return True
    except Exception:
        return False


class _NotesSanitizer(HTMLParser):
    """Rebuild note HTML from an allowlist: structure and https links only.

    The notes are release-page text shown in a script-enabled view, so every
    attribute (event handlers, inline styles) and every executable or foreign
    element goes. The page's own stylesheet provides the looks, and the page
    only opens a link on a click of it.
    """

    ALLOWED = frozenset(
        {
            "h1",
            "h2",
            "h3",
            "h4",
            "h5",
            "h6",
            "p",
            "br",
            "hr",
            "b",
            "strong",
            "i",
            "em",
            "s",
            "u",
            "code",
            "pre",
            "ul",
            "ol",
            "li",
            "blockquote",
            "a",
            "span",
            "table",
            "thead",
            "tbody",
            "tr",
            "td",
            "th",
        }
    )
    DROPPED_WITH_CONTENT = frozenset(
        {
            "script",
            "style",
            "iframe",
            "object",
            "embed",
            "noscript",
            "svg",
            "math",
            "form",
            "input",
            "button",
            "textarea",
            "select",
            "option",
            "video",
            "audio",
            "canvas",
            "template",
            "frame",
            "frameset",
        }
    )

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out = []
        self._skips = 0
        self._open = []

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag in self.DROPPED_WITH_CONTENT:
            self._skips += 1
            return
        if self._skips:
            return
        if tag in ("br", "hr"):
            self.out.append(f"<{tag}>")
            return
        if tag not in self.ALLOWED:
            return  # Drop the tag; its text stays.
        if tag == "a":
            href = next(
                (value for name, value in attrs if name.lower() == "href"), None
            )
            if isinstance(href, str) and href.lower().startswith("https://"):
                self.out.append(f'<a href="{_escape(href, quote=True)}">')
            else:
                self.out.append("<a>")
            self._open.append(tag)
            return
        self.out.append(f"<{tag}>")
        self._open.append(tag)

    def handle_startendtag(self, tag, attrs):
        tag = tag.lower()
        if tag in self.DROPPED_WITH_CONTENT:
            return  # Self-closing dropped tags hold no content.
        if tag in ("br", "hr"):
            self.out.append(f"<{tag}>")

    def handle_endtag(self, tag):
        tag = tag.lower()
        if self._skips:
            if tag in self.DROPPED_WITH_CONTENT:
                self._skips -= 1
            return
        if tag in self._open:
            # Close back over anything left open inside, keeping the output
            # well formed for the page.
            while self._open:
                open_tag = self._open.pop()
                self.out.append(f"</{open_tag}>")
                if open_tag == tag:
                    break

    def handle_data(self, data):
        if not self._skips and data:
            self.out.append(_escape(data))

    def result(self):
        while self._open:
            self.out.append(f"</{self._open.pop()}>")
        return "".join(self.out)


def _sanitize_notes_html(html_content):
    """Strip the notes a publisher controls down to inert, well-formed HTML."""
    if not html_content:
        return ""
    sanitizer = _NotesSanitizer()
    sanitizer.feed(html_content)
    sanitizer.close()
    return sanitizer.result()


class _PlainTextNotesWindow(QDialog):
    """Release notes as inert text, for when the web page can't render.

    The same shape as the plain dialog these windows replaced, so every
    environment that could show the old notice still gets it.
    """

    def __init__(self, title, html_content):
        super().__init__()
        set_window_icon(self)
        self.setWindowTitle(title)
        self.resize(600, 400)
        layout = QVBoxLayout(self)
        browser = QTextBrowser()
        browser.setOpenExternalLinks(True)
        browser.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        browser.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        browser.setHtml(html_content or "")
        layout.addWidget(browser)


def _make_console_page(profile, parent=None):
    """A QWebEnginePage that forwards the page's console to Ankimon's logger.

    Defined in a factory because QtWebEngine classes can only be subclassed
    once their module has been imported, which this add-on does lazily.
    """
    from PyQt6.QtWebEngineCore import QWebEnginePage

    class _UpdateWebPage(QWebEnginePage):
        def javaScriptConsoleMessage(self, level, message, line, source):
            logger = services.logger
            if logger is None:
                return
            try:
                if (
                    level
                    == QWebEnginePage.JavaScriptConsoleMessageLevel.InfoMessageLevel
                ):
                    severity = "info"
                elif (
                    level
                    == QWebEnginePage.JavaScriptConsoleMessageLevel.WarningMessageLevel
                ):
                    severity = "warning"
                else:
                    severity = "error"
                logger.log(severity, f"[JS:update] {message} ({source}:{line})")
            except Exception:
                pass

    return _UpdateWebPage(profile, parent)


class UpdateAndVersionBridge(QObject):
    """The page's side of the update windows: clicks out, nothing else.

    Python pushes every state change in (``window.showUpdatePrompt`` &
    friends); the page only reports what the player clicked and the snooze
    switch's state. Keeping the bridge this small keeps the page unable to
    start an update, read state, or close Anki on its own.
    """

    def __init__(self, window):
        super().__init__()
        self._window = window

    @pyqtSlot()
    def updateNow(self):
        self._window._on_update_now()

    @pyqtSlot()
    def later(self):
        self._window._on_later()

    @pyqtSlot()
    def closeClicked(self):
        self._window._on_close_clicked()

    @pyqtSlot(bool)
    def setSnooze(self, checked):
        self._window._snooze_checked = bool(checked)

    @pyqtSlot(str, result=bool)
    def openExternalLink(self, url):
        """Open a validated https link in the user's default browser.

        The page must not navigate away from the update window for outbound
        links (release notes carry release-page links), so it routes them
        through here instead.
        """
        target = QUrl(url)
        if (
            not target.isValid()
            or target.scheme().lower() != "https"
            or not target.host()
            or target.userName()
            or target.password()
        ):
            return False
        return bool(QDesktopServices.openUrl(target))


class _UpdateWebDialog(QDialog):
    """Shared host for the update web page: one isolated web view, one
    bridge, and the theme.

    The QtWebEngine imports happen HERE, in the constructor, so importing this
    module never boots the web engine — same laziness the shared web shell
    gets from its factory in singletons.py.
    """

    def __init__(self, parent=None):
        super().__init__(parent or mw)
        set_window_icon(self)

        from PyQt6.QtWebChannel import QWebChannel
        from PyQt6.QtWebEngineCore import QWebEngineProfile, QWebEngineScript
        from PyQt6.QtWebEngineWidgets import QWebEngineView

        self._page_ready = False
        self._page_failed = False
        self._queued_sends = []
        self._theme_subscribed = False

        # Isolated, private browser profile so Anki and other add-ons cannot
        # inject conflicting scripts or stylesheets into the update page.
        self._profile = QWebEngineProfile(self)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self._view = QWebEngineView()
        self._view.setPage(_make_console_page(self._profile, self._view))
        self._view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self._view.loadFinished.connect(self._on_load_finished)
        layout.addWidget(self._view)

        self._bridge = UpdateAndVersionBridge(self)
        channel = QWebChannel(self._view)
        channel.registerObject("updates", self._bridge)
        self._view.page().setWebChannel(channel)

        self._apply_theme()
        self._load_page()

    # ------------------------------------------------------------------
    # Theme (dark / light / match-Anki, live like the shared web shell)
    # ------------------------------------------------------------------
    def _apply_theme(self):
        theme = _resolve_theme()
        background = web_theme.WINDOW_BACKGROUND[theme]
        self.setStyleSheet(f"QDialog {{ background-color: {background}; }}")
        try:
            self._view.page().setBackgroundColor(QColor(background))
        except RuntimeError:
            pass
        self._inject_theme_script(web_theme.theme_script(theme))
        if self._page_ready:
            # Already loaded: the document-creation script only reaches the
            # next load, so the live page gets the palette right away too.
            self._view.page().runJavaScript(web_theme.theme_script(theme))

    def _inject_theme_script(self, source):
        from PyQt6.QtWebEngineCore import QWebEngineScript

        scripts = self._profile.scripts()
        for existing in scripts.find("ankimon-update-theme"):
            scripts.remove(existing)
        script = QWebEngineScript()
        script.setName("ankimon-update-theme")
        script.setSourceCode(source)
        script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
        script.setWorldId(QWebEngineScript.ScriptWorldId.ApplicationWorld)
        scripts.insert(script)

    def showEvent(self, event):
        super().showEvent(event)
        if not self._theme_subscribed:
            # Subscribe only while shown: these windows are transient, and a
            # handler left behind after exec() would outlive the window.
            from aqt import gui_hooks

            gui_hooks.theme_did_change.append(self._apply_theme)
            self._theme_subscribed = True

    def hideEvent(self, event):
        if self._theme_subscribed:
            from aqt import gui_hooks

            try:
                gui_hooks.theme_did_change.remove(self._apply_theme)
            except (ValueError, AttributeError):
                pass
            self._theme_subscribed = False
        super().hideEvent(event)

    # ------------------------------------------------------------------
    # Page plumbing
    # ------------------------------------------------------------------
    def _load_page(self):
        self._view.load(QUrl.fromLocalFile(_PAGE_URL.as_posix()))

    def _send(self, callback, payload):
        """Run a ``window.*`` handler on the page; queued until it has loaded."""
        if self._page_failed:
            # The page never rendered; a subclass's _on_page_failed already
            # showed the content another way. Nothing to deliver.
            return
        script = (
            f"if (typeof window[{json.dumps(callback)}] === 'function') "
            f"window[{json.dumps(callback)}]({json.dumps(payload)});"
        )
        if not self._page_ready:
            self._queued_sends.append(script)
            return
        self._run_script(script, callback)

    def _run_script(self, script, callback):
        try:
            self._view.page().runJavaScript(script)
        except Exception as error:
            logger = services.logger
            if logger is not None:
                logger.log(
                    "error",
                    f"Could not deliver update window event {callback}: {error}",
                )

    def _on_load_finished(self, ok):
        if not ok:
            self._page_failed = True
            self._on_page_failed()
            return
        self._page_ready = True
        queued, self._queued_sends = self._queued_sends, []
        for script in queued:
            self._run_script(script, "queued update window event")

    def _on_page_failed(self):
        """The page could not load. Subclasses deliver another way."""
        logger = services.logger
        if logger is not None:
            logger.log("error", "The update window page failed to load.")


class _WebLabel:
    """A label that lives on the page: setText pushes it over the bridge.

    The update flow's callbacks were written against Qt widgets; these small
    controllers keep them working unchanged against the web page (and keep
    the flow testable with plain fakes).
    """

    def __init__(self, window, callback):
        self._window = window
        self._callback = callback

    def setText(self, text):
        self._window._send(self._callback, {"text": text})


class _WebProgress:
    """The progress meter on the page."""

    def __init__(self, window):
        self._window = window
        self._value = 0

    def setValue(self, value):
        self._value = int(value)
        self._window._send("setUpdateProgress", {"percent": self._value})

    def value(self):
        return self._value


class _WebButton:
    """A button that lives on the page: text and enabled state are pushed."""

    def __init__(self, window, callback):
        self._window = window
        self._callback = callback
        self._text = ""
        self._enabled = True

    def setEnabled(self, enabled):
        self._enabled = bool(enabled)
        self._window._send(
            self._callback, {"text": self._text, "enabled": self._enabled}
        )

    def isEnabled(self):
        return self._enabled

    def setText(self, text):
        self._text = text
        self._window._send(
            self._callback, {"text": self._text, "enabled": self._enabled}
        )


class UpdateWindow(_UpdateWebDialog):
    """One window for an update prompt and its progress bar.

    It opens like the sprite updater's dialog: the release notes (or the
    pending commit feed) with the snooze switch and the actions, while the
    progress bar waits hidden at the bottom of the same window. Update Now
    hands the install to the Update Manager, with its animation; this window
    runs the download itself only when that screen can't open. One window is
    reused for every pop-up — see ``_prompt_window``.
    """

    DOWNLOAD_PROGRESS_MAX = 40  # Download uses 0-40% of the total progress
    INSTALL_PROGRESS_START = 40  # Installation starts at 40%
    INSTALL_PROGRESS_MAX = 90  # Installation ends at 90%. New sprites are the rest.

    def __init__(
        self,
        branch_name: str,
        remote_sha: str,
        parent=None,
        release: dict = None,
        commits: list[dict] = None,
        channel: str = None,
        notes_html: str = "",
    ):
        super().__init__(parent)
        self.status_label = _WebLabel(self, "setUpdateStatus")
        self.progress_bar = _WebProgress(self)
        self.btn_close = _WebButton(self, "setCloseState")
        self._page_retried = False
        self._setup_prompt(
            branch_name, remote_sha, release, commits, channel, notes_html
        )

    def _setup_prompt(
        self,
        branch_name: str,
        remote_sha: str,
        release: dict = None,
        commits: list[dict] = None,
        channel: str = None,
        notes_html: str = "",
    ):
        """(Re)set everything a pop-up shows, so one window serves them all."""
        self.branch_name = branch_name
        self.remote_sha = remote_sha
        # When set (a fetch_releases dict with name/zipball_url), install that
        # release instead of a branch zip — lets the release channels reuse
        # this same download/apply/progress flow.
        self.release = release
        self.commits = list(commits) if commits else None
        self.channel = channel
        self._kind = "release" if release else "branch"
        self._notes_html = notes_html

        self._update_succeeded = False
        self._update_started = False
        self._snooze_checked = False
        self._notice_requested = False
        self._page_retried = False

        self.btn_close.setText("Close")
        self.btn_close.setEnabled(False)

        if self._kind == "release":
            self.setWindowTitle(
                services.translator.translate("release_update_available")
            )
            self.setMinimumWidth(550)
            self.setMinimumHeight(450)
            self.resize(560, 480)
        else:
            self.setWindowTitle("Ankimon Update Available")
            self.setMinimumWidth(460)
            if self.commits:
                self.resize(520, 420)
            else:
                self.resize(480, 300)

        self._send("showUpdatePrompt", self._prompt_payload())

    def _on_page_failed(self):
        """The page could not load: try once more, then say how to go on."""
        if not self._page_retried:
            self._page_retried = True
            self._page_failed = False
            self._load_page()
            return
        logger = services.logger
        if logger is not None:
            logger.log(
                "error",
                "The update prompt page failed to load twice; use "
                "Ankimon -> Help -> Check for Updates.",
            )
        # Close without the prompt's dismiss logic: a load failure is not a
        # decision to defer, so no snooze and no "check later" notice.
        super().reject()

    # ------------------------------------------------------------------
    # The prompt (phase one: what's new, snooze, Later / Update Now)
    # ------------------------------------------------------------------
    def _prompt_payload(self):
        if self._kind == "release":
            return self._release_payload()
        return self._branch_payload()

    def _release_payload(self):
        translate = services.translator.translate
        tag = self.release.get("name", "?")
        channel = self.channel or ""
        if channel.lower() in {"stable", "experimental"}:
            localized_channel = translate(f"release_channel_{channel.lower()}")
        else:
            localized_channel = channel
        title = translate(
            "release_prompt_title",
            channel=f"<b>{_escape(localized_channel)}</b>",
            tag=f"<b>{_escape(tag)}</b>",
        )
        return {
            "title_html": title,
            "intro_html": translate("release_data_preserved"),
            "notes_heading": translate("release_notes") if self._notes_html else "",
            "notes_html": self._notes_html,
            "snooze_label": translate("release_snooze_week"),
            "later_label": translate("release_later"),
            "update_label": translate("release_update_now"),
        }

    def _branch_payload(self):
        # Branch names may legally contain <, > and &; the page renders HTML.
        branch = _escape(self.branch_name)
        sha = (self.remote_sha or "")[:7]
        return {
            "title_html": f"Update Available for {branch}",
            "intro_html": (
                f"A new update is available for your local <b>{branch}</b> branch.<br>"
                f"Latest Commit: <code>{_escape(sha)}</code><br><br>"
                "Would you like to install the latest changes now?<br>"
                "Your Pokemon database, team, and settings will be preserved."
            ),
            "commits_heading": "What's New:" if self.commits else "",
            "commits": self.commits or [],
            "snooze_label": "Don't notify me for 1 week",
            "later_label": "Later",
            "update_label": "Update Now",
        }

    def _on_update_now(self):
        """Update Now: install in the Update Manager, with its animation.

        This window runs the download itself only when that screen can't open
        — the update may be exactly what repairs it."""
        if self._update_started:
            return
        if self._kind == "release":
            release = self.release
            _install_in_update_manager(
                "release",
                release["name"],
                release["name"],
                release,
                self._start_in_window,
            )
        else:
            _install_in_update_manager(
                "branch",
                self.branch_name,
                self.remote_sha,
                None,
                self._start_in_window,
            )
        if not self._update_started:
            # The Update Manager took it: close the prompt the way the old
            # dialog's accept() did. The started flag also ends the prompt's
            # dismiss logic if anything else closes the window later.
            self._update_started = True
            self.accept()

    def _start_in_window(self):
        """The fallback: this window turns into the progress window.

        The Update Manager hands back after a wait when its page never
        loaded, so show the window again if the prompt already closed."""
        self._update_started = True
        self.setWindowTitle("Updating Ankimon")
        self.status_label.setText(f"Preparing to update {self.branch_name}...")
        self._send("beginUpdatePhase", {})
        if not self.isVisible():
            self.show()
        self.start_update()

    def _on_later(self):
        self._notice_requested = True
        self.reject()

    def _persist_prompt_snooze(self):
        if self._snooze_checked:
            from ...pyobj.update_manager import set_update_skip_until

            set_update_skip_until(time.time() + 604800)
            update_notice.set_waiting("version", False)

    def _show_later_notice(self):
        if self._kind == "release":
            translate = services.translator.translate
            QMessageBox.information(
                mw,
                translate("release_later_title"),
                translate("release_later_body"),
            )
        else:
            QMessageBox.information(
                self,
                "Update Later",
                "No problem! You can always check for updates and install them "
                "later by going to Ankimon => Help => Check for Updates.",
            )

    def reject(self):
        if self._update_started:
            # Progress phase: nothing to defer anymore.
            super().reject()
            return
        # Prompt phase: a checked snooze applies when the update is deferred,
        # through any dismissal (Later, the title-bar X, Escape).
        self._persist_prompt_snooze()
        notice = self._notice_requested or self._kind == "branch"
        super().reject()
        if notice:
            self._show_later_notice()

    # ------------------------------------------------------------------
    # The update itself (moved unchanged from the old progress dialog)
    # ------------------------------------------------------------------
    def start_update(self):
        # Loaded before the install replaces the files they come from.
        from ...pyobj.sprite_updater import (
            refresh_sprites,
            update_sprites_with_version,
        )
        from ...pyobj.update_manager import (
            _download_branch_zip,
            _download_zip_to_temp,
            apply_update,
            stamp_addon_mod,
        )

        release = self.release
        if release:
            source_type, source_name, commit_sha = (
                "release",
                release["name"],
                release["name"],
            )
            download = lambda: _download_zip_to_temp(
                release["zipball_url"], progress_cb=self.on_progress
            )
        else:
            source_type, source_name, commit_sha = (
                "branch",
                self.branch_name,
                self.remote_sha,
            )
            download = lambda: _download_branch_zip(
                self.branch_name, progress_cb=self.on_progress
            )
        published_at = release.get("published_at") if release else None

        def bg(_col):
            zip_path = download()
            if not zip_path:
                return False, "Download failed. Check your internet connection.", None

            def status_update(msg):
                # Handle progress messages from the installation
                if msg.startswith("__PROGRESS__"):
                    # Catch only expected parsing errors; log diagnostics for malformed payloads
                    try:
                        _, progress_data = msg.split("__PROGRESS__", 1)
                        current, total = progress_data.split("|")
                        current = int(current)
                        total = int(total)
                        percent = int((current / total) * 100) if total > 0 else 0
                        mw.taskman.run_on_main(
                            lambda: self._on_install_progress(percent)
                        )
                    except (ValueError, TypeError) as e:
                        # Log the error but don't crash the update
                        print(
                            f"Ankimon Updater: Malformed progress message: {msg}, error: {e}"
                        )
                else:
                    # Regular status message
                    mw.taskman.run_on_main(lambda: self.status_label.setText(msg))

            result = apply_update(
                zip_path,
                source_type=source_type,
                source_name=source_name,
                commit_sha=commit_sha,
                published_at=published_at,
                status_cb=status_update,
            )
            sprites = None
            if result[0]:
                # Main thread, which is where meta.json has to be written — see the
                # matching note on the release/tag path. Not after the sprites: they
                # can take long, and Anki may close before they are done.
                mw.taskman.run_on_main(lambda: installed(result[2]))
                start = UpdateWindow.INSTALL_PROGRESS_MAX
                sprites = update_sprites_with_version(
                    lambda percent: mw.taskman.run_on_main(
                        lambda: self.progress_bar.setValue(
                            start + int(percent * (100 - start) / 100)
                        )
                    ),
                    status_update,
                )
            return *result, sprites

        def installed(pending_mod):
            if pending_mod:
                stamp_addon_mod(pending_mod)
            update_notice.set_waiting("version", False)

        def on_done(result):
            resume_sounds_after_update()
            try:
                success, msg, _pending_mod, sprites = result
            except Exception as exc:
                on_failed(exc)
                return
            if sprites is not None:
                refresh_sprites()
            if success and sprites is not False:
                update_notice.set_waiting("sprites", None)
            self._update_succeeded = bool(success)
            self.btn_close.setText("Close Anki" if success else "Close")
            self.btn_close.setEnabled(True)

            if success:
                self.status_label.setText(
                    "Update applied successfully! Close Anki, then reopen it "
                    "for the changes to take effect."
                    + (
                        " The sprites could not be updated. You can try again in "
                        "the Update Manager."
                        if sprites is False
                        else ""
                    )
                )
                self.progress_bar.setValue(100)
                QMessageBox.information(
                    self,
                    "Update Complete",
                    f"{msg}\n\nClick Close Anki, then reopen Anki for the changes to take effect.",
                )
            else:
                self.status_label.setText(f"Update failed: {msg}")
                self.progress_bar.setValue(0)
                QMessageBox.warning(self, "Update Failed", msg)

        def on_failed(exc):
            resume_sounds_after_update()
            self._update_succeeded = False
            self.btn_close.setText("Close")
            self.btn_close.setEnabled(True)
            self.status_label.setText(
                "Update stopped unexpectedly. Please check your connection and try again."
            )
            self.progress_bar.setValue(0)
            QMessageBox.warning(
                self,
                "Update Failed",
                f"The update stopped unexpectedly. Please try again.\n\n{exc}",
            )

        # Windows cannot remove a sound file the player still has open.
        pause_sounds_for_update()
        _start_query_op(self, bg, on_done, on_failed)

    def on_progress(self, current: int, total: int):
        """Handle download progress updates from _download_zip_to_temp.

        Scales download progress (0-100%) into the 0-40% range to reserve
        space for installation progress.
        """
        if total > 0:
            percent = int((current / total) * 100)
            scaled_percent = int((percent / 100) * self.DOWNLOAD_PROGRESS_MAX)
            mw.taskman.run_on_main(lambda: self.progress_bar.setValue(scaled_percent))

    def _on_install_progress(self, percent: int):
        """Handle installation progress updates from apply_update.

        Scales manager progress (0-100%) into the 40-100% range so that
        the progress bar only reaches 100% when the manager reports 100%
        completion. Only updates the progress bar if the new value is
        higher than the current value, ensuring the bar never moves backwards.
        """
        if percent < 0:
            scaled_percent = self.INSTALL_PROGRESS_START
        elif percent >= 100:
            scaled_percent = self.INSTALL_PROGRESS_MAX
        else:
            scaled_percent = self.INSTALL_PROGRESS_START + int(
                (percent / 100)
                * (self.INSTALL_PROGRESS_MAX - self.INSTALL_PROGRESS_START)
            )

        scaled_percent = min(scaled_percent, self.INSTALL_PROGRESS_MAX)

        if scaled_percent > self.progress_bar.value():
            self.progress_bar.setValue(scaled_percent)

    def _on_close_clicked(self):
        """Only a successfully installed update needs an application shutdown."""
        self.accept()
        if self._update_succeeded:
            mw.close()


class UpdateNotesWindow(_UpdateWebDialog):
    """A web window holding release notes (read-only)."""

    def __init__(self, title, html_content, parent=None):
        super().__init__(parent)
        self._notes_html = html_content or ""
        self.setWindowTitle(title)
        self.resize(600, 400)
        self._send("showVersionNotes", {"title": title, "html": self._notes_html})

    def _on_page_failed(self):
        """The page can't render: deliver the notes as inert plain text
        instead, so the notification is never silently lost."""
        logger = services.logger
        if logger is not None:
            logger.log(
                "error",
                "The release-notes page failed to load; showing plain text.",
            )
        self.accept()
        window = _PlainTextNotesWindow(self.windowTitle(), self._notes_html)
        window.exec()
        window.deleteLater()


def _notes_window(title, html_content):
    """The notes window for right now: the pixel page, or inert plain text
    when this process cannot render web content."""
    if _webengine_ready():
        window = UpdateNotesWindow(title, html_content)
        window.exec()
        window.deleteLater()
    else:
        window = _PlainTextNotesWindow(title, html_content)
        window.exec()
        window.deleteLater()


class UpdateNotificationWindow:
    """The release-notes popup for the version that just changed.

    changelog.py constructs this when ``updateinfos.md`` differs from the
    notes already shown. The window itself is built when the notes are
    actually shown, so a profile that never pops them never boots the web
    engine — and a process that cannot render web content gets the notes as
    inert plain text, so the notification is never lost.
    """

    def __init__(self, content, is_markdown=False):
        if is_markdown:
            import markdown

            content = markdown.markdown(content)
        # The publisher of the notes controls this text; keep it inert.
        self._notes_html = _sanitize_notes_html(content)
        self._window = None

    def open(self):
        self.exec()

    def exec(self):
        _notes_window("Ankimon Notifications", self._notes_html)


class Version_Dialog:
    """Help → Version & Release Notes.

    Reading ``updateinfos.md`` stays deferred to open(): the file is only
    written at runtime by changelog.py, and an empty file retries on the next
    open instead of showing nothing forever.

    ``objectName()`` makes :func:`Ankimon.utils.is_alive` treat this plain
    facade the way it treated the cached QDialog it replaced, so every caller
    (the menu included) shares one instance and its loaded state.
    """

    def __init__(self):
        self.loaded = False
        self.notes_html = ""

    def objectName(self):
        return "version_dialog"

    def open(self):
        if not self.loaded:
            local_content = read_local_file(addon_dir / "updateinfos.md") or ""
            if local_content.strip():
                import markdown

                self.notes_html = markdown.markdown(local_content)
                self.loaded = True
        title = f"Ankimon {addon_ver}"
        html_content = _sanitize_notes_html(
            self.notes_html or f"<p>{_escape(title)}</p>"
        )
        _notes_window(title, html_content)


def _install_in_update_manager(
    source_type, source_name, commit_sha, release, without_page
):
    """Install what a pop-up offered in the Update Manager, like any other version.

    So there is one place that shows an update, with the same animations. The
    prompt's own window is only for when that place can't open, as this update
    may repair it.
    """
    try:
        from ... import menu_buttons

        window = menu_buttons._open_shell("update_manager")
        window.update_bridge.install_from_prompt(
            source_type, source_name, release, without_page
        )
    except Exception as error:
        if services.logger is not None:
            services.logger.log("error", f"Could not open the Update Manager: {error}")
        without_page()


_PROMPT_WINDOW = None


def _prompt_window(branch_name, remote_sha, release, commits, channel, notes_html):
    """One reusable window for every pop-up.

    Each window carries its own web view and private profile, so they are
    built once and re-set for the next pop-up instead of piling up. Falls
    back to a plain question box where web content cannot render (real Anki
    always has it).
    """
    global _PROMPT_WINDOW

    def plain_prompt(question, title):
        answer = QMessageBox.question(
            mw,
            title,
            question,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            _install_in_update_manager(
                "release" if release else "branch",
                release["name"] if release else branch_name,
                release["name"] if release else remote_sha,
                release,
                lambda: None,
            )
        else:
            from ...pyobj.update_manager import set_update_skip_until

            set_update_skip_until(time.time() + 604800)
            update_notice.set_waiting("version", False)

    if not _webengine_ready():
        translate = services.translator.translate
        if release:
            plain_prompt(
                translate(
                    "release_prompt_title",
                    channel=channel or "",
                    tag=release.get("name", "?"),
                )
                + "\n\n"
                + translate("release_data_preserved"),
                translate("release_update_available"),
            )
        else:
            plain_prompt(
                "A new update is available for your local "
                f"{branch_name} branch.\n\n"
                "Would you like to install the latest changes now?",
                "Ankimon Update Available",
            )
        return None

    window = _PROMPT_WINDOW
    if window is None or not is_alive(window):
        window = UpdateWindow(
            branch_name,
            remote_sha,
            mw,
            release=release,
            commits=commits,
            channel=channel,
            notes_html=notes_html,
        )
        _PROMPT_WINDOW = window
    else:
        window._setup_prompt(
            branch_name, remote_sha, release, commits, channel, notes_html
        )
    return window


def show_branch_update_prompt(
    branch_name: str, remote_sha: str, commits: list[dict] = None
):
    """The branch poll's prompt: the pending commit feed with the snooze
    switch; Update Now installs in the Update Manager."""
    dialog = _prompt_window(branch_name, remote_sha, None, commits, None, "")
    if dialog is not None:
        dialog.exec()


def show_release_update_prompt(channel: str, release: dict):
    """Auto-update nudge for the stable / experimental release channels.

    Shows the new version with its release notes and, on accept, installs it
    in the Update Manager. "Later" plus the snooze switch defers for a week
    — mirroring the branch prompt's behaviour.
    """

    translate = services.translator.translate

    # Validate that the release has the required keys before proceeding
    if not release.get("name") or not release.get("zipball_url"):
        QMessageBox.warning(
            mw,
            translate("release_invalid_title"),
            translate("release_invalid_body"),
        )
        return

    tag = release.get("name", "?")
    notes = (release.get("body") or "").strip()
    notes_html = markdown_to_html(notes) if notes else ""

    dialog = _prompt_window(tag, tag, release, None, channel, notes_html)
    if dialog is not None:
        dialog.exec()


class UpdateDialog(QDialog):
    """The legacy tabbed manager window.

    The Help menu's "Check for Updates" opens the Update Manager web screen
    now, so this dialog is no longer reachable from the UI; it is kept (and
    still harness-tested) because its busy-state machinery documents the
    updater's controls and remains the reference for the web screen.
    """

    def __init__(self, parent=None, select_tab=None):
        super().__init__(parent or mw)
        set_window_icon(self)
        self.setWindowTitle("Update Ankimon")
        self.setMinimumWidth(520)
        self.resize(560, 460)

        self._releases = []
        self._tags = []
        self._branches = []
        self._prs = []
        self.dev_data_loaded = False
        self._busy_operations = set()
        self._action_button_states = {}
        self._closing = False
        self._close_finalized = False
        self._sprites_busy_token = None
        self.sprites_thread = None
        self._git_clone = is_git_clone()
        self._git_info = get_git_checkout_info() if self._git_clone else {}
        # Canonical tip of the checked-out branch, learned by _load_data. Starts as
        # "unknown": an empty string is truthy-safe but distinct from None.
        self._git_remote_sha = "" if self._git_clone else None
        self._git_ff_blocked = False

        self._apply_theme()

        layout = QVBoxLayout(self)
        layout.setSpacing(0)
        layout.setContentsMargins(0, 0, 0, 0)

        layout.addWidget(self._build_header())

        body = QVBoxLayout()
        body.setSpacing(12)
        body.setContentsMargins(20, 16, 20, 16)

        body.addLayout(self._build_channel_row())
        if self._git_clone:
            body.addWidget(self._build_git_notice())

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_brrr_tab(), f"  Branch: {self.active_branch}  ")
        self.tabs.addTab(self._build_releases_tab(), "  Releases  ")
        self.tabs.addTab(self._build_dev_tab(), "  Developer  ")
        self.tabs.addTab(self._build_sprites_tab(), "  Sprites  ")
        self.tabs.currentChanged.connect(self._on_tab_changed)
        body.addWidget(self.tabs)

        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        self.progress_bar.setTextVisible(True)
        self.progress_bar.setMinimumHeight(self.progress_bar.fontMetrics().height() + 8)
        body.addWidget(self.progress_bar)

        self.status_label = QLabel("")
        self.status_label.setWordWrap(True)
        self.status_label.setStyleSheet(
            f"font-size: 12px; font-weight: bold; color: {self._colors['text']}; padding: 2px 4px;"
        )
        self.status_label.setMinimumHeight(24)
        body.addWidget(self.status_label)

        # Pre-select a tab only now: currentChanged is already wired, and landing
        # on the Developer tab kicks off _load_dev_data() -> _begin_busy(), which
        # needs progress_bar and status_label to exist.
        if select_tab == "sprites":
            self.tabs.setCurrentIndex(3)
        elif self._git_clone:
            self.tabs.setCurrentIndex(2)

        layout.addLayout(body)
        self._load_data()

    def _git_banner_html(self) -> str:
        import html

        c = self._colors
        info = self._git_info
        branch = info.get("branch") or "unknown"
        sha = info.get("sha") or "unknown"
        display_branch = "detached checkout" if branch == "HEAD" else branch
        state = "local changes" if info.get("dirty") else "clean"
        state_color = c["warning"] if info.get("dirty") else c["success"]
        # Branch names may legally contain <, > and &; QLabel renders rich text.
        return (
            f"<b>{html.escape(display_branch)}</b> · <code>{html.escape(sha)}</code> · "
            f"<span style='color:{state_color}'><b>{state}</b></span><br>"
            "Use the same Releases and Developer tabs below. Git fetches the "
            "selected source from the Ankimon repository and checks it out "
            "without resetting local branches."
        )

    def _git_pull_allowed(self) -> bool:
        info = self._git_info
        return (
            bool(info.get("branch"))
            and info.get("branch") != "HEAD"
            and not info.get("dirty")
            # "current" fetches the checked-out branch from the Ankimon repository;
            # a local-only or fork branch can only fail. Unknown until _load_data
            # has asked, so the button starts enabled and busy covers the wait.
            and self._git_remote_sha is not None
            # ...and the Branch tab's verdict: when the canonical branch is known
            # to be behind or diverged a fast-forward cannot succeed either.
            and not self._git_ff_blocked
        )

    def _apply_git_pull_state(self):
        # Route through _set_action_enabled so _action_button_states records the
        # intended state: _end_busy restores from that map, and a plain
        # setEnabled() would let the button come back enabled after an update
        # even on a detached or dirty checkout.
        allowed = self._git_pull_allowed()
        self._set_action_enabled(self.git_pull_btn, allowed)
        self.git_pull_btn.setToolTip(
            "Fast-forward the checked-out branch from the Ankimon repository."
            if allowed
            else "Unavailable while detached or while the checkout has local changes."
        )

    def _refresh_git_state(self):
        """Re-read the checkout after a Git operation moved it and redraw
        everything derived from it (banner, pull button, Branch tab)."""
        self._git_info = get_git_checkout_info()
        # Both describe a different branch now; _load_data re-asks.
        self._git_remote_sha = None
        self._git_ff_blocked = False
        self._git_note.setText(self._git_banner_html())
        self._apply_git_pull_state()
        self._load_data()

    def _build_git_notice(self):
        c = self._colors

        group = QGroupBox("Git Workspace Mode")
        group.setStyleSheet(f"""
            QGroupBox {{
                background-color: {c["header_bg"]};
                border: 2px solid {c["accent"]};
                border-radius: 10px;
                margin-top: 10px;
                padding: 18px 12px 12px 12px;
            }}
            QGroupBox::title {{
                color: {c["accent"]};
                subcontrol-origin: margin;
                left: 12px;
                padding: 0 6px;
                font-weight: bold;
            }}
        """)
        row = QHBoxLayout(group)

        self._git_note = QLabel(self._git_banner_html())
        self._git_note.setWordWrap(True)
        self._git_note.setStyleSheet(f"font-size: 11px; color: {c['text']};")
        row.addWidget(self._git_note, 1)

        self.git_pull_btn = QPushButton("Fast-forward Current Branch")
        self._apply_git_pull_state()
        self.git_pull_btn.clicked.connect(
            lambda: self._run_update(
                None,
                "current Git branch",
                source_type="current",
                source_name="current",
            )
        )
        row.addWidget(self.git_pull_btn)
        return group

    def _build_channel_row(self):
        """A labeled dropdown to pick the auto-update channel (dialog-only UI).
        Persists the choice immediately via update_manager.set_update_channel."""
        from ...pyobj.update_manager import (
            get_update_channel,
            set_update_channel,
            CHANNEL_STABLE,
            CHANNEL_EXPERIMENTAL,
            CHANNEL_MAIN,
        )

        row = QHBoxLayout()
        label = QLabel("Auto-update channel:")
        label.setStyleSheet("font-size: 12px;")
        row.addWidget(label)

        self.channel_combo = QComboBox()
        self.channel_combo.addItem("Stable", CHANNEL_STABLE)
        self.channel_combo.addItem("Experimental (-E)", CHANNEL_EXPERIMENTAL)
        self.channel_combo.addItem("Main (bleeding edge)", CHANNEL_MAIN)
        idx = self.channel_combo.findData(get_update_channel())
        if idx >= 0:
            self.channel_combo.setCurrentIndex(idx)
        self.channel_combo.currentIndexChanged.connect(
            lambda _i: set_update_channel(self.channel_combo.currentData())
        )
        row.addWidget(self.channel_combo)
        row.addStretch()
        return row

    @property
    def active_branch(self) -> str:
        if self._git_clone:
            branch = self._git_info.get("branch") or "main"
            return "detached" if branch == "HEAD" else branch
        state = read_update_state()
        if state and state.get("source_type") == "branch":
            return state.get("source_name") or "main"
        return "main"

    def _apply_theme(self):
        is_dark = theme_manager.night_mode
        if is_dark:
            self._colors = {
                "bg": "#2b2b2b",
                "header_bg": "#1e1e1e",
                "text": "#e0e0e0",
                "muted": "#888888",
                "accent": "#4fc3f7",
                "success": "#66bb6a",
                "warning": "#ffa726",
                "error": "#ef5350",
                "group_bg": "#333333",
                "group_border": "#444444",
                "btn_bg": "#3d3d3d",
                "btn_hover": "#505050",
                "btn_primary": "#1976d2",
                "btn_primary_hover": "#1565c0",
                "progress_text": "#ffffff",
                "progress_chunk": "#1565c0",
            }
        else:
            self._colors = {
                "bg": "#ffffff",
                "header_bg": "#f5f5f5",
                "text": "#212121",
                "muted": "#757575",
                "accent": "#1976d2",
                "success": "#2e7d32",
                "warning": "#e65100",
                "error": "#c62828",
                "group_bg": "#fafafa",
                "group_border": "#e0e0e0",
                "btn_bg": "#eeeeee",
                "btn_hover": "#e0e0e0",
                "btn_primary": "#1976d2",
                "btn_primary_hover": "#1565c0",
                "progress_text": "#212121",
                "progress_chunk": "#90caf9",
            }
        c = self._colors
        self.setStyleSheet(f"""
            QDialog {{
                background-color: {c["bg"]};
            }}
            QGroupBox {{
                background-color: {c["group_bg"]};
                border: 1px solid {c["group_border"]};
                border-radius: 8px;
                margin-top: 8px;
                padding: 16px 12px 12px 12px;
                font-weight: bold;
                font-size: 12px;
            }}
            QGroupBox::title {{
                subcontrol-origin: margin;
                left: 12px;
                padding: 0 6px;
            }}
            QComboBox {{
                padding: 6px 10px;
                border: 1px solid {c["group_border"]};
                border-radius: 6px;
                background-color: {c["btn_bg"]};
                min-height: 24px;
            }}
            QComboBox:hover {{
                border-color: {c["accent"]};
            }}
            QComboBox QAbstractItemView {{
                border: 1px solid {c["group_border"]};
                background-color: {c["bg"]};
                selection-background-color: {c["accent"]};
            }}
            QPushButton {{
                padding: 8px 16px;
                border: 1px solid {c["group_border"]};
                border-radius: 6px;
                background-color: {c["btn_bg"]};
                font-size: 12px;
            }}
            QPushButton:hover {{
                background-color: {c["btn_hover"]};
            }}
            QPushButton:disabled {{
                color: {c["muted"]};
            }}
            QProgressBar {{
                border: none;
                background-color: {c["group_border"]};
                border-radius: 4px;
                color: {c["progress_text"]};
                text-align: center;
                font-weight: bold;
                padding: 2px;
            }}
            QProgressBar::chunk {{
                background-color: {c["progress_chunk"]};
                border-radius: 4px;
            }}
            QTabWidget::pane {{
                border: 1px solid {c["group_border"]};
                border-radius: 8px;
                background-color: {c["bg"]};
            }}
            QTabBar::tab {{
                padding: 8px 16px;
                color: {c["text"]};
                border: 1px solid transparent;
                border-bottom: none;
                border-top-left-radius: 6px;
                border-top-right-radius: 6px;
                margin-right: 2px;
            }}
            QTabBar::tab:selected {{
                background-color: {c["bg"]};
                border-color: {c["group_border"]};
            }}
            QTabBar::tab:!selected {{
                background-color: {c["btn_bg"]};
            }}
            QTabBar::tab:hover:!selected {{
                background-color: {c["btn_hover"]};
            }}
        """)

    def _build_header(self):
        c = self._colors
        frame = QFrame()
        frame.setStyleSheet(f"""
            QFrame {{
                background-color: {c["header_bg"]};
                border-bottom: 1px solid {c["group_border"]};
            }}
        """)
        frame_layout = QVBoxLayout(frame)
        frame_layout.setContentsMargins(20, 16, 20, 14)
        frame_layout.setSpacing(4)

        title = QLabel("Update Ankimon")
        title.setStyleSheet(
            f"font-size: 18px; font-weight: bold; color: {c['text']}; background: transparent; border: none;"
        )
        frame_layout.addWidget(title)

        state = read_update_state()
        ver_text = f"Installed: {addon_ver}"
        if state:
            source_type = state.get("source_type")
            source_name = state.get("source_name")
            commit_sha = state.get("commit_sha", "")
            sha_short = f" ({commit_sha[:7]})" if commit_sha else ""
            if source_type == "branch":
                ver_text = f"Installed: {addon_ver} (Branch: {source_name}{sha_short})"
            elif source_type == "pr":
                ver_text = f"Installed: {addon_ver} (PR #{source_name}{sha_short})"
            elif source_type == "tag":
                ver_text = f"Installed: {addon_ver} (Tag: {source_name})"
            elif source_type == "release":
                ver_text = f"Installed: {addon_ver} (Release: {source_name})"
        else:
            if IS_EXPERIMENTAL_BUILD:
                ver_text = f"Installed: {addon_ver} (Experimental Build)"

        ver = QLabel(ver_text)
        ver.setStyleSheet(
            f"font-size: 12px; color: {c['muted']}; background: transparent; border: none;"
        )
        frame_layout.addWidget(ver)

        return frame

    def _build_brrr_tab(self):
        c = self._colors
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(12)
        layout.setContentsMargins(10, 14, 10, 10)

        # Info & Details Group
        self.brrr_details_group = QGroupBox(f"Active Branch: {self.active_branch}")
        details_layout = QVBoxLayout(self.brrr_details_group)
        details_layout.setSpacing(6)

        self.brrr_installed_commit_label = QLabel("Installed Commit: Loading...")
        self.brrr_installed_commit_label.setStyleSheet(
            "font-size: 12px; font-weight: normal;"
        )
        details_layout.addWidget(self.brrr_installed_commit_label)

        self.brrr_commit_date_label = QLabel("Commit Date: Loading...")
        self.brrr_commit_date_label.setStyleSheet(
            "font-size: 12px; font-weight: normal;"
        )
        details_layout.addWidget(self.brrr_commit_date_label)

        self.brrr_last_update_label = QLabel("Last Update Installed: Loading...")
        self.brrr_last_update_label.setStyleSheet(
            "font-size: 12px; font-weight: normal;"
        )
        details_layout.addWidget(self.brrr_last_update_label)

        self.brrr_status_label = QLabel("Status: Checking branch...")
        self.brrr_status_label.setStyleSheet(
            f"font-size: 13px; font-weight: bold; color: {c['muted']};"
        )
        details_layout.addWidget(self.brrr_status_label)

        layout.addWidget(self.brrr_details_group)

        # Commits Feed
        commits_group = QGroupBox("Recent Branch Updates")
        commits_layout = QVBoxLayout(commits_group)
        commits_layout.setSpacing(6)

        self.brrr_commits_box = QTextBrowser()
        self.brrr_commits_box.setReadOnly(True)
        self.brrr_commits_box.setOpenExternalLinks(True)
        self.brrr_commits_box.setMinimumHeight(110)
        self.brrr_commits_box.setStyleSheet(f"""
            QTextBrowser {{
                background-color: {c["bg"]};
                border: 1px solid {c["group_border"]};
                border-radius: 6px;
                padding: 6px;
                font-size: 11px;
                color: {c["text"]};
            }}
        """)
        self.brrr_commits_box.setHtml(
            "<font color='gray'>Checking for changes...</font>"
        )
        commits_layout.addWidget(self.brrr_commits_box)

        layout.addWidget(commits_group)

        # Snooze and Controls Bar
        ctrl_layout = QHBoxLayout()
        self.brrr_snooze_checkbox = QCheckBox("Snooze notifications for 1 week")
        self.brrr_snooze_checkbox.setStyleSheet(f"color: {c['text']}; font-size: 12px;")
        self.brrr_snooze_checkbox.stateChanged.connect(self._on_brrr_snooze_changed)
        ctrl_layout.addWidget(self.brrr_snooze_checkbox)
        ctrl_layout.addStretch()

        self.brrr_update_btn = QPushButton("Update Experimental Branch")
        self.brrr_update_btn.setMinimumHeight(38)
        self.brrr_update_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {c["btn_primary"]};
                color: white;
                font-weight: bold;
                font-size: 12px;
                border: none;
                border-radius: 6px;
                min-width: 180px;
            }}
            QPushButton:hover {{ background-color: {c["btn_primary_hover"]}; }}
            QPushButton:disabled {{ background-color: {c["btn_bg"]}; color: {c["muted"]}; }}
        """)
        self._set_action_enabled(self.brrr_update_btn, False)
        self.brrr_update_btn.clicked.connect(self._on_brrr_update_clicked)
        ctrl_layout.addWidget(self.brrr_update_btn)

        layout.addLayout(ctrl_layout)
        return widget

    def _populate_brrr_ui(self, state, remote_sha, local_commit_date, commits):
        c = self._colors
        import time
        import html

        # Update dynamic active branch labels
        active = self.active_branch
        self.brrr_details_group.setTitle(f"Active Branch: {active}")
        self.tabs.setTabText(0, f"  Branch: {active}  ")

        # 1. Local Commit SHA ("or" also covers a null/empty value persisted in
        # the user-editable update_state.json, where .get() defaults would not)
        local_sha = state.get("commit_sha") or "unknown"
        local_sha_short = local_sha[:7] if len(local_sha) >= 7 else local_sha
        self.brrr_installed_commit_label.setText(
            f"Installed Commit:  <b>{local_sha_short}</b>"
        )

        # 2. Commit Date
        if local_commit_date:
            date_clean = local_commit_date.replace("T", " ").replace("Z", "")
            self.brrr_commit_date_label.setText(
                f"Commit Date:  <b>{date_clean} UTC</b>"
            )
        else:
            self.brrr_commit_date_label.setText(
                "Commit Date:  <b>Unknown (first update will fetch this)</b>"
            )

        # 3. Last Updated On
        installed_at = state.get("installed_at")
        if not isinstance(installed_at, (int, float)):
            installed_at = None
        if not installed_at:
            try:
                from ...pyobj.update_manager import get_update_state_path

                state_path = get_update_state_path()
                if state_path.exists():
                    installed_at = state_path.stat().st_mtime
            except Exception:
                pass

        if installed_at:
            date_formatted = time.strftime(
                "%Y-%m-%d %H:%M:%S", time.localtime(installed_at)
            )
            self.brrr_last_update_label.setText(
                f"Last Update Installed:  <b>{date_formatted}</b>"
            )
        else:
            self.brrr_last_update_label.setText(
                "Last Update Installed:  <b>Never (Perform update to record)</b>"
            )

        # 4. Snooze Checkbox (tolerate a null/non-numeric skip_until in the
        # user-editable state file; keep in sync with changelog.check_branch_update)
        skip_until = state.get("skip_until")
        is_snoozed = isinstance(skip_until, (int, float)) and skip_until > time.time()
        self.brrr_snooze_checkbox.blockSignals(True)
        self.brrr_snooze_checkbox.setChecked(is_snoozed)
        self.brrr_snooze_checkbox.blockSignals(False)

        # 5. Status & Update Button
        relation = state.get("git_relation") if self._git_clone else None
        if self._git_clone:
            # The banner's pull button runs the same fast-forward as this tab's
            # button, so it follows the same verdict.
            self._git_remote_sha = remote_sha
            self._git_ff_blocked = relation in ("behind", "diverged")
            self._apply_git_pull_state()
        if self._git_clone and active == "detached":
            self.brrr_status_label.setText(
                "Status:  Detached checkout. Pick a branch, release, tag, or PR "
                "from the other tabs."
            )
            self.brrr_status_label.setStyleSheet(
                f"font-size: 13px; font-weight: bold; color: {c['warning']};"
            )
            self._set_action_enabled(self.brrr_update_btn, False)
            self.brrr_update_btn.setText("No Branch Checked Out")
        elif self._git_clone and self._git_info.get("dirty"):
            # Same gate as the banner's pull button: both run the same
            # fast-forward, and the backend refuses a dirty tree anyway.
            self.brrr_status_label.setText(
                "Status:  Local changes present. Commit, stash, or discard them "
                "before updating."
            )
            self.brrr_status_label.setStyleSheet(
                f"font-size: 13px; font-weight: bold; color: {c['warning']};"
            )
            self._set_action_enabled(self.brrr_update_btn, False)
            self.brrr_update_btn.setText("Checkout Has Local Changes")
        elif not remote_sha:
            self.brrr_status_label.setText(
                f"Status:  Branch '{active}' was not found on the Ankimon repository "
                "(or it could not be reached)."
                if self._git_clone
                else "Status:  Could not check connection."
            )
            self.brrr_status_label.setStyleSheet(
                f"font-size: 13px; font-weight: bold; color: {c['error']};"
            )
            self._set_action_enabled(self.brrr_update_btn, False)
            if self._git_clone:
                self.brrr_update_btn.setText("Branch Not on Ankimon Repository")
        elif (
            self._git_clone
            and local_sha != remote_sha
            and relation in ("behind", "diverged")
        ):
            # A SHA mismatch is not an update when the local branch is the one
            # that is ahead or has diverged: a fast-forward is impossible, so
            # don't offer it. An UNKNOWN relation (rate limit, offline, a local
            # commit GitHub has never seen) falls through and offers it instead:
            # git_checkout_source proves ancestry before moving anything, and
            # the UI must not state a reason it cannot know.
            if relation == "behind":
                why = f"Your checkout is ahead of '{active}' on the Ankimon repository."
            else:
                why = f"Your checkout has diverged from '{active}' on the Ankimon repository."
            self.brrr_status_label.setText(f"Status:  {why}")
            self.brrr_status_label.setStyleSheet(
                f"font-size: 13px; font-weight: bold; color: {c['warning']};"
            )
            self._set_action_enabled(self.brrr_update_btn, False)
            self.brrr_update_btn.setText("Cannot Fast-forward")
        elif local_sha != remote_sha:
            self.brrr_status_label.setText(
                f"Status:  New Update Available! (Latest: {remote_sha[:7]})"
            )
            self.brrr_status_label.setStyleSheet(
                f"font-size: 13px; font-weight: bold; color: {c['warning']};"
            )
            self._set_action_enabled(self.brrr_update_btn, True)
            self.brrr_update_btn.setText("Update Branch Now")
        else:
            self.brrr_status_label.setText("Status:  Up to date!")
            self.brrr_status_label.setStyleSheet(
                f"font-size: 13px; font-weight: bold; color: {c['success']};"
            )
            self._set_action_enabled(self.brrr_update_btn, False)
            self.brrr_update_btn.setText("Already Up to Date")

        # 6. Commits Feed
        if commits:
            accent_color = c["accent"]
            html_content = f"<b>What's New on {active} Branch:</b><br><ul style='margin-top: 4px; margin-bottom: 4px; padding-left: 20px;'>"
            for commit in commits:
                sha = commit.get("sha", "")
                msg = commit.get("message", "")
                msg_escaped = html.escape(msg)
                html_content += f"<li style='margin-bottom: 4px;'><code><font color='{accent_color}'>{sha}</font></code> - {msg_escaped}</li>"
            html_content += "</ul>"
            self.brrr_commits_box.setHtml(html_content)
        else:
            self.brrr_commits_box.setHtml(
                "<font color='gray'>No new commit messages fetched.</font>"
            )

    def _on_brrr_snooze_changed(self, _state):
        import time
        from ...pyobj.update_manager import set_update_skip_until

        if self.brrr_snooze_checkbox.isChecked():
            one_week_later = time.time() + 604800
            set_update_skip_until(one_week_later)
        else:
            set_update_skip_until(0)

    def _on_brrr_update_clicked(self):
        branch = self.active_branch
        if self._git_clone:
            if branch == "detached":
                return
            self._run_update(
                None,
                f"latest {branch}",
                source_type="current",
                source_name="current",
            )
            return
        self._run_update(
            lambda progress_cb: _download_branch_zip(branch, progress_cb),
            f"latest {branch}",
            source_type="branch",
            source_name=branch,
        )

    def _build_releases_tab(self):
        c = self._colors
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(14)
        layout.setContentsMargins(6, 14, 6, 6)

        # Quick update
        latest_group = QGroupBox("Quick Update")
        latest_layout = QVBoxLayout(latest_group)
        latest_layout.setSpacing(10)

        desc = QLabel("One click to get the latest experimental release.")
        desc.setWordWrap(True)
        desc.setStyleSheet(
            f"color: {c['muted']}; font-size: 11px; font-weight: normal;"
        )
        latest_layout.addWidget(desc)

        self.latest_tag_label = QLabel("Checking...")
        self.latest_tag_label.setStyleSheet(
            f"font-weight: bold; font-size: 13px; color: {c['muted']};"
        )
        latest_layout.addWidget(self.latest_tag_label)

        self.update_latest_btn = QPushButton("Update to Latest Release")
        self.update_latest_btn.setMinimumHeight(42)
        self.update_latest_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {c["btn_primary"]};
                color: white;
                font-weight: bold;
                font-size: 13px;
                border: none;
                border-radius: 6px;
            }}
            QPushButton:hover {{ background-color: {c["btn_primary_hover"]}; }}
            QPushButton:disabled {{ background-color: {c["btn_bg"]}; color: {c["muted"]}; }}
        """)
        self.update_latest_btn.clicked.connect(self._on_latest_release_update)
        self._set_action_enabled(self.update_latest_btn, False)
        latest_layout.addWidget(self.update_latest_btn)
        layout.addWidget(latest_group)

        # Specific release
        specific_group = QGroupBox("Specific Release")
        specific_layout = QVBoxLayout(specific_group)
        specific_layout.setSpacing(8)

        pick_label = QLabel("Choose a version:")
        pick_label.setStyleSheet(
            f"color: {c['muted']}; font-size: 11px; font-weight: normal;"
        )
        specific_layout.addWidget(pick_label)

        self.release_combo = QComboBox()
        self.release_combo.addItem("Loading...")
        specific_layout.addWidget(self.release_combo)

        self.release_btn = QPushButton("Install Selected Release")
        self.release_btn.setMinimumHeight(34)
        self.release_btn.clicked.connect(self._on_release_update)
        self._set_action_enabled(self.release_btn, False)
        specific_layout.addWidget(self.release_btn)
        layout.addWidget(specific_group)

        layout.addStretch()
        return widget

    def _build_dev_tab(self):
        c = self._colors
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(14)
        layout.setContentsMargins(6, 14, 6, 6)

        info = QLabel("Install code directly from branches, pull requests, or tags.")
        info.setStyleSheet(f"color: {c['muted']}; font-size: 11px;")
        info.setWordWrap(True)
        layout.addWidget(info)

        warning_text = (
            "Git workspace mode is active. Sources selected here are fetched from "
            "the official Ankimon repository and checked out with Git; local "
            "changes must be committed, stashed, or discarded first."
            if self._git_clone
            else "⚠ Pull requests and development branches may contain unreviewed code. "
            "Only install sources you trust. Your Pokémon data and sprites are "
            "preserved during archive-based updates."
        )
        warning = QLabel(warning_text)
        warning.setStyleSheet(
            f"color: {c['warning']}; font-size: 11px; font-weight: bold;"
        )
        warning.setWordWrap(True)
        layout.addWidget(warning)

        group = QGroupBox("Install from Source")
        group_layout = QVBoxLayout(group)
        group_layout.setSpacing(10)

        source_label = QLabel("Source type:")
        source_label.setStyleSheet("font-weight: normal; font-size: 12px;")
        group_layout.addWidget(source_label)

        self.source_combo = QComboBox()
        self.source_combo.addItem("Latest Main Branch", "main")
        self.source_combo.addItem("Pull Request", "pr")
        self.source_combo.addItem("Branch", "branch")
        self.source_combo.addItem("Tag", "tag")
        self.source_combo.currentIndexChanged.connect(self._on_source_changed)
        group_layout.addWidget(self.source_combo)

        self.target_label = QLabel("")
        self.target_label.setStyleSheet("font-weight: normal; font-size: 12px;")
        self.target_label.setVisible(False)
        group_layout.addWidget(self.target_label)

        self.target_combo = QComboBox()
        self.target_combo.setVisible(False)
        group_layout.addWidget(self.target_combo)

        group_layout.addSpacerItem(QSpacerItem(0, 6))

        self.dev_install_btn = QPushButton("Install")
        self.dev_install_btn.setMinimumHeight(38)
        self.dev_install_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {c["btn_primary"]};
                color: white;
                font-weight: bold;
                font-size: 12px;
                border: none;
                border-radius: 6px;
            }}
            QPushButton:hover {{ background-color: {c["btn_primary_hover"]}; }}
            QPushButton:disabled {{ background-color: {c["btn_bg"]}; color: {c["muted"]}; }}
        """)
        self.dev_install_btn.clicked.connect(self._on_dev_install)
        group_layout.addWidget(self.dev_install_btn)

        layout.addWidget(group)
        layout.addStretch()
        return widget

    def _build_sprites_tab(self):
        c = self._colors
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(14)
        layout.setContentsMargins(6, 14, 6, 6)

        info = QLabel("Check and download updates for the Ankimon sprites repository.")
        info.setStyleSheet(f"color: {c['muted']}; font-size: 11px;")
        info.setWordWrap(True)
        layout.addWidget(info)

        self.sprites_status = QLabel("Ready to check for updates.")
        self.sprites_status.setStyleSheet("font-size: 12px;")
        self.sprites_status.setWordWrap(True)
        layout.addWidget(self.sprites_status)

        self.sprites_progress = QProgressBar()
        self.sprites_progress.setRange(0, 100)
        self.sprites_progress.setValue(0)
        self.sprites_progress.setVisible(False)
        self.sprites_progress.setFixedHeight(12)
        layout.addWidget(self.sprites_progress)

        self.sprites_snooze_checkbox = QCheckBox("Snooze these updates for 7 days")
        self.sprites_snooze_checkbox.setStyleSheet(
            f"color: {c['muted']}; font-size: 11px;"
        )

        from ...resources import user_path_sprites
        import json
        import time

        dest_dir = Path(user_path_sprites)
        state_path = dest_dir.parent / "sprites_update_state.json"
        is_snoozed = False
        if state_path.exists():
            try:
                state_data = json.loads(state_path.read_text(encoding="utf-8"))
                snooze_until = state_data.get("snooze_until")
                is_snoozed = (
                    isinstance(snooze_until, (int, float))
                    and time.time() < snooze_until
                )
            except Exception:
                pass
        self.sprites_snooze_checkbox.setChecked(is_snoozed)
        self.sprites_snooze_checkbox.stateChanged.connect(
            self._on_sprites_snooze_changed
        )
        layout.addWidget(self.sprites_snooze_checkbox)

        btn_layout = QHBoxLayout()
        self.sprites_check_btn = QPushButton("Check for Updates")
        self.sprites_check_btn.setMinimumHeight(38)
        self.sprites_check_btn.clicked.connect(self._check_sprites)
        btn_layout.addWidget(self.sprites_check_btn)

        self.sprites_update_btn = QPushButton("Install Update")
        self.sprites_update_btn.setMinimumHeight(38)
        self.sprites_update_btn.setVisible(False)
        self.sprites_update_btn.clicked.connect(self._start_sprites_download)
        btn_layout.addWidget(self.sprites_update_btn)

        layout.addLayout(btn_layout)
        layout.addStretch()
        return widget

    def _on_sprites_snooze_changed(self, _state):
        from ...resources import user_path_sprites
        import json
        import time

        dest_dir = Path(user_path_sprites)
        state_path = dest_dir.parent / "sprites_update_state.json"

        state_data = {}
        if state_path.exists():
            try:
                state_data = json.loads(state_path.read_text(encoding="utf-8"))
            except Exception:
                pass

        if self.sprites_snooze_checkbox.isChecked():
            state_data["snooze_until"] = time.time() + 7 * 24 * 60 * 60
        else:
            state_data["snooze_until"] = 0

        try:
            state_path.write_text(json.dumps(state_data, indent=2), encoding="utf-8")
        except Exception:
            pass

    def _check_sprites(self):
        from ...pyobj.sprite_updater import calculate_sprite_diff
        from ...resources import user_path_sprites

        busy_token = self._begin_busy()
        self.sprites_status.setText("Checking for sprite updates...")
        self.sprites_progress.setValue(0)
        self.sprites_progress.setVisible(False)
        self.sprites_update_btn.setVisible(False)

        dest_dir = Path(user_path_sprites)

        def bg(_col):
            # Run with ignore_snooze=True since this is a manual check
            return calculate_sprite_diff(dest_dir, silent=False, ignore_snooze=True)

        def settle_busy():
            self._end_busy(busy_token)

        def done(result):
            try:
                status = result.get("status")
                if status == "up_to_date":
                    self.sprites_status.setText("Sprites are already up to date!")
                    self.sprites_progress.setValue(100)
                    self.sprites_progress.setVisible(True)
                elif status == "error":
                    self.sprites_status.setText(
                        f"Error checking updates: {result.get('error')}"
                    )
                elif status == "update_available":
                    self.sprites_added = result.get("added", [])
                    self.sprites_modified = result.get("modified", [])
                    self.sprites_deleted = result.get("deleted", [])
                    self.sprites_remote_sha = result.get("remote_sha")

                    msg = "A sprites update is available!\n\n"
                    msg += f"  • New sprites: {len(self.sprites_added)}\n"
                    msg += f"  • Modified sprites: {len(self.sprites_modified)}\n"
                    if self.sprites_deleted:
                        msg += f"  • Obsolete to remove: {len(self.sprites_deleted)}\n"

                    self.sprites_status.setText(msg)
                    self.sprites_update_btn.setVisible(True)
            finally:
                settle_busy()

        def failed(exc):
            settle_busy()
            self.sprites_status.setText(f"Error checking sprite updates: {exc}")

        _start_query_op(self, bg, done, failed)

    def _start_sprites_download(self):
        if self.sprites_thread is not None and self.sprites_thread.isRunning():
            return

        from ...pyobj.sprite_updater import SpriteUpdateDiffThread
        from ...resources import user_path_sprites

        dest_dir = Path(user_path_sprites)
        busy_token = self._begin_busy()
        self._sprites_busy_token = busy_token
        self.sprites_progress.setVisible(True)
        self.sprites_progress.setValue(0)
        completion_result = None
        thread = None

        def settle_busy():
            if busy_token in self._busy_operations:
                self._end_busy(busy_token)
            if self._sprites_busy_token is busy_token:
                self._sprites_busy_token = None

        def record_finished(success, message):
            nonlocal completion_result
            completion_result = (success, message)

        def thread_stopped():
            # The worker may have changed files even on cancellation or failure.
            from ...functions.sprite_functions import _clear_sprite_cache
            from ...utils import clear_utils_caches

            _clear_sprite_cache()
            clear_utils_caches()
            closing = self._closing
            try:
                if not closing and self.sprites_thread is thread:
                    if completion_result is None:
                        self.sprites_status.setText(
                            "Sprite update stopped unexpectedly. Please try again."
                        )
                    else:
                        success, message = completion_result
                        self.sprites_update_btn.setVisible(False)
                        if success:
                            try:
                                manifest_path = (
                                    dest_dir.parent / "sprites_local_manifest.json"
                                )
                                if manifest_path.exists():
                                    manifest_path.unlink()
                            except Exception:
                                pass
                            self.sprites_status.setText("Update complete! " + message)
                            self.sprites_progress.setValue(100)
                        else:
                            self.sprites_status.setText("Update failed: " + message)
            finally:
                settle_busy()
                if self.sprites_thread is thread:
                    self.sprites_thread = None
            if closing and not self._close_finalized:
                self.reject()

        def update_progress(value):
            if (
                not self._closing
                and self.sprites_thread is thread
                and busy_token in self._busy_operations
            ):
                self.sprites_progress.setValue(value)

        def update_status(message):
            if (
                not self._closing
                and self.sprites_thread is thread
                and busy_token in self._busy_operations
            ):
                self.sprites_status.setText(message)

        try:
            thread = SpriteUpdateDiffThread(
                self.sprites_added,
                self.sprites_modified,
                self.sprites_deleted,
                self.sprites_remote_sha,
                dest_dir,
            )
            self.sprites_thread = thread
            thread.progress_signal.connect(
                lambda value: mw.taskman.run_on_main(lambda: update_progress(value))
            )
            thread.status_signal.connect(
                lambda message: mw.taskman.run_on_main(lambda: update_status(message))
            )
            thread.finished_signal.connect(
                record_finished, Qt.ConnectionType.DirectConnection
            )
            thread.finished.connect(lambda: mw.taskman.run_on_main(thread_stopped))
            thread.start()
        except Exception as exc:
            settle_busy()
            if self.sprites_thread is thread:
                self.sprites_thread = None
            self.sprites_status.setText(f"Could not start sprite update: {exc}")

    def _defer_close_for_sprite_thread(self):
        self._closing = True
        if self.sprites_thread is not None and self.sprites_thread.isRunning():
            self.sprites_thread.cancel()
            self.sprites_status.setText("Cancelling sprite update...")
            return True

        if self._sprites_busy_token is not None:
            token = self._sprites_busy_token
            self._sprites_busy_token = None
            self._end_busy(token)
        return False

    def reject(self):
        if self._defer_close_for_sprite_thread():
            return
        self._close_finalized = True
        super().reject()

    def closeEvent(self, event):
        if self._defer_close_for_sprite_thread():
            event.ignore()
            return
        self._close_finalized = True
        super().closeEvent(event)

    # --- Data loading ---

    def _on_source_changed(self, index):
        source = self.source_combo.currentData()
        show = source != "main"
        self.target_label.setVisible(show)
        self.target_combo.setVisible(show)
        if show:
            self._populate_target(source)

    def _populate_target(self, source):
        self.target_combo.clear()
        if source == "pr":
            self.target_label.setText("Pull request:")
            if self._prs:
                for pr in self._prs:
                    self.target_combo.addItem(f"#{pr['number']} — {pr['title']}", pr)
            else:
                self.target_combo.addItem("No open PRs")
        elif source == "branch":
            self.target_label.setText("Branch:")
            if self._branches:
                default_idx = 0
                for idx, b in enumerate(self._branches):
                    self.target_combo.addItem(b["name"], b)
                    if b["name"] == "main":
                        default_idx = idx
                self.target_combo.setCurrentIndex(default_idx)
            else:
                self.target_combo.addItem("No branches found")
        elif source == "tag":
            self.target_label.setText("Tag:")
            if self._tags:
                for t in self._tags:
                    self.target_combo.addItem(t["name"], t)
            else:
                self.target_combo.addItem("No tags found")

    def _load_data(self):
        busy_token = self._begin_busy()
        self.status_label.setText("Checking for updates...")

        def bg(_col):
            from ...pyobj.update_manager import (
                fetch_branch_sha,
                fetch_commit_date,
                fetch_branch_commits,
                fetch_branch_relation,
            )

            # 1. Fetch releases
            releases = []
            try:
                releases = fetch_releases()
            except Exception:
                pass

            # 2. Get local state. update_state.json records archive installs;
            # a Git checkout's truth is HEAD and the checked-out branch.
            state = read_update_state() or {}
            if self._git_clone:
                local_sha = self._git_info.get("full_sha") or None
                branch = self.active_branch
                if branch == "detached":
                    branch = "main"
                state = dict(state, commit_sha=local_sha)
            else:
                local_sha = state.get("commit_sha")
                branch = state.get("source_name") or "main"

            # 3. Fetch remote branch details
            remote_sha = None
            try:
                remote_sha = fetch_branch_sha(branch)
            except Exception:
                pass
            if self._git_clone and local_sha and remote_sha and remote_sha != local_sha:
                # Which side is ahead decides whether a fast-forward is even
                # possible; the SHA comparison alone is direction-blind.
                try:
                    state["git_relation"] = fetch_branch_relation(local_sha, branch)
                except Exception:
                    state["git_relation"] = None

            local_commit_date = None
            if local_sha:
                try:
                    local_commit_date = fetch_commit_date(local_sha)
                except Exception:
                    pass

            # 4. Fetch last 5 commits on branch
            commits = []
            try:
                commits = fetch_branch_commits(branch, local_sha)
            except Exception:
                pass

            return releases, state, remote_sha, local_commit_date, commits

        def on_done(result):
            try:
                self._releases, state, remote_sha, local_commit_date, commits = result
                self._populate_brrr_ui(state, remote_sha, local_commit_date, commits)
                self._populate_ui()
            finally:
                self._end_busy(busy_token)

        def on_failed(exc):
            if self._end_busy(busy_token):
                self.status_label.setText(f"Could not check for updates: {exc}")

        _start_query_op(self, bg, on_done, on_failed)

    def _on_tab_changed(self, index):
        if index == 2 and not self.dev_data_loaded:
            self._load_dev_data()

    def _load_dev_data(self):
        busy_token = self._begin_busy()
        self.status_label.setText("Loading developer options...")

        def bg(_col):
            tags = []
            try:
                tags = fetch_tags()
            except Exception:
                pass
            branches = []
            try:
                branches = fetch_branches()
            except Exception:
                pass
            prs = []
            try:
                prs = fetch_open_prs()
            except Exception:
                pass
            return (tags, branches, prs)

        def on_done(result):
            try:
                self._tags, self._branches, self._prs = result
                self.dev_data_loaded = True

                # Repopulate targets in the Developer tab UI if needed
                source = self.source_combo.currentData()
                if source and source not in ("branch_brrr", "main"):
                    self._populate_target(source)
            finally:
                self._end_busy(busy_token)

        def on_failed(exc):
            if self._end_busy(busy_token):
                self.status_label.setText(f"Could not load developer options: {exc}")

        _start_query_op(self, bg, on_done, on_failed)

    def _populate_ui(self):
        c = self._colors
        if self._releases:
            latest = self._releases[0]["name"]
            if latest == addon_ver:
                self.latest_tag_label.setText(f"You're up to date  ({latest})")
                self.latest_tag_label.setStyleSheet(
                    f"font-weight: bold; font-size: 13px; color: {c['success']};"
                )
                self.update_latest_btn.setText("Already Up to Date")
                self._set_action_enabled(self.update_latest_btn, False)
            else:
                self.latest_tag_label.setText(f"New version available: {latest}")
                self.latest_tag_label.setStyleSheet(
                    f"font-weight: bold; font-size: 13px; color: {c['warning']};"
                )
                self._set_action_enabled(self.update_latest_btn, True)
        else:
            self.latest_tag_label.setText("Could not check for updates.")
            self.latest_tag_label.setStyleSheet(
                f"font-weight: bold; font-size: 13px; color: {c['error']};"
            )
            self._set_action_enabled(self.update_latest_btn, False)

        self.release_combo.clear()
        if self._releases:
            for r in self._releases:
                self.release_combo.addItem(r["name"], r)
            self._set_action_enabled(self.release_btn, True)
        else:
            self.release_combo.addItem("No releases found")
            self._set_action_enabled(self.release_btn, False)

        source = self.source_combo.currentData()
        if source and source != "main":
            self._populate_target(source)

    # --- Actions ---

    def _action_buttons(self):
        buttons = [
            self.brrr_update_btn,
            self.update_latest_btn,
            self.release_btn,
            self.dev_install_btn,
            self.sprites_check_btn,
            self.sprites_update_btn,
        ]
        # Only built in Git-checkout mode, so it must not be assumed present:
        # _begin_busy() runs on every install, Git or not.
        if hasattr(self, "git_pull_btn"):
            buttons.append(self.git_pull_btn)
        return tuple(buttons)

    def _set_action_enabled(self, button, enabled: bool):
        self._action_button_states[button] = enabled
        button.setEnabled(enabled and not self._busy_operations)

    def _begin_busy(self):
        token = object()
        was_idle = not self._busy_operations
        self._busy_operations.add(token)
        if was_idle:
            self.progress_bar.setVisible(True)
            self.progress_bar.setValue(0)
        for button in self._action_buttons():
            self._action_button_states.setdefault(button, button.isEnabled())
            button.setEnabled(False)
        return token

    def _end_busy(self, token):
        if token not in self._busy_operations:
            return False
        self._busy_operations.remove(token)
        if self._busy_operations:
            return False
        for button in self._action_buttons():
            button.setEnabled(self._action_button_states.get(button, False))
        self.progress_bar.setVisible(False)
        self.status_label.setText("")
        return True

    def _on_progress(self, current: int, total: int):
        if total > 0:
            percent = int((current / total) * 100)
            mw.taskman.run_on_main(lambda: self.progress_bar.setValue(percent))

    def _run_update(
        self,
        download_fn,
        label: str,
        source_type: str = None,
        source_name: str = None,
        commit_sha: str = None,
        published_at: str = None,
        extra_warning: str = None,
    ):
        if self._git_clone:
            prompt = (
                f"Switch this Git checkout to {label}?\n\n"
                "Your local branches and commits will not be reset. The checkout "
                "must be clean, and Anki must be restarted afterward."
            )
        else:
            prompt = (
                f"Update Ankimon to {label}?\n\n"
                "Your Pokemon data, settings, and sprites will be preserved."
            )
        if extra_warning:
            prompt = f"{extra_warning}\n\n{prompt}"
        confirm = QMessageBox.question(
            self,
            "Confirm Update",
            prompt,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if confirm != QMessageBox.StandardButton.Yes:
            return

        busy_token = self._begin_busy()
        self.status_label.setText(
            f"Preparing Git checkout for {label}..."
            if self._git_clone
            else f"Downloading {label}..."
        )

        def bg(_col):
            nonlocal commit_sha
            messages = []

            def status_update(m):
                messages.append(m)
                mw.taskman.run_on_main(lambda: self.status_label.setText(m))

            if self._git_clone:
                success, msg = git_checkout_source(
                    source_type or "current",
                    source_name,
                    status_cb=status_update,
                )
                # 4-tuple to match on_done's unpack; a Git checkout stamps no
                # pending addon mod, so pending_mod is None.
                return success, msg, messages, None

            if source_type == "branch" and not commit_sha:
                commit_sha = fetch_branch_sha(source_name)

            zip_path = download_fn(progress_cb=self._on_progress)
            if not zip_path:
                return (
                    False,
                    "Download failed. Check your internet connection.",
                    [],
                    None,
                )

            success, msg, pending_mod = apply_update(
                zip_path,
                source_type,
                source_name,
                commit_sha,
                published_at,
                status_cb=status_update,
            )
            return success, msg, messages, pending_mod

        def on_done(result):
            resume_sounds_after_update()
            try:
                success, msg, messages, pending_mod = result
            except Exception as exc:
                on_failed(exc)
                return
            # Date meta.json here, not in the worker above: QueryOp guarantees
            # this callback runs on the main thread, which is the thread Anki
            # read-modify-writes meta.json from. Doing it in the worker would
            # let a stale snapshot overwrite a concurrent config change.
            if success and pending_mod:
                stamp_addon_mod(pending_mod)
            if self._end_busy(busy_token):
                self.status_label.setText(messages[-1] if messages else msg)
                self.progress_bar.setValue(100 if success else 0)
            if success and self._git_clone:
                # HEAD moved: the banner, pull button and Branch tab all describe
                # the checkout and must not keep showing the pre-checkout state.
                self._refresh_git_state()
            if success:
                QMessageBox.information(
                    self,
                    "Update Complete",
                    f"{msg}\n\nPlease restart Anki for changes to take effect.",
                )
            else:
                QMessageBox.warning(self, "Update Failed", msg)

        def on_failed(exc):
            resume_sounds_after_update()
            if self._end_busy(busy_token):
                self.status_label.setText(f"Update failed unexpectedly: {exc}")
                self.progress_bar.setValue(0)
            QMessageBox.warning(
                self,
                "Update Failed",
                f"The update stopped unexpectedly. Please try again.\n\n{exc}",
            )

        # Windows cannot remove a sound file the player still has open.
        pause_sounds_for_update()
        _start_query_op(self, bg, on_done, on_failed)

    def _on_latest_release_update(self):
        if not self._releases:
            return
        r = self._releases[0]
        self._run_update(
            lambda progress_cb: _download_zip_to_temp(r["zipball_url"], progress_cb),
            f"latest release ({r['name']})",
            source_type="release",
            source_name=r["name"],
            commit_sha=r["name"],
            published_at=r.get("published_at"),
        )

    def _on_release_update(self):
        data = self.release_combo.currentData()
        if data:
            self._run_update(
                lambda progress_cb: _download_zip_to_temp(
                    data["zipball_url"], progress_cb
                ),
                f"release {data['name']}",
                source_type="release",
                source_name=data["name"],
                commit_sha=data["name"],
                published_at=data.get("published_at"),
            )

    def _on_dev_install(self):
        source = self.source_combo.currentData()
        if source == "main":
            self._run_update(
                lambda progress_cb: _download_branch_zip("main", progress_cb),
                "latest main",
                source_type="branch",
                source_name="main",
            )
        elif source == "pr":
            data = self.target_combo.currentData()
            if data:
                self._run_update(
                    lambda progress_cb: _download_pr_zip(data["head_sha"], progress_cb),
                    f"PR #{data['number']} ({data['title']})",
                    source_type="pr",
                    source_name=str(data["number"]),
                    commit_sha=data["head_sha"],
                    extra_warning=(
                        "WARNING: Anyone can open a pull request. This code is "
                        "unreviewed and unreleased — installing it runs unverified "
                        "code on your device. Please proceed if you trust this PR. "
                        "Use at your own risk."
                    ),
                )
        elif source == "branch":
            data = self.target_combo.currentData()
            if data:
                self._run_update(
                    lambda progress_cb: _download_branch_zip(data["name"], progress_cb),
                    f"branch {data['name']}",
                    source_type="branch",
                    source_name=data["name"],
                )
        elif source == "tag":
            data = self.target_combo.currentData()
            if data:
                self._run_update(
                    lambda progress_cb: _download_zip_to_temp(
                        data["zipball_url"], progress_cb
                    ),
                    f"tag {data['name']}",
                    source_type="tag",
                    source_name=data["name"],
                    commit_sha=data["name"],
                    # Every tag the picker offers names a published release, and
                    # installs byte-identical code to the Releases tab. Date it
                    # the same way, or the tag's (earlier) commit timestamp lets
                    # the AnkiWeb upload look newer than the code just installed.
                    published_at=published_at_for_tag(data["name"], self._releases),
                )
