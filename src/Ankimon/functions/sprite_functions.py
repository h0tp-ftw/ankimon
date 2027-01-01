from __future__ import annotations

import os
from collections import OrderedDict
from threading import Lock

from ..services import services
from ..resources import addon_dir, pkmnimgfolder
from .encryption_constant import encryption_constant
from .spinda import (
    SPINDA_ID,
    SPOT_MAP_PATH,
    is_painted,
    write_spotted_sprite,
)

SUBSTITUTE_PATH = f"{pkmnimgfolder}/front_default/substitute.png"

# The sprites of Ankimon's own forms ship with the add-on, in the same folders as
# the downloaded pack has. The web pages know their ids too (ankidex.js, team.js,
# shop.js and settings.js).
OWN_FORM_IDS_START = 20000
OWN_SPRITES = f"{addon_dir}/addon_sprites/pokemon"

# Animations the sprite pack does not name after our ids. 925.gif is the Family of
# Three, but 925 is our Family of Four. ankidex.js and team.js have this list too.
_GIF_NAMES = {
    925: "925-four",
    10257: "925",
    10255: "982-threesegment",
}

# Cache both hits and misses so fallback variants do not hit the disk on every
# repaint. Bound it because unknown IDs can arrive throughout a long Anki session.
_SPRITE_CACHE_MAXSIZE = 4096
_PATH_VALIDITY_CACHE = OrderedDict()
_PATH_VALIDITY_CACHE_LOCK = Lock()
_PATH_VALIDITY_CACHE_GENERATION = 0


def _clear_sprite_cache():
    """Forget cached hits and misses after a sprite download or update finishes."""
    global _PATH_VALIDITY_CACHE_GENERATION
    with _PATH_VALIDITY_CACHE_LOCK:
        _PATH_VALIDITY_CACHE.clear()
        _PATH_VALIDITY_CACHE_GENERATION += 1


def _load_pokedex():
    """Return the in-memory pokedex cache.

    The import is deliberately lazy (function-local, not module top level) to
    preserve main's import-cycle discipline: ``pokedex_functions`` imports
    ``pyobj.pokemon_obj``, which imports this module — a top-level
    ``from .pokedex_functions import ...`` here would close that loop and break
    whichever module in it loads first.
    """
    from .pokedex_functions import _load_pokedex_cache

    return _load_pokedex_cache()


def _get_pokemon_id_from_pokedex(pokemon_name):
    """Get the sprite ID for a Pokémon form from pokedex (handles Mega/Gmax forms)."""
    try:
        from .pokedex_functions import safe_int

        pokedex = _load_pokedex()

        pokemon_key = pokemon_name.lower().replace(" ", "").replace("-", "")
        if pokemon_key in pokedex:
            pdata = pokedex[pokemon_key]
            # Ensure we return an integer ID
            return safe_int(pdata.get("actual_id")) or safe_int(pdata.get("num"))
    except Exception as e:
        services.logger.log("debug", f"Error looking up pokemon ID in pokedex: {e}")

    return None


def _path_format(back: bool, id: int | str, gif: bool, shiny: bool, female: bool):
    is_own = isinstance(id, int) and id > OWN_FORM_IDS_START
    root = OWN_SPRITES if is_own else pkmnimgfolder
    side = "back" if back else "front"
    base_path = f"{side}_default_gif" if gif else f"{side}_default"
    sprite_type = "gif" if gif else "png"
    if gif and isinstance(id, int):
        id = _GIF_NAMES.get(id, id)

    if shiny and female:
        return f"{root}/{base_path}/shiny/female/{id}.{sprite_type}"

    if shiny:
        return f"{root}/{base_path}/shiny/{id}.{sprite_type}"

    if female:
        return f"{root}/{base_path}/female/{id}.{sprite_type}"

    return f"{root}/{base_path}/{id}.{sprite_type}"


def _get_cached_valid_path(path):
    """Return a validated logical sprite path, caching contained hits and misses."""
    with _PATH_VALIDITY_CACHE_LOCK:
        try:
            result = _PATH_VALIDITY_CACHE.pop(path)
        except KeyError:
            generation = _PATH_VALIDITY_CACHE_GENERATION
        else:
            _PATH_VALIDITY_CACHE[path] = result
            return result

    # Sprite lookups also run on workers. Keep disk access outside the lock so a
    # cold worker lookup cannot stall a warmed lookup on the UI thread.
    folder = OWN_SPRITES if str(path).startswith(OWN_SPRITES) else pkmnimgfolder
    sprite_root = os.path.realpath(os.fspath(folder))
    resolved_path = os.path.realpath(path)
    try:
        if os.path.commonpath((sprite_root, resolved_path)) != sprite_root:
            return None
        result = None
        if os.path.exists(resolved_path):
            # Web consumers need the logical user_files/sprites prefix even
            # when the root is a symlink. Rebase the validated target, not
            # the unchecked input, so internal symlinks remain contained.
            relative_path = os.path.relpath(resolved_path, sprite_root)
            relative_path = relative_path.replace(os.sep, "/")
            result = f"{folder}/{relative_path}"
    except ValueError:
        return None

    with _PATH_VALIDITY_CACHE_LOCK:
        # A download may have cleared the cache while this lookup was checking
        # the filesystem. Do not restore an obsolete result after invalidation.
        if generation == _PATH_VALIDITY_CACHE_GENERATION:
            _PATH_VALIDITY_CACHE[path] = result
            if len(_PATH_VALIDITY_CACHE) > _SPRITE_CACHE_MAXSIZE:
                _PATH_VALIDITY_CACHE.popitem(last=False)
    return result


