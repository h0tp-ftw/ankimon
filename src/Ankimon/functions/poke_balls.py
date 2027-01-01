"""How likely each Poké Ball is to catch a wild Pokémon that hasn't fainted. Aqt-free.

The species' capture rate, remaining HP and status give a modified rate, as in
Generation IV. There the chance is about rate / 255. Here it is the square root of that,
which helps rare Pokémon most, times the ball: a wild Pokémon that faints is a free and
certain catch in Ankimon, so a ball that costs money and a turn must be worth throwing.
"""

# The most that a ball can reach, in percent. Only a Master Ball is certain.
_MAX_CHANCE = {"great-ball": 92, "ultra-ball": 95, "quick-ball": 98, "master-ball": 100}
_MAX_CHANCE_OTHERS = 90

# What the chance is multiplied by. The steps are larger than in the games, as the better
# balls are rare here. Those with a condition are in ball_bonus. Iron Ball, Light Ball
# and Smoke Ball are held items, not Poké Balls.
_BASIC = 0.75
_NICHE = 12.6  # Balls that reward knowing when to throw them
POKE_BALLS = {
    "dive-ball": _BASIC,
    "dusk-ball": _BASIC,
    "great-ball": 1.5,
    "heal-ball": _BASIC,
    "luxury-ball": _BASIC,
    "master-ball": 255,
    "nest-ball": _BASIC,
    "net-ball": _BASIC,
    "poke-ball": _BASIC,
    "premier-ball": _BASIC,
    "quick-ball": _BASIC,
    "repeat-ball": _BASIC,
    "safari-ball": 1.5,
    "timer-ball": _BASIC,
    "ultra-ball": 5.6,
}

_STATUS_BONUS = {"slp": 2, "frz": 2, "par": 1.5, "brn": 1.5, "psn": 1.5, "tox": 1.5}


def ball_bonus(ball, *, types=(), level=100, turns=0, night=False, caught=False):
    """``turns`` is the number of battle rounds so far, and ``caught`` whether the
    player has caught the species before."""
    types = {t.lower() for t in types or () if isinstance(t, str)}
    if ball == "net-ball" and types & {"water", "bug"}:
        return _NICHE
    # The games ask for a battle under water, which Ankimon doesn't have.
    if ball == "dive-ball" and "water" in types:
        return _NICHE
    if ball == "dusk-ball" and night:
        return _NICHE
    if ball == "repeat-ball" and caught:
        return _NICHE
    if ball == "quick-ball" and turns == 0:
        return 7.6
    if ball == "timer-ball":
        return min(6, _BASIC + turns / 6)
    if ball == "nest-ball":
        return _BASIC + max(0, 30 - level) / 6
    return POKE_BALLS[ball]


def catch_chance(ball, *, rate, hp, max_hp, status=None, **battle):
    """Percent, from 0 to 100. ``battle`` is what ball_bonus needs."""
    max_hp = max(1, max_hp)
    hp = min(max(0, hp), max_hp)
    value = (3 * max_hp - 2 * hp) / (3 * max_hp) * rate
    value *= _STATUS_BONUS.get(str(status or "").lower(), 1)
    chance = ball_bonus(ball, **battle) * (value / 255) ** 0.5 * 100
    return min(_MAX_CHANCE.get(ball, _MAX_CHANCE_OTHERS), chance)


def chance_text(chance):
    """The number to show. It never rounds to a sure catch or to no chance at all."""
    if chance >= 0.95:  # Below 1, but it would round to "1.0"
        return str(100 if chance >= 100 else min(99, round(chance)))
    return str(max(0.1, round(chance, 1)))


def apply_friendship_bonus(gain: int, pokemon: dict) -> int:
    """Apply Soothe Bell and Luxury Ball bonuses to a friendship gain."""
    if gain <= 0:
        return gain
    if pokemon.get("held_item") == "soothe-bell":
        gain = int(gain * 1.5)
    if str(pokemon.get("pokeball") or "").strip().lower() == "luxury-ball":
        # Guarantee at least +1 so small XP Share gains (1) still benefit.
        gain = max(gain + 1, int(gain * 1.5))
    return gain
