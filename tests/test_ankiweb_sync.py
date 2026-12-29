"""Run the save lifecycle with real workers and a deterministic GUI queue."""

import importlib.util
import json
import sqlite3
import sys
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from threading import Thread
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from test_save_sync import TEST_SEED, boot, change, make_peer

from Ankimon.functions.mobile_sync import mobile_sync_guard
from Ankimon.pyobj import ankiweb_sync as integration
from Ankimon.save_sync import SyncStore
from Ankimon.sync_code import _COLLECTION_SEED


def _load_hooks(name):
    # Execute the real handlers against private stubs without replacing the
    # package attributes or globals used by other test modules.
    path = Path(integration.__file__).parents[1] / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"Ankimon.{name}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def host(tmp_path, monkeypatch, anki_host):
    anki_host.gui_hooks = Mock()
    anki_host.utils = Mock()
    anki_host.utils.tr.sync_media_complete.return_value = (
        "Mediensynchronisation abgeschlossen."
    )
    monkeypatch.setitem(sys.modules, "aqt.utils", anki_host.utils)
    from Ankimon.pyobj import backup_manager

    peer = make_peer(tmp_path / "main", 100)
    profile = {"syncUser": "Trainer", "syncMedia": True, "syncKey": "local"}
    pm = SimpleNamespace(
        profile=profile,
        profileFolder=lambda: str(peer.media.parent),
        sync_auth=lambda: profile.get("syncKey"),
        media_syncing_enabled=lambda: profile["syncMedia"],
    )
    hooks = SimpleNamespace(
        sync_will_start=[],
        sync_did_finish=[],
        media_sync_did_start_or_stop=[],
        profile_will_close=[],
    )
    queue = []
    idle = []
    ui = Mock()
    ui.choose_sync.return_value = None
    ui.sync_error.return_value = False
    from Ankimon.pyobj.database_manager import AnkimonDB

    db = AnkimonDB(db_path=peer.target)
    services = SimpleNamespace(db=db, ui=ui, logger=Mock())
    monkeypatch.setattr(integration, "services", services)
    monkeypatch.setattr(backup_manager, "services", services)
    watching = []  # Runs when Anki is idle again, which these tests decide.
    monkeypatch.setattr(
        integration,
        "call_when_anki_idle",
        lambda task, reason: (
            watching if reason == integration._WATCH else idle
        ).append(task),
    )
    monkeypatch.setattr(
        backup_manager.BackupManager,
        "_active_profile_folder",
        staticmethod(lambda: peer.media.parent),
    )
    manager = backup_manager.BackupManager(services.logger, Mock())
    config = {_COLLECTION_SEED: TEST_SEED.hex()}
    media_waiters = []

    def wait_for_media(callback):
        if mw.media_syncer.is_syncing():
            media_waiters.append(callback)
        else:
            callback()

    def media(running, *, result=None):
        mw.media_syncer.is_syncing = lambda: running
        for hook in hooks.media_sync_did_start_or_stop:
            hook(running)
        if not running:
            # Anki records the terminal result after firing the stop hook.
            if result is None:
                result = anki_host.utils.tr.sync_media_complete()
            if hasattr(mw.media_syncer, "start_monitoring"):
                mw.media_syncer.last_progress = result
            else:
                mw.media_syncer.entries = lambda: [SimpleNamespace(entry=result)]
            while media_waiters:
                media_waiters.pop(0)()

    def finish_collection():
        for hook in hooks.sync_did_finish:
            hook()

    def finish_sync():
        media(True)
        finish_collection()
        media(False)

    mw = SimpleNamespace(
        pm=pm,
        col=SimpleNamespace(
            get_config=config.get,
            set_config=config.__setitem__,
            sync_status=Mock(return_value=SimpleNamespace(required=0, NO_CHANGES=0)),
        ),
        on_sync_button_clicked=Mock(),
        media_syncer=SimpleNamespace(
            is_syncing=lambda: False,
            start_monitoring=Mock(),
            show_diag_until_finished=wait_for_media,
        ),
        taskman=SimpleNamespace(
            run_in_background=lambda task, done, uses_collection=True: queue.append(
                (task, done, uses_collection)
            )
        ),
    )
    session = integration.register_save_sync(mw, hooks, manager)
    session.resume_reviews = Mock()

    def run_worker():
        task, done, _ = queue.pop(0)
        future = Future()

        def work():
            try:
                future.set_result(task())
            except BaseException as exc:
                future.set_exception(exc)

        # A deadlocked worker must not hang teardown after the timeout.
        Thread(target=work, daemon=True).start()
        future.exception(timeout=3)
        return lambda: done(future)

    def drain():
        while idle or queue:
            if idle:
                idle.pop(0)()
            else:
                run_worker()()

    yield SimpleNamespace(**locals())
    db.close()


def test_default_is_off_and_reloads_never_stack_hooks(host):
    h = host
    h.session.before_sync()
    h.session.media_changed(False)
    assert not h.queue and not h.idle and not list(h.peer.media.iterdir())
    current = integration.register_save_sync(h.mw, h.hooks, h.manager)
    assert h.hooks.sync_will_start == [current.before_sync]
    assert h.hooks.sync_did_finish == [current._collection_finished]
    assert h.hooks.media_sync_did_start_or_stop == [current.media_changed]


@pytest.mark.parametrize("sent", [True, False])
def test_first_computer_shows_the_words_once_the_save_is_sent(host, sent):
    h = host
    h.config.clear()
    h.ui.choose_sync.side_effect = [0, None]
    h.session.menu()
    h.drain()
    setup = h.ui.choose_sync.call_args
    assert setup.args[2] == ["Share this save", "Join a shared save"]
    assert setup.kwargs["save"]["cash"] == 100
    # Paired and published, but nobody sees the words before Anki has sent it.
    h.mw.on_sync_button_clicked.assert_called_once_with()
    store = h.session._capture()
    seed = h.config[_COLLECTION_SEED]
    assert len(bytes.fromhex(seed)) == 32 and list(h.config) == [_COLLECTION_SEED]
    assert seed not in store.state.read_text()
    assert all(seed.encode() not in path.read_bytes() for path in store.media.iterdir())
    assert store.inspect().heads[0].cash == 100
    assert h.ui.choose_sync.call_count == 1
    assert h.session.pairing == h.db.db_path
    if not sent:
        # The first try fails. "Try again" sends the same save, with the same words.
        h.ui.sync_error.side_effect = [True]
        h.media(True)
        h.finish_collection()
        h.media(False, result="failed")
        h.drain()
        assert "didn’t finish" in h.ui.sync_error.call_args.args[0]
        assert h.mw.on_sync_button_clicked.call_count == 2
        assert h.ui.choose_sync.call_count == 1
    h.finish_sync()
    h.drain()
    shown = h.ui.choose_sync.call_args
    assert shown.kwargs["step"] == "words" and len(shown.kwargs["words"]) == 6
    assert shown.kwargs["words"] == store.pairing_code().split()
    assert "click Join" in shown.args[1] and "Don’t quit Anki" in shown.args[1]
    assert h.session.pairing is None and len(list(h.peer.media.iterdir())) == 1

    h.ui.choose_sync.side_effect = [2, None]
    h.session.menu()
    h.drain()
    menu = h.ui.choose_sync.call_args_list[-2]
    assert menu.args[0] == "Your shared save is up to date"
    assert menu.args[2][2] == "Pairing words" and menu.kwargs["toggle"] == 0
    again = h.ui.choose_sync.call_args
    assert again.args == shown.args and again.kwargs == {**shown.kwargs, "back": True}
    assert h.config == {_COLLECTION_SEED: seed}


@pytest.mark.parametrize("problem", ["signed_out", "syncing", "damaged", "pending"])
def test_menu_opens_even_when_the_shared_save_cannot_be_read(
    host, monkeypatch, problem
):
    h = host
    store = h.session._capture()
    store.create()
    if problem == "signed_out":
        h.profile["syncKey"] = None
    elif problem == "syncing":
        h.media(True)
    elif problem == "damaged":
        store.state.write_text("{}")
    else:
        monkeypatch.setattr(
            SyncStore, "inspect", Mock(side_effect=ValueError("A save is pending."))
        )
    h.session.menu()
    h.drain()
    menu = h.ui.choose_sync.call_args
    assert menu.args[0] in ("AnkiSync is paused", "Anki is still syncing")
    assert menu.args[1] and menu.kwargs["save"] is None
    assert "Compare saves" not in menu.args[2] and menu.args[2][-1] == "Disconnect"
    h.ui.sync_error.assert_not_called()


