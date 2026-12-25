"""How likely each Poké Ball is to catch a wild Pokémon that hasn't fainted. Aqt-free.

Ankimon approximates Generation IV capture odds using the species' capture rate,
remaining HP, ball and status. The picker and the throw use the modified rate
divided by 255. This skips the integer rounding in the games' four shake checks.
"""

# How many times better than a Poké Ball each one is. Those with a condition are in
# ball_bonus. Iron Ball, Light Ball and Smoke Ball are held items, not Poké Balls.
POKE_BALLS = {
    "dive-ball": 1,
    "dusk-ball": 1,
    "great-ball": 1.5,
    "heal-ball": 1,
    "luxury-ball": 1,
    "master-ball": 255,
    "nest-ball": 1,
    "net-ball": 1,
    "poke-ball": 1,
    "premier-ball": 1,
    "quick-ball": 1,
    "repeat-ball": 1,
    "safari-ball": 1.5,
    "timer-ball": 1,
    "ultra-ball": 2,
}

_STATUS_BONUS = {"slp": 2, "frz": 2, "par": 1.5, "brn": 1.5, "psn": 1.5, "tox": 1.5}


def ball_bonus(ball, *, types=(), level=100, turns=0, night=False, caught=False):
    """``turns`` is the number of battle rounds so far, and ``caught`` whether the
    player has caught the species before."""
    types = {t.lower() for t in types or () if isinstance(t, str)}
    if ball == "net-ball" and types & {"water", "bug"}:
        return 3
    # The games ask for a battle under water, which Ankimon doesn't have.
    if ball == "dive-ball" and "water" in types:
        return 3.5
    if ball == "dusk-ball" and night:
        return 3.5
    if ball == "repeat-ball" and caught:
        return 3
    if ball == "quick-ball" and turns == 0:
        return 4
    if ball == "timer-ball":
        return min(4, (10 + turns) / 10)
    if ball == "nest-ball":
        return max(1, (40 - level) / 10)
    return POKE_BALLS[ball]


def catch_chance(ball, *, rate, hp, max_hp, status=None, **battle):
    """Percent, from 0 to 100. ``battle`` is what ball_bonus needs."""
    if ball == "master-ball":
        return 100.0
    max_hp = max(1, max_hp)
    hp = min(max(0, hp), max_hp)
    value = (3 * max_hp - 2 * hp) / (3 * max_hp) * rate * ball_bonus(ball, **battle)
    value *= _STATUS_BONUS.get(str(status or "").lower(), 1)
    return min(100.0, value / 255 * 100)


def chance_text(chance):
    """The number to show. It never rounds to a sure catch or to no chance at all."""
    if chance >= 0.95:  # Below 1, but it would round to "1.0"
        return str(100 if chance >= 100 else min(99, round(chance)))
    return str(max(0.1, round(chance, 1)))
