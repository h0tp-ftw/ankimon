"""Paint the web shell's native title bar in the color of the page below it.

Qt leaves the title bar to the system, which follows Anki's theme or its own. A
dark page could therefore sit under a white bar (#1195). The bar stays native, so
its buttons, dragging and snapping are untouched:

* macOS: the exact page color.
* Windows: the exact page color on Windows 11, a dark or light bar on Windows 10.
* Linux on X11: KDE uses the exact page color. Cinnamon, MATE and GNOME up to 43
  use the dark or light variant of the desktop's theme, if it has one. Newer GNOME
  and Xfce let no app choose.
* Linux on Wayland: the desktop's own bar. KDE has a protocol for its color, but
  Qt does not offer it. Anki uses X11 on GNOME, even in a Wayland session.
"""

import ctypes
import os
import sys
from pathlib import Path

from . import web_theme


def paint_title_bar(window, theme):
    """Show ``window``'s title bar in ``theme`` (``web_theme.DARK`` or ``LIGHT``).

    The native window must exist, so call this from ``showEvent`` or later. Qt
    makes a new native window after a close, and that one has a plain bar again.
    """
    from PyQt6.QtGui import QGuiApplication

    # Ask Qt, not the operating system: on the "offscreen" platform the window id
    # is only a number, and using it as an NSWindow would crash Anki.
    paint = {"cocoa": _paint_macos, "windows": _paint_windows, "xcb": _paint_x11}.get(
        QGuiApplication.platformName()
    )
    if paint is None:
        return
    try:
        paint(int(window.winId()), theme)
    except (AttributeError, OSError) as e:  # A system library or function is missing
        print(f"Ankimon: could not color the title bar: {e}", file=sys.stderr)


def _rgb(theme):
    color = web_theme.WINDOW_BACKGROUND[theme]
    return tuple(int(color[i : i + 2], 16) for i in (1, 3, 5))


def _paint_macos(view, theme):
    objc = ctypes.CDLL("/usr/lib/libobjc.A.dylib")
    pointer = ctypes.c_void_p
    for lookup in (objc.objc_getClass, objc.sel_registerName):
        lookup.restype = pointer
        lookup.argtypes = [ctypes.c_char_p]
    address = ctypes.cast(objc.objc_msgSend, pointer).value

    def send(target, selector, *args, types=()):
        # objc_msgSend must be called with each method's exact argument types.
        method = ctypes.CFUNCTYPE(pointer, pointer, pointer, *types)(address)
        return method(target, objc.sel_registerName(selector), *args)

    window = send(view, b"window")
    if not window:
        return
    dark = theme == web_theme.DARK
    name = send(
        objc.objc_getClass(b"NSString"),
        b"stringWithUTF8String:",
        b"NSAppearanceNameDarkAqua" if dark else b"NSAppearanceNameAqua",
        types=(ctypes.c_char_p,),
    )
    appearance = send(
        objc.objc_getClass(b"NSAppearance"), b"appearanceNamed:", name, types=(pointer,)
    )
    background = send(
        objc.objc_getClass(b"NSColor"),
        b"colorWithSRGBRed:green:blue:alpha:",
        *(channel / 255 for channel in _rgb(theme)),
        1.0,
        types=(ctypes.c_double,) * 4,
    )
    send(window, b"setAppearance:", appearance, types=(pointer,))
    # A transparent bar shows the window's own background color.
    send(window, b"setTitlebarAppearsTransparent:", True, types=(ctypes.c_bool,))
    send(window, b"setBackgroundColor:", background, types=(pointer,))


# From dwmapi.h
_DARK_MODE = 20
_DARK_MODE_BEFORE_2004 = 19
_CAPTION_COLOR = 35  # Windows 11 and later
_SYSTEM_COLOR = 0xFFFFFFFF


