"""Read and reply to Ankimon's Discord help forum on demand."""

import argparse
from datetime import datetime, timezone
import hashlib
from http.client import IncompleteRead
import io
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time
import warnings
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


FORUM_ID = "1511268531369545869"
API = "https://discord.com/api/v10"
REPO_ROOT = Path(__file__).resolve().parents[4]
SKILL_ROOT = Path(__file__).resolve().parents[1]
CONFIG_FILE = SKILL_ROOT / "config.json"  # Local, gitignored, bot-readable defaults.
CONFIG_EXAMPLE_FILE = SKILL_ROOT / "config.example.json"  # Committed template.
CONFIG_JSON_ENV = "ANKIMON_DISCORD_HELP_CONFIG_JSON"
CONFIG_PATH_ENV = "ANKIMON_DISCORD_HELP_CONFIG"
TOKEN_FILE = REPO_ROOT / ".config" / "discord-bot-token"  # Ignored by git.
MESSAGE_LIMIT = 50
REPLY_PART_LIMIT = 2000
REPLY_MAX_PARTS = 4
REPLY_MAX_INPUT_BYTES = REPLY_PART_LIMIT * REPLY_MAX_PARTS * 3
RESOLVED_TAG_NAME = "resolved"
VALID_MODES = ("dry_run", "live")
DEFAULT_SCAN_LIMIT = 8
DEFAULT_HISTORY_TOKENS = 40000
DEFAULT_THREAD_TOKENS = 10000
DEFAULT_CONFIG = {
    "mode": "dry_run",
    "github": {
        "issues": False,
        "draft_prs": False,
    },
    "scan": {
        "limit": DEFAULT_SCAN_LIMIT,
        "history_tokens": DEFAULT_HISTORY_TOKENS,
        "thread_tokens": DEFAULT_THREAD_TOKENS,
    },
    "reply_footer": "",
}
ADMIN_USER_ID = "445586026451173377"
MAINTAINER_ROLE_ID = "1257348182149431298"
MODERATOR_ROLE_ID = "1241773562629718152"
SCREENSHOT_MAX_BYTES = 5 * 1024 * 1024
SCREENSHOT_MAX_PIXELS = 12_000_000
SCREENSHOT_MAX_EDGE = 2048
SCREENSHOT_FORMATS = {
    "image/png": "PNG",
    "image/jpeg": "JPEG",
    "image/webp": "WEBP",
}


class DiscordError(Exception):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def size(value):
    return len(encode(value).encode("utf-8"))


def _utf16_units(value):
    """Count Discord's UTF-16 code-unit limit without splitting Unicode code points."""
    return sum(2 if ord(character) > 0xFFFF else 1 for character in value)


def _normalize_line_endings(value):
    return value.replace("\r\n", "\n").replace("\r", "\n")


def format_reply_footer(footer, *, source_label="config.json"):
    """Format an optional reply footer using Discord small text (-# )."""
    if footer is None:
        return ""
    if not isinstance(footer, str):
        raise DiscordError(f"reply_footer in {source_label} must be a string or null.")
    normalized = _normalize_line_endings(footer).strip()
    if not normalized:
        return ""
    lines = []
    for line in normalized.split("\n"):
        stripped = line.strip()
        if not stripped or stripped == "-#":
            continue
        if stripped.startswith("-# "):
            lines.append(stripped)
        else:
            lines.append(f"-# {stripped}")
    result = "\n".join(lines)
    if result and _utf16_units(result) >= REPLY_PART_LIMIT:
        raise DiscordError(
            "The configured reply_footer is too long to fit in a Discord message."
        )
    return result


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _default_config_copy():
    return {
        "mode": DEFAULT_CONFIG["mode"],
        "github": dict(DEFAULT_CONFIG["github"]),
        "scan": dict(DEFAULT_CONFIG["scan"]),
        "reply_footer": DEFAULT_CONFIG["reply_footer"],
    }


def _validate_config_object(raw, *, source, source_label, config_exists=True):
    """Validate a decoded config dict and return a normalized report."""
    if not isinstance(raw, dict):
        raise DiscordError(f"{source_label} must contain a JSON object.")

    allowed_top = {"mode", "github", "scan", "reply_footer"}
    unknown_top = sorted(set(raw) - allowed_top)
    if unknown_top:
        raise DiscordError(f"Unknown {source_label} setting(s): {', '.join(unknown_top)}.")

    missing_keys = []
    if "mode" not in raw:
        missing_keys.append("mode")
    mode = raw.get("mode", DEFAULT_CONFIG["mode"])
    if not isinstance(mode, str) or mode not in VALID_MODES:
        raise DiscordError(f"mode in {source_label} must be 'dry_run' or 'live'.")

    if "github" not in raw:
        missing_keys.extend(("github.issues", "github.draft_prs"))
        github_raw = {}
    else:
        github_raw = raw["github"]
        if not isinstance(github_raw, dict):
            raise DiscordError(f"github in {source_label} must be a JSON object.")
        unknown_github = sorted(set(github_raw) - {"issues", "draft_prs"})
        if unknown_github:
            raise DiscordError(f"Unknown github setting(s) in {source_label}: {', '.join(unknown_github)}.")
    github = {}
    for key in ("issues", "draft_prs"):
        if "github" in raw and key not in github_raw:
            missing_keys.append(f"github.{key}")
        value = github_raw.get(key, DEFAULT_CONFIG["github"][key])
        if not isinstance(value, bool):
            raise DiscordError(f"github.{key} in {source_label} must be a boolean.")
        github[key] = value

    if "scan" not in raw:
        missing_keys.extend(("scan.limit", "scan.history_tokens", "scan.thread_tokens"))
        scan_raw = {}
    else:
        scan_raw = raw["scan"]
        if not isinstance(scan_raw, dict):
            raise DiscordError(f"scan in {source_label} must be a JSON object.")
        unknown_scan = sorted(set(scan_raw) - {"limit", "history_tokens", "thread_tokens"})
        if unknown_scan:
            raise DiscordError(f"Unknown scan setting(s) in {source_label}: {', '.join(unknown_scan)}.")
        for key in ("limit", "history_tokens", "thread_tokens"):
            if key not in scan_raw:
                missing_keys.append(f"scan.{key}")
    limit = scan_raw.get("limit", DEFAULT_SCAN_LIMIT)
    history_tokens = scan_raw.get("history_tokens", DEFAULT_HISTORY_TOKENS)
    thread_tokens = scan_raw.get("thread_tokens", DEFAULT_THREAD_TOKENS)
    if not (_is_int(limit) and 1 <= limit <= 25):
        raise DiscordError(f"scan.limit in {source_label} must be an integer from 1 to 25.")
    if not (
        _is_int(history_tokens)
        and _is_int(thread_tokens)
        and 768 <= thread_tokens <= history_tokens <= 100000
    ):
        raise DiscordError(
            f"scan.thread_tokens and scan.history_tokens in {source_label} must satisfy "
            "768 <= thread_tokens <= history_tokens <= 100000."
        )

    if "reply_footer" not in raw:
        missing_keys.append("reply_footer")
    reply_footer = format_reply_footer(
        raw.get("reply_footer", DEFAULT_CONFIG["reply_footer"]),
        source_label=source_label,
    )

    status = "partial" if missing_keys else "ok"
    result = {
        "status": status,
        "source": source,
        "config_exists": config_exists,
        "needs_maintainer": bool(missing_keys),
        "missing_keys": missing_keys,
        "config": {
            "mode": mode,
            "github": github,
            "scan": {
                "limit": limit,
                "history_tokens": history_tokens,
                "thread_tokens": thread_tokens,
            },
            "reply_footer": reply_footer,
        },
    }
    if missing_keys:
        result["message"] = (
            f"{source_label} is missing key(s): {', '.join(missing_keys)}; "
            "safe defaults filled them in."
        )
    return result


def _load_config_file(path, *, source, source_label):
    try:
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError, UnicodeError) as exc:
        raise DiscordError(f"Could not read {source_label}: {exc}") from None
    return _validate_config_object(raw, source=source, source_label=source_label, config_exists=True)


def load_config_report(config_path=None):
    """Load and validate non-secret defaults from env vars, config.json, or safe defaults."""
    if config_path is None:
        env_json = os.environ.get(CONFIG_JSON_ENV, "").strip()
        if env_json:
            try:
                raw = json.loads(env_json)
            except (json.JSONDecodeError, UnicodeError) as exc:
                raise DiscordError(f"Could not parse {CONFIG_JSON_ENV}: {exc}") from None
            return _validate_config_object(
                raw, source="env", source_label=CONFIG_JSON_ENV, config_exists=True
            )
        env_path = os.environ.get(CONFIG_PATH_ENV, "").strip()
        if env_path:
            path = Path(env_path)
            if not path.is_file():
                raise DiscordError(f"{CONFIG_PATH_ENV} does not point to a readable file: {path}")
            return _load_config_file(path, source="env_file", source_label=CONFIG_PATH_ENV)
        path = CONFIG_FILE
    else:
        path = Path(config_path)

    if not path.exists():
        return {
            "status": "missing",
            "source": "default",
            "config_exists": False,
            "needs_maintainer": True,
            "message": (
                "No config.json found; using safe dry_run defaults. "
                f"Copy config.example.json to config.json or set {CONFIG_JSON_ENV} to configure defaults."
            ),
            "missing_keys": [],
            "config": _default_config_copy(),
        }
    return _load_config_file(path, source="file", source_label="config.json")


