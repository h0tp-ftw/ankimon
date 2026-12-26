import os
import json
import subprocess
import sys
import argparse
import requests
import re
from collections import Counter
from datetime import datetime, timezone
from typing import AbstractSet, Dict, Iterable, List, Optional

# Sentinel written into a contributor's nickname/discord_id when a profile entry is
# auto-created for them (here as a release-time fallback, or by nudge-contributor.yml
# when a PR is opened). It means "the contributor has not reviewed this yet" and is
# treated as empty everywhere it would otherwise be displayed, so it never leaks into
# a changelog as a fake nickname or Discord ping.
PENDING_PROFILE = "PENDING_REVIEW"

# Some agents use ordinary accounts or omit "[bot]" in GitHub noreply
# addresses. Match whole logins so people with similar names keep their credit.
_BOT_LOGINS = frozenset(
    {
        "anthropic-claude",
        "chatgpt-codex-connector",
        "claude-code",
        "claude-code-action",
        "coderabbitai",
        "codex-cli",
        "copilot",
        "copilot-swe-agent",
        "cursor-agent",
        "cursoragent",
        "dependabot",
        "devin-ai",
        "devin-ai-integration",
        "gemini-cli",
        "gemini-code-assist",
        "github-actions",
        "github-copilot",
        "google-labs-jules",
        "jules-invoke",
        "openai-codex",
        "squirtleai",
        "web-flow",
    }
)


def _is_bot_login(login: str) -> bool:
    """True for bot / AI-agent GitHub logins that must never be credited."""
    if not login:
        return True
    lo = login.lower()
    return lo.endswith("[bot]") or lo in _BOT_LOGINS


def _pr_points(title: str) -> int:
    """Score an included PR for the thank-you list by its case-sensitive title prefix."""
    if title.startswith("MAJOR"):
        return 5
    if title.startswith("CRIT"):
        return 3
    return 1


def _pr_credits(title: str, author: str, coauthors: Iterable[str]) -> Dict[str, float]:
    """Credit each account once. The author's full share wins over any trailer."""
    if _is_bot_login(author):
        return {}
    weight = _pr_points(title)
    shares = {
        login.lower(): weight / 2 for login in coauthors if not _is_bot_login(login)
    }
    shares[author.lower()] = weight
    return shares


def order_contributors(logins, points: Dict[str, float]) -> List[str]:
    """Rank by release points, breaking ties case-insensitively by login.

    Contributors without an included PR as author or co-author have zero points.
    """
    return sorted(logins, key=lambda u: (-points.get(u, 0), u.lower()))


# GitHub "noreply" commit emails encode the account login directly:
#   12345+login@users.noreply.github.com  (modern, id-prefixed)
#   login@users.noreply.github.com        (legacy)
# Reading the login from here credits a commit author without any API call.
_NOREPLY_EMAIL = re.compile(
    r"^(?:\d+\+)?([A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)@users\.noreply\.github\.com$"
)
_COAUTHOR_TRAILER = re.compile(r"^\s*co-authored-by:([^<]*)<([^>]+)>", re.IGNORECASE)

# A release version / tag: digits and dots, optional leading 'v', optional single
# uppercase channel suffix (2.03, v2.03, 2.02-E). Used both to pick the previous tag
# and to validate the --version input before it builds file paths (rejecting
# malformed / path-traversal values early).
_VERSION_RE = re.compile(r"^v?\d+(\.\d+)*(-[A-Z])?$")


def _iso_to_utc(value: Optional[str]) -> Optional[datetime]:
    """Parse a GitHub/git ISO-8601 timestamp into an aware UTC datetime, or None
    for empty/invalid input. Git's ``%cI`` emits the committer's *local* offset
    while the GitHub API emits UTC 'Z' — comparing the two as raw strings is wrong
    (it can skip PRs merged just after the tag), so normalize both to real UTC
    datetimes before comparing."""
    if not value:
        return None
    try:
        s = value.strip()
        if s.endswith("Z"):  # older fromisoformat() rejects a trailing 'Z'
            s = s[:-1] + "+00:00"
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