@pytest.mark.parametrize(
    "state, title",
    [
        ("same", "Your shared save is up to date"),
        ("changed", "You have progress to share"),
        ("incoming", "Your other computer has a newer save"),
        ("conflict", "Your saves are out of sync"),
        ("missing", "No shared save has arrived"),
    ],
)
def test_menu_says_how_the_shared_save_stands(host, tmp_path, state, title):
    h = host
    if state in ("incoming", "conflict"):
        store = _remote_progress(h, tmp_path)
    else:
        store = h.session._capture()
        store.create()
    if state in ("changed", "conflict"):
        change(store, 105)
    elif state == "missing":
        for path in store.media.iterdir():
            path.unlink()
    h.session.menu()
    h.drain()
    menu = h.ui.choose_sync.call_args
    assert menu.args[0] == title
    assert (menu.args[2][0] == "Compare saves") is (state != "same")
    assert menu.args[2][menu.kwargs["toggle"]] == "Load newer saves at start"


def test_own_last_save_is_not_offered_as_another_one(host, tmp_path):
    h = host
    store = _remote_progress(h, tmp_path)
    change(store, 111)
    store.publish()  # Both sent a save, so there are two.
    change(store, 150)
    h.session.scan(manual=True)
    h.drain()
    choice = h.ui.choose_sync.call_args
    assert choice.args[0] == "Merge Conflict" and "both computers" in choice.args[1]
    assert choice.kwargs["names"] == ["This computer", "Other computer"]
    remote = [r.cash for r in store.inspect().heads if r.cash != 111]
    assert [s["cash"] for s in choice.kwargs["saves"]] == [150, *remote]


def test_a_choice_on_the_other_computer_is_not_called_a_conflict(host, tmp_path):
    h = host
    store = h.session._capture()
    remote = make_peer(tmp_path / "remote", 300, media=h.peer.media)
    remote.account = store.account
    remote.join(store.create())
    remote.choose(remote.inspect(), None)  # Keeps its own save instead of this one.
    h.session.scan(manual=True)
    h.drain()
    choice = h.ui.choose_sync.call_args
    assert choice.args[0] == "Your other computer has a different save"
    assert choice.kwargs["reason"] == "elsewhere" and "tone" not in choice.kwargs
    assert h.session.out_of_sync_targets == {store.target: integration.UNDECIDED}
    h.session.menu()
    h.drain()
    assert h.ui.choose_sync.call_args.args[0] == choice.args[0]
    change(store, 105)  # Now somebody has played on both.
    h.session.scan(manual=True)
    h.drain()
    assert h.ui.choose_sync.call_args.args[0] == "Merge Conflict"


def test_nobody_is_asked_about_the_save_that_they_already_have(host, tmp_path):
    h = host
    store = _remote_progress(h, tmp_path)
    view = store.inspect()
    change(store, 105)
    remote = make_peer(tmp_path / "third", 0, media=h.peer.media)
    remote.account = store.account
    remote.join(store.pairing_code())
    assert store.publish()  # A conflict: 75 on the other computer, 105 here.
    view = remote.inspect()
    remote.choose(view, next(r.id for r in view.heads if r.cash == 105))
    boot(remote)
    assert remote.publish()
    assert store.inspect().elsewhere
    with mobile_sync_guard():  # A replay is running, so nothing changes.
        h.session.scan(manual=True)
        h.drain()
    assert h.ui.choose_sync.call_args.kwargs["reason"] == "elsewhere"
    h.ui.choose_sync.reset_mock()
    h.session.scan()
    h.drain()
    h.ui.choose_sync.assert_not_called()
    assert not h.session.out_of_sync_targets and not store.inspect().incoming
    h.session.menu()
    h.drain()
    assert h.ui.choose_sync.call_args.args[0] == "Your shared save is up to date"


@pytest.mark.parametrize("restored", [False, True])
def test_only_what_is_known_is_said_about_a_save_without_a_link(
    host, tmp_path, restored
):
    """After a restored backup, or a join whose first question was closed."""
    h = host
    store = h.session._capture()
    if restored:
        store.create()
        with sqlite3.connect(store.target) as db:
            db.execute("INSERT OR REPLACE INTO metadata VALUES ('import_token', 'x')")
        change(store, 90)
    else:
        first = make_peer(tmp_path / "first", 250, media=h.peer.media)
        first.account = store.account
        store.join(first.create())
    h.ui.choose_sync.side_effect = [1, None]
    h.session.scan(manual=True)
    h.drain()
    choice, question = h.ui.choose_sync.call_args_list
    assert choice.args[0] == "Which save do you want to play here?"
    assert "tone" not in choice.kwargs and "load" not in choice.kwargs
    assert choice.kwargs["names"] == ["This computer", "Shared save"]
    assert question.args[0] == "Load the shared save?"


def _publish(store, *cashes):
    for cash in cashes:
        change(store, cash)
        assert store.publish()


def test_earlier_saves_are_cleared_after_a_question(host):
    h = host
    store = h.session._capture()
    store.create()
    _publish(store, *range(201, 205))
    h.ui.choose_sync.side_effect = [1, None]
    h.session.menu()
    h.drain()
    options = ["Go back to this save"] * 4
    # One page has nothing to clear.
    assert h.ui.choose_sync.call_args.args[2] == options
    _publish(store, 205, 206)
    back = integration.BACK
    # The list, the question, back to the same page, the question again, and yes.
    h.ui.choose_sync.side_effect = [1, 6, back, 6, 0, None]
    h.session.menu()
    h.drain()
    listed, asked, again, _, done = h.ui.choose_sync.call_args_list[-5:]
    assert listed.args[2] == [*options, *options[:2], "Clear old saves"]
    assert listed.kwargs["at"] == again.kwargs["at"] == 0
    assert asked.args[0] == "Clear 2 old saves?" and asked.kwargs["tone"] == "danger"
    assert integration.KEPT == 4 and "The newest four stay." in asked.args[1]
    assert done.args[2] == options
    assert [save["cash"] for save in done.kwargs["saves"]] == [205, 204, 203, 202]
    assert len(store.inspect(history=True).older) == 4
    # Another save on the second page leads back to that page.
    _publish(store, 207)
    h.ui.choose_sync.side_effect = [1, 5, None]
    h.session.menu()
    h.drain()
    assert h.ui.choose_sync.call_args.args[0] == "Clear 1 old save?"
    _publish(store, 208)
    h.ui.choose_sync.side_effect = [1, 5, back, None]
    h.session.menu()
    h.drain()
    assert h.ui.choose_sync.call_args.kwargs["at"] == 5
    h.ui.sync_error.assert_not_called()


def test_the_oldest_saves_go_by_themselves_once_there_are_many(host, monkeypatch):
    h = host
    assert integration.LIMIT == 50
    monkeypatch.setattr(integration, "LIMIT", 5)
    store = h.session._capture()
    store.create()
    _publish(store, *range(201, 206))
    h.session.scan()
    h.drain()
    assert len(store.inspect(history=True).older) == 5
    _publish(store, 206, 207)
    with mobile_sync_guard():  # Not while a replay is running, and without a word.
        h.session.scan()
        h.drain()
    assert len(store.inspect(history=True).older) == 7
    h.session.scan()
    h.drain()
    older = store.inspect(history=True).older
    assert [r.cash for r in older] == [206, 205, 204, 203, 202]
    h.ui.choose_sync.assert_not_called()
    h.ui.sync_error.assert_not_called()
    h.ui.sync_notice.assert_not_called()