def load_config(config_path=None):
    """Load and validate non-secret skill defaults from env vars or config.json."""
    return load_config_report(config_path)["config"]


def _inspect_config_health(config_path=None):
    """Return a structured config health summary without raising on invalid config."""
    if config_path is None and os.environ.get(CONFIG_JSON_ENV, "").strip():
        source = "env"
        path = None
    elif config_path is None and os.environ.get(CONFIG_PATH_ENV, "").strip():
        source = "env_file"
        path = Path(os.environ.get(CONFIG_PATH_ENV, "").strip())
    else:
        source = "file"
        path = CONFIG_FILE if config_path is None else Path(config_path)
    try:
        report = load_config_report(config_path)
    except DiscordError as exc:
        return {
            "status": "invalid",
            "source": source,
            "config_path": str(path) if path is not None else None,
            "example_path": str(CONFIG_EXAMPLE_FILE),
            "config_exists": path.is_file() if path is not None else True,
            "needs_maintainer": True,
            "error": str(exc),
        }
    summary = {
        "status": report["status"],
        "source": report["source"],
        "config_path": str(path) if path is not None else None,
        "example_path": str(CONFIG_EXAMPLE_FILE),
        "config_exists": report["config_exists"],
        "needs_maintainer": report["needs_maintainer"],
        "effective": report["config"],
    }
    if report["missing_keys"]:
        summary["missing_keys"] = report["missing_keys"]
    if "message" in report:
        summary["message"] = report["message"]
    return summary


def _fence_line_transition(line, active):
    """Return the next triple-backtick fence state and whether this is a fence line."""
    body = line[:-1] if line.endswith("\n") else line
    backtick = chr(96)
    match = re.match(r"^ {0,3}(" + re.escape(backtick) + r"{3,})(.*)$", body)
    if match is None:
        return active, False

    ticks, info = match.groups()
    if active is None:
        if backtick in info:
            return active, False
        opener = line if line.endswith("\n") else line + "\n"
        return {"ticks": len(ticks), "opener": opener}, True
    if len(ticks) >= active["ticks"] and not info.strip():
        return None, True
    return active, False


def _fence_layout(content):
    """Map source offsets to their active fence and protect fence marker lines."""
    states = [None] * (len(content) + 1)
    marker_interiors = [False] * (len(content) + 1)
    active = None
    start = 0
    while start < len(content):
        newline = content.find("\n", start)
        end = len(content) if newline < 0 else newline + 1
        line = content[start:end]
        for offset in range(start, end):
            states[offset] = active
        next_active, is_marker = _fence_line_transition(line, active)
        if is_marker:
            for offset in range(start + 1, end):
                marker_interiors[offset] = True
        active = next_active
        states[end] = active
        start = end
    return states, marker_interiors


def _on_fence_marker(marker_interiors, offset):
    """Return whether a source character belongs to a fence marker line."""
    return marker_interiors[offset] or marker_interiors[offset + 1]


def _markdown_link_spans(content):
    """Find inline Markdown links outside fenced code so a split can keep each intact."""
    fence_states, marker_interiors = _fence_layout(content)

    def in_fence(offset):
        return fence_states[offset] is not None or _on_fence_marker(marker_interiors, offset)

    spans = []
    openers = []
    index = 0
    while index < len(content):
        if in_fence(index):
            # Links cannot start in, or continue across, a fenced block.
            openers.clear()
            index += 1
            continue
        character = content[index]
        if character == "\\":
            index += 2
            continue
        if character == "[":
            openers.append(index)
        elif character == "]" and openers:
            start = openers.pop()
            if index + 1 < len(content) and content[index + 1] == "(":
                link_end = index + 2
                depth = 1
                while link_end < len(content) and not in_fence(link_end):
                    character = content[link_end]
                    if character == "\\":
                        link_end += 2
                        continue
                    if character == "(":
                        depth += 1
                    elif character == ")":
                        depth -= 1
                        if depth == 0:
                            spans.append((start, link_end + 1))
                            index = link_end
                            break
                    link_end += 1
        index += 1
    return spans


def _reply_boundaries(content, link_spans=None):
    """Return preferred cut positions and positions inside indivisible Markdown tokens."""
    priorities = {}

    def add(offset, priority):
        if 0 < offset < len(content):
            priorities[offset] = max(priority, priorities.get(offset, 0))

    for match in re.finditer(r"\n[ \t]*\n+", content):
        add(match.end(), 4)  # paragraph boundary
    for offset, character in enumerate(content):
        if character == "\n":
            add(offset + 1, 3)  # line boundary

    inside_link = [False] * (len(content) + 1)
    if link_spans is None:
        link_spans = _markdown_link_spans(content)
    for start, end in link_spans:
        add(start, 2)
        add(end, 2)
        for offset in range(start + 1, end):
            inside_link[offset] = True

    offset = 0
    while offset < len(content):
        if not content[offset].isspace():
            offset += 1
            continue
        end = offset + 1
        while end < len(content) and content[end].isspace():
            end += 1
        add(end, 1)  # word boundary
        offset = end

    return priorities, inside_link


def split_reply_content(
    content,
    limit=REPLY_PART_LIMIT,
    max_parts=REPLY_MAX_PARTS,
    *,
    first_prefix="",
    last_suffix="",
):
    """Split a reply into bounded Markdown-safe Discord message parts."""
    if not isinstance(content, str):
        raise DiscordError("Reply text must be a string.")
    if not isinstance(first_prefix, str):
        raise DiscordError("Reply prefix must be a string.")
    if not isinstance(last_suffix, str):
        raise DiscordError("Reply footer must be a string.")
    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
        raise DiscordError("The Discord message limit must be a positive integer.")
    if isinstance(max_parts, bool) or not isinstance(max_parts, int) or max_parts < 1:
        raise DiscordError("The maximum reply part count must be a positive integer.")

    first_prefix = _normalize_line_endings(first_prefix)
    body = _normalize_line_endings(content)
    last_suffix = _normalize_line_endings(last_suffix).strip()
    content_body_end = None
    if last_suffix:
        body = body.rstrip()
        if not body:
            raise DiscordError("Provide a non-empty reply.")
        if _utf16_units(last_suffix) >= limit:
            raise DiscordError(
                "The configured reply_footer is too long to fit in a Discord message."
            )
        content_body_end = len(first_prefix) + len(body)
        content = first_prefix + body + "\n\n" + last_suffix
    else:
        content = first_prefix + body
    if not content:
        raise DiscordError("Provide a non-empty reply.")

    fence_states, marker_interiors = _fence_layout(content)
    if content_body_end is not None and fence_states[content_body_end + 1] is not None:
        raise DiscordError(
            "Reply contains an unclosed code fence; close it before the reply footer."
        )

    # The first post must carry answer text, not just a ping or an empty code block.
    first_body_offset = len(first_prefix)
    while first_body_offset < len(content) and (
        content[first_body_offset].isspace()
        or _on_fence_marker(marker_interiors, first_body_offset)
    ):
        first_body_offset += 1
    first_chunk_min_end = (
        first_body_offset + 1 if first_body_offset < len(content) else len(content) + 1
    )

    units = [0]
    for character in content:
        units.append(units[-1] + (2 if ord(character) > 0xFFFF else 1))

    link_spans = _markdown_link_spans(content)
    priorities, inside_link = _reply_boundaries(content, link_spans)
    candidates_by_priority = {}
    for offset, priority in priorities.items():
        candidates_by_priority.setdefault(priority, []).append(offset)

    def prefix_for(state):
        if state is None:
            return ""
        return state["opener"]

    def suffix_for(end, state):
        if state is None:
            return ""
        fence = chr(96) * state["ticks"]
        return fence if content[end - 1] == "\n" else "\n" + fence

    def fits(start, end, prefix_units):
        state = fence_states[end]
        suffix = suffix_for(end, state)
        return prefix_units + units[end] - units[start] + _utf16_units(suffix) <= limit

    def keeps_fences(start, end):
        """Reject mid-line cuts that turn literal backticks into a fence marker."""
        line_start = content.rfind("\n", 0, end) + 1
        if line_start == end:
            return True
        newline = content.find("\n", end)
        line_end = len(content) if newline < 0 else newline + 1
        state = fence_states[end]
        return not any(
            _fence_line_transition(fragment, state)[1]
            for fragment in (content[max(line_start, start):end], content[end:line_end])
        )

    for link_start, link_end in link_spans:
        prefix_units = _utf16_units(prefix_for(fence_states[link_start]))
        suffix_units = _utf16_units(suffix_for(link_end, fence_states[link_end]))
        if units[link_end] - units[link_start] + prefix_units + suffix_units > limit:
            raise DiscordError(
                "A Markdown link is too long to keep intact; shorten the URL or use plain text."
            )

    def allowed_offset(offset, allow_orphan_footer):
        if content_body_end is None:
            return True
        if allow_orphan_footer:
            return offset <= content_body_end + 1
        return offset < content_body_end

    def plan(start, slots, memo, allow_orphan_footer):
        if start >= len(content):
            return ()
        prefix = prefix_for(fence_states[start])
        prefix_units = _utf16_units(prefix)
        if prefix_units >= limit:
            raise DiscordError("A Markdown code-fence opening line is too long to split safely.")

        if fits(start, len(content), prefix_units):
            return (len(content),)
        if slots <= 1:
            return None

        key = (start, slots)
        if key in memo:
            return memo[key]

        remainder_units = units[len(content)] - units[start]
        choices = []
        for priority in sorted(candidates_by_priority, reverse=True):
            for offset in candidates_by_priority[priority]:
                if (
                    start < offset < len(content)
                    and (start != 0 or offset >= first_chunk_min_end)
                    and allowed_offset(offset, allow_orphan_footer)
                    and not marker_interiors[offset]
                    and not inside_link[offset]
                    and remainder_units - (units[offset] - units[start]) <= (slots - 1) * limit
                    and fits(start, offset, prefix_units)
                    and keeps_fences(start, offset)
                ):
                    choices.append((priority, offset))
        choices.sort(key=lambda choice: (choice[0], choice[1]), reverse=True)
        tried = set()
        for _priority, offset in choices:
            tried.add(offset)
            tail = plan(offset, slots - 1, memo, allow_orphan_footer)
            if tail is not None:
                memo[key] = (offset, *tail)
                return memo[key]

        # A preferred boundary can leave a tail that only appears to fit when
        # synthetic fence wrappers are ignored. Try the latest safe hard cuts
        # too, so one part can absorb more text before the continuation is
        # planned with its actual fence prefixes and suffixes.
        max_end = start + 1
        while max_end <= len(content):
            if units[max_end] - units[start] + prefix_units > limit:
                break
            max_end += 1
        for offset in range(max_end - 1, start, -1):
            if (
                offset in tried
                or (start == 0 and offset < first_chunk_min_end)
                or not allowed_offset(offset, allow_orphan_footer)
                or marker_interiors[offset]
                or inside_link[offset]
                or remainder_units - (units[offset] - units[start]) > (slots - 1) * limit
                or not fits(start, offset, prefix_units)
                or not keeps_fences(start, offset)
            ):
                continue
            tail = plan(offset, slots - 1, memo, allow_orphan_footer)
            if tail is not None:
                memo[key] = (offset, *tail)
                return memo[key]

        memo[key] = None
        return None

    ends = plan(0, max_parts, {}, False)
    if ends is None and content_body_end is not None:
        ends = plan(0, max_parts, {}, True)
    if ends is None:
        raise DiscordError(
            f"Reply is too long; it needs more than {max_parts} messages "
            f"({limit} UTF-16 code units each)."
        )

    parts = []
    start = 0
    for end in ends:
        state = fence_states[end]
        suffix = suffix_for(end, state)
        part = prefix_for(fence_states[start]) + content[start:end] + suffix
        if _utf16_units(part) > limit:
            raise DiscordError("Could not split the reply within Discord's 2,000 UTF-16 code-unit limit.")
        parts.append(part)
        start = end

    return parts


