"""Release notes and their shorter Discord announcement share one sign-off."""

import json
import sys

import pytest

from scripts import generate_discord_changelog, prepare_release


def _discord_notes(monkeypatch, path):
    monkeypatch.setattr(
        sys, "argv", ["generate_discord_changelog.py", "--version", path.stem]
    )
    generate_discord_changelog.main()
    return path.with_name(f"{path.stem}-discord.md").read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("version", "highlights", "channel_tab"),
    [
        ("9.9", "", "Stable"),
        ("9.9-E", "Please try AnkiSync.\n\nThanks for testing!", "Experimental"),
    ],
)
def test_release_signoff_before_discord_invite(
    tmp_path, monkeypatch, version, highlights, channel_tab
):
    monkeypatch.chdir(tmp_path)
    prepare_release.generate_changelogs(version, [], highlights, {})
    path = tmp_path / f"assets/changelogs/{version}.md"
    notes = path.read_text(encoding="utf-8")
    signoff = "— scotej & h0tp 💖"
    assert notes.count(signoff) == 1
    assert "— h0tp 💖" not in notes
    assert "0 merged pull requests" not in notes
    assert "0 enhancements" not in notes
    assert "0 bug fixes" not in notes
    assert f"{signoff}\n\n### 💬 Join the [Discord]" in notes
    if highlights:
        assert f"{highlights}\n\n{signoff}" in notes

    announcement = _discord_notes(monkeypatch, path)
    intro = notes.split("### 💬 Join the [Discord]", 1)[0].rstrip()
    assert "***" not in announcement
    assert announcement == (
        f"{intro}\n\n**Download**: "
        f"https://github.com/h0tp-ftw/ankimon/releases/download/{version}/Ankimon.ankiaddon"
        f"\n\n**Update directly:**"
        f"\nGo to Ankimon → Help → Check for Updates."
        f"\nOpen the {channel_tab} tab under Releases."
        f"\nClick Install."
    )


def test_old_discord_notes_keep_signoff_below_invite(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    path = tmp_path / "assets/changelogs/2.5.2-E.md"
    path.parent.mkdir(parents=True)
    path.write_text(
        "Thanks!\n\n### 💬 Join the [Discord](https://discord.gg/example)!\n"
        "Join our server.\n\n— h0tp 💖\n\n***\n\n## 📜 Full changelog",
        encoding="utf-8",
    )
    announcement = _discord_notes(monkeypatch, path)
    assert announcement.startswith("Thanks!\n\n— h0tp 💖\n\n**Download**:")
    assert "***" not in announcement


def test_discord_signoff_pings_contributors_from_rc(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".all-contributorsrc").write_text(
        json.dumps(
            {
                "contributors": [
                    {
                        "login": "scotej",
                        "nickname": "Scoot",
                        "discord_id": "720180197403525120",
                    },
                    {
                        "login": "h0tp-ftw",
                        "nickname": "h0tp",
                        "discord_id": "445586026451173377",
                    },
                    {
                        "login": "pending",
                        "nickname": "PENDING_REVIEW",
                        "discord_id": "PENDING_REVIEW",
                    },
                    {"login": "alice", "nickname": "alex", "discord_id": "111"},
                    {"login": "bob", "nickname": "alex", "discord_id": ""},
                ]
            }
        ),
        encoding="utf-8",
    )
    path = tmp_path / "assets/changelogs/2.9.1-E.md"
    path.parent.mkdir(parents=True)
    path.write_text(
        "Notes from h0tp about this update.\n\n"
        "— scotej & h0tp & pending & alex 💖\n\n"
        "### 💬 Join the [Discord](https://discord.gg/example)!\n"
        "Join.\n\n***\n\n## 📜 Full changelog",
        encoding="utf-8",
    )
    announcement = _discord_notes(monkeypatch, path)
    assert "Notes from h0tp about this update." in announcement
    assert (
        "— <@720180197403525120> & <@445586026451173377> & pending & alex 💖"
        in announcement
    )


@pytest.mark.parametrize(
    ("total", "enhancements", "bugs", "expected"),
    [
        (0, 0, 0, ""),
        (1, 0, 0, "This release includes 1 merged pull request!"),
        (2, 0, 0, "This release includes 2 merged pull requests!"),
        (
            1,
            1,
            0,
            "This release includes 1 merged pull request with 1 enhancement!",
        ),
        (
            1,
            0,
            1,
            "This release includes 1 merged pull request with 1 bug fix!",
        ),
        (
            4,
            0,
            4,
            "This release includes 4 merged pull requests with 4 bug fixes!",
        ),
        (
            3,
            2,
            0,
            "This release includes 3 merged pull requests with 2 enhancements!",
        ),
        (
            3,
            1,
            1,
            "This release includes 3 merged pull requests with 1 enhancement and 1 bug fix!",
        ),
        (
            3,
            1,
            2,
            "This release includes 3 merged pull requests with 1 enhancement and 2 bug fixes!",
        ),
    ],
)
def test_release_summary_plurals_and_zeroes(total, enhancements, bugs, expected):
    assert prepare_release.format_release_summary(total, enhancements, bugs) == expected