def test_every_step_after_the_first_leads_back_to_the_one_before(
    host, tmp_path, monkeypatch
):
    h = host
    back = integration.BACK

    def walk(*answers, ask):
        """Give ``answers`` in turn, and return the title of each step."""
        h.ui.choose_sync.reset_mock()
        h.ui.choose_sync.side_effect = answers
        ask()
        h.drain()
        calls = h.ui.choose_sync.call_args_list
        assert len(calls) == len(answers)
        return [call.args[0] for call in calls], [c.kwargs["back"] for c in calls]

    h.ui.enter_sync_code.return_value = back
    titles, ways = walk(1, None, ask=h.session.menu)
    assert titles == ["Play one game on all your computers"] * 2 and ways == [False] * 2
    h.ui.enter_sync_code.assert_called_once_with(back=True)
    assert not h.session.active() and h.session.pairing is None

    store = _remote_progress(h, tmp_path)
    change(store, 105)  # A conflict, so every row is there.
    menu, before = "Your saves are out of sync", store.state.read_bytes()
    media = sorted(h.peer.media.iterdir())
    for row, title in (
        (0, "Merge Conflict"),
        (2, "Earlier saves"),
        (3, "Type these words on your other computer"),
        (4, "Disconnect this computer?"),
    ):
        titles, ways = walk(row, back, None, ask=h.session.menu)
        assert titles == [menu, title, menu] and ways == [False, True, False]
    # Nothing can be cleared while a save waits for a choice.
    monkeypatch.setattr(integration, "KEPT", 0)
    walk(2, back, None, ask=h.session.menu)
    assert set(h.ui.choose_sync.call_args_list[1].args[2]) == {"Go back to this save"}
    # A question leads back to what it was about, and that one to the menu.
    for row, title, questions in (
        (0, "Merge Conflict", (0, 1)),
        (2, "Earlier saves", (0,)),
    ):
        for choice in questions:
            titles, ways = walk(row, choice, back, back, None, ask=h.session.menu)
            assert titles[:2] == [menu, title] and titles[3:] == [title, menu]
            assert ways == [False, True, True, True, False]
    assert store.state.read_bytes() == before and h.session.active()
    assert sorted(h.peer.media.iterdir()) == media
    assert not integration.pending_import_info(store.target)

    # One that opens by itself has nothing before it, but its question has.
    titles, ways = walk(1, back, None, ask=lambda: h.session.scan(manual=True))
    assert titles[0] == titles[2] == "Merge Conflict" and ways == [False, True, False]
    h.ui.sync_error.assert_not_called()


@pytest.mark.parametrize("joining", [True, False])
@pytest.mark.parametrize("again", [True, False])
def test_sync_that_anki_gave_up_does_not_block_pairing(
    host, tmp_path, joining, again
):
    h = host
    first = make_peer(tmp_path / "sender", 250, media=h.peer.media)
    first.account = h.session._capture().account
    h.ui.enter_sync_code.return_value = first.create()
    h.ui.choose_sync.side_effect = [1 if joining else 0, None]
    h.session.menu()
    h.drain()
    assert h.session.pairing == h.db.db_path
    h.ui.sync_error.side_effect = [again, False]
    h.watching.pop()()  # The question about a full sync was closed.
    h.ui.sync_error.assert_called_once_with("Anki didn’t finish syncing.", "Try again")
    assert h.mw.on_sync_button_clicked.call_count == 1 + again
    if again:
        h.finish_sync()
        h.drain()
        h.watching.pop()()  # Anki is idle after every sync, also after this one.
        h.ui.sync_error.assert_called_once()
        step = h.ui.choose_sync.call_args.kwargs["step"]
        assert step == ("compare" if joining else "words")
    assert h.session.pairing is None
    assert h.session.mobile_wait and h.session.active() is (again or not joining)


@pytest.mark.parametrize("problem", ["signed_out", "syncing", "read"])
@pytest.mark.parametrize("name", ["Earlier saves", "Pairing words"])
def test_an_error_from_the_menu_leads_back_to_it(host, monkeypatch, problem, name):
    h = host
    h.session._capture().create()
    if problem == "signed_out":
        h.profile["syncKey"] = None
    elif problem == "syncing":
        h.media(True)
    else:
        for step in ("inspect", "pairing_code"):
            error = Mock(side_effect=ValueError("It can't be read."))
            monkeypatch.setattr(SyncStore, step, error)
    if problem == "syncing" and name == "Pairing words":
        pytest.skip("The words can be read while media syncs.")
    seen = []

    def choose(title, message, options, **details):
        seen.append(title)
        return options.index(name) if len(seen) == 1 else None

    h.ui.choose_sync.side_effect = choose
    h.session.menu()
    h.drain()
    h.ui.sync_error.assert_called_once()
    assert len(seen) == 2 and seen[0] == seen[1]


def test_menu_says_that_there_are_no_earlier_saves(host):
    h = host
    h.session._capture().create()
    h.ui.choose_sync.side_effect = [1, None]
    h.session.menu()
    h.drain()
    first, second = h.ui.choose_sync.call_args_list
    assert first.args[0] == second.args[0] and not first.args[1]
    assert "no earlier saves" in second.args[1]


def test_words_still_work_after_the_collection_was_replaced(host, tmp_path):
    h = host
    h.ui.choose_sync.side_effect = [0, None]
    h.session.menu()
    h.drain()
    h.media(True)
    h.config.clear()  # The player accepts a full download from AnkiWeb.
    h.finish_collection()
    h.media(False)
    h.drain()
    shown = h.ui.choose_sync.call_args
    assert shown.kwargs["step"] == "words" and len(shown.kwargs["words"]) == 12
    peer = make_peer(tmp_path / "second", 0, media=h.peer.media)
    peer.account, peer.pairing_seed = h.session._capture().account, None
    peer.join(" ".join(shown.kwargs["words"]))
    assert [r.cash for r in peer.inspect().heads] == [100]


@pytest.mark.parametrize("problem", ["declined", "offline"])
def test_save_stays_unsent_until_the_collection_is_synced_too(host, problem):
    h = host
    h.ui.choose_sync.side_effect = [0]
    h.session.menu()
    h.drain()
    h.mw.col.sync_status.return_value.required = 2
    h.finish_sync()  # Media arrives, but the player declines a full sync.
    h.drain()
    h.ui.sync_error.assert_called_once()
    if problem == "offline":
        h.mw.col.sync_status.side_effect = RuntimeError("offline")
    for sent in (False, True):
        if sent:
            h.mw.col.sync_status.side_effect = None
            h.mw.col.sync_status.return_value.required = 0
        h.ui.choose_sync.side_effect = [None]
        h.session.menu()
        h.drain()
        title = h.ui.choose_sync.call_args.args[0]
        assert (title == "Your shared save is up to date") is sent, title


@pytest.mark.parametrize("later", ["menu", "sync"])
def test_words_wait_until_an_unsent_save_is_sent(host, later):
    h = host
    h.finish_sync()  # An earlier sync that worked says nothing about this one.
    h.ui.choose_sync.side_effect = [0]
    h.session.menu()
    h.drain()
    h.finish_collection()  # Offline, and the player closes the error.
    h.drain()
    h.ui.sync_error.assert_called_once()
    assert h.session.pairing is None and h.session.active()
    h.session.scan()
    h.drain()
    if later == "sync":
        h.finish_sync()  # The player syncs without this window.
        h.drain()
        h.ui.choose_sync.side_effect = [2, None]
        h.session.menu()
        h.drain()
        h.mw.on_sync_button_clicked.assert_called_once_with()
    else:
        h.ui.choose_sync.side_effect = [3, None]  # Pairing words
        h.session.menu()
        h.drain()
        menu = h.ui.choose_sync.call_args
        assert menu.args[0] == "Your save hasn’t been sent yet"
        assert menu.args[2][0] == "Sync now" and menu.args[2][3] == "Pairing words"
        assert h.mw.on_sync_button_clicked.call_count == 2
        h.ui.choose_sync.side_effect = [integration.BACK, None]
        h.finish_sync()
        h.drain()
        words, menu = h.ui.choose_sync.call_args_list[-2:]
        assert words.kwargs["step"] == "words"
        assert menu.args[0] == "Your shared save is up to date"
        return
    assert h.ui.choose_sync.call_args.kwargs["step"] == "words"
    h.ui.choose_sync.side_effect = [None]
    h.session.menu()
    h.drain()
    assert h.ui.choose_sync.call_args.args[0] == "Your shared save is up to date"


