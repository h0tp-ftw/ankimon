"""The Update Manager page closes the sound player for the whole install.

Windows refuses to delete a file that is still open, and the sound player keeps
the last effect it played open, so one hit sound made the updater fail on that
file and roll back. The page closes the player on the GUI thread before the
worker starts and lets sounds play again however the install ends.
"""

import pytest

from Ankimon.pyobj import sprite_updater
from test_update_manager_web import _HeldQueryOp, bridge, updater, web  # noqa: F401


@pytest.fixture
def sound_calls(bridge, monkeypatch):  # noqa: F811
    calls = []
    monkeypatch.setattr(
        updater, "pause_sounds_for_update", lambda: calls.append("pause")
    )
    monkeypatch.setattr(
        updater, "resume_sounds_after_update", lambda: calls.append("resume")
    )
    monkeypatch.setattr(
        bridge,
        "_resolve_source",
        lambda *_args: {
            "source_type": "branch",
            "source_name": "main",
            "label": "main",
            "entry": {},
        },
    )
    monkeypatch.setattr(
        sprite_updater,
        "update_sprites_with_version",
        lambda *_args: calls.append("sprites"),
    )
    return calls


@pytest.mark.parametrize("outcome", ["installed", "rolled back", "crashed"])
def test_install_closes_sounds_for_the_whole_update(
    bridge,  # noqa: F811
    monkeypatch,
    sound_calls,
    outcome,
):
    monkeypatch.setattr(web, "QueryOp", _HeldQueryOp)
    monkeypatch.setattr(_HeldQueryOp, "started", [])
    bridge._git_clone = False
    bridge.loadData = lambda: None
    monkeypatch.setattr(updater, "read_update_state", lambda: {})
    monkeypatch.setattr(updater, "fetch_branch_sha", lambda _name: "abc123")
    monkeypatch.setattr(updater, "fetch_commit_date", lambda _sha: None)
    monkeypatch.setattr(
        updater, "_download_branch_zip", lambda _name, _progress: "update.zip"
    )

    def apply_update(*_args, **_kwargs):
        sound_calls.append("install")
        if outcome == "crashed":
            raise OSError("disk failed")
        return outcome == "installed", outcome, None

    monkeypatch.setattr(updater, "apply_update", apply_update)

    assert bridge.installUpdate("branch", "main") == {"pending": True}
    # The file is closed before the worker can reach the removal step.
    assert sound_calls == ["pause"]

    _HeldQueryOp.started[0].finish()

    # New sprites replace no sound, and can take long.
    after = ["sprites"] if outcome == "installed" else []
    assert sound_calls == ["pause", "install", "resume", *after]
    finished = [
        payload for callback, payload in bridge.sent if callback == "onUpdateFinished"
    ]
    assert [payload["success"] for payload in finished] == [outcome == "installed"]


def test_a_refused_second_install_leaves_the_first_ones_sounds_closed(
    bridge,  # noqa: F811
    sound_calls,
):
    bridge._active_operations.add("install")

    reply = bridge.installUpdate("branch", "main")

    assert reply["success"] is False and "already in progress" in reply["message"]
    assert sound_calls == []
