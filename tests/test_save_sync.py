"""Exercise real SQLite, the media format and the restart-only handoff."""

import hashlib
import hmac
import json
import os
import sqlite3
import subprocess
import sys
import zlib
from contextlib import closing
from pathlib import Path

import pytest

from Ankimon import save_import, save_sync
from Ankimon.functions.badges_functions import SECRET_BADGES
from Ankimon.pyobj.database_manager import AnkimonDB
from Ankimon.save_sync import SyncStore
from Ankimon.sync_code import format_pairing_code, parse_pairing_code

TEST_SEED = bytes(range(32))


def make_peer(folder, cash, name="ankimon.db", media=None, wal=False):
    folder.mkdir()
    if media is None:
        media = folder / "collection.media"
        media.mkdir()
    peer = SyncStore(
        folder / name, media, folder.name, pairing_seed=lambda *, create: TEST_SEED
    )
    db = AnkimonDB(db_path=peer.target, wal=wal)
    db.save_main_pokemon(
        {"individual_id": "abc", "name": "eevee", "id": 133, "level": 5}
    )
    db.save_all_config(
        {
            "trainer.cash": cash,
            "leaderboard.api_key": f"secret-{cash}",
            "leaderboard.username": f"login-{cash}",
            "gui.language": f"lang-{cash}",
        }
    )
    db.set_user_data("api_key", f"legacy-{cash}")
    db.set_user_data("custom", "unknown-private-key")
    db.set_user_data("ankimon_pity_trackers", {"rare": cash})
    db.set_mobile_watermark(cash)
    db.record_desktop_processed_review(cash + 1, 1234)
    db.close()
    return peer


@pytest.fixture
def peers(tmp_path):
    a = make_peer(tmp_path / "a", 200)
    b = make_peer(tmp_path / "b", 100, media=a.media)
    b.join(a.create())
    return a, b


@pytest.mark.parametrize(
    "hex_byte, repeated, last",
    [("00", "abandon", "about"), ("ff", "zoo", "wrong")],
)
def test_legacy_pairing_words_match_bip39_vectors(hex_byte, repeated, last):
    raw = hex_byte * 16
    words = [repeated] * 11 + [last]
    code = "\n".join("-".join(words[i : i + 3]) for i in range(0, 12, 3))
    assert format_pairing_code(raw).split() == words
    assert parse_pairing_code(code) == raw
    assert parse_pairing_code(" ".join(words)) == raw
    assert parse_pairing_code("\r\n".join(words).upper()) == raw
    assert parse_pairing_code("-".join(words)) == raw


@pytest.mark.parametrize(
    "raw, code",
    [
        ("00" * 8, "abandon abandon abandon\nabandon abandon able"),
        ("ff" * 8, "zoo zoo zoo\nzoo zoo zebra"),
        ("0ab75a47cde2bf32", "apple river music\norange cloud october"),
    ],
)
def test_six_word_pairing_format(raw, code):
    assert format_pairing_code(raw) == code
    assert parse_pairing_code(code) == raw
    assert parse_pairing_code(" - ".join(code.upper().split())) == raw
    assert parse_pairing_code("\r\n".join(code.split())) == raw


def test_words_and_legacy_code_join_the_same_authenticated_save(tmp_path, monkeypatch):
    original = make_peer(tmp_path / "original", 42)
    monkeypatch.setattr(save_sync.secrets, "token_hex", lambda size: "00" * size)
    code = original.create()
    raw = json.loads(original.state.read_bytes())["code"]
    assert code == original.pairing_code() == format_pairing_code("00" * 8)
    assert len(raw) == 32 and len(code.split()) == 6
    for name, entry in (
        ("words", code.upper().replace("\n", "\r\n")),
        ("bip39", format_pairing_code(raw)),
        ("old", raw),
        ("grouped", raw[:16].upper() + "-" + raw[16:]),
    ):
        peer = make_peer(tmp_path / name, 0, media=original.media)
        if name != "words":
            peer.pairing_seed = None  # legacy keys predate the collection setting
        peer.join(entry)
        assert peer.pairing_code() == (
            code if name == "words" else format_pairing_code(raw)
        )
        assert peer.key == original.key
        assert peer.inspect().heads[0].cash == 42
        assert json.loads(peer.state.read_bytes())["code"] == raw


def test_malformed_pairing_seed_falls_back_to_standalone_code(tmp_path, monkeypatch):
    original = make_peer(tmp_path / "original", 42)
    monkeypatch.setattr(save_sync.secrets, "token_hex", lambda size: "00" * size)
    original.create()
    raw = json.loads(original.state.read_bytes())["code"]

    def damaged(*, create):
        raise ValueError("Invalid AnkiSync pairing data.")

    original.pairing_seed = damaged
    assert original.pairing_code() == format_pairing_code(raw)


