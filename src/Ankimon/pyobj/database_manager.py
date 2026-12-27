"""
AnkimonDB - Consolidated Database Manager for Ankimon

This module provides a SQLite-based storage solution for all Ankimon game data,
replacing multiple JSON files with a single, obfuscated database file.
"""

import json
import math
import os
import sqlite3
import stat
import threading
import uuid
import weakref
import shutil
import time
import contextlib
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple, Union

import csv
from ..resources import (
    user_path,
    csv_file_items_cost,
    mypokemon_path,
    mainpokemon_path,
    items_path,
    badges_path,
    team_pokemon_path as team_path,
)
from ..functions.gift_lock import UNLOCK_LEVEL, unlock_level, why_locked


# --- Thread-safe connection layer (Stage A scaffolding) --------------------
#
# Re-fit from BRRRR_Experimental: a thin ConnectionWrapper plus per-thread
# connections let the async-boot path and (deferred) mobile-review engine touch
# the DB off the GUI thread without tripping sqlite's default same-thread guard.
# Kept aqt-free (the thread check imports PyQt6 lazily and degrades to "main
# thread" when there is no QApplication). Backward compatible: on the GUI thread
# callers get the same single shared connection they always did, now WAL-mode.


class CursorWrapper:
    """Wraps a sqlite3.Cursor, proxying everything, holding a connection lease
    during its lifetime to prevent connection closure during in-flight operations."""

    def __init__(self, cursor, conn_wrapper, *, lease_acquired=False):
        self._cursor = cursor
        self._conn_wrapper = conn_wrapper
        self._lease_released = False
        if not lease_acquired:
            self._conn_wrapper.acquire_lease()

    def release_lease(self):
        if not self._lease_released:
            self._lease_released = True
            try:
                self._conn_wrapper.release_lease()
            except Exception:
                pass

    def __del__(self):
        self.release_lease()

    def close(self):
        try:
            self._cursor.close()
        finally:
            self.release_lease()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
        return False

    def execute(self, *args, **kwargs):
        return self._run("execute", args, kwargs)

    def executemany(self, *args, **kwargs):
        return self._run("executemany", args, kwargs)

    def _run(self, method, args, kwargs):
        was_in_transaction = self._conn_wrapper._in_transaction()
        try:
            getattr(self._cursor, method)(*args, **kwargs)
        except sqlite3.OperationalError as error:
            self._conn_wrapper._drop_busy_implicit_transaction(
                was_in_transaction, error
            )
            raise
        return self

    def __iter__(self):
        return self

    def __next__(self):
        return next(self._cursor)

    def __getattr__(self, name):
        return getattr(self._cursor, name)


def _is_busy(error):
    text = str(error).lower()
    return isinstance(error, sqlite3.OperationalError) and (
        "locked" in text or "busy" in text
    )


def _is_corruption(error):
    if not isinstance(error, sqlite3.DatabaseError):
        return False
    code = getattr(error, "sqlite_errorcode", None)
    if code is not None:
        # The low byte identifies the primary SQLite result for extended errors.
        return (code & 0xFF) in (
            getattr(sqlite3, "SQLITE_CORRUPT", 11),
            getattr(sqlite3, "SQLITE_NOTADB", 26),
        )
    # Older Python runtimes do not expose SQLite result codes.
    message = str(error).lower()
    return message in {
        "database disk image is malformed",
        "file is not a database",
    } or message.startswith("malformed database schema")


class ConnectionWrapper:
    """Wraps a sqlite3.Connection, proxying everything, with a re-entrant
    ``with conn:`` transaction and an opt-out commit flag (used by bulk paths)."""

    def __init__(self, conn, db_mgr=None):
        self._conn = conn
        self._disable_commit = False
        # Each Pokémon's moves before its first reward in a mobile transaction.
        self._moves_before_rewards = None
        self._db_mgr = db_mgr
        self._db_path = db_mgr.db_path if db_mgr is not None else None
        self._txn_depth = 0
        self._dirty_ownership_cache = False
        self._ownership_cache_cleared = False
        self._lease_lock = threading.Lock()
        self._lease_count = 0
        self._close_pending = False
        self._closed = False
        self._pending_repair = None

    def acquire_lease(self):
        with self._lease_lock:
            self._lease_count += 1

    def release_lease(self):
        with self._lease_lock:
            self._lease_count = max(0, self._lease_count - 1)
            if self._lease_count:
                return
            if self._close_pending and not self._closed:
                try:
                    self._conn.close()
                    self._closed = True
                except Exception:
                    pass
            pending = self._pending_repair
        if pending is not None and not self._closed:
            self._request_repair(pending)

    def _request_repair(self, error):
        """Attempt repair and say whether a standalone statement can retry."""
        with self._lease_lock:
            if self._closed:
                return False
            if self._lease_count:
                # Wait for enclosing transactions and cursors. A traceback
                # could pin those leases, so keep only the error message.
                self._pending_repair = str(error)
                return False
            try:
                can_retry = not self._conn.in_transaction
            except sqlite3.Error:
                # Rollback can itself fail on a dead handle. Preserve the
                # operation's original error even if this state is unreadable.
                can_retry = False
        # A concurrent profile switch or repair can already have closed this
        # handle. Never repair the replacement profile on its behalf.
        with self._db_mgr._conn_lock:
            if self._closed or self._db_mgr._is_repairing:
                return False
            try:
                self._db_mgr.repair_database()
            except Exception as error:
                self._db_mgr._log("error", f"Automatic database repair failed: {error}")
                return False
            return can_retry

    def cancel_close(self):
        """Cancel a deferred close after the manager's drain attempt times out."""
        with self._lease_lock:
            if not self._closed:
                self._close_pending = False

    def _commit(self):
        # A caught corruption error still invalidates the outer transaction.
        if self._pending_repair is not None:
            raise sqlite3.DatabaseError(self._pending_repair)
        self._conn.commit()

    def _remember_corruption(self, error):
        if self._db_mgr is not None and _is_corruption(error):
            # This caller holds a lease. Its final release attempts repair.
            self._pending_repair = str(error)

    def _rollback_after_failure(self):
        try:
            self._conn.rollback()
        except Exception as error:
            self._remember_corruption(error)

    def commit(self):
        self.acquire_lease()
        committed = False
        dirty = False
        try:
            if not self._disable_commit:
                self._commit()
                committed = True
                dirty = self._dirty_ownership_cache
                self._dirty_ownership_cache = False
        except sqlite3.DatabaseError as error:
            if self._db_mgr is not None and (
                self._pending_repair is not None or _is_corruption(error)
            ):
                self._remember_corruption(error)
                self._dirty_ownership_cache = False
                self._rollback_after_failure()
            # A replacement connection cannot commit this transaction.
            raise
        finally:
            self.release_lease()
        if committed and dirty and self._db_mgr is not None:
            self._db_mgr._clear_reviewer_ownership_cache()

    def rollback(self):
        self.acquire_lease()
        try:
            self._conn.rollback()
            self._dirty_ownership_cache = False
        except sqlite3.DatabaseError as error:
            self._remember_corruption(error)
            raise
        finally:
            self.release_lease()

    def close(self, wait_seconds: float = 0.0) -> bool:
        """Close when leases drain; return ``False`` if the deadline expires."""
        deadline = time.monotonic() + max(0.0, wait_seconds)
        while True:
            with self._lease_lock:
                self._close_pending = True
                if self._closed:
                    return True
                if self._lease_count == 0:
                    try:
                        self._conn.close()
                        self._closed = True
                        return True
                    except Exception:
                        return False
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.01)

    def _leased_cursor(self, method, args, kwargs):
        self.acquire_lease()
        try:
            raw = getattr(self._conn, method)(*args, **kwargs)
            # Transfer the lease so close() cannot interrupt the handoff.
            return CursorWrapper(raw, self, lease_acquired=True)
        except BaseException:
            self.release_lease()
            raise

    def _run_cursor_method(self, method, args, kwargs):
        try:
            return self._leased_cursor(method, args, kwargs)
        except sqlite3.DatabaseError as error:
            if self._db_mgr is None:
                raise
            if (
                isinstance(error, sqlite3.ProgrammingError)
                and "closed database" in str(error).lower()
            ):
                # The underlying handle can also be closed outside its wrapper.
                with self._lease_lock:
                    self._closed = True
                if self._txn_depth:
                    raise
            elif _is_corruption(error):
                if not self._request_repair(error) or method == "executemany":
                    # A batch may already have consumed input or committed rows.
                    raise
            else:
                raise
            with self._db_mgr._conn_lock:
                if self._db_mgr.db_path != self._db_path:
                    raise  # Never redirect a stale operation into another profile.
                fresh = self._db_mgr._get_connection()
            return fresh._leased_cursor(method, args, kwargs)

    def _in_transaction(self):
        try:
            return self._conn.in_transaction
        except sqlite3.Error:
            return True  # Unknown state: leave it to the owner.

    def _drop_busy_implicit_transaction(self, was_in_transaction, error):
        """Roll back the transaction Python opened for a write that found the
        save busy. Nothing ran in it, but in rollback-journal mode it keeps
        the read lock its statement took, so another writer's commit (a
        mobile Resolve All on its worker) would wait on it until that failed
        too. A transaction someone else owns is left alone."""
        if (
            not was_in_transaction
            and not self._txn_depth
            and not self._disable_commit
            and _is_busy(error)
            and self._in_transaction()
        ):
            self._rollback_after_failure()

    def _run_statement(self, method, args, kwargs):
        was_in_transaction = self._in_transaction()
        try:
            return self._run_cursor_method(method, args, kwargs)
        except sqlite3.OperationalError as error:
            self._drop_busy_implicit_transaction(was_in_transaction, error)
            raise

    def execute(self, *args, **kwargs):
        return self._run_statement("execute", args, kwargs)

    def executemany(self, *args, **kwargs):
        return self._run_statement("executemany", args, kwargs)

    def cursor(self, *args, **kwargs):
        return self._run_cursor_method("cursor", args, kwargs)

    def __getattr__(self, name):
        return getattr(self._conn, name)

    def __enter__(self):
        self.acquire_lease()
        try:
            if self._txn_depth == 0:
                self._ownership_cache_cleared = False
                self._conn.execute("BEGIN")
            self._txn_depth += 1
            return self
        except BaseException as error:
            self._remember_corruption(error)
            self.release_lease()
            raise

    def __exit__(self, exc_type, exc_val, exc_tb):
        self._txn_depth -= 1
        committed = False
        dirty = False
        try:
            if exc_val is not None:
                self._remember_corruption(exc_val)
                if self._txn_depth == 0:
                    self._dirty_ownership_cache = False
                    self._rollback_after_failure()
            elif self._txn_depth == 0:
                # Context-managed transactions commit even when bulk callers
                # have disabled individual commit() calls.
                try:
                    self._commit()
                    committed = True
                    dirty = self._dirty_ownership_cache
                    self._dirty_ownership_cache = False
                except BaseException as error:
                    self._remember_corruption(error)
                    self._dirty_ownership_cache = False
                    self._rollback_after_failure()
                    raise
            return False
        finally:
            self.release_lease()
            if committed and dirty and self._db_mgr is not None:
                self._ownership_cache_cleared = True
                self._db_mgr._clear_reviewer_ownership_cache()


def _is_main_thread() -> bool:
    """True on Qt's GUI thread, or whenever Qt is not loaded (headless / the
    Tier-1 no-Qt harness / tests).

    Deliberately consults ``sys.modules`` instead of importing PyQt6: force-loading
    the Qt libraries inside the aqt-free Tier-1 harness (where PyQt6 may be
    *installed* but must never be *initialized*) crashes with 'Qt requires a
    QCoreApplication'. If Qt has not been loaded, we are headless → treat as main
    thread. In real Anki, Qt is always already loaded, so the real check runs."""
    import sys

    qtwidgets = sys.modules.get("PyQt6.QtWidgets")
    qtcore = sys.modules.get("PyQt6.QtCore")
    if qtwidgets is None or qtcore is None:
        return True
    try:
        app_cls = getattr(qtwidgets, "QApplication", None)
        qcore_cls = getattr(qtcore, "QCoreApplication", None)
        qthread_cls = getattr(qtcore, "QThread", None)
        if not (
            isinstance(app_cls, type)
            and isinstance(qcore_cls, type)
            and isinstance(qthread_cls, type)
        ):
            return True
        app = app_cls.instance()
        if not app or not isinstance(app, qcore_cls):
            return True
        return qthread_cls.currentThread() == app.thread()
    except Exception:
        return True


# --- Legacy-save normalisation helpers ----------------------------------------
# Shared by AnkimonDB.migrate_from_json() (the harness/test path) and
# MigrationDialog._run_migration() (the path users hit on upgrade) so both apply
# the same rules to the loosely-typed JSON that older Ankimon versions wrote:
# items.json as a flat list of strings, Pokémon without an individual_id, and
# quantities stored as strings.

_LEGACY_ITEM_NAME_KEYS = ("item", "item_name", "name")
_LEGACY_ITEM_QUANTITY_KEYS = ("quantity", "amount")


def is_valid_individual_id(value: Any) -> bool:
    """Only a non-empty string may be used as an individual_id.

    Legacy saves have carried ``null``, ``""`` and even lists or dicts here; a
    list or dict raises ``TypeError`` the moment it is used as a set key.
    """
    return isinstance(value, str) and bool(value.strip())


def canonical_pokemon_name(name: Any) -> str:
    """Lowercase, separator-stripped key for comparing Pokémon names."""
    return str(name or "").replace(" ", "").replace("-", "").replace("_", "").lower()


def legacy_species_id(record: Dict[str, Any]) -> str:
    """Return a comparable species key across legacy ``id`` aliases."""
    value = record.get("species_id")
    if value is None:
        value = record.get("id")
    return "" if value is None else str(value)


def coerce_item_quantity(value: Any) -> Optional[int]:
    """Normalise a legacy item quantity to a positive int, or None if invalid.

    ``None``, booleans, non-numeric strings, zero and negatives are invalid.
    """
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        quantity = value
    elif isinstance(value, float):
        if not value.is_integer():
            return None
        quantity = int(value)
    elif isinstance(value, str):
        try:
            quantity = int(value.strip())
        except ValueError:
            return None
    else:
        return None
    return quantity if quantity > 0 else None


def normalize_legacy_item(
    item: Any,
) -> Optional[Tuple[str, int, Optional[Dict[str, Any]]]]:
    """Return ``(item_name, quantity, extra_data)`` for one items.json entry, or None to skip it.

    Accepts the flat-string format (``"potion"``) and dict entries under any of
    the legacy name/quantity keys. Names are lowercased so ``"Potion"`` and
    ``"potion"`` fold into one row and hit the items.csv identifier. A dict with
    no quantity key defaults to 1; an explicit invalid quantity skips the entry
    rather than writing junk to the DB.
    """
    if isinstance(item, str):
        name = item.strip().lower()
        return (name, 1, None) if name else None
    if not isinstance(item, dict):
        return None
    name = None
    for key in _LEGACY_ITEM_NAME_KEYS:
        candidate = item.get(key)
        if isinstance(candidate, str) and candidate.strip():
            name = candidate.strip().lower()
            break
    if not name:
        return None
    raw_quantity: Any = 1
    for key in _LEGACY_ITEM_QUANTITY_KEYS:
        if key in item:
            raw_quantity = item[key]
            break
    quantity = coerce_item_quantity(raw_quantity)
    if quantity is None:
        return None
    return (name, quantity, item)


def aggregate_legacy_items(
    items_list: Any,
) -> Dict[str, Tuple[int, Optional[Dict[str, Any]]]]:
    """Fold an items.json list into ``{name: (total_quantity, extra_data)}``.

    Duplicate entries accumulate and invalid entries are dropped. Writing the
    result with ONE upsert per name keeps the migration idempotent, so a Retry
    after a partial failure cannot double anyone's inventory.
    """
    totals: Dict[str, Tuple[int, Optional[Dict[str, Any]]]] = {}
    if not isinstance(items_list, list):
        return totals
    for item in items_list:
        normalized = normalize_legacy_item(item)
        if normalized is None:
            continue
        name, quantity, extra_data = normalized
        prev_quantity, prev_extra = totals.get(name, (0, None))
        totals[name] = (
            prev_quantity + quantity,
            prev_extra if prev_extra is not None else extra_data,
        )
    return totals


def find_matching_captured(
    main_pokemon: Dict[str, Any], all_captured: Iterable[Any]
) -> Optional[Dict[str, Any]]:
    """Locate the captured record that is the same Pokémon as ``main_pokemon``.

    Legacy ``mainpokemon.json`` rarely carries an individual_id, so match on
    species id, level, IVs and a canonical name: a case- or hyphen-only name
    difference must not turn the starter into a second captured row.
    """
    target_name = canonical_pokemon_name(main_pokemon.get("name"))
    for candidate in all_captured or ():
        if not isinstance(candidate, dict):
            continue
        if (
            legacy_species_id(candidate) == legacy_species_id(main_pokemon)
            and candidate.get("level") == main_pokemon.get("level")
            and canonical_pokemon_name(candidate.get("name")) == target_name
            and candidate.get("iv") == main_pokemon.get("iv")
        ):
            return candidate
    return None


SHEDINJA_DEX_ID = 292

# Bump when pokedex.json corrects a form's ability, to re-run the startup refresh.
SPECIES_ABILITY_REFRESH = "1"


def _ability_key(name: Any) -> str:
    return "".join(c for c in str(name or "").lower() if c.isalnum())


def required_species_ability(record: Dict[str, Any]) -> Optional[str]:
    """The ability ``record`` must have, when it holds a different one; else None.

    The form is resolved strictly by its saved id, and the saved name must name
    that same form: search_pokedex's fall-back to a shorter, base-species name
    would hand a form its base species' ability. Only a form with exactly one
    listed ability has a required one.
    """
    from ..functions.pokedex_functions import _load_pokedex_cache, search_pokedex_by_id

    key = search_pokedex_by_id(record.get("id"))
    entry = _load_pokedex_cache().get(key) if isinstance(key, str) else None
    if not isinstance(entry, dict) or _ability_key(record.get("name")) != key:
        return None
    abilities = [a for a in (entry.get("abilities") or {}).values() if a]
    if len(abilities) != 1:
        return None
    if _ability_key(record.get("ability")) == _ability_key(abilities[0]):
        return None
    return abilities[0]


def is_shedinja(pokemon_id=None, pokemon_name=None) -> bool:
    """Return True if the species is Shedinja (#292), whose max HP is always 1."""
    if pokemon_id is not None and not isinstance(pokemon_id, bool):
        if isinstance(pokemon_id, int) and pokemon_id == SHEDINJA_DEX_ID:
            return True
        if isinstance(pokemon_id, str) and pokemon_id.strip() == str(SHEDINJA_DEX_ID):
            return True
    if isinstance(pokemon_name, str) and pokemon_name.strip().lower() == "shedinja":
        return True
    return False


def canonicalize_pokemon_record(
    data: Dict[str, Any], *, allow_legacy_hp: bool = False
) -> Dict[str, Any]:
    """Return the canonical form of a captured-Pokemon record.

    #975 makes ``save_pokemon`` / ``save_main_pokemon`` / every read path
    canonicalise HP data: a legacy top-level ``hp`` is dropped, the
    authoritative value is written to ``current_hp``, and the value is
    clamped to the record's own derivable max HP. This module-level helper is
    the single source of truth for that transformation.

    ``legacy_migration.py`` MUST build its read-back expectation with this
    function rather than reimplementing the shape: the migration compares a
    just-saved row against an expected record, and if the two sides disagree
    by even one key (e.g. the migration keeps ``hp``, the save drops it) every
    migrated entry fails verification and rolls back.

    ``allow_legacy_hp=True`` lets a caller accept an incoming ``hp`` key as the
    source of ``current_hp`` (used by the migration and the startup sweep);
    the saved row never contains ``hp`` either way. ``allow_legacy_hp=False``
    (the default, and what every public save/read path uses) ignores ``hp``
    and only reads ``current_hp`` — so an in-memory caller that hands
    ``save_pokemon`` an ``hp``-only record gets a row without HP, which is the
    documented #975 contract.
    """
    return AnkimonDB._canonicalize_pokemon_hp(data, allow_legacy_hp=allow_legacy_hp)


def _matching_repair_copy(
    fresh: Path, pattern: str, *, durable=False
) -> Optional[Path]:
    """Find an existing standalone copy with exactly the freshly built bytes."""
    expected = fresh.stat()
    # FlushFileBuffers on Windows requires a writable handle. On POSIX a
    # protected, read-only backup can be verified and synced in place.
    mode = "r+b" if durable and os.name == "nt" else "rb"

    def open_candidate(name, flags):
        return os.open(
            name, flags | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        )

    for candidate in fresh.parent.glob(pattern):
        if candidate == fresh:
            continue
        try:
            info = candidate.lstat()
            if (
                not stat.S_ISREG(info.st_mode)
                or info.st_nlink != 1
                or info.st_size != expected.st_size
                or getattr(info, "st_reparse_tag", 0)
                or any(
                    os.path.lexists(str(candidate) + suffix)
                    for suffix in ("-wal", "-shm", "-journal")
                )
            ):
                continue
            if durable and (
                info.st_mode != expected.st_mode
                or info.st_uid != expected.st_uid
                or info.st_gid != expected.st_gid
            ):
                continue
            with (
                open(candidate, mode, opener=open_candidate) as saved,
                fresh.open("rb") as rebuilt,
            ):
                if not os.path.samestat(info, os.fstat(saved.fileno())):
                    continue
                for block in iter(lambda: rebuilt.read(1024 * 1024), b""):
                    if saved.read(len(block)) != block:
                        break
                else:
                    if not saved.read(1):
                        if durable:
                            os.fsync(saved.fileno())
                        if os.path.samestat(info, candidate.lstat()):
                            return candidate
        except OSError:
            # An unreadable or locked file cannot stand in for this copy.
            continue
    return None