def _paint_windows(hwnd, theme):
    from PyQt6.QtCore import Qt
    from PyQt6.QtGui import QGuiApplication

    set_attribute = ctypes.WinDLL("dwmapi").DwmSetWindowAttribute
    set_attribute.restype = ctypes.c_long
    set_attribute.argtypes = [
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.c_void_p,
        ctypes.c_uint32,
    ]

    def set_value(attribute, value):
        value = ctypes.c_uint32(value)
        size = ctypes.sizeof(value)
        return set_attribute(hwnd, attribute, ctypes.byref(value), size) >= 0

    dark = int(theme == web_theme.DARK)
    set_value(_DARK_MODE, dark) or set_value(_DARK_MODE_BEFORE_2004, dark)
    red, green, blue = _rgb(theme)
    color = red | green << 8 | blue << 16
    if QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Unknown:
        color = _SYSTEM_COLOR  # A contrast theme is on. Its colors come first.
    set_value(_CAPTION_COLOR, color)  # Refused by Windows 10, which is harmless


class _Request(ctypes.Structure):
    _fields_ = [("sequence", ctypes.c_uint)]


class _AtomReply(ctypes.Structure):
    _fields_ = [
        ("response_type", ctypes.c_uint8),
        ("pad0", ctypes.c_uint8),
        ("sequence", ctypes.c_uint16),
        ("length", ctypes.c_uint32),
        ("atom", ctypes.c_uint32),
    ]


_XA_STRING = 31


def _paint_x11(window, theme):
    # KWin takes the path of a color scheme file. The GTK window managers take the
    # name of a theme variant.
    scheme = Path(__file__).with_name(f"title-bar-{theme}.colors")
    pointer = ctypes.c_void_p
    xcb = ctypes.CDLL("libxcb.so.1")
    free = ctypes.CDLL(None).free
    free.argtypes = [pointer]
    xcb.xcb_connect.restype = pointer
    xcb.xcb_connect.argtypes = [ctypes.c_char_p, pointer]
    xcb.xcb_connection_has_error.argtypes = [pointer]
    xcb.xcb_disconnect.argtypes = [pointer]
    xcb.xcb_intern_atom.restype = _Request
    xcb.xcb_intern_atom.argtypes = [
        pointer,
        ctypes.c_uint8,
        ctypes.c_uint16,
        ctypes.c_char_p,
    ]
    xcb.xcb_intern_atom_reply.restype = ctypes.POINTER(_AtomReply)
    xcb.xcb_intern_atom_reply.argtypes = [pointer, _Request, pointer]
    xcb.xcb_request_check.restype = pointer
    xcb.xcb_request_check.argtypes = [pointer, _Request]
    xcb.xcb_change_property_checked.restype = _Request
    xcb.xcb_change_property_checked.argtypes = [
        pointer,
        ctypes.c_uint8,
        ctypes.c_uint32,
        ctypes.c_uint32,
        ctypes.c_uint32,
        ctypes.c_uint8,
        ctypes.c_uint32,
        ctypes.c_char_p,
    ]

    connection = xcb.xcb_connect(None, None)
    try:
        if xcb.xcb_connection_has_error(connection):
            return

        def atom(name):
            request = xcb.xcb_intern_atom(connection, 0, len(name), name)
            reply = xcb.xcb_intern_atom_reply(connection, request, None)
            if not reply:
                raise OSError("the X server did not answer")
            value = reply.contents.atom
            free(reply)
            return value

        for name, kind, value in (
            (b"_KDE_NET_WM_COLOR_SCHEME", _XA_STRING, os.fsencode(scheme)),
            (b"_GTK_THEME_VARIANT", atom(b"UTF8_STRING"), theme.encode()),
        ):
            request = xcb.xcb_change_property_checked(
                connection, 0, window, atom(name), kind, 8, len(value), value
            )
            # Wait for the answer. The X server drops requests that it has not
            # read when a client disconnects.
            free(xcb.xcb_request_check(connection, request))
    finally:
        xcb.xcb_disconnect(connection)
