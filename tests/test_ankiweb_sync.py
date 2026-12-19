"""Run the save lifecycle with real workers and a deterministic GUI queue."""

from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from test_save_sync import change, make_peer

from Ankimon.functions.mobile_sync import mobile_sync_guard
from Ankimon.pyobj import ankiweb_sync as integration
from Ankimon.pyobj import backup_manager
from Ankimon.save_sync import SyncStore


@pytest.fixture
def host(tmp_path, monkeypatch):
    peer = make_peer(tmp_path / "main", 100)
    profile = {"syncUser": "Trainer", "syncMedia": True, "syncKey": "local"}
    pm = SimpleNamespace(
        profile=profile,
        profileFolder=lambda: str(peer.media.parent),
        sync_auth=lambda: profile.get("syncKey"),
        media_syncing_enabled=lambda: profile["syncMedia"],
    )
    hooks = SimpleNamespace(sync_will_start=[], media_sync_did_start_or_stop=[])
    queue = []
    idle = []
    ui = Mock()
    ui.choose_sync.return_value = None
    from Ankimon.pyobj.database_manager import AnkimonDB

    db = AnkimonDB(db_path=peer.target)
    services = SimpleNamespace(db=db, ui=ui, logger=Mock())
    monkeypatch.setattr(integration, "services", services)
    monkeypatch.setattr(backup_manager, "services", services)
    monkeypatch.setattr(
        integration, "call_when_anki_idle", lambda task, *args: idle.append(task)
    )
    monkeypatch.setattr(
        backup_manager.BackupManager,
        "_active_profile_folder",
        staticmethod(lambda: peer.media.parent),
    )
    manager = backup_manager.BackupManager(services.logger, Mock())
    mw = SimpleNamespace(
        pm=pm,
        col=object(),
        media_syncer=SimpleNamespace(is_syncing=lambda: False),
        taskman=SimpleNamespace(
            run_in_background=lambda task, done, uses_collection=True: queue.append(
                (task, done, uses_collection)
            )
        ),
    )
    session = integration.register_save_sync(mw, hooks, manager)
    session.resume_reviews = Mock()

    def drain():
        with ThreadPoolExecutor(max_workers=1) as pool:
            while idle or queue:
                if idle:
                    idle.pop(0)()
                else:
                    task, done, _ = queue.pop(0)
                    future = pool.submit(task)
                    future.exception(timeout=3)
                    done(future)

    yield SimpleNamespace(**locals())
    db.close()


def test_default_is_off_and_reloads_never_stack_hooks(host):
    h = host
    h.session.before_sync()
    h.session.media_changed(False)
    assert not h.queue and not h.idle and not list(h.peer.media.iterdir())
    current = integration.register_save_sync(h.mw, h.hooks, h.manager)
    assert h.hooks.sync_will_start == [current.before_sync]
    assert h.hooks.media_sync_did_start_or_stop == [current.media_changed]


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
    dev = SyncStore(other, store.media, store.owner, account=store.account)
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
    h.ui.warn.assert_not_called()


def test_corrupt_pairing_remains_gated_and_disconnectable(host):
    h = host
    store = h.session._capture()
    store.create()
    store.state.write_bytes(b"{")
    session = integration.register_save_sync(h.mw, h.hooks, h.manager)
    assert session.active()
    h.drain()
    h.ui.warn.assert_called_once()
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
    _, text, choices = h.ui.choose_sync.call_args.args
    assert "¥45" in text
    assert "¥100" in choices[0]
    assert len(choices) == 2