def test_missing_shared_save_can_be_sent_again(host):
    h = host
    store = h.session._capture()
    store.create()
    for path in store.media.iterdir():
        path.unlink()
    h.ui.choose_sync.side_effect = [0]
    h.session.scan(manual=True)
    h.drain()
    assert h.ui.choose_sync.call_args.args[0] == "No shared save has arrived"
    h.mw.on_sync_button_clicked.assert_called_once_with()
    assert not list(store.media.iterdir())
    h.ui.choose_sync.side_effect = [1]
    h.session.scan(manual=True)
    h.drain()
    assert [r.cash for r in store.inspect().heads] == [100]
    assert h.mw.on_sync_button_clicked.call_count == 2


@pytest.mark.parametrize("seed", [None, "11" * 32, "bad", 42])
def test_six_words_need_the_same_collection_and_never_seed_on_join(
    host, tmp_path, seed
):
    h = host
    first = make_peer(tmp_path / "first", 250, media=h.peer.media)
    first.account = h.session._capture().account
    code = first.create()
    h.config.clear()
    if seed is not None:
        h.config[_COLLECTION_SEED] = seed
    before = dict(h.config)
    media = list(h.peer.media.iterdir())
    h.ui.choose_sync.return_value = 1
    h.ui.enter_sync_code.return_value = code
    h.session.menu()
    h.drain()
    h.mw.on_sync_button_clicked.assert_called_once_with()
    h.finish_sync()
    h.idle.pop(0)()
    assert h.queue[0][2]
    h.drain()
    h.ui.sync_error.assert_called_once()
    assert code not in h.ui.sync_error.call_args.args[0]
    assert not h.session.active()
    assert h.config == before
    assert list(h.peer.media.iterdir()) == media


@pytest.mark.parametrize("seed", [None, "11" * 32])
def test_restored_collection_can_show_a_working_legacy_code(host, tmp_path, seed):
    h = host
    store = h.session._capture()
    original = store.create()
    h.config.clear()
    if seed:
        h.config[_COLLECTION_SEED] = seed
    h.ui.choose_sync.side_effect = [2, None]
    h.session.menu()
    h.drain()
    dialog = h.ui.choose_sync.call_args
    assert "type all 12 words" in dialog.args[1]
    assert len(dialog.kwargs["words"]) == 12
    standalone = " ".join(dialog.kwargs["words"])
    peer = make_peer(tmp_path / "second", 0, media=store.media)
    peer.account = store.account
    peer.pairing_seed = None
    peer.join(standalone)
    assert peer.key == store.key
    assert peer.inspect().heads[0].cash == 100
    h.config[_COLLECTION_SEED] = TEST_SEED.hex()
    assert store.pairing_code() == original


@pytest.mark.parametrize("interrupt", ["close", "account", "replaced"])
@pytest.mark.parametrize("answer", [0, 1])
def test_pairing_rechecks_host_after_the_question(host, interrupt, answer):
    h = host

    def choose(title, *args, **kwargs):
        if interrupt == "close":
            h.session.close()
        elif interrupt == "account":
            h.profile["syncUser"] = "Elsewhere"
        else:
            h.pm.profile = dict(h.profile, syncUser="New profile")
        return answer

    h.ui.choose_sync.side_effect = choose
    h.ui.enter_sync_code.return_value = "foam safe daring blanket tenant almost"
    h.session.menu()
    h.drain()
    h.mw.on_sync_button_clicked.assert_not_called()
    assert h.ui.sync_error.called == (interrupt != "close")
    assert not h.session.active() and not list(h.peer.media.iterdir())


@pytest.mark.parametrize("media_first", [True, False])
def test_joining_waits_for_both_parts_of_sync(host, tmp_path, media_first):
    h = host
    if media_first:
        del h.mw.media_syncer.start_monitoring  # Anki 2.1.66 uses a log.
    first = make_peer(tmp_path / "sender", 250)
    first.account = h.session._capture().account
    preview = first.new_code()
    h.config.clear()
    h.ui.choose_sync.side_effect = [1, None]

    def type_words(back):
        # A player can also type the words before the other computer has synced.
        assert not first.state.exists() and not list(first.media.iterdir())
        h.mw.on_sync_button_clicked.assert_not_called()
        assert first.create(invitation=preview) == preview
        return preview

    h.ui.enter_sync_code.side_effect = type_words
    h.session.menu()
    h.drain()
    h.mw.on_sync_button_clicked.assert_called_once_with()
    assert h.session.pairing == h.db.db_path and not h.queue
    h.media(True)

    def collection_done():
        h.config[_COLLECTION_SEED] = TEST_SEED.hex()
        h.finish_collection()

    def media_done():
        for path in first.media.iterdir():
            (h.peer.media / path.name).write_bytes(path.read_bytes())
        h.media(False)

    early, late = (
        (media_done, collection_done) if media_first else (collection_done, media_done)
    )
    early()
    h.drain()
    assert not h.session.active() and h.session.pairing == h.db.db_path
    h.ui.sync_error.assert_not_called()
    h.session.menu()  # A second click cannot start a second sync.
    h.mw.on_sync_button_clicked.assert_called_once_with()
    late()
    h.drain()
    store = h.session._capture()
    assert store.pairing_code() == preview
    view = store.inspect()
    assert view.local.cash == 100 and [v.cash for v in view.heads] == [250]
    assert len(list(h.peer.media.iterdir())) == 1
    assert h.ui.choose_sync.call_args.kwargs["step"] == "compare"
    assert h.session.pairing is None
    h.ui.sync_error.assert_not_called()


@pytest.mark.parametrize("media_first", [True, False])
@pytest.mark.parametrize("failure", ["aborted", "failed", "collection", "superseded"])
def test_joining_rejects_cached_save_after_incomplete_sync(
    host, tmp_path, media_first, failure
):
    h = host
    if media_first:
        del h.mw.media_syncer.start_monitoring
    first = make_peer(tmp_path / "sender", 250, media=h.peer.media)
    first.account = h.session._capture().account
    h.ui.enter_sync_code.return_value = first.create()
    h.ui.choose_sync.side_effect = [1, None]
    h.finish_sync()  # A previous successful sync left valid media on disk.
    h.session.menu()
    h.drain()
    h.media(True)
    if failure == "collection":
        # A declined full download still invokes sync_did_finish.
        h.mw.col.sync_status.return_value.required = 2
    if not media_first:
        h.finish_collection()
    h.media(False, result=None if failure == "collection" else failure)
    if media_first:
        h.finish_collection()
    if failure == "superseded":
        # A later transfer must not turn the failed attempt into a success.
        h.media(True)
        h.media(False)
    h.drain()
    assert not h.session.active() and h.session.pairing is None
    assert h.ui.choose_sync.call_count == 1
    h.ui.sync_error.assert_called_once()
    assert h.ui.sync_error.call_args.args == (
        "Anki didn’t finish syncing.",
        "Try again",
    )

    h.mw.col.sync_status.return_value.required = 0
    h.ui.choose_sync.side_effect = [1, None]
    h.session.menu()
    h.drain()
    h.finish_sync()
    h.drain()
    assert h.session.active() and h.session.pairing is None
    assert h.ui.choose_sync.call_args.kwargs["step"] == "compare"
    h.ui.sync_error.assert_called_once()


@pytest.mark.parametrize("joining", [True, False])
def test_pairing_waits_out_an_unrelated_media_sync(host, tmp_path, joining):
    h = host
    first = make_peer(tmp_path / "sender", 250, media=h.peer.media)
    first.account = h.session._capture().account
    h.ui.enter_sync_code.return_value = first.create()
    h.ui.choose_sync.side_effect = [1 if joining else 0, None]
    h.media(True)
    h.session.menu()
    h.drain()
    h.mw.on_sync_button_clicked.assert_not_called()
    h.finish_collection()  # The previous sync must not consume the code.
    h.media(False)
    h.drain()
    h.mw.on_sync_button_clicked.assert_called_once_with()
    assert h.session.active() is not joining
    h.finish_sync()
    h.drain()
    assert h.session.active() and h.session.pairing is None
    h.ui.sync_error.assert_not_called()


