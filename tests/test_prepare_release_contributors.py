"""Unit tests for contributor acknowledgement in scripts/prepare_release.py.

People whose work reached main are thanked. An included PR gives its author
full credit and each distinct co-author half credit for the thank-you order.
Only the PR itself gets a changelog entry.
"""

import json
import pathlib
import re
import sys
from unittest.mock import Mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))

import prepare_release as pr  # noqa: E402
from datetime import datetime, timezone  # noqa: E402

# --- version validation + timezone-aware date compare (release-review fixes) ---


def test_version_regex_accepts_valid_incl_v_prefix():
    for v in ("2.03", "v2.03", "2.02-E", "1.3962-E", "2", "10.0"):
        assert pr._VERSION_RE.match(v), v


def test_version_regex_rejects_malformed_and_traversal():
    for v in (
        "",
        "sprites",
        "../etc/passwd",
        "2.03; rm -rf /",
        "v",
        "2.03-e",
        "2.0-EE",
    ):
        assert not pr._VERSION_RE.match(v), v


def test_iso_to_utc_normalizes_z_and_offsets():
    assert pr._iso_to_utc("2026-07-05T12:00:00Z") == pr._iso_to_utc(
        "2026-07-05T12:00:00+00:00"
    )
    assert pr._iso_to_utc("2026-07-05T12:00:00+02:00") == datetime(
        2026, 7, 5, 10, 0, tzinfo=timezone.utc
    )


def test_iso_to_utc_empty_and_invalid_are_none():
    assert pr._iso_to_utc(None) is None
    assert pr._iso_to_utc("") is None
    assert pr._iso_to_utc("not-a-date") is None


def test_iso_to_utc_fixes_cross_timezone_ordering():
    # The exact bug: git '%cI' emits a local offset, the API emits UTC 'Z'. A PR
    # merged AFTER the tag can sort BEFORE it as raw strings; as UTC datetimes it
    # orders correctly, so the PR is no longer wrongly skipped.
    tag_local = "2026-07-05T14:00:00+02:00"  # == 12:00 UTC
    merged_api = "2026-07-05T13:00:00Z"  # 13:00 UTC — genuinely later
    assert merged_api < tag_local  # raw-string compare is WRONG
    assert pr._iso_to_utc(merged_api) > pr._iso_to_utc(
        tag_local
    )  # datetime compare is RIGHT


def test_login_from_id_prefixed_noreply():
    assert pr.logins_from_emails(["74561421+hakimh2@users.noreply.github.com"]) == {
        "hakimh2"
    }


def test_login_from_legacy_noreply():
    assert pr.logins_from_emails(["someone@users.noreply.github.com"]) == {"someone"}


def test_login_case_is_preserved():
    # GitHub logins are case-insensitive, but we keep the canonical display case.
    assert pr.logins_from_emails(["66210743+AIbrahimv2@users.noreply.github.com"]) == {
        "AIbrahimv2"
    }


def test_hyphenated_login():
    assert pr.logins_from_emails(["141889580+h0tp-ftw@users.noreply.github.com"]) == {
        "h0tp-ftw"
    }


def test_bots_and_tools_are_skipped():
    emails = [
        "41898282+github-actions[bot]@users.noreply.github.com",
        "198982749+google-labs-jules[bot]@users.noreply.github.com",
        "noreply@anthropic.com",  # Claude co-author trailer
        "noreply@github.com",  # non-users.noreply address
        "1+Copilot@users.noreply.github.com",
        "dependabot@users.noreply.github.com",
        "12+SquirtleAI@users.noreply.github.com",
        "claude-code@users.noreply.github.com",
        "13+OpenAI-Codex@users.noreply.github.com",
        "chatgpt-codex-connector@users.noreply.github.com",
        "cursoragent@users.noreply.github.com",
        "gemini-code-assist@users.noreply.github.com",
        "google-labs-jules@users.noreply.github.com",
        "coderabbitai@users.noreply.github.com",
    ]
    assert pr.logins_from_emails(emails) == set()


def test_web_flow_merge_author_skipped():
    assert pr.logins_from_emails(["web-flow@users.noreply.github.com"]) == set()


def test_private_non_noreply_email_ignored():
    # Can't be resolved to a login offline; skipped here. Such an author is still
    # credited if they also opened a base=main PR (handled elsewhere).
    assert pr.logins_from_emails(["jane@example.com"]) == set()


