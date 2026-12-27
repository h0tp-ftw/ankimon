"""The move-selection web page and its host: one dialog, three questions.

Deliberately independent of the web shell in ``ankimon_items_web.shop_obj`` —
that QDialog carries every shop/profile/PC screen behind one nav menu, and a
dialog that interrupts the battle loop must not depend on the shell or its
bridges booting. This module owns its own ``QWebEngineProfile``, view,
channel and theme handling, and it is the only place that knows
``move_selection.html``.

The host is created once and kept for the session: building a browser engine
per review would stall the battle loop it interrupts. :mod:`move_selection`
calls :func:`open_choose_move` / :func:`open_replace_attack` /
:func:`open_moveset` and runs the returned dialog through its modal
mechanism; when QtWebEngine cannot host the page these return None and the
native dialogs there take over.
"""

import json

from PyQt6.QtCore import QEventLoop, QObject, Qt, QTimer, QUrl, pyqtSlot
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import QDialog, QVBoxLayout

from ...functions.gui_functions import set_window_icon
from ...localized_text import type_name
from ...move_names import format_move_description, format_move_name, normalize_move_id
from ...resources import addon_dir
from ...services import services
from ...ui_port import FLEE_CHOICE
from ...utils import is_alive
from .move_selection import MAX_MOVES, _lookup_move

# QtWebEngine ships separately from PyQt6 (and only inside Anki's runtime for
# users). Without it this module still imports; the dialogs just stay native.
try:
    from PyQt6.QtWebChannel import QWebChannel
    from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineScript
    from PyQt6.QtWebEngineWidgets import QWebEngineView

    WEB_ENGINE_AVAILABLE = True
except Exception:  # pragma: no cover - depends on the installed Qt packages
    WEB_ENGINE_AVAILABLE = False


def _translate(key, fallback, **kwargs):
    """Translate ``key`` through ``services.translator``, else the English text."""
    translator = getattr(services, "translator", None)
    if translator is not None:
        try:
            return translator.translate(key, **kwargs)
        except Exception:
            pass
    return fallback.format(**kwargs)


# ---------------------------------------------------------------------------
# What the page is told: one payload per question, rows shaped like the
# Pokémon PC's move table (pc_data._move) so both read alike.
# ---------------------------------------------------------------------------


def _move_row(move, labels=None):
    """One table row for a raw move id. An unknown move shows its name only."""
    move = str(move)
    data = _lookup_move(move) or {}
    type_ = str(data.get("type") or "").lower()
    category = str(data.get("category") or "").lower()
    labels = labels or _labels()
    accuracy = data.get("accuracy")
    about = data.get("desc") or ""
    if len(about) > 170:  # More than there is room for in the help line.
        about = data.get("shortDesc") or ""
    return {
        "id": move,
        "n": format_move_name(move),
        "t": type_,
        "tn": type_name(type_) if type_ else "—",
        "cat": labels.get(category, category or "—"),
        "power": str(data.get("basePower") or "—"),
        # True means that the move never misses.
        "acc": "—" if accuracy in (None, True) else str(accuracy),
        "pp": data.get("pp"),
        "desc": format_move_description(move, about),
    }


def _labels():
    """The column headings and category words, in the player's language."""
    return {
        "power": _translate("move_power", "Power"),
        "accuracy": _translate("move_accuracy", "Accuracy"),
        "physical": _translate("move_physical", "Physical"),
        "special": _translate("move_special", "Special"),
        "status": _translate("move_status", "Status"),
    }


def choose_move_payload(attacks):
    """What the battle's move choice shows: the moves, then fleeing."""
    labels = _labels()
    return {
        "mode": "choose",
        "title": _translate("choose_move", "Choose a move"),
        "moves": [_move_row(move, labels) for move in attacks],
        "flee": {
            "id": FLEE_CHOICE,
            "n": _translate("reviewer_flee", "Flee"),
            "desc": _translate("choose_move_flee", "Run from the battle."),
        },
        "labels": labels,
    }


def replace_attack_payload(attacks, new_attack):
    """What replacing a move asks: which of these to forget for the new one."""
    labels = _labels()
    return {
        "mode": "replace",
        "title": "Select which Attack to Replace with "
        + format_move_name(new_attack),
        "moves": [_move_row(move, labels) for move in attacks],
        # Rejecting is leaving: the framed button at the top right says so.
        "labels": {**labels, "close": "Reject Attack", "cancel": "Reject Attack"},
    }