@pytest.mark.parametrize(
    "interrupt", ["cancel", "error", "no_media", "account", "close", "reload"]
)
def test_interrupted_join_never_pairs_from_cached_media(host, tmp_path, interrupt):
    h = host
    first = make_peer(tmp_path / "sender", 250, media=h.peer.media)
    first.account = h.session._capture().account
    code = first.create()
    h.ui.choose_sync.return_value = 1
    h.ui.enter_sync_code.return_value = None if interrupt == "cancel" else code
    if interrupt == "error":
        h.mw.on_sync_button_clicked.side_effect = RuntimeError("sync unavailable")
    h.session.menu()
    h.drain()
    assert h.mw.on_sync_button_clicked.call_count == (interrupt != "cancel")
    if interrupt == "no_media":
        h.finish_collection()
    elif interrupt in ("account", "close", "reload"):
        h.media(True)
        h.finish_collection()
        if interrupt == "account":
            h.profile["syncUser"] = "Elsewhere"
        elif interrupt == "close":
            h.session.close()
        else:
            integration.register_save_sync(h.mw, h.hooks, h.manager)
        h.media(False)
    h.drain()
    h.finish_sync()  # A later sync must not retry an earlier invitation.
    h.drain()
    assert not h.session.active() and h.session.pairing is None
    assert h.ui.choose_sync.call_count == 1
    assert h.ui.sync_error.called == (interrupt in ("error", "no_media", "account"))
    assert code not in str(h.ui.sync_error.call_args_list)


@pytest.mark.parametrize("fork", [False, True])
def test_join_prompts_for_choice_but_only_flags_a_real_fork(host, tmp_path, fork):
    h = host
    first = make_peer(tmp_path / "first", 250, media=h.peer.media)
    first.account = h.session._capture().account
    code = first.create()
    if fork:
        second = make_peer(tmp_path / "second", 350, media=h.peer.media)
        second.account = first.account
        second.join(code)
        second.choose(second.inspect(), None)
        change(first, 500)
        first.publish()
    h.ui.choose_sync.side_effect = [1, None]
    h.ui.enter_sync_code.return_value = code
    h.session.menu()
    h.drain()
    h.mw.on_sync_button_clicked.assert_called_once_with()
    h.finish_sync()
    h.drain()
    assert h.ui.choose_sync.call_count == 2
    choice = h.ui.choose_sync.call_args
    assert choice.kwargs["step"] == "compare"
    assert choice.kwargs["reason"] == ("conflict" if fork else "first")
    assert (choice.args[0] == "Merge Conflict") is fork
    assert len(choice.args[2]) == len(choice.kwargs["saves"]) == (3 if fork else 2)
    assert h.session.out_of_sync_targets == {h.db.db_path: integration.UNDECIDED}
    h.mw.on_sync_button_clicked.assert_called_once_with()


def test_reload_open_profile_replaces_session_and_publishes_without_prompts(
    host, monkeypatch
):
    from test_profile_hooks import _exec_profile_hooks

    from Ankimon.pyobj import save_transfer

    h = host
    h.session._capture().create()
    h.hooks.profile_did_open = []
    h.hooks.state_did_change = []
    profile = _exec_profile_hooks(monkeypatch, h.hooks)
    # Only the handlers run against stubs. AnkiSync needs the real module.
    monkeypatch.setitem(sys.modules, save_transfer.__name__, save_transfer)
    profile.services, profile.mw = h.services, h.mw
    h.services._is_reloading = True
    h.services._background_generation = 1
    profile.register_profile_hooks(
        False, h.manager, Mock(), Mock(), Mock(), Mock(), set()
    )
    current = h.services._save_sync
    assert current is not h.session and current.generation == 1
    assert h.hooks.sync_will_start == [current.before_sync]
    assert h.hooks.media_sync_did_start_or_stop == [current.media_changed]
    profile.setup_ankimon_sync_hooks.assert_called_once_with(
        profile.settings_obj, profile.logger, save_sync=current
    )
    profile.register_media_migration_hooks.assert_called_once()
    profile.show_tip_of_the_day.assert_not_called()
    h.drain()
    change(h.peer, 125)
    h.hooks.sync_will_start[0]()
    h.drain()
    assert current._capture().inspect().heads[0].cash == 125


def test_sync_uses_fifo_for_send_and_background_for_scan(host):
    h = host
    store = h.session._capture()
    store.create()
    change(store, 250)
    h.session.before_sync()
    assert h.queue[0][2]
    h.drain()
    assert store.inspect().heads[0].cash == 250
    h.session.media_changed(True)
    assert not h.queue and not h.idle
    h.session.media_changed(False)
    h.idle.pop()()
    assert not h.queue[0][2]
    h.drain()
    h.session.resume_reviews.assert_called_once()


def test_media_first_client_publishes_before_media_submission(host):
    h = host
    del h.mw.media_syncer.start_monitoring  # Anki 2.1.66
    session = integration.register_save_sync(h.mw, h.hooks, h.manager)
    store = session._capture()
    store.create()
    change(store, 250)
    with ThreadPoolExecutor() as pool:
        h.mw.taskman.run_in_background = lambda work, done: pool.submit(work)
        for hook in h.hooks.media_sync_did_start_or_stop:
            hook(True)
        # This is where the old host first starts reading the media directory.
        assert store.inspect().heads[0].cash == 250
        assert not h.hooks.sync_will_start
        assert not h.idle


def test_media_first_client_does_not_wait_indefinitely(host):
    h = host
    del h.mw.media_syncer.start_monitoring
    future = Mock()
    future.exception.side_effect = integration.WorkerTimeout
    h.mw.taskman.run_in_background = Mock(return_value=future)
    h.session._capture().create()
    h.session.before_sync()
    future.exception.assert_called_once_with(timeout=0.5)
    h.drain()
    assert "Run Sync again" in h.ui.sync_error.call_args.args[0]


def test_late_download_holds_reviews_and_offers_once(host, tmp_path):
    h = host
    remote = make_peer(tmp_path / "remote", 300, media=h.peer.media)
    store = h.session._capture()
    remote.account = store.account
    remote.join(store.create())
    remote.choose(remote.inspect(), None)
    for _ in range(2):
        h.session.media_changed(False)
        h.drain()
    h.ui.choose_sync.assert_called_once()
    h.session.resume_reviews.assert_not_called()
    assert store.inspect().local.cash == 100


@pytest.mark.parametrize(
    "interrupt", ["logout", "media", "switch", "close", "reload", "paused"]
)
def test_invalidated_queued_write_never_publishes(host, interrupt):
    h = host
    store = h.session._capture()
    store.create()
    before = store.state.read_bytes()
    change(store, 333)
    h.session.before_sync()
    if interrupt == "logout":
        h.profile["syncKey"] = None
    elif interrupt == "media":
        h.profile["syncMedia"] = False
    elif interrupt == "switch":
        h.profile["syncUser"] = "Different"
    elif interrupt == "close":
        h.manager.invalidate_context()
    elif interrupt == "reload":
        integration.register_save_sync(h.mw, h.hooks, h.manager)
    elif interrupt == "paused":
        with mobile_sync_guard():
            h.drain()
    h.drain()
    assert store.state.read_bytes() == before
    assert len(list(store.media.iterdir())) == 1


def test_switch_away_then_back_requires_confirmation_in_both_modes(host):
    h = host
    store = h.session._capture()
    store.create()
    other = store.target.with_name("ankimonDEV.db")
    other.write_bytes(store.target.read_bytes())
    dev = SyncStore(
        other,
        store.media,
        store.owner,
        account=store.account,
        pairing_seed=store.pairing_seed,
    )
    dev.create()
    h.profile["syncUser"] = "Another"
    h.manager.invalidate_context()
    integration.register_save_sync(h.mw, h.hooks, h.manager)
    change(store, 555)
    change(dev, 666)
    h.profile["syncUser"] = "Trainer"
    session = integration.register_save_sync(h.mw, h.hooks, h.manager)
    session.before_sync()
    h.drain()
    assert session._capture().inspect().conflict and dev.inspect().conflict
    assert not dev.publish()
    assert len(list(store.media.iterdir())) == 2


def test_paused_replay_does_not_prevent_read_only_comparison(host):
    h = host
    h.session._capture().create()
    with mobile_sync_guard():
        h.session.scan()
        h.drain()
    h.session.resume_reviews.assert_called_once()
    h.ui.sync_error.assert_not_called()


def test_corrupt_pairing_remains_gated_and_disconnectable(host):
    h = host
    store = h.session._capture()
    store.create()
    store.state.write_bytes(b"{")
    session = integration.register_save_sync(h.mw, h.hooks, h.manager)
    assert session.active()
    h.drain()
    h.ui.sync_error.assert_called_once()
    session._capture(disconnect=True).disconnect()
    assert not session.active()
    assert len(list(store.media.iterdir())) == 1