def screenshot_attachment_fields(attachment, thread_id):
    """Return safe, thread-bound screenshot metadata, or None when ineligible."""
    if not isinstance(attachment, dict):
        return None
    attachment_id = attachment.get("id")
    if not isinstance(attachment_id, str) or not re.fullmatch(r"[1-9][0-9]{16,19}", attachment_id):
        return None
    content_type = attachment.get("content_type")
    if not isinstance(content_type, str):
        return None
    content_type = content_type.split(";", 1)[0].strip().lower()
    if content_type not in SCREENSHOT_FORMATS:
        return None
    byte_size = attachment.get("size")
    if isinstance(byte_size, bool) or not isinstance(byte_size, int) or not 0 < byte_size <= SCREENSHOT_MAX_BYTES:
        return None

    width = attachment.get("width")
    height = attachment.get("height")
    if (
        isinstance(width, bool) or not isinstance(width, int) or width <= 0
        or isinstance(height, bool) or not isinstance(height, int) or height <= 0
        or width * height > SCREENSHOT_MAX_PIXELS
    ):
        return None
    try:
        url = validate_screenshot_cdn_url(
            attachment.get("url"), thread_id=thread_id, attachment_id=attachment_id
        )
    except DiscordError:
        return None
    return {
        "id": attachment_id,
        "content_type": content_type,
        "url": url,
    }


def validate_screenshot_cdn_url(url, thread_id=None, attachment_id=None):
    """Accept only the direct Discord attachment CDN URL supplied by the API."""
    if not isinstance(url, str):
        raise DiscordError("The selected attachment has no valid Discord CDN URL.")
    try:
        parts = urlsplit(url)
    except ValueError:
        raise DiscordError("The selected attachment has no valid Discord CDN URL.") from None
    path = parts.path.split("/")
    if (
        parts.scheme != "https"
        or parts.netloc != "cdn.discordapp.com"
        or parts.fragment
        or len(path) != 5
        or path[0] != ""
        or path[1] != "attachments"
        or not re.fullmatch(r"[1-9][0-9]{16,19}", path[2])
        or not re.fullmatch(r"[1-9][0-9]{16,19}", path[3])
        or not path[4]
        or path[4] in (".", "..")
        or (thread_id is not None and path[2] != thread_id)
        or (attachment_id is not None and path[3] != attachment_id)
    ):
        raise DiscordError("The selected attachment URL is outside Discord's direct attachment CDN.")
    return url


def normalize_screenshot(data, content_type):
    """Decode one bounded image and encode a metadata-free, resized PNG."""
    if not isinstance(data, bytes) or not data or len(data) > SCREENSHOT_MAX_BYTES:
        raise DiscordError("The selected screenshot is empty or exceeds 5 MiB.")
    expected_format = SCREENSHOT_FORMATS.get(content_type)
    if expected_format is None:
        raise DiscordError("Only PNG, JPEG, and WebP attachments are supported.")

    try:
        from PIL import Image, ImageOps
    except ImportError:
        raise DiscordError("Pillow is required to process screenshots. Install Pillow in this Python environment.") from None

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data), formats=[expected_format]) as image:
                if image.format != expected_format:
                    raise DiscordError("The attachment's image data does not match its Discord content type.")
                if getattr(image, "n_frames", 1) != 1:
                    raise DiscordError("Animated or multi-frame screenshots are not supported.")
                source_width, source_height = image.size
                if (
                    source_width <= 0 or source_height <= 0
                    or source_width * source_height > SCREENSHOT_MAX_PIXELS
                ):
                    raise DiscordError("The screenshot exceeds the 12-million-pixel limit.")
                image.load()
                oriented = ImageOps.exif_transpose(image)
                has_alpha = "A" in oriented.getbands() or "transparency" in oriented.info
                cleaned = oriented.convert("RGBA" if has_alpha else "RGB")
                cleaned.info.clear()
                resampling = getattr(getattr(Image, "Resampling", Image), "LANCZOS")
                if max(cleaned.size) > SCREENSHOT_MAX_EDGE:
                    cleaned.thumbnail((SCREENSHOT_MAX_EDGE, SCREENSHOT_MAX_EDGE), resampling)
                output = io.BytesIO()
                # A fresh converted image carries pixels only, so source EXIF,
                # comments, ICC profiles, filenames, and other metadata are dropped.
                cleaned.save(output, format="PNG")
                return output.getvalue(), cleaned.width, cleaned.height
    except DiscordError:
        raise
    except (
        OSError,
        ValueError,
        SyntaxError,
        OverflowError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ):
        raise DiscordError("The selected attachment is not a valid supported single-frame image.") from None


def write_screenshot_temp(data, width, height):
    """Write a normalized PNG to a random, workspace-readable temporary filename."""
    path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            dir=REPO_ROOT,
            prefix=".ankimon-discord-screenshot-",
            suffix=".png",
            delete=False,
        ) as stream:
            path = Path(stream.name)
            stream.write(data)
    except OSError:
        if path is not None:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass
        raise DiscordError("Could not create the temporary screenshot PNG.") from None
    return {"path": str(path), "width": width, "height": height}


def load_token():
    token = os.environ.get("ANKIMON_DISCORD_BOT_TOKEN", "").strip()
    if not token:
        try:
            token = TOKEN_FILE.read_text(encoding="utf-8-sig").strip()
        except OSError:
            pass
    if not token or any(character.isspace() for character in token):
        raise DiscordError(
            "Set ANKIMON_DISCORD_BOT_TOKEN or save the token to .config/discord-bot-token "
            "in the repository root. See the setup guide."
        )
    return token


