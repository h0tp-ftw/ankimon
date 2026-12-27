"""The window that asks players with an older Anki to update, and rewards them for it.

It opens only when Anki starts. The reward is a Pokémon, once in each save, for those who
updated to ``WANTED`` or newer. Whoever had it before Ankimon asked gets nothing.

``on_profile_open()`` shows ``status()`` in ``dialog_boxes/anki_update``. That window
calls ``open_reward()`` on the main thread and shows ``for_page()`` of the result.
"""

import os
import platform
import random
import re
import sys
import time

from ..services import services
from .encounter_functions import (
    _meets_prerequisites,
    check_id_ok,
    check_min_generate_level,
    get_all_pokemon_in_tier,
)
from .gift_codes import PROBLEMS, after_opening, build_pokemon
from .mobile_sync import MobileSyncBusy, mobile_sync_guard
from .pokedex_functions import (
    get_species_id,
    safe_int,
    saved_pokemon_name,
    search_pokedex_by_id,
)
from .pokemon_functions import shiny_chance
from .sprite_functions import get_relative_sprite_path

WANTED = (26, 11)
WANTED_NAME = "{}.{:02}".format(*WANTED)
DOWNLOAD_URL = "https://apps.ankiweb.net/#downloads"
# Saves remember it, so another name is another reward.
REWARD = f"anki-{WANTED_NAME}"

# Each trainer level adds one percent to the chance of a rare Pokémon, up to this many.
RARE_CAP = 50
# How the rare ones share that chance. The proportions are those of a master in
# OVERHAUL_TIER_PARAMS.
RARE_TIERS = {"Ultra": 9, "Paradox": 4, "Legendary": 3, "Mythical": 1}

# In Anki's preferences, which an update of Anki keeps
_HAD_OLDER = f"ankimon.anki_before_{WANTED_NAME}"
_PAUSED_UNTIL = "ankimon.anki_update_paused_until"
_LATERS = "ankimon.anki_update_laters"
_WEEK = 7 * 24 * 60 * 60
# After this many "Remind me later", it never asks again.
_MOST_LATERS = 2

_VERSION = re.compile(r"[0-9]+(?:\.[0-9]+){1,2}")


class RewardProblem(Exception):
    """Why the reward can't be opened, as a sentence for the player."""


# ---------------- This Anki, and this computer ----------------
def _version_text():
    try:
        from anki.buildinfo import version
    except Exception:
        return ""
    return version if isinstance(version, str) else ""


def _numbers(text):
    """The numbers that a version starts with: (26, 12) for "26.12b1". () if it has none."""
    found = _VERSION.match(text)
    return tuple(map(int, found.group().split("."))) if found else ()


def installed_version():
    """The version of this Anki, such as (25, 9, 5), or None if nothing tells it."""
    numbers = _numbers(_version_text())
    # The tests and the harness say 0.0.0.
    return numbers if numbers and numbers[0] else None


def can_run_wanted():
    """Whether this computer can run ``WANTED``. False only if it certainly can't."""
    try:
        if sys.platform == "darwin":
            system = _numbers(platform.mac_ver()[0])
            # An older Python can say 10.16 for every macOS since 11.
            return not system or system[:2] == (10, 16) or system >= (13,)
        if sys.platform == "win32":
            # Windows tells some programs an older version, but not in platform_version.
            build = sys.getwindowsversion().platform_version[2]
            # This is the processor, also for a 32-bit Anki on 64-bit Windows.
            return platform.machine() != "x86" and build >= 17763
        if sys.platform == "linux" and not os.path.exists("/.flatpak-info"):
            # Flatpak brings its own glibc, and a newer one with the update.
            needed = {"x86_64": (2, 35), "aarch64": (2, 39)}.get(platform.machine())
            name, _, version = os.confstr("CS_GNU_LIBC_VERSION").partition(" ")
            glibc = _numbers(version) if name == "glibc" else ()
            return not needed or not glibc or glibc >= needed
    except Exception:
        pass  # Such as a system without glibc
    return True


# ---------------- When Anki starts ----------------
def _anki_meta():
    """Anki's preferences of this computer. The save can be on several of them."""
    pm = getattr(getattr(sys.modules.get("aqt"), "mw", None), "pm", None)
    meta = getattr(pm, "meta", None)
    return meta if isinstance(meta, dict) else {}


def pause():
    """Ask again in a week, if this is still an older Anki then."""
    _anki_meta()[_PAUSED_UNTIL] = int(time.time()) + _WEEK


def later():
    """The player doesn't want to update now. After the second time, never ask again."""
    if not _paused():  # A double click is one answer.
        _anki_meta()[_LATERS] = _laters() + 1
        pause()


def _laters():
    return safe_int(_anki_meta().get(_LATERS))


def _paused():
    until = _anki_meta().get(_PAUSED_UNTIL)
    # Not for longer than a week, if the clock was wrong back then.
    return isinstance(until, (int, float)) and 0 < until - time.time() <= _WEEK


def on_profile_open():
    """Show the window once Ankimon has started, but only once while Anki runs."""
    from ..background_ops import call_when_anki_idle
    from ..reviewer_notifications import reviewing

    def check():
        if getattr(services, "_start_failed", False) or reviewing():
            return  # It can wait for the next start.
        if not getattr(services, "startup_finished", False):
            call_when_anki_idle(check, "Anki update window", delay_ms=1000)
            return
        news = status()
        quiet = _paused() or _laters() >= _MOST_LATERS
        if news and not (news["state"] == "old" and quiet):
            services.ui.show_anki_update(news)

    version = installed_version()
    if version and version < WANTED:
        _anki_meta()[_HAD_OLDER] = True
    if not getattr(services, "_anki_update_shown", False):
        call_when_anki_idle(check, "Anki update window")