def test_live_enemy_hp_and_close_guard_match(host, tmp_path, monkeypatch):
    from test_save_sync import boot

    from Ankimon import save_sync
    from Ankimon.functions import encounter_persistence

    h = host
    enemy = SimpleNamespace(name="pidgey", id=16, level=12, current_hp=35)
    monkeypatch.setattr(h.services, "enemy_pokemon", enemy, raising=False)
    monkeypatch.setattr(encounter_persistence, "_owner", None)
    assert h.session._capture().encounter is None  # ignored startup placeholder
    encounter_persistence.save_current_encounter(h.db, enemy)
    enemy.current_hp = 21
    store = h.session._capture()
    code = store.create()
    assert h.db.get_user_data("current_encounter")["current_hp"] == 35
    latest = store.inspect().heads[0]
    game, _ = save_sync._unpack(store.key, store._media_path(latest), latest.id)
    assert '"current_hp": 21' in dict(game["user_data"])["current_encounter"]
    # A new hit must publish, even if no other field has changed.
    enemy.current_hp = 19
    h.session.before_sync()
    h.drain()
    store = h.session._capture()
    assert not store.inspect().changed
    peer = make_peer(tmp_path / "other", 400, media=store.media)
    peer.account = store.account
    peer.join(code)
    peer.choose(peer.inspect(), None)
    view = store.inspect()
    info = store.choose(view, view.heads[0].id)
    encounter_persistence.save_encounter_on_close(h.db, enemy)
    h.db.close()
    boot(store)
    assert save_sync._local(store.target)[1].cash == 400
    previous = dict(save_sync._local(info["recovery_path"])[0]["user_data"])
    assert '"current_hp": 19' in previous["current_encounter"]


def test_last_shared_game_available_even_with_unsent_local_edits(host):
    h = host
    store = h.session._capture()
    store.create()
    change(store, 45)
    h.session.scan(manual=True)
    h.drain()
    choice = h.ui.choose_sync.call_args
    assert choice.kwargs["reason"] == "unpublished"
    assert [save["cash"] for save in choice.kwargs["saves"]] == [45, 100]
    assert choice.args[2] == ["Share this save", "Go back to this"]


def _remote_progress(h, tmp_path):
    from test_save_sync import continue_game

    store = h.session._capture()
    remote = make_peer(tmp_path / "remote", 300, media=h.peer.media)
    remote.account = store.account
    remote.join(store.create())
    continue_game(store, remote)
    return store


def test_warning_survives_dismissal_and_clears_on_confirmed_local_choice(
    host, tmp_path
):
    h = host
    h.services.reviewer = Mock()
    store = _remote_progress(h, tmp_path)
    change(store, 105)
    assert store.inspect().conflict
    for _ in range(2):
        h.session.media_changed(False)
        h.drain()
    h.ui.choose_sync.assert_called_once()
    assert h.ui.choose_sync.call_args.kwargs["reason"] == "conflict"
    assert h.session.out_of_sync_targets == {store.target: integration.UNDECIDED}
    h.services.reviewer.refresh_sync_warning.assert_called_once_with()
    h.ui.choose_sync.side_effect = [0, 0]  # keep local, confirm
    h.session.scan(manual=True)
    h.drain()
    assert "moves to Earlier saves" in h.ui.choose_sync.call_args.args[1]
    h.mw.on_sync_button_clicked.assert_called_once_with()
    assert not store.inspect().incoming
    assert not h.session.out_of_sync_targets
    assert h.services.reviewer.refresh_sync_warning.call_count == 2
    h.ui.sync_error.assert_not_called()


def test_download_warning_stays_until_restart_even_after_staging(host, tmp_path):
    h = host
    store = _remote_progress(h, tmp_path)
    h.session.scan()
    h.drain()
    h.ui.sync_notice.assert_called_once()
    newer = {store.target: integration.NEWER}
    chosen = {store.target: integration.CHOSEN}
    assert h.session.out_of_sync_targets == newer
    h.ui.choose_sync.side_effect = [1, None]  # select, but don't quit
    h.session.scan(manual=True)
    h.drain()
    assert not integration.pending_import_info(store.target)
    h.anki_host.mw.close = Mock(side_effect=RuntimeError("an editor is open"))
    h.ui.choose_sync.side_effect = [1, 0]  # select, quit
    h.session.scan(manual=True)
    h.drain()
    assert integration.pending_import_info(store.target)
    h.anki_host.mw.close.assert_called_once_with()
    h.ui.sync_error.assert_called_once()
    h.ui.sync_error.reset_mock()
    assert h.session.out_of_sync_targets == chosen
    h.session.media_changed(False)
    h.drain()
    assert h.session.out_of_sync_targets == chosen
    h.session.close()
    assert not h.session.out_of_sync_targets
    # Reopening a profile or reloading the add-on is not an Anki restart.
    replacement = integration.register_save_sync(h.mw, h.hooks, h.manager)
    replacement.scan()
    h.drain()
    assert replacement.out_of_sync_targets == chosen
    h.ui.sync_error.assert_not_called()


def test_warning_ignores_stale_scans_and_clears_on_disconnect(host, tmp_path):
    h = host
    store = _remote_progress(h, tmp_path)
    h.session.scan()
    h.idle.pop(0)()
    complete = h.run_worker()
    h.session.media_changed(True)
    complete()
    h.drain()
    assert not h.session.out_of_sync_targets
    h.session.media_changed(False)
    h.drain()
    assert list(h.session.out_of_sync_targets) == [store.target]
    h.ui.choose_sync.side_effect = [4, 0]
    h.session.menu()
    h.drain()
    assert not h.session.active()
    assert not h.session.out_of_sync_targets


@pytest.mark.parametrize(
    "problem, words",
    [
        ("signed_out", "Sign in"),
        ("no_name", "account name"),
        ("media_off", "Turn on media sync"),
        ("restored", "Restart Anki"),
    ],
)
def test_the_message_names_the_one_thing_that_is_wrong(host, problem, words):
    h = host
    h.session._capture().create()
    if problem == "signed_out":
        h.profile["syncKey"] = None
    elif problem == "no_name":
        h.profile["syncUser"] = None
    elif problem == "media_off":
        h.profile["syncMedia"] = False
    else:
        h.mw.restoring_backup = True
    h.session.before_sync()
    h.drain()
    text = h.ui.sync_error.call_args.args[0]
    assert words in text and "To retry" in text
    others = {"Sign in", "account name", "Turn on media sync", "Restart Anki"} - {words}
    assert not any(other in text for other in others)


def _pause_media(h):
    """What Ankimon does while an old save in the media folder has no copy yet."""
    state = {"blocked": {h.peer.media}, "original": lambda: h.profile["syncMedia"]}
    h.pm._ankimon_media_protection_guard = state
    h.pm.media_syncing_enabled = lambda: not state["blocked"]
    return state["blocked"].clear


def test_a_media_pause_is_no_error_and_holds_phone_reviews_back(host):
    h = host
    store = h.session._capture()
    store.create()
    resume = _pause_media(h)
    change(store, 105)
    h.session.scan()
    h.session.before_sync()
    h.session.media_changed(False)
    h.drain()
    h.ui.refresh_mobile.assert_called()  # An open page says what it waits for.
    # The save waits in the media folder for the sync that Ankimon held back.
    assert store.inspect().heads[0].cash == 105
    h.ui.sync_error.assert_not_called()
    h.ui.choose_sync.assert_not_called()
    h.session.resume_reviews.assert_not_called()
    with pytest.raises(ValueError, match="copied an old save"):
        h.session.mobile_permission(h.db)

    # Looking at the saves by hand works, but doesn't let the reviews through.
    h.session.scan(manual=True)
    h.drain()
    h.session.resume_reviews.assert_not_called()
    with pytest.raises(ValueError, match="copied an old save"):
        h.session.mobile_permission(h.db)

    resume()
    h.session.scan()
    h.drain()
    assert h.session.mobile_permission(h.db)
    h.session.resume_reviews.assert_called_once()