class Discord:
    def __init__(self, token):
        self.token = token
        self.opener = build_opener(NoRedirect())

    def request(self, path, *, query=None, body=None, method=None):
        url = API + path
        if query:
            url += "?" + urlencode(query)
        request = Request(
            url,
            data=encode(body).encode("utf-8") if body is not None else None,
            method=method,
            headers={
                "Authorization": f"Bot {self.token}",
                "Content-Type": "application/json",
                "User-Agent": "DiscordBot (https://github.com/h0tp-ftw/ankimon, 1.0)",
            },
        )
        for attempt in range(3):
            try:
                with self.opener.open(request, timeout=20) as response:
                    return json.load(response)
            except HTTPError as exc:
                try:
                    error = json.load(exc)
                except (IncompleteRead, ValueError, OSError):
                    error = {}
                finally:
                    exc.close()
                if not isinstance(error, dict):
                    error = {}
                retry_after = error.get("retry_after")
                if (
                    exc.code == 429
                    and attempt < 2
                    and isinstance(retry_after, (int, float))
                    and 0 < retry_after <= 30
                ):
                    time.sleep(retry_after)
                    continue
                raise DiscordError(f"Discord HTTP {exc.code} (API code {error.get('code', 'unknown')}).", exc.code) from None
            except (IncompleteRead, json.JSONDecodeError, UnicodeError):
                raise DiscordError("Discord returned an unreadable response. Rescan before retrying a reply.") from None
            except (URLError, TimeoutError, OSError):
                # The POST might have succeeded. A fresh scan will reveal its reply.
                raise DiscordError("Could not reach Discord. Rescan before retrying a reply.") from None

    def download_screenshot(self, url):
        """Fetch a direct Discord attachment without credentials or redirects."""
        url = validate_screenshot_cdn_url(url)
        request = Request(
            url,
            headers={
                "Accept": "image/png,image/jpeg,image/webp",
                "User-Agent": "Ankimon Discord help screenshot reader",
            },
        )
        try:
            with self.opener.open(request, timeout=15) as response:
                content_length = response.headers.get("Content-Length")
                if content_length is not None:
                    try:
                        if int(content_length) > SCREENSHOT_MAX_BYTES:
                            raise DiscordError("The selected screenshot exceeds 5 MiB.")
                    except ValueError:
                        pass
                data = bytearray()
                limit = SCREENSHOT_MAX_BYTES + 1
                while len(data) < limit:
                    chunk = response.read(min(64 * 1024, limit - len(data)))
                    if not chunk:
                        break
                    data.extend(chunk[:limit - len(data)])
                if len(data) > SCREENSHOT_MAX_BYTES:
                    raise DiscordError("The selected screenshot exceeds 5 MiB.")
                return bytes(data)
        except DiscordError:
            raise
        except HTTPError as exc:
            status = exc.code
            exc.close()
            raise DiscordError(f"Discord's image CDN returned HTTP {status}.", status) from None
        except (IncompleteRead, URLError, TimeoutError, OSError):
            raise DiscordError("Could not fetch the selected screenshot from Discord's image CDN.") from None


