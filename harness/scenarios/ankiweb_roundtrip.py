"""Opt-in integration check against Anki's own local sync server, no real account.

Run with the project's test requirements: python -m harness.scenarios.ankiweb_roundtrip
"""

import os
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import closing, contextmanager
from functools import partial
from pathlib import Path

from harness.bootstrap import bootstrap, quiet


@contextmanager
def server(root):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        host, port = sock.getsockname()
    env = dict(
        os.environ,
        SYNC_HOST=host,
        SYNC_PORT=str(port),
        SYNC_USER1="test:temporary",
        SYNC_BASE=str(root / "server"),
        RUST_LOG="warn",
    )
    process = subprocess.Popen(
        [sys.executable, "-m", "anki.syncserver"], env=env, cwd=root
    )
    try:
        for _ in range(100):
            if process.poll() is not None:
                raise RuntimeError("Local Anki server failed to start")
            try:
                with socket.create_connection((host, port), timeout=0.2):
                    break
            except OSError:
                time.sleep(0.05)
        else:
            raise TimeoutError("Local Anki server did not become ready")
        yield f"http://{host}:{port}/"
    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def run(root, url):
    from anki.collection import Collection

    from Ankimon import save_import
    from Ankimon.functions import mobile_sync, mobile_undo
    from Ankimon.pyobj.database_manager import AnkimonDB
    from Ankimon.save_sync import SyncStore
    from Ankimon.sync_code import collection_seed

    def pairing_seed(path, *, create):
        with closing(Collection(str(path))) as col:
            return collection_seed(col, create=create)

    def sync(peer):
        col = Collection(str(peer.media.parent / "collection.anki2"))
        try:
            auth = col.sync_login("test", "temporary", url)
            auth.endpoint = url
            current = hasattr(col, "full_upload_or_download")
            if current:
                result = col.sync_collection(auth, False)
            else:
                # Match aqt.sync on 2.1.66. That version keeps a transaction
                # open while studying and releases it around collection sync.
                col.save(trx=False)
                try:
                    result = col.sync_collection(auth)
                finally:
                    col.db.begin()
            if result.required != result.NO_CHANGES:
                col.close_for_full_sync()
                if current:
                    col.full_upload_or_download(
                        auth=auth, server_usn=None, upload=peer is a
                    )
                else:
                    (col.full_upload if peer is a else col.full_download)(auth)
                col.reopen(after_full_sync=True)
            col.sync_media(auth)
            # In 2.1.66 sync_media itself blocks until the transfer finishes.
            status = getattr(col, "media_sync_status", None)
            start = time.monotonic()
            while status and status().active:
                if time.monotonic() - start > 30:
                    raise TimeoutError("Local Anki media sync stalled")
                time.sleep(0.05)
            assert not col.media.check().unused
        finally:
            col.close()

    peers = []
    for index in range(3):
        directory = root / f"desktop-{index}"
        media = directory / "collection.media"
        media.mkdir(parents=True)
        peer = SyncStore(
            directory / "ankimon.db",
            media,
            str(index),
            pairing_seed=partial(pairing_seed, directory / "collection.anki2"),
        )
        with quiet():
            db = AnkimonDB(db_path=peer.target)
            db.set_config_value("trainer.cash", 100 + index)
            db.save_main_pokemon(
                {"individual_id": "abc", "name": "eevee", "id": 133, "level": 5}
            )
            db.close()
        peers.append(peer)
    a, b, c = peers
    # The second computer can sync on open while the words are being copied.
    # Creating the pairing setting too early can lose it to that newer sync.
    # The third computer arrives later and needs a full download.
    sync(a)
    code = a.new_code()
    assert len(code.split()) == 6
    assert not a.state.exists() and a.pairing_seed(create=False) is None
    sync(b)
    assert a.create(invitation=code) == code
    sync(a)
    assert a.pairing_code() == code
    sync(b)
    b.join(code)
    assert b.inspect().heads[0].cash == 100
    assert b.inspect().local.cash == 101
    # Offline selection and play on different machines before either uploads.
    b.choose(b.inspect(), None)
    db = AnkimonDB(db_path=a.target)
    db.set_config_value("trainer.cash", 99)
    db.close()
    assert a.publish()
    sync(a)
    sync(b)
    sync(c)
    c.join(code)
    for peer in (a, b, c):
        sync(peer)
        view = peer.inspect()
        assert view.conflict and sorted(h.cash for h in view.heads) == [99, 101], view
    b.choose(b.inspect(), None)
    sync(b)
    sync(a)
    assert [h.cash for h in a.inspect().heads] == [101]
    assert b.archive_old(b.inspect(history=True)) == 1
    sync(b)
    for peer in (a, c):
        sync(peer)
        assert len(list(peer.media.glob("_ankimon_*.bin"))) == 3
        assert [h.cash for h in peer.inspect().heads] == [101]
    assert len(b.inspect(history=True).older) == 3
    # A decision is never a silent continuation. Explicitly adopt it,
    # simulate a restart, and continue the resulting game on another client.
    assert not a.receive_at_startup()
    choice = a.inspect()
    a.choose(choice, choice.heads[0].id)
    delattr(sys, save_import._PROCESS_ATTRIBUTE)
    assert save_import.commit_pending_import(a.target)
    db = AnkimonDB(db_path=b.target)
    db.set_config_value("trainer.cash", 41)
    db.close()
    assert b.publish()
    sync(b)
    sync(a)
    assert a.receive_at_startup().cash == 41
    assert a.inspect().local.digest == b.inspect().local.digest
    assert not a.publish() and not a.receive_at_startup()

    # Collection sync can show the same phone answers on both computers
    # before media arrives. Only the dismissal and Undo create revisions.
    reviews = [
        dict(id=1_760_000_000_000 + i, cid=7, ease=3, time=500, type=1)
        for i in range(12)
    ]
    for peer in (a, b):
        with closing(AnkimonDB(db_path=peer.target)) as db:
            assert db.queue_mobile_battles(reviews) == 12
        assert not peer.publish()
    with closing(AnkimonDB(db_path=b.target)) as db:
        assert mobile_sync.dismiss_mobile_reviews(db) == 12
    assert b.publish()
    sync(b)
    sync(a)
    assert a.receive_at_startup()
    with closing(AnkimonDB(db_path=a.target)) as db:
        assert db.get_pending_mobile_count() == 0
        assert mobile_undo.undo(db, mobile_undo.latest(db)["id"]) == 12
    assert a.publish()
    sync(a)
    sync(b)
    assert b.receive_at_startup().pending == 12
    assert a.inspect().local.digest == b.inspect().local.digest
    assert not b.publish()
    print(
        "Real Anki media: fork, resolution, archive, automatic handoff, mobile Undo and Check Media passed"
    )


if __name__ == "__main__":
    cwd = os.getcwd()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        bootstrap(tmp)
        try:
            with server(root) as endpoint:
                run(root, endpoint)
        finally:
            os.chdir(cwd)
