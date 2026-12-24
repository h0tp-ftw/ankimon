import requests
import json
import os
import time
import hashlib
import sys
import types
import importlib.util
import pytest
from pathlib import Path
from unittest import mock

from conftest import isolated_modules

_SRC = Path(__file__).parent.parent / "src"


def _load_sprite_updater():
    # Save original sys.modules state
    old_modules = dict(sys.modules)

    # Setup stubs for collections & tests to bypass aqt/Qt dependencies in non-Anki test environment
    if "aqt" not in sys.modules:
        aqt = types.ModuleType("aqt")
        aqt.mw = None
        sys.modules["aqt"] = aqt

    if "aqt.operations" not in sys.modules:
        ops = types.ModuleType("aqt.operations")
        ops.QueryOp = object
        sys.modules["aqt.operations"] = ops

    ge = types.ModuleType("Ankimon.gui_entities")
    ge.AgreementDialog = object
    sys.modules["Ankimon.gui_entities"] = ge

    for name, path in [
        ("Ankimon", _SRC / "Ankimon"),
        ("Ankimon.pyobj", _SRC / "Ankimon" / "pyobj"),
    ]:
        ns = types.ModuleType(name)
        ns.__path__ = [str(path)]
        sys.modules[name] = ns

    spec = importlib.util.spec_from_file_location(
        "Ankimon.resources", _SRC / "Ankimon" / "resources.py"
    )
    res_mod = importlib.util.module_from_spec(spec)
    sys.modules["Ankimon.resources"] = res_mod
    spec.loader.exec_module(res_mod)

    spec = importlib.util.spec_from_file_location(
        "Ankimon.pyobj.download_sprites",
        _SRC / "Ankimon" / "pyobj" / "download_sprites.py",
    )
    ds_mod = importlib.util.module_from_spec(spec)
    sys.modules["Ankimon.pyobj.download_sprites"] = ds_mod
    spec.loader.exec_module(ds_mod)

    spec = importlib.util.spec_from_file_location(
        "Ankimon.pyobj.sprite_updater", _SRC / "Ankimon" / "pyobj" / "sprite_updater.py"
    )
    su_mod = importlib.util.module_from_spec(spec)
    sys.modules["Ankimon.pyobj.sprite_updater"] = su_mod
    spec.loader.exec_module(su_mod)

    # Restore original sys.modules, keeping only the newly imported sprite_updater module
    for k in list(sys.modules.keys()):
        if k not in old_modules and k != "Ankimon.pyobj.sprite_updater":
            del sys.modules[k]
    for k, v in old_modules.items():
        sys.modules[k] = v
    sys.modules["Ankimon.pyobj.sprite_updater"] = su_mod

    return su_mod, ds_mod


su, _ = _load_sprite_updater()


@pytest.fixture
def sprite_download_modules():
    """Keep collection-time Qt mocks out of the real completion callbacks."""
    with isolated_modules(
        "PyQt6",
        extra=("Ankimon.pyobj.download_sprites", "Ankimon.pyobj.sprite_updater"),
    ):
        yield _load_sprite_updater()


@pytest.mark.parametrize("download_kind", ["zip", "diff"])
@pytest.mark.parametrize("success", [True, False])
def test_download_completion_refreshes_sprite_fallbacks(
    monkeypatch, tmp_path, sprite_download_modules, download_kind, success
):
    """Even failed downloads may install files that supersede cached misses."""
    from Ankimon.functions import sprite_functions as sf
    from Ankimon import utils

    updater, downloader = sprite_download_modules
    monkeypatch.setattr(sf.services, "logger", mock.Mock())
    utils._random_item_cache = ["stale-item"]
    root = tmp_path / "sprites"
    (root / "front_default").mkdir(parents=True)
    (root / "front_default" / "25.png").touch()
    monkeypatch.setattr(sf, "pkmnimgfolder", root)
    sf._clear_sprite_cache()
    try:
        assert sf.get_sprite_path("front", "png", 25, False, "F") == (
            f"{root}/front_default/25.png"
        )
        preferred = root / "front_default" / "female" / "25.png"
        preferred.parent.mkdir()
        preferred.touch()

        if download_kind == "diff":
            updater.refresh_sprites()
        else:
            monkeypatch.setattr(downloader, "QMessageBox", mock.Mock())
            dialog = types.SimpleNamespace(
                dest_dir=root,
                status_label=mock.Mock(),
                cancel_button=mock.Mock(),
                start_button=mock.Mock(),
                progress_bar=mock.Mock(),
                accept=mock.Mock(),
                reject=mock.Mock(),
            )
            downloader.DownloadDialog.on_download_finished(
                dialog, success, "Download finished"
            )

        assert utils._random_item_cache is None
        assert Path(sf.get_sprite_path("front", "png", 25, False, "F")) == preferred
    finally:
        sf._clear_sprite_cache()