@pytest.mark.parametrize(
    "entry, error",
    [
        ("abandon-abandon-about", "all six words"),
        ("abandon " * 5, "all six words"),
        ("apple river typo orange cloud october", "word 3"),
        ("abandon " * 5 + "typo", "word 6"),
        ("abandon " * 6, "spelling and order"),
        ("abandon " * 5 + "able", "No matching save"),
        ("abandon " * 11 + "typo", "word 12"),
        ("abandon " * 12, "spelling and order"),
        ("abandon " * 11 + "about", "No matching save"),
    ],
)
def test_invalid_pairing_does_not_bind_or_publish(tmp_path, entry, error):
    peer = make_peer(tmp_path / "peer", 10)
    with pytest.raises(ValueError, match=error):
        peer.join(entry)
    assert not peer.state.exists()
    assert not list(peer.media.iterdir())


def boot(peer, success=True):
    code = """
import sys
from pathlib import Path
from harness.bootstrap import bootstrap
bootstrap(sys.argv[1])
from Ankimon.save_import import commit_pending_import
assert commit_pending_import(Path(sys.argv[2]))
"""
    proc = subprocess.run(
        [sys.executable, "-c", code, str(peer.target.parent), str(peer.target)],
        check=False,
        text=True,
        capture_output=True,
        timeout=20,
        cwd=Path(__file__).resolve().parents[1],
    )
    assert proc.returncode == (0 if success else 1), proc.stderr
    return proc.stderr


def change(peer, cash):
    with sqlite3.connect(peer.target) as db:
        db.execute("UPDATE config SET value=? WHERE key='trainer.cash'", (str(cash),))


def test_only_game_state_travels_and_local_preferences_survive(peers):
    a, b = peers
    (path,) = a.media.iterdir()
    raw = zlib.decompress(path.read_bytes()[32:])
    for private in (
        "secret-200",
        "login-200",
        "legacy-200",
        "lang-200",
        "unknown-private-key",
        a.pairing_code(),
        json.loads(a.state.read_bytes())["code"],
        "CREATE TABLE",
    ):
        assert private.encode() not in raw

    view = b.inspect()
    assert view.incoming
    before = b.target.read_bytes()
    info = b.choose(view, view.heads[0].id)
    assert before == b.target.read_bytes()
    assert not b.publish()
    assert not save_import.commit_pending_import(b.target)
    boot(b)
    assert not b.publish()
    assert not b.inspect().incoming
    assert b.inspect().local.digest == a.inspect().local.digest
    db = AnkimonDB(db_path=b.target)
    assert db.get_config_value("trainer.cash") == 200
    assert db.get_config_value("leaderboard.api_key") == "secret-100"
    assert db.get_config_value("gui.language") == "lang-100"
    assert db.get_user_data("ankimon_pity_trackers") == {"rare": 200}
    assert db.get_mobile_watermark() == 200
    assert db.get_desktop_processed_revlog_ids() == {201}
    assert not save_import.rebase_after_import(db, None)
    db.close()
    assert save_sync._local(info["recovery_path"])[1].cash == 100


def test_cancel_or_late_local_changes_do_not_advance_or_rewind(peers):
    _a, b = peers
    v = b.inspect()
    b.choose(v, v.heads[0].id)
    change(b, 800)
    assert "Local progress changed" in boot(b, False)
    assert save_sync._local(b.target)[1].cash == 800
    assert save_import.cancel_pending_import(b.target)
    assert not b.publish()
    assert b.inspect().incoming


def test_stale_choice_local_and_peer(peers):
    a, b = peers
    v = b.inspect()
    change(a, 10)
    a.publish()
    with pytest.raises(ValueError, match="changed"):
        b.choose(v, v.heads[0].id)
    v = b.inspect()
    change(b, 777)
    with pytest.raises(ValueError, match="changed"):
        b.choose(v, None)
    assert not save_import.pending_import_info(b.target)


def test_restore_requires_new_decision(peers):
    a, _b = peers
    with sqlite3.connect(a.target) as db:
        db.execute("INSERT INTO metadata VALUES ('import_token','restored')")
    change(a, 500)
    assert not a.publish()
    assert a.inspect().conflict
    assert len(list(a.media.iterdir())) == 1


def test_peer_resolution_only_supersedes_branches_after_install(peers):
    a, b = peers
    view = b.inspect()
    b.choose(view, view.heads[0].id)
    boot(b)
    change(a, 600)
    change(b, 30)
    a.publish()
    b.publish()
    fork = b.inspect()
    assert fork.conflict
    chosen = next(h for h in fork.heads if h.cash == 600)
    b.choose(fork, chosen.id)
    assert a.inspect().conflict
    boot(b)
    assert b.publish()
    assert not b.publish()
    assert [r.cash for r in a.inspect().heads] == [600]
    assert {30, 200, 600} == {r.cash for r in a.inspect(history=True).older}


