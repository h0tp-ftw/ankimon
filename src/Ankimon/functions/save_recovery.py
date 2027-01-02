"""Headless helpers for detecting damaged Ankimon saves and restoring backups.

Deliberately imports nothing from ``aqt``, ``PyQt6``, or ``services`` so it
stays safe to import during early startup and in the Tier-1 headless harness.
Never deletes or overwrites a damaged save file without first creating a
verified ``.damaged-<timestamp>`` recovery copy.
"""

from __future__ import annotations

import contextlib
from dataclasses import dataclass
from datetime import datetime
import errno
try:
    import fcntl
except ImportError:
    fcntl = None
import json
import os
from pathlib import Path
import shutil
import sqlite3
import stat
import sys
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
    _sqlite_uri,
)

_SQLITE_SIDECARS = ("-wal", "-shm", "-journal")
_BACKUP_COPY_SIDECARS = ("-wal", "-journal")
_LOCK_ERRNOS = frozenset(
    code
    for code in (
        errno.EAGAIN,
        getattr(errno, "EWOULDBLOCK", None),
        errno.EACCES,
    )
    if code is not None
)


class RestoreFinalizationError(RuntimeError):
    """Target save was replaced, but post-replace durability/cleanup failed."""

    def __init__(self, message: str, *, preserved_path: Optional[Path] = None):
        super().__init__(message)
        self.preserved_path = preserved_path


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
            uri = _sqlite_uri(db_file, "ro") + "&immutable=1"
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
        if not _run_quick_check(staged_path, immutable=True):
            raise ValueError(f"Selected backup failed integrity check: {source}")
        conn = sqlite3.connect(str(staged_path), timeout=5.0)
        try:
            with conn:
                conn.execute(
                    "CREATE TABLE IF NOT EXISTS metadata (key TEXT PRIMARY KEY, value TEXT)"
                )
                conn.execute(
                    "INSERT OR REPLACE INTO metadata (key, value) VALUES ('import_rebase_pending', '1')"
                )
            row = conn.execute("PRAGMA journal_mode").fetchone()
            if row and str(row[0]).lower() == "wal":
                ckpt = conn.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
                if not ckpt or ckpt[0] != 0 or ckpt[1] != ckpt[2]:
                    raise RuntimeError(
                        f"WAL checkpoint did not complete: {ckpt!r}"
                    )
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


def _restore_journal_path(target_db: Path) -> Path:
    target = Path(target_db)
    return target.parent / f".{target.name}.restore-journal.json"


def _pending_restore_path(target_db: Path) -> Path:
    target = Path(target_db)
    return target.parent / f".{target.name}.restore-pending.json"


def _write_json_atomic(
    path: Path, payload: Dict[str, Any], *, sync_dir: bool = True
) -> None:
    tmp = path.with_name(f"{path.name}.{uuid.uuid4().hex[:8]}.tmp")
    try:
        fd = os.open(tmp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle)
            handle.flush()
            os.fsync(handle.fileno())
        _retry_on_file_lock(lambda: os.replace(tmp, path))
        if sync_dir:
            _fsync_directory(path.parent)
    finally:
        try:
            if os.path.lexists(tmp):
                tmp.unlink(missing_ok=True)
        except OSError:
            pass


def _close_fds(fds: List[int]) -> None:
    while fds:
        fd = fds.pop()
        try:
            os.close(fd)
        except OSError:
            pass