def test_zip_download_checks_the_sprites_again_and_keeps_the_rest(
    monkeypatch, tmp_path, sprite_download_modules
):
    """The ZIP can be older than the recorded commit, so that commit must not
    count as installed. It still names obsolete files, and a snooze stays."""
    import io
    import zipfile

    updater, downloader = sprite_download_modules
    root = tmp_path / "sprites"
    root.mkdir()
    (root / "obsolete.png").write_bytes(b"old")
    state_path = tmp_path / "sprites_update_state.json"
    state_path.write_text(
        json.dumps({"commit_sha": "recorded", "updated_at": 5, "snooze_until": 7})
    )
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("new.png", b"new")
    monkeypatch.setattr(
        downloader,
        "download_file",
        lambda _url, target, *_a: target.write_bytes(archive.getvalue()) and None,
    )
    finished = []
    thread = downloader.DownloadThread(["https://example.org/sprites.zip"], root)
    thread.download_finished_signal.connect(lambda *result: finished.append(result))
    thread.run()
    assert finished[-1][0] is True
    assert json.loads(state_path.read_text()) == {
        "commit_sha": "recorded",
        "updated_at": 5,
        "snooze_until": 7,
        "unverified": True,
    }

    def blob(data):
        return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()

    revisions = {
        "recorded": {"obsolete.png": blob(b"old"), "missing.png": blob(b"x")},
        "latest": {"new.png": blob(b"new")},
    }
    latest = "recorded"
    monkeypatch.setattr(updater, "_fetch_remote_files", revisions.get)
    monkeypatch.setattr(
        updater,
        "get_sprite_metadata",
        lambda *_a, **_kw: MockResponse({"sha": latest}),
    )
    # The recorded commit is still the newest, but a file of it is missing.
    result = updater.calculate_sprite_diff(root, silent=True)
    assert result["added"] == ["missing.png"]
    latest = "latest"
    assert updater.calculate_sprite_diff(root, silent=True)["deleted"] == [
        "obsolete.png"
    ]
    (root / "obsolete.png").unlink()
    assert updater.calculate_sprite_diff(root, silent=True)["status"] == "up_to_date"
    assert json.loads(state_path.read_text()) == {
        "commit_sha": "latest",
        "updated_at": 5,
        "snooze_until": 7,
    }


def test_zip_download_uses_the_next_mirror_and_keeps_existing_files(
    monkeypatch, tmp_path, sprite_download_modules
):
    import io
    import zipfile

    _updater, downloader = sprite_download_modules
    root = tmp_path / "sprites"
    (root / "front").mkdir(parents=True)
    (root / "front" / "1.png").write_bytes(b"my own")
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as bundle:
        for number in range(200):
            bundle.writestr(f"front/{number}.png", b"%d" % number)
            bundle.writestr(f"back/shiny/{number}.png", b"%d" % number)
    right = hashlib.sha256(archive.getvalue()).hexdigest()

    def download_file(url, target, progress, _is_cancelled):
        if url == "offline":
            raise downloader.DownloadError("offline")
        target.write_bytes(b"damaged" if url == "damaged" else archive.getvalue())
        progress(5_000_000, 10_000_000)
        return right

    def slow_makedirs(*args, _real=os.makedirs, **kwargs):
        time.sleep(0.02)  # Time for another thread to create the same folder.
        _real(*args, **kwargs)

    monkeypatch.setattr(os, "makedirs", slow_makedirs)
    monkeypatch.setattr(downloader, "download_file", download_file)
    thread = downloader.DownloadThread(["offline", "damaged", "good"], root)
    finished, messages, percents = [], [], []
    thread.download_finished_signal.connect(lambda *result: finished.append(result))
    thread.status_signal.connect(messages.append)
    thread.progress_signal.connect(percents.append)
    thread.run()

    assert finished[-1][0] is True
    assert "Downloading sprites: 5 of 10 MB" in messages
    assert percents[-1] == 100
    assert (root / "front" / "1.png").read_bytes() == b"my own"
    assert (root / "front" / "199.png").read_bytes() == b"199"
    assert len(list((root / "back" / "shiny").iterdir())) == 200
    assert not list(root.glob("*.zip"))