def test_dedup_is_case_insensitive_first_seen_wins():
    got = pr.logins_from_emails(
        [
            "1+Someon1e@users.noreply.github.com",
            "2+someon1e@users.noreply.github.com",
        ]
    )
    assert got == {"Someon1e"}


def test_parse_author_and_coauthor_trailers():
    log = (
        "sha1\n141889580+h0tp-ftw@users.noreply.github.com\n"
        "feat: port a BRRRR feature\n"
        "\n"
        "Co-authored-by: Jupytrr <291307696+jupiterslegacy@users.noreply.github.com>\n"
        "Co-Authored-By: Hakimh2 <74561421+hakimh2@users.noreply.github.com>\n"
        "Co-Authored-By: Hakimh2 <Hakimh2@users.noreply.github.com>\n"
        "Co-authored-by: Copilot <Copilot@users.noreply.github.com>\n\0"
        "sha2\n74561421+hakimh2@users.noreply.github.com\n"
        "fix: a solo commit\n\0"
    )
    logins, coauthors = pr.parse_commit_contributors(log)
    assert logins == {"h0tp-ftw", "jupiterslegacy", "hakimh2"}
    assert coauthors == {"sha1": {"jupiterslegacy", "hakimh2"}}


def test_coauthor_trailer_is_case_insensitive():
    log = (
        "sha1\n1+author@users.noreply.github.com\n"
        "subject\n\n"
        "co-authored-by: X <9+lowertrailer@users.noreply.github.com>\n"
    )
    logins, coauthors = pr.parse_commit_contributors(log)
    assert logins == {"author", "lowertrailer"}
    assert coauthors == {"sha1": {"lowertrailer"}}


def test_only_human_trailers_reach_pr_matching():
    log = (
        "bots\n1+SquirtleAI@users.noreply.github.com\n"
        "Co-authored-by: new-agent[BOT] <2+new-agent@users.noreply.github.com>\n"
        "Co-authored-by: Claude Opus 5.5 <noreply@anthropic.com>\n"
        "Co-authored-by: Codex <3+openai-codex@users.noreply.github.com>\n\0"
        "mixed\n4+AIbrahimv2@users.noreply.github.com\n"
        "Co-authored-by: Squirtle Bot <SquirtleAI@users.noreply.github.com>\n"
        "Co-authored-by: Claude <5+Claude-Smith@users.noreply.github.com>\n"
    )
    people, by_commit = pr.parse_commit_contributors(log)
    assert people == {"AIbrahimv2", "Claude-Smith"}
    assert by_commit == {"mixed": {"Claude-Smith"}}


def test_empty_inputs():
    assert pr.parse_commit_contributors("") == (set(), {})
    assert pr.logins_from_emails([]) == set()
    assert pr.fetch_commit_contributors(None) == (set(), {})
    assert pr.coauthors_by_pr("owner/repo", [], {"sha": {"Amy"}}) == {}


def test_coauthors_match_squashes_and_commits_in_the_same_pr(monkeypatch):
    prs = [{"number": 42, "merge_commit_sha": "merge"}]
    log = (
        "merge\nmain@users.noreply.github.com\n"
        "Co-authored-by: Amy <Amy@users.noreply.github.com>\n\0"
        "earlier\nbranch@users.noreply.github.com\n"
        "Co-authored-by: Amy <Amy@users.noreply.github.com>\n"
        "Co-authored-by: Ben <Ben@users.noreply.github.com>\n\0"
        "other\nother@users.noreply.github.com\n\0"
    )
    monkeypatch.setattr(pr, "run_command", Mock(return_value=log))
    everyone, commits = pr.fetch_commit_contributors("2.5")
    assert everyone == {"main", "branch", "other", "Amy", "Ben"}
    response = Mock()
    response.json.return_value = [*prs, {"number": 99, "merge_commit_sha": "other"}]
    get = Mock(return_value=response)
    monkeypatch.setattr(pr.requests, "get", get)

    assert pr.coauthors_by_pr("owner/repo", prs, commits) == {42: {"Amy", "Ben"}}
    get.assert_called_once()
    assert (
        get.call_args.args[0]
        == "https://api.github.com/repos/owner/repo/commits/earlier/pulls"
    )