def test_a_media_pause_asks_nothing_until_the_other_save_can_arrive(host, tmp_path):
    h = host
    store = _remote_progress(h, tmp_path)
    change(store, 105)
    resume = _pause_media(h)
    h.session.scan()
    h.drain()
    h.ui.choose_sync.assert_not_called()
    h.session.scan(manual=True)  # The player asked, so it shows what is here.
    h.drain()
    assert h.ui.choose_sync.call_args.kwargs["reason"] == "conflict"
    h.ui.choose_sync.reset_mock()
    h.session.seen.clear()
    resume()
    h.session.scan()
    h.drain()
    h.ui.choose_sync.assert_called_once()


def test_a_media_pause_never_counts_as_a_save_that_was_sent(host):
    h = host
    resume = _pause_media(h)
    h.ui.choose_sync.side_effect = [0, None]
    h.ui.sync_error.side_effect = [False]
    h.session.menu()
    h.drain()
    h.mw.on_sync_button_clicked.assert_not_called()
    h.ui.sync_error.assert_called_once_with(integration.PAUSED, "Try again")
    assert h.session.pairing is None and h.session.unsent == h.db.db_path

    h.session.menu()
    h.drain()
    assert h.ui.choose_sync.call_args.args[:2] == (
        "AnkiSync is paused",
        integration.PAUSED,
    )
    # A restart forgets that it wasn't sent, so the words stay hidden as well.
    h.session.unsent = None
    h.ui.sync_error.reset_mock(side_effect=True)
    h.ui.choose_sync.side_effect = lambda title, message, options, **details: (
        options.index("Pairing words") if not h.ui.sync_error.called else None
    )
    h.session.menu()
    h.drain()
    h.ui.sync_error.assert_called_once_with(integration.PAUSED, "")
    assert h.ui.choose_sync.call_args.kwargs["step"] == "menu"
    h.session.unsent = h.db.db_path
    resume()
    h.ui.choose_sync.side_effect = [0, None]
    h.session.menu()
    h.drain()
    h.mw.on_sync_button_clicked.assert_called_once_with()
    h.finish_sync()
    h.drain()
    assert h.ui.choose_sync.call_args.kwargs["step"] == "words"


def test_only_an_approved_media_scan_allows_mobile_actions(host, tmp_path):
    from test_save_sync import continue_game

    h = host
    session = h.session
    store = session._capture()
    assert session.mobile_permission(h.db) is None
    remote = make_peer(tmp_path / "remote", 200, media=h.peer.media)
    remote.account = store.account
    remote.join(store.create())
    with pytest.raises(ValueError, match="Finish syncing"):
        session.mobile_permission(h.db)
    session.scan()
    h.drain()
    token = session.mobile_permission(h.db)
    assert token is not None
    accepted = store.state.read_bytes()
    replaced = json.loads(accepted)
    replaced["code"] = "ab" * 16
    store.state.write_text(json.dumps(replaced))
    with pytest.raises(ValueError, match="pairing changed"):
        session.mobile_permission(h.db)
    store.state.write_bytes(accepted)
    assert session.mobile_permission(h.db) is token
    session.media_changed(True)
    with pytest.raises(ValueError, match="finish syncing"):
        session.mobile_permission(h.db)
    session.media_changed(False)
    h.drain()
    assert session.mobile_permission(h.db) != token
    h.profile["syncUser"] = "Other account"
    with pytest.raises(RuntimeError, match="account"):
        session.mobile_permission(h.db)
    h.profile["syncUser"] = "Trainer"
    continue_game(store, remote)
    h.ui.refresh_mobile.reset_mock()
    session.media_changed(False)
    h.drain()
    h.ui.refresh_mobile.assert_called()
    with pytest.raises(ValueError, match="Restart Anki"):
        session.mobile_permission(h.db)
    change(store, 400)
    session.scan()
    h.drain()
    with pytest.raises(ValueError, match="Choose which game"):
        session.mobile_permission(h.db)


def test_live_download_leaves_runtime_alone_and_manual_comparison_available(
    host, tmp_path
):
    from Ankimon.save_import import pending_import_info

    h = host
    store = _remote_progress(h, tmp_path)
    for _ in range(2):
        h.session.media_changed(False)
        h.drain()
    h.ui.sync_notice.assert_called_once()
    h.ui.choose_sync.assert_not_called()
    h.session.resume_reviews.assert_not_called()
    assert not pending_import_info(store.target)
    assert store.inspect().local.cash == 100
    h.session.scan(manual=True)
    h.drain()
    h.ui.choose_sync.assert_called_once()
    h.session.menu()
    h.drain()
    menu = h.ui.choose_sync.call_args.kwargs
    # A restart doesn't load it while that is off.
    assert menu["on"] is True and menu["flip"]() == {"on": False, "message": ""}
    assert not store.inspect().can_receive
    message = h.ui.choose_sync.call_args.args[1]
    assert "Restart Anki" in message
    assert menu["flip"]() == {"on": True, "message": message}
    assert store.inspect().can_receive
    with mobile_sync_guard():  # A replay is running, so nothing changes.
        assert "on" not in menu["flip"]()
    assert store.inspect().can_receive


@pytest.mark.parametrize(
    "interrupt",
    [
        "none",
        "manual",
        "closed",
        "profile",
        "media",
        "busy",
        "late_stop",
        "playing",
        "offline",
        "offline_legacy",
        "manual_normal",
        "pending_normal",
        "disk",
    ],
)
@pytest.mark.parametrize("paused", [False, True])
def test_startup_receive_is_cold_profile_bound_and_optional(
    host,
    tmp_path,
    monkeypatch,
    interrupt,
    paused,
):
    from Ankimon.pyobj import save_transfer, sync_startup
    from Ankimon import save_sync

    h = host
    store = _remote_progress(h, tmp_path)
    if interrupt in ("manual", "manual_normal", "pending_normal"):
        store.set_automatic(False)
    if interrupt in ("manual_normal", "pending_normal"):
        other = store.target.with_name("ankimonDEV.db")
        other.write_bytes(store.target.read_bytes())
        SyncStore(
            other,
            store.media,
            store.owner,
            account=store.account,
            pairing_seed=store.pairing_seed,
        ).create()
        if interrupt == "pending_normal":
            view = store.inspect()
            store.choose(view, view.heads[0].id)
    h.db.close()
    h.mw.col = h.services.db = None
    h.hooks.profile_did_open = []
    h.hooks.profile_will_close = []
    h.hooks.sync_will_start = []
    h.hooks.media_sync_did_start_or_stop = []
    if interrupt == "offline_legacy":
        del h.mw.media_syncer.start_monitoring
    monkeypatch.setattr(sync_startup, "services", h.services)
    monkeypatch.setattr(
        sync_startup, "call_when_anki_idle", lambda f, *a, **kw: h.idle.append(f)
    )
    # An old save without a copy pauses media sync, but not what is already here.
    guard = Mock(side_effect=lambda logger: _pause_media(h) if paused else None)
    monkeypatch.setattr(save_transfer, "guard_media_saves_now", guard)
    starts = []

    def start(profile_open=False):
        starts.append((profile_open, save_sync._local(store.target)[1].cash))
        h.services.db = h.db

    sync_startup.start_after_sync(h.mw, h.hooks, store.target.parent, start)
    if interrupt in ("manual", "pending_normal"):
        assert starts == [(False, 100)]
        assert not h.hooks.profile_did_open
        return
    assert not starts
    h.mw.col = object()
    h.hooks.profile_did_open[0]()
    guard.assert_called_once()
    if interrupt in ("offline", "offline_legacy", "manual_normal"):
        change(store, 950)
        if interrupt == "offline_legacy":
            with ThreadPoolExecutor() as pool, monkeypatch.context() as patch:
                patch.setattr(
                    h.mw.taskman,
                    "run_in_background",
                    lambda work, done: pool.submit(work),
                )
                for hook in h.hooks.media_sync_did_start_or_stop:
                    hook(True)
                assert {r.cash for r in store.inspect().heads} == {75, 950}
        else:
            h.hooks.sync_will_start[0]()
            assert h.queue[0][2]  # FIFO, before the main collection sync
        h.drain()
        assert {r.cash for r in store.inspect().heads} == {75, 950}
        assert starts == [(True, 950)]
        return
    if interrupt in ("busy", "late_stop"):
        h.mw.media_syncer.is_syncing = iter([True, interrupt == "busy"]).__next__
        monkeypatch.setattr(
            sync_startup, "time", SimpleNamespace(monotonic=iter([0, 4]).__next__)
        )
        h.drain()
        assert starts == [(True, 100)] and not h.queue
        return
    h.idle.pop(0)()
    assert len(h.queue) == 1 and not h.queue[0][2]
    if interrupt == "none":
        h.run_worker()()
        assert not starts and h.idle  # wait for idle again before profile UI
    elif interrupt == "closed":
        h.hooks.profile_will_close[0]()
    elif interrupt == "profile":
        h.profile["syncUser"] = "Elsewhere"
    elif interrupt == "media":
        h.hooks.media_sync_did_start_or_stop[0](True)
        h.hooks.media_sync_did_start_or_stop[0](False)
    elif interrupt == "playing":
        change(store, 950)
    elif interrupt == "disk":
        monkeypatch.setattr(
            save_sync.saves,
            "_retain_current_save",
            Mock(side_effect=OSError("no space")),
        )
    h.drain()
    if interrupt == "closed":
        assert not starts and store.inspect().local.cash == 100
        h.hooks.profile_did_open[0]()
        h.drain()
    assert not h.hooks.profile_did_open and not h.hooks.profile_will_close
    assert not h.hooks.media_sync_did_start_or_stop
    assert not h.hooks.sync_will_start
    if interrupt in ("none", "closed"):
        assert starts == [(True, 75)]
        h.ui.sync_notice.assert_called_once()
    else:
        assert starts == [(True, 950 if interrupt == "playing" else 100)]
        h.ui.sync_notice.assert_not_called()