@pytest.mark.parametrize(
    "kind",
    [
        "empty",
        "torn",
        "forged",
        "new_version",
        "trailing",
        # The linked download is a symlink; Windows denies creating those.
        pytest.param(
            "linked",
            marks=pytest.mark.skipif(
                os.name == "nt", reason="creating symlinks needs privileges on Windows"
            ),
        ),
        "oversize",
    ],
)
def test_bad_download_never_votes_or_replaces(kind, peers, monkeypatch):
    a, b = peers
    (path,) = a.media.iterdir()
    data = path.read_bytes()
    local = b.target.read_bytes()
    path.unlink()
    if kind == "linked":
        other = a.target.parent / "other"
        other.write_bytes(data)
        path.symlink_to(other)
    elif kind == "oversize":
        path.write_bytes(data)
        monkeypatch.setattr(save_sync, "_MAX_RAW", 10)
    elif kind in ("new_version", "trailing", "forged"):
        body = (
            zlib.compress(b"[2,[],{}]")
            if kind == "new_version"
            else data[32:] + b"junk"
        )
        key = b"forged" if kind == "forged" else a.key
        data = hmac.digest(key, body, "sha256") + body
        (a.media / (a.prefix + hashlib.sha256(data).hexdigest() + ".bin")).write_bytes(
            data
        )
    else:
        path.write_bytes(b"" if kind == "empty" else data[:-1])
    with pytest.raises(ValueError):
        b.inspect()
    assert b.target.read_bytes() == local
    assert not save_import.pending_import_info(b.target)


def test_mode_account_and_profile_are_isolated(tmp_path, peers):
    a, _b = peers
    dev = make_peer(tmp_path / "dev", 500, "ankimonDEV.db", a.media)
    with pytest.raises(ValueError, match="No matching"):
        dev.join(a.pairing_code())
    dev.account = "other"
    dev.create()
    assert len(a.inspect().heads) == 1
    other = SyncStore(a.target, a.media, "wrong")
    change(a, 301)
    with pytest.raises(ValueError, match="different profile"):
        other.publish()
    assert len(list(a.media.iterdir())) == 2


def interrupt_checkpoint(peer, patch):
    save = peer._save

    def stop(state):
        if "sending" not in state:
            raise OSError("after publication")
        save(state)

    patch.setattr(peer, "_save", stop)


def test_failing_to_record_outgoing_revision_blocks_publication(peers, monkeypatch):
    a, _b = peers
    change(a, 201)
    original = a.state.read_bytes()
    with monkeypatch.context() as patch:
        patch.setattr(a, "_save", lambda *_: (_ for _ in ()).throw(OSError("no space")))
        with pytest.raises(OSError):
            a.publish()
    assert a.state.read_bytes() == original
    assert len(list(a.media.iterdir())) == 1
    assert a.publish()


@pytest.mark.parametrize("edit", [False, True])
def test_recover_publication_before_a_second_edit(peers, monkeypatch, edit):
    a, _b = peers
    change(a, 201)
    with monkeypatch.context() as patch:
        interrupt_checkpoint(a, patch)
        with pytest.raises(OSError, match="after publication"):
            a.publish()
    files = {p: p.read_bytes() for p in a.media.iterdir()}
    assert len(files) == 2
    if edit:
        change(a, 202)
    assert a.publish() is edit
    assert all(p.read_bytes() == data for p, data in files.items())
    assert len(list(a.media.iterdir())) == 2 + edit
    (head,) = a.inspect().heads
    assert head.cash == 201 + edit
    assert "sending" not in json.loads(a.state.read_bytes())
    assert not a.publish()


@pytest.mark.parametrize("linked", [False, True])
def test_first_publication_recovers_without_an_extra_pairing(
    tmp_path, monkeypatch, linked
):
    peer = make_peer(tmp_path / "first", 109)
    with monkeypatch.context() as patch:
        if linked:
            interrupt_checkpoint(peer, patch)
        else:

            def interrupted(*_):
                raise OSError("before publication")

            patch.setattr(save_sync.os, "link", interrupted)
        with pytest.raises(OSError, match="publication"):
            peer.create()
    code = peer.pairing_code()
    change(peer, 112)
    assert peer.publish()
    assert peer.pairing_code() == code
    assert [h.cash for h in peer.inspect().heads] == [112]
    assert not peer.publish()


def test_publish_includes_committed_wal_and_no_private_edits(tmp_path):
    a = make_peer(tmp_path / "a", 12, wal=True)
    with sqlite3.connect(a.target) as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        a.create()
        conn.execute(
            "UPDATE config SET value='changed' WHERE key='leaderboard.api_key'"
        )
        conn.commit()
        assert not a.publish()
        conn.execute("UPDATE config SET value='15' WHERE key='trainer.cash'")
        conn.commit()
        assert Path(str(a.target) + "-wal").stat().st_size
        assert a.publish()
        assert a.inspect().heads[0].cash == 15


def test_no_use_of_mtimes_or_counter_order(peers):
    a, b = peers
    (first,) = a.media.iterdir()
    change(a, 1)
    assert a.publish()
    os.utime(first, (2000000000, 2000000000))
    assert [r.cash for r in b.inspect().heads] == [1]