@pytest.mark.parametrize("stop", ["cancel", "disk"])
def test_a_stopped_zip_download_tries_no_other_mirror(
    monkeypatch, tmp_path, sprite_download_modules, stop
):
    _updater, downloader = sprite_download_modules
    asked = []

    def download_file(url, target, _progress, is_cancelled):
        asked.append(url)
        target.write_bytes(b"part")
        if stop == "disk":
            raise downloader.DiskError("No space left on device")
        thread.cancel()
        assert is_cancelled()
        raise downloader.Cancelled

    monkeypatch.setattr(downloader, "download_file", download_file)
    thread = downloader.DownloadThread(["one", "two"], tmp_path / "sprites")
    finished = []
    thread.download_finished_signal.connect(lambda *result: finished.append(result))
    thread.run()
    message = {
        "cancel": "Download cancelled.",
        "disk": "Could not save the sprites: No space left on device",
    }[stop]
    assert finished == [(False, message)] and asked == ["one"]
    assert not list((tmp_path / "sprites").iterdir())


def test_the_download_count_only_includes_saved_files(monkeypatch, tmp_path):
    """The Update Manager's animations show the pictures that "Downloading (3/7)"
    says are there, so files that arrive early have to wait for their turn."""
    root = tmp_path / "sprites"
    paths = ["a.png", "b.png", "c.png"]

    def download_files(files, saved, _is_cancelled):
        assert [target.name for _url, target in files] == paths
        files[1][1].write_bytes(b"early")
        files[0][1].write_bytes(b"late")
        saved(2)
        files[2][1].write_bytes(b"last")
        saved(3)

    monkeypatch.setattr(su, "download_files", download_files)
    messages, percents = [], []
    result = su.apply_sprite_changes(
        paths[:2], paths[2:], [], "sha", root, percents.append, messages.append
    )
    assert result == (True, "Successfully updated 3 sprites.")
    assert messages[:2] == ["Downloading (1/3): a.png", "Downloading (3/3): c.png"]
    assert percents == [0, 63, 95, 100]

    def fail(files, *_a):
        raise su.DownloadError(files[1][1])

    monkeypatch.setattr(su, "download_files", fail)
    result = su.apply_sprite_changes(["a.png", "x/b.png"], [], [], "sha", root)
    assert result == (False, "Failed to download sprite: x/b.png")
    result = su.apply_sprite_changes(["a.png", "../b.png"], [], [], "sha", root)
    assert result == (False, "Unsafe sprite path rejected: ../b.png")


def test_git_blob_sha1(tmp_path):
    dest_dir = tmp_path / "sprites"
    dest_dir.mkdir()
    test_file = dest_dir / "test.png"
    content = b"hello"
    test_file.write_bytes(content)

    hasher = hashlib.sha1()
    hasher.update(f"blob {len(content)}\0".encode("utf-8"))
    hasher.update(content)
    expected_sha = hasher.hexdigest()

    local_files = su.get_local_sprites_manifest(dest_dir)

    assert local_files["test.png"] == expected_sha
    assert expected_sha == "b6fc4c620b67d95f953a5c1c1230aaab5db5a1b0"


class MockResponse:
    def __init__(self, json_data, status_code=200):
        self._json_data = json_data
        self.status_code = status_code

    def json(self):
        return self._json_data

    def raise_for_status(self):
        if self.status_code != 200:
            raise Exception("HTTP Error")