def moveset_payload(pokemon_name, attacks, new_attacks):
    """What the level-up checklist shows: current moves kept, new ones offered.

    Legacy/traded records can contain multiple spellings of one move. Each
    identity is shown once, as a current move when the Pokémon has it —
    the same layout the native :class:`MovesetDialog` builds.
    """
    labels = _labels()
    seen = set()
    current, offered = [], []
    for move, target in (
        *[(move, current) for move in attacks],
        *[(move, offered) for move in new_attacks],
    ):
        key = normalize_move_id(move)
        if key in seen:
            continue
        seen.add(key)
        target.append(_move_row(move, labels))

    # Only the first letter: display names and nicknames ("Mr. Mime",
    # "McQueen") keep their own casing.
    display_name = str(pokemon_name)
    display_name = display_name[:1].upper() + display_name[1:]
    names = ", ".join(row["n"] for row in offered)
    return {
        "mode": "moveset",
        "title": f"{display_name} wants to learn new moves",
        "lead": (
            f"{display_name} can learn {names}!\n"
            f"Choose exactly {MAX_MOVES} moves to keep. Unchecked moves can be "
            "learned later in the Pokémon PC."
        ),
        "moves": current,
        "new_moves": offered,
        "max": MAX_MOVES,
        "labels": {
            **_labels(),
            "current": "Current moves:",
            "new": "New moves:",
            "confirm": "Confirm",
            "cancel": "Keep current moves",
            "close": "Keep current moves",
            "counter": "moves selected",
        },
    }


# ---------------------------------------------------------------------------
# The host. Only defined when QtWebEngine is present.
# ---------------------------------------------------------------------------

_dialog = None
_theme_handler = None


def web_dialog():
    """The shared dialog, created on first use; None when the page can't run."""
    global _dialog
    if not WEB_ENGINE_AVAILABLE:
        return None
    if is_alive(_dialog):
        if getattr(_dialog, "_load_failed", False):
            _dialog.retry()  # Give the page another chance before the native fallback.
        return _dialog
    try:
        from aqt import mw

        parent = mw
    except Exception:
        parent = None
    try:
        _dialog = MoveSelectionWebDialog(parent=parent)
    except Exception:
        _dialog = None
        return None
    _subscribe_to_anki_theme(_dialog)
    return _dialog


def open_choose_move(attacks, parent=None):
    """Queue the battle's move choice on the shared dialog."""
    dialog = web_dialog()
    if dialog is None:
        return None
    dialog.ask(choose_move_payload(attacks))
    return dialog


def open_replace_attack(attacks, new_attack, parent=None):
    """Queue the replace-a-move question on the shared dialog."""
    dialog = web_dialog()
    if dialog is None:
        return None
    dialog.ask(replace_attack_payload(attacks, new_attack))
    return dialog


def open_moveset(pokemon_name, attacks, new_attacks, parent=None):
    """Queue the level-up checklist on the shared dialog."""
    dialog = web_dialog()
    if dialog is None:
        return None
    dialog.ask(moveset_payload(pokemon_name, attacks, new_attacks))
    return dialog


