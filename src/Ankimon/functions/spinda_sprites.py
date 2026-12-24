"""Paints Spinda's animations in the background, and deletes unneeded patterns.

Painted sprites only stay on disk for Spinda the player has caught, and for the
wild one being fought. Losing one is harmless: it is painted again when shown.
"""

import json
import os
import re
from collections import deque
from threading import Lock, current_thread, main_thread

from ..resources import pkmnimgfolder
from ..services import services
from .encryption_constant import encryption_constant
from .spinda import SPINDA_ID, write_spotted_gif

_FOLDERS = (
    "front_default",
    "front_default/shiny",
    "front_default_gif",
    "front_default_gif/shiny",
)
_PAINTED_NAME = re.compile(r"([0-9a-f]{8})\.(?:png|gif)")

# Jobs run one at a time and in order, so that a pattern whose Spinda was
# defeated while it was still being painted is deleted after it is written.
_jobs = deque()
_jobs_lock = Lock()
_requested = set()


def _run_jobs():
    with _jobs_lock:
        while _jobs:
            job = _jobs.popleft()
            try:
                job()
            except Exception as e:  # noqa: BLE001 - one bad job must not stop the queue
                services.logger.log("error", f"Spinda sprite job failed: {e}")


def _submit(job, on_done=None):
    """Queue ``job``. False where there is no Anki to run it (headless)."""
    _jobs.append(job)
    try:
        from ..background_ops import run_in_background

        run_in_background(_run_jobs, on_done)
        return True
    except Exception:  # noqa: BLE001 - no Anki, or it is shutting down
        try:
            _jobs.remove(job)
        except ValueError:
            pass
        return False


def request_gif(source, target, constant, shiny, wait=False):
    """Paint ``target`` in the background, then show it where it was wanted.

    With ``wait`` it is painted before this returns, for views that
    :func:`_show_painted` does not refresh. So it is on a worker thread (a mobile
    battle): Anki only lets the main thread submit background work.
    """
    wait = wait or current_thread() is not main_thread()
    if target in _requested and not wait:
        return
    _requested.add(target)

    def paint():
        from .sprite_functions import remember_painted

        painted = False
        try:
            painted = write_spotted_gif(source, target, constant, shiny)
        finally:
            if not painted:
                services.logger.log("warning", f"Could not animate Spinda: {target}")
            # A failure keeps showing the plain sprite, without trying again.
            remember_painted(target, target if painted else source)
            _requested.discard(target)

    if wait:
        try:
            paint()
        except Exception as e:  # noqa: BLE001 - the plain sprite is still shown
            services.logger.log("error", f"Spinda sprite job failed: {e}")
    elif not _submit(paint, lambda _future: _show_painted(constant)):
        _requested.discard(target)


def _is_spinda(pokemon):
    return pokemon is not None and getattr(pokemon, "id", None) == SPINDA_ID


def _show_painted(constant):
    """Repaint what may still show the plain animation. GUI thread only."""
    try:
        from aqt import mw

        if mw.state == "review" and any(
            _is_spinda(pokemon) and encryption_constant(pokemon) == constant
            for pokemon in (services.enemy_pokemon, services.main_pokemon)
        ):
            services.reviewer.invalidate_hud_cache()
            services.reviewer.refresh_hud()

        from ..utils import is_alive

        # Once for a whole box of Spinda.
        box = services.pokemon_pc
        if not _requested and is_alive(box) and box.isVisible():
            box.refresh_pokemon_grid()
        shell = getattr(mw, "items_web_window", None)
        if not _requested and is_alive(shell):
            shell.show_painted_sprites()
    except Exception as e:  # noqa: BLE001 - cosmetic, must not break a review
        services.logger.log("error", f"Could not show Spinda's spots: {e}")


def _needed_constants(db):
    """Patterns to keep. Raises if the caught Spinda cannot be read."""
    from .encounter_persistence import ENCOUNTER_KEY

    needed = set()
    for ivs, gender, nature in db.execute(
        "SELECT json_extract(data, '$.iv'), json_extract(data, '$.gender'), "
        "json_extract(data, '$.nature') FROM captured_pokemon WHERE pokedex_id = ?",
        (SPINDA_ID,),
    ).fetchall():
        try:
            ivs = json.loads(ivs)
        except (TypeError, ValueError):
            continue  # No IVs: it is shown without a pattern of its own.
        needed.add(encryption_constant({"iv": ivs, "gender": gender, "nature": nature}))

    for pokemon in (services.enemy_pokemon, services.main_pokemon):
        if _is_spinda(pokemon):
            needed.add(encryption_constant(pokemon))
    # At startup, the wild Pokemon may not have been restored yet.
    saved = db.get_user_data(ENCOUNTER_KEY, None)
    if isinstance(saved, dict) and saved.get("id") == SPINDA_ID:
        needed.add(encryption_constant(saved))
    return needed


def delete_unneeded_sprites():
    """Delete the patterns of Spinda that got away or were defeated."""
    from .sprite_functions import forget_painted

    painted = []
    for folder in _FOLDERS:
        folder = f"{pkmnimgfolder}/{folder}/spinda"
        try:
            names = os.listdir(folder)
        except OSError:
            continue  # Nothing was painted here yet.
        for name in names:
            match = _PAINTED_NAME.fullmatch(name)
            if match:
                painted.append((f"{folder}/{name}", int(match[1], 16)))
    if not painted or services.db is None:
        return

    needed = _needed_constants(services.db)
    for path, constant in painted:
        if constant in needed:
            continue
        try:
            os.unlink(path)
        except OSError:
            continue  # Windows keeps a file that is on screen; next time then.
        forget_painted(path)


def schedule_cleanup():
    """Run :func:`delete_unneeded_sprites` off the GUI thread."""
    _submit(delete_unneeded_sprites)
