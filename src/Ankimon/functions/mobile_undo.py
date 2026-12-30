"""A single portable undo for a committed mobile action.

Only rows changed by this action are retained. Verify those same rows before
reversing it, so another review, a trade or a purchase cannot be overwritten.
Nothing here writes to Anki's collection.
"""

import json
import secrets
from collections import deque
from contextlib import contextmanager

from ..events import events
from ..save_sync import _TABLES, _encode, _hash
from ..services import services
from .gift_lock import lock_sentence, trainer_level, unlock_level

# The first column of every shared table is its primary key. Neither new
# tables nor new settings automatically become writable by an undo record.
_KEYS = {
    "config": (
        "trainer.cash",
        "trainer.xp",
        "trainer.total_xp",
        "trainer.level",
        "trainer.mobile_cash_earned_today",
        "trainer.last_mobile_cash_reward_date",
        "trainer.mobile_reviews_resolved_since_payout",
    ),
    "metadata": ("mobile_resolved_encounters_count",),
    "user_data": ("pokedex_seen", "pokedex_caught", "ankimon_pity_trackers"),
}
_QUEUE = "pending_mobile_battles"
_REWARDS = (
    _QUEUE,
    "captured_pokemon",
    "pending_mobile_moves",
    "mobile_battle_history",
    "badges",
    "items",
    *_KEYS,
)


def _rows(conn, tables, *, subset=None):
    result = {}
    for table in tables:
        if table not in _REWARDS:
            raise ValueError("Unknown mobile reward table.")
        columns = _TABLES[table]
        keys = _KEYS.get(table, ())
        where = " WHERE key IN (" + ",".join("?" * len(keys)) + ")" if keys else ""
        if subset and table in subset:
            # A long-lived save can have years of resolved reviews. Read only
            # this action's rows, without exceeding SQLite's parameter limit.
            primary = columns.split(",")[0]
            where = f" WHERE {primary} IN (SELECT value FROM json_each(?))"
            keys = (json.dumps(list(subset[table])),)
        elif table == _QUEUE:
            where = " WHERE resolved = 0"
        rows = conn.execute(f"SELECT {columns} FROM {table}{where}", keys)
        result[table] = {r[0]: tuple(r) for r in rows}
    return result


def _stamp(action, state):
    # Include the old rows as well. A corrupt receipt must not become an edit.
    current = {
        table: [state[table].get(key) for key, _ in rows]
        for table, rows in action["before"].items()
    }
    return _hash(_encode([action["id"], action["kind"], action["before"], current]))


def _save(conn, action, state):
    action["check"] = _stamp(action, state)
    conn.execute(
        "INSERT OR REPLACE INTO metadata VALUES ('mobile_undo', ?)",
        (_encode(action).decode(),),
    )


@contextmanager
def record(conn, kind):
    """Capture the before state once, at the first write of the reward transaction."""
    tables = (_QUEUE,) if kind == "dismiss" else _REWARDS
    before = None

    def capture():
        nonlocal before
        if before is None:
            # A replay may be waiting behind a desktop move choice. Read
            # only once its first reward holds the writer, so Undo can
            # neither block that choice nor accidentally take it back.
            if kind != "bulk":
                conn.execute("UPDATE captured_pokemon SET data=data WHERE 0")
            before = _rows(conn, tables)

    if kind != "defeat":
        capture()
    yield capture
    if before is None:
        raise RuntimeError("Could not record the mobile action.")
    if not before[_QUEUE]:
        return
    after = _rows(conn, tables, subset={_QUEUE: before[_QUEUE]})
    changes = {}
    for table in tables:
        old, new = before[table], after[table]
        keys = old.keys() if table == _QUEUE else old.keys() | new.keys()
        edits = [(k, old.get(k)) for k in sorted(keys) if old.get(k) != new.get(k)]
        if edits:
            changes[table] = edits
    # Empty runs and a Stop before the first turn preserve the last real undo.
    if _QUEUE in changes:
        action = {"id": secrets.token_hex(16), "kind": kind, "before": changes}
        _save(conn, action, after)


