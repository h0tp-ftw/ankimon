"""The update notification shows the published GitHub release notes (#1135).

Maintainers edit the release page after the workflow publishes it, so the
in-app panel reads the release body and only falls back to the repo's
``assets/changelogs/<ver>.md`` when no release is published for the version.
No network: the GitHub calls are monkeypatched.
"""

import sys
import types
from unittest.mock import MagicMock

for name in [
    "aqt",
    "aqt.qt",
    "aqt.utils",
    "aqt.gui_hooks",
    "aqt.operations",
    "aqt.reviewer",
    "aqt.webview",
    "aqt.main",
    "anki",
    "anki.hooks",
    "anki.collection",
    "anki.models",
    "anki.notes",
    "anki.template",
    "anki.buildinfo",
]:
    if name not in sys.modules:
        sys.modules[name] = MagicMock()

if "aqt.operations" in sys.modules:
    sys.modules["aqt.operations"].QueryOp = MagicMock()

import pytest  # noqa: E402

from Ankimon import changelog  # noqa: E402
from Ankimon.pyobj import update_manager  # noqa: E402

REPO = "https://github.com/h0tp-ftw/ankimon"

# Shaped like the body release.yml publishes (CRLF after a web edit).
RELEASE_BODY = (
    "## 🌟 Ankimon v2.5.2-E 🌟\r\n\r\n"
    "Sorry for such a long wait, but thanks a bunch to @Euophrys, @h0tp-ftw "
    "for their contributions to this update! <3\r\n\r\n"
    "### 💬 Join the [Discord](https://discord.gg/Vkvdawxd5s)!\r\n\r\n"
    "— scotej + h0tp 💖\r\n\r\n"
    "### ✨ Features & Improvements!\r\n\r\n"
    "- feat(hud): show Pokémon gender on the reviewer HUD (#1113) #1114 @scotej\r\n"
    "- fix(HP): conflicting `hp`/`current_hp` fields #975 @Nut2026\r\n\r\n"
    "\r\n\r\n---\r\n\r\n"
    "**Full Changelog**: https://github.com/h0tp-ftw/ankimon/compare/2.5.1-E...2.5.2-E\r\n\r\n"
    "***\r\n\r\n"
    "**Download**: https://github.com/h0tp-ftw/ankimon/releases/download/2.5.2-E/Ankimon.ankiaddon"
)


# --- release_body_to_markdown ------------------------------------------------


def test_release_text_is_kept_verbatim():
    md = changelog.release_body_to_markdown(RELEASE_BODY)
    assert "Sorry for such a long wait" in md
    assert "— scotej + h0tp 💖" in md
    assert "\r" not in md


def test_mentions_and_issue_refs_are_linked_like_github():
    md = changelog.release_body_to_markdown(RELEASE_BODY)
    assert "[@Euophrys](https://github.com/Euophrys)" in md
    assert "[@h0tp-ftw](https://github.com/h0tp-ftw) for" in md
    assert f"([#1113]({REPO}/issues/1113))" in md
    assert f"[#1114]({REPO}/issues/1114) [@scotej](https://github.com/scotej)" in md


def test_download_footer_is_dropped_but_full_changelog_kept():
    md = changelog.release_body_to_markdown(RELEASE_BODY)
    assert "Download" not in md
    assert "releases/download" not in md
    assert md.rstrip().endswith(
        "**Full Changelog**: <https://github.com/h0tp-ftw/ankimon/compare/2.5.1-E...2.5.2-E>"
    )


@pytest.mark.parametrize(
    "text",
    [
        "Join the [Discord](https://discord.gg/abc#123)!",
        "see `@decorator` and `#42`",
        "```\n@user #7\n```",
        "mail dev@example.com",
        "<https://example.com/#9>",
        "### Heading",
        "&#123;",
    ],
)
def test_protected_segments_are_left_alone(text):
    assert changelog.release_body_to_markdown(text) == text + "\n"


