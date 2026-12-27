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
from .functions.badges_functions import SECRET_BADGES
from .functions.encounter_persistence import ENCOUNTER_KEY
from .sync_code import format_pairing_code, invitation_key, parse_pairing_code

# The game schema. Only these columns and keys cross machines. In particular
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
    "metadata": (
        "mobile_revlog_watermark",
        "mobile_resolved_encounters_count",
        "mobile_undo",
        "total_encounters",
        "total_defeated",
    ),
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
    """Apply in one transaction. All SQL identifiers are local constants."""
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
    main: dict  # name, level, id, shiny, gift and gender, or empty
    badges: int
    # Only this prefix of history is a straight line of gameplay. A manual
    # resolution or rollback also supersedes saves it did NOT continue.
    depth: int = 0
    watermark: int = 0
    pending: int = 0
    played: int = 0  # When the last card was answered, in milliseconds

    def continues(self, base):
        return base in self.history[: self.depth]

    def card(self):
        """What a player needs to recognize this save, as plain data."""
        return {
            "id": self.id[:8],
            "trainer": self.trainer,
            "level": self.level,
            "xp": self.xp,
            "cash": self.cash,
            "main": dict(self.main),
            "caught": self.caught,
            "badges": self.badges,
            "items": self.items,
            "pending": self.pending,
            "played": self.played,
        }


def _summary(game, revision="", history=(), depth=0):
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
            active.append(
                {
                    "name": " ".join(mon["name"].split()),
                    "level": int(mon["level"]),
                    "id": mon.get("id"),
                    "shiny": bool(mon.get("shiny")),
                    "gift": bool(mon.get("gift_id")),
                    "gender": mon.get("gender") or "N",
                }
            )
    if len(active) > 1 or (revision and not active):
        raise ValueError("Expected one active Pokémon in the shared save.")
    # As in the Profile, secret badges don't count.
    secret = {str(badge) for badge in SECRET_BADGES}
    badges = sum(
        achieved in (1, "true", "True") and str(badge) not in secret
        for badge, achieved in game["badges"]
    )
    watermark = int(dict(game["metadata"]).get("mobile_revlog_watermark", 0))
    return Revision(
        id=revision,
        history=tuple(history),
        depth=depth,
        digest=_hash(_encode(game)),
        trainer=" ".join(cfg.get("trainer.name", "Ash").split()),
        level=int(cfg.get("trainer.level", 0)),
        cash=int(cfg.get("trainer.cash", 0)),
        xp=int(cfg.get("trainer.xp", 0)),
        items=sum(int(item[2] or 0) for item in game["items"]),
        caught=len(team),
        main=active[0] if active else {},
        badges=badges,
        watermark=watermark,
        pending=sum(not row[7] for row in game["pending_mobile_battles"]),
        # Anki names a review after the time of its answer. The ones up to the
        # watermark are pruned. Phone reviews count when they are resolved.
        played=max(
            [
                watermark,
                *(row[0] for row in game["desktop_processed_reviews"]),
                *(row[8] or 0 for row in game["pending_mobile_battles"]),
            ]
        ),
    )


def _local(target, encounter=None, *, deadline=None):
    if deadline is None:
        deadline = time.monotonic() + 4
    with closing(saves._connect_readonly(target, deadline)) as db:
        db.execute("BEGIN")
        if db.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
            raise ValueError("The local save failed its integrity check.")
        token = db.execute(
            "SELECT value FROM metadata WHERE key='import_token'"
        ).fetchone()
        game = _read(db, encounter)
    return game, _summary(game), token[0] if token else ""


def _install(
    target,
    game,
    token,
    recovery,
    deadline,
    check,
    *,
    guard=lambda op: op(),
    logger=None,
):
    """Both receiving paths keep the writer reservation through the final commit."""
    if saves._is_link(target):
        raise ValueError("Linked saves cannot receive AnkiSync updates.")
    with closing(
        sqlite3.connect(
            saves._sqlite_uri(target, "rw"),
            uri=True,
            timeout=min(0.25, saves._budget(deadline)),
        )
    ) as db:
        db.execute("PRAGMA synchronous=FULL")
        db.execute("BEGIN IMMEDIATE")
        carry = check(db)
        previous = saves._retain_current_save(target, recovery, logger, deadline)
        # Collection sync can be ahead of media on either computer. Preserve
        # local phone answers the sender hasn't seen. Local queue IDs can
        # collide across machines, so allocate new ones and match by revlog.
        if carry:
            queue = game["pending_mobile_battles"]
            first = queue[-1][0] + 1 if queue else 1
            extra = [(i, *row, 0, None) for i, row in enumerate(carry, first)]
            game = dict(game, pending_mobile_battles=queue + extra)
        _replace(db, game)
        db.executemany(
            "INSERT OR REPLACE INTO metadata VALUES (?, ?)",
            [
                ("import_token", token),
                ("import_rebase_pending", "0"),
                ("migrated", "true"),
                ("migrated_phase2", "true"),
            ],
        )
        saves._budget(deadline)
        guard(db.commit)
    return previous