class Forum:
    def __init__(self, discord, forum_id, *, reply_footer=""):
        self.discord = discord
        self.id = forum_id
        self.reply_footer = format_reply_footer(reply_footer)
        bot = discord.request("/users/@me")
        if not bot.get("bot"):
            raise DiscordError("A Discord bot account is required.")
        self.bot_id = bot["id"]
        channel = discord.request(f"/channels/{forum_id}")
        if channel.get("type") != 15 or not channel.get("guild_id"):
            raise DiscordError("The configured channel is not a Discord forum.")
        self.guild_id = channel["guild_id"]
        self.author_role_cache = {}
        available_tags = channel.get("available_tags", [])
        if not isinstance(available_tags, list):
            available_tags = []
        self.available_tags = [
            tag for tag in available_tags
            if isinstance(tag, dict)
            and isinstance(tag.get("id"), str)
            and isinstance(tag.get("name"), str)
        ]
        self.tags_by_id = {tag["id"]: tag["name"] for tag in self.available_tags}
        self.tags_by_name = {tag["name"]: tag["id"] for tag in self.available_tags}
        resolved = next(
            (tag for tag in self.available_tags if tag["name"].strip().casefold() == RESOLVED_TAG_NAME),
            None,
        )
        self.resolved_tag_id = resolved["id"] if resolved else None

    def is_scoped(self, thread):
        if not isinstance(thread, dict):
            return False
        metadata = thread.get("thread_metadata", {})
        return (
            thread.get("type") == 11
            and thread.get("parent_id") == self.id
            and thread.get("guild_id") == self.guild_id
            and isinstance(metadata, dict)
        )

    def is_archived(self, thread):
        metadata = thread.get("thread_metadata", {})
        return isinstance(metadata, dict) and metadata.get("archived") is True

    def is_locked(self, thread):
        metadata = thread.get("thread_metadata", {})
        return isinstance(metadata, dict) and metadata.get("locked") is True

    def has_resolved_tag(self, thread):
        return (
            self.resolved_tag_id is not None
            and self.resolved_tag_id in thread.get("applied_tags", [])
        )

    def is_completed(self, thread):
        return self.is_archived(thread) and self.has_resolved_tag(thread)

    def is_replyable(self, thread):
        return self.is_scoped(thread) and not self.is_locked(thread)

    def tag_id(self, tag_name):
        if not isinstance(tag_name, str) or tag_name not in self.tags_by_name:
            raise DiscordError("Choose a tag name from this forum's available tags.")
        return self.tags_by_name[tag_name]

    def active(self):
        result = self.discord.request(f"/guilds/{self.guild_id}/threads/active")
        threads = result.get("threads") if isinstance(result, dict) else None
        if not isinstance(threads, list):
            raise DiscordError("Discord returned an invalid active-thread list.")
        return sorted(
            (thread for thread in threads if self.is_scoped(thread)),
            key=lambda thread: int(thread.get("last_message_id") or thread["id"]),
            reverse=True,
        )

    def queue(self, tag=None):
        """Return the scoped, incomplete support queue with active and archived posts."""
        wanted_tag_id = self.tag_id(tag) if tag is not None else None
        by_id = {}
        active_threads = self.active()
        active_by_id = {thread["id"]: thread for thread in active_threads}
        for thread in active_threads:
            applied_tags = thread.get("applied_tags", [])
            if not isinstance(applied_tags, list) or any(not isinstance(tag_id, str) for tag_id in applied_tags):
                raise DiscordError("Discord returned invalid forum tag metadata.")
            if wanted_tag_id is not None and wanted_tag_id not in applied_tags:
                continue
            by_id[thread["id"]] = thread

        before = None
        seen_ids = set(active_by_id)
        seen_cursors = set()
        while True:
            query = {"limit": 100}
            if before is not None:
                query["before"] = before
            page = self.discord.request(
                f"/channels/{self.id}/threads/archived/public", query=query
            )
            page_threads = page.get("threads") if isinstance(page, dict) else None
            if not isinstance(page_threads, list):
                raise DiscordError("Discord returned an invalid archived-thread page.")

            new_ids = set()
            timestamps = []
            for thread in page_threads:
                if not isinstance(thread, dict):
                    continue
                thread_id = thread.get("id")
                if not isinstance(thread_id, str):
                    continue
                applied_tags = thread.get("applied_tags", [])
                if not isinstance(applied_tags, list) or any(not isinstance(tag_id, str) for tag_id in applied_tags):
                    raise DiscordError("Discord returned invalid forum tag metadata.")
                if isinstance(thread_id, str) and thread_id not in seen_ids:
                    new_ids.add(thread_id)
                    seen_ids.add(thread_id)
                timestamp = self._thread_archive_timestamp(thread)
                parsed = self._archive_timestamp(timestamp)
                if parsed is not None:
                    timestamps.append((parsed, timestamp))
                if not self.is_scoped(thread):
                    continue
                active_thread = active_by_id.get(thread_id)
                if active_thread is not None:
                    # A post can be archived between the two requests. Discord moves
                    # archive_timestamp on each archive change, so use a newer archive record.
                    active_parsed = self._archive_timestamp(
                        self._thread_archive_timestamp(active_thread)
                    )
                    if parsed is None or active_parsed is None or parsed <= active_parsed:
                        continue
                    by_id.pop(thread_id, None)
                if wanted_tag_id is not None:
                    if wanted_tag_id not in applied_tags:
                        continue
                elif self.is_completed(thread):
                    continue
                by_id.setdefault(thread_id, thread)

            if not page.get("has_more"):
                break
            if not new_ids:
                raise DiscordError("Discord archive pagination made no progress; retry the scan.")
            if not timestamps:
                raise DiscordError("Discord archive page lacked an archive timestamp; retry the scan.")
            next_before = min(timestamps, key=lambda item: item[0])[1]
            if next_before == before or next_before in seen_cursors:
                raise DiscordError("Discord archive pagination repeated its cursor; retry the scan.")
            seen_cursors.add(next_before)
            before = next_before

        if wanted_tag_id is None:
            by_id = {thread_id: thread for thread_id, thread in by_id.items() if not self.is_completed(thread)}
        return sorted(
            by_id.values(),
            key=lambda thread: int(thread.get("last_message_id") or thread["id"]),
            reverse=True,
        )

    @staticmethod
    def _thread_archive_timestamp(thread):
        metadata = thread.get("thread_metadata", {})
        return metadata.get("archive_timestamp") if isinstance(metadata, dict) else None

    @staticmethod
    def _archive_timestamp(value):
        if not isinstance(value, str) or not value:
            return None
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            return parsed.timestamp()
        except (ValueError, OverflowError, OSError):
            return None

    def read(self, thread):
        thread_id = thread["id"]
        path = f"/channels/{thread_id}/messages"
        recent = self.discord.request(path, query={"limit": MESSAGE_LIMIT})
        if not recent:
            raise DiscordError("Forum history was empty. Check the bot's Read Message History permission.")
        recent.sort(key=lambda message: int(message["id"]))
        history_incomplete = len(recent) == MESSAGE_LIMIT and recent[0]["id"] != thread_id
        starter = next((message for message in recent if message["id"] == thread_id), None)
        if starter is None:
            try:
                starter = self.discord.request(f"{path}/{thread_id}")
            except DiscordError as exc:
                if exc.status != 404:
                    raise
        messages = [starter, *recent] if starter is not None and starter["id"] != recent[0]["id"] else recent
        # Keep our own replies and other non-webhook bot replies for context,
        # while excluding webhook posts from every downstream decision and snapshot.
        messages = [message for message in messages if self._keep_message(message)]
        return messages, history_incomplete

    def _keep_message(self, message):
        return not message.get("webhook_id")

    def author_role(self, message):
        """Return a role label from authenticated Discord author/member metadata."""
        if message.get("webhook_id"):
            return None
        author = message.get("author")
        if not isinstance(author, dict):
            return None
        author_id = author.get("id")
        if (
            not isinstance(author_id, str)
            or not author_id
            or author_id == self.bot_id
            or author.get("bot")
        ):
            return None
        if author_id == ADMIN_USER_ID:
            return "admin"
        if author_id in self.author_role_cache:
            return self.author_role_cache[author_id]

        role = None
        try:
            member = self.discord.request(f"/guilds/{self.guild_id}/members/{author_id}")
            # Only the member endpoint's roles list is authoritative. Ignore
            # malformed responses and any role-like fields on the message author.
            roles = member.get("roles") if isinstance(member, dict) else None
            if isinstance(roles, list):
                if MAINTAINER_ROLE_ID in roles:
                    role = "maintainer"
                elif MODERATOR_ROLE_ID in roles:
                    role = "moderator"
        except DiscordError as exc:
            if exc.status == 401:
                raise
            # A transient member lookup must not prevent the rest of the scan.
            role = None
        except ValueError:
            # A transient member lookup must not prevent the rest of the scan.
            role = None
        self.author_role_cache[author_id] = role
        return role

    def snapshot(self, thread, messages):
        # Webhooks and other bots advance last_message_id too. Their posts are left
        # out of the digest, so their arrival must not make a scan stale.
        return self._snapshot_digest(thread, messages, ignore_last_message=True)

    def _snapshot_digest(
        self, thread, messages, *,
        ignore_archive_transition=False, ignore_tags=False, ignore_last_message=False,
    ):
        metadata = thread.get("thread_metadata", {})
        metadata = dict(metadata) if isinstance(metadata, dict) else {}
        if ignore_archive_transition:
            metadata.pop("archived", None)
            metadata.pop("archive_timestamp", None)
        metadata = {key: metadata[key] for key in sorted(metadata)}
        state = {
            "id": thread.get("id"),
            "name": thread.get("name"),
            "parent_id": thread.get("parent_id"),
            "guild_id": thread.get("guild_id"),
            "type": thread.get("type"),
            "owner_id": thread.get("owner_id"),
            "last_message_id": None if ignore_last_message else thread.get("last_message_id"),
            "thread_metadata": metadata,
            "applied_tags": None if ignore_tags else sorted(thread.get("applied_tags", [])),
            "messages": [],
        }
        for message in messages:
            author = message.get("author", {})
            if author.get("bot") and author.get("id") != self.bot_id:
                continue
            state["messages"].append([
                message["id"], message.get("content", ""), message.get("edited_timestamp"),
                [attachment["id"] for attachment in message.get("attachments", [])],
            ])
        return hashlib.sha256(encode(state).encode("utf-8")).hexdigest()

    def _stable_thread_state(self, thread):
        metadata = thread.get("thread_metadata", {})
        if not isinstance(metadata, dict):
            return None
        metadata = dict(metadata)
        metadata.pop("archived", None)
        metadata.pop("archive_timestamp", None)
        return (
            thread.get("id"),
            thread.get("name"),
            thread.get("parent_id"),
            thread.get("guild_id"),
            thread.get("type"),
            thread.get("owner_id"),
            thread.get("last_message_id"),
            {key: metadata[key] for key in sorted(metadata)},
        )

    def candidate(self, messages, *, thread_id, history_incomplete, allow_bot_head=False):
        for message in reversed(messages):
            if history_incomplete and message["id"] == thread_id:
                continue
            author = message.get("author", {})
            if author.get("id") == self.bot_id:
                if allow_bot_head:
                    continue
                return None
            if author.get("id") and not author.get("bot") and not message.get("webhook_id"):
                if message.get("type") in (0, 19, 20):
                    content = message.get("content", "")
                    has_text = isinstance(content, str) and bool(content.strip())
                    attachments = message.get("attachments", [])
                    has_screenshot = isinstance(attachments, list) and any(
                        screenshot_attachment_fields(attachment, thread_id)
                        for attachment in attachments
                    )
                    if has_text or has_screenshot:
                        return message
        return None

    def _ping_user_id(self, messages, thread_id, message_id):
        if not isinstance(message_id, str) or re.fullmatch(r"[1-9][0-9]{16,19}", message_id) is None:
            raise DiscordError("The ping target must be a message ID from this thread's fresh history.")

        selected = next(
            (message for message in messages
             if isinstance(message, dict) and message.get("id") == message_id),
            None,
        )
        author = selected.get("author") if isinstance(selected, dict) else None
        author_id = author.get("id") if isinstance(author, dict) else None
        message_type = selected.get("type") if isinstance(selected, dict) else None
        if (
            not isinstance(selected, dict)
            or not isinstance(selected.get("id"), str)
            or re.fullmatch(r"[1-9][0-9]{16,19}", selected["id"]) is None
            or selected.get("channel_id") != thread_id
            or isinstance(message_type, bool)
            or not isinstance(message_type, int)
            or message_type not in (0, 19, 20)
            or selected.get("webhook_id")
            or not isinstance(author, dict)
            or not isinstance(author_id, str)
            or re.fullmatch(r"[1-9][0-9]{16,19}", author_id) is None
            or author.get("bot")
            or author_id == self.bot_id
        ):
            raise DiscordError(
                "The ping target must be a recent human message (type 0, 19, or 20) "
                "from this thread. Choose its message ID from a fresh scan."
            )
        return author_id

    def view(self, thread, budget):
        messages, history_incomplete = self.read(thread)
        candidate = self.candidate(
            messages, thread_id=thread["id"], history_incomplete=history_incomplete
        )
        target = candidate if self.is_replyable(thread) else None
        starter = messages[0] if messages and messages[0]["id"] == thread["id"] else None
        incomplete_reasons = set()
        if history_incomplete:
            incomplete_reasons.add("message_limit")
        if starter is None:
            incomplete_reasons.add("missing_starter")
        result = {
            "thread_id": thread["id"],
            "title": thread["name"],
            "link": f"https://discord.com/channels/{self.guild_id}/{thread['id']}",
            "reply_to": target["id"] if target is not None else None,
            "archived": self.is_archived(thread),
            "locked": self.is_locked(thread),
            "resolved": self.has_resolved_tag(thread),
            "tags": [
                self.tags_by_id[tag_id]
                for tag_id in thread.get("applied_tags", [])
                if tag_id in self.tags_by_id
            ],
            "snapshot": self.snapshot(thread, messages),
            "history_incomplete": history_incomplete or starter is None,
            "messages": [],
        }
        if incomplete_reasons:
            result["history_incomplete_reasons"] = sorted(incomplete_reasons)
            if size(result) + 1 > budget:
                result.pop("history_incomplete_reasons")
        members = {}
        ordered = [target] if target is not None else []
        if starter is not None and starter is not target:
            ordered.append(starter)
        ordered.extend(message for message in reversed(messages) if message is not target and message is not starter)
        for message in ordered:
            author = message.get("author", {})
            author_id = author.get("id")
            if author_id == self.bot_id:
                speaker = "help bot"
            elif author.get("bot"):
                speaker = "other bot"
            elif author_id == thread.get("owner_id"):
                speaker = "original poster"
            else:
                speaker = members.setdefault(author_id, f"member {len(members) + 1}")
            row = {
                "id": message["id"],
                "speaker": speaker,
                "text": message.get("content", ""),
            }
            reference = message.get("message_reference") or {}
            if reference.get("message_id") and reference.get("channel_id", thread["id"]) == thread["id"]:
                row["in_reply_to"] = reference["message_id"]
            attachments = message.get("attachments", [])
            if attachments or message.get("embeds"):
                row["has_attachment_or_embed"] = True
            if isinstance(attachments, list):
                owner = message.get("author", {})
                screenshot_ids = []
                if (
                    owner.get("id") != self.bot_id
                    and not owner.get("bot")
                    and not message.get("webhook_id")
                ):
                    screenshot_ids = [
                        fields["id"]
                        for attachment in attachments
                        if (fields := screenshot_attachment_fields(attachment, thread["id"]))
                    ]
                if screenshot_ids:
                    row["screenshot_ids"] = screenshot_ids
            result["messages"].append(row)
            if size(result) + 1 <= budget:
                role = self.author_role(message)
                if role:
                    row["author_role"] = role
                    if size(result) + 1 > budget:
                        row.pop("author_role")
                        result["history_incomplete"] = True
                        incomplete_reasons.add("role_budget")
                continue
            result["messages"].pop()
            result["history_incomplete"] = True
            incomplete_reasons.add("message_budget")
            if target is not None and message is target:
                result["reply_to"] = None
                break
        if incomplete_reasons:
            previous_reasons = result.get("history_incomplete_reasons")
            result["history_incomplete_reasons"] = sorted(incomplete_reasons)
            if size(result) + 1 > budget:
                if previous_reasons is not None:
                    result["history_incomplete_reasons"] = previous_reasons
                else:
                    result.pop("history_incomplete_reasons")
        result["messages"].sort(key=lambda message: int(message["id"]))
        return result if size(result) + 1 <= budget else None

    def reply(self, thread_id, message_id, snapshot, content, *, ping_message_id=None, allow_followup=False):
        # Keep the default path's full preflight before any network activity. A ping
        # needs fresh history to resolve its recipient, so split that variant after
        # the stale-snapshot check but still before the first Discord write.
        parts = (
            split_reply_content(content, last_suffix=self.reply_footer)
            if ping_message_id is None
            else None
        )
        thread = self.discord.request(f"/channels/{thread_id}")
        if not self.is_replyable(thread):
            raise DiscordError("This thread is outside the configured forum or locked.")
        messages, history_incomplete = self.read(thread)
        target = self.candidate(
            messages, thread_id=thread_id, history_incomplete=history_incomplete,
            allow_bot_head=allow_followup,
        )
        if target is None or target["id"] != message_id or self.snapshot(thread, messages) != snapshot:
            raise DiscordError("The thread changed or already has a bot reply. Rescan before posting.")

        ping_user_id = None
        if ping_message_id is not None:
            ping_user_id = self._ping_user_id(messages, thread_id, ping_message_id)
            mention = f"<@{ping_user_id}>"
            parts = split_reply_content(
                content,
                first_prefix=f"{mention}\n",
                last_suffix=self.reply_footer,
            )
            if parts[0].strip() == mention:
                raise DiscordError(
                    "The ping would be sent alone; shorten the opening of your reply so some text fits with the mention."
                )

        posted_parts = []
        delivery_error = None
        for part_index, part in enumerate(parts):
            if allow_followup:
                nonce = f"{message_id}-{snapshot[:3]}{part_index}"
            else:
                nonce = message_id if part_index == 0 else f"{message_id}-{part_index}"
            allowed_mentions = (
                {"users": [ping_user_id], "replied_user": False}
                if ping_user_id is not None and part_index == 0
                else {"parse": [], "replied_user": False}
            )
            try:
                result = self.discord.request(f"/channels/{thread_id}/messages", body={
                    "content": part,
                    "allowed_mentions": allowed_mentions,
                    "flags": 4,  # SUPPRESS_EMBEDS
                    "nonce": nonce,
                    "enforce_nonce": True,
                })
                if not isinstance(result, dict) or not isinstance(result.get("id"), str):
                    raise DiscordError("Discord did not return a message ID for this reply part.")
                returned_content = result.get("content")
                if (
                    not isinstance(returned_content, str)
                    or _normalize_line_endings(returned_content).strip()
                    != _normalize_line_endings(part).strip()
                ):
                    raise DiscordError(
                        "Discord returned a reply with a reused nonce and different content; rescan before retrying."
                    )
            except DiscordError as exc:
                if not posted_parts:
                    raise
                delivery_error = str(exc)
                break

            posted_parts.append(
                f"https://discord.com/channels/{self.guild_id}/{thread_id}/{result['id']}"
            )

        response = {"posted": posted_parts[0]}
        if len(parts) > 1:
            response["posted_parts"] = posted_parts
        if delivery_error:
            response["delivery_error"] = delivery_error
        return response

    def _read_scoped_thread(self, thread_id):
        thread = self.discord.request(f"/channels/{thread_id}")
        if not self.is_scoped(thread):
            raise DiscordError("This thread is outside the configured forum.")
        messages, _history_incomplete = self.read(thread)
        return thread, messages

    def _fresh_snapshot_thread(self, thread_id, snapshot):
        if not isinstance(snapshot, str) or re.fullmatch(r"[0-9a-f]{64}", snapshot) is None:
            raise DiscordError("Use a snapshot returned by scan.")
        thread, messages = self._read_scoped_thread(thread_id)
        if self.snapshot(thread, messages) != snapshot:
            raise DiscordError("The thread changed. Rescan before updating its tags or status.")
        return thread, messages

    def _applied_tags(self, thread):
        applied = thread.get("applied_tags", [])
        if not isinstance(applied, list) or any(not isinstance(tag_id, str) for tag_id in applied):
            raise DiscordError("Discord returned invalid forum tag metadata.")
        return list(applied)

    def _has_tags(self, thread, expected_tags):
        """Compare tags by membership because Discord may return them in another order."""
        return sorted(self._applied_tags(thread)) == sorted(expected_tags)

    def _confirm_thread_update(
        self, updated, *, expected_tags, archived, locked, action, reference_thread=None
    ):
        actual_tags = updated.get("applied_tags", []) if isinstance(updated, dict) else None
        if (
            not self.is_scoped(updated)
            or not isinstance(actual_tags, list)
            or any(not isinstance(tag_id, str) for tag_id in actual_tags)
            or set(actual_tags) != set(expected_tags)
            or self.is_archived(updated) is not archived
            or self.is_locked(updated) is not locked
            or (
                reference_thread is not None
                and self._stable_thread_state(updated) != self._stable_thread_state(reference_thread)
            )
        ):
            raise DiscordError(f"Discord did not confirm the {action} update in returned channel metadata.")

    def _activity_fingerprint(self, thread, messages):
        return self._snapshot_digest(
            thread,
            messages,
            ignore_archive_transition=True,
            ignore_tags=True,
        )

    def _reopen_archived_for_update(self, thread, messages, *, action):
        original_tags = self._applied_tags(thread)
        locked = self.is_locked(thread)
        original_activity = self._activity_fingerprint(thread, messages)
        reopened_state = None
        try:
            updated = self.discord.request(
                f"/channels/{thread['id']}",
                method="PATCH",
                body={"archived": False},
            )
            self._confirm_thread_update(
                updated,
                expected_tags=original_tags,
                archived=False,
                locked=locked,
                action=f"temporary reopen for {action}",
                reference_thread=thread,
            )
        except DiscordError as reopen_error:
            # A network error can arrive after Discord applied the PATCH. Inspect
            # the post before deciding whether it is safe to continue.
            try:
                reopened_state = self._read_scoped_thread(thread["id"])
            except DiscordError:
                raise DiscordError(
                    f"Could not verify the temporary reopen for {action}; the post may remain open and no tag/status update was attempted."
                ) from reopen_error
            current, current_messages = reopened_state
            unchanged = (
                self._stable_thread_state(current) == self._stable_thread_state(thread)
                and self._has_tags(current, original_tags)
                and self.is_locked(current) is locked
                and self._activity_fingerprint(current, current_messages) == original_activity
            )
            if not unchanged or self.is_archived(current):
                raise DiscordError(
                    f"Discord did not confirm the temporary reopen for {action}; the post was left in its current state for review."
                ) from reopen_error

        if reopened_state is None:
            try:
                reopened_state = self._read_scoped_thread(thread["id"])
            except DiscordError as exc:
                raise DiscordError(
                    f"Could not recheck the reopened post before {action}; it may remain open and no tag/status update was attempted."
                ) from exc
        reopened, reopened_messages = reopened_state
        unchanged = (
            not self.is_archived(reopened)
            and self._stable_thread_state(reopened) == self._stable_thread_state(thread)
            and self._has_tags(reopened, original_tags)
            and self.is_locked(reopened) is locked
            and self._snapshot_digest(
                reopened,
                reopened_messages,
                ignore_archive_transition=True,
            ) == self._snapshot_digest(
                thread,
                messages,
                ignore_archive_transition=True,
            )
        )
        if not unchanged:
            raise DiscordError(
                f"The post changed while temporarily reopened for {action}; it was left open for review."
            )
        return reopened

    def _recover_failed_archived_update(
        self, thread, original_messages, desired_tags, locked, original_tags
    ):
        try:
            current, current_messages = self._read_scoped_thread(thread["id"])
        except DiscordError:
            return "the post could not be verified after the failed update and may remain open"
        same_activity = (
            self.is_locked(current) is locked
            and self._activity_fingerprint(current, current_messages)
            == self._activity_fingerprint(thread, original_messages)
        )
        if (
            same_activity
            and self.is_archived(current)
            and self._has_tags(current, desired_tags)
        ):
            return "confirmed"
        if (
            same_activity
            and not self.is_archived(current)
            and self._has_tags(current, original_tags)
        ):
            try:
                restored = self.discord.request(
                    f"/channels/{thread['id']}",
                    method="PATCH",
                    body={"archived": True},
                )
                self._confirm_thread_update(
                    restored,
                    expected_tags=original_tags,
                    archived=True,
                    locked=locked,
                    action="archive restoration after failed update",
                    reference_thread=current,
                )
                return "the post was re-archived without changing its tags"
            except DiscordError:
                try:
                    after_restore, after_messages = self._read_scoped_thread(thread["id"])
                except DiscordError:
                    return "archive restoration could not be verified; the post may remain open"
                if (
                    self.is_archived(after_restore)
                    and self.is_locked(after_restore) is locked
                    and self._has_tags(after_restore, original_tags)
                    and self._activity_fingerprint(after_restore, after_messages)
                    == self._activity_fingerprint(thread, original_messages)
                ):
                    return "the post was re-archived without changing its tags"
                return "archive restoration failed; the post was left in its current state for review"
        if not same_activity:
            return "activity or thread state changed; the post was left in its current state for review"
        return "Discord left the post in an unexpected state; it was left for review"

    def _apply_tags(self, thread, messages, expected_tags, *, archive_after, action):
        original_tags = self._applied_tags(thread)
        locked = self.is_locked(thread)
        archived = self.is_archived(thread)
        reference = (
            self._reopen_archived_for_update(thread, messages, action=action)
            if archived
            else thread
        )
        body = {"applied_tags": expected_tags}
        if archived or archive_after:
            body["archived"] = True
        expected_archived = archived or archive_after
        try:
            updated = self.discord.request(
                f"/channels/{thread['id']}", method="PATCH", body=body
            )
            self._confirm_thread_update(
                updated,
                expected_tags=expected_tags,
                archived=expected_archived,
                locked=locked,
                action=action,
                reference_thread=reference,
            )
        except DiscordError as exc:
            if not archived:
                raise
            recovery = self._recover_failed_archived_update(
                thread, messages, expected_tags, locked, original_tags
            )
            if recovery == "confirmed":
                return True
            raise DiscordError(
                f"Discord could not confirm the {action} update ({exc}); {recovery}."
            ) from exc
        return False

    def tag(self, thread_id, snapshot, tag_name=None, *, add=(), remove=()):
        legacy_single = tag_name is not None and not add and not remove
        add_names = ([] if tag_name is None else [tag_name]) + list(add)
        remove_names = list(remove)
        if not add_names and not remove_names:
            raise DiscordError("Provide at least one forum tag to add or remove.")

        add_ids = list(dict.fromkeys(self.tag_id(name) for name in add_names))
        remove_ids = list(dict.fromkeys(self.tag_id(name) for name in remove_names))
        if set(add_ids) & set(remove_ids):
            raise DiscordError("The same forum tag cannot be added and removed in one operation.")

        thread, messages = self._fresh_snapshot_thread(thread_id, snapshot)
        applied = self._applied_tags(thread)
        removed_ids = [tag_id for tag_id in remove_ids if tag_id in applied]
        added_ids = [tag_id for tag_id in add_ids if tag_id not in applied]
        final_tags = [tag_id for tag_id in applied if tag_id not in remove_ids] + added_ids

        if legacy_single and not added_ids and not removed_ids:
            return {"thread_id": thread_id, "tagged": tag_name, "already_present": True}
        if len(final_tags) > 5:
            raise DiscordError("Discord forum posts can have at most five tags; remove one before adding another.")

        final_names = [self.tags_by_id.get(tag_id, tag_id) for tag_id in final_tags]
        if not legacy_single and not added_ids and not removed_ids:
            return {
                "thread_id": thread_id,
                "added": [],
                "removed": [],
                "tags": final_names,
            }

        recovered = False
        if added_ids or removed_ids:
            recovered = self._apply_tags(
                thread,
                messages,
                final_tags,
                archive_after=False,
                action="tag",
            )

        if legacy_single:
            result = {"thread_id": thread_id, "tagged": tag_name, "already_present": False}
        else:
            result = {
                "thread_id": thread_id,
                "added": [self.tags_by_id[tag_id] for tag_id in added_ids],
                "removed": [self.tags_by_id[tag_id] for tag_id in removed_ids],
                "tags": final_names,
            }
        if recovered:
            result["recovered"] = True
        return result

    def close(self, thread_id, snapshot):
        if self.resolved_tag_id is None:
            raise DiscordError("The configured forum has no available tag named 'resolved'.")
        thread, messages = self._fresh_snapshot_thread(thread_id, snapshot)
        applied = self._applied_tags(thread)
        if self.is_completed(thread):
            return {"thread_id": thread_id, "closed": True, "already_closed": True}
        if self.resolved_tag_id not in applied and len(applied) >= 5:
            raise DiscordError("Discord forum posts can have at most five tags; remove one before closing this post.")
        expected_tags = list(applied)
        if self.resolved_tag_id not in expected_tags:
            expected_tags.append(self.resolved_tag_id)
        recovered = self._apply_tags(
            thread,
            messages,
            expected_tags,
            archive_after=True,
            action="close",
        )
        result = {"thread_id": thread_id, "closed": True, "already_closed": False}
        if recovered:
            result["recovered"] = True
        return result

    def screenshot(self, thread_id, message_id, attachment_id):
        thread = self.discord.request(f"/channels/{thread_id}")
        if not self.is_scoped(thread):
            raise DiscordError("This thread is outside the configured forum.")
        message = self.discord.request(f"/channels/{thread_id}/messages/{message_id}")
        author = message.get("author") if isinstance(message, dict) else None
        if (
            not isinstance(message, dict)
            or message.get("id") != message_id
            or message.get("channel_id") != thread_id
            or message.get("type") not in (0, 19, 20)
            or message.get("webhook_id")
            or not isinstance(author, dict)
            or not isinstance(author.get("id"), str)
            or not author.get("id")
            or author.get("id") == self.bot_id
            or author.get("bot")
        ):
            raise DiscordError("The selected message is not a human message in this open forum thread.")

        attachments = message.get("attachments", [])
        if not isinstance(attachments, list):
            raise DiscordError("The selected message has no supported screenshot attachment.")
        selected = next(
            (attachment for attachment in attachments
             if isinstance(attachment, dict) and attachment.get("id") == attachment_id),
            None,
        )
        fields = screenshot_attachment_fields(selected, thread_id)
        if fields is None:
            raise DiscordError("The selected attachment is not an eligible PNG, JPEG, or WebP screenshot.")
        data = self.discord.download_screenshot(fields["url"])
        png, width, height = normalize_screenshot(data, fields["content_type"])
        return write_screenshot_temp(png, width, height)


