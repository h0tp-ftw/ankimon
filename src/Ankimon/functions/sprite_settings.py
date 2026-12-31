"""The player's sprite settings. Read them when you draw, as they can change at any time.

Each function takes anything with a ``get``: the settings object, a plain dict of
settings, or None before the settings are loaded.
"""


def sprites_shown(settings) -> bool:
    """Whether to show sprites at all ("Show sprites")."""
    return settings is None or bool(
        settings.get("gui.show_sprites_across_ankimon", True)
    )


def sprites_animated(settings) -> bool:
    """Whether sprites move ("Animated sprites")."""
    return settings is None or bool(settings.get("gui.gif_in_collection", True))


def sprite_type(settings) -> str:
    """The ``sprite_type`` to ask ``get_sprite_path`` for: "gif" or "png"."""
    return "gif" if sprites_animated(settings) else "png"


def dex_sprite_mode(settings) -> str:
    """The Ankidex's and Team page's own choice: "animated" or "static".

    It follows "Animated sprites" until the player picks one there. The mobile page
    uses ``sprite_type`` instead, as the Ankidex saves its mode every time it closes.
    """
    if settings is None:
        return "static"
    default = "animated" if sprites_animated(settings) else "static"
    return settings.get(
        "ankidex.spriteMode", settings.get("pokedex_v2.spriteMode", default)
    )
