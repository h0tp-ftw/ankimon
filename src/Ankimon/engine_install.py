"""Verify the battle engine without importing it, including during startup."""

import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tempfile

from .save_import import _is_link

MANIFEST = "data_files/poke_engine_manifest.json"
# What this version loads. Also check these on older targets which did not ship a
# file manifest. A target with its own manifest decides for itself. Leave out the
# empty __init__.py files: an empty file here counts as damaged.
REQUIRED = {
    "__init__.py",
    "constants.py",
    "battle.py",
    "config.py",
    "damage_calculator.py",
    "evaluate.py",
    "helpers.py",
    "instruction_generator.py",
    "objects.py",
    "find_state_instructions.py",
    "data/__init__.py",
    "data/helpers.py",
    "data/parse_smogon_stats.py",
    "data/moves.json",
    "data/pokedex.json",
    "data/random_battle_sets.json",
    "select_best_move.py",
    "special_effects/abilities/before_move.py",
    "special_effects/abilities/end_of_turn.py",
    "special_effects/abilities/modify_attack_against.py",
    "special_effects/abilities/modify_attack_being_used.py",
    "special_effects/abilities/on_switch_in.py",
    "special_effects/items/end_of_turn.py",
    "special_effects/items/modify_attack_against.py",
    "special_effects/items/modify_attack_being_used.py",
    "special_effects/items/on_switch_in.py",
    "special_effects/moves/after_move.py",
    "special_effects/moves/modify_move.py",
    "special_effects/moves/move_special_effect.py",
    "switch_out_moves.py",
}


class MissingEngineError(ImportError):
    """The engine cannot be recovered locally. There is no game to start."""


def check_member_path(rel):
    if (
        any(part in ("", ".", "..") for part in rel.split("/"))
        or "\\" in rel
        or ":" in rel
        or "\x00" in rel
    ):
        raise ValueError(f"Invalid path in update archive: {rel}")


def engine_manifest(data=None):
    # Startup uses only the running add-on's manifest, never a save or backup.
    # Another version's engine may have dropped files that this one needs.
    required = REQUIRED if data is None else {"__init__.py"}
    if data is None:
        data = (Path(__file__).parent / MANIFEST).read_bytes()
    pin = json.loads(data)
    hashes = pin["files"]
    if (
        not re.fullmatch("[0-9a-f]{40}", pin["commit"])
        or not isinstance(hashes, dict)
        or not required.issubset(hashes)
    ):
        raise ValueError("Invalid battle engine manifest.")
    for name, digest in hashes.items():
        check_member_path(name)
        if not re.fullmatch("[0-9a-f]{64}", digest):
            raise ValueError(f"Invalid battle engine checksum for {name}.")
    return pin


def matches_engine(folder, hashes, *, copy_to=None):
    """A recovery copy may contain only bytes checked against the shipped hashes."""
    try:
        if _is_link(folder):
            return False
        checked = {folder}
        for name, digest in hashes.items():
            path = folder / name
            for parent in reversed(Path(name).parents):
                directory = folder / parent
                if directory not in checked:
                    if _is_link(directory):
                        return False
                    checked.add(directory)
            if not stat.S_ISREG(path.lstat().st_mode):
                return False
            content = path.read_bytes()
            if hashlib.sha256(content).hexdigest() != digest:
                return False
            if copy_to is not None:
                target = copy_to / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(content)
    except OSError:
        return False
    return True


def _only_bytecode(engine):
    """Older updaters preserve .pyc files, which can keep an empty package alive."""

    def fail(error):
        raise error

    for root, dirs, files in os.walk(engine, onerror=fail):
        if any(_is_link(Path(root) / name) for name in dirs + files):
            return False
        if files and (
            Path(root).name != "__pycache__"
            or not all(name.endswith(".pyc") for name in files)
        ):
            return False
    return True


def _recover_engine(addon, engine):
    # An update *to* this build still runs the previous updater. If Anki
    # stopped during its second download, the old engine is in a code backup.
    backups = addon / "user_files" / "update_backups"
    if _is_link(backups.parent) or _is_link(backups) or _is_link(engine):
        return False
    hashes = engine_manifest()["files"]
    for backup in backups.glob("ankimon_update_backup_*"):
        if _is_link(backup):
            continue
        with tempfile.TemporaryDirectory(dir=addon) as tmp:
            staged = Path(tmp) / "poke_engine"
            if matches_engine(backup / "poke_engine", hashes, copy_to=staged):
                # Publish the complete package at once. No files from the
                # backup other than the verified ones (in particular no .pyc).
                old = Path(tmp) / "old_bytecode"
                if engine.exists():
                    if not engine.is_dir() or not _only_bytecode(engine):
                        return False
                    engine.rename(old)
                try:
                    staged.rename(engine)
                except OSError:
                    if old.exists():
                        old.rename(engine)
                    raise
                return True
    return False


def _has_required(engine):
    return all((engine / name).is_file() for name in REQUIRED)


def ensure_engine(addon):
    """Do no network access or hashing at normal startup."""
    engine = addon / "poke_engine"
    if _has_required(engine):
        return
    try:
        if _recover_engine(addon, engine):
            return
    except (OSError, ValueError, KeyError, TypeError):
        # Windows may refuse to delete the temporary folder after the engine is
        # already back. Verified files are published all at once, or not at all.
        if _has_required(engine):
            return
    raise MissingEngineError(
        "Ankimon’s battle engine is missing or incomplete. Keep Ankimon installed "
        "and back up its user_files folder. Download Ankimon.ankiaddon from "
        "https://github.com/h0tp-ftw/ankimon/releases and use Tools → Add-ons → "
        "Install from file, then restart Anki."
    )
