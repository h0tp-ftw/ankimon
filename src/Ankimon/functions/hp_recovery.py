"""HP recovery rules: healing-item amounts and regeneration while resting.

Aqt-free. The database applies ``regenerate`` to saved rows
(``AnkimonDB.regenerate_pokemon_hp``); the item bag uses ``heal_item_amount``.
"""

import math
from datetime import datetime

from .status_cures import item_key, status_cure_summary

# Each healing item restores its classic flat amount or a share of max HP,
# whichever is larger, so a Potion still matters to a Pokemon with 300 HP.
HEAL_ITEMS = {
    "potion": (20, 0.25),
    "sweet-heart": (20, 0.25),
    "berry-juice": (20, 0.25),
    "fresh-water": (30, 0.30),
    "soda-pop": (50, 0.40),
    "super-potion": (60, 0.50),
    "energy-powder": (60, 0.50),
    "lemonade": (70, 0.60),
    "moomoo-milk": (100, 0.70),
    "hyper-potion": (120, 0.80),
    "energy-root": (120, 0.80),
    "full-restore": (1000, 1.0),
    "max-potion": (1000, 1.0),
}

# Rest that takes a Pokemon from empty to full HP.
REGEN_FULL_HEAL_SECONDS = 8 * 60 * 60
# Rest at full HP that cures a lasting status (poison, burn...). A wounded
# Pokemon is cured instead when regeneration brings it back to full HP.
STATUS_CURE_SECONDS = REGEN_FULL_HEAL_SECONDS
# How often the battle loop credits regeneration to the active Pokemon.
REGEN_TICK_SECONDS = 60
# How long a player action (switch, potion) waits for a busy database before
# giving up. Short, so the GUI never visibly hangs; repaints never wait.
USER_ACTION_WAIT_MS = 2000


def heal_item_amount(item_name, max_hp, flat=None):
    """HP a healing item restores to a Pokemon with ``max_hp``.

    ``flat`` overrides the table's flat amount (and is the whole answer for an
    item the table does not know).
    """
    table_flat, fraction = HEAL_ITEMS.get(item_key(item_name), (0, 0.0))
    flat = table_flat if flat is None else max(0, int(flat))
    return max(flat, math.ceil(max(0, int(max_hp)) * fraction))


def heal_item_summary(item_name):
    """One English sentence on what an item restores and cures, or ''."""
    cure = status_cure_summary(item_name)
    key = item_key(item_name)
    if key not in HEAL_ITEMS:
        return cure
    flat, fraction = HEAL_ITEMS[key]
    if fraction >= 1:
        if cure:
            return f"Restores all HP and {cure[0].lower()}{cure[1:]}"
        return "Restores all HP."
    return f"Restores {round(fraction * 100)}% of max HP (at least {flat} HP)."


def swap_heals(settings):
    """Whether the classic swap rule is on (``battle.heal_on_swap``).

    Under it, switching the active Pokemon fully heals both the one leaving and
    the one arriving, and a mid-battle swap costs no turn.
    """
    try:
        return settings.get("battle.heal_on_swap", False) is True
    except Exception:
        return False


def regenerates(settings):
    """Whether wounded Pokemon regain HP while resting (``battle.hp_regeneration``).

    On unless explicitly turned off. While it is off, every place that would
    credit rest still settles the rest clock, without a gain, so switching it
    back on never credits the time it was off.
    """
    try:
        return settings.get("battle.hp_regeneration", True) is not False
    except Exception:
        return True


def current_timestamp():
    """Wall-clock seconds; goes through ``datetime`` so the harness clock applies."""
    return datetime.now().timestamp()


def _is_clock(value):
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def keep_rest_clock(record, max_hp):
    """Make a record's rest clock (``hp_regen_at``) agree with its ``current_hp``.

    The clock marks the time up to which regeneration has been credited. A
    wounded Pokemon needs one, so a missing clock starts now; a Pokemon at full
    HP has none, so a later wound cannot be credited with time spent healthy.
    Call it wherever play writes a new ``current_hp``. Without an integer HP
    and max HP there is nothing to decide, and the record is left alone.
    """
    hp = record.get("current_hp")
    if any(not isinstance(v, int) or isinstance(v, bool) for v in (hp, max_hp)):
        return
    if hp >= max_hp:
        record.pop("hp_regen_at", None)
    elif hp > 0 and not _is_clock(record.get("hp_regen_at")):
        record["hp_regen_at"] = current_timestamp()