def _unclaimed(pending, game):
    seen = {row[1] for row in game["pending_mobile_battles"]}
    seen.update(dict(game["desktop_processed_reviews"]))
    return [row[1:7] for row in pending if row[1] not in seen]


def _carry(db, game, after):
    if after is None:
        return []
    watermark = int(dict(game["metadata"]).get("mobile_revlog_watermark", 0))
    pending = db.execute(
        "SELECT id,revlog_id,card_id,ease,review_time,review_type,queued_at "
        "FROM pending_mobile_battles WHERE resolved=0 AND id>? AND revlog_id>? ORDER BY id",
        (after, watermark),
    )
    return _unclaimed(pending, game)


def install_confirmed(target, info, logger, deadline):
    """Apply only the shared rows of the privately staged game, never rename over a writer."""
    game, incoming, token = _local(info["pending_path"], deadline=deadline)

    def check(db):
        choice = _binding(target).get("pending") or {}
        if (
            choice.get("token") != token
            or token != info["token"]
            or choice.get("digest") != incoming.digest
        ):
            raise ValueError("AnkiSync choice changed. Cancel and compare again.")
        if _hash(_encode(_read(db, include_private=True))) != info["sync_guard"]:
            raise ValueError(
                "Local progress changed after AnkiSync confirmation. "
                "Cancel Pending Save Import and compare the saves again."
            )
        return _carry(db, game, choice.get("carry_after"))

    return _install(
        target, game, token, info["recovery_path"], deadline, check, logger=logger
    )


def _valid_history(history, depth):
    return (
        isinstance(history, list)
        and type(depth) is int
        and 0 <= depth <= len(history) <= _MAX_HISTORY
        and all(isinstance(r, str) and _HASH.fullmatch(r) for r in history)
        and len(set(history)) == len(history)
    )


def _pack(key, game, history, depth=0):
    data = _encode([2, history, depth, game])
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
    record = json.loads(raw)
    if (
        not isinstance(record, list)
        or len(record) not in (3, 4)
        or type(record[0]) is not int
    ):
        raise ValueError("Invalid AnkiSync revision.")
    if record[0] == 1 and len(record) == 3:
        # Early pairings have no proof of uninterrupted progress.
        record = [2, record[1], 0, record[2]]
    if (
        len(record) != 4
        or record[0] != 2
        or not _valid_history(record[1], record[2])
        or revision in record[1]
    ):
        raise ValueError("Unsupported AnkiSync revision. Check for an Ankimon update.")
    _, history, depth, game = record
    return game, _summary(game, revision, history, depth)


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
    can_receive: bool
    overlap: int = 0

    @property
    def incoming(self):
        return any(h.id != self.base for h in self.heads)

    @property
    def elsewhere(self):
        """Another computer replaced this save, and nobody has played here since."""
        return (
            self.incoming
            and not self.changed
            and bool(self.base)
            and len(self.heads) == 1
            and not self.heads[0].continues(self.base)
        )

    @property
    def conflict(self):
        return len(self.heads) > 1 or (
            self.incoming and (self.changed or not self.heads[0].continues(self.base))
        )


def _lineage(revisions):
    # Keep direct parents even when old history ages out. Missing ancestry
    # costs an extra human comparison, never permission to overwrite a save.
    if len(revisions) > _MAX_HISTORY:
        raise ValueError("Too many conflicting saves to resolve safely.")
    ids = [r.id for r in revisions] + [p for r in revisions for p in r.history]
    return list(dict.fromkeys(ids))[:_MAX_HISTORY]


