import os
import json
import subprocess
import argparse
import requests
import re
from collections import Counter
from datetime import datetime, timezone
from typing import Dict, Iterable, List, Optional

# Sentinel written into a contributor's nickname/discord_id when a profile entry is
# auto-created for them (here as a release-time fallback, or by nudge-contributor.yml
# when a PR is opened). It means "the contributor has not reviewed this yet" and is
# treated as empty everywhere it would otherwise be displayed, so it never leaks into
# a changelog as a fake nickname or Discord ping.
PENDING_PROFILE = "PENDING_REVIEW"

# Commit-author / co-author emails containing any of these markers are bots or
# tools, never human contributors, so they're excluded from acknowledgement.
_BOT_EMAIL_MARKERS = ("[bot]", "github-actions", "noreply@anthropic.com")

# Login-based bot / AI-agent detection (complements the email markers above).
# Covers any "*[bot]" account plus AI coding agents like GitHub Copilot, which
# open PRs / author commits under a plain login (no "[bot]" suffix) yet are not
# human contributors to acknowledge or add to the contributors table.
_BOT_LOGINS = frozenset({"copilot", "copilot-swe-agent", "dependabot", "jules-invoke"})


def _pr_points(title: str) -> int:
    """Score an included PR for the thank-you list by its case-sensitive title prefix."""
    if title.startswith("MAJOR"):
        return 5
    if title.startswith("CRIT"):
        return 3
    return 1


def _pr_credits(title: str, author: str, coauthors: Iterable[str]) -> Dict[str, float]:
    """Credit each account once. The author's full share wins over any trailer."""
    weight = _pr_points(title)
    shares = {login.lower(): weight / 2 for login in coauthors}
    shares[author.lower()] = weight
    return shares


def order_contributors(logins, points: Dict[str, float]) -> List[str]:
    """Rank by release points, breaking ties case-insensitively by login.

    Contributors without an included PR as author or co-author have zero points.
    """
    return sorted(logins, key=lambda u: (-points.get(u, 0), u.lower()))


def _is_bot_login(login: str) -> bool:
    """True for bot / AI-agent GitHub logins that must never be credited."""
    if not login:
        return True
    lo = login.lower()
    return lo.endswith("[bot]") or lo in _BOT_LOGINS


# GitHub "noreply" commit emails encode the account login directly:
#   12345+login@users.noreply.github.com  (modern, id-prefixed)
#   login@users.noreply.github.com        (legacy)
# Reading the login from here credits a commit author without any API call.
_NOREPLY_EMAIL = re.compile(
    r"^(?:\d+\+)?([A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)@users\.noreply\.github\.com$"
)
_COAUTHOR_TRAILER = re.compile(r"^\s*co-authored-by:\s*.*<([^>]+)>", re.IGNORECASE)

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
        current_clean = current_version.lstrip("v")
        version_tags = [
            t.strip()
            for t in tags
            if _VERSION_RE.match(t.strip()) and t.strip().lstrip("v") != current_clean
        ]
        return version_tags[0] if version_tags else None
    except Exception as e:
        print(f"Error finding previous tag: {e}")
        return None


def _github_headers() -> Dict[str, str]:
    headers = {"Accept": "application/vnd.github.v3+json"}
    token = os.getenv("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"token {token}"
    return headers


def fetch_prs_since_tag(repo: str, previous_tag: str) -> List[Dict]:
    # Date of the previous tag as a real UTC datetime (see _iso_to_utc for why a raw
    # string compare against the API's UTC timestamps is unsafe).
    tag_dt = _iso_to_utc(
        run_command(["git", "log", "-1", "--format=%cI", previous_tag])
    )
    headers = _github_headers()

    pull_requests = []
    page = 1

    while True:
        url = f"https://api.github.com/repos/{repo}/pulls?state=closed&base=main&sort=updated&direction=desc&per_page=100&page={page}"
        response = requests.get(url, headers=headers)
        response.raise_for_status()
        prs = response.json()

        if not prs:
            break

        for pr in prs:
            merged_dt = _iso_to_utc(pr.get("merged_at"))
            if merged_dt is None or (tag_dt is not None and merged_dt <= tag_dt):
                continue

            # Filter out automated release PRs
            author = pr.get("user", {}).get("login", "")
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

    return pull_requests


def logins_from_emails(emails: List[str]) -> set:
    """Resolve GitHub 'noreply' commit emails to their login (original case
    preserved), skipping bots, GitHub's ``web-flow`` merge author, and any
    private/non-noreply address that can't be mapped to a login offline."""
    logins: Dict[str, str] = {}  # lower-case login -> first-seen canonical case
    for email in emails:
        email = email.strip()
        if not email or "@" not in email:
            continue
        if any(marker in email.lower() for marker in _BOT_EMAIL_MARKERS):
            continue
        m = _NOREPLY_EMAIL.match(email)
        if not m:
            continue
        login = m.group(1)
        if login.lower() == "web-flow" or _is_bot_login(login):
            continue
        logins.setdefault(login.lower(), login)
    return set(logins.values())


def parse_commit_contributors(
    git_log_text: str,
) -> tuple[set[str], Dict[str, set[str]]]:
    """Keep all contributors for thanks, and only explicit co-authors for points."""
    emails = []
    coauthors = {}
    for record in git_log_text.split("\0"):
        if not record:
            continue
        sha, author, body = record.split("\n", 2)
        trailers = [
            m.group(1).strip()
            for line in body.splitlines()
            if (m := _COAUTHOR_TRAILER.match(line))
        ]
        emails.append(author)
        emails.extend(trailers)
        if logins := logins_from_emails(trailers):
            coauthors[sha] = logins
    return logins_from_emails(emails), coauthors


def fetch_commit_contributors(
    previous_tag: Optional[str],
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
    return parse_commit_contributors(raw)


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
        if not login or login.lower() in existing or _is_bot_login(login):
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
    names = {u.lower(): u for u in extra_contributors or ()}
    points = Counter()
    coauthors = coauthors or {}

    for pr in pull_requests:
        labels = [l["name"].lower() for l in pr.get("labels", [])]
        if any(l in labels for l in ["ignore-for-changelog", "exclude-from-changelog"]):
            continue

        login = pr["user"]["login"]
        collaborators = coauthors.get(pr["number"], ())
        points.update(_pr_credits(pr["title"], login, collaborators))
        names[login.lower()] = login
        for user in collaborators:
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
        f.write(
            f"This release includes {total_included_prs} merged pull requests with {num_enhancements} enhancements and {num_bugs} bug fixes!\n\n"
        )

        if highlights:
            f.write(f"{highlights}\n\n")

        # Discord Section
        f.write("### 💬 Join the [Discord](https://discord.gg/Vkvdawxd5s)!\n")
        f.write(
            "Want to stay updated or get involved? Join our server for the latest updates on what's going on, or to get help from our custom AI assistant dedicated to Ankimon development!\n\n"
        )

        f.write("— h0tp 💖\n\n***\n\n")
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
    args = parser.parse_args()

    # Validate the version before it's ever used to build a file path (defensive,
    # even though workflow_dispatch is maintainer-only).
    if not _VERSION_RE.match(args.version.strip()):
        raise SystemExit(
            f"Error: invalid version {args.version!r}; expected e.g. 2.04 or 2.04-E."
        )

    prev_tag = get_previous_tag(args.version)
    print(f"Previous tag: {prev_tag}")

    prs = []
    if prev_tag:
        prs = fetch_prs_since_tag(args.repo, prev_tag)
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
    commit_contributors, coauthors_by_commit = fetch_commit_contributors(prev_tag)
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