def _load(conn):
    row = conn.execute("SELECT value FROM metadata WHERE key='mobile_undo'").fetchone()
    return json.loads(row[0]) if row else None


def latest(db):
    """Only publish the opaque ID and summary to the web view."""
    with db.mobile_move_connection() as conn:
        row = conn.execute(
            "SELECT json_extract(value, '$.id'), json_extract(value, '$.kind'), "
            "json_array_length(value, '$.before.pending_mobile_battles') "
            "FROM metadata WHERE key='mobile_undo' AND json_valid(value)"
        ).fetchone()
        if row and row[0] and row[2]:
            return dict(id=row[0], kind=row[1], reviews=row[2])
    return None


def _current(conn, action):
    changes = action["before"]
    return _rows(
        conn, changes, subset={table: dict(rows) for table, rows in changes.items()}
    )


@contextmanager
def include_move_choice(conn, rows):
    """The move dialog can finish after a restart. Include only offers the
    last action created, provided all of its rewards are still untouched."""
    conn.execute("UPDATE pending_mobile_moves SET move=move WHERE 0")
    try:
        action = _load(conn)
        offers = (
            dict(action["before"].get("pending_mobile_moves", ())) if action else {}
        )
        extend = (
            offers
            and all(offers.get(row["id"], False) is None for row in rows)
            and _stamp(action, _current(conn, action)) == action["check"]
        )
    except (KeyError, TypeError, ValueError):
        extend = False
    yield
    if extend:
        _save(conn, action, _current(conn, action))


def _check(conn, action):
    state = _current(conn, action)
    if _stamp(action, state) != action["check"]:
        raise ValueError(
            "These rewards have changed since this mobile action. "
            "Undo stopped to protect your later progress."
        )
    return state


def _restore(conn, action):
    changes = action["before"]
    state = _check(conn, action)
    for key, old in changes.get("captured_pokemon", ()):
        if old is None and (
            state["captured_pokemon"][key][1]
            or conn.execute(
                "SELECT 1 FROM team WHERE individual_id=?", (key,)
            ).fetchone()
            or conn.execute(
                "SELECT 1 FROM config WHERE key='trainer.xp_share' AND value=?", (key,)
            ).fetchone()
        ):
            raise ValueError(
                "A Pokémon from this battle is now in use. Remove it from the team and XP Share first."
            )
    for table, rows in changes.items():
        columns = _TABLES[table]
        primary = columns.split(",")[0]
        for key, old in rows:
            if (table in _KEYS and key not in _KEYS[table]) or (
                old is not None and old[0] != key
            ):
                raise ValueError("Invalid mobile undo record.")
        conn.executemany(
            f"DELETE FROM {table} WHERE {primary}=?",
            [(k,) for k, old in rows if old is None],
        )
        # Keep existing row IDs and collection order. Trimmed history rows
        # may need inserting again after a full batch.
        fields = columns.split(",")
        marks = ",".join("?" * len(fields))
        updates = ",".join(f"{field}=excluded.{field}" for field in fields[1:])
        conn.executemany(
            f"INSERT INTO {table} ({columns}) VALUES ({marks}) "
            f"ON CONFLICT ({primary}) DO UPDATE SET {updates}",
            [row for _, row in rows if row is not None],
        )
    restored = _current(conn, action)
    for table, rows in changes.items():
        if any(
            restored[table].get(k) != (tuple(old) if old else None) for k, old in rows
        ):
            raise ValueError("Could not restore the mobile action completely.")
    _check_main_lock(conn)
    if conn.execute("DELETE FROM metadata WHERE key='mobile_undo'").rowcount != 1:
        raise ValueError("Could not finish undoing the mobile action.")