def test_failed_commit_lookup_preserves_known_credits(monkeypatch):
    prs = [{"number": 42, "merge_commit_sha": "merge"}]
    commits = {"unknown": {"Ben"}, "merge": {"Amy"}}
    monkeypatch.setattr(pr.requests, "get", Mock(side_effect=pr.requests.Timeout()))
    assert pr.coauthors_by_pr("owner/repo", prs, commits) == {42: {"Amy"}}


# --- thank-you roll-call ordering (#1137, #1153, #1156) ---


def test_pr_points_use_case_sensitive_title_prefixes():
    assert pr._pr_points("MAJOR: Fix Anki sync") == 5
    assert pr._pr_points("MAJORITY vote") == 5
    assert pr._pr_points("CRIT: Fix the leaderboard") == 3
    assert pr._pr_points("CRITICAL fix") == 3
    for title in (
        "fix: sync",
        "major: sync",
        " CRIT: sync",
        "[MAJOR] sync",
        "fix: CRIT",
    ):
        assert pr._pr_points(title) == 1, title


def test_pr_credits_give_each_coauthor_half_without_diluting_the_author():
    for title, full in [("MAJOR change", 5), ("CRIT fix", 3), ("Update", 1)]:
        coauthors = [
            "Alice",
            "BOB",
            "bob",
            "Cal",
            "Copilot",
            "agent[bot]",
            "SquirtleAI",
        ]
        assert pr._pr_credits(title, "alice", coauthors) == {
            "alice": full,
            "bob": full / 2,
            "cal": full / 2,
        }


def test_order_contributors_most_points_first():
    counts = {"alice": 1, "bob": 3, "carol": 2}
    assert pr.order_contributors({"alice", "bob", "carol"}, counts) == [
        "bob",
        "carol",
        "alice",
    ]


def test_order_contributors_ties_are_case_insensitive_alphabetical():
    counts = {"zed": 2, "Amy": 2, "bea": 2}
    assert pr.order_contributors({"zed", "Amy", "bea"}, counts) == ["Amy", "bea", "zed"]


def test_order_contributors_branch_only_contributors_count_as_zero():
    # Even a regular PR's half-credit outranks a branch-only acknowledgement.
    counts = {"alice": 0.5}
    assert pr.order_contributors({"alice", "Aaron"}, counts) == ["alice", "Aaron"]


def test_order_contributors_scotej_follows_points():
    counts = {"scotej": 10, "alice": 1}
    assert pr.order_contributors({"scotej", "alice", "bob"}, counts) == [
        "scotej",
        "alice",
        "bob",
    ]


def _pr(num, login, title="Regular PR", *labels):
    return {
        "number": num,
        "title": title,
        "user": {"login": login},
        "labels": [{"name": n} for n in labels],
    }