def _acquire_posix_locks(paths: Iterable[Path]) -> List[int]:
    """Acquire non-blocking exclusive POSIX locks on existing regular files."""
    if fcntl is None:
        return []
    held: List[int] = []
    try:
        for path in paths:
            if not os.path.lexists(path) or _is_link(path) or not path.is_file():
                continue
            try:
                fd = os.open(path, os.O_RDWR)
            except PermissionError:
                try:
                    mode = stat.S_IMODE(path.stat().st_mode)
                except OSError:
                    mode = 0o600
                if (mode & 0o200) == 0:
                    continue
                raise
            try:
                fcntl.lockf(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as error:
                os.close(fd)
                if error.errno in _LOCK_ERRNOS or isinstance(error, BlockingIOError):
                    raise RuntimeError(
                        f"Another process is holding {path.name} open."
                    ) from error
                raise
            held.append(fd)
    except Exception:
        _close_fds(held)
        raise
    return held


def _release_sqlite_journals_and_check_locks(target: Path) -> None:
    """Ensure no other process holds locks on *target* or its SQLite journals."""
    if os.path.lexists(target) and _is_link(target):
        raise ValueError(f"Refusing to replace symlink: {target}")
    for suffix in _SQLITE_SIDECARS:
        sidecar = Path(str(target) + suffix)
        if os.path.lexists(sidecar) and _is_link(sidecar):
            raise ValueError(f"Refusing to relocate symlink journal: {sidecar}")

    held = _acquire_posix_locks(
        [target, *(Path(str(target) + suffix) for suffix in _SQLITE_SIDECARS)]
    )
    _close_fds(held)


@contextlib.contextmanager
def _exclusive_target_locks(target: Path):
    held = _acquire_posix_locks(
        [target, *(Path(str(target) + suffix) for suffix in _SQLITE_SIDECARS)]
    )
    try:
        yield
    finally:
        _close_fds(held)


def _remove_file_if_present(path: Path) -> None:
    try:
        if os.path.lexists(path):
            path.unlink(missing_ok=True)
    except OSError:
        pass


def _remove_file_strict(path: Path) -> None:
    if os.path.lexists(path):
        _retry_on_file_lock(lambda: path.unlink(missing_ok=True))


def _mark_record_mode_in_place(
    path: Path, record: Dict[str, Any], mode: str
) -> bool:
    """Durably update *path*'s ``mode`` in place so cleanup failures never revert."""
    if not os.path.lexists(path) or _is_link(path):
        return False
    updated = dict(record)
    updated["mode"] = mode
    encoded = json.dumps(updated).encode("utf-8")
    try:
        with path.open("r+b") as handle:
            original = handle.read()
            payload = (
                encoded.ljust(len(original), b" ")
                if len(encoded) <= len(original)
                else encoded
            )
            handle.seek(0)
            handle.write(payload)
            if len(payload) < len(original):
                handle.truncate(len(payload))
            handle.flush()
            os.fsync(handle.fileno())
        return True
    except OSError:
        try:
            _write_json_atomic(path, updated)
            return True
        except Exception:
            return False


def _restore_process_identity() -> str:
    from .. import save_import

    fn = getattr(save_import, "_process_identity", None)
    if callable(fn):
        return str(fn())
    identity = getattr(sys, "_ankimon_save_import_process", None)
    if identity is None or identity[0] != os.getpid():
        identity = (os.getpid(), uuid.uuid4().hex)
        setattr(sys, "_ankimon_save_import_process", identity)
    return f"{identity[0]}:{identity[1]}"


@contextlib.contextmanager
def _staging_lock(*, wait: bool = True):
    from .. import save_import

    lock_factory = getattr(save_import, "_process_staging_lock", None)
    if callable(lock_factory):
        lock = lock_factory()
        if hasattr(lock, "acquire") and hasattr(lock, "release"):
            if not lock.acquire(blocking=wait):
                busy_exc = getattr(save_import, "SaveOperationBusyError", RuntimeError)
                raise busy_exc(
                    "Save information is still loading. Please try again shortly."
                )
            try:
                yield
            finally:
                lock.release()
        else:
            with lock:
                yield
    else:
        yield


def _ensure_no_pending_import(target: Path) -> None:
    from .. import save_import

    pending_info_fn = getattr(save_import, "pending_import_info", None)
    if not callable(pending_info_fn):
        return
    already_pending_exc = getattr(
        save_import, "ImportAlreadyPendingError", RuntimeError
    )
    try:
        info = pending_info_fn(target)
    except ValueError as error:
        raise already_pending_exc(
            f"A save import record already exists for {target.name} and could not be read; "
            "cancel or resolve it before restoring a backup."
        ) from error
    if info is not None:
        raise already_pending_exc(
            f"A save import is already pending for {target.name}; "
            "cancel or resolve it before restoring a backup."
        )


def has_pending_import(target_db: Path) -> bool:
    """Return True when a pending or unreadable save import blocks restore."""
    try:
        _ensure_no_pending_import(Path(target_db))
    except Exception:
        return True
    return False


def cancel_pending_import_for_recovery(target_db: Path) -> bool:
    """Cancel a pending save import blocking recovery for *target_db*."""
    from .. import save_import

    cancel_fn = getattr(save_import, "cancel_pending_import", None)
    if not callable(cancel_fn):
        raise RuntimeError("Pending save import cancellation is unavailable.")
    return bool(cancel_fn(Path(target_db)))


def _is_retired_pending_record(record: Any) -> bool:
    return isinstance(record, dict) and (
        record.get("mode") in ("completed", "cancelled")
        or record.get("cancelled") is True
    )


def has_pending_restore(target_db: Path) -> bool:
    """Return True when *target_db* has an active pending restore or journal."""
    candidates = list(dict.fromkeys((Path(target_db), Path(target_db).resolve())))
    for candidate in candidates:
        journal_path = _restore_journal_path(candidate)
        if os.path.lexists(journal_path):
            return True
        pending_path = _pending_restore_path(candidate)
        if os.path.lexists(pending_path):
            if _is_link(pending_path):
                return True
            try:
                record = json.loads(pending_path.read_text(encoding="utf-8"))
                if not _is_retired_pending_record(record):
                    return True
            except (OSError, ValueError, TypeError):
                return True
    return False


def _move_remaining_sidecars(
    target: Path, sidecar_pairs: List[Tuple[Path, Path]], stamp: str
) -> None:
    remaining = [
        (orig, moved) for orig, moved in sidecar_pairs if os.path.lexists(orig)
    ]
    if not remaining:
        return
    with _exclusive_target_locks(target):
        for orig, moved in remaining:
            if not os.path.lexists(orig):
                continue
            dest = (
                moved
                if not os.path.lexists(moved)
                else _unique_damaged_path(orig, stamp)
            )
            _retry_on_file_lock(lambda s=orig, d=dest: os.replace(s, d))


def _retire_pending_restore_record(
    pending_path: Path,
    staged_path: Optional[Path],
    parent_dir: Path,
    record: Optional[Dict[str, Any]],
) -> None:
    if staged_path is not None and _is_safe_sibling(staged_path, parent_dir):
        _remove_file_if_present(staged_path)
    try:
        _remove_file_strict(pending_path)
        _fsync_directory(parent_dir)
    except Exception:
        _mark_record_mode_in_place(
            pending_path,
            record if isinstance(record, dict) else {"version": 1},
            "completed",
        )
        raise


def _pending_record_matches(
    record: Dict[str, Any],
    *,
    expected_digest: Optional[str],
    expected_token: Optional[str],
) -> bool:
    record_token = record.get("token")
    if expected_token is not None and isinstance(record_token, str):
        return record_token == expected_token
    return (
        expected_digest is not None
        and record.get("staged_digest") == expected_digest
    )


def _retire_matching_pending_restore(
    target: Path,
    *,
    expected_digest: Optional[str],
    expected_token: Optional[str],
) -> None:
    pending_path = _pending_restore_path(target)
    if not os.path.lexists(pending_path) or _is_link(pending_path):
        return
    try:
        record = json.loads(pending_path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return
    if not isinstance(record, dict):
        return
    if not _pending_record_matches(
        record, expected_digest=expected_digest, expected_token=expected_token
    ):
        return
    raw_staged = record.get("staged_path")
    staged_path = Path(raw_staged) if isinstance(raw_staged, str) else None
    _retire_pending_restore_record(pending_path, staged_path, target.parent, record)


def _retire_superseded_pending_restore(target: Path) -> None:
    pending_path = _pending_restore_path(target)
    if not os.path.lexists(pending_path) or _is_link(pending_path):
        return
    try:
        record = json.loads(pending_path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return
    if not isinstance(record, dict):
        return
    raw_staged = record.get("staged_path")
    staged_path = Path(raw_staged) if isinstance(raw_staged, str) else None
    _retire_pending_restore_record(pending_path, staged_path, target.parent, record)


def _read_journal_identity(
    journal_path: Path,
) -> Tuple[Optional[str], Optional[str]]:
    if _is_link(journal_path):
        return None, None
    try:
        record = json.loads(journal_path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return None, None
    if not isinstance(record, dict):
        return None, None
    token = record.get("pending_token")
    digest = record.get("staged_digest")
    return (
        token if isinstance(token, str) else None,
        digest if isinstance(digest, str) else None,
    )


def _is_safe_sibling(path: Path, parent: Path) -> bool:
    try:
        return (
            not _is_link(path)
            and path.parent.resolve() == parent.resolve()
        )
    except OSError:
        return False


def _complete_restore_transaction(
    staged_path: Path,
    staged_digest: str,
    target: Path,
    stamp: str,
    preserved_path: Optional[Path],
    sidecar_pairs: List[Tuple[Path, Path]],
    journal_path: Path,
    logger=None,
    pending_token: Optional[str] = None,
    on_replaced: Optional[Callable[[], None]] = None,
) -> Optional[Path]:
    moved_sidecars: List[Tuple[Path, Path]] = []
    replaced = False
    payload: Dict[str, Any] = {}
    try:
        with _exclusive_target_locks(target):
            payload = {
                "version": 1,
                "mode": "in_progress",
                "target": str(target),
                "staged_path": str(staged_path),
                "staged_digest": staged_digest,
                "timestamp": stamp,
                "preserved_path": str(preserved_path) if preserved_path is not None else None,
                "sidecars": [
                    {"original": str(orig), "moved": str(dest)}
                    for orig, dest in sidecar_pairs
                ],
            }
            if pending_token is not None:
                payload["pending_token"] = pending_token
            _write_json_atomic(journal_path, payload)

            # Move stale sidecars aside so SQLite does not replay corrupt WAL/journal
            # data onto the freshly restored database. Never delete them.
            for sidecar, dest in sidecar_pairs:
                if os.path.lexists(sidecar) and not os.path.lexists(dest):
                    _retry_on_file_lock(lambda s=sidecar, d=dest: os.replace(s, d))
                    moved_sidecars.append((sidecar, dest))

            _retry_on_file_lock(lambda: os.replace(staged_path, target))
            replaced = True
    except Exception:
        if not replaced:
            rollback_ok = True
            for original, moved in reversed(moved_sidecars):
                try:
                    if os.path.lexists(moved) and not os.path.lexists(original):
                        os.replace(moved, original)
                except OSError:
                    rollback_ok = False
            if rollback_ok:
                _remove_file_if_present(journal_path)
            _remove_file_if_present(staged_path)
        raise

    try:
        _fsync_directory(target.parent)
        if on_replaced is not None:
            on_replaced()
        _remove_file_strict(journal_path)
        _fsync_directory(target.parent)
    except Exception as error:
        _mark_record_mode_in_place(journal_path, payload, "installed")
        raise RestoreFinalizationError(
            f"Restored {target.name}, but finalization failed: {error}",
            preserved_path=preserved_path,
        ) from error

    if logger is not None:
        try:
            logger.log(
                "info",
                f"Restored save {target.name} (preserved: {preserved_path})",
            )
        except Exception:
            pass
    return preserved_path


def restore_backup_atomic(
    backup_file: Path,
    target_db: Path,
    *,
    timestamp: Optional[str] = None,
    logger=None,
    before_replace: Optional[Callable[[], None]] = None,
    wait_for_staging: bool = True,
    _check_pending_import: bool = True,
    _pending_token: Optional[str] = None,
    _on_replaced: Optional[Callable[[], None]] = None,
) -> Optional[Path]:
    """Safely restore *backup_file* over *target_db*.

    1. Stages and verifies the backup in a temporary sibling file.
    2. Requires exclusive ownership of *target_db* and its SQLite sidecars.
    3. Preserves the existing *target_db* as ``<name>.damaged-<timestamp>``.
    4. Persists a crash-recovery record before moving any sidecars aside.
    5. Moves stale SQLite sidecars aside to ``.damaged-<timestamp>`` so
       corrupt WAL/journal frames are never replayed onto the restored save.
    6. Atomically replaces *target_db* and fsyncs the parent directory.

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
    journal_path = _restore_journal_path(target)
    preserved_path: Optional[Path] = None

    retire_superseded = _on_replaced is None
    on_replaced = (
        _on_replaced
        if _on_replaced is not None
        else lambda: _retire_superseded_pending_restore(target)
    )

    with _staging_lock(wait=wait_for_staging):
        if _check_pending_import:
            _ensure_no_pending_import(target)
        try:
            _stage_verified_backup_copy(source, staged_path)
            staged_digest = _digest(staged_path)

            if before_replace is not None:
                before_replace()

            _release_sqlite_journals_and_check_locks(target)

            if target.exists():
                preserved_path = preserve_damaged_save(target, timestamp=stamp)

            sidecar_pairs: List[Tuple[Path, Path]] = []
            for suffix in _SQLITE_SIDECARS:
                sidecar = Path(str(target) + suffix)
                if os.path.lexists(sidecar):
                    sidecar_pairs.append((sidecar, _unique_damaged_path(sidecar, stamp)))

            return _complete_restore_transaction(
                staged_path,
                staged_digest,
                target,
                stamp,
                preserved_path,
                sidecar_pairs,
                journal_path,
                logger=logger,
                pending_token=_pending_token,
                on_replaced=on_replaced,
            )
        except RestoreFinalizationError:
            if retire_superseded:
                try:
                    _retire_superseded_pending_restore(target)
                except Exception:
                    pass
            raise
        except Exception:
            _remove_file_if_present(staged_path)
            raise


def stage_backup_restore(
    backup_file: Path,
    target_db: Path,
    *,
    label: str = "",
    wait_for_staging: bool = True,
) -> Path:
    """Stage a verified backup to be installed at next startup before DB open."""
    source = Path(backup_file)
    target = Path(target_db)
    if not source.is_file():
        raise FileNotFoundError(f"Backup file not found: {source}")
    if _is_link(source):
        raise ValueError(f"Refusing to stage symlink backup: {source}")

    with _staging_lock(wait=wait_for_staging):
        _ensure_no_pending_import(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        pending_path = _pending_restore_path(target)
        previous_staged: Optional[Path] = None
        if os.path.lexists(pending_path) and not _is_link(pending_path):
            try:
                old = json.loads(pending_path.read_text(encoding="utf-8"))
                if isinstance(old, dict) and isinstance(old.get("staged_path"), str):
                    candidate = Path(old["staged_path"])
                    if _is_safe_sibling(candidate, target.parent):
                        previous_staged = candidate
            except (OSError, ValueError, TypeError):
                pass

        staged_path = target.with_name(
            f".{target.name}.restore-pending-{uuid.uuid4().hex}.tmp"
        )
        try:
            _stage_verified_backup_copy(source, staged_path)
            staged_digest = _digest(staged_path)
            payload = {
                "version": 1,
                "mode": "pending",
                "token": uuid.uuid4().hex,
                "process": _restore_process_identity(),
                "target": str(target),
                "staged_path": str(staged_path),
                "staged_digest": staged_digest,
                "backup_file": str(source),
                "backup_label": label,
            }
            _write_json_atomic(pending_path, payload, sync_dir=False)
        except Exception:
            _remove_file_if_present(staged_path)
            raise

        if previous_staged is not None and previous_staged != staged_path:
            _remove_file_if_present(previous_staged)
        try:
            _fsync_directory(target.parent)
        except Exception as error:
            raise RestoreFinalizationError(
                f"Scheduled restore for {target.name}, but directory sync failed: {error}"
            ) from error
        return staged_path


def _resolve_interrupted_restore(target: Path, journal_path: Path, logger=None) -> Optional[Dict[str, Any]]:
    try:
        if _is_link(journal_path):
            raise ValueError(f"Refusing to read symlink recovery record: {journal_path}")
        record = json.loads(journal_path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError, TypeError) as error:
        raise RuntimeError(
            f"Unreadable save restore recovery record {journal_path}: {error}"
        ) from error

    if not isinstance(record, dict) or record.get("version") != 1:
        raise RuntimeError(f"Invalid save restore recovery record: {journal_path}")

    raw_staged = record.get("staged_path")
    staged_digest = record.get("staged_digest")
    stamp = str(record.get("timestamp") or _timestamp_token())
    raw_preserved = record.get("preserved_path")
    preserved_path = Path(raw_preserved) if isinstance(raw_preserved, str) else None

    if not isinstance(raw_staged, str) or not isinstance(staged_digest, str):
        raise RuntimeError(f"Incomplete save restore recovery record: {journal_path}")
    staged_path = Path(raw_staged)
    if not _is_safe_sibling(staged_path, target.parent):
        raise RuntimeError(f"Invalid staged path in recovery record: {staged_path}")

    sidecar_pairs: List[Tuple[Path, Path]] = []
    for item in record.get("sidecars") or ():
        if not isinstance(item, dict):
            continue
        orig_raw, moved_raw = item.get("original"), item.get("moved")
        if not isinstance(orig_raw, str) or not isinstance(moved_raw, str):
            continue
        orig, moved = Path(orig_raw), Path(moved_raw)
        if _is_safe_sibling(orig, target.parent) and _is_safe_sibling(moved, target.parent):
            sidecar_pairs.append((orig, moved))

    mode = record.get("mode")
    digest_matches = False
    if mode != "installed" and target.is_file() and not _is_link(target):
        try:
            digest_matches = _digest(target) == staged_digest
        except OSError:
            digest_matches = False

    if mode == "installed" or digest_matches:
        if mode != "installed":
            _move_remaining_sidecars(target, sidecar_pairs, stamp)
        try:
            _remove_file_if_present(staged_path)
            _fsync_directory(target.parent)
            _remove_file_strict(journal_path)
            _fsync_directory(target.parent)
        except Exception as error:
            _mark_record_mode_in_place(journal_path, record, "installed")
            raise RestoreFinalizationError(
                f"Restored {target.name}, but finalization failed: {error}",
                preserved_path=preserved_path,
            ) from error
        return {"status": "completed", "preserved_path": preserved_path}

    if (
        staged_path.is_file()
        and not _is_link(staged_path)
        and _digest(staged_path) == staged_digest
        and _run_quick_check(staged_path, immutable=True)
    ):
        _release_sqlite_journals_and_check_locks(target)
        if target.exists() and (
            preserved_path is None or not os.path.lexists(preserved_path)
        ):
            preserved_path = preserve_damaged_save(target, timestamp=stamp)
        replaced = False
        try:
            with _exclusive_target_locks(target):
                for orig, moved in sidecar_pairs:
                    if os.path.lexists(orig) and not os.path.lexists(moved):
                        _retry_on_file_lock(lambda s=orig, d=moved: os.replace(s, d))
                _retry_on_file_lock(lambda: os.replace(staged_path, target))
                replaced = True
        except Exception:
            if not replaced:
                rollback_ok = True
                for orig, moved in reversed(sidecar_pairs):
                    try:
                        if os.path.lexists(moved) and not os.path.lexists(orig):
                            os.replace(moved, orig)
                    except OSError:
                        rollback_ok = False
                if rollback_ok:
                    _remove_file_if_present(journal_path)
            raise
        try:
            _fsync_directory(target.parent)
            _remove_file_strict(journal_path)
            _fsync_directory(target.parent)
        except Exception as error:
            _mark_record_mode_in_place(journal_path, record, "installed")
            raise RestoreFinalizationError(
                f"Restored {target.name}, but finalization failed: {error}",
                preserved_path=preserved_path,
            ) from error
        if logger is not None:
            try:
                logger.log(
                    "info",
                    f"Completed interrupted restore for {target.name} (preserved: {preserved_path})",
                )
            except Exception:
                pass
        return {"status": "recovered_forward", "preserved_path": preserved_path}

    with _exclusive_target_locks(target):
        for orig, moved in reversed(sidecar_pairs):
            if os.path.lexists(moved) and not os.path.lexists(orig):
                _retry_on_file_lock(lambda m=moved, o=orig: os.replace(m, o))
        _remove_file_if_present(staged_path)
        _remove_file_if_present(journal_path)
        _fsync_directory(target.parent)
    return {"status": "rolled_back", "preserved_path": preserved_path}


def resolve_pending_restore(target_db: Path, *, logger=None) -> Optional[Dict[str, Any]]:
    """Resolve any interrupted or staged backup restore before opening *target_db*."""
    target = Path(target_db)
    journal_path = _restore_journal_path(target)
    if os.path.lexists(journal_path):
        journal_token, journal_digest = _read_journal_identity(journal_path)
        try:
            result = _resolve_interrupted_restore(target, journal_path, logger=logger)
        except RestoreFinalizationError:
            try:
                _retire_matching_pending_restore(
                    target,
                    expected_digest=journal_digest,
                    expected_token=journal_token,
                )
            except Exception:
                pass
            raise
        if result is not None:
            if result.get("status") in ("completed", "recovered_forward"):
                try:
                    _retire_matching_pending_restore(
                        target,
                        expected_digest=journal_digest,
                        expected_token=journal_token,
                    )
                except RestoreFinalizationError:
                    raise
                except Exception as error:
                    raise RestoreFinalizationError(
                        f"Restored {target.name}, but retiring the pending restore request failed: {error}",
                        preserved_path=result.get("preserved_path"),
                    ) from error
            return result

    pending_path = _pending_restore_path(target)
    if not os.path.lexists(pending_path):
        return None
    if _is_link(pending_path):
        raise ValueError(f"Refusing to read symlink pending restore record: {pending_path}")
    try:
        record = json.loads(pending_path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError) as error:
        raise RuntimeError(
            f"Unreadable pending save restore record {pending_path}: {error}"
        ) from error
    if _is_retired_pending_record(record):
        raw_staged = record.get("staged_path")
        retired_staged = Path(raw_staged) if isinstance(raw_staged, str) else None
        try:
            _retire_pending_restore_record(
                pending_path, retired_staged, target.parent, record
            )
        except Exception as error:
            raise RestoreFinalizationError(
                f"Cleaning up retired restore request for {target.name} failed: {error}"
            ) from error
        return None
    if not isinstance(record, dict) or record.get("version") != 1:
        raise RuntimeError(f"Invalid pending save restore record: {pending_path}")
    staged_process = record.get("process")
    if isinstance(staged_process, str) and staged_process == _restore_process_identity():
        return None

    raw_staged = record.get("staged_path")
    staged_digest = record.get("staged_digest")
    if not isinstance(raw_staged, str) or not isinstance(staged_digest, str):
        raise RuntimeError(f"Incomplete pending save restore record: {pending_path}")
    staged_path = Path(raw_staged)
    if not _is_safe_sibling(staged_path, target.parent):
        raise RuntimeError(f"Invalid staged path in pending restore record: {staged_path}")
    if (
        not staged_path.is_file()
        or _is_link(staged_path)
        or _digest(staged_path) != staged_digest
        or not _run_quick_check(staged_path, immutable=True)
    ):
        _remove_file_if_present(staged_path)
        _remove_file_if_present(pending_path)
        raise RuntimeError(f"Staged backup copy is missing or damaged: {staged_path}")

    pending_token = record.get("token")
    try:
        preserved = restore_backup_atomic(
            staged_path,
            target,
            logger=logger,
            _check_pending_import=False,
            _pending_token=pending_token if isinstance(pending_token, str) else None,
            _on_replaced=lambda: _retire_pending_restore_record(
                pending_path, staged_path, target.parent, record
            ),
        )
    except RestoreFinalizationError:
        try:
            _retire_pending_restore_record(
                pending_path, staged_path, target.parent, record
            )
        except Exception:
            pass
        raise
    return {"status": "installed", "preserved_path": preserved}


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
