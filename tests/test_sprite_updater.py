import requests
import json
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
    found = {"status": "update_available", "added": ["a.png"]}
    for quiet in ({"status": "up_to_date"}, {"status": "snoozed"}):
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
    marks.queries.pop()[1]({"status": "update_available", "added": ["a.png"]})
    assert marks.marks == []


@pytest.fixture
def with_version(monkeypatch, tmp_path):
    """update_sprites_with_version on a folder with one sprite."""
    monkeypatch.setattr(su, "user_path_sprites", str(tmp_path / "sprites"))
    monkeypatch.setattr(su.services, "logger", mock.Mock())
    (tmp_path / "sprites").mkdir()
    (tmp_path / "sprites" / "1.png").write_bytes(b"old")
    run = types.SimpleNamespace(found=None, applied=[], percents=[], messages=[])
    monkeypatch.setattr(su, "calculate_sprite_diff", lambda *_a, **_k: run.found)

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


def test_a_player_without_sprites_does_not_get_them_all(with_version):
    with_version.found = NEW
    (with_version.folder / "1.png").unlink()
    assert with_version.start() is None
    assert with_version.applied == []
