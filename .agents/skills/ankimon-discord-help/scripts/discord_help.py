"""Read and reply to Ankimon's Discord help forum on demand."""

import argparse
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
TOKEN_FILE = Path.home() / ".config" / "ankimon" / "discord-bot-token"
MESSAGE_LIMIT = 50
REPLY_PART_LIMIT = 2000
REPLY_MAX_PARTS = 4
REPLY_MAX_INPUT_BYTES = REPLY_PART_LIMIT * REPLY_MAX_PARTS * 3
RESOLVED_TAGS = {"answered", "closed", "resolved", "solved"}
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


def _is_markdown_escaped(value, offset):
    backslashes = 0
    offset -= 1
    while offset >= 0 and value[offset] == "\\":
        backslashes += 1
        offset -= 1
    return backslashes % 2 == 1


def _markdown_link_spans(content):
    """Find ordinary inline Markdown links so a split can keep each token intact."""
    spans = []
    index = 0
    while index < len(content):
        if content[index] != "[" or _is_markdown_escaped(content, index):
            index += 1
            continue

        label_end = index + 1
        depth = 1
        while label_end < len(content):
            character = content[label_end]
            if character == "\\":
                label_end += 2
                continue
            if character == "[":
                depth += 1
            elif character == "]":
                depth -= 1
                if depth == 0:
                    break
            label_end += 1
        if label_end >= len(content):
            break
        if label_end + 1 >= len(content) or content[label_end + 1] != "(":
            index = label_end + 1
            continue

        link_end = label_end + 2
        depth = 1
        while link_end < len(content):
            character = content[link_end]
            if character == "\\":
                link_end += 2
                continue
            if character == "(":
                depth += 1
            elif character == ")":
                depth -= 1
                if depth == 0:
                    spans.append((index, link_end + 1))
                    index = link_end + 1
                    break
            link_end += 1
        else:
            index = label_end + 1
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


def split_reply_content(content, limit=REPLY_PART_LIMIT, max_parts=REPLY_MAX_PARTS, *, first_prefix=""):
    """Split a reply into bounded Markdown-safe Discord message parts."""
    if not isinstance(content, str):
        raise DiscordError("Reply text must be a string.")
    if not isinstance(first_prefix, str):
        raise DiscordError("Reply prefix must be a string.")
    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
        raise DiscordError("The Discord message limit must be a positive integer.")
    if isinstance(max_parts, bool) or not isinstance(max_parts, int) or max_parts < 1:
        raise DiscordError("The maximum reply part count must be a positive integer.")

    first_prefix = _normalize_line_endings(first_prefix)
    content = first_prefix + _normalize_line_endings(content)
    if not content:
        raise DiscordError("Provide a non-empty reply.")

    first_body_offset = len(first_prefix)
    while first_body_offset < len(content) and content[first_body_offset].isspace():
        first_body_offset += 1
    first_chunk_min_end = (
        first_body_offset + 1 if first_body_offset < len(content) else len(content) + 1
    )

    units = [0]
    for character in content:
        units.append(units[-1] + (2 if ord(character) > 0xFFFF else 1))

    fence_states, marker_interiors = _fence_layout(content)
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

    for link_start, link_end in link_spans:
        prefix_units = _utf16_units(prefix_for(fence_states[link_start]))
        suffix_units = _utf16_units(suffix_for(link_end, fence_states[link_end]))
        if units[link_end] - units[link_start] + prefix_units + suffix_units > limit:
            raise DiscordError(
                "A Markdown link is too long to keep intact; shorten the URL or use plain text."
            )

    def plan(start, slots, memo):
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
                    and not marker_interiors[offset]
                    and not inside_link[offset]
                    and remainder_units - (units[offset] - units[start]) <= (slots - 1) * limit
                    and fits(start, offset, prefix_units)
                ):
                    choices.append((priority, offset))
        choices.sort(key=lambda choice: (choice[0], choice[1]), reverse=True)
        tried = set()
        for _priority, offset in choices:
            tried.add(offset)
            tail = plan(offset, slots - 1, memo)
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
                or marker_interiors[offset]
                or inside_link[offset]
                or remainder_units - (units[offset] - units[start]) > (slots - 1) * limit
                or not fits(start, offset, prefix_units)
            ):
                continue
            tail = plan(offset, slots - 1, memo)
            if tail is not None:
                memo[key] = (offset, *tail)
                return memo[key]

        memo[key] = None
        return None

    ends = plan(0, max_parts, {})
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
            dir=Path(__file__).resolve().parents[4],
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
        raise DiscordError("Set ANKIMON_DISCORD_BOT_TOKEN or configure the local token file in the setup guide.")
    return token