def test_clearing_deletes_all_but_the_newest_and_never_votes(peers):
    a, b = peers
    old = next(a.media.iterdir())
    for i in range(5):
        change(a, 300 + i)
        a.publish()
    # An older Ankimon moved this one off sync.
    a.archive.mkdir()
    old.rename(a.archive / old.name)
    history = a.inspect(history=True)
    assert [r.cash for r in history.older] == [303, 302, 301, 300, 200]
    assert a.clear_old(5) == 0 and a.inspect(history=True) == history
    assert a.clear_old(2, history) == 3
    left = a.inspect(history=True)
    assert left.heads == history.heads and left.older == history.older[:2]
    assert len(list(a.media.iterdir())) == 3 and not list(a.archive.iterdir())
    assert not left.incoming and not a.publish()
    with pytest.raises(ValueError, match="changed"):
        a.clear_old(1, history)  # The player agreed to another list.
    a.choose(left, left.older[-1].id)
    boot(a)
    assert a.inspect().local.cash == 302
    assert a.publish()
    assert b.inspect().heads[0].cash == 302


def test_earlier_saves_go_by_time_after_a_conflict(peers):
    a, b = peers
    b.choose(b.inspect(), b.inspect().heads[0].id)
    boot(b)

    def play(peer, day):
        db = AnkimonDB(db_path=peer.target)
        db.record_desktop_processed_review(day * 86_400_000, 1)
        db.close()
        change(peer, day)
        assert peer.publish()

    # Both play on without the other one, each on every other day.
    for day in range(1000, 1008):
        play(b if day % 2 else a, day)
    a.choose(a.inspect(), None)
    history = a.inspect(history=True)
    assert [r.cash for r in history.older] == [*range(1007, 999, -1), 200]
    assert a.clear_old(4, history) == 5
    assert [r.cash for r in a.inspect(history=True).older] == [1007, 1006, 1005, 1004]


@pytest.mark.skipif(
    os.name == "nt", reason="creating symlinks needs privileges on Windows"
)
def test_clearing_refuses_open_choices_links_and_replaced_files(peers):
    a, b = peers
    with pytest.raises(ValueError):
        b.clear_old(0)
    for cash in (300, 301):
        change(a, cash)
        a.publish()
    oldest = a._media_path(a.inspect(history=True).older[-1])
    copy = oldest.with_name("copy")
    oldest.rename(copy)
    oldest.symlink_to(copy)
    with pytest.raises(ValueError):
        a.clear_old(0)
    assert copy.exists() and oldest.is_symlink()
    oldest.unlink()
    packet = copy.read_bytes()
    copy.rename(oldest)
    revision = oldest.name[len(a.prefix) : -4]
    oldest.write_bytes(b"another file")
    with pytest.raises(ValueError, match="changed"):
        a._delete(oldest, revision)
    assert oldest.read_bytes() == b"another file"
    oldest.write_bytes(packet)

    def replaced(operation):
        other = oldest.with_name("other")
        other.write_bytes(packet)
        other.replace(oldest)
        return operation()

    a.guard, guard = replaced, a.guard
    with pytest.raises(ValueError, match="changed"):
        a._delete(oldest, revision)
    a.guard = guard
    assert oldest.read_bytes() == packet
    a.archive.symlink_to(a.target.parent, target_is_directory=True)
    with pytest.raises((OSError, ValueError, RuntimeError)):
        a.clear_old(0)


@pytest.mark.parametrize("played_on", [False, True])
def test_a_save_that_the_other_computer_picked_is_recognized(peers, played_on):
    a, b = peers
    view = b.inspect()
    b.choose(view, view.heads[0].id)
    boot(b)
    change(a, 300)
    a.publish()
    change(b, 400)
    b.publish()
    view = a.inspect()
    assert len(view.heads) == 2 and not a.recognize(view)
    a.choose(view, next(r.id for r in view.heads if r.cash == 400))
    boot(a)
    assert a.publish()
    if played_on:
        change(a, 500)
        assert a.publish()
    # It has another name now, but it is what b has.
    view = b.inspect()
    assert view.elsewhere and not view.can_receive
    if played_on:
        assert b.receive_at_startup().cash == 500
        assert b.inspect().local.cash == 500
    else:
        assert b.recognize(view)
        change(b, 401)
        assert b.publish()
        assert a.inspect().can_receive and a.inspect().heads[0].cash == 401
    assert not b.inspect().incoming


def test_going_back_to_a_save_is_never_undone(peers):
    """Also when that save came back under another name in the meantime."""
    a, b = peers
    view = b.inspect()
    b.choose(view, view.heads[0].id)
    boot(b)
    change(a, 300)
    a.publish()
    change(b, 400)
    b.publish()
    view = a.inspect()
    a.choose(view, next(r.id for r in view.heads if r.cash == 400))
    boot(a)
    assert a.publish()  # The same game, with a new name
    change(a, 500)
    assert a.publish()
    view = a.inspect(history=True)
    first = next(r for r in reversed(view.older) if r.cash == 400)
    a.choose(view, first.id)
    boot(a)
    assert not a.recognize(a.inspect()) and a.receive_at_startup() is None
    assert a.inspect().local.cash == 400
    assert a.publish() and a.inspect().heads[0].cash == 400