def regenerate(current_hp, max_hp, regen_at, now):
    """Credit rest between ``regen_at`` and ``now``.

    Returns ``(hp, regen_at)``: the HP after regeneration and the time up to
    which rest has been credited. A missing or future ``regen_at`` starts the
    clock without a gain, a fainted Pokemon does not regenerate, and time spent
    at full HP is not banked. Whole HP only: the returned ``regen_at`` keeps the
    remainder so frequent calls lose nothing.
    """
    if not _is_clock(regen_at):
        return current_hp, now
    if regen_at > now or max_hp < 1 or current_hp <= 0 or current_hp >= max_hp:
        return current_hp, now
    # The epsilon keeps an exact rest (half the time, half the HP) from
    # rounding down to one HP short.
    gained = int((now - regen_at) * max_hp / REGEN_FULL_HEAL_SECONDS + 1e-9)
    if current_hp + gained >= max_hp:
        return max_hp, now
    return current_hp + gained, regen_at + gained * REGEN_FULL_HEAL_SECONDS / max_hp


def rest_status(hp, max_hp, since, now, heal=True, reached_full=False):
    """Credit rest toward curing a lasting status.

    ``since`` is when the Pokemon began resting at full HP with its status (or
    None). Returns ``(cured, since)``: whether the status is cured now, and the
    clock to keep (None when there is none to keep). Rest cures a wounded
    Pokemon's status once regeneration brings it to full HP
    (``reached_full``), and a healthy one's after ``STATUS_CURE_SECONDS`` at
    full HP. A wounded or fainted Pokemon keeps no clock. With regeneration off
    the clock is settled to ``now``, so that time is never credited later.
    """
    try:
        hurt = int(hp) <= 0 or int(hp) < int(max_hp)
    except (TypeError, ValueError, OverflowError):
        return False, None
    if hurt:
        return False, None
    if heal and reached_full:
        return True, None
    if not heal or not _is_clock(since) or since > now:
        return False, now
    if now - since >= STATUS_CURE_SECONDS:
        return True, None
    return False, since


def credit_rest(db, pokemon_data, logger=None, settings=None):
    """Regenerate a saved Pokemon that is about to become active.

    Returns the record to load: the re-read row when rest was credited,
    otherwise ``pokemon_data`` unchanged. A failure never blocks the load.
    With regeneration off (see ``regenerates``) the rest is settled unhealed.
    Rest that brings a wounded Pokemon to full HP also cures the lasting
    status it took to the bench. Both commit here, whether or not the load
    that follows does: the rest was earned on the bench, and a wounded
    Pokemon reaches full HP only once, so a cure held back for a refused
    switch would be lost.
    """
    individual_id = pokemon_data.get("individual_id")
    if not individual_id:
        return pokemon_data
    try:
        gained = db.regenerate_pokemon_hp(
            str(individual_id), heal=regenerates(settings)
        )
        if isinstance(gained, dict) and gained:
            rested = db.get_pokemon(str(individual_id))
            if isinstance(rested, dict):
                # A row back at full HP keeps no rest clock.
                if gained.get(str(individual_id), 0) > 0 and not _is_clock(
                    rested.get("hp_regen_at")
                ):
                    from ..pyobj.pokemon_obj import (
                        REST_CURED_KEY,
                        cure_benched_status,
                    )

                    cure_benched_status(individual_id)
                    # Say so in the record too: reloading the active Pokémon
                    # keeps its live status unless the record marks a cure
                    # (see pokemon_obj.with_session_status).
                    rested[REST_CURED_KEY] = True
                return rested
    except Exception as exc:
        if logger is not None:
            logger.log("warning", f"Could not regenerate HP: {exc}")
    return pokemon_data
