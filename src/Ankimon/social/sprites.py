# src/Ankimon/social/sprites.py
from __future__ import annotations

import base64
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

_SAFE_SPRITE_RE = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")
_DEFAULT_TRAINER = "acetrainer-gen3"
_MAX_SPRITE_BYTES = 256 * 1024  # 256 KB guardrail against corrupt/huge files


def _read_png_data_uri(path: Path, allowed_root: Path) -> str | None:
    try:
        resolved = path.resolve(strict=True)
        if not resolved.is_relative_to(allowed_root.resolve()):
            return None
        if not resolved.is_file() or resolved.stat().st_size > _MAX_SPRITE_BYTES:
            return None
        encoded = base64.b64encode(resolved.read_bytes()).decode("ascii")
        return f"data:image/png;base64,{encoded}"
    except OSError:
        return None


@lru_cache(maxsize=256)
def _load_trainer_uri(addon_dir_str: str, sprite_name: str) -> str | None:
    if not _SAFE_SPRITE_RE.fullmatch(sprite_name):
        return None
    trainers_dir = Path(addon_dir_str) / "addon_sprites" / "trainers"
    return _read_png_data_uri(trainers_dir / f"{sprite_name}.png", trainers_dir)


@lru_cache(maxsize=256)
def _load_pokemon_uri(
    addon_dir_str: str,
    user_path_str: str,
    species_id: int,
    shiny: bool,
) -> str | None:
    if not (1 <= species_id <= 2000):
        return None

    addon_pkmn = Path(addon_dir_str) / "addon_sprites" / "pokemon"
    user_sprites = Path(user_path_str) / "sprites"

    candidates: list[tuple[Path, Path]] = []
    if shiny:
        candidates.append((user_sprites / "front_default_shiny" / f"{species_id}.png", user_sprites))
        candidates.append((addon_pkmn / "front_default_shiny" / f"{species_id}.png", addon_pkmn))
    candidates.append((addon_pkmn / "front_default" / f"{species_id}.png", addon_pkmn))
    candidates.append((user_sprites / "front_default" / f"{species_id}.png", user_sprites))

    for file_path, root in candidates:
        uri = _read_png_data_uri(file_path, root)
        if uri is not None:
            return uri
    return None


def build_sprite_map(
    state: dict[str, Any],
    addon_dir: Path,
    user_path: Path,
) -> dict[str, dict[str, str]]:
    """Resolve only the unique sprites needed for the current friends list."""
    addon_str = str(addon_dir)
    user_str = str(user_path)

    trainers: dict[str, str] = {}
    pokemon: dict[str, str] = {}

    default_trainer_uri = _load_trainer_uri(addon_str, _DEFAULT_TRAINER)

    for friend in state.get("friends", ()):
        raw_trainer = str(friend.get("trainer_sprite") or "").removesuffix(".png")
        trainer_key = raw_trainer if _SAFE_SPRITE_RE.fullmatch(raw_trainer) else _DEFAULT_TRAINER
        if trainer_key not in trainers:
            uri = _load_trainer_uri(addon_str, trainer_key) or default_trainer_uri
            if uri:
                trainers[trainer_key] = uri

        buddy = friend.get("buddy_pokemon")
        if isinstance(buddy, dict):
            sid = buddy.get("species_id")
            shiny = bool(buddy.get("shiny", False))
            if isinstance(sid, int) and 1 <= sid <= 2000:
                pkmn_key = f"{sid}:{'1' if shiny else '0'}"
                if pkmn_key not in pokemon:
                    uri = _load_pokemon_uri(addon_str, user_str, sid, shiny)
                    if uri:
                        pokemon[pkmn_key] = uri

    return {"trainers": trainers, "pokemon": pokemon}