def test_shutdown_sends_final_save_without_dialog_or_review_changes(host):
    h = host
    store = h.session._capture()
    store.create()
    change(store, 105)
    h.session.scan()
    h.hooks.profile_will_close[0]()
    h.session.before_sync()
    h.session.media_changed(False)
    h.drain()
    assert store.inspect().heads[0].cash == 105
    h.session.resume_reviews.assert_not_called()
    h.ui.choose_sync.assert_not_called()


def test_paired_desktop_review_is_excluded_even_when_mobile_disabled(host, monkeypatch):
    from Ankimon.functions import mobile_sync
    from Ankimon.services import services

    h = host
    monkeypatch.setattr(services, "db", h.db)
    monkeypatch.setattr(services, "settings", {"mobile.enabled": False})
    monkeypatch.setattr(services, "_save_sync", h.session, raising=False)
    monkeypatch.setattr(mobile_sync, "_desktop_session_revlog_ids", set())
    monkeypatch.setattr(mobile_sync, "_desktop_session_card_ids", set())
    h.ui.choose_sync.side_effect = [0, None, 4, 0]
    h.session.menu()
    h.run_worker()()  # Reads the save for the first window.
    h.idle.pop(0)()
    assert h.session.pairing == h.db.db_path
    complete = h.run_worker()
    assert not h.session.paired_targets
    mobile_sync.record_desktop_review(200, 2000)
    complete()
    h.drain()
    h.finish_sync()
    h.drain()
    assert h.session.pairing is None
    assert 200 in h.db.get_desktop_processed_revlog_ids()
    assert h.session.paired_targets == {h.db.db_path}
    with monkeypatch.context() as p:
        p.setattr(
            integration, "pairing_path", Mock(side_effect=AssertionError("disk access"))
        )
        mobile_sync.record_desktop_review(201, 2001)
    assert 201 in h.db.get_desktop_processed_revlog_ids()
    h.session.menu()
    h.drain()
    assert not h.session.paired_targets
    mobile_sync.record_desktop_review(202, 2002)
    assert 202 in h.db.get_desktop_processed_revlog_ids()


@pytest.mark.parametrize("submit_error", [True, False])
def test_failed_pairing_releases_desktop_review_marker(host, submit_error):
    h = host
    h.ui.choose_sync.return_value = 1
    h.ui.enter_sync_code.return_value = "bad"
    h.session.menu()
    h.drain()
    if submit_error:
        h.mw.taskman.run_in_background = Mock(side_effect=RuntimeError("shutdown"))
    h.finish_sync()
    h.drain()
    h.ui.sync_error.assert_called_once()
    assert h.session.pairing is None and not h.session.paired_targets


def test_answer_during_snapshot_never_mixes_old_hp_and_new_rewards(host, monkeypatch):
    import json
    from Ankimon import save_sync
    from Ankimon.functions import encounter_persistence

    h = host
    enemy = SimpleNamespace(name="pidgey", id=16, level=12, current_hp=35)
    monkeypatch.setattr(h.services, "enemy_pokemon", enemy, raising=False)
    monkeypatch.setattr(encounter_persistence, "_owner", None)
    encounter_persistence.save_current_encounter(h.db, enemy)
    h.session._capture().create()
    h.session.before_sync()
    monkeypatch.setitem(sys.modules, "Ankimon.singletons", Mock())
    hooks = _load_hooks("card_hooks")
    monkeypatch.setattr(hooks, "services", h.services)
    h.services.settings = {}
    rev = Mock()
    rev.mw.col.sched.answerButtons.return_value = 4
    rev.mw.col.db.scalar.side_effect = RuntimeError("no revlog this time")
    hooks.answerCard_after(rev, SimpleNamespace(id=55), 4)
    enemy.current_hp = 20
    change(h.peer, 180)
    h.drain()
    assert len(list(h.peer.media.iterdir())) == 1
    assert "during capture" in h.ui.sync_notice.call_args.args[0]
    h.ui.sync_error.assert_not_called()
    h.session.before_sync()
    h.drain()
    store = h.session._capture()
    latest = store.inspect().heads[0]
    game, _ = save_sync._unpack(store.key, store._media_path(latest), latest.id)
    assert latest.cash == 180
    assert json.loads(dict(game["user_data"])["current_encounter"])["current_hp"] == 20


@pytest.mark.parametrize("action", ["catch", "defeat"])
def test_snapshot_during_manual_reward_cannot_bring_back_the_old_enemy(
    host, monkeypatch, action
):
    from Ankimon.functions import encounter_persistence

    h = host
    enemy = SimpleNamespace(name="pidgey", id=16, level=12, hp=0, current_hp=0)
    monkeypatch.setattr(h.services, "enemy_pokemon", enemy, raising=False)
    monkeypatch.setattr(encounter_persistence, "_owner", None)
    encounter_persistence.save_current_encounter(h.db, enemy)
    h.session._capture().create()
    h.session.before_sync()

    def reward(*_):
        change(h.peer, 200)
        # The original worker finishes after the reward, before the next roll.
        h.run_worker()()
        # A modal in the reward path can also run a nested sync.
        h.session.before_sync()

    def roll(*_, **kwargs):
        enemy.name, enemy.id, enemy.current_hp = "eevee", 133, 30
        encounter_persistence.save_current_encounter(h.db, enemy)

    monkeypatch.setitem(sys.modules, "Ankimon.singletons", Mock(enemy_pokemon=enemy))
    monkeypatch.setitem(sys.modules, "Ankimon.battle_loop", Mock())
    monkeypatch.setitem(
        sys.modules,
        "Ankimon.functions.encounter_functions",
        SimpleNamespace(catch_pokemon=reward, kill_pokemon=reward, new_pokemon=roll),
    )
    registry = _load_hooks("hook_registry")
    if action == "catch":
        registry.CatchPokemonHook(set())
    else:
        registry.DefeatPokemonHook()
    h.drain()
    assert len(list(h.peer.media.iterdir())) == 1
    h.session.before_sync()
    h.drain()
    store = h.session._capture()
    assert store.inspect().heads[0].cash == 200
    assert not store.inspect().changed


def test_nested_battle_failure_keeps_snapshots_paused_until_outer_action_ends(host):
    from Ankimon.functions.encounter_persistence import changes_encounter

    h = host
    store = h.session._capture()
    store.create()

    @changes_encounter
    def nested():
        raise ValueError("interrupted")

    @changes_encounter
    def battle():
        with pytest.raises(ValueError, match="interrupted"):
            nested()
        with pytest.raises(RuntimeError, match="during capture"):
            h.session._capture().inspect()
        raise ValueError("aborted")

    with pytest.raises(ValueError, match="aborted"):
        battle()
    with pytest.raises(RuntimeError, match="during capture"):
        store.inspect()
    assert not h.session._capture().inspect().changed
