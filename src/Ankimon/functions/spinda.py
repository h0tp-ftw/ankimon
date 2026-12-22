"""Spinda's face spots: every individual gets its own pattern, as in the games.

A 32-bit personality value holds four bytes, one per spot. The low nibble of a
byte moves its spot 0-15 pixels right and the high nibble 0-15 pixels down; the
face's outline and features are never painted over. Same scheme as the painter at
https://wokann.github.io/Tool/Spinda_Painter/, but with the spot shapes and
positions of Pokémon Platinum, whose Spinda head our static sprite shares.

The animated front sprite is a render of a 3D model with a pattern already on it.
``spinda_spot_map.png`` says, for each of its pixels, which point of the static
sprite's head it shows, so the same spots can replace that pattern in every frame.
``harness/build_spinda_spot_map.py`` made the map. The back sprites show no face
and keep their pattern.
"""

import hashlib
import os
import struct
import threading

from ..resources import addon_dir

SPINDA_ID = 327

_STATS = ("hp", "atk", "def", "spa", "spd", "spe")

# Each spot: (top row, ((first x, last x) of every row)), with both offsets at 8.
_SPOTS = (
    (15, ((27, 30), (26, 31), (25, 32), (25, 32), (25, 32), (25, 32), (26, 31), (27, 30))),
    (17, ((51, 54), (50, 55), (49, 56), (49, 56), (49, 56), (49, 56), (50, 55), (51, 54))),
    (33, ((30, 32), (29, 33), (28, 34), (28, 34), (28, 34), (28, 34), (28, 34), (29, 33), (30, 32))),
    (33, ((43, 45), (41, 47), (40, 48), (40, 48), (40, 48), (40, 48), (40, 48), (40, 48), (41, 47), (43, 45))),
)  # fmt: skip

# Where Platinum's 80x80 sprite sits in our 96x96 one.
_SPRITE_OFFSET = (6, 8)

# The head's last row, in Platinum's coordinates. The chin shares it with the
# neck, which has the same colours but takes no spots.
_CHIN_ROW, _CHIN_X = 47, range(35, 40)

# Fur colour -> spot colour of the same shade, as opaque ARGB.
_NORMAL_COLORS = {0xFFE6D5A4: 0xFFEE524A, 0xFFCDA473: 0xFFBD4A31}
_SHINY_COLORS = {0xFFE6D5A4: 0xFFA4CD10, 0xFFCDA473: 0xFF7B9C00}

# The spot map has one cell per animation frame, in rows of _MAP_COLUMNS. A
# pixel's red and green are twice its x and y on the static sprite. Blue is 0
# where nothing may be painted, else the part it belongs to (head or an ear).
SPOT_MAP_PATH = addon_dir / "addon_files" / "spinda_spot_map.png"
_MAP_COLUMNS, _MAP_FRAMES = 10, 80
_GIF_FRAMES = 79

# Each animation's own spot colours -> the fur below them, then fur -> spots.
_GIF_NORMAL_FUR = {
    0xFFE37272: 0xFFF0E5D6,
    0xFFB05552: 0xFFB2A291,
    0xFFE1A89F: 0xFFEADFD1,
    0xFF4B2524: 0xFF49423D,
    0xFF7D4241: 0xFF615C56,
}
_GIF_NORMAL_SPOT = {
    0xFFF9EFDF: 0xFFE37272,
    0xFFF0E5D6: 0xFFE37272,
    0xFFEADFD1: 0xFFE37272,
    0xFFDFCDBF: 0xFFE37272,
    0xFFCCBFAF: 0xFFB05552,
    0xFFB2A291: 0xFFB05552,
    0xFF49423D: 0xFF4B2524,
    0xFF615C56: 0xFF7D4241,
    0xFF918178: 0xFF7D4241,
}
_GIF_SHINY_FUR = {
    0xFFAEBF59: 0xFFF0E5D6,
    0xFF94A049: 0xFFCEC1B1,
    0xFF7C843B: 0xFFB0A190,
    0xFFC1CA82: 0xFFEADFD0,
    0xFF878A55: 0xFFBFB2A2,
}
_GIF_SHINY_SPOT = {
    0xFFF9EFDF: 0xFFAEBF59,
    0xFFF0E5D6: 0xFFAEBF59,
    0xFFEADFD0: 0xFFAEBF59,
    0xFFDAD3BB: 0xFFAEBF59,
    0xFFCEC1B1: 0xFF94A049,
    0xFFBFB2A2: 0xFF94A049,
    0xFFB0A190: 0xFF7C843B,
}


