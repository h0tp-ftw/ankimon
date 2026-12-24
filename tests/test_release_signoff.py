"""Release notes and their shorter Discord announcement share one sign-off."""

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
    ("version", "highlights"),
    [("9.9", ""), ("9.9-E", "Please try AnkiSync.\n\nThanks for testing!")],
)
def test_release_signoff_before_discord_invite(
    tmp_path, monkeypatch, version, highlights
):
    monkeypatch.chdir(tmp_path)
    prepare_release.generate_changelogs(version, [], highlights, {})
    path = tmp_path / f"assets/changelogs/{version}.md"
    notes = path.read_text(encoding="utf-8")
    signoff = "— scotej & h0tp 💖"
    assert notes.count(signoff) == 1
    assert "— h0tp 💖" not in notes
    assert f"{signoff}\n\n### 💬 Join the [Discord]" in notes
    if highlights:
        assert f"{highlights}\n\n{signoff}" in notes

    announcement = _discord_notes(monkeypatch, path)
    intro = notes.split("### 💬 Join the [Discord]", 1)[0].rstrip()
    assert announcement == (
        f"{intro}\n\n***\n\n**Download**: "
        f"https://github.com/h0tp-ftw/ankimon/releases/download/{version}/Ankimon.ankiaddon"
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
    assert _discord_notes(monkeypatch, path).startswith("Thanks!\n\n— h0tp 💖\n\n***")