def paired_review_boundary(boundary, desktop, mobile):
    """Allow a phone a week to upload older answers. Never reopen a retired ID."""
    latest = max(desktop, default=0)
    for revlog_id, resolved in mobile:
        if not resolved and revlog_id > boundary:
            return boundary
        latest = max(latest, revlog_id)
    # Both peers compute the same cutoff from Anki's millisecond review IDs.
    return max(boundary, latest - 7 * 24 * 60 * 60 * 1000)


def _position(rid, history, depth, digest, token, game):
    cursor = dict(id=rid, history=history, depth=depth, digest=digest, token=token)
    queue = game["pending_mobile_battles"]
    cursor["queue_end"] = queue[-1][0] if queue else 0
    reviews = game["desktop_processed_reviews"]
    if reviews or queue:
        # The collection sync *after* publication can prune exactly these
        # desktop exclusions as it advances the watermark. Recognize that
        # one equivalent state, without ignoring any review or reward field.
        metadata = dict(game["metadata"])
        watermark = "mobile_revlog_watermark"
        boundary = int(metadata.get(watermark, 0))
        last = paired_review_boundary(
            boundary, (r[0] for r in reviews), ((r[1], r[7]) for r in queue)
        )
        if last > boundary:
            metadata[watermark] = str(last)
            settled = dict(
                game,
                metadata=sorted(metadata.items()),
                desktop_processed_reviews=[r for r in reviews if r[0] > last],
            )
            cursor["settled"] = _hash(_encode(settled))
    return cursor