def personality_from_ivs(ivs):
    """The 32-bit value that places an individual's spots, or None without IVs.

    Derived from the IVs because they alone stay with a Pokémon for life: a
    catch or a trade gives it a new ``individual_id``, but the wild Spinda, the
    caught one and the traded one must look the same. Needs nothing saved, so
    Spinda caught before this existed have a pattern too.

    Nothing may therefore rewrite a caught Pokémon's IVs. If Bottle Caps are
    added, do as the games do: keep the original IVs, record which stats were
    trained, and treat those as 31 only when calculating stats.
    """
    if not isinstance(ivs, dict) or not ivs:
        return None
    values = []
    for stat in _STATS:
        # Same defaults and bounds as PokemonObject, so that a saved record and
        # the object loaded from it agree.
        try:
            values.append(max(0, min(31, int(ivs.get(stat, 15)))))
        except (TypeError, ValueError, OverflowError):
            values.append(15)
    # Hashed, so that similar IVs do not give similar faces.
    return int.from_bytes(hashlib.sha256(bytes(values)).digest()[:4], "little")


def spot_pixels(personality):
    """Sprite pixels the four spots cover; only the fur among them is painted."""
    pixels = set()
    for index, (top, rows) in enumerate(_SPOTS):
        offsets = (personality >> (8 * index)) & 0xFF
        dx, dy = (offsets & 0xF) - 8, (offsets >> 4) - 8
        for y, (first, last) in enumerate(rows, top + dy):
            for x in range(first + dx, last + dx + 1):
                if y < _CHIN_ROW or (y == _CHIN_ROW and x in _CHIN_X):
                    pixels.add((x + _SPRITE_OFFSET[0], y + _SPRITE_OFFSET[1]))
    return pixels


def is_painted(target, *sources):
    """Whether ``target`` exists and none of its ``sources`` was updated since."""
    try:
        return os.path.getmtime(target) >= max(map(os.path.getmtime, sources))
    except OSError:
        return False


def _replace_file(target, write):
    """Create ``target`` with ``write(path)``, which returns False on failure.

    Lookups run on several threads, so never expose a half-written file.
    """
    temporary = f"{target}.{os.getpid()}-{threading.get_ident()}.tmp"
    try:
        os.makedirs(os.path.dirname(target), exist_ok=True)
        if write(temporary) is False:
            return False
        os.replace(temporary, target)
        return True
    except OSError:
        return False
    finally:
        try:
            os.unlink(temporary)
        except OSError:
            pass


def write_spotted_sprite(source, target, personality, shiny):
    """Paint ``source`` into ``target``. False if that is not possible.

    An existing ``target`` is kept unless ``source`` was updated since.
    """
    if is_painted(target, source):
        return True

    try:
        from PyQt6.QtGui import QImage  # Lazy: this module must load without Qt.
    except ImportError:
        return False

    image = QImage(source)
    if image.isNull():
        return False
    image = image.convertToFormat(QImage.Format.Format_ARGB32)
    colors = _SHINY_COLORS if shiny else _NORMAL_COLORS
    for x, y in spot_pixels(personality):
        if image.valid(x, y):
            spot = colors.get(image.pixel(x, y))
            if spot is not None:
                image.setPixel(x, y, spot)

    return _replace_file(target, lambda path: image.save(path, "PNG"))


def write_spotted_gif(source, target, personality, shiny):
    """Paint the animation ``source`` into ``target``. False if not possible.

    Takes a few tenths of a second: call it on a background thread.
    """
    if is_painted(target, source, SPOT_MAP_PATH):
        return True
    decoded = _read_gif(source)
    if decoded is None:
        return False
    size, frames, delays = decoded
    spot_map = _read_spot_map(size)
    # The map only fits the animation it was made for.
    if spot_map is None or len(frames) != _GIF_FRAMES:
        return False

    fur, spots = (
        (_GIF_SHINY_FUR, _GIF_SHINY_SPOT)
        if shiny
        else (_GIF_NORMAL_FUR, _GIF_NORMAL_SPOT)
    )
    covered = _covered_map_values(personality)
    for index, frame in enumerate(frames):
        # The shiny animation is the same one, started a frame later.
        cell = spot_map[index + 1 if shiny else index]
        for position, value in cell:
            color = frame[position]
            color = fur.get(color, color)
            if value in covered:
                color = spots.get(color, color)
            frame[position] = color

    data = encode_gif(size, frames, delays)
    if data is None:
        return False

    def write(path):
        with open(path, "wb") as file:
            file.write(data)

    return _replace_file(target, write)


def _covered_map_values(personality):
    """Every (green << 8 | red) of the spot map that the four spots cover."""
    values = set()
    for index, (top, rows) in enumerate(_SPOTS):
        offsets = (personality >> (8 * index)) & 0xFF
        left = min(first for first, _ in rows)
        right = max(last for _, last in rows)
        # An ellipse as large as the static spot: the animation is drawn larger,
        # so the static spot's own pixels would show as steps. Doubled, as the
        # map's values are.
        radius_x, radius_y = right - left + 1, len(rows)
        center_x = left + right + 1 + 2 * ((offsets & 0xF) - 8 + _SPRITE_OFFSET[0])
        center_y = 2 * top + len(rows) + 2 * ((offsets >> 4) - 8 + _SPRITE_OFFSET[1])
        for y in range(center_y - radius_y - 1, center_y + radius_y + 2):
            for x in range(center_x - radius_x - 1, center_x + radius_x + 2):
                distance = ((x - center_x) / radius_x) ** 2 + (
                    (y - center_y) / radius_y
                ) ** 2
                if distance <= 1.1 and 0 < x < 255 and 0 < y < 255:
                    values.add(y << 8 | x)
    return values