def _thread_order_token(threads):
    ordered_ids = [thread["id"] for thread in threads]
    return hashlib.sha256(encode(ordered_ids).encode("utf-8")).hexdigest()


def _scan_error_text(exc):
    text = "".join(character if character.isprintable() else " " for character in str(exc))
    raw = text.encode("utf-8", "replace")[:128]
    return raw.decode("utf-8", "ignore") or "Thread could not be read."


def _build_scan_config_header(config_report, args, overrides=()):
    if config_report is None:
        status = "default"
        source = "default"
        missing_keys = []
        base_config = _default_config_copy()
    else:
        status = config_report["status"]
        source = config_report.get("source", "default")
        missing_keys = list(config_report.get("missing_keys", []))
        base_config = {
            "mode": config_report["config"]["mode"],
            "github": dict(config_report["config"]["github"]),
            "scan": dict(config_report["config"]["scan"]),
            "reply_footer": config_report["config"]["reply_footer"],
        }
    override_list = list(overrides)
    if getattr(args, "mode", None) is not None:
        base_config["mode"] = args.mode
        if "mode" not in override_list:
            override_list.append("mode")
    if getattr(args, "github_issues", None) is not None:
        base_config["github"]["issues"] = args.github_issues
        if "github.issues" not in override_list:
            override_list.append("github.issues")
    if getattr(args, "github_draft_prs", None) is not None:
        base_config["github"]["draft_prs"] = args.github_draft_prs
        if "github.draft_prs" not in override_list:
            override_list.append("github.draft_prs")
    header = {
        "status": status,
        "source": source,
        "mode": base_config["mode"],
        "github": base_config["github"],
        "scan": {
            "limit": args.limit,
            "history_tokens": args.history_tokens,
            "thread_tokens": args.thread_tokens,
        },
        "reply_footer": base_config["reply_footer"],
    }
    if missing_keys:
        header["missing_keys"] = missing_keys
    if override_list:
        header["overrides"] = override_list
    return header