def _changed(base, local, game):
    if not base:
        return True
    accepted = (base["digest"], base.get("settled"))
    if local.digest in accepted:
        return False
    # Two computers can discover the same phone answers at different times.
    # Only append-only, unresolved rows above the collection boundary are
    # reproducible. Keep every published row, desktop answer and reward in
    # the comparison. Even one changed or missing original row is a fork.
    queue = game["pending_mobile_battles"]
    end = base.get("queue_end")
    if end is None or not queue or queue[-1][0] <= end:
        return True
    watermark = int(dict(game["metadata"]).get("mobile_revlog_watermark", 0))
    desktop = dict(game["desktop_processed_reviews"])
    i = len(queue)
    while i and queue[i - 1][0] > end:
        row = queue[i - 1]
        if row[1] <= watermark or row[1] in desktop or row[7] or row[8] is not None:
            return True
        i -= 1
    original = dict(game, pending_mobile_battles=queue[:i])
    return _hash(_encode(original)) not in accepted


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
        check_snapshot=None,
        pairing_seed=None,
    ):
        self.target = Path(target)
        self.media = Path(media)
        self.owner = owner
        self.account = account
        self.encounter = json.dumps(encounter) if encounter is not None else None
        self.check_snapshot = check_snapshot
        self.pairing_seed = pairing_seed
        self.guard = publish_guard
        self.state = pairing_path(self.target)
        self.archive = self.media.parent / "ankimon-sync-history"
        self.shared = 0  # How many saves the last look found in media

    def _snapshot(self, path=None):
        result = _local(path or self.target, self.encounter)
        if self.check_snapshot:
            self.check_snapshot()
        return result

    def local(self):
        """This computer's save, without looking for a shared one."""
        return self._snapshot()[1]

    def disconnect(self):
        """Leave all revisions intact, including those on other computers."""
        self._check_pending()
        saves._private_directory(self.state.parent)
        self.guard(self.state.unlink)
        saves._fsync_directory(self.state.parent)

    def pairing_code(self):
        state = self._load()
        invitation = state.get("invitation")
        if invitation and self.pairing_seed is not None:
            try:
                seed = self.pairing_seed(create=False)
            except ValueError:
                seed = None  # damaged setting: fall back to the standalone code
            if seed and hmac.compare_digest(
                invitation_key(seed, invitation), state["code"]
            ):
                return format_pairing_code(invitation)
        # Older pairings and restored collections without the original seed
        # can still share the same game using its standalone 12-word code.
        return format_pairing_code(state["code"])

    def set_automatic(self, enabled):
        self._check_pending()
        state = self._load()
        state["automatic"] = enabled
        self._save(state)

    def _save(self, state):
        saves._private_directory(self.state.parent)
        _atomic(self.state, _encode(state), self.guard)

    def pause_if_foreign(self):
        """The add-on DB is machine-wide. After another profile has had a
        chance to play, require a new decision even back on the first profile.
        """
        data = _binding(self.target)
        positions = ("base", "pending", "sending")
        if data["owner"] != self.owner and any(k in data for k in positions):
            for key in positions:
                data.pop(key, None)
            self._save(data)

    def _load(self, *, finish_send=False):
        data = _binding(self.target)
        if data["owner"] != self.owner:
            raise ValueError(
                "This save is paired with a different profile or sync account."
            )
        self._key(data["code"])
        # If the process died after linking a packet, that packet is the
        # parent of our next edit. Only an authenticated file can advance us.
        sending = data.get("sending")
        if sending:
            rid = sending["id"]
            if not _HASH.fullmatch(rid):
                raise ValueError("Invalid pending AnkiSync revision.")
            path = self.media / (self.prefix + rid + ".bin")
            if os.path.lexists(path):
                revision = _unpack(self.key, path, rid)[1]
                if revision.digest != sending["digest"]:
                    raise ValueError("The last AnkiSync publication is damaged.")
                self._sent(data)
                if finish_send:
                    self._save(data)
        return data

    def check_pairing(self):
        """An approved review queue is valid only for the link that was scanned."""
        data = _binding(self.target)
        if data["owner"] != self.owner or self.key != self._pairing_key(data["code"]):
            raise ValueError("The pairing changed. Check AnkiSync again.")

    def _pairing_key(self, code):
        if not re.fullmatch("[a-f0-9]{32}", code):
            raise ValueError("Invalid stored AnkiSync pairing code.")
        if saves._is_link(self.media) or not self.media.is_dir():
            raise ValueError("Anki media folder is missing or linked.")
        return hmac.digest(
            bytes.fromhex(code), _encode([self.target.name, self.account]), "sha256"
        )

    def _key(self, code):
        self.key = self._pairing_key(code)
        self.prefix = "_ankimon_" + _hash(self.key)[:16] + "_"

    def _new_pairing(self, code, *, create):
        state = {"owner": self.owner, "code": code, "automatic": True}
        if len(code) == 16:
            # Six words identify the invitation. Only the matching Anki
            # collection can turn it into the full key used for save media.
            if self.pairing_seed is None:
                raise ValueError("Open the synced Anki collection to pair this game.")
            seed = self.pairing_seed(create=create)
            if seed is None:
                raise ValueError(
                    "The shared save hasn’t arrived yet. Sync Anki on the computer that "
                    "shares it, then join again."
                )
            state["invitation"] = code
            state["code"] = invitation_key(seed, code)
        self._key(state["code"])
        return state

    @staticmethod
    def new_code():
        """Preview six words without pairing the game or changing Anki."""
        return format_pairing_code(secrets.token_hex(8))

    def create(self, *, invitation=None):
        """Start a new independent line. Joining never calls this."""
        self._check_unpaired()
        display = self.new_code() if invitation is None else invitation
        code = parse_pairing_code(display)
        if len(code) != 16:
            raise ValueError("A new pairing requires six words.")
        snapshot = self._snapshot()
        state = self._new_pairing(code, create=True)
        self._send(state, *snapshot, [])
        return display

    def join(self, code):
        self._check_unpaired()
        state = self._new_pairing(parse_pairing_code(code), create=False)
        if not self._scan():
            raise ValueError(
                "No matching save. Check the code, save mode and media sync on both computers."
            )
        self._save(state)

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
        self.shared = len(paths)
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

    def _send(self, state, game, local, token, history, depth=0):
        if not local.caught or not any(row[1] for row in game["captured_pokemon"]):
            raise ValueError("Choose a main Pokémon before sharing this save.")
        if not _valid_history(history, depth):
            raise ValueError(
                "Invalid AnkiSync history. Reconnect with your pairing code."
            )
        packet = _pack(self.key, game, history, depth)
        rid = _hash(packet)
        cursor = _position(rid, history, depth, local.digest, token, game)
        first = not self.state.exists()
        state["sending"] = cursor
        self._save(state)
        if first:
            saves._fsync_directory(self.state.parent.parent)
        _atomic(
            self.media / (self.prefix + rid + ".bin"),
            packet,
            self.guard,
            immutable=True,
        )
        self._sent(state)
        self._save(state)
        return True

    @staticmethod
    def _sent(state):
        state["base"] = state.pop("sending")
        state.pop("pending", None)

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
        state = self._load(finish_send=True)
        game, local, token = self._snapshot()
        base = self._base(state, token)
        if not base:
            # An interrupted first publication has a key but no base. Joining
            # another computer never creates an outgoing publication record.
            sending = state.get("sending")
            if sending and not sending["history"] and sending["token"] == token:
                return self._send(state, game, local, token, [])
            return False
        if base.get("resolve"):
            return self._send(state, game, local, token, base["resolve"])
        if not _changed(base, local, game):
            return False
        history = [base["id"], *base["history"]][:_MAX_HISTORY]
        depth = min(len(history), base.get("depth", 0) + 1)
        return self._send(state, game, local, token, history, depth)

    def inspect(self, *, history=False):
        self._check_pending()
        state = self._load()
        game, local, token = self._snapshot()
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
            # The newest first. After a conflict the lineage has one computer's saves
            # after all of the other's, so it only orders those of the same time.
            order = {rid: at for at, rid in enumerate(_lineage(heads))}
            older.sort(key=lambda r: (-r.played, order.get(r.id, len(order))))
        changed = _changed(base, local, game)
        base_id = base["id"] if base else ""
        pending = state.get("pending")
        overlap = 0
        queue = game["pending_mobile_battles"]
        if (
            not changed
            and len(heads) == 1
            and heads[0].continues(base_id)
            and queue
            and queue[-1][0] > base.get("queue_end", queue[-1][0])
        ):
            # If a peer already pruned desktop IDs, an older local discovery
            # might be a real phone answer or a desktop turn. Never silently
            # discard it or pay it twice. Ask which ledger to keep.
            uncertain = [
                r
                for r in queue
                if r[0] > base["queue_end"] and r[1] <= heads[0].watermark
            ]
            if uncertain:
                incoming, _ = _unpack(self.key, self._media_path(heads[0]), heads[0].id)
                overlap = len(_unclaimed(uncertain, incoming))
        can_receive = (
            not changed
            and not overlap
            and len(heads) == 1
            and heads[0].continues(base_id)
            and state.get("automatic") is True
            and not base.get("resolve")
            # A cancelled manual install must stay cancelled. An interrupted
            # automatic transaction can retry after all the same checks.
            and (pending is None or pending == base or pending.get("automatic") is True)
        )
        return View(
            local, heads, base_id, changed, token, tuple(older), can_receive, overlap
        )

    def _media_path(self, revision):
        return self.media / (self.prefix + revision.id + ".bin")

    def receive_at_startup(self):
        """Before building game objects, advance a clean save in one SQLite transaction.

        An interrupted automatic check must never arm a future import. Take the
        same recovery snapshot as manual import, then commit only the shared
        rows and a token identifying this exact installation.
        """
        if saves.pending_import_info(self.target) or not automatic_enabled(self.target):
            return None
        if saves._is_link(self.target):
            raise ValueError("Linked saves cannot receive automatic updates.")
        if Path(str(self.target) + "-journal").is_file():
            # The read-only inspection can't roll back a crashed SQLite writer.
            saves._recover_hot_journal(self.target, deadline=time.monotonic() + 1)
        view = self.inspect()
        if self.recognize(view):
            view = self.inspect()
        if not view.can_receive:
            return None
        chosen = view.heads[0]
        game, _ = _unpack(self.key, self._media_path(chosen), chosen.id)
        token = secrets.token_hex(16)
        # Identical retries use the importer's bounded retry history. A new
        # installation token or a different game always gets its own folder.
        attempt = _hash(_encode([view.token, view.local.digest, chosen.id]))[:32]
        recovery = self.target.parent / "ankimon_recovery" / f"pre-import-{attempt}"

        def check(_db):
            self.guard(lambda: None)
            if self.inspect() != view:
                raise ValueError("Saves changed during automatic sync. Check again.")
            # A crash on either side of commit leaves exactly one matching
            # cursor. No other process can confuse a failed write with a win.
            state = self._load()
            carry = _carry(_db, game, self._base(state, view.token).get("queue_end"))
            self._remember(state, view, chosen, token, game, automatic=True)
            return carry

        _install(
            self.target,
            game,
            token,
            recovery / self.target.name,
            time.monotonic() + 5,
            check,
            guard=self.guard,
        )
        return chosen

    def _remember(self, state, view, chosen, token, game, *, automatic=False):
        cursor = _position(
            chosen.id, chosen.history, chosen.depth, chosen.digest, token, game
        )
        if automatic:
            cursor["automatic"] = True
        elif view.heads != (chosen,):
            cursor["resolve"] = _lineage(view.heads)
        elif not view.changed and chosen.continues(view.base):
            cursor["carry_after"] = self._base(state, view.token).get("queue_end")
        # Cancelling a second import must leave the last *installed* cursor.
        state["base"] = self._base(state, view.token)
        state["pending"] = cursor
        state.pop("sending", None)
        self._save(state)

    def recognize(self, view):
        """Take this same game as our own when it comes back under another name.

        A computer that picks our save in a conflict shares it as a new revision.
        Nothing differs, so there is nothing to ask. True if that was the case.
        """
        if not view.elsewhere:
            return False
        state = self._load()
        base = self._base(state, view.token)
        if base.get("resolve"):
            return False  # The player went back to this save on purpose.
        head = view.heads[0]
        for rid in (head.id, *head.history[: head.depth]):
            path = self.media / (self.prefix + rid + ".bin")
            if not path.exists():
                continue  # Cleared
            same = _unpack(self.key, path, rid)[1]
            if same.digest == base["digest"]:
                moved = dict(base, id=rid, history=same.history, depth=same.depth)
                state["pending" if state.get("pending") == base else "base"] = moved
                self._save(state)
                return True
        return False

    def clear_old(self, keep, view=None):
        """Delete all but the newest ``keep`` earlier saves. Anki's next sync deletes
        them on the other computers. Never touch forks or unverified files.

        ``view`` is what the player saw when they agreed.
        """
        now = self.inspect(history=True)
        if view not in (None, now) or now.incoming or len(now.heads) != 1:
            raise ValueError("Your saves changed. Open Earlier saves again.")
        old = now.older[keep:]
        for revision in old:
            path = self._media_path(revision)
            # Ankimon used to move old saves to the second folder.
            for kept in (path, self.archive / path.name):
                if os.path.lexists(kept):
                    self._delete(kept, revision.id)
        return len(old)

    def _delete(self, path, rid):
        changed = "An earlier save changed while it was being cleared."
        if saves._is_link(path) or not path.is_file():
            raise ValueError(changed)
        with path.open("rb") as handle:
            original = os.fstat(handle.fileno())
            packet = handle.read(_MAX_FILE + 1)
        if _hash(packet) != rid:
            raise ValueError(changed)

        def remove():
            if not os.path.samestat(original, path.lstat()):
                raise ValueError(changed)
            path.unlink()

        saves._retry_on_file_lock(lambda: self.guard(remove))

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
            game, local, token = self._snapshot()
            if local != view.local or token != view.token:
                raise ValueError("Local save changed. Check again.")
            history = _lineage(view.heads)
            base = self._base(state, token)
            if base and base["id"] not in history:
                history = list(dict.fromkeys([base["id"], *history, *base["history"]]))[
                    :_MAX_HISTORY
                ]
            depth = 0
            if base and not view.incoming and view.heads and not base.get("resolve"):
                depth = min(len(history), base.get("depth", 0) + 1)
            return self._send(state, game, local, token, history, depth)
        chosen = next(r for r in view.heads + view.older if r.id == selected)
        path = self._media_path(chosen)
        if not path.exists() and chosen in view.older:
            path = self.archive / path.name
        game, _ = _unpack(self.key, path, chosen.id)
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "local.db"
            saves._snapshot(self.target, copy)
            _, local, token = self._snapshot(copy)
            if local != view.local or token != view.token:
                raise ValueError("Local save changed. Check again.")
            guard = local_guard(copy, encounter=self.encounter)
            with closing(sqlite3.connect(copy)) as db, db:
                _replace(db, game)

            def prepare_sync(token):
                self._remember(state, view, chosen, token, game)
                return guard

            return saves.stage_import(
                copy,
                self.target,
                sanitize_credentials=False,
                prepare_sync=prepare_sync,
                publish_guard=self.guard,
                operation=operation,
            )


def pairing_path(target):
    target = Path(target)
    return target.parent / "ankimon_sync" / (target.name + ".json")


def _binding(target):
    path = pairing_path(target)
    if saves._is_link(path.parent) or saves._is_link(path):
        raise ValueError("Linked AnkiSync preferences are not supported.")
    if not path.is_file() or path.stat().st_size > 256 * 1024:
        raise ValueError("Invalid AnkiSync preferences.")
    return json.loads(path.read_bytes())


def automatic_enabled(target):
    try:
        return _binding(target).get("automatic") is True
    except (OSError, ValueError, AttributeError, RecursionError):
        # The normal sync menu must still be able to disconnect a bad pairing.
        return False