def _pixels(image):
    """The image's pixels, row by row, as a memoryview of ARGB integers."""
    from PyQt6.QtGui import QImage

    image = image.convertToFormat(QImage.Format.Format_ARGB32)
    bits = image.constBits()
    bits.setsize(image.sizeInBytes())
    return memoryview(bytes(bits)).cast("I")


def _read_gif(source):
    """((width, height), a list of pixels per frame, delays in ms), or None."""
    try:
        from PyQt6.QtGui import QImageReader
    except ImportError:
        return None

    reader = QImageReader(str(source))
    frames, delays, size = [], [], None
    # One more than expected is enough to see that it is another animation.
    while len(frames) <= _GIF_FRAMES and reader.canRead():
        image = reader.read()
        if image.isNull():
            break
        if size is None:
            size = (image.width(), image.height())
        frames.append(_pixels(image).tolist())
        delays.append(reader.nextImageDelay())
    return (size, frames, delays) if frames else None


def _read_spot_map(size):
    """Per frame, the (pixel position, map value) of all that may be painted."""
    from PyQt6.QtGui import QImage

    width, height = size
    image = QImage(str(SPOT_MAP_PATH))
    rows = _MAP_FRAMES // _MAP_COLUMNS
    if (image.width(), image.height()) != (width * _MAP_COLUMNS, height * rows):
        return None
    pixels, stride = _pixels(image), image.width()
    cells = []
    for index in range(_MAP_FRAMES):
        row, column = divmod(index, _MAP_COLUMNS)
        cell = []
        for y in range(height):
            start = (row * height + y) * stride + column * width
            for x, color in enumerate(pixels[start : start + width]):
                if color & 0xFF:
                    red, green = color >> 16 & 0xFF, color >> 8 & 0xFF
                    cell.append((y * width + x, green << 8 | red))
        cells.append(cell)
    return cells


def encode_gif(size, frames, delays):
    """An endlessly looping GIF of ARGB frames, as bytes (Qt only reads GIFs).

    Pixels are opaque or fully transparent. None with more than 255 colours.
    """
    width, height = size
    indexes = {}
    for frame in frames:
        for color in set(frame):
            if color >> 24 >= 128:
                indexes.setdefault(color & 0xFFFFFF, len(indexes) + 1)
    if len(indexes) > 255:
        return None
    bits = max(2, len(indexes).bit_length())  # Index 0 is transparent.
    palette = b"\0\0\0" + b"".join(color.to_bytes(3, "big") for color in indexes)

    out = bytearray(b"GIF89a")
    out += struct.pack("<HHBBB", width, height, 0xF0 | (bits - 1), 0, 0)
    out += palette.ljust(3 << bits, b"\0")
    out += b"\x21\xff\x0bNETSCAPE2.0\x03\x01\0\0\0"
    for frame, delay in zip(frames, delays):
        lookup = {
            color: indexes[color & 0xFFFFFF] if color >> 24 >= 128 else 0
            for color in set(frame)
        }
        # Disposal 2: clear the frame, as the next one may be transparent there.
        out += struct.pack(
            "<BBBBHBB", 0x21, 0xF9, 4, 2 << 2 | 1, max(0, delay) // 10, 0, 0
        )
        out += struct.pack("<BHHHHB", 0x2C, 0, 0, width, height, 0)
        out.append(bits)
        data = _lzw([lookup[color] for color in frame], bits)
        for start in range(0, len(data), 255):
            block = data[start : start + 255]
            out.append(len(block))
            out += block
        out.append(0)
    out += b"\x3b"
    return bytes(out)


def _lzw(indexes, bits):
    """GIF's variable-width LZW compression of colour indexes."""
    clear, end = 1 << bits, (1 << bits) + 1
    out = bytearray()
    codes, next_code, code_size = {}, end + 1, bits + 1
    pending, pending_bits = clear, code_size
    current = indexes[0]
    for index in indexes[1:]:
        key = current << 8 | index
        if key in codes:
            current = codes[key]
            continue
        pending |= current << pending_bits
        pending_bits += code_size
        if next_code < 4096:
            codes[key] = next_code
            if next_code == 1 << code_size:
                code_size += 1
            next_code += 1
        else:
            # The table is full: start over with a new one.
            pending |= clear << pending_bits
            pending_bits += code_size
            codes, next_code, code_size = {}, end + 1, bits + 1
        while pending_bits >= 8:
            out.append(pending & 0xFF)
            pending >>= 8
            pending_bits -= 8
        current = index
    pending |= current << pending_bits
    pending_bits += code_size
    # The decoder adds an entry after that code, which can widen the last one.
    if next_code == 1 << code_size and code_size < 12:
        code_size += 1
    pending |= end << pending_bits
    pending_bits += code_size
    out += pending.to_bytes((pending_bits + 7) // 8, "little")
    return bytes(out)
