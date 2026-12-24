"""The updates that are waiting: a newer version, and new sprites.

They show as a sparkle in the title menu of the web screens and as a count in
Ankimon's menu, the way waiting mobile reviews do. The checks after a profile
opens (changelog.py) and the Update Manager report here. GUI thread only.
"""

from .services import services

# "version": True while a newer one is out on the channel the player follows.
# "sprites": what calculate_sprite_diff found.
_waiting: dict = {}


def waiting() -> dict:
    return dict(_waiting)


def set_waiting(kind: str, found) -> None:
    """Report what a check found. Anything falsy means that nothing waits."""
    if (_waiting.get(kind) or None) == (found or None):
        return
    if found:
        _waiting[kind] = found
    else:
        del _waiting[kind]
    _show()


def clear_waiting() -> None:
    """Another profile can follow another channel, so it starts without any."""
    had_any = bool(_waiting)
    _waiting.clear()
    if had_any:
        _show()


def sentence() -> str:
    """What the sparkle says to a screen reader. Empty when nothing waits."""
    names = [
        name
        for kind, name in (("version", "a new version"), ("sprites", "new sprites"))
        if kind in _waiting
    ]
    if not names:
        return ""
    text = " and ".join(names)
    verb = "is" if names == ["a new version"] else "are"
    return f"{text[0].upper()}{text[1:]} {verb} waiting"


def _show() -> None:
    # A mark must never get in the way of an update or of opening a profile.
    try:
        from .menu_buttons import update_update_badge

        update_update_badge(len(_waiting))
    except Exception as error:
        _log(error)
    try:
        from .singletons import show_waiting_updates

        show_waiting_updates()
    except Exception as error:
        _log(error)


def _log(error) -> None:
    if services.logger is not None:
        services.logger.log("error", f"Could not show the waiting updates: {error}")