def run_command(command: List[str], check: bool = True) -> str:
    result = subprocess.run(command, capture_output=True, text=True, check=check)
    return result.stdout.strip()


def get_previous_tag(current_version: str) -> Optional[str]:
    """Return the tag that the changelog of ``current_version`` starts from.

    A stable release starts from the last stable one: its players never got the
    experimental (-E) releases in between, so those changes are new to them. An
    experimental release starts from the newest release of either channel.
    """
    try:
        # Find all tags, sort by creation date
        tags = run_command(
            [
                "git",
                "for-each-ref",
                "--sort=-creatordate",
                "--format=%(refname:short)",
                "refs/tags",
            ]
        ).split("\n")
        # Standard version tags only, excluding the current version. Tolerate a 'v'
        # prefix on either side (tags or the passed-in version) so the exclusion stays
        # accurate regardless of which one carries it.
        current_clean = current_version.strip().lstrip("v")
        stable = "-" not in current_clean
        version_tags = [
            t.strip()
            for t in tags
            if _VERSION_RE.match(t.strip())
            and t.strip().lstrip("v") != current_clean
            and not (stable and "-" in t)
        ]
        return version_tags[0] if version_tags else None
    except Exception as e:
        print(f"Error finding previous tag: {e}", file=sys.stderr)
        return None