def _try_gendered(back: bool, id: int, gif: bool, shiny: bool, female: bool):
    """Return a gendered sprite only when its resolved path stays in the sprite root."""
    path = _path_format(back, id, gif, shiny, female)
    cached_path = _get_cached_valid_path(path)
    if cached_path:
        services.logger.log("debug", f"Sprite found: {path}")
        return cached_path

    if female:
        # requested gendered but not found, try non-gendered
        path = _path_format(back, id, gif, shiny, False)
        cached_path = _get_cached_valid_path(path)
        if cached_path:
            services.logger.log("debug", f"Sprite found (gender fallback): {path}")
            return cached_path


def _try_back(back: bool, id: int, gif: bool, shiny: bool, female: bool):
    path = _try_gendered(back, id, gif, shiny, female)
    if path:
        return path

    if back:
        # requested back, fallback to front
        path = _try_gendered(False, id, gif, shiny, female)
        if path:
            return path


def remember_painted(target, path):
    """Cache what to show for a painted sprite: itself, or a plain fallback."""
    with _PATH_VALIDITY_CACHE_LOCK:
        _PATH_VALIDITY_CACHE[target] = path


def forget_painted(target):
    """Paint this sprite again when it is next needed, as its file is gone."""
    with _PATH_VALIDITY_CACHE_LOCK:
        _PATH_VALIDITY_CACHE.pop(target, None)


def _spotted_spinda_path(path, individual, wait=False):
    """The sprite with this individual's spots in place of the plain ``path``.

    Returns ``path`` itself for anything but Spinda's front sprites, and when
    the spots cannot be painted (no Qt, read-only folder). An animation takes
    too long to paint here, so ``path`` also stands in until that is done,
    unless the caller asks to ``wait``.
    """
    for kind, folder in (("png", "front_default"), ("gif", "front_default_gif")):
        plain = f"{pkmnimgfolder}/{folder}/{SPINDA_ID}.{kind}"
        shiny = path == f"{pkmnimgfolder}/{folder}/shiny/{SPINDA_ID}.{kind}"
        if shiny or path == plain:
            break
    else:
        return path
    constant = encryption_constant(individual)
    if constant is None:
        return path

    folder = path.rpartition("/")[0]
    target = f"{folder}/spinda/{constant:08x}.{kind}"
    with _PATH_VALIDITY_CACHE_LOCK:
        cached_path = _PATH_VALIDITY_CACHE.get(target)
    # A painted file can be deleted at any time; the plain ``path`` was just found.
    if cached_path and (cached_path == path or os.path.exists(cached_path)):
        return cached_path
    forget_painted(target)
    if kind == "gif":
        if is_painted(target, path, SPOT_MAP_PATH):
            remember_painted(target, target)
            return target
        from .spinda_sprites import request_gif

        request_gif(path, target, constant, shiny, wait)
        # Painted by now on a worker thread, or with ``wait``.
        with _PATH_VALIDITY_CACHE_LOCK:
            return _PATH_VALIDITY_CACHE.get(target) or path
    if write_spotted_sprite(path, target, constant, shiny):
        remember_painted(target, target)
        return target
    services.logger.log("warning", f"Could not paint Spinda's spots: {target}")
    # Do not try again on every repaint.
    remember_painted(target, path)
    return path


def get_sprite_path(
    side: str,
    sprite_type: str,
    id: int,
    shiny: bool,
    gender: str,
    pokemon_name: str = None,
    individual=None,
    wait: bool = False,
    special_form: str | None = None,
):
    """Return the path to the sprite of the Pokémon with robust fallbacks.

    Pass the Pokémon (object or record) as ``individual`` whenever the sprite
    stands for one rather than for its species: its IVs, gender and nature
    decide where a Spinda's spots go. Pass ``wait`` in a view that
    is not drawn again once a Spinda's animation is painted; it takes about a
    tenth of a second, once. See ``_resolve_sprite_path`` for the rest.
    """
    if special_form is None and individual is not None:
        special_form = (
            individual.get("special_form")
            if isinstance(individual, dict)
            else getattr(individual, "special_form", None)
        )
    path = _resolve_sprite_path(
        side, sprite_type, id, shiny, gender, pokemon_name, special_form
    )
    return path if individual is None else _spotted_spinda_path(path, individual, wait)