def test_sprite_diff_logic(tmp_path, monkeypatch):
    dest_dir = tmp_path / "sprites"
    dest_dir.mkdir()

    (dest_dir / "a.png").write_bytes(b"content_a")
    (dest_dir / "b.png").write_bytes(b"content_b")
    (dest_dir / "c.png").write_bytes(b"content_c")
    (dest_dir / "custom.png").write_bytes(b"user_custom")
    (dest_dir / "download_complete.flag").touch()
    (tmp_path / "sprites_update_state.json").write_text(
        json.dumps({"commit_sha": "old_remote_sha", "snooze_until": 0}),
        encoding="utf-8",
    )

    sha_a = hashlib.sha1(b"blob 9\0content_a").hexdigest()
    sha_b_new = hashlib.sha1(b"blob 13\0new_content_b").hexdigest()
    sha_d = hashlib.sha1(b"blob 9\0content_d").hexdigest()

    mock_commits_api = {
        "sha": "new_remote_sha",
        "commit": {"committer": {"date": "2026-12-20T22:34:40Z"}},
    }
    current_tree = {
        "tree": [
            {"path": "a.png", "type": "blob", "sha": sha_a},
            {"path": "b.png", "type": "blob", "sha": sha_b_new},
            {"path": "d.png", "type": "blob", "sha": sha_d},
            {"path": ".github/workflows/build.yml", "type": "blob", "sha": "x"},
            {"path": "README.md", "type": "blob", "sha": "y"},
            {"path": "LICENSE", "type": "blob", "sha": "z"},
        ]
    }
    previous_tree = {
        "tree": [
            {"path": "a.png", "type": "blob", "sha": sha_a},
            {"path": "b.png", "type": "blob", "sha": "old_b"},
            {"path": "c.png", "type": "blob", "sha": "old_c"},
        ]
    }

    def mock_get(url, *args, **kwargs):
        if "commits/main" in url:
            return MockResponse(mock_commits_api)
        if "git/trees/old_remote_sha" in url:
            return MockResponse(previous_tree)
        if "git/trees/new_remote_sha" in url:
            return MockResponse(current_tree)
        return MockResponse({}, 404)

    monkeypatch.setattr(requests, "get", mock_get)

    progress_events = []
    result = su.calculate_sprite_diff(
        dest_dir,
        progress_callback=lambda percent, message: progress_events.append(
            (percent, message)
        ),
    )

    assert result["status"] == "update_available"
    assert result["remote_sha"] == "new_remote_sha"
    assert result["remote_date"] == "2026-12-20T22:34:40Z"
    assert result["added"] == ["d.png"]
    assert result["modified"] == ["b.png"]
    assert result["deleted"] == ["c.png"]
    assert "custom.png" not in result["deleted"]
    assert ".github/workflows/build.yml" not in result["added"]
    assert "README.md" not in result["added"]
    assert "LICENSE" not in result["added"]
    assert "download_complete.flag" not in su.get_local_sprites_manifest(dest_dir)
    assert progress_events[0][0] == 5
    assert progress_events[-1] == (100, "Sprite update check complete.")
    assert [percent for percent, _message in progress_events] == sorted(
        percent for percent, _message in progress_events
    )


def test_sprite_rate_limit_is_reported_as_a_distinct_error(tmp_path, monkeypatch):
    dest_dir = tmp_path / "sprites"
    response = mock.Mock(
        status_code=403,
        headers={"X-RateLimit-Remaining": "0"},
        text='{"message":"API rate limit exceeded"}',
    )
    response.raise_for_status.side_effect = requests.HTTPError(
        "403 Client Error", response=response
    )
    monkeypatch.setattr(requests, "get", mock.Mock(return_value=response))

    result = su.calculate_sprite_diff(dest_dir)

    assert result["status"] == "error"
    assert result["rate_limited"] is True


def test_sprite_updater_snooze(tmp_path, monkeypatch):
    dest_dir = tmp_path / "sprites"
    dest_dir.mkdir()

    import time
    import json

    state_path = tmp_path / "sprites_update_state.json"
    state_path.write_text(
        json.dumps(
            {"commit_sha": "new_remote_commit_sha", "snooze_until": time.time() + 3600}
        ),
        encoding="utf-8",
    )

    mock_commits_api = {"sha": "new_remote_commit_sha"}
    calls = []

    def mock_get(url, *args, **kwargs):
        calls.append(url)
        return MockResponse(mock_commits_api)

    import requests

    monkeypatch.setattr(requests, "get", mock_get)

    res_snoozed = su.calculate_sprite_diff(dest_dir, silent=True, ignore_snooze=False)
    assert res_snoozed["status"] == "snoozed"
    assert calls == []

    # 2. With snooze active and ignore_snooze=True -> should ignore snooze and proceed
    mock_tree_api = {"tree": [{"path": "a.png", "type": "blob", "sha": "some_sha"}]}

    def mock_get_full(url, *args, **kwargs):
        if "commits/main" in url:
            return MockResponse(mock_commits_api)
        return MockResponse(mock_tree_api)

    monkeypatch.setattr(requests, "get", mock_get_full)

    res_ignored = su.calculate_sprite_diff(dest_dir, silent=True, ignore_snooze=True)
    assert res_ignored["status"] == "update_available"
    assert res_ignored["added"] == ["a.png"]