class Discord:
    def __init__(self, token):
        self.token = token
        self.opener = build_opener(NoRedirect())

    def request(self, path, *, query=None, body=None):
        url = API + path
        if query:
            url += "?" + urlencode(query)
        request = Request(
            url,
            data=encode(body).encode("utf-8") if body is not None else None,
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
    def __init__(self, discord, forum_id):
        self.discord = discord
        self.id = forum_id
        bot = discord.request("/users/@me")
        if not bot.get("bot"):
            raise DiscordError("A Discord bot account is required.")
        self.bot_id = bot["id"]
        channel = discord.request(f"/channels/{forum_id}")
        if channel.get("type") != 15 or not channel.get("guild_id"):
            raise DiscordError("The configured channel is not a Discord forum.")
        self.guild_id = channel["guild_id"]
        self.author_role_cache = {}
        self.closed_tags = {
            tag["id"] for tag in channel.get("available_tags", [])
            if tag["name"].strip().casefold() in RESOLVED_TAGS
        }

    def is_open(self, thread):
        metadata = thread.get("thread_metadata", {})
        return (
            thread.get("type") == 11
            and thread.get("parent_id") == self.id
            and thread.get("guild_id") == self.guild_id
            and metadata.get("archived") is False
            and not metadata.get("locked")
            and self.closed_tags.isdisjoint(thread.get("applied_tags", []))
        )

    def active(self):
        result = self.discord.request(f"/guilds/{self.guild_id}/threads/active")
        return sorted(
            (thread for thread in result["threads"] if self.is_open(thread)),
            key=lambda thread: int(thread.get("last_message_id") or thread["id"]),
            reverse=True,
        )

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
        # Keep our own replies for deduplication and context, but exclude other
        # bots and webhook posts from every downstream decision and snapshot.
        messages = [message for message in messages if self._keep_message(message)]
        return messages, history_incomplete

    def _keep_message(self, message):
        if message.get("webhook_id"):
            return False
        author = message.get("author", {})
        return author.get("id") == self.bot_id or not author.get("bot")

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
        state = [thread["id"], thread["name"], sorted(thread.get("applied_tags", []))]
        for message in messages:
            state.append([
                message["id"], message.get("content", ""), message.get("edited_timestamp"),
                [attachment["id"] for attachment in message.get("attachments", [])],
            ])
        return hashlib.sha256(encode(state).encode("utf-8")).hexdigest()

    def candidate(self, messages, *, thread_id, history_incomplete):
        for message in reversed(messages):
            if history_incomplete and message["id"] == thread_id:
                continue
            author = message.get("author", {})
            if author.get("id") == self.bot_id:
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
        target = self.candidate(
            messages, thread_id=thread["id"], history_incomplete=history_incomplete
        )
        if target is None:
            return None
        starter = messages[0] if messages[0]["id"] == thread["id"] else None
        result = {
            "thread_id": thread["id"],
            "title": thread["name"],
            "link": f"https://discord.com/channels/{self.guild_id}/{thread['id']}",
            "reply_to": target["id"],
            "snapshot": self.snapshot(thread, messages),
            "history_incomplete": history_incomplete or starter is None,
            "messages": [],
        }
        members = {}
        ordered = [target]
        if starter is not None and starter is not target:
            ordered.append(starter)
        ordered.extend(message for message in reversed(messages) if message is not target and message is not starter)
        for message in ordered:
            author = message.get("author", {})
            author_id = author.get("id")
            speaker = members.setdefault(author_id, f"member {len(members) + 1}")
            if author_id == self.bot_id:
                speaker = "help bot"
            elif author_id == thread.get("owner_id"):
                speaker = "original poster"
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
                continue
            result["messages"].pop()
            result["history_incomplete"] = True
            if message is target:
                result["reply_to"] = None
                break
        result["messages"].sort(key=lambda message: int(message["id"]))
        return result if size(result) + 1 <= budget else None

    def reply(self, thread_id, message_id, snapshot, content, *, ping_message_id=None):
        # Keep the default path's full preflight before any network activity. A ping
        # needs fresh history to resolve its recipient, so split that variant after
        # the stale-snapshot check but still before the first Discord write.
        parts = split_reply_content(content) if ping_message_id is None else None
        thread = self.discord.request(f"/channels/{thread_id}")
        if not self.is_open(thread):
            raise DiscordError("This thread is outside the configured forum, closed, or locked.")
        messages, history_incomplete = self.read(thread)
        target = self.candidate(
            messages, thread_id=thread_id, history_incomplete=history_incomplete
        )
        if target is None or target["id"] != message_id or self.snapshot(thread, messages) != snapshot:
            raise DiscordError("The thread changed or already has a bot reply. Rescan before posting.")

        ping_user_id = None
        if ping_message_id is not None:
            ping_user_id = self._ping_user_id(messages, thread_id, ping_message_id)
            mention = f"<@{ping_user_id}>"
            parts = split_reply_content(content, first_prefix=f"{mention}\n")
            if parts[0].strip() == mention:
                raise DiscordError(
                    "The ping would be sent alone; shorten the opening of your reply so some text fits with the mention."
                )

        posted_parts = []
        delivery_error = None
        for part_index, part in enumerate(parts):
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

    def screenshot(self, thread_id, message_id, attachment_id):
        thread = self.discord.request(f"/channels/{thread_id}")
        if not self.is_open(thread):
            raise DiscordError("This thread is outside the configured forum, closed, or locked.")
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


def scan(forum, args):
    if args.thread:
        thread = forum.discord.request(f"/channels/{args.thread}")
        if not forum.is_open(thread):
            raise DiscordError("This thread is outside the configured forum, closed, or locked.")
        threads = [thread]
    else:
        threads = forum.active()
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


def parser():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="Verify the bot can see the forum and list its active threads.")
    read = commands.add_parser("scan", help="Read a limited batch of active support threads.")
    read.add_argument("--thread", type=snowflake, help="Read one active thread in the forum.")
    read.add_argument("--limit", type=int, default=8, help="Maximum threads to inspect (default: 8).")
    read.add_argument("--offset", type=int, default=0, help="Start this many threads into the activity order.")
    read.add_argument("--order-token", help="Order token returned by the scan before this offset.")
    read.add_argument("--history-tokens", type=int, default=12000, help="Conservative token ceiling for the complete batch.")
    read.add_argument("--thread-tokens", type=int, default=3500, help="Conservative token ceiling for one transcript.")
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
    screenshot = commands.add_parser("screenshot", help="Fetch one verified thread attachment as a normalized temporary PNG.")
    screenshot.add_argument("--thread", type=snowflake, required=True)
    screenshot.add_argument("--message", type=snowflake, required=True)
    screenshot.add_argument("--attachment", type=snowflake, required=True)
    return cli