def test_a_different_save_is_never_recognized(peers):
    a, b = peers
    b.choose(b.inspect(), None)  # Keeps 100 and replaces the 200 of a.
    view, before = a.inspect(), a.state.read_bytes()
    assert view.elsewhere and not a.recognize(view)
    assert a.receive_at_startup() is None and a.state.read_bytes() == before


def test_secret_badges_are_not_counted(peers):
    a, _b = peers
    before = a.local()
    with sqlite3.connect(a.target) as db:
        rows = [("1", 1), ("2", 1), ("3", 0), *((str(n), 1) for n in SECRET_BADGES)]
        db.executemany("INSERT INTO badges VALUES (?, ?)", rows)
    after = a.local()
    assert after.badges == before.badges + 2 == after.card()["badges"]
    assert after.digest != before.digest  # They still travel with the save.


def test_a_save_knows_when_its_last_card_was_answered(peers):
    a, _b = peers
    assert a.local().played == 201 and a.inspect().heads[0].card()["played"] == 201
    db = AnkimonDB(db_path=a.target)
    db.record_desktop_processed_review(5000, 1)
    assert a.local().played == 5000
    db.queue_mobile_battles([{"id": 4000, "cid": 1, "ease": 3, "time": 9, "type": 1}])
    with sqlite3.connect(a.target) as raw:
        raw.execute("UPDATE pending_mobile_battles SET resolved=1, resolved_at=5500")
    assert a.local().played == 5500
    db.set_mobile_watermark(6000)  # This prunes the answers before it.
    db.close()
    assert a.local().played == 6000


def test_second_cancel_retains_installed_cursor(peers):
    a, b = peers
    v = b.inspect()
    b.choose(v, v.heads[0].id)
    boot(b)
    change(a, 300)
    a.publish()
    v = b.inspect()
    b.choose(v, v.heads[0].id)
    save_import.cancel_pending_import(b.target)
    assert not b.inspect().conflict
    change(b, 245)
    assert b.publish()
    assert b.inspect().conflict


def test_all_progress_tables_and_intentional_deletions_round_trip(peers):
    a, b = peers
    with sqlite3.connect(a.target) as db:
        db.executescript("""
            INSERT INTO team VALUES (1,'abc');
            INSERT INTO badges VALUES ('11',1);
            INSERT INTO items (id,item_name,quantity) VALUES (13,'potion',2);
            INSERT INTO pokemon_history VALUES (1,'released','{"id":1}');
            INSERT OR REPLACE INTO user_data VALUES ('pokedex_seen','[1,133]');
            INSERT OR REPLACE INTO user_data VALUES ('current_encounter','{"name":"pidgey"}');
            INSERT OR REPLACE INTO user_data VALUES ('monthly_challenge_id','cycle');
            INSERT INTO metadata VALUES ('mobile_resolved_encounters_count','99');
            INSERT INTO pending_mobile_moves VALUES (1,'abc','133','tackle');
            INSERT INTO pending_mobile_battles VALUES (1,209,3,2,1,1,999,0,NULL);
            INSERT INTO mobile_battle_history VALUES (1,200,1,'bulbasaur',3,0,'eevee',4,0,'won',10,5,20);
            INSERT INTO config VALUES ('trainer.total_xp','1200');
            INSERT INTO config VALUES ('trainer.xp_share','abc');
        """)
    with closing(sqlite3.connect(b.target)) as db, db:
        db.execute("INSERT INTO items (id,item_name,quantity) VALUES (15,'local',50)")
    assert a.publish()
    for _ in range(2):
        view = b.inspect()
        b.choose(view, view.heads[0].id)
        boot(b)
        assert save_sync._local(a.target)[0] == save_sync._local(b.target)[0]
        assert not b.publish()
        with sqlite3.connect(a.target) as db:
            db.executescript(
                "DELETE FROM items; DELETE FROM pending_mobile_moves; DELETE FROM team;"
            )
        a.publish()
    with sqlite3.connect(b.target) as db:
        for table in ("items", "pending_mobile_moves", "team"):
            assert db.execute(f"SELECT * FROM {table}").fetchall() == []
        assert db.execute(
            "SELECT revlog_id FROM pending_mobile_battles"
        ).fetchone() == (209,)


def test_interrupted_download_retries_and_tampered_pending_is_refused(peers):
    a, b = peers
    (path,) = a.media.iterdir()
    good = path.read_bytes()
    path.write_bytes(good[:-3])
    with pytest.raises(ValueError):
        b.inspect()
    path.write_bytes(good)
    v = b.inspect()
    pending = b.choose(v, v.heads[0].id)
    with sqlite3.connect(pending["pending_path"]) as db:
        db.execute("DELETE FROM config")
    assert "changed after it was confirmed" in boot(b, False)
    assert save_sync._local(b.target)[1].cash == 100


