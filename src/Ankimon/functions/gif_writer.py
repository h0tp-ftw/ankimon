"""Writes an animated GIF, which neither Qt nor Anki can. Needs no Qt."""

import struct


def _compress(pixels):
    """GIF's LZW for one picture with 8 bits for each pixel."""
    clear, end = 256, 257
    out, bits, held = bytearray(), 0, 0
    width, free = 9, end + 1
    known = {}

    def put(code):
        nonlocal bits, held
        bits |= code << held
        held += width
        while held >= 8:
            out.append(bits & 255)
            bits >>= 8
            held -= 8

    put(clear)
    prefix = pixels[0]
    for pixel in pixels[1:]:
        key = prefix << 8 | pixel
        code = known.get(key)
        if code is not None:
            prefix = code
            continue
        put(prefix)
        if free < 4096:
            known[key] = free
            if free == 1 << width:
                width += 1
            free += 1
        else:
            put(clear)
            known.clear()
            width, free = 9, end + 1
        prefix = pixel
    put(prefix)
    put(end)
    if held:
        out.append(bits & 255)
    return bytes(out)


def write_gif(path, width, height, frames, delay):
    """``frames`` has a palette of up to 256 (r, g, b) and the pixels' bytes for each.

    ``delay`` is the time of a frame in hundredths of a second. The GIF repeats.
    """
    with open(path, "wb") as file:
        file.write(b"GIF89a" + struct.pack("<HHBBB", width, height, 0x70, 0, 0))
        file.write(b"\x21\xff\x0bNETSCAPE2.0\x03\x01\x00\x00\x00")
        for palette, pixels in frames:
            if len(pixels) != width * height:
                raise ValueError("A frame has the wrong size")
            colors = b"".join(bytes(color) for color in palette).ljust(768, b"\0")
            file.write(b"\x21\xf9\x04\x04" + struct.pack("<H", delay) + b"\x00\x00")
            file.write(b"\x2c" + struct.pack("<HHHHB", 0, 0, width, height, 0x87))
            file.write(colors + b"\x08")
            packed = _compress(pixels)
            for start in range(0, len(packed), 255):
                block = packed[start : start + 255]
                file.write(bytes([len(block)]) + block)
            file.write(b"\x00")
        file.write(b"\x3b")