def _github_headers() -> Dict[str, str]:
    headers = {"Accept": "application/vnd.github.v3+json"}
    token = os.getenv("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"token {token}"
    return headers


def fetch_prs_since_tag(repo: str, previous_tag: str) -> tuple[List[Dict], set[str]]:
    """Return release PRs and GitHub-identified bots to exclude from git history."""
    # Date of the previous tag as a real UTC datetime (see _iso_to_utc for why a raw
    # string compare against the API's UTC timestamps is unsafe).
    tag_dt = _iso_to_utc(
        run_command(["git", "log", "-1", "--format=%cI", previous_tag])
    )
    headers = _github_headers()

    pull_requests = []
    bot_logins = set()
    page = 1

    while True:
        url = f"https://api.github.com/repos/{repo}/pulls?state=closed&base=main&sort=updated&direction=desc&per_page=100&page={page}"
        response = requests.get(url, headers=headers)
        response.raise_for_status()
        prs = response.json()

        if not prs:
            break

        for pr in prs:
            user = pr.get("user") or {}
            author = user.get("login") or ""
            if user.get("type") == "Bot":
                bot_logins.add(author.lower())
                continue
            merged_dt = _iso_to_utc(pr.get("merged_at"))
            if merged_dt is None or (tag_dt is not None and merged_dt <= tag_dt):
                continue

            # Filter out automated release PRs
            title = pr.get("title", "")
            if (
                _is_bot_login(author)
                or "bump version" in title.lower()
                or "release v" in title.lower()
            ):
                continue

            pull_requests.append(pr)

        # PRs are sorted by 'updated_at'; once the oldest on a page predates the tag
        # we can stop paginating (compared as UTC datetimes, not raw strings).
        oldest_updated = _iso_to_utc(prs[-1].get("updated_at"))
        if (
            tag_dt is not None
            and oldest_updated is not None
            and oldest_updated < tag_dt
        ):
            break

        page += 1

    return pull_requests, bot_logins


def logins_from_emails(
    emails: List[str], bot_logins: AbstractSet[str] = frozenset()
) -> set:
    """Resolve GitHub 'noreply' commit emails to their login (original case
    preserved), skipping bots, GitHub's ``web-flow`` merge author, and any
    private/non-noreply address that can't be mapped to a login offline."""
    logins: Dict[str, str] = {}  # lower-case login -> first-seen canonical case
    for email in emails:
        m = _NOREPLY_EMAIL.match(email.strip())
        if not m:
            continue
        login = m.group(1)
        if _is_bot_login(login) or login.lower() in bot_logins:
            continue
        logins.setdefault(login.lower(), login)
    return set(logins.values())


def parse_commit_contributors(
    git_log_text: str,
    bot_logins: AbstractSet[str] = frozenset(),
) -> tuple[set[str], Dict[str, set[str]]]:
    """Keep all contributors for thanks, and only explicit co-authors for points."""
    emails = []
    coauthors = {}
    for record in git_log_text.split("\0"):
        if not record:
            continue
        sha, author, body = record.split("\n", 2)
        trailers = [
            m.group(2).strip()
            for line in body.splitlines()
            if (m := _COAUTHOR_TRAILER.match(line))
            and not m.group(1).rstrip().lower().endswith("[bot]")
        ]
        emails.append(author)
        emails.extend(trailers)
        if logins := logins_from_emails(trailers, bot_logins):
            coauthors[sha] = logins
    return logins_from_emails(emails, bot_logins), coauthors


def fetch_commit_contributors(
    previous_tag: Optional[str],
    bot_logins: AbstractSet[str] = frozenset(),
) -> tuple[set[str], Dict[str, set[str]]]:
    if not previous_tag:
        return set(), {}
    try:
        # -z separates commits even when the body contains multiple lines.
        raw = run_command(
            ["git", "log", f"{previous_tag}..HEAD", "-z", "--format=%H%n%ae%n%b"]
        )
    except Exception as e:
        print(f"Warning: could not read commit contributors from git history: {e}")
        return set(), {}
    return parse_commit_contributors(raw, bot_logins)


def coauthors_by_pr(
    repo: str, pull_requests: List[Dict], by_commit: Dict[str, set[str]]
) -> Dict[int, set[str]]:
    """Link trailers to the PR that introduced the commit on main."""
    merges = {
        pr["merge_commit_sha"]: pr["number"]
        for pr in pull_requests
        if pr.get("merge_commit_sha")
    }
    if not merges:
        return {}
    result: Dict[int, set[str]] = {}
    for sha, logins in by_commit.items():
        if sha in merges:
            result.setdefault(merges[sha], set()).update(logins)
            continue
        # Squashes match directly. Only look up unmatched co-authored commits
        # (e.g. earlier commits in a multi-commit merge or rebase).
        try:
            response = requests.get(
                f"https://api.github.com/repos/{repo}/commits/{sha}/pulls",
                headers=_github_headers(),
                timeout=10,
            )
            response.raise_for_status()
            for pr in response.json():
                if pr["number"] == merges.get(pr.get("merge_commit_sha")):
                    result.setdefault(pr["number"], set()).update(logins)
        except (requests.RequestException, ValueError) as e:
            print(f"Warning: could not match co-authors of {sha} to a PR: {e}")
    return result


def update_manifest(version: str):
    path = "src/Ankimon/manifest.json"
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    data["version"] = version
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
        f.write("\n")
    print(f"Updated {path} to {version}")


def update_contributors(logins):
    """Ensure every contributor login has an entry in ``.all-contributorsrc``,
    auto-creating a ``PENDING_REVIEW`` placeholder profile for anyone new so they
    can self-serve their nickname / Discord ID later (see nudge-contributor.yml).
    ``logins`` is any iterable of GitHub logins — base=main PR authors *and*
    branch-only / co-author contributors — so nobody who shipped code is left out
    of the credits or the README contributors table."""
    path = ".all-contributorsrc"
    if not os.path.exists(path):
        return

    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    # Compare case-insensitively (GitHub logins are), but keep the canonical case.
    existing = {c["login"].lower() for c in data.get("contributors", [])}
    new_found = False

    for login in sorted(logins):
        if _is_bot_login(login) or login.lower() in existing:
            continue
        print(f"Adding new contributor: {login}")
        data["contributors"].append(
            {
                "login": login,
                "name": login,
                "avatar_url": f"https://github.com/{login}.png",
                "profile": f"https://github.com/{login}",
                "contributions": ["code"],
                "nickname": PENDING_PROFILE,
                "discord_id": PENDING_PROFILE,
            }
        )
        existing.add(login.lower())
        new_found = True

    if new_found:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
            f.write("\n")


def format_release_summary(total_prs: int, num_enhancements: int, num_bugs: int) -> str:
    """Describe included PR counts with proper plurals and no zero clauses."""
    if total_prs == 0:
        return ""
    pr_word = "pull request" if total_prs == 1 else "pull requests"
    parts = []
    if num_enhancements:
        word = "enhancement" if num_enhancements == 1 else "enhancements"
        parts.append(f"{num_enhancements} {word}")
    if num_bugs:
        word = "bug fix" if num_bugs == 1 else "bug fixes"
        parts.append(f"{num_bugs} {word}")
    if parts:
        return (
            f"This release includes {total_prs} merged {pr_word} "
            f"with {' and '.join(parts)}!"
        )
    return f"This release includes {total_prs} merged {pr_word}!"


def generate_changelogs(
    version: str,
    pull_requests: List[Dict],
    highlights: str,
    nicknames: Dict,
    extra_contributors: Optional[set] = None,
    coauthors: Optional[Dict[int, set[str]]] = None,
):
    version_no_v = version.lstrip("v")
    os.makedirs("assets/changelogs", exist_ok=True)

    repo_url = "https://github.com/h0tp-ftw/ankimon"

    categories = {
        "critical": [],
        "enhancement": [],
        "bug": [],
        "documentation": [],
        "other": [],
    }

    # Score by case-insensitive login. Branch-only contributors are still
    # thanked, even when none of their commits belongs to a listed PR.
    names = {u.lower(): u for u in extra_contributors or () if not _is_bot_login(u)}
    points = Counter()
    coauthors = coauthors or {}

    for pr in pull_requests:
        labels = [l["name"].lower() for l in pr.get("labels", [])]
        if any(l in labels for l in ["ignore-for-changelog", "exclude-from-changelog"]):
            continue

        login = pr["user"]["login"]
        collaborators = coauthors.get(pr["number"], ())
        credits = _pr_credits(pr["title"], login, collaborators)
        if not credits or pr["user"].get("type") == "Bot":
            continue
        points.update(credits)
        names[login.lower()] = login
        for user in collaborators:
            if user.lower() in credits:
                names.setdefault(user.lower(), user)
        nick_data = nicknames.get(login, {})

        # App Entry (needs explicit markdown links)
        pr_link = f"[#{pr['number']}]({repo_url}/pull/{pr['number']})"
        user_link = f"[@{login}](https://github.com/{login})"

        # Include nickname if it's different from the login and is not empty
        nick = nick_data.get("nickname")
        if nick and nick != login and nick != PENDING_PROFILE:
            user_link += f" ({nick})"

        entry = f"- {pr['title']} {pr_link} {user_link}"

        cat = "other"
        if "critical" in labels:
            cat = "critical"
        elif any(l in labels for l in ["enhancement", "feature", "type: enhancement"]):
            cat = "enhancement"
        elif any(l in labels for l in ["bug", "fix", "type: bug"]):
            cat = "bug"
        elif any(l in labels for l in ["documentation", "docs", "type: documentation"]):
            cat = "documentation"

        categories[cat].append(entry)

    # Build App Changelog (assets/changelogs/<version>.md)
    github_path = f"assets/changelogs/{version_no_v}.md"
    with open(github_path, "w", encoding="utf-8") as f:
        f.write(f"## 🌟 Ankimon v{version_no_v} 🌟\n\n")

        thank_you = "Thank you to all contributors! <3"
        if names:
            # Match profile casing for nickname and Discord ID lookups.
            profiles = {u.lower(): u for u in nicknames}
            c_links = []
            for key in order_contributors(names, points):
                u = profiles.get(key, names[key])
                nick = nicknames.get(u, {}).get("nickname")
                link = f"[@{u}](https://github.com/{u})"
                if nick and nick != u and nick != PENDING_PROFILE:
                    link += f" ({nick})"
                c_links.append(link)
            thank_you = f"A huge thank you to {', '.join(c_links)} for their contributions to this update! <3"

        f.write(f"{thank_you}\n\n")

        # Break down enhancements and bug fixes
        num_enhancements = len(categories["enhancement"])
        num_bugs = len(categories["bug"])
        # Count only PRs actually included in the changelog (excluding filtered ones)
        total_included_prs = sum(len(prs) for prs in categories.values())
        summary = format_release_summary(total_included_prs, num_enhancements, num_bugs)
        if summary:
            f.write(f"{summary}\n\n")

        if highlights:
            f.write(f"{highlights}\n\n")

        f.write("— scotej & h0tp 💖\n\n")

        # Discord Section
        f.write("### 💬 Join the [Discord](https://discord.gg/Vkvdawxd5s)!\n")
        f.write(
            "Want to stay updated or get involved? Join our server for the latest updates on what's going on, or to get help from our custom AI assistant dedicated to Ankimon development!\n\n"
        )

        f.write("***\n\n")
        f.write(f"## 📜 Full changelog — v{version_no_v}\n\n")

        if categories["critical"]:
            f.write("### 🚨 Critical Changes!\n\n")
            f.write("\n".join(categories["critical"]) + "\n\n")
        if categories["enhancement"]:
            f.write("### ✨ Features & Improvements!\n\n")
            f.write("\n".join(categories["enhancement"]) + "\n\n")
        if categories["bug"]:
            f.write("### 🐛 Bug Fixes & Stability!\n\n")
            f.write("\n".join(categories["bug"]) + "\n\n")
        if categories["documentation"]:
            f.write("### 📚 Documentation!\n\n")
            f.write("\n".join(categories["documentation"]) + "\n\n")
        if categories["other"]:
            f.write("### 🔧 Other Changes!\n\n")
            f.write("\n".join(categories["other"]) + "\n\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--version", required=True)
    parser.add_argument("--highlights", default="")
    parser.add_argument("--psa", default="")
    parser.add_argument("--repo", default="h0tp-ftw/ankimon")
    parser.add_argument(
        "--print-previous-tag",
        action="store_true",
        help="only print the tag the changelog starts from, and change nothing",
    )
    args = parser.parse_args()

    # Validate the version before it's ever used to build a file path (defensive,
    # even though workflow_dispatch is maintainer-only).
    if not _VERSION_RE.match(args.version.strip()):
        raise SystemExit(
            f"Error: invalid version {args.version!r}; expected e.g. 2.04 or 2.04-E."
        )

    prev_tag = get_previous_tag(args.version)
    if args.print_previous_tag:
        print(prev_tag or "")
        return
    print(f"Previous tag: {prev_tag}")

    prs = []
    bot_logins = set()
    if prev_tag:
        prs, bot_logins = fetch_prs_since_tag(args.repo, prev_tag)
    else:
        print("No previous tag found, skipping PR fetch.")

    nicknames = {}
    all_contrib_path = ".all-contributorsrc"
    if os.path.exists(all_contrib_path):
        with open(all_contrib_path, "r", encoding="utf-8") as f:
            data = json.load(f)
            for c in data.get("contributors", []):
                nicknames[c["login"]] = {
                    "nickname": c.get("nickname", ""),
                    "discord_id": c.get("discord_id", ""),
                }

    # Acknowledge all contributors, but score only the ones tied to listed PRs.
    commit_contributors, coauthors_by_commit = fetch_commit_contributors(
        prev_tag, bot_logins
    )
    coauthors = coauthors_by_pr(args.repo, prs, coauthors_by_commit)
    if commit_contributors:
        print(
            f"Branch/co-author contributors since {prev_tag}: {', '.join(sorted(commit_contributors))}"
        )

    pr_logins = {pr.get("user", {}).get("login") for pr in prs}
    pr_logins.discard(None)

    update_manifest(args.version)
    update_contributors(pr_logins | commit_contributors)
    generate_changelogs(
        args.version,
        prs,
        args.highlights,
        nicknames,
        extra_contributors=commit_contributors,
        coauthors=coauthors,
    )

    print("Release preparation complete!")


if __name__ == "__main__":
    main()