def test_preexisting_file_is_never_overwritten_even_on_retry(peers, monkeypatch):
    a, _ = peers
    change(a, 321)
    with monkeypatch.context() as patch:
        interrupt_checkpoint(a, patch)
        with pytest.raises(OSError):
            a.publish()
    candidate = next(p for p in a.media.iterdir() if a.inspect().heads[0].id in p.name)
    candidate.write_bytes(b"partial")
    with pytest.raises(ValueError, match="Incomplete"):
        a.publish()
    assert candidate.read_bytes() == b"partial"


def test_schema_drift_cannot_drop_unknown_columns(peers):
    _a, b = peers
    v = b.inspect()
    with sqlite3.connect(b.target) as db:
        db.execute("ALTER TABLE captured_pokemon ADD COLUMN future_data TEXT")
        db.execute("UPDATE captured_pokemon SET future_data='rare'")
    with pytest.raises(ValueError, match="schema"):
        b.choose(v, v.heads[0].id)
    with pytest.raises(ValueError, match="schema"):
        b.publish()
    assert not save_import.pending_import_info(b.target)
    with sqlite3.connect(b.target) as db:
        assert db.execute("SELECT future_data FROM captured_pokemon").fetchone() == (
            "rare",
        )


def test_more_than_one_ancestry_block_and_clearing(peers, monkeypatch):
    a, b = peers
    monkeypatch.setattr(save_sync, "_MAX_HISTORY", 4)
    for i in range(19):
        change(a, 900 + i)
        a.publish()
    for peer in (a, b):
        view = peer.inspect()
        assert [rev.cash for rev in view.heads] == [918]
        assert peer.inspect(history=True).heads == view.heads
    history = a.inspect(history=True)
    assert [rev.cash for rev in history.older[:3]] == [917, 916, 915]
    assert a.clear_old(2, history) == 17
    assert len(list(a.media.iterdir())) == 3
    assert a.inspect(history=True).older == history.older[:2]
    assert b.inspect().heads == history.heads


def continue_game(a, b):
    view = b.inspect()
    assert not view.can_receive  # joining always requires a decision
    assert b.receive_at_startup() is None
    b.choose(view, view.heads[0].id)
    boot(b)
    for cash in (50, 75):
        change(b, cash)
        assert b.publish()
    assert a.inspect().can_receive


def test_automatic_continuation_is_recoverable_and_idempotent(peers):
    a, b = peers
    continue_game(a, b)
    with sqlite3.connect(a.target) as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("UPDATE config SET value='private' WHERE key='gui.language'")
        db.commit()
        assert a.receive_at_startup().cash == 75
        assert not a.publish()
        assert a.inspect().local.digest == b.inspect().local.digest
        assert db.execute(
            "SELECT value FROM config WHERE key='gui.language'"
        ).fetchone() == ("private",)
        assert a.receive_at_startup() is None
        assert not save_import.pending_import_info(a.target)
    (before,) = a.target.parent.glob("ankimon_recovery/pre-import-*/ankimon.db")
    assert save_sync._local(before)[1].cash == 200
    change(a, 500)
    a.publish()
    assert b.receive_at_startup().cash == 500


@pytest.mark.parametrize("cancel", [False, True])
def test_manual_choice_is_durable_before_manifest_publication(
    peers, monkeypatch, cancel
):
    a, b = peers
    continue_game(a, b)
    view = a.inspect()
    directory = save_import._paths(a.target)[1]
    sync = save_import._fsync_directory

    def stop_after_publish(path):
        if path == directory and (path / "pending.json").exists():
            raise OSError("after manifest")
        sync(path)

    with monkeypatch.context() as patch:
        patch.setattr(save_import, "_fsync_directory", stop_after_publish)
        with pytest.raises(save_import.ImportStagedError):
            a.choose(view, view.heads[0].id)
    info = save_import.pending_import_info(a.target)
    assert info["version"] == 2  # v1 readers must refuse this request
    assert json.loads(a.state.read_bytes())["pending"]["token"] == info["token"]
    if cancel:
        assert save_import.cancel_pending_import(a.target)
        assert a.receive_at_startup() is None
        assert a.inspect().local == view.local
    else:
        boot(a)
        assert a.inspect().base == view.heads[0].id
        change(a, 91)
        assert a.publish()
        assert b.receive_at_startup().cash == 91


def test_missing_manual_cursor_cannot_arm_or_install(peers, monkeypatch):
    _, b = peers
    view = b.inspect()
    old = b.state.read_bytes()

    def fail(*_):
        raise OSError("no space")

    with monkeypatch.context() as patch:
        patch.setattr(b, "_save", fail)
        with pytest.raises(OSError, match="no space"):
            b.choose(view, view.heads[0].id)
    assert not save_import.pending_import_info(b.target)
    b.choose(view, view.heads[0].id)
    b.state.write_bytes(old)
    assert "choice changed" in boot(b, False)
    assert save_sync._local(b.target)[1] == view.local