def scan(forum, args, *, config_report=None, overrides=()):
    if args.thread:
        thread = forum.discord.request(f"/channels/{args.thread}")
        if not forum.is_scoped(thread):
            raise DiscordError("This thread is outside the configured forum.")
        selected_tag = getattr(args, "tag", None)
        if selected_tag is not None and forum.tag_id(selected_tag) not in forum._applied_tags(thread):
            threads = []
        else:
            threads = [thread]
    else:
        threads = forum.queue(tag=getattr(args, "tag", None))
    start = args.offset
    order_token = _thread_order_token(threads)
    if start > 0:
        supplied_token = getattr(args, "order_token", None)
        if not isinstance(supplied_token, str) or not re.fullmatch(r"[0-9a-f]{64}", supplied_token):
            raise DiscordError(
                "Use --order-token returned by a fresh scan when --offset is greater than zero."
            )
        if supplied_token != order_token:
            raise DiscordError(
                "Thread activity order changed; restart from offset 0 to get a fresh order_token."
            )

    result = {
        "config": _build_scan_config_header(config_report, args, overrides),
        "available_tags": [tag["name"] for tag in forum.available_tags],
        "threads": [],
        "errors": [],
        "next_offset": None,
        "inspected": 0,
        "order_token": order_token,
    }
    for index in range(start, min(len(threads), start + args.limit)):
        next_offset = index + 1 if index + 1 < len(threads) else None
        projected = dict(
            result,
            next_offset=next_offset,
            inspected=result["inspected"] + 1,
        )
        remaining = args.history_tokens - size(projected) - 3
        if remaining < 768:
            if result["inspected"] == 0:
                minimum_budget = size(projected) + 3 + 768
                raise DiscordError(
                    "History budget too small to inspect one thread; need at least "
                    f"{minimum_budget} tokens (includes the scan envelope and 768-token thread reserve)."
                )
            result["next_offset"] = index
            break
        result["next_offset"] = next_offset
        result["inspected"] += 1
        try:
            view = forum.view(threads[index], min(args.thread_tokens, remaining))
        except DiscordError as exc:
            if args.thread or exc.status == 401:
                raise
            result["errors"].append({
                "thread_id": threads[index]["id"],
                "error": _scan_error_text(exc),
            })
            continue
        if view is not None:
            result["threads"].append(view)
    return result