def test_release_excludes_bots_from_all_sources(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    profiles = tmp_path / ".all-contributorsrc"
    profiles.write_text('{"contributors": []}', encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["prepare_release.py", "--version", "9.9"])
    monkeypatch.setattr(pr, "get_previous_tag", lambda version: "9.8")
    monkeypatch.setattr(pr, "update_manifest", Mock())
    prs = [_pr(1, "Alice"), _pr(2, "NewAgent"), _pr(3, "squirtleai")]
    prs[1]["user"]["type"] = "Bot"
    for item in prs:
        item.update(
            merged_at="2026-07-06T00:00:00Z", merge_commit_sha=str(item["number"])
        )
    page = Mock()
    page.json.side_effect = [prs, []]
    monkeypatch.setattr(pr.requests, "get", Mock(return_value=page))
    log = (
        "1\nAlice@users.noreply.github.com\n"
        "Co-authored-by: Bob <Bob@users.noreply.github.com>\n"
        "Co-authored-by: NewAgent <42+newagent@users.noreply.github.com>\n"
        "Co-authored-by: Squirtle Bot <SquirtleAI@users.noreply.github.com>\n\0"
        "2\nNewAgent@users.noreply.github.com\n\0"
        "3\nSquirtleAI@users.noreply.github.com\n\0"
    )
    monkeypatch.setattr(
        pr, "run_command", Mock(side_effect=["2026-07-05T00:00:00Z", log])
    )
    pr.main()

    entries = json.loads(profiles.read_text(encoding="utf-8"))["contributors"]
    assert [entry["login"] for entry in entries] == ["Alice", "Bob"]
    text = (tmp_path / "assets/changelogs/9.9.md").read_text(encoding="utf-8")
    assert re.findall(r"\[@(.*?)\]", text) == ["Alice", "Bob", "Alice"]
    assert re.findall(r"/pull/(\d+)", text) == ["1"]


def test_generate_changelogs_weights_only_the_thank_you_order(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    prs = [
        _pr(1, "scotej", "Improve the HUD", "enhancement"),
        _pr(2, "scotej", "Fix a typo", "bug"),
        _pr(3, "scotej"),
        _pr(4, "alice"),
        _pr(5, "Nut2026"),
        _pr(6, "Nut2026"),
        _pr(7, "zoe", "MAJOR: Improve Anki sync", "enhancement"),
        _pr(8, "bea", "CRIT: Fix the leaderboard", "bug"),
        _pr(9, "bea"),
        # Ignored PRs don't count toward the ordering.
        _pr(10, "alice", "MAJOR: Ignored", "ignore-for-changelog"),
        _pr(11, "alice", "CRIT: Excluded", "exclude-from-changelog"),
    ]
    nicknames = {"Nut2026": {"nickname": "Nuz"}}
    pr.generate_changelogs("9.9", prs, "", nicknames, extra_contributors={"branchy"})

    text = (tmp_path / "assets" / "changelogs" / "9.9.md").read_text(encoding="utf-8")
    thank_you = next(
        line for line in text.splitlines() if line.startswith("A huge thank you")
    )
    # From 5 points down to 0. Bea's CRIT and ordinary PR add up to 4.
    expected = ("zoe", "bea", "scotej", "Nut2026", "alice", "branchy")
    order = [thank_you.index(f"[@{u}]") for u in expected]
    assert order == sorted(order), thank_you
    assert "[@Nut2026](https://github.com/Nut2026) (Nuz)" in thank_you
    assert "9 merged pull requests with 2 enhancements and 2 bug fixes" in text
    assert text.count("MAJOR: Improve Anki sync") == 1
    assert text.count("CRIT: Fix the leaderboard") == 1
    assert "MAJOR: Ignored" not in text
    assert "CRIT: Excluded" not in text


def test_coauthors_earn_half_per_included_pr(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    prs = [
        _pr(1, "zoe", "MAJOR: sync", "enhancement"),
        _pr(2, "bob", "CRIT: recovery", "bug"),
        _pr(3, "Amy", "Regular PR"),
        _pr(4, "bob", "MAJOR: Ignored", "ignore-for-changelog"),
        _pr(5, "bob", "CRIT: Excluded", "exclude-from-changelog"),
        _pr(6, "squirtleai", "Bot PR"),
    ]
    coauthors = {
        1: {"amy", "Cal", "CAL", "ZOE", "Copilot", "new-agent[bot]"},
        2: {"Dee", "amy"},
        3: {"Eve", "BOB"},
        4: {"Eve"},
        5: {"Eve"},
        99: {"Aaron"},
    }
    pr.generate_changelogs(
        "9.9",
        prs,
        "",
        {"Amy": {"nickname": "Amelia"}, "Cal": {"nickname": "Calvin"}},
        extra_contributors={"Aaron", "AMY", "cal", "Claude-Code"},
        coauthors=coauthors,
    )

    text = (tmp_path / "assets/changelogs/9.9.md").read_text(encoding="utf-8")
    thank_you = next(
        line for line in text.splitlines() if line.startswith("A huge thank you")
    )
    # Amy (1 + 2.5 + 1.5) ties Zoe (5), followed by Bob (3 + 0.5),
    # Cal (2.5), Dee (1.5), Eve (0.5) and branch-only Aaron (0).
    assert re.findall(r"\[@([\w-]+)\]", thank_you.lower()) == [
        "amy",
        "zoe",
        "bob",
        "cal",
        "dee",
        "eve",
        "aaron",
    ]
    assert "[@Amy](https://github.com/Amy) (Amelia)" in thank_you
    assert "[@Cal](https://github.com/Cal) (Calvin)" in thank_you
    assert "new-agent[bot]" not in text
    assert "3 merged pull requests with 1 enhancements and 1 bug fixes" in text
    assert text.count("](https://github.com/h0tp-ftw/ankimon/pull/") == 3
    assert "[@Eve]" not in text.split("Full changelog")[1]