@pytest.mark.parametrize("wal", [False, True])
def test_guarded_install_keeps_writer_out_from_backup_to_commit(
    peers, monkeypatch, wal
):
    _, b = peers
    if wal:
        with closing(sqlite3.connect(b.target)) as db:
            db.execute("PRAGMA journal_mode=WAL")
    v = b.inspect()
    info = b.choose(v, v.heads[0].id)
    keep = save_import._retain_current_save
    attempts = []

    def compete(*args):
        backup = keep(*args)
        with closing(sqlite3.connect(b.target, timeout=0)) as writer, writer:
            with pytest.raises(sqlite3.OperationalError, match="locked"):
                writer.execute("UPDATE config SET value=500 WHERE key='trainer.cash'")
        attempts.append(backup)
        return backup

    monkeypatch.setattr(save_import, "_retain_current_save", compete)
    monkeypatch.delattr(sys, save_import._PROCESS_ATTRIBUTE)
    with closing(sqlite3.connect(b.target)) as observer:
        assert save_import.commit_pending_import(b.target)
        assert observer.execute(
            "SELECT value FROM config WHERE key='trainer.cash'"
        ).fetchone() == ("200",)
    assert attempts == [info["recovery_path"]]
    assert save_sync._local(attempts[0])[1].cash == 100


def test_retry_retention_is_bounded_and_successes_have_separate_backups(
    peers, monkeypatch
):
    a, b = peers
    continue_game(a, b)

    def fail(*args):
        raise OSError("write failed")

    with monkeypatch.context() as patch:
        patch.setattr(save_sync, "_replace", fail)
        for _ in range(4):
            with pytest.raises(OSError, match="write failed"):
                a.receive_at_startup()
    assert a.receive_at_startup().cash == 75
    root = a.target.parent / "ankimon_recovery"
    assert len(list(root.rglob("*.db"))) == 2
    change(b, 99)
    assert b.publish()
    assert a.receive_at_startup().cash == 99
    assert sorted(save_sync._local(p)[1].cash for p in root.glob("*/ankimon.db")) == [
        75,
        200,
    ]


@pytest.mark.parametrize(
    "reason",
    ["manual", "progress", "cancel", "restore", "conflict", "resolution", "rollback"],
)
def test_automatic_receive_requires_a_clean_continuation(peers, reason):
    a, b = peers
    continue_game(a, b)
    if reason == "manual":
        a.set_automatic(False)
        assert save_sync.automatic_enabled(b.target)
    elif reason == "progress":
        change(a, 501)
    elif reason == "cancel":
        v = a.inspect()
        a.choose(v, v.heads[0].id)
        assert a.receive_at_startup() is None
        assert save_import.cancel_pending_import(a.target)
    elif reason == "restore":
        with sqlite3.connect(a.target) as db:
            db.execute("INSERT INTO metadata VALUES ('import_token','restore')")
    elif reason in ("conflict", "resolution"):
        change(a, 800)
        a.publish()
        if reason == "resolution":
            b.choose(b.inspect(), None)
            change(b, 820)
            b.publish()
            assert len(a.inspect().heads) == 1
    else:
        v = b.inspect(history=True)
        b.choose(v, v.older[0].id)
        boot(b)
        b.publish()
    before = save_sync._local(a.target)
    assert not a.inspect().can_receive
    assert a.receive_at_startup() is None
    assert save_sync._local(a.target) == before
    assert not save_import.pending_import_info(a.target)
    if reason == "manual":
        a.set_automatic(True)
        assert a.receive_at_startup().cash == 75


@pytest.mark.parametrize("point", ["recovery", "replace", "cursor", "commit"])
def test_auto_receive_failure_never_arms_or_partially_installs(
    peers, monkeypatch, point
):
    a, b = peers
    continue_game(a, b)
    before = save_sync._local(a.target)

    def fail(*args):
        raise OSError("stopped")

    if point == "recovery":
        monkeypatch.setattr(save_import, "_retain_current_save", fail)
    elif point == "replace":

        def partial(db, game):
            db.execute("DELETE FROM captured_pokemon")
            fail()

        monkeypatch.setattr(save_sync, "_replace", partial)
    elif point == "cursor":
        monkeypatch.setattr(a, "_save", fail)
    else:

        def invalidate(operation):
            if getattr(operation, "__name__", "") == "commit":
                fail()
            return operation()

        a.guard = invalidate
    with pytest.raises(OSError, match="stopped"):
        a.receive_at_startup()
    assert save_sync._local(a.target) == before
    assert not save_import.pending_import_info(a.target)
    assert a.inspect().base and not a.inspect().changed


