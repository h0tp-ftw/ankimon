"""Headless helpers for detecting damaged Ankimon saves and restoring backups.

Deliberately imports nothing from ``aqt``, ``PyQt6``, or ``services`` so it
stays safe to import during early startup and in the Tier-1 headless harness.
Never deletes or overwrites a damaged save file without first creating a
verified ``.damaged-<timestamp>`` recovery copy.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import json
import os
from pathlib import Path
import shutil
import sqlite3
import stat
import tempfile
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple
import uuid

from ..save_import import (
    _digest,
    _fsync_directory,
    _fsync_file,
    _is_link,
    _is_lock_error,
    _retry_on_file_lock,
)

_SQLITE_SIDECARS = ("-wal", "-shm", "-journal")
_BACKUP_COPY_SIDECARS = ("-wal", "-journal")


@dataclass(frozen=True)
class ValidBackup:
    """Metadata for a backup SQLite file that passed ``PRAGMA quick_check``."""

    db_file: Path
    backup_dir: Path
    source: str
    label: str
    mtime: float
    size_bytes: int
    summary: Optional[Dict[str, Any]] = None
    timestamp_sort: float = 0.0


def is_corruption_error(error: BaseException) -> bool:
    """Return True when *error* reports SQLite file corruption or non-DB bytes."""
    if not isinstance(error, sqlite3.DatabaseError):
        return False
    code = getattr(error, "sqlite_errorcode", None)
    if code is not None:
        return (code & 0xFF) in (
            getattr(sqlite3, "SQLITE_CORRUPT", 11),
            getattr(sqlite3, "SQLITE_NOTADB", 26),
        )
    message = str(error).lower()
    return message in {
        "database disk image is malformed",
        "file is not a database",
    } or message.startswith(("malformed database schema", "database schema is corrupt"))


def is_lock_error(error: BaseException) -> bool:
    """Return True when SQLite could not acquire a lock on the save file."""
    return isinstance(error, sqlite3.Error) and _is_lock_error(error)


def is_zero_byte_save(db_path: Path) -> bool:
    """Return True when *db_path* is an existing 0-byte regular file."""
    try:
        info = Path(db_path).stat()
    except OSError:
        return False
    return stat.S_ISREG(info.st_mode) and info.st_size == 0


def backup_search_roots(
    user_dir: Path,
    profile_folder: Optional[Path] = None,
    addon_dir: Optional[Path] = None,
) -> List[Tuple[str, Path]]:
    """Return deduplicated ``(source_label, directory)`` pairs to scan."""
    candidates: List[Tuple[str, Path]] = []
    if profile_folder is not None:
        candidates.append(("Ankimon_Backups", Path(profile_folder) / "Ankimon_Backups"))
    if user_dir is not None:
        candidates.append(("user_files/backups", Path(user_dir) / "backups"))
    if addon_dir is not None:
        candidates.append(
            ("ankimon_backups", Path(addon_dir).parent / "ankimon_backups")
        )

    roots: List[Tuple[str, Path]] = []
    seen = set()
    for label, path in candidates:
        try:
            if _is_link(path) or not path.is_dir():
                continue
            resolved = path.resolve()
        except OSError:
            continue
        if resolved in seen:
            continue
        seen.add(resolved)
        roots.append((label, path))
    return roots


def _run_quick_check(db_file: Path, *, immutable: bool) -> bool:
    conn = None
    try:
        if immutable:
            uri = db_file.resolve().as_uri() + "?mode=ro&immutable=1"
            conn = sqlite3.connect(uri, uri=True, timeout=2.0)
        else:
            conn = sqlite3.connect(str(db_file), timeout=2.0)
        rows = conn.execute("PRAGMA quick_check").fetchall()
        return bool(rows) and all(row[0] == "ok" for row in rows)
    except (OSError, sqlite3.Error, ValueError):
        return False
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def _has_sidecars(db_file: Path) -> bool:
    return any(Path(str(db_file) + suffix).exists() for suffix in _BACKUP_COPY_SIDECARS)


def verify_sqlite_file(db_file: Path) -> bool:
    """Return True if *db_file* is a non-empty SQLite DB passing ``PRAGMA quick_check``.

    Never modifies the source directory or creates WAL/SHM sidecars beside a
    backup: clean files open read-only with ``immutable=1``, and files with
    sidecars are checked on a temporary private copy.
    """
    path = Path(db_file)
    try:
        if _is_link(path):
            return False
        info = path.stat()
        if not stat.S_ISREG(info.st_mode) or info.st_size <= 0:
            return False
    except OSError:
        return False

    if not _has_sidecars(path):
        return _run_quick_check(path, immutable=True)

    try:
        with tempfile.TemporaryDirectory(prefix="ankimon-backup-check-") as temp_dir:
            temp_root = Path(temp_dir)
            copy_target = temp_root / path.name
            shutil.copyfile(path, copy_target)
            for suffix in _BACKUP_COPY_SIDECARS:
                sidecar = Path(str(path) + suffix)
                if sidecar.is_file() and not _is_link(sidecar):
                    shutil.copyfile(sidecar, temp_root / sidecar.name)
            return _run_quick_check(copy_target, immutable=False)
    except OSError:
        return False


def _parse_timestamp(text: str) -> float:
    for fmt in (
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d_%H-%M-%S",
        "%Y%m%d_%H%M%S",
        "%Y-%m-%dT%H:%M:%S",
    ):
        try:
            return datetime.strptime(text.strip(), fmt).timestamp()
        except ValueError:
            continue
    return 0.0


def _read_backup_metadata(
    backup_dir: Path, db_filename: str, mtime: float
) -> Tuple[str, Optional[Dict[str, Any]], float]:
    summary: Optional[Dict[str, Any]] = None
    date_text = ""
    sort_ts = 0.0

    summary_path = backup_dir / "summary.json"
    if summary_path.is_file() and not _is_link(summary_path):
        try:
            raw = json.loads(summary_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                stats_key = (
                    "dev_stats" if db_filename == "ankimonDEV.db" else "normal_stats"
                )
                merged = dict(raw)
                db_stats = raw.get(stats_key)
                if isinstance(db_stats, dict):
                    merged.update(db_stats)
                summary = merged
                raw_date = str(merged.get("date") or "").strip()
                if raw_date:
                    date_text = raw_date
                    sort_ts = _parse_timestamp(raw_date)
        except (OSError, ValueError, TypeError):
            pass

    if not date_text:
        info_path = backup_dir / "backup_info.txt"
        if info_path.is_file() and not _is_link(info_path):
            try:
                first_line = info_path.read_text(encoding="utf-8").splitlines()[0]
                cleaned = first_line.replace("Backup created on:", "").strip()
                if cleaned:
                    date_text = cleaned
                    sort_ts = _parse_timestamp(cleaned)
            except (OSError, IndexError, ValueError):
                pass

    if not date_text:
        raw_name = backup_dir.name
        if raw_name.startswith("backup_"):
            trimmed = raw_name[len("backup_") :]
            sort_ts = _parse_timestamp(trimmed[:19]) or _parse_timestamp(trimmed[:15])
            date_text = trimmed.replace("_", " ")
        else:
            date_text = raw_name

    if not sort_ts:
        sort_ts = mtime

    return date_text, summary, sort_ts


def find_valid_backups(
    db_filename: str,
    user_dir: Path,
    profile_folder: Optional[Path] = None,
    addon_dir: Optional[Path] = None,
) -> List[ValidBackup]:
    """Scan backup directories and return verified backups, newest first."""
    found: List[ValidBackup] = []
    seen_files = set()

    for source_label, root in backup_search_roots(user_dir, profile_folder, addon_dir):
        try:
            entries = list(root.iterdir())
        except OSError:
            continue
        for entry in entries:
            if entry.name.startswith("."):
                continue
            try:
                if _is_link(entry) or not entry.is_dir():
                    continue
                candidate = entry / db_filename
                if _is_link(candidate) or not candidate.is_file():
                    continue
                resolved = candidate.resolve()
                if resolved in seen_files:
                    continue
                info = candidate.stat()
            except OSError:
                continue
            if not verify_sqlite_file(candidate):
                continue
            seen_files.add(resolved)
            label, summary, sort_ts = _read_backup_metadata(
                entry, db_filename, info.st_mtime
            )
            found.append(
                ValidBackup(
                    db_file=candidate,
                    backup_dir=entry,
                    source=source_label,
                    label=label,
                    mtime=info.st_mtime,
                    size_bytes=info.st_size,
                    summary=summary,
                    timestamp_sort=sort_ts,
                )
            )

    found.sort(key=lambda item: (item.timestamp_sort, item.mtime), reverse=True)
    return found


def detect_zero_byte_recovery(
    db_path: Path,
    user_dir: Path,
    profile_folder: Optional[Path] = None,
    addon_dir: Optional[Path] = None,
) -> List[ValidBackup]:
    """Return valid backups when *db_path* is 0 bytes; otherwise ``[]``."""
    target = Path(db_path)
    if not is_zero_byte_save(target):
        return []
    return find_valid_backups(target.name, user_dir, profile_folder, addon_dir)


def _timestamp_token(timestamp: Optional[str] = None) -> str:
    if timestamp:
        return timestamp
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def _unique_damaged_path(base_path: Path, stamp: str) -> Path:
    candidate = base_path.with_name(f"{base_path.name}.damaged-{stamp}")
    if not os.path.lexists(candidate):
        return candidate
    return base_path.with_name(
        f"{base_path.name}.damaged-{stamp}-{uuid.uuid4().hex[:8]}"
    )


def preserve_damaged_save(
    db_path: Path, timestamp: Optional[str] = None
) -> Optional[Path]:
    """Create a verified ``.damaged-<timestamp>`` copy of *db_path*.

    Never deletes or overwrites the original file. Returns the copy path, or
    ``None`` if *db_path* does not exist.
    """
    target = Path(db_path)
    if not target.exists():
        return None
    stamp = _timestamp_token(timestamp)
    copy_path = _unique_damaged_path(target, stamp)
    tmp_path = target.with_name(f"{copy_path.name}.{uuid.uuid4().hex[:8]}.tmp")
    try:
        tmp_path.touch(mode=0o600, exist_ok=False)
        shutil.copyfile(target, tmp_path)
        _fsync_file(tmp_path)
        if _digest(target) != _digest(tmp_path):
            raise RuntimeError(f"Recovery copy verification failed for {target.name}.")
        _retry_on_file_lock(lambda: os.replace(tmp_path, copy_path))
        _fsync_directory(target.parent)
        return copy_path
    finally:
        try:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
        except OSError:
            pass


def _stage_verified_backup_copy(backup_file: Path, staged_path: Path) -> None:
    """Copy *backup_file* (checkpointing sidecars if present) and verify it."""
    source = Path(backup_file)
    copied_sidecars: List[Path] = []
    staged_path.touch(mode=0o600, exist_ok=False)
    shutil.copyfile(source, staged_path)
    has_wal_or_journal = False
    for suffix in _BACKUP_COPY_SIDECARS:
        sidecar = Path(str(source) + suffix)
        if sidecar.is_file() and not _is_link(sidecar):
            dest = Path(str(staged_path) + suffix)
            shutil.copyfile(sidecar, dest)
            copied_sidecars.append(dest)
            has_wal_or_journal = True

    try:
        if has_wal_or_journal:
            conn = sqlite3.connect(str(staged_path), timeout=5.0)
            try:
                row = conn.execute("PRAGMA journal_mode").fetchone()
                if row and str(row[0]).lower() == "wal":
                    ckpt = conn.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
                    if not ckpt or ckpt[0] != 0 or ckpt[1] != ckpt[2]:
                        raise RuntimeError(
                            f"WAL checkpoint did not complete: {ckpt!r}"
                        )
                conn.commit()
            finally:
                conn.close()
        _fsync_file(staged_path)
        if not _run_quick_check(staged_path, immutable=True):
            raise ValueError(f"Selected backup failed integrity check: {source}")
    finally:
        for sidecar in copied_sidecars:
            try:
                sidecar.unlink(missing_ok=True)
            except OSError:
                pass
        for suffix in _SQLITE_SIDECARS:
            try:
                Path(str(staged_path) + suffix).unlink(missing_ok=True)
            except OSError:
                pass


def restore_backup_atomic(
    backup_file: Path,
    target_db: Path,
    *,
    timestamp: Optional[str] = None,
    logger=None,
    before_replace: Optional[Callable[[], None]] = None,
) -> Optional[Path]:
    """Safely restore *backup_file* over *target_db*.

    1. Stages and verifies the backup in a temporary sibling file.
    2. Preserves the existing *target_db* as ``<name>.damaged-<timestamp>``.
    3. Moves any stale SQLite sidecars aside to ``.damaged-<timestamp>`` so
       corrupt WAL/journal frames are never replayed onto the restored save.
    4. Atomically replaces *target_db* and fsyncs the parent directory.

    Returns the preserved ``.damaged-<timestamp>`` path (or ``None`` if
    *target_db* did not exist).
    """
    source = Path(backup_file)
    target = Path(target_db)
    if not source.is_file():
        raise FileNotFoundError(f"Backup file not found: {source}")
    if _is_link(source):
        raise ValueError(f"Refusing to restore from symlink: {source}")

    stamp = _timestamp_token(timestamp)
    target.parent.mkdir(parents=True, exist_ok=True)
    staged_path = target.with_name(f"{target.name}.restore-{uuid.uuid4().hex}.tmp")
    moved_sidecars: List[Tuple[Path, Path]] = []
    preserved_path: Optional[Path] = None

    try:
        _stage_verified_backup_copy(source, staged_path)

        if before_replace is not None:
            before_replace()

        if target.exists():
            preserved_path = preserve_damaged_save(target, timestamp=stamp)

        # Move stale sidecars aside so SQLite does not replay corrupt WAL/journal
        # data onto the freshly restored database. Never delete them.
        for suffix in _SQLITE_SIDECARS:
            sidecar = Path(str(target) + suffix)
            if os.path.lexists(sidecar):
                dest = _unique_damaged_path(sidecar, stamp)
                _retry_on_file_lock(lambda s=sidecar, d=dest: os.replace(s, d))
                moved_sidecars.append((sidecar, dest))

        _retry_on_file_lock(lambda: os.replace(staged_path, target))
        _fsync_directory(target.parent)
        if logger is not None:
            try:
                logger.log(
                    "info",
                    f"Restored save {target.name} from {source} (preserved: {preserved_path})",
                )
            except Exception:
                pass
        return preserved_path
    except Exception:
        for original, moved in reversed(moved_sidecars):
            try:
                if os.path.lexists(moved) and not os.path.lexists(original):
                    os.replace(moved, original)
            except OSError:
                pass
        try:
            if staged_path.exists():
                staged_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def format_size(num_bytes: int) -> str:
    """Format a byte count compactly for display."""
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes / (1024 * 1024):.1f} MB"


def format_backup_detail(backup: ValidBackup) -> str:
    """Short secondary line summarizing source, size, and optional stats."""
    parts = [backup.source, format_size(backup.size_bytes)]
    summary = backup.summary or {}
    pokemon_count = summary.get("pokemon_count")
    if isinstance(pokemon_count, int):
        parts.append(f"{pokemon_count} Pokémon")
    return "  ".join(parts)


def format_no_backups_warning(
    db_path: Path,
    reason: str,
    checked_dirs: Iterable[Path],
    *,
    is_lock: bool = False,
) -> str:
    """Build a clear warning when no valid backups are available."""
    target = Path(db_path)
    if is_lock:
        return (
            f"Ankimon could not open {target.name} because another program is holding it open.\n\n"
            f"Details: {reason}\n\n"
            "Your save was not changed. Close any other Anki windows or sync tools "
            "using this folder, then restart Anki."
        )
    places = "\n".join(f"• {path}" for path in checked_dirs)
    location_block = (
        f"\n\nFolders checked for valid backups:\n{places}" if places else ""
    )
    return (
        f"Ankimon could not open your save ({target.name}) and found no valid backups to restore.\n\n"
        f"Details: {reason}\n\n"
        f"Your existing file at {target} was left untouched.{location_block}\n\n"
        "Please make a copy of that file before making changes, or check your OS/cloud backups."
    )
