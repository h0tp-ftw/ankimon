"""HP values made safe to draw, for the battle window and the reviewer HUD. Aqt-free."""


def safe_hp_pair(hp, max_hp):
    """``(hp, max_hp)`` as whole numbers, with max HP at least 1 and HP within it."""
    try:
        safe_hp = int(hp) if hp is not None else 0
    except (TypeError, ValueError, OverflowError):
        safe_hp = 0

    try:
        safe_max_hp = int(max_hp) if max_hp is not None else 1
    except (TypeError, ValueError, OverflowError):
        safe_max_hp = 1

    safe_max_hp = max(1, safe_max_hp)
    safe_hp = min(max(0, safe_hp), safe_max_hp)
    return safe_hp, safe_max_hp