@pytest.mark.parametrize("journal", ["DELETE", "WAL"])
@pytest.mark.parametrize("phase", ["write", "before", "after"])
@pytest.mark.parametrize("mode", ["automatic", "manual"])
def test_killed_transfer_rechecks_before_retry(peers, journal, phase, mode):
    a, b = peers
    continue_game(a, b)
    before = a.inspect()
    if mode == "manual":
        a.choose(before, before.heads[0].id)
    # Exit without closing SQLite or unwinding the Python context managers.
    # Force page spill for the in-flight write, including a hot rollback journal.
    code = """
import os, sqlite3, sys
from pathlib import Path
from harness.bootstrap import bootstrap
bootstrap(sys.argv[1])
from Ankimon import save_import, save_sync
root, journal, phase, mode = Path(sys.argv[1]), *sys.argv[2:]
def interrupt(op):
    if getattr(op, "__name__", "") == "commit":
        if phase == "after":
            op()
        os._exit(86)
    return op()
def partial(db, game):
    db.execute("PRAGMA cache_size=1")
    db.execute("DELETE FROM captured_pokemon")
    db.execute("INSERT INTO user_data VALUES ('partial', zeroblob(1000000))")
    os._exit(86)
if phase == "write":
    save_sync._replace = partial
peer = save_sync.SyncStore(root / "ankimon.db", root / "collection.media", root.name, interrupt)
db = sqlite3.connect(peer.target)
assert db.execute("PRAGMA journal_mode=" + journal).fetchone()[0].upper() == journal
db.close()
if mode == "manual":
    install = save_sync._install
    save_sync._install = lambda *a, **kw: install(*a, **kw, guard=interrupt)
    save_import.commit_pending_import(peer.target)
else:
    peer.receive_at_startup()
"""
    proc = subprocess.run(
        [sys.executable, "-c", code, str(a.target.parent), journal, phase, mode],
        cwd=Path(__file__).resolve().parents[1],
        timeout=20,
    )
    assert proc.returncode == 86
    assert bool(save_import.pending_import_info(a.target)) == (mode == "manual")
    (recovery,) = a.target.parent.glob("ankimon_recovery/pre-import-*/ankimon.db")
    assert save_sync._local(recovery)[1].digest == before.local.digest
    if mode == "manual":
        boot(a)
        assert not save_import.pending_import_info(a.target)
    else:
        received = a.receive_at_startup()
        assert bool(received) == (phase != "after")
    assert a.inspect().local.digest == b.inspect().local.digest
    assert not a.publish() and not a.receive_at_startup()


@pytest.fixture
def week_of_reviews(tmp_path):
    a = make_peer(tmp_path / "a", 200)
    b = make_peer(tmp_path / "b", 100, media=a.media)
    recent = 201 + 7 * 86_400_000
    with closing(AnkimonDB(db_path=a.target)) as db:
        db.record_desktop_processed_review(recent, 1234)
    b.join(a.create())
    return a, b, recent


def test_desktop_exclusion_pruning_is_quiet_on_both_computers(week_of_reviews):
    a, b, recent = week_of_reviews
    v = b.inspect()
    b.choose(v, v.heads[0].id)
    boot(b)
    for peer in (a, b):
        db = AnkimonDB(db_path=peer.target)
        assert db.get_desktop_processed_revlog_ids() == {201, recent}
        db.set_mobile_watermark(201)
        assert db.get_desktop_processed_revlog_ids() == {recent}
        db.close()
        assert not peer.inspect().changed and not peer.publish()
    change(b, 38)
    assert b.publish()
    assert a.receive_at_startup().cash == 38
    assert not a.publish()
    assert len(list(a.media.iterdir())) == 2


@pytest.mark.parametrize("edit", ["old", "new", "different", "queue", "progress"])
def test_only_exact_desktop_pruning_is_equivalent(week_of_reviews, edit):
    a, _, _ = week_of_reviews
    db = AnkimonDB(db_path=a.target)
    db.set_mobile_watermark(201)
    if edit == "old":
        db.set_mobile_watermark(199, force=True)
    elif edit == "new":
        db.record_desktop_processed_review(202, 1234)
    elif edit == "different":
        db.set_mobile_watermark(202)
    elif edit == "queue":
        db.queue_mobile_battles([dict(id=201, cid=123, ease=3, time=150, type=1)])
    elif edit == "progress":
        db.set_config_value("trainer.cash", 220)
    db.close()
    assert a.inspect().changed
    assert a.publish()


@pytest.mark.parametrize(
    "kind", ["v1", "future", "invalid-depth", "duplicate", "wrong-type", "float"]
)
def test_only_canonical_continuations_support_automatic_installation(peers, kind):
    a, _ = peers
    v = a.inspect()
    game = save_sync._local(a.target)[0]
    lineage = [v.base]
    record = {
        "v1": [1, lineage, game],
        "future": [3, lineage, 1, game],
        "invalid-depth": [2, lineage, 2, game],
        "duplicate": [2, lineage * 2, 2, game],
        "wrong-type": [2, lineage, True, game],
        "float": [2.0, lineage, 1, game],
    }[kind]
    data = zlib.compress(save_sync._encode(record))
    packet = hmac.digest(a.key, data, "sha256") + data
    (a.media / (a.prefix + save_sync._hash(packet) + ".bin")).write_bytes(packet)
    before = a.target.read_bytes()
    if kind == "v1":
        assert a.inspect().incoming and not a.inspect().can_receive
        assert a.receive_at_startup() is None
    else:
        with pytest.raises(ValueError):
            a.receive_at_startup()
    assert a.target.read_bytes() == before
    assert not save_import.pending_import_info(a.target)