# ---------------- The page ----------------
def status():
    """What the page shows, or None if there is nothing to show.

    ``state`` is "old" (update first) or "ready" (the reward waits). ``last`` says that
    another "later" means never.
    """
    version, db = installed_version(), services.db
    # The save can have the reward from another computer, which had a newer Anki.
    if version is None or db.is_reward_opened(REWARD):
        return None
    partner = db.get_main_pokemon()
    is_old = version < WANTED
    # A new player chooses a starter first, and the reward depends on it.
    if not partner:
        return None
    if not (can_run_wanted() if is_old else _anki_meta().get(_HAD_OLDER)):
        return None
    return {
        "installed": _version_text(),
        "wanted": WANTED_NAME,
        "state": "old" if is_old else "ready",
        "last": is_old and _laters() + 1 >= _MOST_LATERS,
        "points": _points(version) if is_old else [],
        "partner": {
            "name": saved_pokemon_name(partner),
            "front": _sprite(partner),
            "back": _sprite(partner, "back"),
        },
    }


def _points(version):
    """What to know before updating from this version."""
    if version < (25, 7):
        last = "Some older add-ons may need an update, too."
    elif version < (26, 5):
        last = (
            "Tools → Upgrade/Downgrade can’t install this version, so use the download."
        )
    else:
        last = "On Windows and Mac, Tools → Check for Updates works, too."
    return [
        "Close Anki, then install the new version over this one. "
        "Your cards and Pokémon stay.",
        last,
    ]


def for_page(pokemon):
    """What the page shows of the Pokémon that came out."""
    return {
        "name": saved_pokemon_name(pokemon),
        "level": pokemon["level"],
        "shiny": bool(pokemon.get("shiny")),
        "types": pokemon["type"],
        "sprite": _sprite(pokemon),
    }


def _sprite(pokemon, side="front"):
    """Its picture, or "" without one. The page draws a Poké Ball then."""
    sprite = get_relative_sprite_path(
        pokemon.get("id"),
        bool(pokemon.get("shiny")),
        pokemon.get("gender") or "N",
        pokemon.get("name"),
        individual=pokemon,
        side=side,
    )
    return "" if sprite.endswith("/0.png") else sprite


# ---------------- The reward ----------------
def reward_pool(tiers, level, caught):
    """The species of these tiers that are in the wild at this level, in the generations
    that are on. If there are any that the player never caught, it is only those."""
    pool = [
        species
        for tier in tiers
        for species in get_all_pokemon_in_tier(tier)
        if check_min_generate_level(search_pokedex_by_id(species)) <= level
        and _meets_prerequisites(species, caught)
    ]
    common = "Normal" in tiers
    # Every generation can be off. Then the common ones are there all the same.
    pool = [species for species in pool if check_id_ok(species)] or pool * common
    # Whoever has a form has the species. The other forms of it are still new.
    known = {*caught, *map(get_species_id, caught)}
    return [species for species in pool if species not in known] or pool


def draw_species(trainer_level, level, caught, rng=random):
    """One species for the reward: the higher the trainer level, the likelier a rare one.

    ``level`` is that of the Pokémon. As in the wild, it decides which rare ones there are.
    """
    if rng.random() * 100 < min(trainer_level, RARE_CAP):
        rare = {tier: reward_pool([tier], level, caught) for tier in RARE_TIERS}
        tiers = [tier for tier in rare if rare[tier]]
        if tiers:
            (tier,) = rng.choices(tiers, [RARE_TIERS[tier] for tier in tiers])
            return rng.choice(rare[tier])
    return rng.choice(reward_pool(["Normal", "Baby"], level, caught))


def open_reward(*, expected_db_identity=None):
    """Draw the Pokémon, put it in the collection and return its record, once per save.

    ``expected_db_identity`` is ``services.db.identity_token()`` from when the page got
    its ``status()``: the player can have switched to another save since.
    """
    version = installed_version()
    if version is None or version < WANTED:
        raise RewardProblem(f"This reward is for Anki {WANTED_NAME} or newer.")
    db = services.db
    try:
        with mobile_sync_guard():
            if expected_db_identity not in (None, db.identity_token()):
                raise RewardProblem("Your save changed in the meantime. Try again.")
            partner = db.get_main_pokemon()
            if not partner:
                raise RewardProblem("Choose your first Pokémon. Then open the reward.")
            level = min(100, max(1, safe_int(partner.get("level"), 1)))
            trainer_level = max(1, safe_int(services.settings.get("trainer.level"), 1))
            species = draw_species(trainer_level, level, db.get_caught_ids())
            # Without the marks of a gift, so it can be traded and its name isn't purple.
            from ..pyobj.pokemon_obj import current_trainer_name

            pokemon = build_pokemon(
                species, level, shiny_chance(), captured_by=current_trainer_name()
            )
            if not db.save_reward_pokemon(pokemon, REWARD):
                raise RewardProblem("You have already opened this reward.")
    except MobileSyncBusy:
        raise RewardProblem(PROBLEMS["busy"]) from None
    after_opening("reward", pokemon)
    return pokemon
