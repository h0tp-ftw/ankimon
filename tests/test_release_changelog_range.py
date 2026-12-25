"""The changelog of a release starts from the right earlier release."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/prepare_release.py"


def _git(repo, *args, day=1):
    date = f"2026-01-{day:02}T00:00:00+00:00"
    env = {
        **os.environ,
        "GIT_AUTHOR_DATE": date,
        "GIT_COMMITTER_DATE": date,
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
    }
    identity = ("-c", "user.name=Test", "-c", "user.email=test@example.com")
    subprocess.run(["git", *identity, *args], cwd=repo, env=env, check=True)


@pytest.fixture
def previous_tag(tmp_path, monkeypatch):
    """Tag a new repository with `tags`, oldest first, and ask the script."""
    # Git sets GIT_DIR for hooks in a linked worktree. It wins over `cwd`, so the
    # commits and tags below would land in the developer's own repository.
    for name in [name for name in os.environ if name.startswith("GIT_")]:
        monkeypatch.delenv(name)

    def ask(version, tags):
        _git(tmp_path, "init", "--quiet")
        for day, tag in enumerate(tags, start=1):
            _git(tmp_path, "commit", "--quiet", "--allow-empty", "-m", tag, day=day)
            _git(tmp_path, "tag", tag, "-m", f"Release {tag}", day=day)
        result = subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "--version",
                version,
                "--print-previous-tag",
            ],
            cwd=tmp_path,
            capture_output=True,
            text=True,
            check=True,
        )
        return result.stdout

    return ask


@pytest.mark.parametrize(
    ("version", "tags", "expected"),
    [
        # A stable release skips the experimental ones, even its own.
        ("2.8.0", ["1.39", "2.03", "2.7.2-E", "2.8.0-E"], "2.03"),
        ("v2.8.0", ["2.03", "2.8.0-E"], "2.03"),
        # Its own tag exists by the time the workflow asks for the link.
        ("2.8.0", ["2.03", "2.8.0-E", "2.8.0"], "2.03"),
        ("v2.8.0", ["2.03", "2.8.0-E", "2.8.0"], "2.03"),
        # The newest stable release counts, not the first one.
        ("2.9.0", ["2.03", "2.8.0", "2.9.0-E"], "2.8.0"),
        # An experimental release follows the newest release of either channel.
        ("2.8.0-E", ["2.03", "2.7.1-E", "2.7.2-E"], "2.7.2-E"),
        ("2.8.1-E", ["2.7.2-E", "2.8.0-E", "2.8.0"], "2.8.0"),
        # Tags that aren't releases never count.
        ("2.8.0", ["2.03", "nightly-release", "1.362c"], "2.03"),
        ("2.8.0", ["2.7.2-E", "2.8.0-E"], ""),
    ],
)
def test_changelog_starts_from(previous_tag, version, tags, expected):
    # The workflows read this output, so it holds the tag and nothing else.
    assert previous_tag(version, tags) == f"{expected}\n"


@pytest.mark.parametrize(
    ("name", "version"), [("release.yml", "$VERSION"), ("main.yml", "$CURRENT_TAG")]
)
def test_workflows_link_the_same_range_as_the_changelog(name, version):
    workflow = (ROOT / ".github/workflows" / name).read_text(encoding="utf-8")

    assert f'--version "{version}" --print-previous-tag)' in workflow
    assert "for-each-ref" not in workflow
