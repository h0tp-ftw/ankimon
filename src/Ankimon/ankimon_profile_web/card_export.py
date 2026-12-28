"""Export the trainer card from the Profile screen as a picture.

The page draws the card on a canvas (``trainer-card.js``). A canvas that has used
a local file can't be read back, so Python hands the page its pictures as data
URLs. The finished PNG comes back here for the clipboard, a file and a badge.

Qt is imported inside the functions, so that this module loads without it.
"""

import base64
import binascii
import ntpath
import re
import unicodedata
from datetime import date
from pathlib import Path
from urllib.error import URLError
from urllib.parse import unquote, urlsplit
from urllib.request import url2pathname

PNG_PREFIX = "data:image/png;base64,"
MAX_PNG_BYTES = 12 * 1024 * 1024
# Badge pictures are 400 px wide, take over half a megabyte each and are drawn small.
MAX_PICTURE_SIZE = 192
MAX_NAME_LENGTH = 60


def _configured_unc_path(parsed, folder):
    """Return a UNC path only when its server/share is inside the configured root."""
    authority = parsed.netloc
    raw_path = unquote(parsed.path)
    if (
        not authority
        or any(char in authority for char in "\\/:@")
        or not raw_path.startswith("/")
        or raw_path.startswith("//")
    ):
        return None
    root = ntpath.normpath(str(folder))
    if not ntpath.splitdrive(root)[0].startswith("\\\\"):
        return None
    candidate = ntpath.normpath(
        "\\\\" + authority + "\\" + raw_path.lstrip("/").replace("/", "\\")
    )
    try:
        common = ntpath.commonpath((ntpath.normcase(candidate), ntpath.normcase(root)))
    except ValueError:
        return None
    return candidate if common == ntpath.normcase(root) else None


def picture_file(url, addon_dir, user_path):
    """The file behind a picture path that the Profile page uses."""
    if not isinstance(url, str) or not url:
        return None
    if url[:5].lower() == "file:":
        try:
            parsed = urlsplit(url)
        except ValueError:
            return None
        if parsed.scheme == "file":
            if parsed.query or parsed.fragment:
                return None
            folder = Path(user_path) / "sprites"
            if parsed.netloc not in ("", "localhost"):
                unc_path = _configured_unc_path(parsed, folder)
                if unc_path is None:
                    return None
                path = Path(unc_path).resolve()
            else:
                decoded_path = unquote(parsed.path)
                if decoded_path.startswith(("//", "\\\\")):
                    return None
                try:
                    decoded_path = url2pathname(parsed.path)
                except (OSError, URLError, ValueError):
                    return None
                if decoded_path.startswith(("//", "\\\\")):
                    return None
                path = Path(decoded_path).resolve()
            folder = folder.resolve()
            return path if path.is_relative_to(folder) else None

    for prefix, folder in (
        ("../user_files/sprites/", Path(user_path) / "sprites"),
        ("../addon_sprites/", Path(addon_dir) / "addon_sprites"),
    ):
        if url and url.startswith(prefix):
            name = url[len(prefix) :]
            # On Windows these can lead to another drive, or to a computer in the network.
            if name.startswith("/") or "\\" in name or ":" in name:
                return None
            path = (folder / name).resolve()
            return path if path.is_relative_to(folder.resolve()) else None
    return None


def _data_url(path):
    """A picture file as a data URL, or "" if it can't be read."""
    from PyQt6.QtCore import QBuffer, QIODevice, Qt
    from PyQt6.QtGui import QImage

    image = QImage(path)
    if image.isNull():
        return ""
    if max(image.width(), image.height()) > MAX_PICTURE_SIZE:
        image = image.scaled(
            MAX_PICTURE_SIZE,
            MAX_PICTURE_SIZE,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return PNG_PREFIX + base64.b64encode(bytes(buffer.data())).decode()


def card_images(data, addon_dir, user_path):
    """The pictures on the card as ``{page path: data URL}``. Missing ones are left out."""
    urls = [data.get("sprite_url"), (data.get("favorite") or {}).get("sprite")]
    urls += [pokemon.get("sprite") for pokemon in data.get("team") or []]
    urls += [
        badge["sprite"]
        for badge in data.get("badge_grid") or []
        if badge["unlocked"]
    ]
    images = {}
    for url in dict.fromkeys(filter(None, urls)):
        path = picture_file(url, addon_dir, user_path)
        if path and path.is_file():
            images[url] = _data_url(str(path))
    return {url: image for url, image in images.items() if image}


def pictures_folder():
    """Where cards are saved. macOS asks for permission to use Downloads, but not this."""
    from PyQt6.QtCore import QStandardPaths

    place = QStandardPaths.StandardLocation.PicturesLocation
    return Path(QStandardPaths.writableLocation(place)) / "Ankimon"


def _file_name(trainer_name):
    """The trainer's name without what Windows, macOS or Linux forbid in a file name."""
    name = unicodedata.normalize("NFC", trainer_name or "")
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f\x7f]', "", name)
    return name[:MAX_NAME_LENGTH].strip(" .") or "Trainer"


def save_png(png, trainer_name, folder):
    """Write the card to a new file, for example ``Rowan 2026-12-22 (2).png``."""
    stem = f"{_file_name(trainer_name)} {date.today().isoformat()}"
    folder.mkdir(parents=True, exist_ok=True)
    for number in range(1, 1000):
        path = folder / f"{stem}{f' ({number})' if number > 1 else ''}.png"
        try:
            file = open(path, "xb")  # Never replaces a picture.
        except FileExistsError:
            continue
        try:
            with file:
                file.write(png)
        except OSError:
            path.unlink()  # Half a picture, for example on a full disk.
            raise
        return path
    raise OSError("too many cards from today")


def export_card(data_url, trainer_name):
    """Copy the card to the clipboard and save it. Reports what worked."""
    from PyQt6.QtGui import QImage
    from PyQt6.QtWidgets import QApplication

    failed = {"ok": False, "message": "The card could not be made. Please try again."}
    if not str(data_url).startswith(PNG_PREFIX) or len(data_url) > MAX_PNG_BYTES * 2:
        return failed
    try:
        png = base64.b64decode(data_url[len(PNG_PREFIX) :], validate=True)
    except (binascii.Error, ValueError):
        return failed
    image = QImage()
    if len(png) > MAX_PNG_BYTES or not image.loadFromData(png, "PNG"):
        return failed

    clipboard = QApplication.clipboard()
    clipboard.setImage(image)
    # Another program can hold the clipboard, and setImage does not say so.
    copied = clipboard.mimeData() is not None and clipboard.mimeData().hasImage()
    saved = ""
    try:
        saved = str(save_png(png, trainer_name, pictures_folder()))
    except OSError as e:
        print(f"[Ankimon] profile: the trainer card was not saved: {e}")
    if not copied and not saved:
        return failed
    return {"ok": True, "copied": copied, "saved": saved, "new_badge": ""}