class AnkimonDB:
    """Handles all database operations for Ankimon. Stores data in SQLite."""

    DB_FILENAME = "ankimon.db"

    # Every connection (GUI + per-background-thread) waits this long for a
    # write lock before sqlite raises "database is locked". See _prepare_connection.
    _BUSY_TIMEOUT_MS = 30000

    def __init__(
        self,
        logger=None,
        db_path: Optional[Union[str, Path]] = None,
        *,
        wal: bool = False,
    ):
        self.logger = logger
        # db_path override supports multi-profile / account switching (switch_database).
        if db_path:
            self.db_path = Path(db_path)
        else:
            self.db_path = user_path / self.DB_FILENAME
        # WAL is OPT-IN (default off) to preserve main's single-file persistence /
        # backup guard: probe_persistence and BackupManager copy just ``ankimon.db``,
        # which would miss WAL's ``-wal`` sidecar. A deferred concurrent-writer leaf
        # (mobile-sync) turns WAL on together with a checkpoint-before-copy backup fix.
        self._wal = wal
        self._connection: Optional[ConnectionWrapper] = None  # GUI-thread connection
        self._local_conn = threading.local()  # per-background-thread
        self._all_connections = []
        self._conn_lock = threading.RLock()
        # Serialises the read-modify-write of the pokedex_caught / pokedex_seen
        # user_data lists. save_pokemon() runs on the background mobile-sync
        # thread as well as the GUI thread, and those two lists are rewritten
        # wholesale, so without this an interleaved save loses an id.
        self._pokedex_lock = threading.Lock()
        self._is_repairing = False
        # When non-None, mark_mobile_battle_resolved defers the mirror-DB sync
        # (which commits on a separate connection, escaping any outer transaction)
        # and collects the revlog ids here to be flushed after the caller's bulk
        # transaction commits. See begin/flush/discard_deferred_mirror_sync.
        self._deferred_mirror_revlog_ids: Optional[list] = None
        self._connection_epoch = 0
        self._connection_epoch_gui = -1
        self._all_pokemon_ids_lock = threading.Lock()
        self._owned_id_counts: Optional[Dict[int, int]] = None
        self._all_pokemon_ids_cache: Optional[frozenset] = None
        self._all_pokemon_ids_gen = 0
        self._all_pokemon_ids_populate_seq = 0
        self._hud_refresh_local = threading.local()
        self._setup_database()
        self._normalize_captured_pokemon_hp_safely()
        self._reconcile_pokedex_history_safely()

    @staticmethod
    def _hp_integer(value):
        if value is None or isinstance(value, bool):
            return None
        try:
            result = int(value)
        except (TypeError, ValueError, OverflowError):
            return None
        if not isinstance(value, str) and value != result:
            return None
        return result

    @classmethod
    def _pokemon_max_hp(cls, data):
        """Return the computed max HP, or ``None`` when the record carries no
        inputs to compute one.

        A ``None`` return means "cannot trust any max": the caller must not
        clamp a real ``current_hp`` against a fabricated fallback (doing so is
        what turned a 75 HP record into a 1 HP record). Callers that need a
        battle-ready max compute it themselves (PokemonObject fills it at
        construction from ``base_stats``).
        """
        level = cls._hp_integer(data.get("level")) or 5
        ev = data.get("ev") if isinstance(data.get("ev"), dict) else {}
        iv = data.get("iv") if isinstance(data.get("iv"), dict) else {}
        base_stats = data.get("base_stats")
        base_hp = cls._hp_integer(
            base_stats.get("hp") if isinstance(base_stats, dict) else None
        )
        if base_hp is not None:
            # legacy_species_id also reads a legacy ``species_id`` alias.
            if is_shedinja(legacy_species_id(data), data.get("name")):
                return 1
            ev_hp = max(0, cls._hp_integer(ev.get("hp")) or 0)
            iv_hp = cls._hp_integer(iv.get("hp"))
            if iv_hp is None:
                iv_hp = 15
            return max(
                1,
                10 + level + int((2 * base_hp + iv_hp + int(ev_hp / 4)) * level / 100),
            )

        stats = data.get("stats")
        stats_hp = cls._hp_integer(stats.get("hp") if isinstance(stats, dict) else None)
        return stats_hp if stats_hp is not None else None

    @classmethod
    def _derived_max_hp(cls, data):
        """Max HP that is safe to clamp a saved ``current_hp`` against.

        Only a positive ``base_stats.hp`` qualifies. ``_pokemon_max_hp`` also
        falls back to ``stats.hp``, which legacy saves used for *base* HP, so
        clamping against that fallback would cut a healthy Pokemon down to its
        base stat. ``None`` means "do not clamp".
        """
        base_stats = data.get("base_stats")
        base_hp = cls._hp_integer(
            base_stats.get("hp") if isinstance(base_stats, dict) else None
        )
        if base_hp is None or base_hp <= 0:
            return None
        return cls._pokemon_max_hp(data)

    @classmethod
    def _canonicalize_pokemon_hp(cls, data, *, allow_legacy_hp=False):
        """Return a captured-Pokemon record with only authoritative current HP.

        A record that carries no HP information is returned unchanged (save for
        dropping a legacy top-level ``hp`` key). This is load-bearing: the
        persistence layer must not invent a ``current_hp`` out of max HP, or
        saving a hand-built record would silently add ``current_hp: <max>``
        (and, when max HP itself is unknown, ``current_hp: 1``) to rows that
        never had HP -- including migration records that must be preserved
        verbatim. When the record does carry an HP value but no inputs for a
        real max, the caller's value is preserved (not clamped against a
        fabricated fallback); clamping is only safe when the max is derivable
        from a positive ``base_stats.hp``. ``stats.hp`` alone is ambiguous:
        legacy saves used it for base HP, modern saves for calculated max HP.
        Callers that need a battle-ready value compute it themselves
        (PokemonObject fills max HP at construction); only
        ``update_pokemon_current_hp`` and
        ``consume_item_and_save_main_pokemon`` may write it.

        ``stats.hp`` is deliberately NOT a source of the *current* value:
        reading it here would inject ``current_hp: <max>`` into every record
        that only carried ``stats`` (e.g. the migration round-trip and
        hand-built test fixtures). The legacy
        source of current HP is the top-level ``hp`` key alone, and only when
        the caller opts into ``allow_legacy_hp``.
        """
        if not isinstance(data, dict):
            raise TypeError("Pokémon data must be a dictionary")
        result = dict(data)
        current_hp = None
        keys = ("current_hp", "hp") if allow_legacy_hp else ("current_hp",)
        for key in keys:
            candidate = result.get(key)
            current_hp = cls._hp_integer(candidate)
            if current_hp is not None:
                break
        result.pop("hp", None)
        if current_hp is None:
            return result
        # Startup preserves rows whose species stats cannot be resolved. A
        # later getter or metadata edit must not clamp those rows against
        # legacy stats.hp (base HP), or against an invalid base HP.
        max_hp = cls._derived_max_hp(result)
        if max_hp is None:
            result["current_hp"] = max(0, current_hp)
        else:
            result["current_hp"] = max(0, min(current_hp, max_hp))
            if result["current_hp"] >= max_hp:
                # Only a wounded Pokémon is resting. A clock left on a healthy
                # one would credit its next wound with time spent at full HP.
                result.pop("hp_regen_at", None)
        return result

    def _normalize_captured_pokemon_hp_safely(self):
        """``_normalize_captured_pokemon_hp`` that can never stop the DB from opening.

        Mirrors ``_reconcile_pokedex_history_safely``: a locked database or a
        SQLite error during this one-off sweep must not fail the constructor
        (which would stop the add-on from loading inside Anki). The sweep is
        idempotent, so it simply runs again on the next launch.
        """
        try:
            self._normalize_captured_pokemon_hp()
        except Exception as e:
            self._log("error", f"Failed to normalize captured Pokémon HP: {e}")

    def _normalize_captured_pokemon_hp(self):
        """Migrate legacy duplicate HP fields and clamp saved current HP."""
        from .legacy_migration import LegacyMigration

        prepare_legacy_hp = LegacyMigration(self, {}).prepare_legacy_pokemon
        conn = self._get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("SELECT individual_id, data FROM captured_pokemon")
            updates = []
            for individual_id, raw_data in cursor.fetchall():
                data = self._deobfuscate(raw_data)
                if not isinstance(data, dict):
                    continue
                try:
                    normalized = prepare_legacy_hp(data)
                except ValueError as exc:
                    self._log(
                        "warning", f"Preserved unresolved HP for {individual_id}: {exc}"
                    )
                    continue
                if normalized != data:
                    updates.append((self._obfuscate(normalized), individual_id))
            if updates:
                cursor.executemany(
                    "UPDATE captured_pokemon SET data = ? WHERE individual_id = ?",
                    updates,
                )
                conn.commit()
                self._log(
                    "info",
                    f"Normalized current HP for {len(updates)} captured Pokémon.",
                )
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()

    def _prepare_connection(self, conn):
        """Apply row factory, a generous busy-timeout, and (only when opted in)
        WAL-family PRAGMAs, then wrap."""
        conn.row_factory = sqlite3.Row  # Access columns by name
        # Busy-timeout on EVERY connection (GUI + per-background-thread), regardless
        # of journal mode. mobile-sync's bulk "Resolve All" runs on a background
        # thread and holds one long write transaction (conn._disable_commit while it
        # batches every companion), so a concurrent GUI-thread write — a live
        # review's save_pokemon / set_config_value — can find the DB write-locked.
        # Without a busy-timeout sqlite3 raises "database is locked" immediately;
        # with one it waits for the bulk transaction to commit instead of erroring.
        # 30s comfortably covers a full bulk resolve (Python's connect() default is
        # only 5s). This is the robust, single-file-safe alternative to enabling WAL
        # here (which would need a checkpoint-before-copy backup fix, NR-05).
        try:
            conn.execute(f"PRAGMA busy_timeout={self._BUSY_TIMEOUT_MS};")
        except Exception as e:
            self._log("warning", f"Failed to set busy_timeout: {e}")
        if self._wal:
            try:
                mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
                if str(mode).lower() != "wal":
                    conn.execute("PRAGMA journal_mode=WAL;")
                conn.execute("PRAGMA synchronous=NORMAL;")
                conn.execute("PRAGMA temp_store=MEMORY;")
            except Exception as e:
                self._log("warning", f"Failed to set WAL PRAGMAs: {e}")
        wrapper = ConnectionWrapper(conn, self)
        with self._conn_lock:
            self._all_connections.append(weakref.ref(wrapper))
        return wrapper

    def _log(self, level: str, message: str):
        """Helper for logging."""
        if self.logger:
            self.logger.log(level, message)
        else:
            print(f"[{level}] {message}")

    # --- Connection Management ---

    @contextlib.contextmanager
    def lease_connection(self):
        """Lease a connection wrapper, ensuring it won't be closed until the lease is released."""
        conn = self._get_connection()
        conn.acquire_lease()
        try:
            yield conn
        finally:
            conn.release_lease()

    def _refuse_missing_repair_save(self):
        """Check recovery artifacts only when opening a new SQLite handle."""
        if self.db_path.exists():
            return
        recovery_files = [
            *self.db_path.parent.glob(self.db_path.name + ".corrupt_backup*"),
            *self.db_path.parent.glob(self.db_path.name + ".repair-*.tmp"),
        ]
        legacy_tmp = self.db_path.with_name(self.db_path.name + ".tmp")
        if legacy_tmp.exists():
            recovery_files.append(legacy_tmp)
        if recovery_files:
            # Older repair versions moved the active file away before installing
            # its replacement. Never create an empty save or discard its journals.
            from ..save_import import ImportUnsafeToOpenError

            raise ImportUnsafeToOpenError(
                f"Database {self.db_path} is missing after an interrupted repair. "
                f"Recovery files: {', '.join(str(path) for path in recovery_files)}. "
                "Close Anki and restore a verified recovery copy to the database "
                "path before reopening this save."
            )

    def _get_connection(self) -> ConnectionWrapper:
        """Gets or creates a database connection for the CURRENT thread.

        Connection creation and registration share the lifecycle lock with
        shutdown, so a raw SQLite handle cannot appear between a close snapshot
        and the file transition that follows it.
        """
        with self._conn_lock:
            epoch = self._connection_epoch
            if not _is_main_thread():
                local = self._local_conn
                if (
                    not hasattr(local, "conn")
                    or local.conn is None
                    or getattr(local.conn, "_closed", False)
                    or getattr(local, "db_path", None) != self.db_path
                    or getattr(local, "epoch", -1) != epoch
                ):
                    if getattr(local, "conn", None) is not None:
                        try:
                            local.conn.close()
                        except Exception:
                            pass
                    self._refuse_missing_repair_save()
                    conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
                    local.conn = self._prepare_connection(conn)
                    local.db_path = self.db_path
                    local.epoch = epoch
                elif not isinstance(local.conn, ConnectionWrapper):
                    local.conn = ConnectionWrapper(local.conn, self)
                    local.db_path = self.db_path
                    local.epoch = epoch
                return local.conn

            if (
                self._connection is None
                or getattr(self._connection, "_closed", False)
                or self._connection_epoch_gui != epoch
            ):
                if self._connection:
                    try:
                        self._connection.close()
                    except Exception:
                        pass
                self._refuse_missing_repair_save()
                conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
                self._connection = self._prepare_connection(conn)
                self._connection_epoch_gui = epoch
            elif not isinstance(self._connection, ConnectionWrapper):
                self._connection = ConnectionWrapper(self._connection, self)
            return self._connection

    def _close_locked(self, wait_seconds: float) -> bool:
        """Drain and invalidate the current generation with ``_conn_lock`` held."""
        deadline = time.monotonic() + max(0.0, wait_seconds)
        wrappers = []
        seen = set()

        def add_wrapper(conn):
            if conn is not None and id(conn) not in seen:
                seen.add(id(conn))
                wrappers.append(conn)

        add_wrapper(self._connection)
        for conn_ref in self._all_connections:
            add_wrapper(conn_ref())
        if hasattr(self, "_local_conn"):
            add_wrapper(getattr(self._local_conn, "conn", None))

        closed_all = True
        for conn in wrappers:
            remaining = max(0.0, deadline - time.monotonic())
            try:
                closed_all = conn.close(remaining) and closed_all
            except Exception:
                closed_all = False

        if not closed_all:
            for conn in wrappers:
                try:
                    conn.cancel_close()
                except Exception:
                    pass
            return False

        self._connection_epoch += 1
        self._reset_all_pokemon_ids_cache()
        self._connection = None
        self._all_connections.clear()
        if hasattr(self, "_local_conn"):
            self._local_conn.conn = None
        return True

    def identity_token(self) -> tuple:
        """Identify the database generation currently behind this manager.

        ``switch_database`` and a live file replacement both drain the current
        connection generation, so either one changes this token. Work that
        captures it, leaves the GUI thread and comes back can compare it to
        tell whether it is still talking to the same save.
        """
        with self._conn_lock:
            return (str(self.db_path), self._connection_epoch)

    def run_with_identity(self, expected, operation):
        """Publish one short filesystem operation against a confirmed generation.

        Share the switch/close barrier; callers must release it between retries
        and must never hold it while copying a save or waiting for user input.
        """
        with self._conn_lock:
            if self.identity_token() != expected:
                raise RuntimeError("The confirmed save changed. Please confirm again.")
            return operation()

    def close(self, wait_seconds: float = 0.0) -> bool:
        """Close the current generation within one shared deadline."""
        with self._conn_lock:
            return self._close_locked(wait_seconds)

    @contextlib.contextmanager
    def quiesce(self, wait_seconds: float = 0.0):
        """Hold the lifecycle barrier after draining all registered connections."""
        with self._conn_lock:
            yield self._close_locked(wait_seconds)

    def repair_database(self):
        """Repair a corrupted/malformed database out-of-place."""
        # The snapshot and publication must belong to one database generation.
        # Draining only before replacement lets a writer commit after the dump,
        # then silently replaces its progress with the older snapshot.
        with self._conn_lock:
            if self._is_repairing:
                return
            self._is_repairing = True
            try:
                with self.quiesce(2.0) as closed:
                    if not closed:
                        raise RuntimeError(
                            "Database repair aborted because active operations did not finish"
                        )
                    self._repair_database_locked()
            finally:
                self._is_repairing = False

    def _repair_database_locked(self):
        """Rebuild with all managed handles closed and the lifecycle lock held."""
        from ..save_import import (
            _digest,
            _fsync_directory,
            _fsync_file,
            _retry_on_file_lock,
        )

        self._log(
            "warning",
            "SQLite database corruption detected! Initiating out-of-place self-healing repair...",
        )

        dest_conn = None
        owned_rebuild = None
        owned_backup = None
        rebuild_complete = False
        try:
            db_file = self.db_path
            if not db_file.is_file():
                raise RuntimeError("Database repair requires an existing save")
            original = db_file.stat()

            def preserve_permissions(path):
                # Open before chmod so read-only saves can still be synced.
                with path.open("r+b") as handle:
                    mode = stat.S_IMODE(original.st_mode)
                    if os.fstat(handle.fileno()).st_gid != original.st_gid:
                        # A setgid parent can assign a different group to the new inode.
                        mode &= ~stat.S_IRWXG
                    path.chmod(mode)
                    os.fsync(handle.fileno())

            # Failed or interrupted attempts retain their recovery material.
            # A retry must not unlink the previous attempt's only readable copy.
            token = uuid.uuid4().hex
            tmp_db = db_file.with_name(db_file.name + f".repair-{token}.tmp")
            backup_db = db_file.with_name(db_file.name + ".corrupt_backup")
            if os.path.lexists(backup_db):
                backup_db = db_file.with_name(db_file.name + f".corrupt_backup-{token}")
            backup_tmp = db_file.with_name(db_file.name + f".repair-backup-{token}.tmp")

            # A reader holding a WAL snapshot can prevent truncation. GUI
            # database calls share the repair lock, so report contention immediately.
            src_conn = sqlite3.connect(str(db_file), timeout=0)
            try:
                if src_conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal":
                    busy, _, _ = src_conn.execute(
                        "PRAGMA wal_checkpoint(TRUNCATE)"
                    ).fetchone()
                    if busy:
                        raise RuntimeError(
                            "Database repair could not checkpoint the active WAL"
                        )
                lines = list(src_conn.iterdump())
            finally:
                src_conn.close()

            # Closing the last SQLite handle removes its journals. If another
            # handle still owns them, refuse to replace the file underneath it;
            # deleting a live WAL can lose committed progress.
            if any(
                Path(str(db_file) + suffix).exists()
                for suffix in ("-wal", "-shm", "-journal")
            ):
                raise RuntimeError(
                    "Database repair aborted because SQLite journals remain"
                )

            # Modify schema to define generated columns as physical columns initially,
            # which allows SQL dump inserts (which contain all values) to succeed.
            # We also disable the unique constraint.
            modified_sql = []
            for line in lines:
                if line.startswith("CREATE INDEX") or line.startswith(
                    "CREATE UNIQUE INDEX"
                ):
                    if "captured_pokemon" in line:
                        continue
                if "CREATE TABLE captured_pokemon" in line:
                    line = """CREATE TABLE captured_pokemon (
                        individual_id TEXT,
                        is_main INTEGER DEFAULT 0,
                        data TEXT NOT NULL
                    );"""
                elif line.startswith("INSERT INTO "):
                    line = line.replace("INSERT INTO ", "INSERT OR REPLACE INTO ", 1)
                modified_sql.append(line)
            full_sql = "\n".join(modified_sql)

            # Recovery files may survive failures. Keep them private from the
            # first write, independently of the process's default umask.
            tmp_db.touch(mode=0o600, exist_ok=False)
            owned_rebuild = tmp_db
            dest_conn = sqlite3.connect(str(tmp_db))
            dest_conn.executescript(full_sql)

            cursor = dest_conn.cursor()

            # Propagate is_main flag to all duplicates of the main Pokémon so the highest-progress survivor inherits it
            cursor.execute("""
                UPDATE captured_pokemon 
                SET is_main = 1 
                WHERE individual_id IN (
                    SELECT individual_id FROM captured_pokemon WHERE is_main = 1
                )
            """)

            # Prune duplicate captured_pokemon rows by highest Level and XP
            cursor.execute("""
                DELETE FROM captured_pokemon 
                WHERE rowid NOT IN (
                    SELECT rowid FROM (
                        SELECT rowid, ROW_NUMBER() OVER (
                            PARTITION BY individual_id 
                            ORDER BY 
                                CAST(json_extract(data, '$.level') AS INTEGER) DESC, 
                                CAST(json_extract(data, '$.xp') AS INTEGER) DESC
                        ) as rn 
                        FROM captured_pokemon
                    ) WHERE rn = 1
                )
            """)

            # Clean duplicate keys in pending_mobile_battles if table exists
            try:
                cursor.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name='pending_mobile_battles'"
                )
                if cursor.fetchone():
                    cursor.execute("""
                        DELETE FROM pending_mobile_battles 
                        WHERE rowid NOT IN (
                            SELECT MIN(rowid) 
                            FROM pending_mobile_battles 
                            GROUP BY id
                        )
                    """)
            except Exception:
                pass

            # Restore unique PRIMARY KEY table definition
            cursor.execute(
                "ALTER TABLE captured_pokemon RENAME TO captured_pokemon_old"
            )
            cursor.execute("""
                CREATE TABLE captured_pokemon (
                    individual_id TEXT PRIMARY KEY,
                    is_main INTEGER DEFAULT 0,
                    data TEXT NOT NULL,
                    name TEXT GENERATED ALWAYS AS (json_extract(data, '$.name')) VIRTUAL,
                    pokedex_id INTEGER GENERATED ALWAYS AS (json_extract(data, '$.id')) VIRTUAL,
                    shiny BOOLEAN GENERATED ALWAYS AS (json_extract(data, '$.shiny')) VIRTUAL,
                    level INTEGER GENERATED ALWAYS AS (json_extract(data, '$.level')) VIRTUAL
                )
            """)
            cursor.execute("""
                INSERT INTO captured_pokemon (individual_id, is_main, data)
                SELECT individual_id, is_main, data FROM captured_pokemon_old
            """)
            cursor.execute("DROP TABLE captured_pokemon_old")

            # Recreate secondary indexes
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_pokemon_name ON captured_pokemon(name)"
            )
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_pokemon_pokedex_id ON captured_pokemon(pokedex_id)"
            )
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_pokemon_shiny ON captured_pokemon(shiny)"
            )
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_pokemon_level ON captured_pokemon(level)"
            )

            # Normalize base stats in the temp db during repair
            try:
                from ..functions.pokedex_functions import (
                    is_valid_base_stats,
                    search_pokedex,
                )

                cursor.execute("SELECT individual_id, data FROM captured_pokemon")
                rows = cursor.fetchall()
                updates = []
                for row in rows:
                    ind_id, obfuscated_data = row
                    pokemon_data = self._deobfuscate(obfuscated_data)
                    if not isinstance(pokemon_data, dict):
                        continue

                    base_stats = pokemon_data.get("base_stats")
                    base_stats_changed = False
                    if not is_valid_base_stats(base_stats):
                        base_stats = (
                            search_pokedex(pokemon_data.get("name", ""), "baseStats")
                            or {}
                        )
                        if is_valid_base_stats(base_stats):
                            pokemon_data["base_stats"] = base_stats
                            base_stats_changed = True
                    normalized = self._canonicalize_pokemon_hp(
                        pokemon_data, allow_legacy_hp=True
                    )
                    if base_stats_changed or normalized != pokemon_data:
                        updates.append((self._obfuscate(normalized), ind_id))

                if updates:
                    cursor.executemany(
                        "UPDATE captured_pokemon SET data = ? WHERE individual_id = ?",
                        updates,
                    )
            except Exception as e:
                self._log("error", f"Failed to normalize base_stats in repair: {e}")

            # Rebuild index and verify
            cursor.execute("REINDEX")
            cursor.execute("PRAGMA integrity_check")
            check_result = cursor.fetchone()[0]

            if check_result != "ok":
                raise RuntimeError(
                    f"Integrity check on repaired DB failed: {check_result}"
                )
            dest_conn.commit()
            dest_conn.close()
            dest_conn = None
            rebuild_complete = True
            _fsync_file(tmp_db)

            # Preserve the original without ever removing its active pathname.
            # The source may be corrupt, so verify the backup byte-for-byte,
            # rather than demanding SQLite integrity from the recovery copy.
            backup_tmp.touch(mode=0o600, exist_ok=False)
            owned_backup = backup_tmp
            shutil.copyfile(db_file, backup_tmp)
            _fsync_file(backup_tmp)
            if _digest(db_file) != _digest(backup_tmp):
                raise RuntimeError("Database repair backup verification failed")
            preserve_permissions(backup_tmp)
            # A verified, synced backup already has the required contents and
            # permissions. Leave its directory entry alone: it may be locked.
            previous = _matching_repair_copy(
                backup_tmp, db_file.name + ".corrupt_backup*", durable=True
            )
            if previous is None:
                _retry_on_file_lock(lambda: backup_tmp.replace(backup_db))
                owned_backup = None
            _fsync_directory(db_file.parent)

            # One same-directory atomic replace leaves either the original or
            # repaired save at the active name even if the process stops here.
            # On failure both the original and completed repair remain intact.
            preserve_permissions(tmp_db)
            _retry_on_file_lock(lambda: tmp_db.replace(db_file))
            owned_rebuild = None
            _fsync_directory(db_file.parent)
            self._log(
                "info",
                "SQLite self-healing completed successfully! Database index repaired.",
            )
        except Exception as e:
            self._log("error", f"Self-healing database repair failed: {e}")
            raise
        finally:
            if dest_conn is not None:
                dest_conn.close()
            try:
                if owned_backup is not None:
                    owned_backup.unlink(missing_ok=True)
                if owned_rebuild is not None and (
                    not rebuild_complete
                    or _matching_repair_copy(
                        owned_rebuild, db_file.name + ".repair-*.tmp"
                    )
                ):
                    # Only discard this attempt's incomplete or duplicate result.
                    owned_rebuild.unlink(missing_ok=True)
            except OSError as error:
                self._log("warning", f"Could not clean up repair files: {error}")

    def switch_database(self, db_filename: str, wait_seconds: float = 2.0) -> bool:
        """Close the active profile and reopen against ``db_filename``.

        Refuse to mutate ``db_path`` while any operation still holds a lease; a
        partial switch can route one transaction's writes across two accounts.
        """
        old_path = self.db_path
        with self.quiesce(wait_seconds) as closed:
            if not closed:
                raise RuntimeError(
                    "Database switch aborted because active operations did not finish"
                )

            # Developer mode opens the other save here, long after startup tried
            # its pending import. A missing save with journals that install has not
            # set aside is refused, as get_db refuses it, before db_path changes.
            from ..save_import import refuse_to_open_over_journals

            refuse_to_open_over_journals(user_path / db_filename)
            self.db_path = user_path / db_filename
            self._connection = None
            try:
                self._setup_database()
                # Legacy rows in the newly selected save may still carry the old
                # duplicate HP fields. The constructor-only sweep does not run on
                # this path, so canonicalise now — otherwise the healing /
                # EV-item / item-evolution CAS checks (which compare a
                # canonicalised snapshot against the raw stored row) reject
                # unchanged legacy records. Safe wrapper: a locked DB here must
                # not abort the switch after setup already succeeded.
                self._normalize_captured_pokemon_hp_safely()
            except Exception:
                self.db_path = old_path
                self._connection = None
                try:
                    self._setup_database()
                    # Restoration must also canonicalise, for the same reason as
                    # the forward path above.
                    self._normalize_captured_pokemon_hp_safely()
                except Exception as restore_error:
                    self._log(
                        "error",
                        f"Failed to restore previous database after switch error: {restore_error}",
                    )
                raise

            self._log("info", f"Switched database to {db_filename}")

        self._clear_reviewer_ownership_cache()
        # Deliberately outside ``quiesce``: that holds ``_conn_lock`` for the whole
        # block, and the sweep takes ``_pokedex_lock`` and *then* a connection
        # (i.e. ``_conn_lock``). Running it in there would invert the order every
        # mark_as_caught uses and could deadlock against a concurrent save.
        self._reconcile_pokedex_history_safely()
        return True

    # --- Obfuscation / De-obfuscation ---

    def _obfuscate(self, data: Any) -> str:
        """Serializes a Python object to a JSON string. (Formerly obfuscated)"""
        return json.dumps(data, ensure_ascii=False)

    def _deobfuscate(self, data_str: str) -> Optional[Any]:
        """Deserializes a JSON string to a Python object. (Formerly deobfuscated)"""
        if not data_str:
            return None
        try:
            return json.loads(data_str)
        except Exception as e:
            self._log("error", f"Failed to load json data: {e}")
            return None

    # --- Database Setup ---

    def _setup_database(self):
        """Creates all necessary tables if they don't exist."""
        conn = self._get_connection()
        cursor = conn.cursor()

        # Table for captured pokemon (replaces mypokemon.json AND mainpokemon.json)
        # is_main flag: 0 = not main, 1 = main pokemon
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS captured_pokemon (
                individual_id TEXT PRIMARY KEY,
                is_main INTEGER DEFAULT 0,
                data TEXT NOT NULL,
                name TEXT GENERATED ALWAYS AS (json_extract(data, '$.name')) VIRTUAL,
                pokedex_id INTEGER GENERATED ALWAYS AS (json_extract(data, '$.id')) VIRTUAL,
                shiny BOOLEAN GENERATED ALWAYS AS (json_extract(data, '$.shiny')) VIRTUAL,
                level INTEGER GENERATED ALWAYS AS (json_extract(data, '$.level')) VIRTUAL
            )
        """)
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_pokemon_name ON captured_pokemon(name)"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_pokemon_pokedex_id ON captured_pokemon(pokedex_id)"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_pokemon_shiny ON captured_pokemon(shiny)"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_pokemon_level ON captured_pokemon(level)"
        )

        # Check if is_main column exists (for migration from old schema)
        cursor.execute("PRAGMA table_info(captured_pokemon)")
        columns = [row[1] for row in cursor.fetchall()]
        if "is_main" not in columns:
            self._log("info", "Migrating schema: adding is_main column...")
            cursor.execute(
                "ALTER TABLE captured_pokemon ADD COLUMN is_main INTEGER DEFAULT 0"
            )
            # Migrate data from old main_pokemon table if it exists
            cursor.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='main_pokemon'"
            )
            if cursor.fetchone():
                cursor.execute(
                    "SELECT individual_id, data FROM main_pokemon WHERE id = 1"
                )
                row = cursor.fetchone()
                if row:
                    main_id = row[0]
                    main_data = row[1]
                    # Update the existing pokemon to be main, or insert if not exists
                    cursor.execute(
                        "INSERT OR REPLACE INTO captured_pokemon (individual_id, is_main, data) VALUES (?, 1, ?)",
                        (main_id, main_data),
                    )
                cursor.execute("DROP TABLE main_pokemon")
                self._log("info", "Migrated main_pokemon table to is_main flag")

        # Table for items (replaces items.json) - using PokeAPI integer ID as PK
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS items (
                id INTEGER PRIMARY KEY,
                item_name TEXT UNIQUE,
                quantity INTEGER DEFAULT 0,
                data TEXT,
                category_id INTEGER,
                cost INTEGER,
                fling_power INTEGER,
                fling_effect_id INTEGER
            )
        """)

        # Table for badges (replaces badges.json)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS badges (
                badge_id TEXT PRIMARY KEY,
                achieved BOOLEAN DEFAULT 0
            )
        """)

        # Metadata table for tracking migration status, etc.
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS metadata (
                key TEXT PRIMARY KEY,
                value TEXT
            )
        """)

        # Table for team composition (replaces team.json)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS team (
                slot_position INTEGER PRIMARY KEY,
                individual_id TEXT NOT NULL
            )
        """)

        # Table for released pokemon history (replaces pokemon_history.json)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS pokemon_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                individual_id TEXT UNIQUE,
                data TEXT NOT NULL
            )
        """)

        # Table for user data/credentials (replaces data.json)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS user_data (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
        """)

        # Table for config settings (replaces config.obf)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS config (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
        """)

        # --- Mobile-review scaffolding tables (Stage A) ---------------------
        # Schema/migrations only; the mobile-review SYNC ENGINE and UI that read
        # and write these are deferred Stage-B leaves. Idempotent, so shipping the
        # empty tables in the base is harmless and lets those leaves land additively.
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS pending_mobile_battles (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                revlog_id     INTEGER UNIQUE NOT NULL,
                card_id       INTEGER NOT NULL,
                ease          INTEGER NOT NULL,
                review_time   INTEGER NOT NULL,
                review_type   INTEGER NOT NULL,
                queued_at     INTEGER NOT NULL,
                resolved      INTEGER NOT NULL DEFAULT 0,
                resolved_at   INTEGER
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS pending_mobile_moves (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                individual_id TEXT NOT NULL,
                pokemon_id TEXT NOT NULL,
                move TEXT NOT NULL,
                UNIQUE (individual_id, pokemon_id, move)
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS mobile_battle_history (
                id                INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp         INTEGER NOT NULL,
                enemy_id          INTEGER NOT NULL,
                enemy_name        TEXT NOT NULL,
                enemy_level       INTEGER NOT NULL,
                enemy_shiny       INTEGER NOT NULL,
                companion_name    TEXT,
                companion_level   INTEGER,
                companion_shiny   INTEGER NOT NULL DEFAULT 0,
                outcome           TEXT NOT NULL,
                xp_gained         INTEGER DEFAULT 0,
                trainer_xp_gained INTEGER DEFAULT 0,
                cash_gained       INTEGER DEFAULT 0
            )
        """)
        history_columns = cursor.execute("PRAGMA table_info(mobile_battle_history)")
        if "companion_shiny" not in {row[1] for row in history_columns}:
            cursor.execute(
                "ALTER TABLE mobile_battle_history "
                "ADD COLUMN companion_shiny INTEGER NOT NULL DEFAULT 0"
            )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_history_timestamp ON mobile_battle_history(timestamp)"
        )

        # Durable record of revlog ids Ankimon already turned into battle progress
        # on desktop. Consulted by the mobile-review detection pass to exclude them
        # from the mobile queue even after a mid-session restart (which loses the
        # in-memory session set). Unlike advancing the watermark to these ids, this
        # keeps an OLDER not-yet-synced mobile review (lower revlog id) detectable:
        # rows here are pruned once the watermark advances past them.
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS desktop_processed_reviews (
                revlog_id INTEGER PRIMARY KEY,
                card_id   INTEGER
            )
        """)

        # Which animations of the Update Manager have played. "section" lists the
        # sections that one may play in, with spaces between them. A row with
        # times_used 0 has not been used yet. Stays on this computer: save sync
        # copies only the tables it names.
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS update_animations (
                name       TEXT PRIMARY KEY,
                section    TEXT NOT NULL,
                times_used INTEGER NOT NULL DEFAULT 0,
                last_used  INTEGER
            )
        """)

        conn.commit()
        self._log("info", "AnkimonDB: Database schema initialized.")
        try:
            cursor.execute(
                "SELECT value FROM metadata WHERE key = 'base_stats_normalized'"
            )
            marker = cursor.fetchone()
            if marker is None or marker[0] != "true":
                self._normalize_pokemon_base_stats()
                cursor.execute(
                    "INSERT OR REPLACE INTO metadata (key, value) "
                    "VALUES ('base_stats_normalized', 'true')"
                )
                conn.commit()
        except Exception as e:
            self._log(
                "error", f"Failed to run base_stats normalization on startup: {e}"
            )

        # One-time rewrite of legacy `tier` values. A Pokemon's tier is stored in
        # its own row, so records caught before a tier existed (or before a
        # species moved tiers) stay stale and disappear from that tier's filter.
        try:
            cursor.execute("SELECT value FROM metadata WHERE key = 'tier_wiring'")
            marker = cursor.fetchone()
            if marker is None or marker[0] != "true":
                self._normalize_pokemon_tiers()
                cursor.execute(
                    "INSERT OR REPLACE INTO metadata (key, value) "
                    "VALUES ('tier_wiring', 'true')"
                )
                conn.commit()
        except Exception as e:
            self._log("error", f"Failed to run tier wiring on startup: {e}")

        # Re-run whenever pokedex.json corrects a form's ability (bump the value).
        try:
            cursor.execute(
                "SELECT value FROM metadata WHERE key = 'species_ability_refresh'"
            )
            marker = cursor.fetchone()
            if marker is None or marker[0] != SPECIES_ABILITY_REFRESH:
                self._refresh_species_abilities()
                cursor.execute(
                    "INSERT OR REPLACE INTO metadata (key, value) "
                    "VALUES ('species_ability_refresh', ?)",
                    (SPECIES_ABILITY_REFRESH,),
                )
                conn.commit()
        except Exception as e:
            self._log("error", f"Failed to refresh species abilities on startup: {e}")

        try:
            self._restore_gift_marks()
        except Exception as e:
            self._log("error", f"Failed to restore the marks of gifts on startup: {e}")

        try:
            self._restore_level_locks()
            self._bench_locked_main()
        except Exception as e:
            self._log("error", f"Failed to check the locked gifts on startup: {e}")

    def _restore_gift_marks(self):
        """Mark the Pokemon of a gift again if an older Ankimon saved it without that.

        Versions from before gifts drop the mark of the active Pokemon. The save can have
        been in one after a downgrade, or on another computer that shares it.
        """
        conn = self._get_connection()
        claims = conn.execute(
            "SELECT data FROM pokemon_history WHERE individual_id GLOB 'gift-claim:*'"
        ).fetchall()
        for claim in (self._deobfuscate(row["data"]) for row in claims):
            row = conn.execute(
                "SELECT data FROM captured_pokemon WHERE individual_id = ?",
                (claim["gift_pokemon"],),
            ).fetchone()
            pokemon = self._deobfuscate(row["data"]) if row else None
            if not isinstance(pokemon, dict) or pokemon.get("gift_id"):
                continue
            pokemon["gift_id"] = claim["individual_id"].removeprefix("gift-claim:")
            pokemon["gift_from"] = claim.get("gift_from", "")
            conn.execute(
                "UPDATE captured_pokemon SET data = ? WHERE individual_id = ?",
                (self._obfuscate(pokemon), claim["gift_pokemon"]),
            )
            conn.commit()

    def _restore_level_locks(self):
        """Lock a Pokemon again if an older Ankimon saved it without its unlock_level.

        2.9.0 and older drop it from the active Pokemon, but keep the gift_id. A Pokemon from a
        trade has no gift-claim row, so save_pokemon() writes a row for each lock.
        """
        conn = self._get_connection()
        locks = conn.execute(
            "SELECT data FROM pokemon_history WHERE individual_id GLOB 'level-lock:*'"
        ).fetchall()
        for lock in (self._deobfuscate(row["data"]) for row in locks):
            if not isinstance(lock, dict) or not unlock_level(lock):
                continue
            individual_id = lock["individual_id"].removeprefix("level-lock:")
            row = conn.execute(
                "SELECT data FROM captured_pokemon WHERE individual_id = ?",
                (individual_id,),
            ).fetchone()
            pokemon = self._deobfuscate(row["data"]) if row else None
            if not isinstance(pokemon, dict) or unlock_level(pokemon):
                continue
            pokemon[UNLOCK_LEVEL] = unlock_level(lock)
            conn.execute(
                "UPDATE captured_pokemon SET data = ? WHERE individual_id = ?",
                (self._obfuscate(pokemon), individual_id),
            )
            conn.commit()

    def _bench_locked_main(self):
        """Choose another main Pokemon if the player may not use this one yet.

        Only a save that comes from somewhere else has that: a backup, another computer
        or an older Ankimon. Never do it later, in the middle of a battle.
        """
        conn = self._get_connection()
        main = conn.execute(
            "SELECT data FROM captured_pokemon WHERE is_main = 1"
        ).fetchone()
        pokemon = self._deobfuscate(main["data"]) if main else None
        if not isinstance(pokemon, dict) or not why_locked(pokemon, self):
            return
        try:
            conn.execute("UPDATE captured_pokemon SET is_main = 0 WHERE is_main = 1")
            self._choose_main(conn)
            conn.commit()
        except Exception:
            conn.rollback()
            raise

    def _choose_main(self, conn):
        """Make the Pokemon with the highest level the main one, and leave out locked ones.

        Without any other there is no main Pokemon, and the player chooses a starter. The
        caller commits.
        """
        rows = conn.execute(
            "SELECT individual_id, data FROM captured_pokemon "
            "ORDER BY level DESC, rowid ASC"
        )
        for row in rows:
            pokemon = self._deobfuscate(row["data"])
            if isinstance(pokemon, dict) and why_locked(pokemon, self):
                continue
            conn.execute(
                "UPDATE captured_pokemon SET is_main = 1 WHERE individual_id = ?",
                (row["individual_id"],),
            )
            return

    def _may_be_main(self, individual_id, pokemon_data=None) -> bool:
        """Whether this Pokemon can be the main one. The one that already is, stays it.

        ``pokemon_data`` is for one that isn't saved yet.
        """
        row = self.execute(
            "SELECT is_main, data FROM captured_pokemon WHERE individual_id = ?",
            (individual_id,),
        ).fetchone()
        if row and row["is_main"]:
            return True
        pokemon = self._deobfuscate(row["data"]) if row else pokemon_data
        return not (isinstance(pokemon, dict) and why_locked(pokemon, self))

    def _note_level_lock(self, cursor, pokemon_data):
        """Keep the lock in a row that no older Ankimon changes. The caller commits."""
        level = unlock_level(pokemon_data)
        if level:
            note = {
                "individual_id": f"level-lock:{pokemon_data['individual_id']}",
                UNLOCK_LEVEL: level,
            }
            cursor.execute(
                "INSERT OR IGNORE INTO pokemon_history (individual_id, data) "
                "VALUES (?, ?)",
                (note["individual_id"], self._obfuscate(note)),
            )

    def _refresh_species_abilities(self):
        """Give each stored Pokemon the ability its form must have (#1145).

        A Pokemon keeps the ability it was caught with, so correcting a form's
        ability in pokedex.json (#1134 fixed 36 Megas) never reached the ones
        already caught: a Mega Dragonite stayed on Inner Focus. Only a form with
        exactly one possible ability is touched, so no legitimate choice between
        abilities is ever overwritten.
        """
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT individual_id, data FROM captured_pokemon")
        rows = cursor.fetchall()

        updates = []
        for ind_id, obfuscated_data in rows:
            pokemon_data = self._deobfuscate(obfuscated_data)
            if not isinstance(pokemon_data, dict):
                continue
            ability = required_species_ability(pokemon_data)
            if ability is None:
                continue
            pokemon_data["ability"] = ability
            updates.append((self._obfuscate(pokemon_data), ind_id))

        if updates:
            self._log(
                "info",
                f"Correcting the ability of {len(updates)} stored pokemon records...",
            )
            cursor.executemany(
                "UPDATE captured_pokemon SET data = ? WHERE individual_id = ?", updates
            )
            conn.commit()
            self._clear_reviewer_ownership_cache()

    def _normalize_pokemon_tiers(self):
        """Rewire every stored record's `tier` to the canonical tier tables.

        Only rows missing a tier their species belongs to are rewritten, so
        historical classifications keep whatever extra memberships they carry.
        """
        # Imported lazily: utils pulls Qt-adjacent modules that this module's
        # own import path (and its headless tests) must not depend on.
        from ..utils import repair_pokemon_tier

        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT individual_id, data FROM captured_pokemon")
        rows = cursor.fetchall()

        updates = []
        for ind_id, obfuscated_data in rows:
            pokemon_data = self._deobfuscate(obfuscated_data)
            if not isinstance(pokemon_data, dict):
                continue
            tier = repair_pokemon_tier(pokemon_data)
            if tier is None:
                continue
            pokemon_data["tier"] = tier
            updates.append((self._obfuscate(pokemon_data), ind_id))

        if updates:
            self._log(
                "info",
                f"Rewiring tiers for {len(updates)} legacy pokemon records...",
            )
            cursor.executemany(
                "UPDATE captured_pokemon SET data = ? WHERE individual_id = ?", updates
            )
            conn.commit()
            self._clear_reviewer_ownership_cache()

    def _normalize_pokemon_base_stats(self):
        """Sweeps all captured pokemon to ensure base_stats is populated (for older databases)."""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT individual_id, data FROM captured_pokemon")
        rows = cursor.fetchall()

        from ..functions.pokedex_functions import is_valid_base_stats, search_pokedex

        updates = []
        for row in rows:
            ind_id, obfuscated_data = row
            pokemon_data = self._deobfuscate(obfuscated_data)
            if not pokemon_data:
                continue

            base_stats = pokemon_data.get("base_stats")

            # If base_stats is completely missing or empty/lacking stat keys or invalid values
            if not is_valid_base_stats(base_stats):
                base_stats = (
                    search_pokedex(pokemon_data.get("name", ""), "baseStats") or {}
                )
                if is_valid_base_stats(base_stats):
                    pokemon_data["base_stats"] = base_stats
                    pokemon_data = self._canonicalize_pokemon_hp(
                        pokemon_data, allow_legacy_hp=True
                    )
                    new_obfuscated = self._obfuscate(pokemon_data)
                    updates.append((new_obfuscated, ind_id))

        if updates:
            self._log(
                "info",
                f"Normalizing base_stats for {len(updates)} legacy pokemon records...",
            )
            cursor.executemany(
                "UPDATE captured_pokemon SET data = ? WHERE individual_id = ?", updates
            )
            conn.commit()
            self._clear_reviewer_ownership_cache()

    # --- Captured Pokemon Operations ---

    def _carry_rest_clock(self, cursor, pokemon_data):
        """Keep the saved rest clock when a wounded record arrives without one.

        Records built from ``PokemonObject.to_dict()`` never carry
        ``hp_regen_at``, and both save paths replace the whole row, so without
        this every such save would throw away the rest a Pokemon is owed. A
        record at full HP or fainted has no clock, and one that brings its own
        clock keeps it.
        """
        if "hp_regen_at" in pokemon_data:
            return pokemon_data
        hp = self._hp_integer(pokemon_data.get("current_hp"))
        max_hp = self._derived_max_hp(pokemon_data)
        if hp is None or hp <= 0 or (max_hp is not None and hp >= max_hp):
            return pokemon_data
        cursor.execute(
            "SELECT data FROM captured_pokemon WHERE individual_id = ?",
            (pokemon_data.get("individual_id"),),
        )
        row = cursor.fetchone()
        existing = self._deobfuscate(row["data"]) if row else None
        clock = existing.get("hp_regen_at") if isinstance(existing, dict) else None
        if (
            isinstance(clock, (int, float))
            and not isinstance(clock, bool)
            and math.isfinite(clock)
        ):
            pokemon_data = dict(pokemon_data, hp_regen_at=clock)
        return pokemon_data

    def _carry_evo_condition(self, cursor, pokemon_data):
        """Never let a whole-record save lower a move-use evolution count.

        Desktop turns and mobile replays add to the saved count in place, while
        most saves write back a copy of the record taken earlier. When the saved
        row is the same species and has counted further, keep its count; an
        evolution changes the species and so still clears it. Write intent is
        taken before the read, so no writer can commit in between and the read
        never has to upgrade to a write lock. Only species that have a move-use
        evolution pay for this.
        """
        try:
            from ..functions.condition_evolutions import move_use_evolution

            evolution = move_use_evolution(pokemon_data.get("id"))
        except Exception:
            return pokemon_data
        if not isinstance(evolution, tuple):
            return pokemon_data
        cursor.execute("UPDATE captured_pokemon SET data = data WHERE 0")
        cursor.execute(
            "SELECT data FROM captured_pokemon WHERE individual_id = ?",
            (pokemon_data.get("individual_id"),),
        )
        row = cursor.fetchone()
        stored = self._deobfuscate(row["data"]) if row else None
        if not isinstance(stored, dict) or stored.get("evo_condition") is None:
            return pokemon_data
        count = self._evo_condition_count
        if count(stored.get("id")) != count(pokemon_data.get("id")):
            return pokemon_data
        saved = count(stored["evo_condition"])
        if saved > count(pokemon_data.get("evo_condition")):
            pokemon_data = dict(pokemon_data, evo_condition=saved)
        return pokemon_data

    def _carry_locks_and_gift(self, cursor, pokemon_data):
        """Keep the saved move locks, undo data and gift when a record lacks them.

        ``gift_id`` marks a Pokemon from a gift code, ``gift_from`` names who gave it, and
        ``unlock_level`` is in gift_lock.py. Runs first of the carries: write intent is
        taken before the read, so no lock set by another writer can slip in between.
        """
        from ..functions.move_locks import carry

        cursor.execute("UPDATE captured_pokemon SET data = data WHERE 0")
        cursor.execute(
            "SELECT data FROM captured_pokemon WHERE individual_id = ?",
            (pokemon_data.get("individual_id"),),
        )
        row = cursor.fetchone()
        stored = self._deobfuscate(row["data"]) if row else None
        if not isinstance(stored, dict):
            return pokemon_data
        marks = ("gift_id", "gift_from", UNLOCK_LEVEL)
        gift = {key: stored[key] for key in marks if stored.get(key)}
        return carry(stored, {**pokemon_data, **gift})

    def save_pokemon(
        self,
        pokemon_data: Dict[str, Any],
        *,
        accept_monthly_challenge=False,
        user_data: Optional[Dict[str, Any]] = None,
        spend_item: Optional[str] = None,
    ):
        """Save a Pokemon, optionally accepting its monthly challenge atomically.

        ``user_data`` is stored, and one ``spend_item`` paid, in the same commit.
        Raises, and saves nothing, if there is no such item left to pay with.
        Preserve an existing Pokemon's is_main flag. Cache invalidation and
        Pokedex updates happen only after the collection/state commit succeeds.
        """
        pokemon_data = self._canonicalize_pokemon_hp(pokemon_data)
        individual_id = pokemon_data.get("individual_id")
        if not individual_id:
            self._log("error", "Cannot save pokemon without individual_id")
            return False

        conn = self._get_connection()
        cursor = conn.cursor()
        savepoint = "ankimon_save_pokemon"
        had_transaction = (
            conn._in_transaction()
            if hasattr(conn, "_in_transaction")
            else conn.in_transaction
        )
        owns_tx = not self._is_in_uncommitted_tx(conn)
        began_tx = False
        savepoint_active = False

        try:
            if owns_tx:
                cursor.execute("BEGIN IMMEDIATE")
                began_tx = True
            else:
                cursor.execute("UPDATE captured_pokemon SET data = data WHERE 0")
            cursor.execute(f"SAVEPOINT {savepoint}")
            savepoint_active = True
            pokemon_data = self._carry_locks_and_gift(cursor, pokemon_data)
            pokemon_data = self._carry_evo_condition(cursor, pokemon_data)
            pokemon_data = self._carry_rest_clock(cursor, pokemon_data)
            obfuscated_data = self._obfuscate(pokemon_data)
            # Check if pokemon already exists to preserve is_main flag and track species count delta
            cursor.execute(
                "SELECT is_main, CASE WHEN json_type(data, '$.id') IN ('true', 'false') "
                "THEN NULL ELSE pokedex_id END FROM captured_pokemon WHERE individual_id = ?",
                (individual_id,),
            )
            row = cursor.fetchone()
            old_id = self._coerce_pokedex_id(row[1]) if row else None
            new_id = self._coerce_pokedex_id(pokemon_data.get("id"))

            if row:
                # Update existing - preserve is_main
                cursor.execute(
                    "UPDATE captured_pokemon SET data = ? WHERE individual_id = ?",
                    (obfuscated_data, individual_id),
                )
            else:
                # Insert new with is_main = 0
                cursor.execute(
                    "INSERT INTO captured_pokemon (individual_id, is_main, data) VALUES (?, 0, ?)",
                    (individual_id, obfuscated_data),
                )
            self._note_level_lock(cursor, pokemon_data)
            if accept_monthly_challenge:
                self._write_monthly_challenge_state(cursor, individual_id, 1)
            for key, value in (user_data or {}).items():
                self._write_user_data(cursor, key, value)
            if spend_item is not None and not self._spend_item(cursor, spend_item):
                raise RuntimeError(f"No {spend_item} left to pay with")
            cursor.execute(f"RELEASE SAVEPOINT {savepoint}")
            savepoint_active = False
            pre_pop_seq = self._current_owned_ids_populate_seq()
            conn.commit()
            began_tx = False
            committed = not self._is_in_uncommitted_tx(conn)
        except Exception:
            if savepoint_active:
                try:
                    cursor.execute(f"ROLLBACK TO SAVEPOINT {savepoint}")
                    cursor.execute(f"RELEASE SAVEPOINT {savepoint}")
                except Exception:
                    if (began_tx or not had_transaction) and not conn._disable_commit:
                        try:
                            conn.rollback()
                        except Exception:
                            pass
                else:
                    if began_tx and not conn._disable_commit:
                        try:
                            conn.rollback()
                        except Exception:
                            pass
            elif began_tx:
                try:
                    conn.rollback()
                except Exception:
                    pass
            raise
        finally:
            cursor.close()
        self._apply_owned_id_change(
            old_id,
            new_id,
            committed=committed,
            conn=conn,
            pre_pop_seq=pre_pop_seq,
        )

        # Automatically mark the pokemon as caught. The row is already committed,
        # so a failure here must not fail the save -- but it is logged as an error
        # (not a warning) because it means the Pokedex is now behind the
        # collection until _reconcile_pokedex_history heals it on the next launch.
        pokemon_id = pokemon_data.get("id")
        if pokemon_id:
            try:
                self.mark_as_caught(int(pokemon_id))
            except Exception as e:
                self._log("error", f"Failed to mark saved pokemon as caught: {e}")

        return True

    def _save_with_claim(
        self, pokemon_data: Dict[str, Any], claim_id: str, claim: Dict[str, Any]
    ) -> bool:
        """Save a Pokemon, and a row that it was given out, in one transaction.

        Return False, and add nothing, if this save has the row already. It stays when
        the Pokemon is released. It is in pokemon_history, because AnkiSync refuses a
        save with a new user_data key. A release writes a row with the Pokemon's own id,
        so this one has another. Without a species "id" it doesn't count as a released
        Pokemon in the Ankidex.
        """
        claim = {
            "individual_id": claim_id,
            **claim,
            "opened_date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        with self.lease_connection() as conn:
            try:
                added = conn.execute(
                    "INSERT OR IGNORE INTO pokemon_history (individual_id, data) "
                    "VALUES (?, ?)",
                    (claim_id, self._obfuscate(claim)),
                )
                # save_pokemon() commits both.
                saved = bool(added.rowcount) and self.save_pokemon(pokemon_data)
                if not saved:
                    conn.rollback()
                return saved
            except BaseException:
                conn.rollback()
                raise

    def save_gift_pokemon(
        self,
        pokemon_data: Dict[str, Any],
        gift_id: str,
        note: str = "",
        tradable: bool = True,
    ) -> bool:
        """Save the Pokemon of a gift, once for each gift. See _save_with_claim().

        The ``note`` of the giver, and whether they let it be traded, are only in the
        row of the claim. get_gift_note() and is_gift_tradable() read them.
        """
        claim = {
            "gift_pokemon": pokemon_data["individual_id"],
            "gift_from": pokemon_data.get("gift_from", ""),
            "gift_note": note,
            "gift_tradable": tradable,
        }
        return self._save_with_claim(pokemon_data, f"gift-claim:{gift_id}", claim)

    def save_reward_pokemon(self, pokemon_data: Dict[str, Any], reward: str) -> bool:
        """Save the Pokemon of a reward, once for each reward. See _save_with_claim().

        Its row is no gift-claim, or _restore_gift_marks() would make it a gift.
        """
        claim = {"reward_pokemon": pokemon_data["individual_id"]}
        return self._save_with_claim(pokemon_data, f"reward:{reward}", claim)

    def count_opened_gifts(self) -> int:
        """How many gifts this save has opened."""
        return self.execute(
            "SELECT COUNT(*) FROM pokemon_history WHERE individual_id GLOB 'gift-claim:*'"
        ).fetchone()[0]

    def _gift_claim(self, gift_id: str) -> Dict[str, Any]:
        """The row of save_gift_pokemon() for a gift that this save opened, or {}."""
        row = self.execute(
            "SELECT data FROM pokemon_history WHERE individual_id = ?",
            (f"gift-claim:{gift_id}",),
        ).fetchone()
        claim = self._deobfuscate(row["data"]) if row else None
        return claim if isinstance(claim, dict) else {}

    def is_reward_opened(self, reward: str) -> bool:
        """Whether this save has opened the reward of save_reward_pokemon()."""
        return (
            self.execute(
                "SELECT 1 FROM pokemon_history WHERE individual_id = ?",
                (f"reward:{reward}",),
            ).fetchone()
            is not None
        )

    def get_gift_note(self, gift_id: str) -> str:
        """What the giver wrote with a gift that this save opened, or ""."""
        note = self._gift_claim(gift_id).get("gift_note")
        return note if isinstance(note, str) else ""

    def is_gift_tradable(self, gift_id: str) -> bool:
        """Whether the giver lets it be traded. They do unless they said no."""
        return self._gift_claim(gift_id).get("gift_tradable") is not False

    @contextlib.contextmanager
    def write_batch(self):
        """Save many records in one transaction, although each save commits itself.

        A commit waits for the disk, so thousands of them freeze Anki.
        """
        conn = self._get_connection()
        previous = conn._disable_commit
        entered = False
        try:
            with conn:
                entered = True
                conn._disable_commit = True
                yield
        finally:
            conn._disable_commit = previous
            if (
                entered
                and not previous
                and getattr(conn, "_txn_depth", 0) == 0
                and not getattr(conn, "_ownership_cache_cleared", False)
            ):
                self._clear_reviewer_ownership_cache()

    @contextlib.contextmanager
    def pokemon_reward_transaction(self, individual_id, *, expected_db_identity=None):
        """Edit an existing recipient under write intent, without showing UI.

        The yielded record is read only after earlier writers finish. Own only
        this transaction/savepoint, so bulk reward callers retain their pending
        work and commit opt-out. Missing, malformed, or switched saves yield None.
        """
        updated = False
        old_id = None
        new_id = None
        committed = False
        active_conn = None
        with self.lease_connection() as conn:
            active_conn = conn
            if (
                expected_db_identity is not None
                and self.identity_token() != expected_db_identity
            ):
                yield None
                return
            raw = conn._conn
            owns_transaction = not raw.in_transaction
            transaction_started = savepoint_open = False
            try:
                if owns_transaction:
                    raw.execute("BEGIN IMMEDIATE")
                    transaction_started = True
                else:
                    raw.execute("UPDATE captured_pokemon SET data = data WHERE 0")
                raw.execute("SAVEPOINT ankimon_pokemon_reward")
                savepoint_open = True
                with contextlib.closing(raw.cursor()) as cursor:
                    row = cursor.execute(
                        "SELECT data FROM captured_pokemon WHERE individual_id = ?",
                        (individual_id,),
                    ).fetchone()
                pokemon = self._deobfuscate(row["data"]) if row else None
                if isinstance(pokemon, dict):
                    # Canonicalise the same way get_pokemon() /
                    # get_main_pokemon() do, so the reward's snapshot matches
                    # callers' expected snapshots even when the stored row is a
                    # legacy record with ``hp`` but no ``current_hp``. Without
                    # this, a subsequent CAS (healing / EV item / item
                    # evolution) would see a non-canonical stored row and
                    # reject an unchanged Pokémon.
                    pokemon = self._canonicalize_pokemon_hp(pokemon)
                # individual_id is TEXT in the schema, but legacy records can
                # hold it as a number inside their JSON.
                if not isinstance(pokemon, dict) or str(
                    pokemon.get("individual_id")
                ) != str(individual_id):
                    pokemon = None
                old_id = (
                    self._coerce_pokedex_id(pokemon.get("id"))
                    if isinstance(pokemon, dict)
                    else None
                )
                yield pokemon
                if pokemon is not None:
                    new_id = self._coerce_pokedex_id(pokemon.get("id"))
                    with contextlib.closing(raw.cursor()) as cursor:
                        cursor.execute(
                            "UPDATE captured_pokemon SET data = ? WHERE individual_id = ?",
                            (self._obfuscate(pokemon), individual_id),
                        )
                        if cursor.rowcount != 1:
                            raise RuntimeError("Pokemon reward update did not save")
                    updated = True
                raw.execute("RELEASE SAVEPOINT ankimon_pokemon_reward")
                savepoint_open = False
                pre_pop_seq = self._current_owned_ids_populate_seq()
                if owns_transaction and not conn._disable_commit:
                    raw.commit()
                    committed = not self._is_in_uncommitted_tx(conn)
            except BaseException:
                try:
                    if transaction_started:
                        raw.rollback()
                    elif savepoint_open:
                        raw.execute("ROLLBACK TO SAVEPOINT ankimon_pokemon_reward")
                        raw.execute("RELEASE SAVEPOINT ankimon_pokemon_reward")
                except Exception:
                    pass
                raise
        if updated:
            self._apply_owned_id_change(
                old_id,
                new_id,
                committed=committed,
                conn=active_conn,
                pre_pop_seq=pre_pop_seq,
            )

    def update_pokemon_attacks(
        self,
        individual_id: str,
        expected_pokemon: Dict[str, Any],
        attacks: List[str],
        *,
        expected_db_identity: Optional[tuple] = None,
        automatic: bool = False,
        before: Optional[List[str]] = None,
    ) -> Optional[Dict[str, Any]]:
        """Patch moves on an existing, unchanged species/moveset after a dialog.

        Return the updated record, or None if the recipient disappeared, evolved,
        or had its moves edited. Preserve every other current field and is_main,
        except that locks have to fit the new moves (see move_locks.change_moves).
        ``automatic`` means that nobody was asked, so the player can take it back.
        Own only the transaction started here; a caller's transaction stays open.
        """
        from ..functions.move_locks import change_moves

        if (
            not individual_id
            or str(expected_pokemon.get("individual_id")) != str(individual_id)
            or not isinstance(attacks, list)
            or len(attacks) > 4
            or not all(isinstance(move, str) for move in attacks)
        ):
            return None

        updated = None
        with self.lease_connection() as conn:
            if (
                expected_db_identity is not None
                and self.identity_token() != expected_db_identity
            ):
                return None
            raw = conn._conn
            owns_transaction = not raw.in_transaction
            savepoint = "ankimon_update_pokemon_attacks"
            transaction_started = savepoint_open = False
            try:
                if owns_transaction:
                    raw.execute("BEGIN IMMEDIATE")
                    transaction_started = True
                else:
                    # Acquire write intent before reading, also in an outer
                    # deferred transaction, without committing the caller's work.
                    raw.execute("UPDATE captured_pokemon SET data = data WHERE 0")
                raw.execute(f"SAVEPOINT {savepoint}")
                savepoint_open = True
                with contextlib.closing(raw.cursor()) as cursor:
                    row = cursor.execute(
                        "SELECT data FROM captured_pokemon WHERE individual_id = ?",
                        (individual_id,),
                    ).fetchone()
                    current = self._deobfuscate(row["data"]) if row else None
                    if isinstance(current, dict):
                        # Match the canonical form callers compare against (see
                        # get_pokemon()). A legacy ``hp``-only row would otherwise
                        # fail the species/moveset CAS below despite being
                        # unchanged.
                        current = self._canonicalize_pokemon_hp(current)
                    else:
                        current = None
                    stored_attacks = current.get("attacks") if current else None
                    if isinstance(stored_attacks, str):
                        try:
                            stored_attacks = json.loads(stored_attacks)
                        except (TypeError, ValueError):
                            stored_attacks = None
                    if (
                        current
                        and str(current.get("individual_id")) == str(individual_id)
                        and current.get("id") == expected_pokemon.get("id")
                        and canonical_pokemon_name(current.get("name"))
                        == canonical_pokemon_name(expected_pokemon.get("name"))
                        and current.get("attacks") == expected_pokemon.get("attacks")
                        and isinstance(stored_attacks, list)
                        and all(isinstance(move, str) for move in stored_attacks)
                    ):
                        change_moves(
                            current, attacks, automatic=automatic, before=before
                        )
                        cursor.execute(
                            "UPDATE captured_pokemon SET data = ? WHERE individual_id = ?",
                            (self._obfuscate(current), individual_id),
                        )
                        if cursor.rowcount != 1:
                            raise RuntimeError("Pokemon moveset update did not save")
                        updated = current
                raw.execute(f"RELEASE SAVEPOINT {savepoint}")
                savepoint_open = False
                if owns_transaction and not conn._disable_commit:
                    raw.commit()
            except BaseException:
                try:
                    if transaction_started:
                        raw.rollback()
                    elif savepoint_open:
                        raw.execute(f"ROLLBACK TO SAVEPOINT {savepoint}")
                        raw.execute(f"RELEASE SAVEPOINT {savepoint}")
                except Exception:
                    # Preserve the original write/setup/commit error.
                    pass
                raise
        return updated

    def get_pokemon(self, individual_id: str) -> Optional[Dict[str, Any]]:
        """Retrieves a specific pokemon by its individual_id."""
        cursor = self.execute(
            "SELECT data FROM captured_pokemon WHERE individual_id = ?",
            (individual_id,),
        )
        row = cursor.fetchone()
        if row:
            data = self._deobfuscate(row["data"])
            return (
                self._canonicalize_pokemon_hp(data) if isinstance(data, dict) else None
            )
        return None

    def get_all_pokemon(self) -> List[Dict[str, Any]]:
        """Retrieves all captured pokemon."""
        cursor = self.execute("SELECT data FROM captured_pokemon")
        results = []
        for row in cursor.fetchall():
            pokemon = self._deobfuscate(row["data"])
            if isinstance(pokemon, dict):
                results.append(self._canonicalize_pokemon_hp(pokemon))

        return results

    def has_pokemon_by_name(self, name: str) -> bool:
        """
        Efficiently checks if a pokemon with the given name exists in the collection.
        Uses a direct SQL query on the virtual name index.
        """
        cursor = self.execute(
            "SELECT 1 FROM captured_pokemon WHERE LOWER(name) = LOWER(?) LIMIT 1",
            (name,),
        )
        return cursor.fetchone() is not None

    @staticmethod
    def _is_in_uncommitted_tx(conn) -> bool:
        """True when ``conn`` holds an uncommitted or commit-deferred transaction."""
        if conn is None:
            return False
        if getattr(conn, "_disable_commit", False):
            return True
        if hasattr(conn, "_in_transaction"):
            return bool(conn._in_transaction())
        try:
            return bool(getattr(conn, "in_transaction", False))
        except sqlite3.Error:
            return True

    def _current_owned_ids_populate_seq(self) -> int:
        with self._all_pokemon_ids_lock:
            return self._all_pokemon_ids_populate_seq

    @staticmethod
    def _coerce_pokedex_id(value: Any) -> Optional[int]:
        """Coerce a single pokedex ID to ``int``, rejecting bool/invalid/overflow."""
        if value is None or isinstance(value, bool):
            return None
        try:
            return int(value)
        except (TypeError, ValueError, OverflowError):
            return None

    def _reset_all_pokemon_ids_cache(self):
        """Drop the shared collection count cache and advance the generation guard."""
        with self._all_pokemon_ids_lock:
            self._owned_id_counts = None
            self._all_pokemon_ids_cache = None
            self._all_pokemon_ids_gen += 1

    def _can_refresh_reviewer_hud(self, reviewer) -> bool:
        """Return True when it is safe and meaningful to repaint the live HUD."""
        if not callable(getattr(reviewer, "refresh_hud", None)):
            return False
        import sys

        aqt_mod = sys.modules.get("aqt")
        mw = getattr(aqt_mod, "mw", None) if aqt_mod is not None else None
        if mw is not None:
            if getattr(mw, "state", None) != "review":
                return False
            active_reviewer = getattr(mw, "reviewer", None)
            if active_reviewer is None or getattr(active_reviewer, "web", None) is None:
                return False
        return True

    def _schedule_ownership_hud_refresh(
        self,
        reviewer,
        *,
        changed_ids=None,
        candidate_ids=None,
        full_clear: bool = False,
        was_owned_map=None,
    ):
        """Repaint the active card HUD on the main thread when ownership flips."""
        if not self._can_refresh_reviewer_hud(reviewer):
            return
        enemy = getattr(reviewer, "enemy_pokemon", None)
        enemy_id = self._coerce_pokedex_id(getattr(enemy, "id", None))
        if enemy_id is None:
            return
        if changed_ids is not None:
            should_refresh = enemy_id in changed_ids
        elif full_clear or (candidate_ids and enemy_id in candidate_ids):
            now_owned = self.owns_pokemon_id(enemy_id)
            prev_owned = (
                was_owned_map.get(enemy_id)
                if isinstance(was_owned_map, dict)
                else None
            )
            should_refresh = prev_owned is None or now_owned != prev_owned
        else:
            should_refresh = False
        if not should_refresh:
            return

        def _run_refresh():
            if not self._can_refresh_reviewer_hud(reviewer):
                return
            if getattr(self._hud_refresh_local, "active", False):
                return
            self._hud_refresh_local.active = True
            try:
                try:
                    reviewer.refresh_hud(persist_hp=False)
                except TypeError:
                    reviewer.refresh_hud()
            except Exception:
                pass
            finally:
                self._hud_refresh_local.active = False

        if _is_main_thread():
            _run_refresh()
        else:
            import sys

            aqt_mod = sys.modules.get("aqt")
            mw = getattr(aqt_mod, "mw", None) if aqt_mod is not None else None
            taskman = getattr(mw, "taskman", None) if mw is not None else None
            run_on_main = getattr(taskman, "run_on_main", None)
            if callable(run_on_main):
                run_on_main(_run_refresh)

    def _notify_reviewer_ownership_change(
        self,
        *,
        changed_ids=None,
        candidate_ids=None,
        full_clear: bool = False,
    ):
        """Invalidate the reviewer cache and refresh the live HUD if needed."""

        def _deliver():
            try:
                from ..services import services

                reviewer = services.reviewer
                if reviewer is None:
                    return
                was_owned_map = None
                if (candidate_ids or full_clear) and isinstance(
                    getattr(reviewer, "_ownership_cache", None), dict
                ):
                    was_owned_map = dict(reviewer._ownership_cache)
                if hasattr(reviewer, "invalidate_hud_cache"):
                    reviewer.invalidate_hud_cache()
                if services.db is self:
                    self._schedule_ownership_hud_refresh(
                        reviewer,
                        changed_ids=changed_ids,
                        candidate_ids=candidate_ids,
                        full_clear=full_clear,
                        was_owned_map=was_owned_map,
                    )
            except Exception:
                pass

        if _is_main_thread():
            _deliver()
            return
        import sys

        aqt_mod = sys.modules.get("aqt")
        mw = getattr(aqt_mod, "mw", None) if aqt_mod is not None else None
        taskman = getattr(mw, "taskman", None) if mw is not None else None
        run_on_main = getattr(taskman, "run_on_main", None)
        if callable(run_on_main):
            run_on_main(_deliver)

    def _apply_owned_id_change(
        self,
        old_id: Any,
        new_id: Any,
        *,
        committed: bool = True,
        conn=None,
        pre_pop_seq: Optional[int] = None,
    ):
        """Apply a committed single-row species count delta without rescanning."""
        old_pid = self._coerce_pokedex_id(old_id)
        new_pid = self._coerce_pokedex_id(new_id)
        if not committed:
            if conn is not None and old_pid != new_pid:
                conn._dirty_ownership_cache = True
            return
        if old_pid == new_pid:
            self._notify_reviewer_ownership_change(changed_ids=set())
            return

        changed_ids = set()
        warm = False
        with self._all_pokemon_ids_lock:
            self._all_pokemon_ids_gen += 1
            if (
                pre_pop_seq is not None
                and self._all_pokemon_ids_populate_seq != pre_pop_seq
            ):
                # A cold-cache read populated after SQLite committed and before
                # this delta ran; applying the delta would double/under-count.
                self._owned_id_counts = None
                self._all_pokemon_ids_cache = None
                counts = None
            else:
                counts = self._owned_id_counts
            if counts is not None:
                warm = True
                cache_mutated = False
                if old_pid is not None:
                    prev = counts.get(old_pid, 0)
                    if prev == 0:
                        # Decrement for an absent species means the warm cache is
                        # out of sync; drop it so the next delta/read rebuilds.
                        self._owned_id_counts = None
                        self._all_pokemon_ids_cache = None
                        counts = None
                        warm = False
                        changed_ids.clear()
                    elif prev == 1:
                        del counts[old_pid]
                        changed_ids.add(old_pid)
                        cache_mutated = True
                    else:
                        counts[old_pid] = prev - 1
                if counts is not None and new_pid is not None:
                    prev = counts.get(new_pid, 0)
                    counts[new_pid] = prev + 1
                    if prev == 0:
                        changed_ids.add(new_pid)
                        cache_mutated = True
                if counts is not None and cache_mutated:
                    self._all_pokemon_ids_cache = frozenset(counts)

        if warm:
            self._notify_reviewer_ownership_change(changed_ids=changed_ids)
        else:
            candidate_ids = {i for i in (old_pid, new_pid) if i is not None}
            self._notify_reviewer_ownership_change(candidate_ids=candidate_ids)

    def _clear_reviewer_ownership_cache(self):
        """Clears the Reviewer_Manager's ownership cache and the internal Pokémon ID cache when database changes.

        Uses ``services.reviewer`` (the seam-correct reference on this branch) rather
        than ``mw.reviewer_obj`` (which is an exp-only pattern never set here).
        Calls the public ``invalidate_hud_cache()`` API instead of reaching into the
        private ``_ownership_cache`` dict directly.  Safe to call headless: the
        ``services`` import is always available; ``services.reviewer`` is ``None``
        outside of a live Anki session.
        """
        self._reset_all_pokemon_ids_cache()
        self._notify_reviewer_ownership_change(full_clear=True)

    def delete_pokemon(self, individual_id: str) -> bool:
        """Deletes a pokemon from the captured collection."""
        old_id = None
        deleted = False
        committed = False
        active_conn = None
        pre_pop_seq = None
        with self.lease_connection() as conn:
            active_conn = conn
            owns_tx = not self._is_in_uncommitted_tx(conn)
            began_tx = False
            try:
                with conn.cursor() as cursor:
                    if owns_tx:
                        cursor.execute("BEGIN IMMEDIATE")
                        began_tx = True
                    cursor.execute(
                        "SELECT CASE WHEN json_type(data, '$.id') IN ('true', 'false') "
                        "THEN NULL ELSE pokedex_id END FROM captured_pokemon WHERE individual_id = ?",
                        (individual_id,),
                    )
                    row = cursor.fetchone()
                    if row is not None:
                        old_id = self._coerce_pokedex_id(row[0])
                        cursor.execute(
                            "DELETE FROM captured_pokemon WHERE individual_id = ?",
                            (individual_id,),
                        )
                        deleted = cursor.rowcount > 0
                    pre_pop_seq = self._current_owned_ids_populate_seq()
                    if began_tx:
                        conn.commit()
                        began_tx = False
                    elif not owns_tx:
                        conn.commit()
            except Exception:
                if began_tx:
                    try:
                        conn.rollback()
                    except Exception:
                        pass
                raise
            committed = not self._is_in_uncommitted_tx(conn)
        if deleted:
            self._apply_owned_id_change(
                old_id,
                None,
                committed=committed,
                conn=active_conn,
                pre_pop_seq=pre_pop_seq,
            )
        return deleted

    def replace_pokemon(
        self, pokemon_data: Dict[str, Any], old_individual_id: str
    ) -> bool:
        """Replaces a pokemon with the given individual_id with the given pokemon_data."""

        pokemon_data = self._canonicalize_pokemon_hp(pokemon_data)
        obfuscated_data = self._obfuscate(pokemon_data)
        new_individual_id = pokemon_data["individual_id"]

        # Are we trying to replace ourselves?
        if new_individual_id == old_individual_id:
            self._log(
                "error",
                f"You already have this {pokemon_data['name']} in your collection!",
            )
            return False

        replaced = False
        old_id = None
        new_id = self._coerce_pokedex_id(pokemon_data.get("id"))
        committed = False
        pre_pop_seq = None
        active_conn = None
        with self.lease_connection() as conn:
            active_conn = conn
            savepoint = "ankimon_replace_pokemon"
            had_transaction = (
                conn._in_transaction()
                if hasattr(conn, "_in_transaction")
                else conn.in_transaction
            )
            owns_tx = not self._is_in_uncommitted_tx(conn)
            began_tx = False
            savepoint_active = False
            try:
                with conn.cursor() as cursor:
                    if owns_tx:
                        cursor.execute("BEGIN IMMEDIATE")
                        began_tx = True
                    else:
                        cursor.execute("UPDATE captured_pokemon SET data = data WHERE 0")

                    # Does the pokemon being replaced exist?
                    cursor.execute(
                        "SELECT is_main, CASE WHEN json_type(data, '$.id') IN ('true', 'false') "
                        "THEN NULL ELSE pokedex_id END FROM captured_pokemon WHERE individual_id = ?",
                        (old_individual_id,),
                    )
                    row = cursor.fetchone()

                    if row is None:
                        if began_tx:
                            conn.rollback()
                            began_tx = False
                        self._log(
                            "error",
                            f"No Pokémon found with individual_id {old_individual_id}",
                        )
                        return False

                    is_main = row[0]
                    if is_main and why_locked(pokemon_data, self):
                        if began_tx:
                            conn.rollback()
                            began_tx = False
                        self._log("error", "A locked Pokémon can't replace the main one.")
                        return False
                    old_id = self._coerce_pokedex_id(row[1])

                    # Does the incoming Pokémon already exist somewhere else?
                    cursor.execute(
                        "SELECT 1 FROM captured_pokemon WHERE individual_id = ?",
                        (new_individual_id,),
                    )
                    if cursor.fetchone() is not None:
                        if began_tx:
                            conn.rollback()
                            began_tx = False
                        self._log(
                            "error",
                            f"You already have this {pokemon_data['name']} in your collection!",
                        )
                        return False

                    # You passed all the checks. Full steam ahead!
                    # Replace the row in-place inside a savepoint so caller tx survives errors.
                    cursor.execute(f"SAVEPOINT {savepoint}")
                    savepoint_active = True
                    cursor.execute(
                        """
                        UPDATE captured_pokemon
                        SET individual_id = ?, is_main = ?, data = ?
                        WHERE individual_id = ?
                        """,
                        (new_individual_id, is_main, obfuscated_data, old_individual_id),
                    )
                    replaced = cursor.rowcount > 0
                    self._note_level_lock(cursor, pokemon_data)
                    cursor.execute(f"RELEASE SAVEPOINT {savepoint}")
                    savepoint_active = False
                    pre_pop_seq = self._current_owned_ids_populate_seq()
                    conn.commit()
                    began_tx = False
            except Exception:
                if savepoint_active:
                    try:
                        with conn.cursor() as rb_cursor:
                            rb_cursor.execute(f"ROLLBACK TO SAVEPOINT {savepoint}")
                            rb_cursor.execute(f"RELEASE SAVEPOINT {savepoint}")
                    except Exception:
                        if (began_tx or not had_transaction) and not conn._disable_commit:
                            try:
                                conn.rollback()
                            except Exception:
                                pass
                    else:
                        if began_tx and not conn._disable_commit:
                            try:
                                conn.rollback()
                            except Exception:
                                pass
                elif began_tx:
                    try:
                        conn.rollback()
                    except Exception:
                        pass
                raise
            committed = not self._is_in_uncommitted_tx(conn)
        if replaced:
            self._apply_owned_id_change(
                old_id,
                new_id,
                committed=committed,
                conn=active_conn,
                pre_pop_seq=pre_pop_seq,
            )
        # Trades acquire the incoming species just like a catch. Record it now
        # so encounter unlocks and the HUD do not lag until the next startup's
        # reconciliation sweep (or lose it if this Pokemon is traded again).
        if replaced and pokemon_data.get("id"):
            try:
                self.mark_as_caught(int(pokemon_data["id"]))
            except Exception as e:
                self._log("error", f"Failed to mark traded pokemon as caught: {e}")
        return replaced

    def get_pokemon_count(self) -> int:
        """Returns the count of captured pokemon."""
        cursor = self.execute("SELECT COUNT(*) FROM captured_pokemon")
        return cursor.fetchone()[0]

    def get_shiny_count(self) -> int:
        """Returns the count of shiny pokemon."""
        cursor = self.execute("SELECT COUNT(*) FROM captured_pokemon WHERE shiny = 1")
        return cursor.fetchone()[0]

    def execute(self, query: str, parameters: tuple = ()) -> "CursorWrapper":
        """Execute custom SQL and return a lease-holding cursor wrapper."""
        for retry in (False, True):
            conn = None
            try:
                with self.lease_connection() as conn:
                    cursor = conn.cursor()
                    try:
                        cursor.execute(query, parameters)
                    except BaseException:
                        # The traceback can retain this cursor while repair
                        # drains connections. Release its lease explicitly.
                        cursor.close()
                        raise
                    return cursor
            except sqlite3.DatabaseError as error:
                if retry or self._is_repairing or not _is_corruption(error):
                    raise
                if conn is None:
                    try:
                        self.repair_database()
                    except Exception as repair_error:
                        raise error from repair_error
                elif not conn._request_repair(error):
                    raise

    def get_pokemons_by_individual_ids(self, ids: List[str]) -> List[Dict[str, Any]]:
        """Retrieves multiple pokemon by their individual_ids."""
        if not ids:
            return []
        placeholders = ",".join("?" for _ in ids)
        cursor = self.execute(
            f"SELECT data FROM captured_pokemon WHERE individual_id IN ({placeholders})",
            ids,
        )
        results = []
        for row in cursor.fetchall():
            pokemon = self._deobfuscate(row["data"])
            if pokemon:
                results.append(pokemon)
        return results

    def owns_pokemon_id(self, pokedex_id: int) -> bool:
        """Check the exact species/form in the current collection via its index."""
        cursor = self.execute(
            "SELECT 1 FROM captured_pokemon WHERE pokedex_id = ? "
            "AND json_type(data, '$.id') NOT IN ('true', 'false') LIMIT 1",
            (pokedex_id,),
        )
        return cursor.fetchone() is not None

    def get_all_pokemon_ids(self) -> set:
        """Returns a set of all captured pokemon's pokedex IDs using the virtual index."""
        conn = self._get_connection()
        if self._is_in_uncommitted_tx(conn):
            with conn.cursor() as cursor:
                cursor.execute(
                    "SELECT pokedex_id FROM captured_pokemon "
                    "WHERE pokedex_id IS NOT NULL "
                    "AND json_type(data, '$.id') NOT IN ('true', 'false')"
                )
                rows = cursor.fetchall()
            return set(self._coerce_pokedex_id_list([row[0] for row in rows]))

        with self._all_pokemon_ids_lock:
            cached = self._all_pokemon_ids_cache
            if cached is not None:
                return set(cached)
            gen = self._all_pokemon_ids_gen
        with self.execute(
            "SELECT pokedex_id, COUNT(*) FROM captured_pokemon "
            "WHERE pokedex_id IS NOT NULL "
            "AND json_type(data, '$.id') NOT IN ('true', 'false') "
            "GROUP BY pokedex_id"
        ) as cursor:
            rows = cursor.fetchall()
        counts: Dict[int, int] = {}
        for raw_id, raw_count in rows:
            coerced = self._coerce_pokedex_id_list([raw_id])
            if not coerced:
                continue
            pid = coerced[0]
            try:
                cnt = int(raw_count)
            except (TypeError, ValueError, OverflowError):
                continue
            if cnt > 0:
                counts[pid] = counts.get(pid, 0) + cnt
        ids = frozenset(counts)
        if not self._is_in_uncommitted_tx(conn):
            with self._all_pokemon_ids_lock:
                if self._all_pokemon_ids_gen == gen:
                    self._owned_id_counts = counts
                    self._all_pokemon_ids_cache = ids
                    self._all_pokemon_ids_populate_seq += 1
        return set(ids)

    # --- Main Pokemon Operations ---

    def save_main_pokemon(self, pokemon_data: Dict[str, Any]):
        """Saves/updates the main pokemon. Sets is_main=1 on this pokemon, is_main=0 on all others.

        Returns False, and saves nothing, for one that the player can't use yet.
        """
        pokemon_data = self._canonicalize_pokemon_hp(pokemon_data)
        individual_id = pokemon_data.get("individual_id")
        if not individual_id:
            self._log("error", "Cannot save main pokemon without individual_id")
            return False
        if not self._may_be_main(individual_id, pokemon_data):
            self._log("warning", "A locked Pokémon can't be the main one yet.")
            return False

        conn = self._get_connection()
        cursor = conn.cursor()

        savepoint = "ankimon_save_main_pokemon"
        had_transaction = conn._in_transaction() if hasattr(conn, "_in_transaction") else conn.in_transaction
        owns_tx = not self._is_in_uncommitted_tx(conn)
        began_tx = False
        savepoint_active = False
        old_id = None
        new_id = self._coerce_pokedex_id(pokemon_data.get("id"))
        pre_pop_seq = None
        try:
            if owns_tx:
                cursor.execute("BEGIN IMMEDIATE")
                began_tx = True
            else:
                cursor.execute("UPDATE captured_pokemon SET data = data WHERE 0")
            cursor.execute(f"SAVEPOINT {savepoint}")
            savepoint_active = True
            pokemon_data = self._carry_locks_and_gift(cursor, pokemon_data)
            pokemon_data = self._carry_evo_condition(cursor, pokemon_data)
            pokemon_data = self._carry_rest_clock(cursor, pokemon_data)
            obfuscated_data = self._obfuscate(pokemon_data)
            cursor.execute(
                "SELECT CASE WHEN json_type(data, '$.id') IN ('true', 'false') "
                "THEN NULL ELSE pokedex_id END FROM captured_pokemon WHERE individual_id = ?",
                (individual_id,),
            )
            existing_row = cursor.fetchone()
            old_id = self._coerce_pokedex_id(existing_row[0]) if existing_row else None
            cursor.execute("UPDATE captured_pokemon SET is_main = 0 WHERE is_main = 1")
            cursor.execute(
                "INSERT OR REPLACE INTO captured_pokemon (individual_id, is_main, data) VALUES (?, 1, ?)",
                (individual_id, obfuscated_data),
            )
            cursor.execute(f"RELEASE SAVEPOINT {savepoint}")
            savepoint_active = False
            pre_pop_seq = self._current_owned_ids_populate_seq()
            conn.commit()
            began_tx = False
            committed = not self._is_in_uncommitted_tx(conn)
        except Exception:
            if savepoint_active:
                try:
                    cursor.execute(f"ROLLBACK TO SAVEPOINT {savepoint}")
                    cursor.execute(f"RELEASE SAVEPOINT {savepoint}")
                except Exception:
                    if (began_tx or not had_transaction) and not conn._disable_commit:
                        conn.rollback()
                else:
                    if began_tx and not conn._disable_commit:
                        conn.rollback()
            elif (
                began_tx
                or (
                    conn._in_transaction()
                    if hasattr(conn, "_in_transaction")
                    else conn.in_transaction
                )
            ) and not conn._disable_commit:
                conn.rollback()
            raise
        finally:
            cursor.close()
        self._apply_owned_id_change(
            old_id,
            new_id,
            committed=committed,
            conn=conn,
            pre_pop_seq=pre_pop_seq,
        )

        # Automatically mark the pokemon as caught (see save_pokemon: logged as an
        # error because the Pokedex is left behind the collection until the next
        # _reconcile_pokedex_history sweep).
        pokemon_id = pokemon_data.get("id")
        if pokemon_id:
            try:
                self.mark_as_caught(int(pokemon_id))
            except Exception as e:
                self._log("error", f"Failed to mark saved main pokemon as caught: {e}")

        return True

    def get_main_pokemon(self) -> Optional[Dict[str, Any]]:
        """Retrieves the main pokemon (the one with is_main=1)."""
        cursor = self.execute("SELECT data FROM captured_pokemon WHERE is_main = 1")
        row = cursor.fetchone()
        if row:
            data = self._deobfuscate(row["data"])
            return (
                self._canonicalize_pokemon_hp(data) if isinstance(data, dict) else None
            )
        return None

    def write_token(self):
        """Opaque marker that changes whenever this thread's connection writes.

        Lets a hot caller (the reviewer HUD) skip re-reading a row it has
        already reconciled. Writes made on other connections do not show up.
        """
        raw = self._get_connection()._conn
        return (id(raw), raw.total_changes)

    def update_pokemon_current_hp(
        self, individual_id: str, current_hp: int, *, wait_ms: int = 0
    ) -> bool:
        """Patch HP under write intent, refusing busy or caller-owned writes.

        Reviewer repaints must not wait for a mobile reward transaction, so the
        default ``wait_ms=0`` refuses at once. A player action passes
        ``hp_recovery.USER_ACTION_WAIT_MS`` so a brief lock does not cancel it. A refused
        save can be retried later without replacing newer reward data.
        """
        if not isinstance(individual_id, str) or not individual_id:
            return False
        hp = self._hp_integer(current_hp)
        if hp is None:
            raise ValueError("current_hp must be an integer")

        def patch(data):
            data = self._canonicalize_pokemon_hp(data)
            max_hp = self._derived_max_hp(data)
            data["current_hp"] = max(0, hp if max_hp is None else min(hp, max_hp))
            if max_hp is not None:
                # A Pokémon starts resting when it is first hurt;
                # regenerate_pokemon_hp() credits the time from here.
                from ..functions.hp_recovery import keep_rest_clock

                keep_rest_clock(data, max_hp)
            return data

        return isinstance(
            self._patch_pokemon(individual_id, patch, wait_ms=wait_ms), dict
        )

    @staticmethod
    def _evo_condition_count(value) -> int:
        if isinstance(value, bool):
            return 0
        try:
            return max(0, int(value))
        except (TypeError, ValueError, OverflowError):
            return 0

    @classmethod
    def add_evo_condition_to_record(cls, record, species_id, uses, *, limit=None):
        """Add move uses to a record of ``species_id``; the new count or None.

        A record of another species (it evolved, or the id was reused) is left
        alone. ``limit`` caps the count, but never lowers a stored one.
        """
        if not isinstance(record, dict) or cls._evo_condition_count(
            record.get("id")
        ) != cls._evo_condition_count(species_id):
            return None
        stored = cls._evo_condition_count(record.get("evo_condition"))
        count = stored + cls._evo_condition_count(uses)
        if limit is not None:
            count = max(stored, min(count, cls._evo_condition_count(limit)))
        record["evo_condition"] = count
        return count

    def add_pokemon_evo_condition(
        self, individual_id: str, species_id, uses: int, *, limit=None
    ):
        """Add move-use evolution progress without ever waiting.

        Returns the saved count; ``None`` when there is no record of that
        species to count against; ``False`` when the database is busy or a
        transaction is open, so the caller can retry the same uses later.
        """
        result = {}

        def patch(data):
            count = self.add_evo_condition_to_record(
                data, species_id, uses, limit=limit
            )
            if count is None:
                return None
            result["count"] = count
            return data

        patched = self._patch_pokemon(individual_id, patch)
        if patched is False:
            return False
        return result.get("count") if isinstance(patched, dict) else None

    def _patch_pokemon(self, individual_id, patch, *, wait_ms: int = 0):
        """Apply ``patch(data) -> data`` to one saved Pokémon under write intent.

        Returns the saved record. Returns ``None`` when there is no such record
        or ``patch`` declines by returning None, and ``False`` (refused) rather
        than waiting longer than ``wait_ms`` on a busy database or writing
        inside a caller-owned transaction.
        """
        if not isinstance(individual_id, str) or not individual_id:
            return None

        with self.lease_connection() as conn:
            raw = conn._conn
            if raw.in_transaction or conn._disable_commit:
                return False
            timeout = raw.execute("PRAGMA busy_timeout").fetchone()[0]
            started = False
            try:
                raw.execute(f"PRAGMA busy_timeout={max(0, int(wait_ms))}")
                raw.execute("BEGIN IMMEDIATE")
                started = True
                with contextlib.closing(raw.cursor()) as cursor:
                    row = cursor.execute(
                        "SELECT data FROM captured_pokemon WHERE individual_id = ?",
                        (individual_id,),
                    ).fetchone()
                    if row is None:
                        return None
                    data = self._deobfuscate(row["data"])
                    if not isinstance(data, dict):
                        raise ValueError(
                            f"Invalid saved Pokémon data for {individual_id}"
                        )
                    data = patch(data)
                    if data is None:
                        return None
                    cursor.execute(
                        "UPDATE captured_pokemon SET data = ? WHERE individual_id = ?",
                        (self._obfuscate(data), individual_id),
                    )
                raw.commit()
                started = False
                return data
            except sqlite3.OperationalError as exc:
                if "locked" in str(exc).lower() or "busy" in str(exc).lower():
                    return False
                raise
            finally:
                if started:
                    raw.rollback()
                raw.execute(f"PRAGMA busy_timeout={int(timeout)}")

    def regenerate_pokemon_hp(
        self, individual_id=None, *, now=None, heal=True
    ) -> Dict[str, int]:
        """Credit rest to saved Pokémon and return the HP each one gained.

        Covers one Pokémon when given an ``individual_id``, otherwise all of
        them. Only wounded rows are touched: a row whose rest clock is missing
        gets one started (no gain yet), and healthy or fainted rows are left
        alone. ``update_pokemon_current_hp`` starts the clock when a Pokémon is
        first hurt. With ``heal=False`` (regeneration turned off) the rest is
        settled without a gain: each clock moves to ``now``, so the time is
        never credited later.

        Like ``update_pokemon_current_hp`` this never waits. A busy database or
        a caller-owned transaction returns ``{}`` and the rest stays owed.
        """
        from ..functions.hp_recovery import current_timestamp, regenerate

        if now is None:
            now = current_timestamp()
        gained: Dict[str, int] = {}
        with self.lease_connection() as conn:
            raw = conn._conn
            if raw.in_transaction or conn._disable_commit:
                return gained
            timeout = raw.execute("PRAGMA busy_timeout").fetchone()[0]
            started = False
            try:
                raw.execute("PRAGMA busy_timeout=0")
                raw.execute("BEGIN IMMEDIATE")
                started = True
                with contextlib.closing(raw.cursor()) as cursor:
                    if individual_id is None:
                        cursor.execute(
                            "SELECT individual_id, data FROM captured_pokemon"
                        )
                    else:
                        cursor.execute(
                            "SELECT individual_id, data FROM captured_pokemon "
                            "WHERE individual_id = ?",
                            (str(individual_id),),
                        )
                    updates = []
                    for row_id, raw_data in cursor.fetchall():
                        data = self._deobfuscate(raw_data)
                        if not isinstance(data, dict):
                            continue
                        hp = self._hp_integer(data.get("current_hp"))
                        max_hp = self._derived_max_hp(data)
                        if hp is None or max_hp is None:
                            continue
                        if not 0 < hp < max_hp:
                            continue
                        stored_at = data.get("hp_regen_at")
                        if heal:
                            new_hp, regen_at = regenerate(hp, max_hp, stored_at, now)
                        else:
                            new_hp, regen_at = hp, now
                        if new_hp == hp and regen_at == stored_at:
                            continue
                        data["current_hp"] = new_hp
                        if new_hp >= max_hp:
                            data.pop("hp_regen_at", None)
                        else:
                            data["hp_regen_at"] = regen_at
                        updates.append((self._obfuscate(data), row_id))
                        if new_hp != hp:
                            gained[row_id] = new_hp - hp
                    if updates:
                        cursor.executemany(
                            "UPDATE captured_pokemon SET data = ? "
                            "WHERE individual_id = ?",
                            updates,
                        )
                raw.commit()
                started = False
                return gained
            except sqlite3.OperationalError as exc:
                if "locked" in str(exc).lower() or "busy" in str(exc).lower():
                    return {}
                raise
            finally:
                if started:
                    raw.rollback()
                raw.execute(f"PRAGMA busy_timeout={int(timeout)}")

    def set_main_pokemon(self, individual_id: str) -> bool:
        """Sets a pokemon as the main pokemon by individual_id.

        Returns False if it is not found, or if the player can't use it yet.
        """
        conn = self._get_connection()
        cursor = conn.cursor()

        # Check if pokemon exists
        cursor.execute(
            "SELECT individual_id FROM captured_pokemon WHERE individual_id = ?",
            (individual_id,),
        )
        if not cursor.fetchone() or not self._may_be_main(individual_id):
            return False

        # Clear old main
        cursor.execute("UPDATE captured_pokemon SET is_main = 0 WHERE is_main = 1")
        # Set new main
        cursor.execute(
            "UPDATE captured_pokemon SET is_main = 1 WHERE individual_id = ?",
            (individual_id,),
        )
        conn.commit()
        return True

    # --- Item Operations ---

    def add_item(
        self,
        item_name: str,
        quantity: int = 1,
        extra_data: Optional[Dict] = None,
        commit: bool = True,
    ) -> bool:
        """
        Adds a new item to the database with metadata discovery from items.csv.
        Use this for the first time an item is introduced (e.g. migration, looting).
        """
        item_id = None
        category_id = None
        cost = None
        fling_power = None
        fling_effect_id = None

        # Look up metadata from items.csv
        if Path(csv_file_items_cost).is_file():
            try:
                with open(csv_file_items_cost, "r", encoding="utf-8") as f:
                    reader = csv.DictReader(f)
                    for r in reader:
                        if r["identifier"] == item_name:
                            item_id = int(r["id"])
                            if r.get("category_id"):
                                category_id = int(r["category_id"])
                            if r.get("cost"):
                                cost = int(r["cost"])
                            if r.get("fling_power"):
                                fling_power = int(r["fling_power"])
                            if r.get("fling_effect_id"):
                                fling_effect_id = int(r["fling_effect_id"])
                            break
            except Exception as e:
                self._log(
                    "error", f"Failed to look up item '{item_name}' in items.csv: {e}"
                )

        return self.save_item(
            item_id,
            item_name,
            quantity,
            extra_data,
            category_id=category_id,
            cost=cost,
            fling_power=fling_power,
            fling_effect_id=fling_effect_id,
            commit=commit,
        )

    def save_item(
        self,
        item_id: Optional[int],
        item_name: str,
        quantity: int,
        extra_data: Optional[Dict] = None,
        category_id: Optional[int] = None,
        cost: Optional[int] = None,
        fling_power: Optional[int] = None,
        fling_effect_id: Optional[int] = None,
        commit: bool = True,
    ) -> bool:
        """
        Low-level upsert for items. Lenient with metadata: if missing, tries to fetch from
        existing DB records but DOES NOT perform CSV lookups.
        """
        conn = self._get_connection()
        # Acquire the writer lock before reading either identity or metadata.
        # A savepoint keeps relocation + upsert atomic without rolling back an
        # existing caller transaction. commit=False still leaves our BEGIN open.
        owns_transaction = not conn.in_transaction
        if owns_transaction:
            conn.execute("BEGIN IMMEDIATE")
        conn.execute("SAVEPOINT ankimon_save_item")
        try:
            if not owns_transaction:
                conn.execute("UPDATE items SET id = id WHERE 0")
            cursor = conn.cursor()

            # Lenient metadata resolution: try to fetch existing metadata from DB if NOT provided
            existing = None
            if item_name:
                cursor.execute(
                    "SELECT id, category_id, cost, fling_power, fling_effect_id FROM items WHERE item_name = ?",
                    (item_name,),
                )
                existing = cursor.fetchone()
                if existing:
                    if item_id is None:
                        item_id = existing["id"]
                    if category_id is None:
                        category_id = existing["category_id"]
                    if cost is None:
                        cost = existing["cost"]
                    if fling_power is None:
                        fling_power = existing["fling_power"]
                    if fling_effect_id is None:
                        fling_effect_id = existing["fling_effect_id"]

            def next_uncatalogued_id() -> int:
                row = cursor.execute("SELECT MIN(id) AS min_id FROM items").fetchone()
                minimum = row["min_id"]
                return -1 if minimum is None or minimum >= 0 else minimum - 1

            if item_id is None:
                # PokeAPI catalogue IDs are positive. Keeping locally-known items in
                # the negative range prevents a later catalogue insert from
                # replacing an automatically numbered row with the same ID.
                item_id = next_uncatalogued_id()
            else:
                # Older databases may already contain an uncatalogued row under a
                # positive SQLite-assigned ID. Relocate it before claiming the
                # catalogue ID; both statements share this transaction.
                occupied = cursor.execute(
                    "SELECT item_name FROM items WHERE id = ? AND item_name <> ?",
                    (item_id, item_name),
                ).fetchone()
                if occupied:
                    cursor.execute(
                        "UPDATE items SET id = ? WHERE id = ?",
                        (next_uncatalogued_id(), item_id),
                    )

            # Ensure type: "TM" for UI filtering if applicable
            if category_id == 37:
                if extra_data is None:
                    extra_data = {}
                if extra_data.get("type") != "TM":
                    extra_data["type"] = "TM"

            obfuscated_data = self._obfuscate(extra_data) if extra_data else None
            cursor.execute(
                """INSERT INTO items
                   (id, item_name, quantity, data, category_id, cost, fling_power, fling_effect_id)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(item_name) DO UPDATE SET
                       id = excluded.id, quantity = excluded.quantity,
                       data = excluded.data, category_id = excluded.category_id,
                       cost = excluded.cost, fling_power = excluded.fling_power,
                       fling_effect_id = excluded.fling_effect_id""",
                (
                    item_id,
                    item_name,
                    quantity,
                    obfuscated_data,
                    category_id,
                    cost,
                    fling_power,
                    fling_effect_id,
                ),
            )
            conn.execute("RELEASE SAVEPOINT ankimon_save_item")
        except Exception:
            conn.execute("ROLLBACK TO SAVEPOINT ankimon_save_item")
            conn.execute("RELEASE SAVEPOINT ankimon_save_item")
            if owns_transaction:
                conn.rollback()
            raise
        if commit:
            conn.commit()
        return True

    def get_item(self, identifier: Any) -> Optional[Dict[str, Any]]:
        """Retrieves an item by name (identifier) or integer ID."""
        if isinstance(identifier, int) or (
            isinstance(identifier, str) and identifier.isdigit()
        ):
            field = "id"
        else:
            field = "item_name"

        cursor = self.execute(
            f"SELECT id, item_name, quantity, data, category_id, cost, fling_power, fling_effect_id FROM items WHERE {field} = ?",
            (identifier,),
        )
        row = cursor.fetchone()
        if row:
            return {
                "id": row["id"],
                "item_name": row["item_name"],
                "quantity": row["quantity"],
                "extra_data": self._deobfuscate(row["data"]) if row["data"] else {},
                "category_id": row["category_id"],
                "cost": row["cost"],
                "fling_power": row["fling_power"],
                "fling_effect_id": row["fling_effect_id"],
            }
        return None

    def get_all_items(self) -> List[Dict[str, Any]]:
        """Retrieves all items."""
        cursor = self.execute(
            "SELECT id, item_name, quantity, data, category_id, cost, fling_power, fling_effect_id FROM items"
        )
        results = []
        for row in cursor.fetchall():
            results.append(
                {
                    "id": row["id"],
                    "item_name": row["item_name"],
                    "quantity": row["quantity"],
                    "extra_data": self._deobfuscate(row["data"]) if row["data"] else {},
                    "category_id": row["category_id"],
                    "cost": row["cost"],
                    "fling_power": row["fling_power"],
                    "fling_effect_id": row["fling_effect_id"],
                }
            )
        return results

    def update_item_quantity(self, item_name: str, delta: int) -> int:
        """Updates item quantity by delta. Returns new quantity."""
        conn = self._get_connection()
        cursor = conn.cursor()

        # Get current quantity
        cursor.execute("SELECT quantity FROM items WHERE item_name = ?", (item_name,))
        row = cursor.fetchone()
        current_qty = row["quantity"] if row else 0
        if current_qty == 0:
            self._log("warning", f"Item '{item_name}' not found in inventory.")
            return 0
        new_qty = current_qty + delta
        if new_qty < 0:
            self._log("warning", f"Item '{item_name}' has insufficient quantity.")
            return current_qty

        if new_qty > 0:
            cursor.execute(
                "UPDATE items SET quantity = ? WHERE item_name = ?",
                (new_qty, item_name),
            )
        else:
            cursor.execute("DELETE FROM items WHERE item_name = ?", (item_name,))

        conn.commit()
        return new_qty

    @staticmethod
    def _spend_item(cursor, item_name: str, count: int = 1) -> bool:
        """Take units inside the caller's transaction. False if there are too few."""
        cursor.execute(
            "UPDATE items SET quantity = quantity - ? "
            "WHERE item_name = ? AND quantity >= ?",
            (count, item_name, count),
        )
        if cursor.rowcount != 1:
            return False
        cursor.execute(
            "DELETE FROM items WHERE item_name = ? AND quantity <= 0",
            (item_name,),
        )
        return True

    def save_ball_miss(self, encounter: Dict[str, Any], *, spend_item: str) -> bool:
        """Record the miss and pay for the ball together."""
        from ..functions.encounter_persistence import ENCOUNTER_KEY

        with self.lease_connection() as conn:
            # Only report a miss once our own transaction has committed.
            if conn.in_transaction or conn._disable_commit:
                raise RuntimeError("Cannot record a throw inside another transaction.")
            with conn, conn.cursor() as cursor:
                if not self._spend_item(cursor, spend_item):
                    return False
                self._write_user_data(cursor, ENCOUNTER_KEY, encounter)
        return True

    def sell_item(self, item_name: str, count: int, price: int) -> Optional[int]:
        """Take units out of the Bag and add ``price`` to the cash together.

        Returns the new cash, or None if there are too few units.
        """
        if count < 1 or price < 1:
            raise ValueError("A sale needs a count and a price.")
        with self.lease_connection() as conn:
            if conn.in_transaction or conn._disable_commit:
                raise RuntimeError("Cannot sell inside another transaction.")
            with conn, conn.cursor() as cursor:
                # This write takes the lock, so nobody can change the cash read below.
                if not self._spend_item(cursor, item_name, count):
                    return None
                row = cursor.execute(
                    "SELECT value FROM config WHERE key = 'trainer.cash'"
                ).fetchone()
                cash = int(row["value"] if row else 0) + price
                cursor.execute(
                    "INSERT OR REPLACE INTO config (key, value) VALUES ('trainer.cash', ?)",
                    (str(cash),),
                )
        return cash

    def consume_item(self, item_name: str, count: int = 1) -> bool:
        """Spend ``count`` units of ``item_name``. Returns whether they were.

        ``update_item_quantity`` cannot answer "did I actually pay for this?":
        it reads the quantity and writes it back in two steps, and its return
        value collapses "the row was gone" and "you just spent your last one"
        into the same 0. A caller that hands out an effect on the strength of
        that -- a heal, a revived fossil -- can hand it out for free.

        The decrement here is one conditional statement, so the row cannot
        change between the check and the write: sqlite reports through
        ``rowcount`` whether the ``quantity >= count`` guard actually matched.
        The follow-up DELETE only tidies an emptied row and is idempotent;
        both share the one transaction below.

        Roll back if the commit fails, mirroring ``ConnectionWrapper.__exit__``.
        A failed commit -- the busy_timeout expiring under write contention,
        a full disk -- does not necessarily end sqlite's transaction, so the
        decrement stays pending on this thread's connection. Nobody is paid:
        ``consume_item`` never returns True, so ``Check_Heal_Item`` refuses the
        heal. But the next unrelated write on the same connection commits, and
        the pending decrement rides along with it -- the potion is gone and the
        HP was never granted, which is precisely the half of the invariant this
        method exists to hold. ``with conn:`` would also roll back, but its
        ``__enter__`` issues an explicit BEGIN (which collides with exactly the
        still-open transaction at issue) and its ``__exit__`` commits the raw
        connection, ignoring the ``_disable_commit`` opt-out that mobile sync's
        bulk resolve relies on. Roll back here instead and re-raise: a lost
        write must not read as success.
        """
        if count <= 0:
            self._log("warning", f"Refusing to consume {count} of '{item_name}'.")
            return False

        conn = self._get_connection()
        cursor = conn.cursor()
        try:
            consumed = self._spend_item(cursor, item_name, count)
            conn.commit()
        except Exception:
            try:
                conn.rollback()
            except Exception:
                # Nothing better to do: the original failure is the one the
                # caller needs, and a connection too broken to roll back has
                # no pending decrement anybody can accidentally commit.
                pass
            raise
        if not consumed:
            self._log(
                "warning",
                f"Item '{item_name}' could not be consumed: fewer than {count} in inventory.",
            )
        return consumed

    def consume_item_and_save_main_pokemon(
        self,
        item_name: Optional[str],
        pokemon_data: Dict[str, Any],
        *,
        expected_pokemon_data: Optional[Dict[str, Any]] = None,
        expected_db_identity: Optional[tuple] = None,
        return_held_item: Optional[Dict[str, Any]] = None,
    ) -> bool:
        """Spend one item and update the existing main Pokemon atomically.

        This operation owns its transaction: it refuses a caller's pending
        transaction or bulk-commit scope rather than committing unrelated work
        or reporting success before the item and Pokemon are durable. It only
        updates data for the still-current individual, so a stale item window
        cannot recreate a deleted Pokemon or switch the main selection.
        When supplied, the expected persisted record must still match after
        acquiring the writer lock; a concurrent reward/edit is never overwritten.
        A held-item swap also returns the old item to the bag in this transaction.
        Without an ``item_name`` it only does that: the Pokemon gives its item back.
        """
        if item_name is None:
            if return_held_item is None:
                return False
        elif not isinstance(item_name, str) or not item_name:
            return False
        if not isinstance(pokemon_data, dict):
            return False
        pokemon_data = self._canonicalize_pokemon_hp(pokemon_data)
        individual_id = pokemon_data.get("individual_id")
        if not isinstance(individual_id, str) or not individual_id:
            return False
        if expected_pokemon_data is not None and (
            not isinstance(expected_pokemon_data, dict)
            or expected_pokemon_data.get("individual_id") != individual_id
        ):
            return False
        # Serialization can fail; do it before acquiring a lock or charging.
        obfuscated_data = self._obfuscate(pokemon_data)

        with self.lease_connection() as conn:
            # A confirmed item action can outlive a save switch or restore.
            # The lease pins this generation through the inventory and Pokémon writes.
            if (
                expected_db_identity is not None
                and self.identity_token() != expected_db_identity
            ):
                return False
            if conn.in_transaction or conn._disable_commit:
                self._log(
                    "warning",
                    "Cannot use an item inside an existing database transaction.",
                )
                return False
            began_transaction = False
            try:
                with conn.cursor() as cursor:
                    # Keep main selection and stock fixed until the one commit.
                    # Raw cursor statements cannot auto-retry on a different
                    # connection halfway through this transaction.
                    cursor.execute("BEGIN IMMEDIATE")
                    began_transaction = True
                    cursor.execute(
                        "SELECT data FROM captured_pokemon "
                        "WHERE individual_id = ? AND is_main = 1",
                        (individual_id,),
                    )
                    current = cursor.fetchone()
                    current_data = (
                        self._canonicalize_pokemon_hp(self._deobfuscate(current[0]))
                        if current is not None
                        else None
                    )
                    if current is None or (
                        expected_pokemon_data is not None
                        and current_data != expected_pokemon_data
                    ):
                        conn.rollback()
                        return False
                    if return_held_item is not None and (
                        not current_data.get("held_item")
                        or current_data["held_item"]
                        != return_held_item.get("item_name")
                        or pokemon_data.get("held_item") != item_name
                        or current_data["held_item"] == item_name
                    ):
                        conn.rollback()
                        return False
                    if item_name is not None:
                        cursor.execute(
                            "UPDATE items SET quantity = quantity - 1 "
                            "WHERE item_name = ? AND quantity >= 1",
                            (item_name,),
                        )
                        if cursor.rowcount != 1:
                            conn.rollback()
                            return False
                        cursor.execute(
                            "DELETE FROM items WHERE item_name = ? AND quantity = 0",
                            (item_name,),
                        )
                    if return_held_item is not None:
                        self._restore_item_units(cursor, return_held_item, 1)
                    old_id = self._coerce_pokedex_id(current_data.get("id"))
                    new_id = self._coerce_pokedex_id(pokemon_data.get("id"))
                    cursor.execute(
                        "UPDATE captured_pokemon SET data = ? "
                        "WHERE individual_id = ? AND is_main = 1",
                        (obfuscated_data, individual_id),
                    )
                    if cursor.rowcount != 1:
                        conn.rollback()
                        return False
                    pre_pop_seq = self._current_owned_ids_populate_seq()
                    conn.commit()
            except Exception:
                if began_transaction:
                    try:
                        conn.rollback()
                    except Exception:
                        # Closing SQLite also discards a failed transaction.
                        # Our lease defers the close until this operation exits.
                        conn.close()
                raise
        self._apply_owned_id_change(
            old_id,
            new_id,
            committed=True,
            conn=conn,
            pre_pop_seq=pre_pop_seq,
        )
        return True

    def _restore_item_units(self, cursor, item, count):
        """Return units under the caller's writer lock, preserving existing metadata."""
        cursor.execute(
            "UPDATE items SET quantity = quantity + ? WHERE item_name = ?",
            (count, item["item_name"]),
        )
        if cursor.rowcount == 0:
            self.save_item(
                item.get("id"),
                item["item_name"],
                count,
                extra_data=item.get("extra_data"),
                category_id=item.get("category_id"),
                cost=item.get("cost"),
                fling_power=item.get("fling_power"),
                fling_effect_id=item.get("fling_effect_id"),
                commit=False,
            )

    def refund_item(self, item: Dict[str, Any], count: int = 1) -> None:
        """Return spent units, retaining metadata if consumption deleted the row.

        ``item`` is the record read before consumption. Increment the live stock
        under SQLite's writer lock so a concurrent inventory change is retained.
        Recreate a missing row through ``save_item`` for its ID collision handling.
        """
        if not isinstance(count, int) or count <= 0:
            raise ValueError("An item refund must have a positive integer count")
        conn = self._get_connection()
        try:
            with conn.cursor() as cursor:
                self._restore_item_units(cursor, item, count)
            conn.commit()
        except Exception:
            conn.rollback()
            raise

    # --- Badge Operations ---

    def save_badge(self, badge_id: str, badge_data: Dict[str, Any]):
        """Saves or updates a badge."""
        achieved = badge_data.get("achieved", "false")
        conn = self._get_connection()
        with conn.cursor() as cursor:
            cursor.execute(
                "INSERT OR REPLACE INTO badges (badge_id, achieved) VALUES (?, ?)",
                (badge_id, achieved),
            )
        conn.commit()
        return True

    def get_badge(self, badge_id: str) -> Optional[Dict[str, Any]]:
        """Retrieves a badge by ID."""
        cursor = self.execute("SELECT * FROM badges WHERE badge_id = ?", (badge_id,))
        row = cursor.fetchone()
        if row:
            return {"badge_id": row["badge_id"], "achieved": row["achieved"]}
        return None

    def get_all_badges(self) -> List[Dict[str, Any]]:
        """Retrieves all badges."""
        cursor = self.execute("SELECT badge_id, achieved FROM badges")
        results = []
        for row in cursor.fetchall():
            badge = {"badge_id": row["badge_id"], "achieved": row["achieved"]}
            results.append(badge)
        return results

    # --- Team Operations ---

    def save_team(self, team_list: List[Dict[str, Any]], *, commit: bool = True):
        """Replace the team; commit=False lets a caller include it in a transaction."""
        conn = self._get_connection()
        cursor = conn.cursor()

        try:
            # clear existing team
            cursor.execute("DELETE FROM team")

            for i, member in enumerate(team_list):
                individual_id = member.get("individual_id")
                if individual_id:
                    cursor.execute(
                        "INSERT INTO team (slot_position, individual_id) VALUES (?, ?)",
                        (i + 1, individual_id),
                    )
            if commit:
                conn.commit()
        except Exception:
            # A team left half written would be saved by the next unrelated commit.
            if commit:
                conn.rollback()
            raise
        return True

    def get_team(self, *, with_locked: bool = False) -> List[Dict[str, Any]]:
        """Retrieves the current team as a list of dicts with individual_id.

        Leaves out a Pokemon that the player can't use yet. The trainer level can fall when
        mobile battles are undone, and an older Ankimon lets every Pokemon join. To save the
        team again, ask for it with_locked, or such a Pokemon loses its place.
        """
        cursor = self.execute(
            f"""
            SELECT individual_id, json_extract(data, '$.{UNLOCK_LEVEL}') AS {UNLOCK_LEVEL}
            FROM team LEFT JOIN captured_pokemon USING (individual_id)
            ORDER BY slot_position ASC
            """
        )
        results = []
        for row in cursor.fetchall():
            if not with_locked and why_locked({UNLOCK_LEVEL: row[UNLOCK_LEVEL]}, self):
                continue
            results.append({"individual_id": row["individual_id"]})
        return results

    # --- Pokemon History Operations ---

    def add_to_history(self, pokemon_data: Dict[str, Any]):
        """Adds a released pokemon to history."""
        # Ensure individual_id exists to avoid duplicates if possible, or just generate one
        individual_id = pokemon_data.get("individual_id") or str(uuid.uuid4())

        obfuscated_data = self._obfuscate(pokemon_data)
        conn = self._get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute(
                "INSERT INTO pokemon_history (individual_id, data) VALUES (?, ?)",
                (individual_id, obfuscated_data),
            )
            conn.commit()
            return True
        except sqlite3.IntegrityError:
            self._log("warning", f"Pokemon {individual_id} already in history.")
            return False

    def get_history(self) -> List[Dict[str, Any]]:
        """Retrieves all released pokemon history."""
        cursor = self.execute("SELECT data FROM pokemon_history")
        results = []
        for row in cursor.fetchall():
            data = self._deobfuscate(row["data"])
            if data:
                results.append(data)
        return results

    # --- User Data Operations ---

    @staticmethod
    def _write_user_data(cursor, key: str, value: Any):
        """Write one user data pair inside the caller's transaction."""
        # Store as simple string if possible, or JSON string for complex objects
        str_value = (
            json.dumps(value) if isinstance(value, (dict, list, bool)) else str(value)
        )
        cursor.execute(
            "INSERT OR REPLACE INTO user_data (key, value) VALUES (?, ?)",
            (key, str_value),
        )

    def set_user_data(self, key: str, value: Any):
        """Sets a user data key-value pair."""
        conn = self._get_connection()
        cursor = conn.cursor()
        self._write_user_data(cursor, key, value)
        conn.commit()
        return True

    @staticmethod
    def _write_monthly_challenge_state(cursor, challenge_id, status):
        """Write both metadata keys inside the caller's transaction."""
        cursor.executemany(
            "INSERT OR REPLACE INTO user_data (key, value) VALUES (?, ?)",
            (
                ("monthly_challenge_id", str(challenge_id)),
                ("monthly_challenge", str(status)),
            ),
        )

    def set_monthly_challenge_state(self, challenge_id: str, status: int):
        """Persist the monthly challenge id and status in one transaction."""
        if status not in (0, 1, 2):
            raise ValueError("Monthly challenge status must be 0, 1, or 2")
        conn = self._get_connection()
        cursor = conn.cursor()
        try:
            self._write_monthly_challenge_state(cursor, challenge_id, status)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        return True

    def reject_monthly_challenge(self, challenge_id: str) -> bool:
        """Remove a non-main challenge Pokemon and record rejection atomically.

        The active companion and the final collection member cannot be
        rejected. No row, team slot, or monthly decision is changed when
        either guard fails. Any existing collection without a main Pokemon
        still receives a replacement after a permitted non-main deletion.

        Returns False if the row is already gone, without changing the
        monthly state. Raises ValueError with an actionable message when
        rejecting would remove the main or last Pokemon.
        """
        individual_id = str(challenge_id)
        conn = self._get_connection()
        cursor = conn.cursor()
        try:
            # Lock out another writer before checking the row and collection.
            if conn.in_transaction:
                cursor.execute("UPDATE captured_pokemon SET is_main = is_main WHERE 0")
            else:
                cursor.execute("BEGIN IMMEDIATE")
            cursor.execute(
                "SELECT is_main FROM captured_pokemon WHERE individual_id = ?",
                (individual_id,),
            )
            row = cursor.fetchone()
            if row is None:
                conn.rollback()
                return False
            if row["is_main"]:
                raise ValueError(
                    "You cannot reject your main Pokémon. "
                    "Choose another main Pokémon first."
                )
            cursor.execute(
                "SELECT 1 FROM captured_pokemon WHERE individual_id != ? LIMIT 1",
                (individual_id,),
            )
            if cursor.fetchone() is None:
                raise ValueError(
                    "You cannot reject your last Pokémon. Catch another Pokémon first."
                )
            cursor.execute(
                "DELETE FROM captured_pokemon WHERE individual_id = ?",
                (individual_id,),
            )
            if cursor.rowcount == 0:
                conn.rollback()
                return False

            cursor.execute(
                "DELETE FROM team WHERE individual_id = ?",
                (individual_id,),
            )
            self._write_monthly_challenge_state(cursor, individual_id, 2)

            cursor.execute("SELECT 1 FROM captured_pokemon WHERE is_main = 1 LIMIT 1")
            if cursor.fetchone() is None:
                self._choose_main(conn)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
        self._clear_reviewer_ownership_cache()
        return True

    def get_user_data(self, key: str, default: Any = None) -> Any:
        """Retrieves user data by key."""
        cursor = self.execute("SELECT value FROM user_data WHERE key = ?", (key,))
        row = cursor.fetchone()
        if row:
            val = row["value"]
            # Try to parse as JSON, fallback to string
            try:
                return json.loads(val)
            except:
                return val
        return default

    @staticmethod
    def _coerce_pokedex_id_list(raw: Any) -> List[int]:
        """Normalises a stored pokedex id list to plain ints.

        Legacy stores (and hand-edited/corrupt data) can hold string ids such as
        ``"25"`` alongside ints, or entries that are not ids at all. Without
        normalising, ``25 not in ["25"]`` is True (so the id is appended a
        second time) and the resulting mixed set breaks both the Ankidex's
        ``seen - caught`` subtraction and profile_data's ``search_pokedex_by_id``
        lookup. Unhashable/garbage entries are dropped rather than allowed to
        raise out of the getters.
        """
        if not isinstance(raw, list):
            return []
        ids: List[int] = []
        for entry in raw:
            if isinstance(entry, bool):
                continue
            try:
                ids.append(int(entry))
            except (TypeError, ValueError, OverflowError):
                continue
        return ids

    def _append_pokedex_ids(
        self, additions: Dict[str, Iterable[Any]]
    ) -> Dict[str, int]:
        """Append ids to the pokedex ``user_data`` lists in ONE transaction.

        ``additions`` maps ``"pokedex_caught"`` / ``"pokedex_seen"`` to the ids
        to record. Every key is read, merged and rewritten on the same
        connection and committed exactly once, so the two lists cannot diverge:
        either both land or neither does. Driving them through two
        ``set_user_data`` calls instead (a commit each) can persist a caught id
        whose matching seen id was lost to whatever failed in between — a disk
        error, the busy-timeout expiring under write contention, or the process
        going away — leaving the Ankidex with a species it counts as caught but
        never saw, and no way to tell that happened.

        The commit goes through the ConnectionWrapper rather than the raw
        sqlite3 handle so a bulk mobile "Resolve All" (which sets
        ``_disable_commit`` and holds one long write transaction) still folds
        these writes into its outer transaction and rolls them back with it.

        Callers must hold ``self._pokedex_lock``. Returns the number of ids
        newly added per key.
        """
        conn = self._get_connection()
        pending: List[tuple] = []
        added: Dict[str, int] = {}

        for key, ids in additions.items():
            # De-duplicated on the way out as well as in: a list that a legacy
            # write left holding "25" alongside 25 is stored back normalised
            # once we have a reason to rewrite it.
            known: set = set()
            stored: List[int] = []
            for pokemon_id in self._coerce_pokedex_id_list(self.get_user_data(key, [])):
                if pokemon_id not in known:
                    known.add(pokemon_id)
                    stored.append(pokemon_id)

            new_ids: List[int] = []
            for raw_id in ids:
                try:
                    pokemon_id = int(raw_id)
                except (TypeError, ValueError):
                    continue
                if pokemon_id not in known:
                    known.add(pokemon_id)
                    new_ids.append(pokemon_id)

            added[key] = len(new_ids)
            if new_ids:
                pending.append((key, json.dumps(stored + new_ids)))

        if pending:
            with conn.cursor() as cursor:
                cursor.executemany(
                    "INSERT OR REPLACE INTO user_data (key, value) VALUES (?, ?)",
                    pending,
                )
            conn.commit()
        return added

    def mark_as_caught(self, pokemon_id: int):
        """Marks a pokemon as caught (and seen) in the pokedex history.

        Raises if the write fails — callers on a save path swallow and log that,
        but the failure must be visible rather than reported as a success.
        """
        try:
            pokemon_id = int(pokemon_id)
        except (TypeError, ValueError):
            self._log("warning", f"Ignoring non-numeric pokedex id: {pokemon_id!r}")
            return

        # Both lists are rewritten wholesale, so hold the lock across the whole
        # read-modify-write (save_pokemon also runs on the mobile-sync thread).
        # Catching implies seeing, so both are recorded in the same transaction.
        with self._pokedex_lock:
            self._append_pokedex_ids(
                {"pokedex_caught": (pokemon_id,), "pokedex_seen": (pokemon_id,)}
            )

    def _reconcile_pokedex_history_safely(self):
        """``_reconcile_pokedex_history`` that can never stop the DB from opening."""
        try:
            self._reconcile_pokedex_history()
        except Exception as e:
            self._log("error", f"Failed to reconcile pokedex history: {e}")

    def _reconcile_pokedex_history(self):
        """Heal the caught/seen lists from the Pokemon the DB still knows about.

        ``mark_as_caught`` is best-effort at every call site — ``save_pokemon``
        and the evolution window log a failure and carry on rather than fail the
        catch — so one locked or failed write would otherwise drop a species
        from the Ankidex permanently once its ``captured_pokemon`` row is
        overwritten by an evolution. This idempotent startup sweep re-derives
        the lists from the rows that are still authoritative (every owned
        Pokemon, plus every released one in ``pokemon_history``), so a missed
        mark heals on the next launch instead of becoming silent data loss.

        It doubles as the backfill for databases written before the caught list
        existed: those start empty, and without this the list only ever covers
        Pokemon saved after the upgrade.
        """
        ids: set = set()

        try:
            cursor = self.execute(
                "SELECT DISTINCT pokedex_id FROM captured_pokemon "
                "WHERE pokedex_id IS NOT NULL"
            )
            ids.update(
                self._coerce_pokedex_id_list([row[0] for row in cursor.fetchall()])
            )
        except Exception as e:
            self._log(
                "warning", f"Pokedex reconcile: could not read captured_pokemon: {e}"
            )

        # Released Pokemon: still caught for Pokedex purposes. Wrapped separately
        # so an older DB without pokemon_history still reconciles the owned rows.
        try:
            cursor = self.execute(
                "SELECT DISTINCT json_extract(data, '$.id') FROM pokemon_history"
            )
            ids.update(
                self._coerce_pokedex_id_list([row[0] for row in cursor.fetchall()])
            )
        except Exception as e:
            self._log(
                "warning", f"Pokedex reconcile: could not read pokemon_history: {e}"
            )

        if not ids:
            return

        sorted_ids = sorted(ids)
        with self._pokedex_lock:
            added = self._append_pokedex_ids(
                {"pokedex_caught": sorted_ids, "pokedex_seen": sorted_ids}
            )
        if any(added.values()):
            self._log(
                "info",
                "Pokedex history reconciled from stored Pokemon: "
                f"+{added.get('pokedex_caught', 0)} caught, "
                f"+{added.get('pokedex_seen', 0)} seen.",
            )

    def get_caught_ids(self) -> set[int]:
        """Returns a set of all pokemon IDs explicitly marked as caught."""
        return set(
            self._coerce_pokedex_id_list(self.get_user_data("pokedex_caught", []))
        )

    def get_seen_ids(self) -> set[int]:
        """Returns a set of all pokemon IDs marked as seen."""
        return set(self._coerce_pokedex_id_list(self.get_user_data("pokedex_seen", [])))

    def get_all_user_data(self) -> Dict[str, Any]:
        """Retrieves all user data as a dictionary."""
        cursor = self.execute("SELECT key, value FROM user_data")
        result = {}
        for row in cursor.fetchall():
            key = row["key"]
            val = row["value"]
            try:
                result[key] = json.loads(val)
            except:
                result[key] = val
        return result

    def migrate_user_data_to_config(self, key_map: Dict[str, str]) -> Dict[str, str]:
        """Move legacy ``user_data`` values into empty config keys atomically.

        Existing config values always win. Legacy rows are retired only in the
        same transaction that persists any missing replacements, so a failed
        config write cannot destroy the user's original value.
        """
        migrated: Dict[str, str] = {}
        conn = self._get_connection()
        with conn:
            with conn.cursor() as cursor:
                for legacy_key, config_key in key_map.items():
                    cursor.execute(
                        "SELECT value FROM user_data WHERE key = ?", (legacy_key,)
                    )
                    legacy_row = cursor.fetchone()
                    legacy_value = (
                        ""
                        if legacy_row is None or legacy_row["value"] is None
                        else str(legacy_row["value"])
                    )

                    cursor.execute(
                        "SELECT value FROM config WHERE key = ?", (config_key,)
                    )
                    config_row = cursor.fetchone()
                    config_value = (
                        ""
                        if config_row is None or config_row["value"] is None
                        else str(config_row["value"])
                    )

                    if not config_value and legacy_value:
                        cursor.execute(
                            "INSERT OR REPLACE INTO config (key, value) VALUES (?, ?)",
                            (config_key, legacy_value),
                        )
                        config_value = legacy_value
                        migrated[config_key] = legacy_value

                    if legacy_value and config_value:
                        cursor.execute(
                            "DELETE FROM user_data WHERE key = ?", (legacy_key,)
                        )

        return migrated

    # --- Config Operations (replaces config.obf) ---

    def get_config_value(self, key: str, default: Any = None) -> Any:
        """Retrieves a config value by key."""
        cursor = self.execute("SELECT value FROM config WHERE key = ?", (key,))
        row = cursor.fetchone()
        if row:
            val = row["value"]
            # Try to parse as JSON, fallback to string
            try:
                return json.loads(val)
            except (json.JSONDecodeError, TypeError):
                from .settings import DEFAULT_CONFIG

                # Legacy Python boolean spellings only apply to boolean settings.
                if isinstance(DEFAULT_CONFIG.get(key), bool) and isinstance(val, str):
                    if val.lower() == "true":
                        return True
                    elif val.lower() == "false":
                        return False
                return val
        return default

    def get_all_config(self) -> Dict[str, Any]:
        """Retrieves all config settings as a dictionary."""
        # As bytes, so that one damaged value does not make all the others unreadable.
        cursor = self.execute("SELECT key, CAST(value AS BLOB) AS value FROM config")
        result = {}
        for row in cursor.fetchall():
            key = row["key"]
            val = row["value"]
            if val is not None:
                val = val.decode("utf-8", "replace")
            try:
                result[key] = json.loads(val)
            except (json.JSONDecodeError, TypeError):
                from .settings import DEFAULT_CONFIG

                if isinstance(DEFAULT_CONFIG.get(key), bool) and isinstance(val, str):
                    if val.lower() == "true":
                        result[key] = True
                    elif val.lower() == "false":
                        result[key] = False
                    else:
                        result[key] = val
                else:
                    result[key] = val
        return result

    def save_all_config(self, config_dict: Dict[str, Any]):
        """Saves all config settings from a dictionary."""
        conn = self._get_connection()
        cursor = conn.cursor()
        for key, value in config_dict.items():
            if isinstance(value, bool):
                str_value = "true" if value else "false"
            else:
                str_value = (
                    json.dumps(value) if isinstance(value, (dict, list)) else str(value)
                )
            cursor.execute(
                "INSERT OR REPLACE INTO config (key, value) VALUES (?, ?)",
                (key, str_value),
            )
        conn.commit()
        return True

    def set_config_value(self, key: str, value: Any) -> bool:
        """Upsert a SINGLE config key (incremental). Avoids rewriting all ~60 config
        rows on every Settings.set — the battle loop awards cash per review, so the
        old save_all_config path rewrote the whole table dozens of times per battle."""
        if isinstance(value, bool):
            str_value = "true" if value else "false"
        else:
            str_value = (
                json.dumps(value) if isinstance(value, (dict, list)) else str(value)
            )
        conn = self._get_connection()
        conn.execute(
            "INSERT OR REPLACE INTO config (key, value) VALUES (?, ?)",
            (key, str_value),
        )
        conn.commit()
        return True

    def delete_config_value(self, key: str) -> bool:
        """Removes a single config key. Settings migrations need this:
        save_all_config only upserts, so a renamed key's old row would otherwise
        outlive every save and be read back on the next load."""
        conn = self._get_connection()
        conn.execute("DELETE FROM config WHERE key = ?", (key,))
        conn.commit()
        return True

    def has_config(self) -> bool:
        """Checks if config data exists in the database."""
        cursor = self.execute("SELECT COUNT(*) FROM config")
        return cursor.fetchone()[0] > 0

    def get_stats(self) -> Dict[str, int]:
        """Returns a summary of database contents for synchronization/backup comparison."""
        conn = self._get_connection()
        cursor = conn.cursor()

        stats = {}

        # Count pokemon
        cursor.execute("SELECT COUNT(*) as count FROM captured_pokemon")
        stats["pokemon"] = cursor.fetchone()["count"]

        # Count items
        cursor.execute("SELECT COUNT(*) as count FROM items")
        stats["items"] = cursor.fetchone()["count"]

        # Count history
        cursor.execute("SELECT COUNT(*) as count FROM pokemon_history")
        stats["history"] = cursor.fetchone()["count"]

        # Count badges
        cursor.execute("SELECT COUNT(*) as count FROM badges")
        stats["badges"] = cursor.fetchone()["count"]

        return stats

    # --- Migration from JSON Files ---

    def migrate_from_json(
        self,
        mypokemon_path: Path,
        mainpokemon_path: Path,
        items_path: Path,
        badges_path: Path,
        team_path: Path = None,
        history_path: Path = None,
        data_path: Path = None,
        rate_path: Path = None,
        *,
        progress=None,
        cancelled=None,
    ) -> Dict[str, Any]:
        """Import legacy saves through the same verified path as the upgrade dialog.

        Optional callbacks report ``progress(percent, message)`` and cancellation.
        The result contains counts plus ``errors``/``cancelled`` on an incomplete
        import. Only a verified import sets the migration completion markers.
        """
        from .legacy_migration import LegacyMigration

        return LegacyMigration(
            self,
            {
                "mypokemon": mypokemon_path,
                "mainpokemon": mainpokemon_path,
                "items": items_path,
                "badges": badges_path,
                "team": team_path,
                "history": history_path,
                "data": data_path,
                "rate": rate_path,
            },
            progress=progress,
            cancelled=cancelled,
        ).run()

    # --- Utility ---

    def is_migrated(self) -> bool:
        """Checks if ALL JSON data (Phase 1 & 2) has been migrated to the database."""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT value FROM metadata WHERE key = 'migrated_phase2'")
        row = cursor.fetchone()
        return row is not None and row["value"] == "true"

    def is_migrated_phase1(self) -> bool:
        """Checks if Phase 1 data (pokemon, items, badges) has been migrated."""
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT value FROM metadata WHERE key = 'migrated'")
        row = cursor.fetchone()
        return row is not None and row["value"] == "true"

    # --- Mobile Sync Operations ---
    # Deferred F25 leaf accessors for the mobile-review sync engine (F14/F29).
    # The pending_mobile_battles + mobile_battle_history tables already ship in
    # the base schema (empty/idempotent); these methods are the leaf's read/write
    # surface and were held back until the mobile engine landed.

    def get_mobile_watermark(self) -> int:
        """Return stored watermark (ms). Returns 0 if not set (first-ever run)."""
        row = self.execute(
            "SELECT value FROM metadata WHERE key = 'mobile_revlog_watermark'"
        ).fetchone()
        if row:
            return int(row[0])
        if self.is_migrated():
            # ``force=True`` is load-bearing, not an optimisation: the
            # force=False path of ``set_mobile_watermark`` calls back into
            # this getter to clamp monotonically, which would recurse forever.
            import time

            now_ms = int(time.time() * 1000)
            self.set_mobile_watermark(now_ms, force=True)
            return now_ms
        return 0

    def set_mobile_watermark(self, watermark_ms: int, *, force: bool = False) -> None:
        # Monotonic by default: the watermark must never move backwards. A
        # regression would re-expose already-processed reviews as "new" mobile
        # battles on the next sync (double XP / phantom battles), so clamp to the
        # current value. ``force=True`` is the escape hatch for an intentional
        # reset (e.g. a future "reprocess mobile reviews" tool).
        watermark_ms = int(watermark_ms)
        if not force:
            watermark_ms = max(watermark_ms, self.get_mobile_watermark())
        with self._get_connection():
            self._get_connection().execute(
                "INSERT OR REPLACE INTO metadata (key, value) VALUES ('mobile_revlog_watermark', ?)",
                (str(watermark_ms),),
            )
            # Any desktop-processed id at or below the watermark is already
            # excluded by the `id > watermark` detection filter, so the explicit
            # record is redundant — prune it to keep the table bounded.
            try:
                self._get_connection().execute(
                    "DELETE FROM desktop_processed_reviews WHERE revlog_id <= ?",
                    (int(watermark_ms),),
                )
            except Exception:
                pass

    def next_update_animations(
        self, animations: dict[str, tuple[str, ...]], openings: dict[str, str]
    ) -> dict[str, str]:
        """The animation to show next in every section of the updater.

        ``animations`` names the sections that each one may play in, the one it was
        made for first, and ``openings`` the one that a section starts with. No other
        section shows that one before. After it, those that have never played come
        first, at random, the section's own before its guests. Then it is the one
        whose last turn is the longest ago, no matter in which section it was.
        """
        with self._get_connection() as conn:
            conn.executemany(
                """INSERT INTO update_animations (name, section) VALUES (?, ?)
                   ON CONFLICT (name) DO UPDATE SET section = excluded.section
                   WHERE section != excluded.section""",
                [(name, " ".join(places)) for name, places in animations.items()],
            )
        rows = self.execute(
            """SELECT name, last_used FROM update_animations
               ORDER BY last_used IS NOT NULL, last_used, RANDOM()"""
        ).fetchall()
        upcoming = {}
        for section in {place for places in animations.values() for place in places}:
            opening = openings.get(section)
            kept = set(openings.values()) - {opening}
            mine = [
                row
                for row in rows
                if section in animations.get(row["name"], ())
                and not (row["name"] in kept and row["last_used"] is None)
            ]
            fresh = [row["name"] for row in mine if row["last_used"] is None]
            own = [name for name in fresh if animations[name][0] == section]
            upcoming[section] = (
                opening if opening in fresh else [*own, *fresh, mine[0]["name"]][0]
            )
        return upcoming

    def record_update_animation(self, name: str) -> None:
        """Count a turn. The time only moves forward, even if the clock doesn't."""
        with self._get_connection() as conn:
            conn.execute(
                """UPDATE update_animations SET times_used = times_used + 1,
                       last_used = MAX(?, 1 + (
                           SELECT COALESCE(MAX(last_used), 0) FROM update_animations))
                   WHERE name = ?""",
                (int(time.time()), name),
            )

    def record_desktop_processed_review(
        self, revlog_id: int, card_id: Optional[int] = None
    ) -> None:
        """Durably record a revlog id Ankimon handled on desktop, so a mid-session
        restart can't re-expose it as a mobile review on the next sync."""
        if not revlog_id:
            return
        with self._get_connection():
            self._get_connection().execute(
                "INSERT OR IGNORE INTO desktop_processed_reviews (revlog_id, card_id) VALUES (?, ?)",
                (int(revlog_id), card_id),
            )

    def get_desktop_processed_revlog_ids(self) -> set:
        """Return the durably-recorded desktop-processed revlog ids."""
        try:
            rows = self.execute(
                "SELECT revlog_id FROM desktop_processed_reviews"
            ).fetchall()
            return {int(r[0]) for r in rows}
        except Exception:
            return set()

    def clear_desktop_processed_reviews(self) -> None:
        with self._get_connection():
            self._get_connection().execute("DELETE FROM desktop_processed_reviews")

    def queue_mobile_battles(self, reviews: list[dict]) -> int:
        """Insert mobile reviews into pending queue. Returns count inserted (skips duplicates)."""
        import time

        now = int(time.time() * 1000)
        inserted = 0
        conn = self._get_connection()
        with conn:
            for r in reviews:
                cursor = conn.execute(
                    """INSERT OR IGNORE INTO pending_mobile_battles
                       (revlog_id, card_id, ease, review_time, review_type, queued_at)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (r["id"], r["cid"], r["ease"], r["time"], r["type"], now),
                )
                inserted += cursor.rowcount
        return inserted

    def queue_mobile_moves(self, pokemon, moves):
        """Join the reward transaction so a level and its choices commit together."""
        self._get_connection().executemany(
            """INSERT INTO pending_mobile_moves (individual_id, pokemon_id, move)
               VALUES (?, ?, ?) ON CONFLICT (individual_id, pokemon_id, move) DO NOTHING""",
            [(pokemon["individual_id"], str(pokemon["id"]), move) for move in moves],
        )

    @contextlib.contextmanager
    def mobile_move_connection(self):
        """Bound GUI reads and writes in case a paused replay holds the save."""
        with self.lease_connection() as conn:
            timeout = conn.execute("PRAGMA busy_timeout").fetchone()[0]
            try:
                conn.execute(f"PRAGMA busy_timeout={min(timeout, 100)}")
                yield conn
            finally:
                conn.execute(f"PRAGMA busy_timeout={timeout}")

    def has_pending_mobile_moves(self):
        """Avoid scheduling an idle callback for a replay with no choices."""
        with self.mobile_move_connection() as conn:
            return (
                conn.execute("SELECT 1 FROM pending_mobile_moves LIMIT 1").fetchone()
                is not None
            )

    def get_pending_mobile_moves(self):
        """Return a snapshot in level-up order, without holding a cursor over a dialog."""
        with self.mobile_move_connection() as conn:
            return conn.execute(
                "SELECT id, individual_id, pokemon_id, move FROM pending_mobile_moves ORDER BY id"
            ).fetchall()

    def settle_mobile_moves(
        self, rows, pokemon, attacks, *, expected_db_identity, automatic=False
    ):
        """Consume exactly the offered choices together with any moveset change.

        None for attacks means the offers were declined or no longer apply.
        A stale moveset returns False and leaves the offers for another pass.
        """
        from ..functions.mobile_undo import include_move_choice

        with self.mobile_move_connection() as conn:
            if (
                self.identity_token() != expected_db_identity
                or conn.in_transaction
                or conn._disable_commit
            ):
                return False
            with conn, include_move_choice(conn, rows):
                if attacks is not None:
                    updated = self.update_pokemon_attacks(
                        rows[0]["individual_id"],
                        pokemon,
                        attacks,
                        expected_db_identity=expected_db_identity,
                        automatic=automatic,
                    )
                    if updated is None:
                        return False
                deleted = conn.executemany(
                    "DELETE FROM pending_mobile_moves WHERE id = ?",
                    [(row["id"],) for row in rows],
                )
                if deleted.rowcount != len(rows):
                    raise RuntimeError("Pending mobile moves changed during selection")
        return True

    def get_pending_mobile_count(self) -> int:
        return self.execute(
            "SELECT COUNT(*) FROM pending_mobile_battles WHERE resolved = 0"
        ).fetchone()[0]

    def get_next_pending_mobile_batch(self, limit: int = 1) -> list[dict]:
        """Return next N unresolved battles, oldest-first (lowest revlog_id first)."""
        rows = self.execute(
            """SELECT id, revlog_id, card_id, ease, review_time, review_type
               FROM pending_mobile_battles
               WHERE resolved = 0
               ORDER BY revlog_id ASC
               LIMIT ?""",
            (limit,),
        ).fetchall()
        keys = [
            "queue_id",
            "revlog_id",
            "card_id",
            "ease",
            "review_time",
            "review_type",
        ]
        return [dict(zip(keys, r)) for r in rows]

    def mark_mobile_battle_resolved(self, queue_id: int) -> None:
        import time

        now = int(time.time() * 1000)
        cursor = self.execute(
            "SELECT revlog_id FROM pending_mobile_battles WHERE id = ?", (queue_id,)
        )
        row = cursor.fetchone()
        revlog_id = row[0] if row else None

        with self._get_connection():
            updated = self._get_connection().execute(
                "UPDATE pending_mobile_battles SET resolved=1, resolved_at=? WHERE id=? AND resolved=0",
                (now, queue_id),
            )
            if updated.rowcount != 1:
                raise ValueError("This mobile review is no longer pending.")

        if revlog_id:
            if self._deferred_mirror_revlog_ids is not None:
                # Inside a bulk "Resolve All" transaction: defer the mirror sync so
                # it doesn't commit resolved=1 on the other DB before (or despite) a
                # rollback of the primary transaction.
                self._deferred_mirror_revlog_ids.append(revlog_id)
            else:
                self.sync_resolutions_to_other_db([revlog_id], now)

    def begin_deferred_mirror_sync(self) -> None:
        """Start collecting mirror-DB resolutions instead of syncing them
        immediately. Call before a bulk 'Resolve All' transaction."""
        self._deferred_mirror_revlog_ids = []

    def flush_deferred_mirror_sync(self) -> None:
        """Sync all deferred resolutions to the mirror DB and stop deferring.
        Call only AFTER the bulk transaction has committed successfully."""
        import time

        ids = self._deferred_mirror_revlog_ids
        self._deferred_mirror_revlog_ids = None
        if ids:
            self.sync_resolutions_to_other_db(ids, int(time.time() * 1000))

    def discard_deferred_mirror_sync(self) -> None:
        """Drop any deferred resolutions without syncing (e.g. the bulk
        transaction rolled back) and stop deferring."""
        self._deferred_mirror_revlog_ids = None

    def add_mobile_history_entry(self, entry: Dict[str, Any]) -> bool:
        """Saves a single mobile battle outcome to history."""
        return self.add_mobile_history_entries_batch([entry])

    def add_mobile_history_entries_batch(self, entries: List[Dict[str, Any]]) -> bool:
        """Saves a batch of mobile battle outcomes to history in a single transaction."""
        if not entries:
            return True

        def _clean_val(v, default):
            if v is None:
                return default
            return v

        try:
            conn = self._get_connection()
            with conn:
                conn.executemany(
                    """INSERT INTO mobile_battle_history (
                        timestamp, enemy_id, enemy_name, enemy_level, enemy_shiny,
                        companion_name, companion_level, companion_shiny, outcome, xp_gained,
                        trainer_xp_gained, cash_gained
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    [
                        (
                            _clean_val(entry.get("timestamp"), 0),
                            _clean_val(entry.get("enemy_id"), 0),
                            str(_clean_val(entry.get("enemy_name"), "")),
                            _clean_val(entry.get("enemy_level"), 0),
                            1 if entry.get("enemy_shiny") else 0,
                            str(_clean_val(entry.get("companion_name"), "")),
                            _clean_val(entry.get("companion_level"), 0),
                            # 2 is a gift from a maintainer and 3 a shiny one. AnkiSync
                            # refuses a save with a column that it doesn't know. An
                            # Ankimon from before gifts shows both as shiny.
                            bool(entry.get("companion_shiny"))
                            + 2 * bool(entry.get("companion_gift")),
                            str(_clean_val(entry.get("outcome"), "")),
                            _clean_val(entry.get("xp_gained"), 0),
                            _clean_val(entry.get("trainer_xp_gained"), 0),
                            _clean_val(entry.get("cash_gained"), 0),
                        )
                        for entry in entries
                    ],
                )
                conn.execute(
                    """DELETE FROM mobile_battle_history
                       WHERE id NOT IN (
                           SELECT id FROM mobile_battle_history
                           ORDER BY timestamp DESC, id DESC
                           LIMIT 500
                       )"""
                )
            return True
        except Exception as e:
            self._log("error", f"Failed to batch add mobile history entries: {e}")
            return False

    def get_mobile_history(self, limit: int = 500) -> List[Dict[str, Any]]:
        """Retrieves recent mobile battle history entries, newest first."""
        try:
            rows = self.execute(
                """SELECT id, timestamp, enemy_id, enemy_name, enemy_level, enemy_shiny,
                          companion_name, companion_level, companion_shiny, outcome, xp_gained,
                          trainer_xp_gained, cash_gained
                   FROM mobile_battle_history
                   ORDER BY timestamp DESC, id DESC
                   LIMIT ?""",
                (limit,),
            ).fetchall()
            keys = [
                "id",
                "timestamp",
                "enemy_id",
                "enemy_name",
                "enemy_level",
                "enemy_shiny",
                "companion_name",
                "companion_level",
                "companion_shiny",
                "outcome",
                "xp_gained",
                "trainer_xp_gained",
                "cash_gained",
            ]
            result = []
            for r in rows:
                item = dict(zip(keys, r))
                item["enemy_shiny"] = bool(item["enemy_shiny"])
                look = item["companion_shiny"]
                item["companion_shiny"] = bool(look) and look != 2
                item["companion_gift"] = look in (2, 3)
                result.append(item)
            return result
        except Exception as e:
            self._log("error", f"Failed to get mobile history: {e}")
            return []

    def clear_mobile_history(self) -> bool:
        """Clears all entries from the mobile battle history."""
        try:
            conn = self._get_connection()
            with conn:
                conn.execute("DELETE FROM mobile_battle_history")
            return True
        except Exception as e:
            self._log("error", f"Failed to clear mobile history: {e}")
            return False

    def sync_resolutions_to_other_db(
        self, revlog_ids: list[int], resolved_at: int
    ) -> None:
        """
        If the other database exists (normal vs dev), sync the resolved status of the given
        revlog_ids to it directly.
        """
        if not revlog_ids:
            return

        current_name = self.db_path.name
        if current_name == "ankimon.db":
            other_name = "ankimonDEV.db"
        elif current_name == "ankimonDEV.db":
            other_name = "ankimon.db"
        else:
            return

        other_path = self.db_path.with_name(other_name)
        if not other_path.is_file():
            return

        # Paired games each own their review ledger. A best-effort mirror
        # cannot validate the other game's media or participate in its undo.
        from ..save_sync import pairing_path

        if any(
            os.path.lexists(pairing_path(path)) for path in (self.db_path, other_path)
        ):
            return

        try:
            import sqlite3

            conn = sqlite3.connect(str(other_path), timeout=5.0)
            try:
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS pending_mobile_battles (
                        id            INTEGER PRIMARY KEY AUTOINCREMENT,
                        revlog_id     INTEGER UNIQUE NOT NULL,
                        card_id       INTEGER NOT NULL,
                        ease          INTEGER NOT NULL,
                        review_time   INTEGER NOT NULL,
                        review_type   INTEGER NOT NULL,
                        queued_at     INTEGER NOT NULL,
                        resolved      INTEGER NOT NULL DEFAULT 0,
                        resolved_at   INTEGER
                    )
                """)
                placeholders = ",".join("?" for _ in revlog_ids)
                conn.execute(
                    f"UPDATE pending_mobile_battles SET resolved=1, resolved_at=? WHERE revlog_id IN ({placeholders})",
                    [resolved_at] + list(revlog_ids),
                )
                conn.commit()
            finally:
                conn.close()
        except Exception as e:
            self._log("error", f"Failed to sync resolutions to {other_name}: {e}")


# Singleton instance for use throughout the addon
_db_instance: Optional[AnkimonDB] = None


def get_db(logger=None, db_path=None) -> AnkimonDB:
    """Gets the singleton database instance.

    ``db_path`` lets a caller build the singleton against a specific database
    file (multi-profile / hot-reload account preservation); when omitted the
    default ``ankimon.db`` under ``user_path`` is used. It is only honoured when
    the singleton does not yet exist — call :func:`reset_db` first to rebuild
    against a different path.
    """
    global _db_instance
    if _db_instance is None:
        # Pending transfers are installed before opening a connection or building
        # settings/game objects. A process identity gate refuses addon reloads
        # and profile switches in the process that staged the import.
        from ..save_import import (
            STARTUP_IMPORT_BUDGET,
            ImportInstalledError,
            ImportUnsafeToOpenError,
            commit_pending_import,
            refuse_to_open_over_journals,
        )
        from ..services import services

        targets = (
            [Path(db_path)]
            if db_path is not None
            else [user_path / "ankimon.db", user_path / "ankimonDEV.db"]
        )
        # One budget for the whole installation. This runs inside add-on import,
        # which Anki performs in AnkiQt.__init__ -- before any window exists, let
        # alone a progress dialog -- so a locked save here is Anki looking hung
        # with nothing on screen and no way to cancel. Anything not installed in
        # time stays pending and is retried on the next start.
        deadline = time.monotonic() + STARTUP_IMPORT_BUDGET
        opening = (
            Path(db_path) if db_path is not None else user_path / AnkimonDB.DB_FILENAME
        )
        causes = {}
        for target in targets:
            installed = False
            try:
                installed = commit_pending_import(target, logger, deadline)
            except ImportInstalledError as warning:
                installed = True
                warnings = getattr(services, "_save_import_warnings", [])
                warnings.append(f"{target}: {warning}")
                services._save_import_warnings = warnings
            except Exception as error:
                causes[target] = error
                reason = error
                if target != opening:
                    # Not opened now, so not refused now, but the startup notice
                    # has to say its journals are at stake, not only why the move
                    # failed. switch_database refuses it if developer mode opens it.
                    try:
                        refuse_to_open_over_journals(target, error)
                    except ImportUnsafeToOpenError as refusal:
                        reason = refusal
                failures = getattr(services, "_save_import_errors", [])
                failures.append(f"{target}: {reason}")
                services._save_import_errors = failures
                if logger is not None:
                    logger.log(
                        "error", f"Pending save import could not be installed: {error}"
                    )
            if installed:
                from ..events import events

                events.emit("save_import_installed", target=str(target))
        # An install that stopped short of setting aside the journals beside a
        # missing save must not be followed by opening that path: the fresh save
        # SQLite creates there discards them. This raises instead, which fails the
        # add-on load with the reason and what to do. It is decided from the files,
        # so a reload after that refused start, which this process's attempt gate
        # keeps from installing again, is refused too.
        refuse_to_open_over_journals(opening, causes.get(opening))
        _db_instance = AnkimonDB(logger, db_path=db_path)
    return _db_instance


def reset_db() -> None:
    """Drop the cached singleton (closing its connection).

    For test / agent-harness isolation: lets a fresh ``user_path`` produce a
    fresh database within the same process. Never called in normal Anki use.
    """
    global _db_instance
    if _db_instance is not None:
        try:
            _db_instance.close()
        except Exception:
            pass
    _db_instance = None