def main():
    cli = parser()
    args = cli.parse_args()
    if args.command == "scan" and (
        not 1 <= args.limit <= 25 or args.offset < 0 or (args.thread and args.offset)
        or not 768 <= args.thread_tokens <= args.history_tokens <= 100000
    ):
        cli.error("Use 1–25 threads, a nonnegative offset, and 768 <= thread tokens <= batch tokens <= 100000.")
    if args.command == "scan" and args.offset > 0 and (
        not isinstance(args.order_token, str) or not re.fullmatch(r"[0-9a-f]{64}", args.order_token)
    ):
        cli.error("Use --order-token returned by a fresh scan when --offset is greater than zero.")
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
            if not re.fullmatch(r"[0-9a-f]{64}", args.snapshot):
                raise DiscordError("Use a snapshot returned by scan.")
        forum = Forum(Discord(load_token()), FORUM_ID)
        if args.command == "check":
            result = {"forum_id": forum.id, "bot_id": forum.bot_id, "active_open_threads": len(forum.active())}
        elif args.command == "scan":
            result = scan(forum, args)
        elif args.command == "reply":
            result = forum.reply(
                args.thread,
                args.message,
                args.snapshot,
                content,
                ping_message_id=args.ping,
            )
        else:
            result = forum.screenshot(args.thread, args.message, args.attachment)
    except (DiscordError, UnicodeError) as exc:
        cli.exit(1, f"{exc}\n")
    sys.stdout.buffer.write(encode(result).encode("utf-8") + b"\n")


if __name__ == "__main__":
    main()
