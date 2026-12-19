"""Opt-in integration check against Anki's own local sync server, no real account.

Run with the project's test requirements: python -m harness.scenarios.ankiweb_roundtrip
"""

import os
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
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
    from Ankimon.pyobj.database_manager import AnkimonDB
    from Ankimon.save_sync import SyncStore

    def sync(peer):
        col = Collection(str(peer.media.parent / "collection.anki2"))
        try:
            auth = col.sync_login("test", "temporary", url)
            auth.endpoint = url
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
        peer = SyncStore(directory / "ankimon.db", media, str(index))
        with quiet():
            db = AnkimonDB(db_path=peer.target)
            db.set_config_value("trainer.cash", 100 + index)
            db.save_main_pokemon(
                {"individual_id": "abc", "name": "eevee", "id": 133, "level": 5}
            )
            db.close()
        peers.append(peer)
    a, b, c = peers
    code = a.create()
    sync(a)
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
    print(
        "Real Anki media: three clients, fork, resolution, archive, automatic handoff and Check Media passed"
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