def test_failed_deletion_does_not_record_success(tmp_path, monkeypatch):
    dest_dir = tmp_path / "sprites"
    dest_dir.mkdir()
    obsolete = dest_dir / "obsolete.png"
    obsolete.write_bytes(b"old")

    original_unlink = Path.unlink

    def fail_obsolete_unlink(path, *args, **kwargs):
        if path == obsolete:
            raise OSError("file is locked")
        return original_unlink(path, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", fail_obsolete_unlink)
    write_state = mock.MagicMock()
    monkeypatch.setattr(su, "_write_update_state", write_state)
    thread = su.SpriteUpdateDiffThread(
        [], [], ["obsolete.png"], "new_remote_sha", dest_dir
    )

    thread.run()

    write_state.assert_not_called()
    assert obsolete.exists()
    assert not (tmp_path / "sprites_update_state.json").exists()


def test_unsafe_paths_are_not_managed():
    assert not su._is_managed_sprite_path("../outside.png")
    assert not su._is_managed_sprite_path("C:/outside.png")
    assert not su._is_managed_sprite_path(".github/workflows/build.yml")
    assert su._is_managed_sprite_path("front_default/25.png")


@pytest.fixture
def marks(monkeypatch):
    """What check_for_new_sprites reports, without opening anything."""
    from Ankimon import background_ops, update_notice

    window = types.SimpleNamespace(col=object())
    monkeypatch.setattr(sys.modules["aqt"], "mw", window)
    seen = types.SimpleNamespace(window=window, queries=[], marks=[])
    monkeypatch.setattr(
        background_ops, "run_query", lambda *query: seen.queries.append(query)
    )
    monkeypatch.setattr(
        update_notice, "set_waiting", lambda *mark: seen.marks.append(mark)
    )
    return seen


def test_new_sprites_are_marked_and_open_nothing(marks):
    su.check_for_new_sprites()
    _check, done, failed = marks.queries.pop()
    found = {"status": "update_available", "new": True, "added": ["a.png"]}
    # Files to repair, or the first download, are the player's own choice.
    repair = {**found, "new": False}
    for quiet in ({"status": "up_to_date"}, {"status": "snoozed"}, repair):
        done(quiet)
    done({"status": "error", "error": "offline"})
    failed(RuntimeError("offline"))
    assert marks.marks == []
    done(found)
    assert marks.marks == [("sprites", found)]
    # There is no pop-up left to open.
    assert not hasattr(su, "SpriteUpdateDialog") and not hasattr(su, "QMessageBox")


def test_a_check_from_another_profile_marks_nothing(marks):
    su.check_for_new_sprites()
    marks.window.col = object()
    marks.queries.pop()[1]({"status": "update_available", "new": True})
    assert marks.marks == []


def test_the_startup_check_respects_the_pause(marks, monkeypatch, tmp_path):
    monkeypatch.setattr(su, "user_path_sprites", str(tmp_path / "sprites"))
    state = {"snooze_until": time.time() + 999}
    (tmp_path / "sprites_update_state.json").write_text(json.dumps(state))
    asked = mock.Mock(side_effect=AssertionError("a pause needs no request"))
    monkeypatch.setattr(su, "get_sprite_metadata", asked)
    su.check_for_new_sprites()
    assert marks.queries.pop()[0]()["status"] == "snoozed"


@pytest.fixture
def with_version(monkeypatch, tmp_path):
    """update_sprites_with_version on a folder with one sprite."""
    monkeypatch.setattr(su, "user_path_sprites", str(tmp_path / "sprites"))
    monkeypatch.setattr(su.services, "logger", mock.Mock())
    (tmp_path / "sprites").mkdir()
    (tmp_path / "sprites" / "1.png").write_bytes(b"old")
    run = types.SimpleNamespace(found=None, applied=[], percents=[], messages=[])

    def compare(folder, **options):
        # Nobody looks at the list of files, so the player's own ones stay.
        assert options == {"keep_custom": True}
        return run.found

    monkeypatch.setattr(su, "calculate_sprite_diff", compare)

    def apply(added, modified, deleted, sha, dest, progress, status):
        run.applied.append((added, modified, deleted, sha))
        status("Downloading (1/2): front_default/1.png")
        progress(50)
        return run.works, "message"

    run.works = True
    monkeypatch.setattr(su, "apply_sprite_changes", apply)
    run.start = lambda: su.update_sprites_with_version(
        run.percents.append, run.messages.append
    )
    run.folder = tmp_path / "sprites"
    return run


NEW = {
    "status": "update_available",
    "new": True,
    "added": ["a"],
    "modified": ["b"],
    "deleted": ["c"],
    "remote_sha": "sha",
}


@pytest.mark.parametrize("works", [True, False])
def test_new_sprites_come_with_a_version(with_version, works):
    with_version.found, with_version.works = NEW, works
    assert with_version.start() is works
    assert with_version.applied == [(["a"], ["b"], ["c"], "sha")]
    assert with_version.percents == [50]
    # A file name says nothing to a player.
    assert with_version.messages == [
        "Checking for new sprites",
        "Updating sprites (1/2)",
    ]


@pytest.mark.parametrize(
    "found, outcome",
    [
        ({"status": "up_to_date"}, None),
        ({"status": "error", "error": "offline"}, False),
        (None, False),  # The version is in place, so nothing may raise.
    ],
)
def test_a_version_is_never_held_up_by_its_sprites(with_version, found, outcome):
    with_version.found = found
    assert with_version.start() is outcome
    assert with_version.applied == []


def test_only_a_newer_set_comes_with_a_version(with_version):
    with_version.found = {**NEW, "new": False}
    assert with_version.start() is None
    assert with_version.applied == []


@pytest.fixture
def github(monkeypatch, tmp_path):
    """Two revisions of the sprites on GitHub, and a folder with the older one."""
    sets = {
        "old": {"same.png": b"1", "changed.png": b"1", "own.png": b"1"},
        "new": {
            "same.png": b"1",
            "changed.png": b"2",
            "own.png": b"2",
            "add.png": b"2",
        },
    }

    def blob(data):
        return hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()

    monkeypatch.setattr(
        su,
        "_fetch_remote_files",
        lambda sha: {path: blob(data) for path, data in sets[sha].items()},
    )
    monkeypatch.setattr(
        su, "get_sprite_metadata", lambda *_a, **_k: MockResponse({"sha": "new"})
    )
    folder = tmp_path / "sprites"
    folder.mkdir()
    for path, data in sets["old"].items():
        (folder / path).write_bytes(data)
    (folder / "own.png").write_bytes(b"drawn by the player")
    state = tmp_path / "sprites_update_state.json"
    state.write_text(json.dumps({"commit_sha": "old"}))
    return types.SimpleNamespace(folder=folder, state=state)


def test_a_version_keeps_pictures_the_player_replaced(github):
    chosen = su.calculate_sprite_diff(github.folder)
    assert chosen["new"] and chosen["modified"] == ["changed.png", "own.png"]
    along = su.calculate_sprite_diff(github.folder, keep_custom=True)
    assert along["modified"] == ["changed.png"] and along["added"] == ["add.png"]


def test_only_own_pictures_are_no_news(github):
    """Every other file is current, so there is nothing to mark or to bring along."""
    (github.folder / "changed.png").write_bytes(b"2")
    (github.folder / "add.png").write_bytes(b"2")
    quiet = su.calculate_sprite_diff(github.folder, keep_custom=True)
    assert quiet["status"] == "up_to_date"
    assert json.loads(github.state.read_text())["commit_sha"] == "new"
    # A check by hand still offers the official picture.
    by_hand = su.calculate_sprite_diff(github.folder, ignore_snooze=True)
    assert by_hand["modified"] == ["own.png"] and not by_hand["new"]


def test_own_pictures_are_safe_when_the_old_set_cannot_be_read(github, monkeypatch):
    known = su._fetch_remote_files

    def fetch(sha):
        if sha == "old":
            raise OSError("offline")
        return known(sha)

    monkeypatch.setattr(su, "_fetch_remote_files", fetch)
    found = su.calculate_sprite_diff(github.folder, keep_custom=True)
    assert found["status"] == "error"
    assert json.loads(github.state.read_text())["commit_sha"] == "old"


def test_a_set_of_unknown_age_is_brought_up_to_date(github):
    """download_sprites.py unpacks a ZIP that can be older than the recorded commit."""
    github.state.write_text(json.dumps({"commit_sha": "new", "unverified": True}))
    found = su.calculate_sprite_diff(github.folder, keep_custom=True)
    assert found["new"] and found["modified"] == ["changed.png", "own.png"]
    assert found["added"] == ["add.png"]


def test_what_counts_as_a_new_set(github):
    github.state.write_text(json.dumps({"commit_sha": "new"}))
    repair = su.calculate_sprite_diff(github.folder, ignore_snooze=True)
    assert repair["status"] == "update_available" and not repair["new"]
    for path in github.folder.iterdir():
        path.unlink()
    github.state.unlink()
    first = su.calculate_sprite_diff(github.folder)
    assert len(first["added"]) == 4 and not first["new"]
