"""The pop-up that celebrates a review streak, and saves it as a picture or a video."""

import random
import subprocess
import sys
import tempfile
from pathlib import Path

from aqt import gui_hooks, mw
from aqt.operations import QueryOp
from aqt.utils import showWarning, tooltip
from PyQt6.QtCore import QRect, QSize, Qt, QTimer
from PyQt6.QtGui import QColor, QImage, QPainter, QPixmap
from PyQt6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QHBoxLayout,
    QMenu,
    QVBoxLayout,
    QWidget,
)

from ..functions.gif_writer import write_gif
from ..functions.streak import is_milestone, read_streak, years_line
from ..pyobj.pixel_qt import (
    PixelDialog,
    RoundButton,
    pixel_font,
    theme,
    window_color,
)
from ..resources import trainer_sprites_path
from ..services import services
from ..study_day import study_day_key

SIZE = QSize(460, 320)
FRAMES, FRAME_MS = 36, 70
CONFETTI = ("cursor", "hp", "accent-blue", "shiny", "danger")
VIDEO_SECONDS = 60  # How long mpv may take

_HANDLER_RECORD = "_streak_popup_handler"


class StreakScene(QWidget):
    """The picture itself. Frame ``FRAMES`` looks like frame 0, so that it repeats."""

    def __init__(self, days, sprites, parent=None):
        super().__init__(parent)
        self.setFixedSize(SIZE)
        self.days = days
        self.sprites = sprites
        self.show_sprites = True
        self.frame = 0
        draw = random.Random(days)
        self.confetti = [
            (
                draw.random(),
                draw.random(),
                draw.randint(1, 2),
                draw.choice((6, 8, 10)),
                draw.choice(CONFETTI),
            )
            for _ in range(70 if days else 0)
        ]
        line = f"{days:,} {'day' if days == 1 else 'days'} in a row"
        self.setAccessibleName(line if days else "No streak found")

    def advance(self):
        self.frame = (self.frame + 1) % FRAMES
        self.update()

    def paintEvent(self, _event):
        painter = QPainter(self)
        self.draw(painter, self.frame)
        painter.end()

    def draw(self, painter, frame):
        palette = theme()
        width, height = SIZE.width(), SIZE.height()
        painter.fillRect(QRect(0, 0, width, height), window_color())
        words = QRect(130, 150 if self.show_sprites and self.sprites else 70, 200, 160)
        for x, y, speed, side, name in self.confetti:
            # Each piece falls a whole number of times while the picture runs once.
            fall = (y + speed * frame / FRAMES) % 1
            sway = (frame * speed // 6) % 2 * 4
            piece = QRect(
                round(x * (width - side)) + sway,
                round(fall * (height + side)) - side,
                side,
                side // 2 if (frame // 3 + side) % 2 else side,
            )
            if not words.intersects(piece):
                painter.fillRect(piece, QColor(palette[name]))
        if not self.days:
            self._middle(painter, 130, 40, "No streak found", 24, "text-bright")
            self._middle(painter, 176, 24, "Review a card today to start one.", 15)
            return
        top = 24
        if self.show_sprites and self.sprites:
            self._draw_sprites(painter, top, frame)
            top += 132
        else:
            top += 50
        self._middle(painter, top, 84, f"{self.days:,}", 66, "cursor")
        word = "day" if self.days == 1 else "days"
        self._middle(painter, top + 86, 34, f"{word} in a row", 24, "text-bright")
        years = years_line(self.days)
        if years:
            self._middle(painter, top + 122, 28, years, 18)

    def _middle(self, painter, top, height, text, size, color="text-main"):
        """A centered line."""
        painter.setFont(pixel_font(size, True))
        box = QRect(0, top, SIZE.width(), height)
        align = Qt.AlignmentFlag.AlignCenter
        painter.setPen(QColor(theme()[color]))
        painter.drawText(box, align, text)

    def _draw_sprites(self, painter, top, frame):
        side, gap = 120, 20
        left = (SIZE.width() - len(self.sprites) * (side + gap) + gap) // 2
        for number, sprite in enumerate(self.sprites):
            picture = sprite.scaled(
                side,
                side,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.FastTransformation,
            )
            hop = 6 if (frame // 6 + number) % 2 else 0
            painter.drawPixmap(
                left + number * (side + gap) + (side - picture.width()) // 2,
                top + side - picture.height() - hop,
                picture,
            )

    def image(self, frame):
        picture = QImage(SIZE, QImage.Format.Format_RGB32)
        painter = QPainter(picture)
        self.draw(painter, frame)
        painter.end()
        return picture


def gif_frame(image):
    """The palette and the pixels of a picture, as ``write_gif`` takes them."""
    small = image.convertToFormat(
        QImage.Format.Format_Indexed8, Qt.ImageConversionFlag.ThresholdDither
    )
    palette = [(c >> 16 & 255, c >> 8 & 255, c & 255) for c in small.colorTable()]
    data, line = small.constBits().asstring(small.sizeInBytes()), small.bytesPerLine()
    rows = (data[y * line :][: small.width()] for y in range(small.height()))
    return palette, b"".join(rows)


def _player_sprites():
    """The player's trainer and their main Pokémon."""
    from ..functions.sprite_functions import get_sprite_path

    if services.settings.get("gui.show_sprites_across_ankimon") is False:
        return []
    paths = [trainer_sprites_path / f"{services.settings.get('trainer.sprite')}.png"]
    pokemon = services.main_pokemon
    try:
        paths.append(
            get_sprite_path(
                "front",
                "png",
                pokemon.id,
                pokemon.shiny,
                pokemon.gender,
                individual=pokemon,
            )
        )
    except (AttributeError, TypeError, ValueError, OSError):
        pass  # No main Pokémon yet
    pictures = (QPixmap(str(path)) for path in paths)
    return [picture for picture in pictures if not picture.isNull()]


def _mpv():
    """Anki's own video player, which can write videos too. None if it is missing."""
    try:
        from aqt.sound import _packagedCmd
    except ImportError:
        return None
    command, env = _packagedCmd(["mpv"])
    try:
        subprocess.run(
            [*command, "--version"], env=env, timeout=10, check=True, **_quiet()
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return command, env


def _quiet():
    options = {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
    }
    if sys.platform == "win32":
        options["creationflags"] = subprocess.CREATE_NO_WINDOW
    return options


def write_video(path, frames):
    """Write an MP4 that runs three times. Runs outside the main thread."""
    found = _mpv()
    if found is None:
        raise OSError("Anki's video player is missing")
    command, env = found
    with tempfile.TemporaryDirectory() as folder:
        gif = Path(folder) / "streak.gif"
        write_gif(gif, SIZE.width(), SIZE.height(), frames, FRAME_MS // 10)
        for codec in ("libx264", "h264_mf", "h264_videotoolbox", "mpeg4"):
            video = Path(folder) / f"{codec}.mp4"
            subprocess.run(
                [
                    *command,
                    "--no-config",
                    str(gif),
                    f"--o={video}",
                    f"--ovc={codec}",
                    "--ovcopts=b=4000k",
                    "--vf=format=yuv420p",
                    "--loop-file=2",
                    "--no-audio",
                ],
                env=env,
                timeout=VIDEO_SECONDS,
                check=False,
                **_quiet(),
            )
            if video.is_file() and video.stat().st_size > 1000:
                Path(path).write_bytes(video.read_bytes())
                return
    raise OSError("Anki's video player can't write videos here")


class StreakDialog(PixelDialog):
    def __init__(self, days, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Streak")
        self.setFixedWidth(SIZE.width())
        self.body.setContentsMargins(0, 0, 0, 14)
        self.scene = StreakScene(days, _player_sprites(), self)
        self.scene.show_sprites = (
            services.settings.get("leaderboard.streak_trainer") is not False
        )
        self.body.addWidget(self.scene)

        below = QVBoxLayout()
        below.setContentsMargins(26, 4, 26, 0)
        below.setSpacing(10)
        self.body.addLayout(below)
        for key, text in (
            ("leaderboard.streak_popup", "Pop up when I reach a milestone"),
            ("leaderboard.streak_trainer", "Show my trainer"),
        ):
            box = QCheckBox(text)
            box.setFont(pixel_font(14))
            box.setChecked(services.settings.get(key) is not False)
            box.toggled.connect(lambda on, key=key: self._set(key, on))
            below.addWidget(box)
        buttons = QHBoxLayout()
        below.addLayout(buttons)
        buttons.addStretch()
        if days:
            self.save_button = RoundButton("Save")
            self.save_button.clicked.connect(
                lambda: self._save_menu(
                    self.save_button.mapToGlobal(self.save_button.rect().bottomLeft())
                )
            )
            buttons.addWidget(self.save_button)
            self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            self.customContextMenuRequested.connect(
                lambda at: self._save_menu(self.mapToGlobal(at))
            )
        close = RoundButton("Close")
        close.clicked.connect(self.accept)
        close.setDefault(True)
        buttons.addWidget(close)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.scene.advance)
        if days:
            self.timer.start(FRAME_MS)

    def _set(self, key, on):
        services.settings.set(key, on)
        if key == "leaderboard.streak_trainer":
            self.scene.show_sprites = on
            self.scene.update()

    def _save_menu(self, at):
        menu = QMenu(self)
        for text, kind in (("Picture", "jpg"), ("GIF", "gif"), ("Video", "mp4")):
            menu.addAction(text, lambda kind=kind: self._save(kind))
        menu.popup(at)

    def _save(self, kind):
        path, _ = QFileDialog.getSaveFileName(
            self, "Save", f"streak-{self.scene.days}.{kind}", f"*.{kind}"
        )
        if path:
            self.save_to(path, kind)

    def save_to(self, path, kind):
        def failed(error):
            showWarning(f"It could not be saved: {error}", parent=parent)

        # The dialog can close before a video is done.
        parent = self.parentWidget() or mw
        if kind == "jpg":
            if not self.scene.image(self.scene.frame).save(path, "JPG", 95):
                failed("the file can't be written")
            return
        frames = [gif_frame(self.scene.image(n)) for n in range(FRAMES)]

        def write(_col):
            if kind == "mp4":
                write_video(path, frames)
            else:
                width, height = SIZE.width(), SIZE.height()
                write_gif(path, width, height, frames, FRAME_MS // 10)

        QueryOp(
            parent=parent,
            op=write,
            success=lambda _none: tooltip("Saved", parent=parent),
        ).failure(failed).without_collection().with_progress(
            "Saving…"
        ).run_in_background()


def _open(days):
    dialog = StreakDialog(days, mw)
    dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    dialog.open()
    return dialog


def show_streak():
    """Show the streak from the menu, whatever it is."""
    QueryOp(
        parent=mw, op=read_streak, success=lambda answer: _open(answer[0])
    ).run_in_background()


def after_reviews():
    """Celebrate a milestone once a study day, after the player's reviews."""
    settings = services.settings
    if settings is None or settings.get("leaderboard.streak_popup") is False:
        return
    if settings.get("leaderboard.streak_shown") == study_day_key():
        return

    def ask():
        # Anki can leave the reviewer because the profile closes.
        if mw.col is None or mw.state not in ("deckBrowser", "overview"):
            return
        # A failure is silent: nobody asked for this pop-up.
        QueryOp(parent=mw, op=read_streak, success=celebrate).failure(
            lambda error: print(f"Ankimon: Could not read the streak: {error}")
        ).run_in_background()

    def celebrate(answer):
        days, today = answer
        if not (today and is_milestone(days)) or mw.state == "review":
            return
        if settings.get("leaderboard.streak_shown") == study_day_key():
            return
        settings.set("leaderboard.streak_shown", study_day_key())
        _open(days)

    mw.progress.single_shot(500, ask, False)


def register_streak_popup():
    """Add the hook once, also after a reload."""
    hook = gui_hooks.reviewer_will_end
    old = getattr(services, _HANDLER_RECORD, None)
    if old is not None:
        hook.remove(old)
    hook.append(after_reviews)
    setattr(services, _HANDLER_RECORD, after_reviews)