def snowflake(value):
    if not re.fullmatch(r"[1-9][0-9]{16,19}", value):
        raise argparse.ArgumentTypeError("Expected a Discord numeric ID.")
    return value


def parser(scan_defaults=None):
    defaults = DEFAULT_CONFIG["scan"] if scan_defaults is None else scan_defaults
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="Verify Discord connectivity and report config.json health.")
    commands.add_parser("config", help="Validate and print local batch defaults from config.json (offline).")
    read = commands.add_parser("scan", help="Read a limited batch of open and archived support threads.")
    read.add_argument("--thread", type=snowflake, help="Read one scoped forum post, including archived or locked posts.")
    read.add_argument("--tag", help="Filter by one available forum tag name (includes completed posts).")
    read.add_argument(
        "--mode", choices=VALID_MODES, default=None,
        help="Override config.json mode for this run (dry_run or live).",
    )
    read.add_argument(
        "--github-issues", action=argparse.BooleanOptionalAction, default=None,
        help="Override config.json github.issues for this run.",
    )
    read.add_argument(
        "--github-draft-prs", action=argparse.BooleanOptionalAction, default=None,
        help="Override config.json github.draft_prs for this run.",
    )
    read.add_argument(
        "--limit", type=int, default=defaults["limit"],
        help="Maximum threads to inspect (default: config.json, or 8).",
    )
    read.add_argument("--offset", type=int, default=0, help="Start this many threads into the activity order.")
    read.add_argument("--order-token", help="Order token returned by the scan before this offset.")
    read.add_argument(
        "--history-tokens", type=int, default=defaults["history_tokens"],
        help="Conservative token ceiling for the complete batch (default: config.json, or 40000).",
    )
    read.add_argument(
        "--thread-tokens", type=int, default=defaults["thread_tokens"],
        help="Conservative token ceiling for one transcript (default: config.json, or 10000).",
    )
    reply = commands.add_parser(
        "reply",
        help="Post a verified thread reply (up to 4 sequential messages). Pass UTF-8 text through stdin.",
    )
    reply.add_argument("--thread", type=snowflake, required=True)
    reply.add_argument("--message", type=snowflake, required=True)
    reply.add_argument("--snapshot", required=True)
    reply.add_argument(
        "--ping",
        type=snowflake,
        help="Mention the author of a message in the thread's fresh history.",
    )
    reply.add_argument(
        "--allow-followup",
        action="store_true",
        help="Allow posting a follow-up or correction even when the bot's own reply is already the latest message.",
    )
    screenshot = commands.add_parser("screenshot", help="Fetch one verified thread attachment as a normalized temporary PNG.")
    screenshot.add_argument("--thread", type=snowflake, required=True)
    screenshot.add_argument("--message", type=snowflake, required=True)
    screenshot.add_argument("--attachment", type=snowflake, required=True)
    tag = commands.add_parser("tag", help="Add or remove existing forum tags on a verified post.")
    tag.add_argument("--thread", type=snowflake, required=True)
    tag.add_argument("--snapshot", required=True)
    tag.add_argument("--tag", help="Legacy single-tag add; use --add to add one or more tags.")
    tag.add_argument(
        "--add", action="append", default=[], metavar="TAG",
        help="Existing forum tag name to add; repeat to add several.",
    )
    tag.add_argument(
        "--remove", action="append", default=[], metavar="TAG",
        help="Existing forum tag name to remove; repeat to remove several.",
    )
    close = commands.add_parser("close", help="Add the resolved tag and archive a verified post.")
    close.add_argument("--thread", type=snowflake, required=True)
    close.add_argument("--snapshot", required=True)
    return cli


def main():
    cli = parser(scan_defaults={"limit": None, "history_tokens": None, "thread_tokens": None})
    args = cli.parse_args()
    if args.command == "config":
        config_health = _inspect_config_health()
        sys.stdout.buffer.write(encode(config_health).encode("utf-8") + b"\n")
        if config_health["status"] == "invalid":
            raise SystemExit(1)
        return
    if args.command == "check":
        config_health = _inspect_config_health()
        try:
            forum = Forum(Discord(load_token()), FORUM_ID)
            result = {
                "forum_id": forum.id,
                "bot_id": forum.bot_id,
                "active_open_threads": len(forum.active()),
                "config": config_health,
            }
        except (DiscordError, UnicodeError) as exc:
            cli.exit(1, f"{exc}\n")
        sys.stdout.buffer.write(encode(result).encode("utf-8") + b"\n")
        if config_health["status"] == "invalid":
            raise SystemExit(1)
        return
    try:
        config_report = load_config_report()
    except DiscordError as exc:
        cli.exit(1, f"{exc}\n")
    config = config_report["config"]
    overrides = []
    if args.command == "scan":
        if args.mode is not None:
            overrides.append("mode")
        if args.github_issues is not None:
            overrides.append("github.issues")
        if args.github_draft_prs is not None:
            overrides.append("github.draft_prs")
        if args.limit is None:
            args.limit = config["scan"]["limit"]
        else:
            overrides.append("scan.limit")
        if args.history_tokens is None:
            args.history_tokens = config["scan"]["history_tokens"]
        else:
            overrides.append("scan.history_tokens")
        if args.thread_tokens is None:
            args.thread_tokens = config["scan"]["thread_tokens"]
        else:
            overrides.append("scan.thread_tokens")
    if args.command == "scan" and (
        not 1 <= args.limit <= 25 or args.offset < 0 or (args.thread and args.offset)
        or not 768 <= args.thread_tokens <= args.history_tokens <= 100000
    ):
        cli.error("Use 1–25 threads, a nonnegative offset, and 768 <= thread tokens <= batch tokens <= 100000.")
    if args.command == "scan" and args.offset > 0 and (
        not isinstance(args.order_token, str) or not re.fullmatch(r"[0-9a-f]{64}", args.order_token)
    ):
        cli.error("Use --order-token returned by a fresh scan when --offset is greater than zero.")
    if args.command == "tag" and args.tag is None and not args.add and not args.remove:
        cli.error("Provide --tag, --add, or --remove.")
    if args.command in ("reply", "tag", "close") and not re.fullmatch(r"[0-9a-f]{64}", args.snapshot):
        cli.error("Use a snapshot returned by scan.")
    try:
        if args.command == "reply":
            raw_content = sys.stdin.buffer.read(REPLY_MAX_INPUT_BYTES + 1)
            if len(raw_content) > REPLY_MAX_INPUT_BYTES:
                raise DiscordError(
                    f"Reply is too long; it may contain at most {REPLY_MAX_PARTS} messages "
                    f"of {REPLY_PART_LIMIT} UTF-16 code units each."
                )
            content = raw_content.decode("utf-8")
            if not content.strip():
                raise DiscordError("Provide a non-empty reply via UTF-8 stdin.")
        forum = Forum(Discord(load_token()), FORUM_ID, reply_footer=config["reply_footer"])
        if args.command == "scan":
            result = scan(forum, args, config_report=config_report, overrides=overrides)
        elif args.command == "reply":
            result = forum.reply(
                args.thread,
                args.message,
                args.snapshot,
                content,
                ping_message_id=args.ping,
                allow_followup=args.allow_followup,
            )
        elif args.command == "tag":
            result = forum.tag(args.thread, args.snapshot, args.tag, add=args.add, remove=args.remove)
        elif args.command == "close":
            result = forum.close(args.thread, args.snapshot)
        else:
            result = forum.screenshot(args.thread, args.message, args.attachment)
    except (DiscordError, UnicodeError) as exc:
        cli.exit(1, f"{exc}\n")
    sys.stdout.buffer.write(encode(result).encode("utf-8") + b"\n")


if __name__ == "__main__":
    main()
