"""Immutable whole-game revisions for Anki media sync. No Anki or Qt dependencies.

A revision names the exact revisions it supersedes. Publishing offline extends
only our accepted line. A scan never changes the live save or picks a winner.
The pairing key and the accepted position live outside both media and backups.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import tempfile
import time
import zlib
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from . import save_import as saves
from .functions.encounter_persistence import ENCOUNTER_KEY

# The v1 wire schema. Only these columns and keys cross machines. In particular
# no SQLite pages, schema, free space, auth, update settings or machine paths.
_TABLES = {
    "captured_pokemon": "individual_id,is_main,data",
    "items": "id,item_name,quantity,data,category_id,cost,fling_power,fling_effect_id",
    "badges": "badge_id,achieved",
    "team": "slot_position,individual_id",
    "pokemon_history": "id,individual_id,data",
    "pending_mobile_battles": "id,revlog_id,card_id,ease,review_time,review_type,queued_at,resolved,resolved_at",
    "pending_mobile_moves": "id,individual_id,pokemon_id,move",
    "mobile_battle_history": "id,timestamp,enemy_id,enemy_name,enemy_level,enemy_shiny,companion_name,companion_level,companion_shiny,outcome,xp_gained,trainer_xp_gained,cash_gained",
    "desktop_processed_reviews": "revlog_id,card_id",
    "metadata": "key,value",
    "user_data": "key,value",
    "config": "key,value",
}
_KEYS = {
    "metadata": ("mobile_revlog_watermark", "mobile_resolved_encounters_count"),
    "user_data": (
        "pokedex_seen",
        "pokedex_caught",
        ENCOUNTER_KEY,
        "ankimon_pity_trackers",
        "monthly_challenge_id",
        "monthly_challenge",
        "todays_shop",
    ),
    "config": (
        "trainer.name",
        "trainer.sprite",
        "trainer.id",
        "trainer.team",
        "trainer.cash",
        "trainer.level",
        "trainer.xp",
        "trainer.total_xp",
        "trainer.xp_share",
        "trainer.cash_earned_today",
        "trainer.last_cash_reward_date",
        "trainer.mobile_cash_earned_today",
        "trainer.last_mobile_cash_reward_date",
        "trainer.mobile_reviews_resolved_since_payout",
        "mobile.inactive_companions",
    ),
}
_MAX_RAW = 64 << 20
_MAX_FILE = 16 << 20
_MAX_HISTORY = 512
_HASH = re.compile("[a-f0-9]{64}")


def _encode(value):
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()


def _hash(data):
    return hashlib.sha256(data).hexdigest()


def _where(table):
    keys = _KEYS.get(table, ())
    return (" WHERE key IN (" + ",".join("?" * len(keys)) + ")" if keys else ""), keys


def _read(db, encounter=None, *, include_private=False):
    game = {}
    for table, columns in _TABLES.items():
        # table_info omits generated columns. A future writable column would
        # otherwise silently revert to its default when replacing these rows.
        actual = {row[1] for row in db.execute(f"PRAGMA table_info({table})")}
        if actual != set(columns.split(",")):
            raise ValueError(
                f"Unsupported {table} schema. Check for an Ankimon update."
            )
        where, keys = ("", ()) if include_private else _where(table)
        game[table] = db.execute(
            f"SELECT {columns} FROM {table}{where} ORDER BY 1", keys
        ).fetchall()
    if encounter is not None:
        # The live HP normally reaches user_data only at profile close. Include
        # exactly what that hook will write without touching the live database.
        data = dict(game["user_data"])
        data[ENCOUNTER_KEY] = encounter
        game["user_data"] = sorted(data.items())
    return game


def _replace(db, game):
    """Apply to a private local snapshot. All SQL identifiers are local constants."""
    for table, columns in _TABLES.items():
        where, keys = _where(table)
        db.execute(f"DELETE FROM {table}{where}", keys)
        values = ",".join("?" * len(columns.split(",")))
        db.executemany(
            f"INSERT INTO {table} ({columns}) VALUES ({values})", game[table]
        )
    if _encode(_read(db)) != _encode(game):
        raise ValueError(
            "The selected save did not round trip through this version of Ankimon."
        )


def local_guard(path, deadline=None, *, encounter=None):
    """Catch changes after confirmation, including settings that stay local."""
    with closing(saves._connect_readonly(path, deadline)) as db:
        db.execute("BEGIN")
        rows = _read(db, encounter, include_private=True)
        return _hash(_encode(rows))


@dataclass(frozen=True)
class Revision:
    id: str
    history: tuple
    digest: str
    trainer: str
    level: int
    cash: int
    xp: int
    items: int
    caught: int
    main: str
    badges: int

    def describe(self, *, local=False):
        return (
            f"{self.trainer} · Lv {self.level} · {self.xp:,} XP · ¥{self.cash:,}"
            + ("" if local else f" · {self.id[:8]}")
            + f"\n{self.main} · {self.caught} Pokémon · {self.badges} badges · {self.items:,} items"
        )


def _summary(game, revision="", history=()):
    if set(game) != set(_TABLES):
        raise ValueError("Incompatible AnkiSync save.")
    for table, keys in _KEYS.items():
        if any(key not in keys for key, value in game[table]):
            raise ValueError("Unexpected private setting in AnkiSync save.")
    cfg = dict(game["config"])
    team = game["captured_pokemon"]
    active = []
    for uid, main, data in team:
        mon = json.loads(data)
        if not uid or str(mon["individual_id"]) != uid or main not in (0, 1):
            raise ValueError("Invalid Pokémon in save.")
        if main:
            name = " ".join(mon["name"].split())
            active.append(f"{name} Lv {int(mon['level'])}")
    if len(active) > 1 or (revision and not active):
        raise ValueError("Expected one active Pokémon in the shared save.")
    badges = sum(v in (1, "true", "True") for _, v in game["badges"])
    return Revision(
        id=revision,
        history=tuple(history),
        digest=_hash(_encode(game)),
        trainer=" ".join(cfg.get("trainer.name", "Ash").split()),
        level=int(cfg.get("trainer.level", 0)),
        cash=int(cfg.get("trainer.cash", 0)),
        xp=int(cfg.get("trainer.xp", 0)),
        items=sum(int(item[2] or 0) for item in game["items"]),
        caught=len(team),
        main=active[0] if active else "No active Pokémon",
        badges=badges,
    )


def _local(target, encounter=None):
    with closing(saves._connect_readonly(target, time.monotonic() + 4)) as db:
        db.execute("BEGIN")
        if db.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
            raise ValueError("The local save failed its integrity check.")
        token = db.execute(
            "SELECT value FROM metadata WHERE key='import_token'"
        ).fetchone()
        game = _read(db, encounter)
    return game, _summary(game), token[0] if token else ""


def _pack(key, game, history):
    data = _encode([1, history, game])
    if len(data) > _MAX_RAW:
        raise ValueError("Save too large for AnkiSync. Use Export Save File.")
    compressed = zlib.compress(data, 3)
    packet = hmac.digest(key, compressed, "sha256") + compressed
    if len(packet) > _MAX_FILE:
        raise ValueError(
            "Compressed save too large for AnkiSync. Use Export Save File."
        )
    return packet


def _unpack(key, path, revision):
    if saves._is_link(path) or not path.is_file():
        raise ValueError("Expected a regular AnkiSync file.")
    with path.open("rb") as f:
        packet = f.read(_MAX_FILE + 1)
    if len(packet) > _MAX_FILE or _hash(packet) != revision:
        raise ValueError("Incomplete AnkiSync download. Finish media sync and retry.")
    mac, payload = packet[:32], packet[32:]
    if not hmac.compare_digest(mac, hmac.digest(key, payload, "sha256")):
        raise ValueError("AnkiSync could not authenticate this save.")
    stream = zlib.decompressobj()
    raw = stream.decompress(payload, _MAX_RAW + 1)
    if len(raw) > _MAX_RAW or not stream.eof or stream.unused_data:
        raise ValueError("Invalid or oversized AnkiSync save.")
    version, history, game = json.loads(raw)
    if (
        version != 1
        or not isinstance(history, list)
        or len(history) > _MAX_HISTORY
        or any(not _HASH.fullmatch(parent) or parent == revision for parent in history)
    ):
        raise ValueError("Unsupported AnkiSync revision. Check for an Ankimon update.")
    return game, _summary(game, revision, history)


def _atomic(path, data, publish, *, immutable=False):
    # Media sync must never see a partial file, even if Anki exits mid-write.
    folder = path.parent.parent if immutable else path.parent
    fd, tmp = tempfile.mkstemp(dir=folder)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        if immutable:
            try:
                saves._retry_on_file_lock(lambda: publish(lambda: os.link(tmp, path)))
            except FileExistsError:
                if (
                    saves._is_link(path)
                    or not path.is_file()
                    or path.stat().st_size != len(data)
                    or path.read_bytes() != data
                ):
                    raise ValueError(
                        "An existing AnkiSync file is damaged. It was left untouched."
                    ) from None
        else:
            saves._retry_on_file_lock(lambda: publish(lambda: os.replace(tmp, path)))
        saves._fsync_directory(path.parent)
    finally:
        Path(tmp).unlink(missing_ok=True)


@dataclass(frozen=True)
class View:
    local: Revision
    heads: tuple
    base: str
    changed: bool
    token: str
    older: tuple

    @property
    def incoming(self):
        return any(h.id != self.base for h in self.heads)

    @property
    def conflict(self):
        return len(self.heads) > 1 or (
            self.incoming
            and (self.changed or any(self.base not in h.history for h in self.heads))
        )


def _lineage(revisions):
    # Keep direct parents even when old history ages out. Missing ancestry
    # costs an extra human comparison, never permission to overwrite a save.
    if len(revisions) > _MAX_HISTORY:
        raise ValueError("Too many conflicting saves to resolve safely.")
    ids = [r.id for r in revisions] + [p for r in revisions for p in r.history]
    return list(dict.fromkeys(ids))[:_MAX_HISTORY]


class SyncStore:
    def __init__(
        self,
        target,
        media,
        owner,
        publish_guard=lambda op: op(),
        *,
        account="",
        encounter=None,
    ):
        self.target = Path(target)
        self.media = Path(media)
        self.owner = owner
        self.account = account
        self.encounter = json.dumps(encounter) if encounter is not None else None
        self.guard = publish_guard
        self.state = pairing_path(self.target)
        self.archive = self.media.parent / "ankimon-sync-history"

    def disconnect(self):
        """Leave all revisions intact, including those on other computers."""
        self._check_pending()
        saves._private_directory(self.state.parent)
        self.guard(self.state.unlink)
        saves._fsync_directory(self.state.parent)

    def pairing_code(self):
        return self._load()["code"]

    def _save(self, state):
        saves._private_directory(self.state.parent)
        _atomic(self.state, _encode(state), self.guard)

    def _binding(self):
        if saves._is_link(self.state.parent) or saves._is_link(self.state):
            raise ValueError("Linked AnkiSync preferences are not supported.")
        if not self.state.is_file() or self.state.stat().st_size > 256 * 1024:
            raise ValueError("Invalid AnkiSync preferences.")
        return json.loads(self.state.read_bytes())

    def pause_if_foreign(self):
        """The add-on DB is machine-wide. After another profile has had a
        chance to play, require a new decision even back on the first profile.
        """
        data = self._binding()
        if data["owner"] != self.owner and ("base" in data or "pending" in data):
            self._save({"owner": data["owner"], "code": data["code"]})

    def _load(self):
        data = self._binding()
        if data["owner"] != self.owner:
            raise ValueError(
                "This save is paired with a different profile or sync account."
            )
        self._key(data["code"])
        return data

    def _key(self, code):
        if not re.fullmatch("[a-f0-9]{32}", code):
            raise ValueError(
                "Enter the 32-character pairing code from your other computer."
            )
        if saves._is_link(self.media) or not self.media.is_dir():
            raise ValueError("Anki media folder is missing or linked.")
        self.key = hmac.digest(
            bytes.fromhex(code), _encode([self.target.name, self.account]), "sha256"
        )
        self.prefix = "_ankimon_" + _hash(self.key)[:16] + "_"

    def create(self):
        """Start a new independent line. Joining never calls this."""
        self._check_unpaired()
        code = secrets.token_hex(16)
        self._key(code)
        self._send(
            {"owner": self.owner, "code": code},
            *_local(self.target, self.encounter),
            [],
        )
        return code

    def join(self, code):
        self._check_unpaired()
        code = code.replace("-", "").strip().lower()
        self._key(code)
        if not self._scan():
            raise ValueError(
                "No matching save. Check the code, save mode and media sync on both computers."
            )
        self._save({"owner": self.owner, "code": code})

    def _check_unpaired(self):
        if os.path.lexists(self.state):
            raise ValueError("Disconnect the existing pairing before starting another.")
        self._check_pending()
        saves._private_directory(self.state.parent)

    def _check_pending(self):
        if saves.pending_import_info(self.target):
            raise ValueError(
                "A save import is pending. Restart Anki or cancel it before syncing."
            )

    def _scan(self, base=None, *, history=False):
        revisions = []
        paths = {}
        for name in os.listdir(self.media):
            if name.startswith(self.prefix):
                rid = name[len(self.prefix) : -4]
                if name != self.prefix + rid + ".bin" or not _HASH.fullmatch(rid):
                    raise ValueError("Unrecognized AnkiSync file. Check for updates.")
                paths[rid] = self.media / name
        # Authenticate potential tips first. No reason to inflate every old
        # save on every sync. Only a verified successor can hide an ancestor.
        current = base["id"] if base else None
        known = set(base["history"]) if base else set()
        checked = set()
        seen = set()
        for rid in sorted(paths, key=lambda r: (r != current, r in known)):
            if rid in checked or (not history and rid in seen):
                continue
            while rid:
                revision = _unpack(self.key, paths[rid], rid)[1]
                checked.add(rid)
                revisions.append(revision)
                seen.update(revision.history)
                # Jump back a block when the chain exceeds one packet. On a
                # fork the truncated part may span multiple branches, so
                # verify the full graph before declaring a possible conflict.
                if history or len(revision.history) < _MAX_HISTORY:
                    break
                rid = next(
                    (
                        p
                        for p in reversed(revision.history)
                        if p in paths and p not in checked
                    ),
                    None,
                )
        if (
            not history
            and len(checked - seen) > 1
            and any(len(r.history) == _MAX_HISTORY for r in revisions)
        ):
            return self._scan(base, history=True)
        return sorted(revisions, key=lambda r: r.id)

    def _send(self, state, game, local, token, history):
        if not local.caught or not any(row[1] for row in game["captured_pokemon"]):
            raise ValueError("Choose a main Pokémon before sharing this save.")
        if len(history) > _MAX_HISTORY or any(not _HASH.fullmatch(r) for r in history):
            raise ValueError(
                "Invalid AnkiSync history. Reconnect with your pairing code."
            )
        packet = _pack(self.key, game, history)
        rid = _hash(packet)
        if not self.state.exists():
            # Never publish with a key that only exists in memory. If the
            # process stops here, the menu can still recover the pairing code.
            self._save(state)
            saves._fsync_directory(self.state.parent.parent)
        _atomic(
            self.media / (self.prefix + rid + ".bin"),
            packet,
            self.guard,
            immutable=True,
        )
        state["base"] = {
            "id": rid,
            "history": history,
            "digest": local.digest,
            "token": token,
        }
        state.pop("pending", None)
        self._save(state)
        return True

    def _base(self, state, token):
        # An armed import may be cancelled or fail. Advance only once the
        # matching install token is visible in the running save.
        for name in ("pending", "base"):
            cursor = state.get(name)
            if cursor and cursor["token"] == token:
                return cursor
        return None

    def publish(self):
        """Pre-sync worker. Never scan media, open dialogs or change the game."""
        if saves.pending_import_info(self.target):
            return False
        state = self._load()
        game, local, token = _local(self.target, self.encounter)
        base = self._base(state, token)
        if not base:
            return False
        if base.get("resolve"):
            history = base["resolve"]
        elif base["digest"] != local.digest:
            history = [base["id"], *base["history"]][:_MAX_HISTORY]
        else:
            return False
        return self._send(state, game, local, token, history)

    def inspect(self, *, history=False):
        self._check_pending()
        state = self._load()
        _, local, token = _local(self.target, self.encounter)
        base = self._base(state, token)
        revisions = self._scan(base, history=history)
        seen = {p for r in revisions for p in r.history}
        heads = tuple(r for r in revisions if r.id not in seen)
        older = [r for r in revisions if r.id in seen] if history else []
        if history and self.archive.exists():
            saves._private_directory(self.archive)
            present = {r.id for r in revisions}
            for path in sorted(self.archive.glob(self.prefix + "*.bin")):
                rid = path.name[len(self.prefix) : -4]
                if _HASH.fullmatch(rid) and rid not in present:
                    older.append(_unpack(self.key, path, rid)[1])
        if older:
            order = _lineage(heads)
            older.sort(key=lambda r: order.index(r.id) if r.id in order else len(order))
        return View(
            local,
            heads,
            base["id"] if base else "",
            not base or base["digest"] != local.digest,
            token,
            tuple(older),
        )

    def _media_path(self, revision):
        return self.media / (self.prefix + revision.id + ".bin")

    def archive_old(self, view):
        """Explicit housekeeping only. Never touch peers, forks or unverified files."""
        if view != self.inspect(history=True) or view.incoming or len(view.heads) != 1:
            raise ValueError("Resolve any changes and check the history again.")
        saves._private_directory(self.archive)
        recent = set(view.heads[0].history[:2])
        moved = 0
        for revision in view.older:
            path = self._media_path(revision)
            if revision.id in recent or not path.exists():
                continue
            kept = self.archive / path.name
            # Retain and verify before unlinking. A crash between operations
            # leaves both names, so retrying must tolerate the existing copy.
            if saves._is_link(path) or not path.is_file():
                raise ValueError("The revision changed during archiving.")
            with path.open("rb") as handle:
                original = os.fstat(handle.fileno())
                packet = handle.read(_MAX_FILE + 1)
            if _hash(packet) != revision.id:
                raise ValueError("The revision changed during archiving.")
            _atomic(kept, packet, self.guard, immutable=True)
            saves._fsync_directory(self.archive.parent)
            _unpack(self.key, kept, revision.id)
            _unpack(self.key, path, revision.id)

            def remove(path=path, original=original):
                if not os.path.samestat(original, path.lstat()):
                    raise ValueError("The revision changed during archiving.")
                path.unlink()

            saves._retry_on_file_lock(lambda: self.guard(remove))
            moved += 1
        return moved

    def choose(self, view, selected, operation=None):
        """Explicitly continue here (None) or install a reviewed peer after restart."""
        if self.inspect(history=bool(view.older)) != view:
            raise ValueError(
                "Saves changed while you were comparing them. Check again."
            )
        state = self._load()
        if selected is None:
            if not view.changed and not view.incoming and view.heads:
                return False
            game, local, token = _local(self.target, self.encounter)
            if local != view.local or token != view.token:
                raise ValueError("Local save changed. Check again.")
            history = _lineage(view.heads)
            base = self._base(state, token)
            if base and base["id"] not in history:
                history = [base["id"], *history, *base["history"]][:_MAX_HISTORY]
            return self._send(state, game, local, token, history)
        chosen = next(r for r in view.heads + view.older if r.id == selected)
        path = self._media_path(chosen)
        if not path.exists() and chosen in view.older:
            path = self.archive / path.name
        game, _ = _unpack(self.key, path, chosen.id)
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "local.db"
            saves._snapshot(self.target, copy)
            _, local, token = _local(copy, self.encounter)
            if local != view.local or token != view.token:
                raise ValueError("Local save changed. Check again.")
            guard = local_guard(copy, encounter=self.encounter)
            with closing(sqlite3.connect(copy)) as db, db:
                _replace(db, game)
            info = saves.stage_import(
                copy,
                self.target,
                sanitize_credentials=False,
                sync_guard=guard,
                publish_guard=self.guard,
                operation=operation,
            )
        cursor = {
            "id": chosen.id,
            "history": chosen.history,
            "digest": chosen.digest,
            "token": info["token"],
        }
        if view.heads != (chosen,):
            cursor["resolve"] = _lineage(view.heads)
        # Cancelling a second import must leave the last *installed* cursor.
        state["base"] = self._base(state, token)
        state["pending"] = cursor
        try:
            self._save(state)
        except Exception as error:
            raise saves.ImportStagedError(str(error), info["token"]) from error
        return info


def pairing_path(target):
    target = Path(target)
    return target.parent / "ankimon_sync" / (target.name + ".json")
