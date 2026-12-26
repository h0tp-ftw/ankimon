"""Seeded, out-of-order Anki media delivery between independent SQLite saves.

Check the whole-save contract. Independent battle lines are *choices*. A
counter from either one must never be added to, or silently replace, the other.
Run standalone with a larger seed count for longer runs.
"""

import random
import secrets
import sqlite3
import sys
import tempfile
from contextlib import closing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from harness.bootstrap import bootstrap, quiet


def exercise(root, seed):
    from Ankimon import save_import
    from Ankimon.pyobj.database_manager import AnkimonDB
    from Ankimon.save_sync import SyncStore

    rng = random.Random(seed)
    peers = []
    network = {}
    collection_key = secrets.token_bytes(32)

    def exchange(peer, full=False):
        for path in peer.media.iterdir():
            data = path.read_bytes()
            assert data and path.name.isascii() and path.name == path.name.lower()
            assert path.name.startswith("_") and len(path.name) <= 120
            assert network.setdefault(path.name, data) == data
        incoming = list(network)
        rng.shuffle(incoming)
        for name in incoming if full else incoming[: rng.randrange(len(incoming) + 1)]:
            (peer.media / name).write_bytes(network[name])

    def play(peer, delta):
        with closing(sqlite3.connect(peer.target)) as db, db:
            db.execute(
                "UPDATE config SET value=CAST(value AS INTEGER)+? WHERE key='trainer.cash'",
                (delta,),
            )

    def accept(peer, selected, *, cancel=False):
        view = peer.inspect()
        before = peer.target.read_bytes()
        info = peer.choose(view, selected)
        assert peer.target.read_bytes() == before
        assert not save_import.commit_pending_import(peer.target)
        if cancel:
            assert save_import.cancel_pending_import(peer.target)
            assert peer.target.read_bytes() == before
            return
        # Simulate a restart inside this disposable harness process. Separate
        # subprocess tests exercise the same path with actual process lifetimes.
        delattr(sys, save_import._PROCESS_ATTRIBUTE)
        assert save_import.commit_pending_import(peer.target)
        assert info["recovery_path"].is_file()

    for n in range(3):
        folder = root / str(n)
        media = folder / "collection.media"
        media.mkdir(parents=True)
        peer = SyncStore(
            folder / "ankimon.db",
            media,
            str(n),
            pairing_seed=lambda *, create: collection_key,
        )
        db = AnkimonDB(db_path=peer.target)
        db.set_config_value("trainer.cash", 100 + n)
        db.save_main_pokemon(
            {"individual_id": "abc", "name": "eevee", "id": 133, "level": 5}
        )
        db.close()
        if not peers:
            code = peer.create()
            exchange(peer, True)
            base = peer.inspect().heads[0].id
        else:
            exchange(peer, True)
            peer.join(code)
            assert not peer.publish()  # joining never sends the starter
            accept(peer, base)
        peers.append(peer)

    # One side spends money. A new balance can be lower. Deliver an
    # arbitrary subset of the chain first, then the rest in any order.
    owner = rng.choice(peers)
    for _ in range(3):
        play(owner, -1)
        assert owner.publish()
        exchange(owner)
    for peer in peers:
        exchange(peer)
        peer.receive_at_startup()
        exchange(peer, True)
        peer.receive_at_startup()
        assert peer.inspect().local.cash == 97
        assert not peer.publish()

    # Offline, even identical trainer levels and catch counts can hide a fork.
    balances = [97] * len(peers)
    for i in [0, 1, 2] + [rng.randrange(3) for _ in range(15)]:
        peer = peers[i]
        delta = rng.randint(1, 30)
        play(peer, delta)
        balances[i] += delta
        assert peer.publish()
        assert not peer.publish()
        exchange(peer)
        exchange(rng.choice(peers))
    for peer in peers:
        exchange(peer, True)
    for i, peer in enumerate(peers):
        view = peer.inspect()
        assert view.conflict and len(view.heads) == 3
        assert peer.receive_at_startup() is None
        assert view.local.cash == balances[i]
        assert sorted(h.cash for h in view.heads) == sorted(balances)
    # Explicitly prefer one line, including when it has less cash. Resurrect
    # every superseded file, with arbitrary order and repeated deliveries.
    winner = rng.randrange(3)
    p = peers[winner]
    p.choose(p.inspect(), None)
    exchange(p, True)
    for peer in peers:
        exchange(peer, True)
        view = peer.inspect()
        assert len(view.heads) == 1
        if peer is not p:
            assert peer.receive_at_startup() is None  # resolution, not a continuation
            if rng.choice((True, False)):
                accept(peer, view.heads[0].id, cancel=True)
                assert peer.inspect() == view
            accept(peer, view.heads[0].id)
        assert peer.inspect().local.cash == balances[winner]
        assert not peer.publish()
        assert not peer.inspect().incoming

    # An archive is local. Simulate another computer returning with every
    # retired file and the first losing its entire *media* index and folder.
    peer, other = rng.sample(peers, 2)
    assert peer.archive_old(peer.inspect(history=True))
    for path in peer.media.iterdir():
        path.unlink()
    assert not peer.inspect().heads and not peer.publish()
    exchange(peer, True)
    assert not peer.inspect().incoming
    # A different Anki profile and a manual restore each invalidate the
    # original publication position, even if the game looks more advanced.
    SyncStore(peer.target, peer.media, "foreign").pause_if_foreign()
    with closing(sqlite3.connect(other.target)) as db, db:
        db.execute("INSERT OR REPLACE INTO metadata VALUES ('import_token','restore')")
    for device in (peer, other):
        play(device, rng.randint(1, 100))
        assert not device.publish()
        view = device.inspect()
        assert view.conflict
        accept(device, view.heads[0].id)
    assert len({p.inspect().local.digest for p in peers}) == 1
    assert not any(p.publish() for p in peers)


if __name__ == "__main__":
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    with tempfile.TemporaryDirectory() as tmp, quiet():
        bootstrap(tmp)
        for seed in range(count):
            exercise(Path(tmp) / str(seed), seed)
    print(f"{count} seeded three-desktop save sync scenarios passed")