if WEB_ENGINE_AVAILABLE:

    class MoveSelectionPage(QWebEnginePage):
        """A page whose console warnings land in Ankimon's log."""

        def __init__(self, profile, view):
            super().__init__(profile, view)

        def javaScriptConsoleMessage(self, level, message, line, source):
            if level == QWebEnginePage.JavaScriptConsoleMessageLevel.InfoMessageLevel:
                return
            logger = getattr(services, "logger", None)
            if logger is not None:
                logger.log("warning", f"Move selection page: {message} ({source}:{line})")

    class MoveSelectionBridge(QObject):
        """What the page may do: pick one move, confirm a set, or cancel."""

        def __init__(self, dialog):
            super().__init__()
            self._dialog = dialog

        @pyqtSlot(str)
        def choose(self, move_id):
            self._dialog.finish_choice(str(move_id))

        @pyqtSlot(str)
        def chooseMoveset(self, moves_json):
            self._dialog.finish_moveset(moves_json)

        @pyqtSlot()
        def cancel(self):
            self._dialog.finish_cancel()

    class MoveSelectionWebDialog(QDialog):
        """A QDialog hosting the pixel-UI move-selection page.

        One instance serves every question for the whole session (it is
        ``persistent``): run_modal() hides it instead of deleting it, so the
        page keeps its loaded scripts and the next review pays no boot cost.

        The moveset question shows as a frameless pop-up (like the Item
        Wishlist pop-up): no system frame or background, so only the page's
        stepped box floats there. exec() first waits for the page to render
        and report its height, so the box is never seen empty or cut off.
        """

        persistent = True
        _POPUP_WIDTH = 660

        def __init__(self, parent=None):
            super().__init__(parent)
            set_window_icon(self)
            self._dialog_flags = self.windowFlags()
            self.selected_move = None
            self.selected_attack = None
            self.selected_moves = None
            self._mode = None
            self._pending = None
            self._loaded = False
            self._load_failed = False
            self._measuring = False
            self._offered = set()
            self._theme = None
            self._frameless = False

            # An isolated profile: Anki and other add-ons inject nothing here.
            self.profile = QWebEngineProfile(self)
            self._bridge = MoveSelectionBridge(self)
            self._view = QWebEngineView(self)
            self._view.setPage(MoveSelectionPage(self.profile, self._view))
            self._channel = QWebChannel(self)
            self._channel.registerObject("moves", self._bridge)
            self._view.page().setWebChannel(self._channel)
            self._view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
            self._view.setFocus()

            layout = QVBoxLayout(self)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.addWidget(self._view)

            self._view.loadFinished.connect(self._on_loaded)
            self._apply_theme()
            self.retry()

        # -- asking --------------------------------------------------------

        def ask(self, payload):
            """Prepare the next question. exec() shows it; the page answers."""
            self._mode = payload.get("mode")
            self._offered = {
                normalize_move_id(row["id"])
                for row in [*payload.get("moves", []), *payload.get("new_moves", [])]
            }
            if payload.get("flee"):
                self._offered.add(normalize_move_id(payload["flee"]["id"]))
            self.selected_move = None
            self.selected_attack = None
            self.selected_moves = None
            self.setWindowTitle(payload.get("title") or "Ankimon")
            self._measuring = False
            frameless = self._mode == "moveset"
            if frameless != self._frameless:
                self._apply_shape(frameless)
            if frameless:
                pass  # The pop-up's height arrives with the page's answer.
            else:
                self._resize_for(payload)
            self._pending = payload
            if self._loaded:
                self._push()

        def _apply_shape(self, frameless):
            """Float the checklist as a bare pop-up; keep the rest windows."""
            self._frameless = frameless
            if frameless:
                # NoDropShadowWindowHint, or its square corners show (the
                # Item Wishlist pop-up does the same).
                self.setWindowFlags(
                    Qt.WindowType.FramelessWindowHint
                    | Qt.WindowType.NoDropShadowWindowHint
                    | Qt.WindowType.Dialog
                )
                self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
                screen = self.screen()
                available = screen.availableGeometry() if screen is not None else None
                width = (
                    self._POPUP_WIDTH
                    if available is None
                    else max(420, min(self._POPUP_WIDTH, available.width() - 40))
                )
                self.setFixedSize(width, 240)
            else:
                self.setWindowFlags(self._dialog_flags)
                self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
                self.setMinimumSize(0, 0)
                self.setMaximumSize(16777215, 16777215)
            self._paint_background()

        def retry(self):
            """(Re)load the page; the queued question is pushed when it arrives."""
            self._load_failed = False
            self._loaded = False
            self._view.load(
                QUrl.fromLocalFile(
                    (addon_dir / "dialog_boxes" / "move_selection" / "move_selection.html").as_posix()
                )
            )

        def _on_loaded(self, ok):
            if not ok:
                # The page is gone for this attempt. A dialog still hidden
                # must not enter exec() at all; a visible one closes so the
                # turn ends the way a cancelled dialog does.
                self._loaded = False
                self._load_failed = True
                self._measuring = False
                self.reject()
                self._quit_wait()
                return
            self._loaded = True
            self._push()

        def _push(self):
            payload, self._pending = self._pending, None
            if payload is None:
                self._quit_wait()
                return
            data = json.dumps(payload, ensure_ascii=False)
            if self._mode == "moveset":
                # The page reports the pop-up's height as the script's value,
                # so the bare box opens at the right size and never shows an
                # empty one first. Its callback ends the readiness wait.
                self._measuring = True
                script = (
                    "if (window.initializeMoves) window.initializeMoves("
                    f"{data}); Math.ceil(document.body.getBoundingClientRect().height)"
                )
                self._view.page().runJavaScript(script, 0, self._on_height)
            else:
                js = f"if (window.initializeMoves) window.initializeMoves({data});"
                self._view.page().runJavaScript(js)
                # No callback answers this push, so end the readiness wait
                # here: the loop re-checks and sees the question in place.
                self._quit_wait()

        def _on_height(self, height):
            self._measuring = False
            if isinstance(height, (int, float)) and 50 < height < 2000:
                self.setFixedHeight(int(height))
            self._quit_wait()

        def _resize_for(self, payload):
            """Fit the windowed modes to their rows, as a pop-up fits content."""
            rows = len(payload.get("moves", [])) + len(payload.get("new_moves", []))
            if payload.get("flee"):
                rows += 1  # Fleeing isn't a move; it gets a row of its own.
            height = 240 + rows * 46
            if payload.get("lead"):
                height += 96
            self.resize(700, max(430, min(height, 780)))

        # -- the page's answers ---------------------------------------------

        def finish_choice(self, move_id):
            """One row chosen: a move to use, flee, or the move to overwrite."""
            if normalize_move_id(move_id) not in self._offered:
                return  # A stale page must not answer for the current question.
            if self._mode == "replace":
                self.selected_attack = move_id
            else:
                self.selected_move = move_id
            self.accept()

        def finish_moveset(self, moves_json):
            """Exactly MAX_MOVES distinct offered moves, in display order."""
            try:
                chosen = json.loads(moves_json)
            except Exception:
                return
            if not isinstance(chosen, list) or not all(isinstance(m, str) for m in chosen):
                return
            if len(chosen) != MAX_MOVES:
                return
            if len({normalize_move_id(m) for m in chosen}) != MAX_MOVES:
                return
            if any(normalize_move_id(m) not in self._offered for m in chosen):
                return
            self.selected_moves = chosen
            self.accept()

        def finish_cancel(self):
            self.reject()

        def _is_ready(self):
            """The page has the question, and the pop-up has its height."""
            return self._loaded and self._pending is None and not self._measuring

        def _quit_wait(self):
            callback = getattr(self, "_wait_callback", None)
            if callback is not None:
                callback()

        def exec(self):
            """Never open a modal on a half-ready page: wait, or cancel."""
            if self._load_failed and not self.isVisible():
                return QDialog.DialogCode.Rejected
            if not self._is_ready() and not self._wait_for_ready():
                return QDialog.DialogCode.Rejected
            return super().exec()

        def _wait_for_ready(self):
            """Run a nested loop until the page can show the question.

            exec() runs right after ask(), while the page may still be loading
            or measuring its pop-up. Waiting here keeps every mode free of a
            flash of an empty box. A timeout means this page will not answer,
            so the dialog says so (_load_failed): the caller opens the native
            dialog instead of losing the question to a silent cancel.
            """
            loop = QEventLoop()
            self._wait_callback = loop.quit
            watchdog = QTimer(self)
            watchdog.setSingleShot(True)
            watchdog.timeout.connect(loop.quit)
            watchdog.start(4000)
            try:
                if self._loaded and self._pending is not None:
                    self._push()
                loop.exec()
            finally:
                self._wait_callback = None
                watchdog.stop()
            if not (not self._load_failed and self._is_ready()):
                self._load_failed = True
                return False
            return True

        def showEvent(self, event):
            # Keys are answered by the page, so the view must hold the focus.
            super().showEvent(event)
            self._view.setFocus()

        # -- theme ----------------------------------------------------------

        def _apply_theme(self):
            """Show the page in the palette chosen under Settings → General."""
            from ...ankimon_items_web import web_theme

            try:
                from aqt.theme import theme_manager

                night_mode = theme_manager.night_mode
            except Exception:
                night_mode = False
            settings = getattr(services, "settings", None)
            try:
                choice = (
                    settings.get("gui.web_theme", web_theme.MATCH_ANKI)
                    if settings is not None
                    else web_theme.MATCH_ANKI
                )
            except Exception:
                choice = web_theme.MATCH_ANKI
            theme = web_theme.resolve_theme(choice, night_mode)
            if theme == self._theme:
                return
            self._theme = theme
            source = web_theme.theme_script(theme)
            self._run_on_page_creation(source)
            self._paint_background()
            if self._loaded:
                self._view.page().runJavaScript(source)

        def _paint_background(self):
            """The bare pop-up shows only its box; the rest paint the window."""
            if self._frameless:
                self.setStyleSheet("")
                self._view.page().setBackgroundColor(QColor(0, 0, 0, 0))
                return
            from ...ankimon_items_web import web_theme

            background = web_theme.WINDOW_BACKGROUND[self._theme or "dark"]
            # Paint the dialog from the first frame, before the page renders.
            self.setStyleSheet(f"MoveSelectionWebDialog {{ background-color: {background}; }}")
            self._view.page().setBackgroundColor(QColor(background))

        def _run_on_page_creation(self, source):
            """Run ``source`` in pages loaded from now on, before they paint."""
            scripts = self.profile.scripts()
            for script in scripts.find("ankimon-move-selection-theme"):
                scripts.remove(script)
            script = QWebEngineScript()
            script.setName("ankimon-move-selection-theme")
            script.setSourceCode(source)
            script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
            script.setWorldId(QWebEngineScript.ScriptWorldId.ApplicationWorld)
            scripts.insert(script)

    def _subscribe_to_anki_theme(dialog):
        """Re-paint the page when Anki's theme changes; one handler at a time."""
        global _theme_handler
        try:
            from aqt.gui_hooks import theme_did_change
        except Exception:
            return
        # The handler is recorded on the services registry so that a rebuilt
        # dialog replaces the previous dialog's handler (see reviewer_obj.py).
        record = "_move_selection_theme_handler"
        previous = getattr(services, record, None)
        if previous is not None:
            try:
                theme_did_change.remove(previous)
            except (ValueError, AttributeError):
                pass
        _theme_handler = dialog._apply_theme
        setattr(services, record, _theme_handler)
        theme_did_change.append(_theme_handler)