def test_bare_url_trailing_punctuation_stays_outside_the_link():
    md = changelog.release_body_to_markdown("See https://example.com/x.")
    assert md == "See <https://example.com/x>.\n"


def test_rendered_html_links_everything():
    markdown = pytest.importorskip("markdown")
    html = markdown.markdown(changelog.release_body_to_markdown(RELEASE_BODY))
    assert '<a href="https://github.com/scotej">@scotej</a>' in html
    assert f'<a href="{REPO}/issues/1114">#1114</a>' in html
    assert (
        '<a href="https://github.com/h0tp-ftw/ankimon/compare/2.5.1-E...2.5.2-E">'
        in html
    )
    assert "<code>hp</code>" in html


# --- download_changelog source selection ---------------------------------------


@pytest.fixture
def sources(monkeypatch):
    """Stub the release API and the raw .md download; record what was asked."""
    state = types.SimpleNamespace(release=None, error=None, md_calls=[])

    def fake_fetch(tag):
        state.tag = tag
        update_manager._api_request_state.error = state.error
        return state.release

    monkeypatch.setattr(update_manager, "fetch_release_by_tag", fake_fetch)
    monkeypatch.setattr(
        changelog,
        "read_github_file",
        lambda url: state.md_calls.append(url) or "md file notes",
    )
    return state


def test_published_release_body_wins(sources):
    sources.release = {"tag_name": changelog.addon_ver, "body": RELEASE_BODY}
    result = changelog.download_changelog()
    assert sources.tag == changelog.addon_ver
    assert "Sorry for such a long wait" in result
    assert sources.md_calls == []


@pytest.mark.parametrize("body", [None, "", "  \r\n"])
def test_empty_release_body_falls_back_to_md_file(sources, body):
    sources.release = {"tag_name": changelog.addon_ver, "body": body}
    assert changelog.download_changelog() == "md file notes"


def test_unpublished_release_falls_back_to_md_file(sources):
    sources.error = "not_found"
    assert changelog.download_changelog() == "md file notes"
    assert sources.md_calls[0].endswith(f"/assets/changelogs/{changelog.addon_ver}.md")


@pytest.mark.parametrize("error", ["rate_limited", "connection", "api_error"])
def test_transient_failure_skips_instead_of_switching_source(sources, error):
    sources.error = error
    assert changelog.download_changelog() is changelog.SKIP_CHANGELOG
    assert sources.md_calls == []


def test_unsafe_tag_reports_not_found_without_a_request(monkeypatch):
    api = MagicMock()
    monkeypatch.setattr(update_manager, "_api_get", api)
    assert update_manager.fetch_release_by_tag("../../user") is None
    assert update_manager.consume_api_error() == "not_found"
    api.assert_not_called()


def test_release_by_tag_hits_the_tag_endpoint(monkeypatch):
    api = MagicMock(return_value={"body": "x"})
    monkeypatch.setattr(update_manager, "_api_get", api)
    assert update_manager.fetch_release_by_tag("2.5.2-E") == {"body": "x"}
    api.assert_called_once_with("releases/tags/2.5.2-E")


# --- display ---------------------------------------------------------------------


def test_skip_shows_nothing_and_leaves_saved_notes(monkeypatch):
    window = types.SimpleNamespace(col=None)
    monkeypatch.setattr(changelog, "mw", window)
    queued = []
    monkeypatch.setattr(
        changelog, "run_query", lambda task, done, failed: queued.append(done)
    )
    monkeypatch.setattr(
        changelog, "call_when_anki_idle", lambda callback, **kwargs: callback()
    )
    warning, write = MagicMock(), MagicMock()
    monkeypatch.setattr(changelog, "showWarning", warning)
    monkeypatch.setattr(changelog, "write_local_file", write)

    changelog.check_and_show_changelog(True, True, False)
    queued[0](changelog.SKIP_CHANGELOG)
    warning.assert_not_called()
    write.assert_not_called()