def _resolve_sprite_path(
    side: str,
    sprite_type: str,
    id: int,
    shiny: bool,
    gender: str,
    pokemon_name: str | None = None,
    special_form: str | None = None,
):
    """Return the path to the sprite of the Pokémon with robust fallbacks.

    Args:
        side: "front" or "back"
        sprite_type: "gif" or "png"
        id: Pokémon ID (base form)
        shiny: Whether the Pokémon is shiny
        gender: "M" or "F"
        pokemon_name: Optional Pokémon name (used for Mega/Gmax forms to look up
            the correct form-specific sprite ID)
        special_form: Optional cosmetic form slug (e.g. "b", "elegant", "original-cap")
    """

    try:
        if isinstance(id, (bool, complex)):
            raise ValueError
        validated_id = int(id)
        if not isinstance(id, (str, bytes, bytearray)) and id != validated_id:
            raise ValueError
        if validated_id <= 0:
            raise ValueError
        id = validated_id
    except (TypeError, ValueError, OverflowError):
        services.logger.log(
            "warning", f"Invalid sprite id {id!r}; using substitute sprite."
        )
        return SUBSTITUTE_PATH

    gif = sprite_type == "gif"
    female = gender == "F"
    back = side == "back"

    lookup_id = id

    # For Mega/Gmax forms, try to get the form-specific ID from pokedex first
    # so a cosmetic form tag never overrides a Mega/Gmax sprite.
    base_species_id = None
    if pokemon_name and any(
        form in pokemon_name.lower() for form in ["mega", "gmax", "gigantamax"]
    ):
        forme_id = _get_pokemon_id_from_pokedex(pokemon_name)
        if forme_id:
            lookup_id = forme_id
            services.logger.log(
                "debug", f"Using Mega/Gmax form ID {lookup_id} for {pokemon_name}"
            )
        # Also get the base species_id for fallback
        try:
            from .pokedex_functions import safe_int

            pokedex = _load_pokedex()
            pokemon_key = pokemon_name.lower().replace(" ", "").replace("-", "")
            entry = pokedex.get(pokemon_key)
            if isinstance(entry, dict):
                # Coerce like the rest of the codebase (pokedex_functions
                # wraps every species_id read in safe_int); its 0 default
                # (= not found) is normalized back to None.
                base_species_id = safe_int(entry.get("species_id")) or None
        except Exception:
            pass

    if special_form and lookup_id == id:
        from .cosmetic_forms import (
            FORM_SPRITE_IDS,
            normalize_cosmetic_form,
            sprite_slug_candidates,
        )

        form_slug = normalize_cosmetic_form(special_form)
        if form_slug:
            form_id = FORM_SPRITE_IDS.get((id, form_slug))
            if form_id is not None:
                path = _try_back(back, form_id, gif, shiny, female)
                if path:
                    return path
                if gif:
                    path = _try_back(back, form_id, False, shiny, female)
                    if path:
                        return path
            else:
                for slug in sprite_slug_candidates(id, form_slug, gif):
                    path = _try_back(back, f"{id}-{slug}", gif, shiny, female)
                    if path:
                        return path
                if gif:
                    for slug in sprite_slug_candidates(id, form_slug, False):
                        path = _try_back(back, f"{id}-{slug}", False, shiny, female)
                        if path:
                            return path

    # Try requested format first
    path = _try_back(back, lookup_id, gif, shiny, female)
    if path:
        return path

    # If GIF requested but not found, try PNG
    if gif:
        path = _try_back(back, lookup_id, False, shiny, female)
        if path:
            return path

    # If we used a forme ID and still found nothing, fallback to base form ID
    if lookup_id != id:
        path = _try_back(back, id, gif, shiny, female)
        if path:
            return path

        if gif:
            path = _try_back(back, id, False, shiny, female)
            if path:
                return path

    # Final fallback: try species_id (base form) for Mega/Gmax
    if base_species_id and base_species_id != id and base_species_id != lookup_id:
        path = _try_back(back, base_species_id, gif, shiny, female)
        if path:
            return path
        if gif:
            path = _try_back(back, base_species_id, False, shiny, female)
            if path:
                return path

    # Fallback to the generic substitute image
    services.logger.log(
        "warning",
        f"Unable to find sprite for {pokemon_name} ID {id} (Side: {side} Sprite: {sprite_type} Shiny: {shiny}, Gender: {gender}). Returning substitute.",
    )
    return SUBSTITUTE_PATH


def get_relative_sprite_path(
    pokemon_id: int,
    shiny: bool,
    gender: str = "N",
    pokemon_name: str = None,
    sprite_type: str = "png",
    individual=None,
    wait: bool = False,
    side: str = "front",
    special_form: str | None = None,
) -> str:
    """Return a sprite path relative to the web pages (../user_files/sprites/...)."""
    try:
        abs_path = str(
            get_sprite_path(
                side,
                sprite_type,
                pokemon_id,
                bool(shiny),
                gender,
                pokemon_name,
                individual,
                wait,
                special_form,
            )
        )
        norm = abs_path.replace("\\", "/")
        for marker in ("user_files/sprites/", "addon_sprites/pokemon/"):
            idx = norm.find(marker)
            if idx != -1:
                return "../" + norm[idx:]
    except Exception:
        pass
    return "../user_files/sprites/front_default/0.png"