def _check_main_lock(conn):
    """Undo can take back the trainer level that the active Pokémon needs."""
    main = conn.execute("SELECT data FROM captured_pokemon WHERE is_main=1").fetchone()
    pokemon = json.loads(main[0]) if main else {}
    needed = unlock_level(pokemon)
    level = conn.execute(
        "SELECT value FROM config WHERE key='trainer.level'"
    ).fetchone()
    if needed and trainer_level(level[0] if level else 0) < needed:
        from .pokedex_functions import saved_pokemon_name

        name = saved_pokemon_name(pokemon)
        raise ValueError(
            f"Without these rewards, {lock_sentence(needed, name)} "
            "Make another Pokémon active first."
        )


def undo(db, action_id):
    """Require the exact action the player saw, even after a sync or dialog."""
    from .mobile_sync import mobile_permission, mobile_sync_guard, _publish_mobile_queue

    with mobile_sync_guard(wait=False), db.mobile_move_connection() as conn:
        permission = mobile_permission(db)
        if conn.in_transaction:
            raise RuntimeError("Wait for the current save to finish.")
        with conn:
            conn.execute("UPDATE metadata SET value=value WHERE 0")
            action = _load(conn)
            if not action or action["id"] != action_id:
                raise ValueError(
                    "The last mobile action changed. Refresh and try again."
                )
            _restore(conn, action)
            if permission != mobile_permission(db):
                raise ValueError("The game synced during undo. Refresh and retry.")
        undone_action = getattr(db, "_mobile_action", None)
        db._mobile_action = object()
        mark_action_undone(db, undone_action)

    count = len(action["before"][_QUEUE])
    events.emit("mobile_action_undone", reviews=count, action=action["kind"])
    if services.db is db:
        try:
            _invalidate_evolution_offer(db, undone_action)
            _refresh(db, action["before"])
            _publish_mobile_queue(
                db,
                services.logger,
                collection_changed="captured_pokemon" in action["before"],
            )
        except Exception as error:
            if services.logger:
                services.logger.log(
                    "warning",
                    f"Mobile action undone. Could not refresh the screen: {error}",
                )
    return count


def _refresh(db, changes):
    from .mobile_sync import refresh_trainer

    if "config" in changes:
        refresh_trainer(
            db, services.settings, services.trainer_card, dict(changes["config"])
        )
    if "badges" in changes and services.achievements is not None:
        for key, old in changes["badges"]:
            if old and old[1]:
                services.achievements[str(key)] = True
            else:
                services.achievements.pop(str(key), None)
    if "captured_pokemon" in changes:
        from .burmy import show_cloak_in_pc

        show_cloak_in_pc()  # An undone battle takes its cloak off again.
        main = services.main_pokemon
        if main and main.individual_id in dict(changes["captured_pokemon"]):
            from .mobile_sync import refresh_companion

            refresh_companion(main, db.get_main_pokemon(), heal=True)


def current_mobile_action(db):
    """Return the live mobile-action token on ``db``, initializing after restart if undoable."""
    if db is None:
        return None
    action = getattr(db, "_mobile_action", None)
    if action is None and latest(db) is not None:
        action = object()
        db._mobile_action = action
    return action


def mark_action_undone(db, action) -> None:
    """Record ``action`` as undone on ``db`` so stale offers cannot accept later."""
    if db is None or action is None:
        return
    undone = getattr(db, "_undone_mobile_actions", None)
    if not isinstance(undone, deque):
        undone = deque(maxlen=32)
        db._undone_mobile_actions = undone
    if not any(item is action for item in undone):
        undone.append(action)


def is_action_undone(db, action) -> bool:
    """Return True once Undo has reversed the mobile action identified by ``action``."""
    if db is None or action is None:
        return False
    undone = getattr(db, "_undone_mobile_actions", None)
    return isinstance(undone, deque) and any(item is action for item in undone)


def _invalidate_evolution_offer(db, undone_action) -> None:
    from ..utils import is_alive

    evo_window = services.evo_window
    if evo_window is None:
        return
    if hasattr(evo_window, "objectName") and not is_alive(evo_window):
        return
    invalidate = getattr(evo_window, "invalidate_mobile_offer", None)
    if callable(invalidate):
        try:
            invalidate(db, undone_action)
        except RuntimeError:
            pass
