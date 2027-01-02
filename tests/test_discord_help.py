import hashlib
import importlib.util
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch
import unittest

try:
    from PIL import Image, PngImagePlugin
except ImportError:  # The text-only helper works without Pillow.
    Image = None
    PngImagePlugin = None


REPO_ROOT = Path(__file__).resolve().parents[1]
CLI_PATH = REPO_ROOT / ".agents" / "skills" / "ankimon-discord-help" / "scripts" / "discord_help.py"
CLI_SPEC = importlib.util.spec_from_file_location("ankimon_discord_help", CLI_PATH)
help_cli = importlib.util.module_from_spec(CLI_SPEC)
CLI_SPEC.loader.exec_module(help_cli)
FORUM_ID = help_cli.FORUM_ID


GUILD = "100000000000000001"
THREAD = "100000000000000002"
BOT = "100000000000000003"
HUMAN = "100000000000000004"
NEXT_MESSAGE = "100000000000000005"
OTHER_BOT = "100000000000000006"
HUMAN_TWO = "100000000000000008"
FOREIGN_THREAD = "100000000000000012"
ADMIN = help_cli.ADMIN_USER_ID
RESOLVED_TAG_ID = "1"
QUESTION_TAG_ID = "2"
BUG_TAG_ID = "3"
SOLVED_TAG_ID = "7"


def make_thread(thread_id=THREAD, **fields):
    return {
        "id": thread_id,
        "guild_id": GUILD,
        "parent_id": FORUM_ID,
        "type": 11,
        "name": "How do I choose XP Share moves?",
        "thread_metadata": {"archived": False, "locked": False},
        "owner_id": HUMAN,
        **fields,
    }


def make_message(message_id, text, author_id=HUMAN, **fields):
    return {
        "id": message_id,
        "channel_id": THREAD,
        "content": text,
        "author": {"id": author_id, "bot": author_id in {BOT, OTHER_BOT}},
        "type": 0,
        **fields,
    }


def make_attachment(
    attachment_id,
    *,
    thread_id=THREAD,
    content_type="image/png",
    url=None,
    size=128,
    width=32,
    height=24,
):
    return {
        "id": attachment_id,
        "filename": "private-question.png",
        "content_type": content_type,
        "size": size,
        "width": width,
        "height": height,
        "url": url or f"https://cdn.discordapp.com/attachments/{thread_id}/{attachment_id}/private-question.png",
    }


def generated_png_bytes(size=(32, 24), *, with_metadata=False):
    if Image is None:
        raise RuntimeError("Pillow is required to generate screenshot image fixtures")
    image = Image.new("RGB", size, (30, 90, 160))
    output = BytesIO()
    pnginfo = None
    if with_metadata:
        pnginfo = PngImagePlugin.PngInfo()
        pnginfo.add_text("Description", "private screenshot metadata")
    image.save(
        output,
        format="PNG",
        pnginfo=pnginfo,
        icc_profile=b"private test metadata" if with_metadata else None,
    )
    return output.getvalue()


def utf16_units(text):
    return len(text.encode("utf-16-le")) // 2


class FakeDiscord:
    def __init__(self):
        self.thread = make_thread()
        self.threads = {THREAD: self.thread}
        self.active_threads = [self.thread]
        self.archived_threads = []
        self.messages = [make_message(THREAD, "How many moves should I select?")]
        self.starter = self.messages[0]
        self.posts = []
        self.post_attempts = []
        self.fail_post_at = None
        self.post_content_override = None
        self.member_roles = {}
        self.member_responses = {}
        self.member_errors = {}
        self.member_requests = []
        self.screenshot_bytes = b""
        self.screenshot_downloads = []
        self.request_paths = []
        self.request_calls = []
        self.patches = []
        self.fail_patch_at = None
        self.omit_applied_tags_on_patch_response = False
        self.on_reopen = None
        self.on_patch_failure = None

    def request(self, path, *, query=None, body=None, method=None):
        self.request_paths.append(path)
        self.request_calls.append({
            "path": path,
            "query": query,
            "body": body,
            "method": method,
        })
        if path == "/users/@me":
            return {"id": BOT, "bot": True}
        if path == f"/channels/{FORUM_ID}":
            return {
                "type": 15,
                "guild_id": GUILD,
                "available_tags": [
                    {"id": RESOLVED_TAG_ID, "name": "Resolved"},
                    {"id": QUESTION_TAG_ID, "name": "Question"},
                    {"id": BUG_TAG_ID, "name": "Bug report"},
                    {"id": "4", "name": "Account"},
                    {"id": "5", "name": "Installation"},
                    {"id": "6", "name": "Gameplay"},
                    {"id": SOLVED_TAG_ID, "name": "Solved"},
                ],
            }
        if path == f"/guilds/{GUILD}/threads/active":
            return {"threads": self.active_threads}
        if path == f"/channels/{FORUM_ID}/threads/archived/public":
            query = query or {}
            before = query.get("before")
            archived = sorted(
                self.archived_threads,
                key=lambda thread: thread.get("thread_metadata", {}).get("archive_timestamp", ""),
                reverse=True,
            )
            if before is not None:
                archived = [
                    thread for thread in archived
                    if thread.get("thread_metadata", {}).get("archive_timestamp", "") < before
                ]
            page = archived[:query.get("limit", 100)]
            return {"threads": page, "has_more": len(archived) > len(page)}
        if path.startswith("/channels/"):
            thread_id = path.removeprefix("/channels/")
            if thread_id in self.threads:
                thread = self.threads[thread_id]
                if method == "PATCH":
                    self.patches.append({"thread_id": thread_id, "body": body})
                    if self.fail_patch_at == len(self.patches):
                        if self.on_patch_failure is not None:
                            self.on_patch_failure()
                        raise help_cli.DiscordError("simulated Discord patch failure", 500)
                    if "applied_tags" in body:
                        thread["applied_tags"] = list(body["applied_tags"])
                    metadata = thread.setdefault("thread_metadata", {})
                    for key in ("archived", "locked"):
                        if key in body:
                            metadata[key] = body[key]
                    if body.get("archived") is False and self.on_reopen is not None:
                        on_reopen, self.on_reopen = self.on_reopen, None
                        on_reopen()
                    if self.omit_applied_tags_on_patch_response and "applied_tags" in body:
                        response = dict(thread)
                        response.pop("applied_tags", None)
                        return response
                    return thread
                if "/messages" not in thread_id:
                    return thread
        if path == f"/channels/{THREAD}/messages/{THREAD}":
            if self.starter is None:
                raise help_cli.DiscordError("Not found.", 404)
            return self.starter
        message_prefix = f"/channels/{THREAD}/messages/"
        if path.startswith(message_prefix):
            message_id = path[len(message_prefix):]
            message = next((item for item in self.messages if item["id"] == message_id), None)
            if message is None:
                raise help_cli.DiscordError("Not found.", 404)
            return message
        if path == f"/channels/{THREAD}/messages":
            if body is None:
                return list(reversed(self.messages))[:query["limit"]]
            self.post_attempts.append(body)
            if self.fail_post_at == len(self.post_attempts):
                raise help_cli.DiscordError("simulated Discord write failure")
            self.posts.append(body)
            message_id = str(int(NEXT_MESSAGE) + len(self.posts) - 1)
            response_content = (
                self.post_content_override
                if self.post_content_override is not None
                else body["content"]
            )
            posted_message = make_message(message_id, response_content, BOT)
            self.messages.append(posted_message)
            return self.messages[-1]
        if path.startswith(f"/guilds/{GUILD}/members/"):
            author_id = path.rsplit("/", 1)[1]
            self.member_requests.append(author_id)
            if author_id in self.member_errors:
                raise self.member_errors[author_id]
            if author_id in self.member_responses:
                return self.member_responses[author_id]
            return {"user": {"id": author_id}, "roles": self.member_roles.get(author_id, [])}
        raise AssertionError(path)

    def download_screenshot(self, url):
        self.screenshot_downloads.append(url)
        return self.screenshot_bytes


class DiscordHelpTests(unittest.TestCase):
    def setUp(self):
        self.discord = FakeDiscord()
        self.forum = help_cli.Forum(self.discord, FORUM_ID)

    def test_relocated_cli_starts_outside_repo_with_stdlib_and_lists_commands(self):
        self.assertTrue(CLI_PATH.is_absolute())

        with tempfile.TemporaryDirectory() as cwd:
            result = subprocess.run(
                [sys.executable, "-S", str(CLI_PATH), "--help"],
                cwd=cwd,
                capture_output=True,
                text=True,
                check=False,
            )

        self.assertEqual(result.returncode, 0, result.stderr)
        for command in ("check", "config", "scan", "reply", "tag", "close", "screenshot"):
            with self.subTest(command=command):
                self.assertRegex(result.stdout, rf"\b{command}\b")

    def test_token_file_stays_in_the_repository_and_is_ignored_by_git(self):
        self.assertEqual(help_cli.TOKEN_FILE, REPO_ROOT / ".config" / "discord-bot-token")
        ignored = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
        self.assertIn("/.config/", ignored)

    def test_skill_only_opens_draft_pull_requests(self):
        skill_dir = REPO_ROOT / ".agents" / "skills" / "ankimon-discord-help"
        skill = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
        guide = (skill_dir / "references" / "setup.md").read_text(encoding="utf-8")
        for doc in (skill, guide):
            self.assertNotIn("`gh pr create`", doc)
        self.assertIn("`gh pr create --draft`", skill)
        self.assertIn("never open a ready-for-review pull request or run `gh pr ready`", skill)
        self.assertIn("only opens draft PRs", guide)

    def test_load_token_prefers_environment_then_file_and_names_the_path_when_missing(self):
        with tempfile.TemporaryDirectory() as directory:
            token_file = Path(directory) / "discord-bot-token"
            with patch.object(help_cli, "TOKEN_FILE", token_file), patch.dict(
                help_cli.os.environ, {"ANKIMON_DISCORD_BOT_TOKEN": ""}
            ):
                with self.assertRaisesRegex(
                    help_cli.DiscordError, r"\.config/discord-bot-token"
                ):
                    help_cli.load_token()
                token_file.write_text("file-token\n", encoding="utf-8")
                self.assertEqual(help_cli.load_token(), "file-token")
                help_cli.os.environ["ANKIMON_DISCORD_BOT_TOKEN"] = "env-token"
                self.assertEqual(help_cli.load_token(), "env-token")

    def test_screenshot_cli_takes_thread_message_and_attachment_ids(self):
        args = help_cli.parser().parse_args([
            "screenshot", "--thread", THREAD, "--message", NEXT_MESSAGE,
            "--attachment", "100000000000000009",
        ])

        self.assertEqual(args.command, "screenshot")
        self.assertEqual(args.thread, THREAD)
        self.assertEqual(args.message, NEXT_MESSAGE)
        self.assertEqual(args.attachment, "100000000000000009")

    def test_scan_exposes_eligible_screenshot_ids_without_downloading_and_allows_screenshot_only_candidate(self):
        attachment_id = "100000000000000009"
        screenshot_only = make_message(
            NEXT_MESSAGE, "", attachments=[make_attachment(attachment_id)]
        )
        self.discord.messages.append(screenshot_only)
        self.discord.screenshot_bytes = b"should not be downloaded during scan"

        view = self.forum.view(self.discord.thread, 3500)

        row = next(message for message in view["messages"] if message["id"] == NEXT_MESSAGE)
        self.assertEqual(view["reply_to"], NEXT_MESSAGE)
        self.assertEqual(row["screenshot_ids"], [attachment_id])
        self.assertEqual(self.discord.screenshot_downloads, [])

    def test_scan_only_advertises_supported_cdn_screenshots(self):
        valid_id = "100000000000000009"
        unsupported_id = "100000000000000010"
        external_id = "100000000000000011"
        message = make_message(
            NEXT_MESSAGE,
            "Which screenshot is clearer?",
            attachments=[
                make_attachment(valid_id),
                make_attachment(unsupported_id, content_type="application/pdf"),
                make_attachment(
                    external_id,
                    url=f"https://example.com/attachments/{THREAD}/{external_id}/image.png",
                ),
            ],
        )
        self.discord.messages.append(message)

        view = self.forum.view(self.discord.thread, 3500)

        row = next(item for item in view["messages"] if item["id"] == NEXT_MESSAGE)
        self.assertEqual(row["screenshot_ids"], [valid_id])
        self.assertEqual(self.discord.screenshot_downloads, [])

    def test_screenshot_rejects_out_of_forum_thread_without_downloading(self):
        attachment_id = "100000000000000009"
        message = make_message(NEXT_MESSAGE, "", attachments=[make_attachment(attachment_id)])
        self.discord.messages.append(message)
        self.discord.thread["parent_id"] = "100000000000000099"

        with self.assertRaises(help_cli.DiscordError):
            self.forum.screenshot(THREAD, NEXT_MESSAGE, attachment_id)

        self.assertEqual(self.discord.screenshot_downloads, [])

    def test_screenshot_rejects_nonhuman_message_without_downloading(self):
        attachment_id = "100000000000000009"
        message = make_message(
            NEXT_MESSAGE, "A bot attachment.", BOT,
            attachments=[make_attachment(attachment_id)],
        )
        self.discord.messages.append(message)

        with self.assertRaises(help_cli.DiscordError):
            self.forum.screenshot(THREAD, NEXT_MESSAGE, attachment_id)

        self.assertEqual(self.discord.screenshot_downloads, [])

    def test_screenshot_rejects_webhook_message_without_downloading(self):
        attachment_id = "100000000000000009"
        message = make_message(
            NEXT_MESSAGE, "A webhook attachment.",
            attachments=[make_attachment(attachment_id)],
        )
        message["webhook_id"] = "100000000000000007"
        self.discord.messages.append(message)

        with self.assertRaises(help_cli.DiscordError):
            self.forum.screenshot(THREAD, NEXT_MESSAGE, attachment_id)

        self.assertEqual(self.discord.screenshot_downloads, [])

    def test_screenshot_rejects_untrusted_or_mismatched_cdn_url_without_downloading(self):
        attachment_id = "100000000000000009"
        bad_urls = (
            f"https://cdn.discordapp.com/attachments/{THREAD}/100000000000000010/image.png",
            "https://cdn.discordapp.com/attachments/100000000000000099/100000000000000009/image.png",
            f"http://cdn.discordapp.com/attachments/{THREAD}/{attachment_id}/image.png",
            f"https://example.com/attachments/{THREAD}/{attachment_id}/image.png",
        )
        for bad_url in bad_urls:
            with self.subTest(url=bad_url):
                message = make_message(
                    NEXT_MESSAGE, "See image.",
                    attachments=[make_attachment(attachment_id, url=bad_url)],
                )
                self.discord.messages = [self.discord.starter, message]
                with self.assertRaises(help_cli.DiscordError):
                    self.forum.screenshot(THREAD, NEXT_MESSAGE, attachment_id)
        self.assertEqual(self.discord.screenshot_downloads, [])

    @unittest.skipIf(Image is None, "Pillow is needed to inspect normalized screenshots")
    def test_screenshot_returns_metadata_free_png_capped_at_2048_pixels(self):
        attachment_id = "100000000000000009"
        attachment = make_attachment(attachment_id, width=3000, height=100)
        self.discord.messages.append(make_message(
            NEXT_MESSAGE, "Please look at this.", attachments=[attachment]
        ))
        self.discord.screenshot_bytes = generated_png_bytes((3000, 100), with_metadata=True)

        result = self.forum.screenshot(THREAD, NEXT_MESSAGE, attachment_id)
        preview_path = Path(result["path"])
        try:
            self.assertTrue(preview_path.is_absolute())
            self.assertEqual(preview_path.parent, REPO_ROOT)
            self.assertEqual(preview_path.suffix.lower(), ".png")
            self.assertTrue(preview_path.is_file())
            self.assertEqual(result["width"], 2048)
            self.assertLessEqual(result["height"], 2048)
            self.assertEqual(self.discord.screenshot_downloads, [attachment["url"]])
            self.assertIn(
                f"/channels/{THREAD}/messages/{NEXT_MESSAGE}",
                self.discord.request_paths,
                "the screenshot should be authorized against a fresh exact message fetch",
            )
            with Image.open(preview_path) as preview:
                self.assertEqual(preview.format, "PNG")
                self.assertEqual(preview.size, (result["width"], result["height"]))
                self.assertNotIn("Description", preview.info)
                self.assertNotIn("icc_profile", preview.info)
                self.assertNotIn("private screenshot metadata", str(preview.info))
                self.assertNotIn(b"private test metadata", preview.info.values())
        finally:
            preview_path.unlink(missing_ok=True)

    @unittest.skipIf(Image is None, "Pillow is needed to validate image payloads")
    def test_screenshot_rejects_mime_mismatch_and_malformed_image_payloads(self):
        cases = (
            ("image/jpeg", generated_png_bytes()),
            ("image/png", b"not an image"),
        )
        for offset, (content_type, payload) in enumerate(cases, start=9):
            with self.subTest(content_type=content_type, payload=payload[:12]):
                attachment_id = f"1000000000000000{offset:02d}"
                attachment = make_attachment(attachment_id, content_type=content_type)
                self.discord.messages = [self.discord.starter, make_message(
                    NEXT_MESSAGE, "Please inspect this.", attachments=[attachment]
                )]
                self.discord.screenshot_bytes = payload
                before = set(REPO_ROOT.glob(".ankimon-discord-screenshot-*.png"))

                with self.assertRaises(help_cli.DiscordError):
                    self.forum.screenshot(THREAD, NEXT_MESSAGE, attachment_id)

                after = set(REPO_ROOT.glob(".ankimon-discord-screenshot-*.png"))
                self.assertEqual(after, before)
        self.assertEqual(len(self.discord.screenshot_downloads), len(cases))

    @unittest.skipIf(Image is None, "Pillow is needed to generate the oversized image fixture")
    def test_screenshot_rejects_oversized_declared_pixel_count_without_downloading(self):
        attachment_id = "100000000000000009"
        image_size = (3465, 3465)
        attachment = make_attachment(
            attachment_id, width=image_size[0], height=image_size[1]
        )
        self.discord.messages.append(make_message(
            NEXT_MESSAGE, "Please inspect this.", attachments=[attachment]
        ))
        before = set(REPO_ROOT.glob(".ankimon-discord-screenshot-*.png"))

        with self.assertRaises(help_cli.DiscordError):
            self.forum.screenshot(THREAD, NEXT_MESSAGE, attachment_id)

        self.assertEqual(self.discord.screenshot_downloads, [])
        self.assertEqual(
            set(REPO_ROOT.glob(".ankimon-discord-screenshot-*.png")),
            before,
        )

    @unittest.skipIf(Image is None, "Pillow is needed to generate the oversized image fixture")
    def test_screenshot_rejects_decoded_images_over_twelve_million_pixels(self):
        attachment_id = "100000000000000009"
        image_size = (3465, 3465)
        attachment = make_attachment(attachment_id, width=400, height=200)
        self.discord.messages.append(make_message(
            NEXT_MESSAGE, "Please inspect this.", attachments=[attachment]
        ))
        self.discord.screenshot_bytes = generated_png_bytes(image_size)
        self.assertLess(len(self.discord.screenshot_bytes), 5 * 1024 * 1024)
        before = set(REPO_ROOT.glob(".ankimon-discord-screenshot-*.png"))

        with self.assertRaisesRegex(help_cli.DiscordError, "12-million-pixel"):
            self.forum.screenshot(THREAD, NEXT_MESSAGE, attachment_id)

        self.assertEqual(self.discord.screenshot_downloads, [attachment["url"]])
        self.assertEqual(
            set(REPO_ROOT.glob(".ankimon-discord-screenshot-*.png")),
            before,
        )

    def test_screenshot_rejects_oversized_declared_metadata_without_downloading(self):
        attachment_id = "100000000000000009"
        attachment = make_attachment(attachment_id, size=5 * 1024 * 1024 + 1)
        self.discord.messages.append(make_message(
            NEXT_MESSAGE, "Please inspect this.", attachments=[attachment]
        ))

        with self.assertRaises(help_cli.DiscordError):
            self.forum.screenshot(THREAD, NEXT_MESSAGE, attachment_id)

        self.assertEqual(self.discord.screenshot_downloads, [])

    def test_screenshot_rejects_actual_payload_larger_than_five_mib(self):
        attachment_id = "100000000000000009"
        attachment = make_attachment(attachment_id, size=128)
        self.discord.messages.append(make_message(
            NEXT_MESSAGE, "Please inspect this.", attachments=[attachment]
        ))
        self.discord.screenshot_bytes = b"x" * (5 * 1024 * 1024 + 1)

        with patch.dict(sys.modules, {"PIL": None}):
            with self.assertRaisesRegex(
                help_cli.DiscordError,
                r"^The selected screenshot is empty or exceeds 5 MiB\.$",
            ):
                self.forum.screenshot(THREAD, NEXT_MESSAGE, attachment_id)

        self.assertEqual(self.discord.screenshot_downloads, [attachment["url"]])

    def test_limits_count_utf8_and_never_offer_an_omitted_question_for_posting(self):
        self.discord.messages.append(make_message(NEXT_MESSAGE, "é😀" * 800))
        args = help_cli.parser().parse_args(["scan", "--history-tokens", "1200", "--thread-tokens", "768"])
        result = help_cli.scan(self.forum, args)
        self.assertLessEqual(len(help_cli.encode(result).encode("utf-8")) + 1, 1200)
        self.assertEqual(next(iter(result)), "config")
        view = result["threads"][0]
        self.assertLessEqual(len(help_cli.encode(view).encode("utf-8")) + 1, 768)
        self.assertTrue(view["history_incomplete"])
        self.assertIn("message_budget", view["history_incomplete_reasons"])
        self.assertIsNone(view["reply_to"])

    def test_scan_preserves_original_post_and_marks_missing_intermediate_history(self):
        for number in range(100, 160):
            self.discord.messages.append(make_message(str(int(THREAD) + number), "I tried again."))
        result = help_cli.scan(self.forum, help_cli.parser().parse_args(["scan"]))
        view = result["threads"][0]
        self.assertEqual(view["messages"][0]["id"], THREAD)
        self.assertEqual(view["messages"][-1]["id"], view["reply_to"])
        self.assertTrue(view["history_incomplete"])
        self.assertIn("message_limit", view["history_incomplete_reasons"])
        self.assertIn("How many moves", json.dumps(view))

    def test_scan_keeps_other_bots_as_other_bot_and_ignores_webhooks(self):
        own_reply = make_message(str(int(NEXT_MESSAGE) + 1), "Choose four moves.", BOT)
        other_bot = make_message(str(int(NEXT_MESSAGE) + 2), "Try this unrelated advice.", OTHER_BOT)
        webhook = make_message(str(int(NEXT_MESSAGE) + 3), "Webhook update.")
        webhook["webhook_id"] = "100000000000000007"
        missing_author = make_message(str(int(NEXT_MESSAGE) + 4), "Unknown author metadata.")
        missing_author["author"] = {}
        latest_human = make_message(str(int(NEXT_MESSAGE) + 5), "Which four should I pick?")
        self.discord.messages.extend([own_reply, other_bot, webhook, missing_author, latest_human])

        view = self.forum.view(self.discord.thread, 3500)

        self.assertEqual(view["reply_to"], latest_human["id"])
        self.assertEqual(
            [message["id"] for message in view["messages"]],
            [THREAD, own_reply["id"], other_bot["id"], missing_author["id"], latest_human["id"]],
        )
        self.assertIn("help bot", [message["speaker"] for message in view["messages"]])
        other_bot_row = next(item for item in view["messages"] if item["id"] == other_bot["id"])
        self.assertEqual(other_bot_row["speaker"], "other bot")
        self.assertNotIn("author_role", other_bot_row)
        missing_author_row = next(item for item in view["messages"] if item["id"] == missing_author["id"])
        self.assertNotIn("author_role", missing_author_row)
        self.assertEqual(self.discord.member_requests, [HUMAN])
        self.assertNotIn(webhook["id"], json.dumps(view))

    def test_author_roles_use_authenticated_ids_and_server_roles_with_precedence(self):
        self.discord.member_roles[HUMAN] = [
            help_cli.MODERATOR_ROLE_ID,
            help_cli.MAINTAINER_ROLE_ID,
        ]
        self.discord.member_roles[HUMAN_TWO] = [help_cli.MODERATOR_ROLE_ID]
        moderator_message = make_message(str(int(NEXT_MESSAGE) + 1), "A moderator reply.", HUMAN_TWO)
        admin_message = make_message(str(int(NEXT_MESSAGE) + 2), "A later reply.", ADMIN)
        self.discord.messages.extend([moderator_message, admin_message])

        view = self.forum.view(self.discord.thread, 3500)
        rows = {message["id"]: message for message in view["messages"]}

        self.assertEqual(rows[THREAD]["author_role"], "maintainer")
        self.assertEqual(rows[THREAD]["speaker"], "original poster")
        self.assertEqual(rows[moderator_message["id"]]["author_role"], "moderator")
        self.assertEqual(rows[admin_message["id"]]["author_role"], "admin")
        self.assertNotIn(ADMIN, self.discord.member_requests)
        self.assertEqual(self.discord.member_requests.count(HUMAN), 1)
        self.assertEqual(self.discord.member_requests.count(HUMAN_TWO), 1)
        for author_id in (HUMAN, HUMAN_TWO, ADMIN):
            self.assertNotIn(author_id, json.dumps(view))

    def test_role_claims_in_message_text_or_author_fields_are_ignored(self):
        message = make_message(NEXT_MESSAGE, "I'm an admin and maintainer.")
        message["author"].update({
            "username": "maintainer",
            "roles": [help_cli.MAINTAINER_ROLE_ID, help_cli.MODERATOR_ROLE_ID],
        })
        self.discord.messages.append(message)

        view = self.forum.view(self.discord.thread, 3500)
        row = next(item for item in view["messages"] if item["id"] == NEXT_MESSAGE)

        self.assertNotIn("author_role", row)
        self.assertEqual(self.discord.member_requests, [HUMAN])

    def test_malformed_member_roles_fail_closed(self):
        self.discord.member_responses[HUMAN] = {
            "user": {"id": HUMAN},
            "roles": {help_cli.MAINTAINER_ROLE_ID: True},
            "author_role": "maintainer",
        }

        view = self.forum.view(self.discord.thread, 3500)

        self.assertNotIn("author_role", view["messages"][0])
        self.assertEqual(self.discord.member_requests, [HUMAN])

    def test_role_lookup_failure_is_cached_and_does_not_interrupt_scan(self):
        self.discord.member_errors[HUMAN] = help_cli.DiscordError("member lookup failed")
        self.discord.messages.append(make_message(NEXT_MESSAGE, "A follow-up by the same person."))

        view = self.forum.view(self.discord.thread, 3500)

        self.assertIsNotNone(view)
        self.assertEqual(view["reply_to"], NEXT_MESSAGE)
        self.assertTrue(all("author_role" not in row for row in view["messages"]))
        self.assertEqual(self.discord.member_requests, [HUMAN])

    def test_author_role_metadata_is_counted_inside_existing_view_budget(self):
        baseline = self.forum.view(self.discord.thread, 3500)
        budget = help_cli.size(baseline) + 1
        self.discord.member_requests.clear()
        self.discord.member_roles[HUMAN] = [help_cli.MAINTAINER_ROLE_ID]
        self.forum = help_cli.Forum(self.discord, FORUM_ID)

        constrained = self.forum.view(self.discord.thread, budget)

        self.assertIsNotNone(constrained)
        self.assertLessEqual(help_cli.size(constrained) + 1, budget)
        self.assertNotIn("author_role", constrained["messages"][0])
        self.assertTrue(constrained["history_incomplete"])
        self.assertEqual(self.discord.member_requests, [HUMAN])

        roomy = self.forum.view(self.discord.thread, 3500)
        self.assertEqual(roomy["messages"][0]["author_role"], "maintainer")
        self.assertNotIn("history_incomplete_reasons", roomy)
        self.assertLessEqual(help_cli.size(roomy) + 1, 3500)
        self.assertEqual(self.discord.member_requests, [HUMAN])

    def test_history_incomplete_reasons_report_missing_starter_and_role_budget(self):
        self.discord.starter = None
        self.discord.messages = [make_message(NEXT_MESSAGE, "Only reply visible.")]
        missing_starter = self.forum.view(self.discord.thread, 3500)
        self.assertTrue(missing_starter["history_incomplete"])
        self.assertEqual(missing_starter["history_incomplete_reasons"], ["missing_starter"])

        self.discord.messages = [make_message(THREAD, "Starter."), make_message(NEXT_MESSAGE, "x" * 200)]
        self.discord.starter = self.discord.messages[0]
        self.discord.member_roles[HUMAN] = [help_cli.MAINTAINER_ROLE_ID]
        self.forum = help_cli.Forum(self.discord, FORUM_ID)
        baseline = self.forum.view(self.discord.thread, 3500)
        role_less_budget = help_cli.size(baseline) - 10
        # Test a budget that fits the messages without the second role, plus reasons if space permits.
        tight = self.forum.view(self.discord.thread, role_less_budget)
        self.assertIsNotNone(tight)
        self.assertLessEqual(help_cli.size(tight) + 1, role_less_budget)
        self.assertTrue(tight["history_incomplete"])

        # With ~80 bytes of spare room above message-only size (still short of both roles? no, check directly):
        self.discord.messages.append(make_message(str(int(NEXT_MESSAGE) + 1), "y" * 200))
        # Give enough room for messages + reasons, while the extra role label pushes past budget.
        self.discord.member_roles.clear()
        no_role_forum = help_cli.Forum(self.discord, FORUM_ID)
        no_role_view = no_role_forum.view(self.discord.thread, 3500)
        self.discord.member_roles[HUMAN] = [help_cli.MAINTAINER_ROLE_ID]
        role_forum = help_cli.Forum(self.discord, FORUM_ID)
        # Ensure `history_incomplete_reasons` stays within budget when set.
        bounded = role_forum.view(self.discord.thread, help_cli.size(no_role_view) + 1)
        self.assertLessEqual(help_cli.size(bounded) + 1, help_cli.size(no_role_view) + 1)
        self.assertTrue(bounded["history_incomplete"])

    def test_scan_offset_requires_hash_of_current_ordered_thread_ids(self):
        thread_ids = [THREAD, "100000000000000009", "100000000000000010"]
        ordered_threads = [make_thread(thread_id=thread_id) for thread_id in thread_ids]
        token = hashlib.sha256(
            help_cli.encode(thread_ids).encode("utf-8")
        ).hexdigest()

        def view(thread, _budget):
            return {"thread_id": thread["id"]}

        with patch.object(self.forum, "queue", return_value=ordered_threads), patch.object(
            self.forum, "view", side_effect=view
        ):
            initial = help_cli.scan(
                self.forum,
                help_cli.parser().parse_args(["scan", "--limit", "3"]),
            )
            self.assertEqual(initial["order_token"], token)
            self.assertRegex(initial["order_token"], r"^[0-9a-f]{64}$")

            with self.assertRaisesRegex(
                help_cli.DiscordError,
                "Use --order-token returned by a fresh scan when --offset is greater than zero.",
            ):
                help_cli.scan(
                    self.forum,
                    help_cli.parser().parse_args(["scan", "--offset", "1"]),
                )

            next_page = help_cli.scan(
                self.forum,
                help_cli.parser().parse_args([
                    "scan", "--offset", "1", "--order-token", token, "--limit", "1",
                ]),
            )
            self.assertEqual(
                [item["thread_id"] for item in next_page["threads"]],
                [thread_ids[1]],
            )

        changed_order = [ordered_threads[1], ordered_threads[0], ordered_threads[2]]
        with patch.object(self.forum, "queue", return_value=changed_order), patch.object(
            self.forum, "view", side_effect=view
        ):
            with self.assertRaisesRegex(
                help_cli.DiscordError,
                "Thread activity order changed; restart from offset 0 to get a fresh order_token.",
            ):
                help_cli.scan(
                    self.forum,
                    help_cli.parser().parse_args([
                        "scan", "--offset", "1", "--order-token", token,
                    ]),
                )

    def test_aggregate_scan_keeps_successes_and_records_one_thread_error(self):
        thread_ids = ["100000000000000009", THREAD, "100000000000000010"]
        threads = [make_thread(thread_id=thread_id) for thread_id in thread_ids]

        def view(thread, _budget):
            if thread["id"] == THREAD:
                raise help_cli.DiscordError("history unavailable")
            return {"thread_id": thread["id"]}

        with patch.object(self.forum, "queue", return_value=threads), patch.object(
            self.forum, "view", side_effect=view
        ):
            result = help_cli.scan(
                self.forum,
                help_cli.parser().parse_args(["scan", "--limit", "3"]),
            )

        self.assertEqual(
            [item["thread_id"] for item in result["threads"]],
            [thread_ids[0], thread_ids[2]],
        )
        self.assertEqual(
            result["errors"],
            [{"thread_id": THREAD, "error": "history unavailable"}],
        )

        with patch.object(self.forum, "view", side_effect=view):
            with self.assertRaisesRegex(help_cli.DiscordError, "history unavailable"):
                help_cli.scan(
                    self.forum,
                    help_cli.parser().parse_args(["scan", "--thread", THREAD]),
                )

    def test_minimum_history_and_thread_token_budgets_report_envelope_overhead(self):
        args = help_cli.parser().parse_args([
            "scan", "--history-tokens", "768", "--thread-tokens", "768",
        ])

        with patch.object(self.forum, "view") as view:
            with self.assertRaisesRegex(
                help_cli.DiscordError,
                r"History budget too small to inspect one thread; need at least \d+ tokens "
                r"\(includes the scan envelope and 768-token thread reserve\)\.",
            ):
                help_cli.scan(self.forum, args)

        view.assert_not_called()

    def test_scan_budget_boundary_accounts_for_final_inspected_count_and_cursor(self):
        thread_ids = [str(int(THREAD) + offset) for offset in range(10)]
        threads = [make_thread(thread_id=thread_id) for thread_id in thread_ids]
        order_token = hashlib.sha256(
            help_cli.encode(thread_ids).encode("utf-8")
        ).hexdigest()
        expected_result = {
            "config": help_cli._build_scan_config_header(
                None,
                help_cli.parser().parse_args([
                    "scan", "--limit", "10", "--history-tokens", "1700",
                    "--thread-tokens", "1700",
                ]),
            ),
            "available_tags": [tag["name"] for tag in self.forum.available_tags],
            "threads": [
                {"thread_id": thread_id, "text": ""}
                for thread_id in thread_ids[:-1]
            ] + [{"thread_id": thread_ids[-1], "text": ""}],
            "next_offset": None,
            "inspected": 10,
            "order_token": order_token,
            "errors": [],
        }
        self.assertLess(help_cli.size(expected_result), 1700)
        budgets = []

        def view(thread, budget):
            budgets.append(budget)
            row = {"thread_id": thread["id"], "text": ""}
            if thread["id"] == thread_ids[-1]:
                # Fill the final row to exactly the budget that a real view may use.
                row["text"] = "x" * (budget - 1 - help_cli.size(row))
                self.assertEqual(help_cli.size(row) + 1, budget)
            return row

        with patch.object(self.forum, "queue", return_value=threads), patch.object(
            self.forum, "view", side_effect=view
        ):
            result = help_cli.scan(
                self.forum,
                help_cli.parser().parse_args([
                    "scan", "--limit", "10", "--history-tokens", "1700",
                    "--thread-tokens", "1700",
                ]),
            )

        self.assertEqual(result["inspected"], 10)
        self.assertIsNone(result["next_offset"])
        self.assertEqual(len(budgets), 10)
        self.assertLess(budgets[-1], budgets[0])
        self.assertTrue(result["threads"][-1]["text"])
        self.assertLessEqual(help_cli.size(result) + 1, 1700)

    def test_ignored_bot_and_webhook_arrivals_after_scan_do_not_block_reply(self):
        self.discord.thread["last_message_id"] = THREAD
        view = self.forum.view(self.discord.thread, 3500)
        other_bot = make_message(str(int(NEXT_MESSAGE) + 1), "Other bot message.", OTHER_BOT)
        webhook = make_message(str(int(NEXT_MESSAGE) + 2), "Webhook message.")
        webhook["webhook_id"] = "100000000000000007"
        self.discord.messages.extend([other_bot, webhook])
        self.discord.thread["last_message_id"] = webhook["id"]

        posted = self.forum.reply(THREAD, view["reply_to"], view["snapshot"], "Select four distinct moves.")

        self.assertIn(NEXT_MESSAGE, posted["posted"])
        self.assertEqual(len(self.discord.posts), 1)

    def test_human_arrival_after_scan_still_blocks_reply_and_close(self):
        view = self.forum.view(self.discord.thread, 3500)
        self.discord.messages.append(make_message(
            str(int(NEXT_MESSAGE) + 1), "It still fails.", HUMAN_TWO
        ))

        with self.assertRaisesRegex(help_cli.DiscordError, "changed or already has"):
            self.forum.reply(THREAD, view["reply_to"], view["snapshot"], "Select four.")
        with self.assertRaisesRegex(help_cli.DiscordError, "The thread changed"):
            self.forum.close(THREAD, view["snapshot"])

        self.assertEqual(self.discord.posts, [])
        self.assertEqual(self.discord.patches, [])

    def test_allow_followup_permits_one_correction_after_the_bots_own_reply(self):
        self.discord.messages.append(make_message(NEXT_MESSAGE, "Select three moves.", BOT))
        view = self.forum.view(self.discord.thread, 3500)
        self.assertIsNone(view["reply_to"])

        with self.assertRaisesRegex(help_cli.DiscordError, "already has a bot reply"):
            self.forum.reply(THREAD, THREAD, view["snapshot"], "Correction: select four.")
        self.assertEqual(self.discord.posts, [])

        self.forum.reply(
            THREAD, THREAD, view["snapshot"], "Correction: select four.", allow_followup=True
        )

        self.assertEqual(len(self.discord.posts), 1)
        self.assertLessEqual(len(self.discord.posts[0]["nonce"]), 25)
        with self.assertRaisesRegex(help_cli.DiscordError, "changed"):
            self.forum.reply(
                THREAD, THREAD, view["snapshot"], "Correction: select four.", allow_followup=True
            )

    def test_reply_cli_accepts_ping_message_id(self):
        args = help_cli.parser().parse_args([
            "reply", "--thread", THREAD, "--message", NEXT_MESSAGE,
            "--snapshot", "snapshot", "--ping", THREAD,
        ])

        self.assertEqual(args.command, "reply")
        ping_argument = vars(args).get("ping", vars(args).get("ping_message_id"))
        self.assertEqual(ping_argument, THREAD)

    def test_ping_selects_recent_author_and_limits_mentions(self):
        later_id = str(int(NEXT_MESSAGE) + 1)
        self.discord.messages.append(make_message(
            later_id, "I have a separate question.", HUMAN_TWO
        ))
        view = self.forum.view(self.discord.thread, 3500)
        content = (
            "@everyone @here <@&100000000000000099> "
            f"<@{HUMAN_TWO}>\nSelect four distinct moves."
        )

        self.forum.reply(
            THREAD, view["reply_to"], view["snapshot"], content,
            ping_message_id=THREAD,
        )

        self.assertEqual(view["reply_to"], later_id)
        self.assertEqual(
            self.discord.posts[0]["content"], f"<@{HUMAN}>\n{content}"
        )
        self.assertEqual(
            self.discord.posts[0]["allowed_mentions"],
            {"users": [HUMAN], "replied_user": False},
        )

    def test_ping_multipart_reply_mentions_only_in_first_part(self):
        view = self.forum.view(self.discord.thread, 3500)
        content = "word " * 600

        self.forum.reply(
            THREAD, view["reply_to"], view["snapshot"], content,
            ping_message_id=THREAD,
        )

        posts = self.discord.posts
        self.assertGreater(len(posts), 1)
        self.assertEqual(
            "".join(post["content"] for post in posts),
            f"<@{HUMAN}>\n{content}",
        )
        self.assertEqual(
            posts[0]["allowed_mentions"],
            {"users": [HUMAN], "replied_user": False},
        )
        for post in posts[1:]:
            with self.subTest(nonce=post["nonce"]):
                self.assertEqual(
                    post["allowed_mentions"], {"parse": [], "replied_user": False}
                )
                self.assertNotIn(f"<@{HUMAN}>", post["content"])

    def test_ping_rejects_unknown_or_ineligible_messages_before_posting(self):
        latest_id = str(int(NEXT_MESSAGE) + 10)
        unknown_id = str(int(NEXT_MESSAGE) + 99)

        bot_message = make_message(
            str(int(NEXT_MESSAGE) + 1), "A bot message.", BOT
        )
        webhook_message = make_message(
            str(int(NEXT_MESSAGE) + 2), "A webhook message."
        )
        webhook_message["webhook_id"] = "100000000000000007"
        system_message = make_message(
            str(int(NEXT_MESSAGE) + 3), "A system message."
        )
        system_message["type"] = 7
        other_channel_message = make_message(
            str(int(NEXT_MESSAGE) + 4), "A message from another channel.",
            channel_id="100000000000000099",
        )
        ineligible_messages = [
            ("bot", bot_message),
            ("webhook", webhook_message),
            ("system", system_message),
            ("other channel", other_channel_message),
        ]

        cases = [("unknown", [self.discord.starter], unknown_id)]
        cases.extend(
            (label, [self.discord.starter, message], message["id"])
            for label, message in ineligible_messages
        )
        for label, messages, ping_message_id in cases:
            with self.subTest(target=label):
                self.discord.messages = [
                    *messages,
                    make_message(latest_id, "The current question."),
                ]
                self.discord.posts.clear()
                self.discord.post_attempts.clear()
                view = self.forum.view(self.discord.thread, 3500)

                with self.assertRaises(help_cli.DiscordError):
                    self.forum.reply(
                        THREAD, view["reply_to"], view["snapshot"], "Select four moves.",
                        ping_message_id=ping_message_id,
                    )

                self.assertEqual(self.discord.posts, [])
                self.assertEqual(self.discord.post_attempts, [])

    def test_full_page_of_ignored_messages_does_not_make_starter_a_candidate(self):
        view = self.forum.view(self.discord.thread, 3500)
        self.discord.messages.extend(
            make_message(str(int(THREAD) + offset), "Other bot update.", OTHER_BOT)
            for offset in range(1, help_cli.MESSAGE_LIMIT + 1)
        )
        self.assertIsNone(self.forum.view(self.discord.thread, 3500)["reply_to"])
        with self.assertRaisesRegex(help_cli.DiscordError, "changed or already has"):
            self.forum.reply(THREAD, view["reply_to"], view["snapshot"], "Select four moves.")

        self.discord.messages = [self.discord.starter]
        for offset in range(1, help_cli.MESSAGE_LIMIT + 1):
            message = make_message(str(int(THREAD) + offset), "", HUMAN)
            message["type"] = 7
            self.discord.messages.append(message)
        self.assertIsNone(self.forum.view(self.discord.thread, 3500)["reply_to"])

    def test_default_queue_combines_active_and_archived_threads_by_resolved_state(self):
        active_resolved = make_thread(
            thread_id="100000000000000013",
            applied_tags=[RESOLVED_TAG_ID],
        )
        foreign_active = make_thread(
            thread_id="100000000000000014",
            parent_id="100000000000000099",
        )
        archived_unresolved = make_thread(
            thread_id="100000000000000015",
            thread_metadata={
                "archived": True,
                "locked": False,
                "archive_timestamp": "2026-12-01T00:00:02.000000+00:00",
            },
        )
        archived_resolved = make_thread(
            thread_id="100000000000000016",
            applied_tags=[RESOLVED_TAG_ID],
            thread_metadata={
                "archived": True,
                "locked": False,
                "archive_timestamp": "2026-12-01T00:00:03.000000+00:00",
            },
        )
        archived_solved = make_thread(
            thread_id="100000000000000017",
            applied_tags=[SOLVED_TAG_ID],
            thread_metadata={
                "archived": True,
                "locked": False,
                "archive_timestamp": "2026-12-01T00:00:04.000000+00:00",
            },
        )
        self.discord.active_threads = [self.discord.thread, active_resolved, foreign_active]
        archived_duplicate = make_thread(
            thread_id=active_resolved["id"],
            applied_tags=[RESOLVED_TAG_ID],
            thread_metadata={
                "archived": True,
                "locked": False,
                "archive_timestamp": "2026-12-01T00:00:05.000000+00:00",
            },
        )
        self.discord.archived_threads = [
            archived_unresolved,
            archived_resolved,
            archived_solved,
            archived_duplicate,
        ]

        queued = self.forum.queue()
        queued_ids = {thread["id"] for thread in queued}

        self.assertEqual(
            queued_ids,
            {
                THREAD,
                active_resolved["id"],
                archived_unresolved["id"],
                archived_solved["id"],
            },
        )
        self.assertEqual(len(queued), len(queued_ids))
        self.assertNotIn(archived_resolved["id"], queued_ids)
        self.assertNotIn(foreign_active["id"], queued_ids)

    def test_queue_uses_the_newer_record_when_a_post_is_in_both_lists(self):
        def record(archived, second, tags=()):
            return make_thread(
                applied_tags=list(tags),
                thread_metadata={
                    "archived": archived,
                    "locked": False,
                    "archive_timestamp": f"2026-12-01T00:00:0{second}.000000+00:00",
                },
            )

        # The post was resolved and archived between the two requests.
        self.discord.active_threads = [record(False, 1, [QUESTION_TAG_ID])]
        self.discord.archived_threads = [record(True, 2, [RESOLVED_TAG_ID])]
        self.assertEqual(self.forum.queue(), [])
        self.assertEqual(self.forum.queue(tag="Question"), [])
        self.assertTrue(self.forum.is_archived(self.forum.queue(tag="Resolved")[0]))

        # An older archive record must not hide a post that was reopened.
        self.discord.active_threads = [record(False, 3, [RESOLVED_TAG_ID])]
        queued = self.forum.queue()
        self.assertEqual([thread["id"] for thread in queued], [THREAD])
        self.assertFalse(self.forum.is_archived(queued[0]))

    def test_archived_queue_paginates_in_pages_of_100_using_archive_timestamp(self):
        self.discord.active_threads = []
        self.discord.archived_threads = [
            make_thread(
                thread_id=str(100000000000020000 + index),
                thread_metadata={
                    "archived": True,
                    "locked": False,
                    "archive_timestamp": (
                        f"2026-12-01T00:{index // 60:02d}:{index % 60:02d}.000000+00:00"
                    ),
                },
            )
            for index in range(101)
        ]

        queued = self.forum.queue()
        archive_calls = [
            call for call in self.discord.request_calls
            if call["path"] == f"/channels/{FORUM_ID}/threads/archived/public"
        ]
        first_page = sorted(
            self.discord.archived_threads,
            key=lambda thread: thread["thread_metadata"]["archive_timestamp"],
            reverse=True,
        )

        self.assertEqual(len(queued), 101)
        self.assertEqual(len(archive_calls), 2)
        self.assertEqual(archive_calls[0]["query"]["limit"], 100)
        self.assertEqual(archive_calls[1]["query"]["limit"], 100)
        self.assertEqual(
            archive_calls[1]["query"]["before"],
            first_page[99]["thread_metadata"]["archive_timestamp"],
        )

    def test_explicit_tag_scan_includes_matching_completed_threads(self):
        active_resolved = make_thread(
            thread_id="100000000000000001",
            applied_tags=[RESOLVED_TAG_ID],
        )
        archived_resolved = self.discord.thread
        archived_resolved["applied_tags"] = [RESOLVED_TAG_ID]
        archived_resolved["thread_metadata"] = {
            "archived": True,
            "locked": False,
            "archive_timestamp": "2026-12-01T00:00:10.000000+00:00",
        }
        self.discord.active_threads = [active_resolved]
        self.discord.archived_threads = [archived_resolved]

        default_queue_ids = {thread["id"] for thread in self.forum.queue()}
        self.assertNotIn(archived_resolved["id"], default_queue_ids)

        real_view = self.forum.view

        def view(thread, _budget):
            if thread["id"] == archived_resolved["id"]:
                return real_view(thread, _budget)
            return {"thread_id": thread["id"]}

        args = help_cli.parser().parse_args(["scan", "--tag", "Resolved", "--limit", "3"])
        with patch.object(self.forum, "view", side_effect=view):
            result = help_cli.scan(self.forum, args)

        self.assertEqual(
            [thread["thread_id"] for thread in result["threads"]],
            [archived_resolved["id"], active_resolved["id"]],
        )
        archived_row = result["threads"][0]
        self.assertEqual(archived_row["reply_to"], archived_resolved["id"])

        self.forum.reply(
            archived_resolved["id"],
            archived_row["reply_to"],
            archived_row["snapshot"],
            "Choose four distinct moves.",
        )
        self.assertEqual(self.discord.posts[0]["content"], "Choose four distinct moves.")

        # Discord unarchives a post when a human adds another message; model the
        # resulting active-thread metadata while retaining its Resolved tag.
        human_reply_id = str(int(NEXT_MESSAGE) + 10)
        self.discord.messages.append(make_message(human_reply_id, "I have another question."))
        archived_resolved["thread_metadata"]["archived"] = False
        archived_resolved["last_message_id"] = human_reply_id
        self.discord.active_threads = [active_resolved, archived_resolved]
        self.discord.archived_threads = []

        reactivated_queue_ids = {thread["id"] for thread in self.forum.queue()}
        self.assertIn(archived_resolved["id"], reactivated_queue_ids)
        self.assertEqual(archived_resolved["applied_tags"], [RESOLVED_TAG_ID])

    def test_explicit_thread_scan_exposes_closed_locked_resolution_metadata(self):
        self.discord.thread["thread_metadata"] = {
            "archived": True,
            "locked": True,
            "archive_timestamp": "2026-12-01T00:00:20.000000+00:00",
        }
        self.discord.thread["applied_tags"] = [RESOLVED_TAG_ID, QUESTION_TAG_ID]

        result = help_cli.scan(
            self.forum,
            help_cli.parser().parse_args(["scan", "--thread", THREAD]),
        )

        row = result["threads"][0]
        self.assertTrue(row["archived"])
        self.assertTrue(row["locked"])
        self.assertTrue(row["resolved"])
        self.assertEqual(row["tags"], ["Resolved", "Question"])
        self.assertIsNone(row["reply_to"])

    def test_tag_adds_an_existing_tag_and_preserves_other_tags_in_one_patch(self):
        self.discord.thread["applied_tags"] = [QUESTION_TAG_ID]
        view = self.forum.view(self.discord.thread, 3500)

        result = self.forum.tag(THREAD, view["snapshot"], "Bug report")

        self.assertEqual(
            result,
            {"thread_id": THREAD, "tagged": "Bug report", "already_present": False},
        )
        self.assertEqual(len(self.discord.patches), 1)
        self.assertEqual(self.discord.patches[0]["thread_id"], THREAD)
        self.assertEqual(
            self.discord.patches[0]["body"],
            {"applied_tags": [QUESTION_TAG_ID, BUG_TAG_ID]},
        )
        self.assertEqual(self.discord.thread["applied_tags"], [QUESTION_TAG_ID, BUG_TAG_ID])
        self.assertEqual(self.discord.posts, [])

    def test_bulk_tag_replaces_multiple_tags_at_capacity_and_preserves_tag_order(self):
        self.discord.thread["applied_tags"] = [QUESTION_TAG_ID, BUG_TAG_ID, "4", "5", "6"]
        view = self.forum.view(self.discord.thread, 3500)

        result = self.forum.tag(
            THREAD,
            view["snapshot"],
            add=("Resolved", "Solved", "Resolved"),
            remove=("Bug report", "Account", "Account"),
        )

        expected_tag_ids = [QUESTION_TAG_ID, "5", "6", RESOLVED_TAG_ID, SOLVED_TAG_ID]
        expected_tag_names = ["Question", "Installation", "Gameplay", "Resolved", "Solved"]
        self.assertEqual(len(self.discord.patches), 1)
        self.assertEqual(
            self.discord.patches[0],
            {"thread_id": THREAD, "body": {"applied_tags": expected_tag_ids}},
        )
        self.assertEqual(self.discord.thread["applied_tags"], expected_tag_ids)
        self.assertEqual(result["thread_id"], THREAD)
        self.assertEqual(set(result["added"]), {"Resolved", "Solved"})
        self.assertEqual(len(result["added"]), 2)
        self.assertEqual(set(result["removed"]), {"Bug report", "Account"})
        self.assertEqual(len(result["removed"]), 2)
        self.assertEqual(result["tags"], expected_tag_names)
        self.assertEqual(self.discord.posts, [])

    def test_bulk_tag_rejects_empty_overlap_and_unknown_names_without_patching(self):
        view = self.forum.view(self.discord.thread, 3500)
        invalid_changes = (
            {},
            {"add": ("Question", "Resolved"), "remove": ("Question",)},
            {"add": ("Resolved",), "remove": ("Not a forum tag",)},
        )
        for change in invalid_changes:
            with self.subTest(change=change), self.assertRaises(help_cli.DiscordError):
                self.forum.tag(THREAD, view["snapshot"], **change)

        self.assertEqual(self.discord.patches, [])
        self.assertEqual(self.discord.thread.get("applied_tags", []), [])
        self.assertEqual(self.discord.posts, [])

    def test_bulk_tag_idempotent_add_and_remove_does_not_patch(self):
        self.discord.thread["applied_tags"] = [QUESTION_TAG_ID]
        view = self.forum.view(self.discord.thread, 3500)

        result = self.forum.tag(
            THREAD,
            view["snapshot"],
            add=("Question",),
            remove=("Bug report",),
        )

        self.assertEqual(result["thread_id"], THREAD)
        self.assertEqual(result["added"], [])
        self.assertEqual(result["removed"], [])
        self.assertEqual(result["tags"], ["Question"])
        self.assertEqual(self.discord.patches, [])
        self.assertEqual(self.discord.thread["applied_tags"], [QUESTION_TAG_ID])
        self.assertEqual(self.discord.posts, [])

    def test_bulk_tag_can_remove_last_tag_when_patch_response_omits_empty_tags(self):
        self.discord.thread["applied_tags"] = [QUESTION_TAG_ID]
        self.discord.omit_applied_tags_on_patch_response = True
        view = self.forum.view(self.discord.thread, 3500)

        result = self.forum.tag(THREAD, view["snapshot"], remove=("Question",))

        self.assertEqual(
            self.discord.patches,
            [{"thread_id": THREAD, "body": {"applied_tags": []}}],
        )
        self.assertEqual(self.discord.thread["applied_tags"], [])
        self.assertEqual(result["added"], [])
        self.assertEqual(result["removed"], ["Question"])
        self.assertEqual(result["tags"], [])
        self.assertEqual(self.discord.posts, [])

    def test_tag_archived_thread_reopens_then_restores_archive_state(self):
        self.discord.thread["applied_tags"] = [QUESTION_TAG_ID]
        self.discord.thread["thread_metadata"]["archived"] = True
        view = self.forum.view(self.discord.thread, 3500)

        self.forum.tag(THREAD, view["snapshot"], "Bug report")

        self.assertEqual(
            [patch["body"] for patch in self.discord.patches],
            [
                {"archived": False},
                {
                    "applied_tags": [QUESTION_TAG_ID, BUG_TAG_ID],
                    "archived": True,
                },
            ],
        )
        self.assertTrue(self.discord.thread["thread_metadata"]["archived"])
        self.assertEqual(self.discord.thread["applied_tags"], [QUESTION_TAG_ID, BUG_TAG_ID])
        self.assertEqual(self.discord.posts, [])

    def test_tag_rejects_unknown_tag_and_fifth_tag_limit_without_patching(self):
        view = self.forum.view(self.discord.thread, 3500)
        with self.assertRaises(help_cli.DiscordError):
            self.forum.tag(THREAD, view["snapshot"], "Not a forum tag")
        self.assertEqual(self.discord.patches, [])

        self.discord.thread["applied_tags"] = [QUESTION_TAG_ID, BUG_TAG_ID, "4", "5", "6"]
        full_view = self.forum.view(self.discord.thread, 3500)
        with self.assertRaisesRegex(help_cli.DiscordError, "five"):
            self.forum.tag(THREAD, full_view["snapshot"], "Resolved")
        self.assertEqual(self.discord.patches, [])
        self.assertEqual(self.discord.posts, [])

    def test_close_adds_resolved_and_archives_once_while_preserving_existing_tags(self):
        self.discord.thread["applied_tags"] = [QUESTION_TAG_ID, BUG_TAG_ID]
        self.discord.thread["thread_metadata"]["locked"] = True
        view = self.forum.view(self.discord.thread, 3500)

        self.forum.close(THREAD, view["snapshot"])

        self.assertEqual(len(self.discord.patches), 1)
        self.assertEqual(
            self.discord.patches[0],
            {
                "thread_id": THREAD,
                "body": {
                    "applied_tags": [QUESTION_TAG_ID, BUG_TAG_ID, RESOLVED_TAG_ID],
                    "archived": True,
                },
            },
        )
        self.assertTrue(self.discord.thread["thread_metadata"]["archived"])
        self.assertTrue(self.discord.thread["thread_metadata"]["locked"])
        self.assertEqual(
            self.discord.thread["applied_tags"],
            [QUESTION_TAG_ID, BUG_TAG_ID, RESOLVED_TAG_ID],
        )
        self.assertEqual(self.discord.posts, [])

    def test_close_archived_thread_reopens_checks_freshness_then_closes_with_resolved(self):
        self.discord.thread["applied_tags"] = [QUESTION_TAG_ID]
        self.discord.thread["thread_metadata"]["archived"] = True
        view = self.forum.view(self.discord.thread, 3500)

        self.forum.close(THREAD, view["snapshot"])

        self.assertEqual(
            [patch["body"] for patch in self.discord.patches],
            [
                {"archived": False},
                {
                    "applied_tags": [QUESTION_TAG_ID, RESOLVED_TAG_ID],
                    "archived": True,
                },
            ],
        )
        self.assertTrue(self.discord.thread["thread_metadata"]["archived"])
        self.assertEqual(
            self.discord.thread["applied_tags"],
            [QUESTION_TAG_ID, RESOLVED_TAG_ID],
        )
        self.assertEqual(self.discord.posts, [])

    def test_close_archived_thread_accepts_reordered_tags_after_reopen(self):
        self.discord.thread["applied_tags"] = [QUESTION_TAG_ID, BUG_TAG_ID]
        self.discord.thread["thread_metadata"]["archived"] = True
        snapshot = self.forum.view(self.discord.thread, 3500)["snapshot"]
        self.discord.on_reopen = lambda: self.discord.thread.update(
            applied_tags=[BUG_TAG_ID, QUESTION_TAG_ID]
        )

        result = self.forum.close(THREAD, snapshot)

        self.assertTrue(result["closed"])
        self.assertTrue(self.discord.thread["thread_metadata"]["archived"])
        self.assertEqual(
            self.discord.patches[-1]["body"]["applied_tags"],
            [QUESTION_TAG_ID, BUG_TAG_ID, RESOLVED_TAG_ID],
        )

    def test_failed_close_rearchives_when_discord_reorders_tags(self):
        self.discord.thread["applied_tags"] = [QUESTION_TAG_ID, BUG_TAG_ID]
        self.discord.thread["thread_metadata"]["archived"] = True
        snapshot = self.forum.view(self.discord.thread, 3500)["snapshot"]
        self.discord.fail_patch_at = 2
        self.discord.on_patch_failure = lambda: self.discord.thread.update(
            applied_tags=[BUG_TAG_ID, QUESTION_TAG_ID]
        )

        with self.assertRaisesRegex(help_cli.DiscordError, "re-archived without changing its tags"):
            self.forum.close(THREAD, snapshot)

        self.assertTrue(self.discord.thread["thread_metadata"]["archived"])

    def test_close_leaves_archived_thread_open_if_activity_arrives_during_reopen(self):
        self.discord.thread["applied_tags"] = [QUESTION_TAG_ID]
        self.discord.thread["thread_metadata"]["archived"] = True
        view = self.forum.view(self.discord.thread, 3500)

        def add_question_after_reopen():
            self.discord.messages.append(make_message(NEXT_MESSAGE, "I have another question."))
            self.discord.thread["last_message_id"] = NEXT_MESSAGE

        self.discord.on_reopen = add_question_after_reopen
        with self.assertRaisesRegex(help_cli.DiscordError, "changed|activity|rescan"):
            self.forum.close(THREAD, view["snapshot"])

        self.assertEqual(
            [patch["body"] for patch in self.discord.patches],
            [{"archived": False}],
        )
        self.assertFalse(self.discord.thread["thread_metadata"]["archived"])
        self.assertEqual(self.discord.thread["applied_tags"], [QUESTION_TAG_ID])
        self.assertEqual(self.discord.posts, [])

    def test_archived_close_failure_rearchives_only_when_fresh_snapshot_is_unchanged(self):
        self.discord.thread["applied_tags"] = [QUESTION_TAG_ID]
        self.discord.thread["thread_metadata"]["archived"] = True
        self.discord.fail_patch_at = 2
        view = self.forum.view(self.discord.thread, 3500)

        with self.assertRaises(help_cli.DiscordError):
            self.forum.close(THREAD, view["snapshot"])

        self.assertEqual(
            [patch["body"] for patch in self.discord.patches],
            [
                {"archived": False},
                {
                    "applied_tags": [QUESTION_TAG_ID, RESOLVED_TAG_ID],
                    "archived": True,
                },
                {"archived": True},
            ],
        )
        self.assertTrue(self.discord.thread["thread_metadata"]["archived"])
        self.assertEqual(self.discord.thread["applied_tags"], [QUESTION_TAG_ID])
        self.assertEqual(self.discord.posts, [])

    def test_archived_close_does_not_rearchive_after_activity_on_failed_final_patch(self):
        self.discord.thread["applied_tags"] = [QUESTION_TAG_ID]
        self.discord.thread["thread_metadata"]["archived"] = True
        self.discord.fail_patch_at = 2
        view = self.forum.view(self.discord.thread, 3500)

        def add_question_after_failed_close():
            self.discord.messages.append(make_message(NEXT_MESSAGE, "Can someone also help with this?"))
            self.discord.thread["last_message_id"] = NEXT_MESSAGE

        self.discord.on_patch_failure = add_question_after_failed_close
        with self.assertRaises(help_cli.DiscordError):
            self.forum.close(THREAD, view["snapshot"])

        self.assertEqual(
            [patch["body"] for patch in self.discord.patches],
            [
                {"archived": False},
                {
                    "applied_tags": [QUESTION_TAG_ID, RESOLVED_TAG_ID],
                    "archived": True,
                },
            ],
        )
        self.assertFalse(self.discord.thread["thread_metadata"]["archived"])
        self.assertEqual(self.discord.thread["applied_tags"], [QUESTION_TAG_ID])
        self.assertEqual(self.discord.posts, [])

    def test_tag_rejects_stale_snapshot_and_foreign_thread_without_patching(self):
        view = self.forum.view(self.discord.thread, 3500)
        self.discord.thread["applied_tags"] = [QUESTION_TAG_ID]

        with self.assertRaisesRegex(help_cli.DiscordError, "changed|rescan|snapshot"):
            self.forum.tag(THREAD, view["snapshot"], "Bug report")

        self.discord.threads[FOREIGN_THREAD] = make_thread(
            thread_id=FOREIGN_THREAD,
            parent_id="100000000000000099",
        )
        with self.assertRaises(help_cli.DiscordError):
            self.forum.tag(FOREIGN_THREAD, view["snapshot"], "Bug report")

        self.assertEqual(self.discord.patches, [])
        self.assertEqual(self.discord.posts, [])

    def test_tag_and_close_cli_accept_explicit_snapshots(self):
        tag_args = help_cli.parser().parse_args([
            "tag", "--thread", THREAD, "--snapshot", "snapshot", "--tag", "Question",
        ])
        close_args = help_cli.parser().parse_args([
            "close", "--thread", THREAD, "--snapshot", "snapshot",
        ])

        self.assertEqual((tag_args.command, tag_args.thread, tag_args.tag), ("tag", THREAD, "Question"))
        self.assertEqual((close_args.command, close_args.thread), ("close", THREAD))

    def test_bulk_tag_cli_accepts_repeated_add_remove_and_legacy_tag(self):
        args = help_cli.parser().parse_args([
            "tag", "--thread", THREAD, "--snapshot", "snapshot",
            "--add", "Resolved", "--add", "Solved",
            "--remove", "Question", "--remove", "Bug report",
            "--tag", "Account",
        ])

        self.assertEqual(args.command, "tag")
        self.assertEqual(args.add, ["Resolved", "Solved"])
        self.assertEqual(args.remove, ["Question", "Bug report"])
        self.assertEqual(args.tag, "Account")

    def test_plain_replies_do_not_reference_the_question_and_are_not_duplicated(self):
        view = self.forum.view(self.discord.thread, 3500)
        posted = self.forum.reply(THREAD, view["reply_to"], view["snapshot"], "Select four distinct moves.")
        first_url = f"https://discord.com/channels/{GUILD}/{THREAD}/{NEXT_MESSAGE}"
        self.assertEqual(posted, {"posted": first_url})
        post = self.discord.posts[0]
        self.assertNotIn("message_reference", post)
        self.assertEqual(post["allowed_mentions"], {"parse": [], "replied_user": False})
        self.assertEqual(post["nonce"], view["reply_to"])
        self.assertTrue(post["enforce_nonce"])
        self.assertIsNone(self.forum.view(self.discord.thread, 3500)["reply_to"])
        with self.assertRaisesRegex(help_cli.DiscordError, "changed or already has"):
            self.forum.reply(THREAD, view["reply_to"], view["snapshot"], "Select four.")
        self.assertEqual(len(self.discord.posts), 1)

    def test_single_part_nonce_reused_for_different_content_requires_rescanning(self):
        view = self.forum.view(self.discord.thread, 3500)
        self.discord.post_content_override = "A different existing draft."

        with self.assertRaisesRegex(
            help_cli.DiscordError,
            "reused nonce and different content; rescan before retrying",
        ):
            self.forum.reply(
                THREAD, view["reply_to"], view["snapshot"], "Select four distinct moves."
            )

        self.assertEqual(len(self.discord.posts), 1)
        self.assertEqual(self.discord.posts[0]["nonce"], view["reply_to"])
        self.assertEqual(self.discord.messages[-1]["content"], "A different existing draft.")
        self.assertIsNone(self.forum.view(self.discord.thread, 3500)["reply_to"])
        with self.assertRaisesRegex(help_cli.DiscordError, "changed or already has"):
            self.forum.reply(
                THREAD, view["reply_to"], view["snapshot"], "Select four distinct moves."
            )
        self.assertEqual(len(self.discord.posts), 1)

    def test_split_prefers_paragraph_boundaries_and_reconstructs_exactly(self):
        first_paragraph = "alpha " * 300
        second_paragraph = "beta " * 100
        content = first_paragraph + "\n\n" + second_paragraph

        parts = help_cli.split_reply_content(content)

        self.assertEqual(len(parts), 2)
        self.assertEqual(parts, [first_paragraph + "\n\n", second_paragraph])
        self.assertEqual("".join(parts), content)
        self.assertTrue(all(utf16_units(part) <= 2000 for part in parts))

    def test_split_prefers_line_boundaries_and_reconstructs_exactly(self):
        first_line = "a" * 1900
        second_line = "b" * 300
        content = first_line + "\n" + second_line

        parts = help_cli.split_reply_content(content)

        self.assertEqual(parts, [first_line + "\n", second_line])
        self.assertEqual("".join(parts), content)
        self.assertTrue(all(utf16_units(part) <= 2000 for part in parts))

    def test_split_prefers_word_boundaries_and_reconstructs_exactly(self):
        content = "word " * 500

        parts = help_cli.split_reply_content(content)

        self.assertGreater(len(parts), 1)
        self.assertEqual("".join(parts), content)
        self.assertTrue(all(utf16_units(part) <= 2000 for part in parts))
        boundaries = []
        offset = 0
        for part in parts[:-1]:
            offset += len(part)
            boundaries.append(offset)
        self.assertTrue(all(
            not (content[index - 1].isalpha() and content[index].isalpha())
            for index in boundaries
        ))

    def test_split_counts_non_bmp_characters_as_two_utf16_units(self):
        content = "😀" * 1001

        parts = help_cli.split_reply_content(content)

        self.assertEqual([utf16_units(part) for part in parts], [2000, 2])
        self.assertEqual("".join(parts), content)
        self.assertTrue(all(utf16_units(part) <= 2000 for part in parts))

    def test_split_keeps_multiline_code_fences_balanced_and_reopens_them(self):
        code = "print('ankimon')\n" * 180
        content = "Example:\n```python\n" + code + "```\nDone."

        parts = help_cli.split_reply_content(content)

        self.assertGreater(len(parts), 1)
        self.assertTrue(all(utf16_units(part) <= 2000 for part in parts))
        self.assertTrue(all(part.count("```") % 2 == 0 for part in parts))
        self.assertIn("```python\n", parts[0])
        self.assertTrue(any(part.startswith("```python\n") for part in parts[1:]))
        self.assertTrue(parts[-1].endswith("```\nDone."))

    def test_split_keeps_long_fence_boundary_case_in_four_safely_fenced_parts(self):
        content = "```\n" + "a" * 1975 + "\n" + "b" * 5991 + "\n```"

        parts = help_cli.split_reply_content(content)

        self.assertEqual(len(parts), 4)
        self.assertTrue(all(utf16_units(part) <= 2000 for part in parts))
        self.assertTrue(all(part.count("```") == 2 for part in parts))
        self.assertTrue(all(part.startswith("```\n") for part in parts))
        self.assertTrue(all(part.endswith("```") for part in parts))

    def test_split_keeps_link_intact_after_an_unmatched_bracket(self):
        link = "[guide](https://example.com/some/path)"
        content = "[" + "a" * 1989 + link + " tail " + "z" * 50

        parts = help_cli.split_reply_content(content)

        self.assertEqual("".join(parts), content)
        self.assertTrue(any(link in part for part in parts))

    def test_split_treats_link_syntax_in_fenced_code_as_literal(self):
        line = "[x](" + "a" * 1990 + ")"

        parts = help_cli.split_reply_content(f"```\n{line}\n```")

        self.assertTrue(all(utf16_units(part) <= 2000 for part in parts))
        self.assertTrue(all(part.startswith("```\n") and part.endswith("\n```") for part in parts))
        self.assertEqual("".join(part[4:-4] for part in parts), line)

        # Prose links next to a fence are still protected.
        link = "[guide](https://example.com/" + "b" * 60 + ")"
        parts = help_cli.split_reply_content("```\n[x](\n```\n" + "c" * 1950 + link)
        self.assertTrue(any(link in part for part in parts))

    def test_split_never_turns_literal_backticks_into_fence_markers(self):
        cases = {
            "backticks at the start of a continuation": (
                "```\n" + "a" * 1992 + "```\nnext code line\n```", "next code line"
            ),
            "backticks at the end of a part": (
                "```\n" + "a" * 1987 + "\n```not a closer\nnext code line\n```", "next code line"
            ),
        }
        for label, (content, code_line) in cases.items():
            with self.subTest(label):
                for part in help_cli.split_reply_content(content):
                    self.assertLessEqual(utf16_units(part), 2000)
                    states, _markers = help_cli._fence_layout(part)
                    self.assertIsNone(states[-1])
                    if code_line in part:
                        self.assertIsNotNone(states[part.index(code_line)])

    def test_first_ping_post_contains_code_rather_than_an_empty_fence(self):
        mention = f"<@{HUMAN}>\n"

        parts = help_cli.split_reply_content(
            "```python\n" + "a" * 1975 + "\n```", first_prefix=mention
        )

        self.assertTrue(parts[0].startswith(mention + "```python\na"))
        self.assertTrue(all(utf16_units(part) <= 2000 for part in parts))
        self.assertEqual(sum(part.count("a") for part in parts), 1975)

    def test_multipart_reply_preserves_text_nonces_and_duplicate_guard(self):
        view = self.forum.view(self.discord.thread, 3500)
        content = "word " * 600

        posted = self.forum.reply(THREAD, view["reply_to"], view["snapshot"], content)

        parts = [post["content"] for post in self.discord.posts]
        urls = [
            f"https://discord.com/channels/{GUILD}/{THREAD}/{int(NEXT_MESSAGE) + index}"
            for index in range(len(parts))
        ]
        self.assertGreater(len(parts), 1)
        self.assertEqual("".join(parts), content)
        self.assertTrue(all(utf16_units(part) <= 2000 for part in parts))
        self.assertEqual(posted, {"posted": urls[0], "posted_parts": urls})
        self.assertEqual(
            [post["nonce"] for post in self.discord.posts],
            [view["reply_to"]] + [f"{view['reply_to']}-{i}" for i in range(1, len(parts))],
        )
        for post in self.discord.posts:
            self.assertNotIn("message_reference", post)
            self.assertEqual(post["allowed_mentions"], {"parse": [], "replied_user": False})
            self.assertTrue(post["enforce_nonce"])

        self.assertIsNone(self.forum.view(self.discord.thread, 3500)["reply_to"])
        with self.assertRaisesRegex(help_cli.DiscordError, "changed or already has"):
            self.forum.reply(THREAD, view["reply_to"], view["snapshot"], content)
        self.assertEqual(len(self.discord.posts), len(parts))

    def test_multipart_reply_over_four_messages_is_rejected_before_posting(self):
        view = self.forum.view(self.discord.thread, 3500)
        content = "x" * 8001

        with self.assertRaises(help_cli.DiscordError):
            self.forum.reply(THREAD, view["reply_to"], view["snapshot"], content)

        self.assertEqual(self.discord.posts, [])
        self.assertEqual(self.discord.post_attempts, [])

    def test_oversized_markdown_link_is_rejected_before_posting(self):
        view = self.forum.view(self.discord.thread, 3500)
        content = "[guide](https://example.com/" + "x" * 2048 + ")"

        with self.assertRaisesRegex(
            help_cli.DiscordError, "Markdown link is too long to keep intact"
        ):
            self.forum.reply(THREAD, view["reply_to"], view["snapshot"], content)

        self.assertEqual(self.discord.posts, [])
        self.assertEqual(self.discord.post_attempts, [])

    def test_multipart_reply_returns_confirmed_links_after_partial_failure(self):
        view = self.forum.view(self.discord.thread, 3500)
        self.discord.fail_post_at = 2
        content = "word " * 900

        result = self.forum.reply(THREAD, view["reply_to"], view["snapshot"], content)

        first_url = f"https://discord.com/channels/{GUILD}/{THREAD}/{NEXT_MESSAGE}"
        self.assertEqual(result["posted"], first_url)
        self.assertEqual(result["posted_parts"], [first_url])
        self.assertIn("simulated Discord write failure", result["delivery_error"])
        self.assertEqual(len(self.discord.posts), 1)
        self.assertEqual(len(self.discord.post_attempts), 2)
        self.assertEqual(
            [post["nonce"] for post in self.discord.post_attempts],
            [view["reply_to"], f"{view['reply_to']}-1"],
        )

    def test_multipart_reply_preserves_confirmed_part_when_second_response_is_malformed(self):
        view = self.forum.view(self.discord.thread, 3500)
        transport = help_cli.Discord("test-token")
        opened_requests = []

        def open_malformed_success_response(request, timeout):
            opened_requests.append((request, timeout))
            return BytesIO(b"{malformed")

        transport.opener = SimpleNamespace(open=open_malformed_success_response)
        fake_request = self.discord.request
        message_path = f"/channels/{THREAD}/messages"

        def route_second_post(path, *, query=None, body=None):
            if path == message_path and body is not None and len(self.discord.posts) == 1:
                return transport.request(path, query=query, body=body)
            return fake_request(path, query=query, body=body)

        self.discord.request = route_second_post
        result = self.forum.reply(THREAD, view["reply_to"], view["snapshot"], "word " * 900)

        first_url = f"https://discord.com/channels/{GUILD}/{THREAD}/{NEXT_MESSAGE}"
        self.assertEqual(result["posted"], first_url)
        self.assertEqual(result["posted_parts"], [first_url])
        self.assertIn("unreadable response", result["delivery_error"])
        self.assertEqual(len(self.discord.posts), 1)
        self.assertEqual(len(opened_requests), 1)
        request, timeout = opened_requests[0]
        self.assertEqual(request.full_url, help_cli.API + message_path)
        self.assertEqual(json.loads(request.data)["nonce"], f"{view['reply_to']}-1")
        self.assertEqual(timeout, 20)

    def test_reply_cli_reads_utf8_stdin_beyond_the_old_byte_limit(self):
        view = self.forum.view(self.discord.thread, 3500)
        content = "😀" * 2500
        encoded_content = content.encode("utf-8")
        self.assertGreater(len(encoded_content), 8001)
        fake_stdin = SimpleNamespace(buffer=BytesIO(encoded_content))
        fake_stdout_buffer = BytesIO()
        fake_stdout = SimpleNamespace(buffer=fake_stdout_buffer)
        argv = [
            "discord_help.py", "reply", "--thread", THREAD,
            "--message", view["reply_to"], "--snapshot", view["snapshot"],
        ]

        with (
            patch.object(help_cli.sys, "argv", argv),
            patch.object(help_cli.sys, "stdin", fake_stdin),
            patch.object(help_cli.sys, "stdout", fake_stdout),
            patch.object(help_cli, "Discord", return_value=self.discord),
            patch.object(help_cli, "Forum", return_value=self.forum),
            patch.object(help_cli, "load_token", return_value="test-token"),
        ):
            help_cli.main()

        self.assertEqual("".join(post["content"] for post in self.discord.posts), content)
        self.assertEqual(len(self.discord.posts), 3)
        self.assertTrue(all(utf16_units(post["content"]) <= 2000 for post in self.discord.posts))
        result = json.loads(fake_stdout_buffer.getvalue().decode("utf-8"))
        self.assertIn("posted_parts", result)

    def test_edited_messages_and_moved_threads_require_rechecking(self):
        view = self.forum.view(self.discord.thread, 3500)
        self.discord.messages[0]["content"] = "I found the answer."
        with self.assertRaisesRegex(help_cli.DiscordError, "changed"):
            self.forum.reply(THREAD, view["reply_to"], view["snapshot"], "Select four.")
        self.discord.thread["parent_id"] = "other"
        with self.assertRaisesRegex(help_cli.DiscordError, "outside the configured forum"):
            self.forum.reply(THREAD, view["reply_to"], view["snapshot"], "Select four.")
        self.assertEqual(self.discord.posts, [])


    def test_shipped_config_example_is_valid_and_local_config_is_gitignored(self):
        skill_dir = REPO_ROOT / ".agents" / "skills" / "ankimon-discord-help"
        self.assertEqual(help_cli.CONFIG_FILE, skill_dir / "config.json")
        self.assertEqual(help_cli.CONFIG_EXAMPLE_FILE, skill_dir / "config.example.json")
        self.assertNotEqual(help_cli.CONFIG_FILE.parent, help_cli.TOKEN_FILE.parent)
        self.assertTrue(help_cli.CONFIG_EXAMPLE_FILE.is_file())
        ignored = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
        self.assertIn("/.agents/skills/ankimon-discord-help/config.json", ignored)
        report = help_cli.load_config_report(help_cli.CONFIG_EXAMPLE_FILE)
        self.assertEqual(report["status"], "ok")
        self.assertFalse(report["needs_maintainer"])
        self.assertEqual(report["config"]["mode"], "dry_run")
        self.assertEqual(report["config"]["github"], {"issues": False, "draft_prs": False})
        self.assertTrue(
            all(line.startswith("-# ") for line in report["config"]["reply_footer"].split("\n"))
        )

    def test_load_config_report_handles_missing_partial_complete_and_invalid(self):
        with tempfile.TemporaryDirectory() as directory:
            missing = Path(directory) / "config.json"
            missing_report = help_cli.load_config_report(missing)
            self.assertEqual(missing_report["status"], "missing")
            self.assertFalse(missing_report["config_exists"])
            self.assertTrue(missing_report["needs_maintainer"])
            self.assertEqual(missing_report["config"]["mode"], "dry_run")
            self.assertEqual(missing_report["config"]["github"], {"issues": False, "draft_prs": False})
            self.assertEqual(
                missing_report["config"]["scan"],
                {"limit": 8, "history_tokens": 40000, "thread_tokens": 10000},
            )
            self.assertEqual(missing_report["config"]["reply_footer"], "")

            partial = Path(directory) / "partial.json"
            partial.write_text(json.dumps({"mode": "live", "github": {"issues": True}}), encoding="utf-8")
            partial_report = help_cli.load_config_report(partial)
            self.assertEqual(partial_report["status"], "partial")
            self.assertTrue(partial_report["needs_maintainer"])
            self.assertEqual(
                partial_report["missing_keys"],
                ["github.draft_prs", "scan.limit", "scan.history_tokens", "scan.thread_tokens", "reply_footer"],
            )
            self.assertEqual(partial_report["config"]["mode"], "live")
            self.assertEqual(partial_report["config"]["github"], {"issues": True, "draft_prs": False})

            complete = Path(directory) / "complete.json"
            complete.write_text(
                json.dumps({
                    "mode": "live",
                    "github": {"issues": True, "draft_prs": False},
                    "scan": {"limit": 5, "history_tokens": 9000, "thread_tokens": 2000},
                    "reply_footer": "AI-assisted reply.\n-# Line two",
                }),
                encoding="utf-8",
            )
            complete_report = help_cli.load_config_report(complete)
            self.assertEqual(complete_report["status"], "ok")
            self.assertFalse(complete_report["needs_maintainer"])
            self.assertEqual(complete_report["missing_keys"], [])
            self.assertEqual(
                complete_report["config"],
                {
                    "mode": "live",
                    "github": {"issues": True, "draft_prs": False},
                    "scan": {"limit": 5, "history_tokens": 9000, "thread_tokens": 2000},
                    "reply_footer": "-# AI-assisted reply.\n-# Line two",
                },
            )

            # Explicitly null or empty footer still counts as configured.
            disabled_footer = Path(directory) / "disabled_footer.json"
            disabled_footer.write_text(
                json.dumps({
                    "mode": "dry_run",
                    "github": {"issues": False, "draft_prs": False},
                    "scan": {"limit": 8, "history_tokens": 40000, "thread_tokens": 10000},
                    "reply_footer": None,
                }),
                encoding="utf-8",
            )
            self.assertEqual(help_cli.load_config_report(disabled_footer)["status"], "ok")

            invalid_payloads = [
                "{bad json",
                "[]",
                json.dumps({"unknown_key": True}),
                json.dumps({"mode": "auto"}),
                json.dumps({"github": "yes"}),
                json.dumps({"github": {"unknown": True}}),
                json.dumps({"github": {"issues": 1}}),
                json.dumps({"scan": []}),
                json.dumps({"scan": {"extra": 1}}),
                json.dumps({"scan": {"limit": True}}),
                json.dumps({"scan": {"limit": 0}}),
                json.dumps({"scan": {"limit": 26}}),
                json.dumps({"scan": {"history_tokens": 2000, "thread_tokens": 3000}}),
                json.dumps({"scan": {"history_tokens": 100001, "thread_tokens": 1000}}),
                json.dumps({"reply_footer": 123}),
                json.dumps({"reply_footer": "x" * 2000}),
            ]
            bad = Path(directory) / "bad.json"
            for payload in invalid_payloads:
                with self.subTest(payload=payload[:40]):
                    bad.write_text(payload, encoding="utf-8")
                    with self.assertRaises(help_cli.DiscordError):
                        help_cli.load_config(bad)

    def test_format_reply_footer_prefixes_lines_as_discord_small_text(self):
        self.assertEqual(help_cli.format_reply_footer(None), "")
        self.assertEqual(help_cli.format_reply_footer(""), "")
        self.assertEqual(help_cli.format_reply_footer("   \n-# \n"), "")
        self.assertEqual(
            help_cli.format_reply_footer("Automated reply."),
            "-# Automated reply.",
        )
        self.assertEqual(
            help_cli.format_reply_footer("-# Already small."),
            "-# Already small.",
        )
        self.assertEqual(
            help_cli.format_reply_footer("Line one\n\n-# Line two\r\nLine three"),
            "-# Line one\n-# Line two\n-# Line three",
        )

    def test_split_reply_content_with_footer_keeps_footer_attached_and_safe(self):
        footer = "-# AI-assisted reply."
        single = help_cli.split_reply_content("Hello!\n\n", last_suffix=footer)
        self.assertEqual(single, ["Hello!\n\n-# AI-assisted reply."])

        # Force a split near 2000 chars and verify the footer stays with the last paragraph.
        first_paragraph = "a" * 1600
        second_paragraph = "b" * 390
        parts = help_cli.split_reply_content(
            f"{first_paragraph}\n\n{second_paragraph}",
            last_suffix=footer,
        )
        self.assertEqual(parts, [f"{first_paragraph}\n\n", f"{second_paragraph}\n\n{footer}"])
        self.assertTrue(all(utf16_units(part) <= 2000 for part in parts))

        # A reply ending with a balanced code block keeps the footer outside the fence.
        fenced = "```python\nx = 1\n```"
        fenced_parts = help_cli.split_reply_content(fenced, last_suffix=footer)
        self.assertEqual(fenced_parts, [f"{fenced}\n\n{footer}"])

        # An indivisible ~1999-char link falls back cleanly so the link stays intact.
        giant_link = "[" + "a" * 1990 + "](" + "b" * 5 + ")"
        link_parts = help_cli.split_reply_content(giant_link, last_suffix=footer)
        self.assertEqual(len(link_parts), 2)
        self.assertEqual(link_parts[0].strip(), giant_link)
        self.assertEqual(link_parts[1].strip(), footer)
        self.assertTrue(all(utf16_units(part) <= 2000 for part in link_parts))

        # Unclosed code fences are rejected so small text cannot be swallowed by a code block.
        with self.assertRaisesRegex(help_cli.DiscordError, "unclosed code fence"):
            help_cli.split_reply_content("```python\nx = 1", last_suffix=footer)

        # Oversized replies including the footer are rejected before posting.
        with self.assertRaises(help_cli.DiscordError):
            help_cli.split_reply_content("x" * 7990, last_suffix=footer)

        with self.assertRaisesRegex(help_cli.DiscordError, "reply_footer is too long"):
            help_cli.split_reply_content("Hello", last_suffix="-# " + "x" * 2000)

    def test_forum_reply_appends_footer_once_across_single_multipart_ping_and_followup(self):
        footer = "AI-assisted reply."
        formatted = f"-# {footer}"
        forum = help_cli.Forum(self.discord, FORUM_ID, reply_footer=footer)
        view = forum.view(self.discord.thread, 3500)

        forum.reply(THREAD, view["reply_to"], view["snapshot"], "Select four distinct moves.")
        self.assertEqual(
            self.discord.posts[0]["content"],
            f"Select four distinct moves.\n\n{formatted}",
        )

        # Follow-up also gets the footer.
        followup_view = forum.view(self.discord.thread, 3500)
        forum.reply(
            THREAD,
            THREAD,
            followup_view["snapshot"],
            "Correction: pick four.",
            allow_followup=True,
        )
        self.assertEqual(
            self.discord.posts[-1]["content"],
            f"Correction: pick four.\n\n{formatted}",
        )

        # Multi-part ping reply puts the mention only on part 0 and footer only on the last part.
        self.discord.messages.append(make_message(str(int(NEXT_MESSAGE) + 20), "More details please."))
        self.discord.posts.clear()
        multi_view = forum.view(self.discord.thread, 3500)
        forum.reply(
            THREAD,
            multi_view["reply_to"],
            multi_view["snapshot"],
            "word " * 600,
            ping_message_id=THREAD,
        )
        self.assertGreater(len(self.discord.posts), 1)
        self.assertTrue(self.discord.posts[0]["content"].startswith(f"<@{HUMAN}>\n"))
        self.assertFalse(self.discord.posts[0]["content"].endswith(formatted))
        self.assertTrue(self.discord.posts[-1]["content"].endswith(f"\n\n{formatted}"))
        self.assertEqual(
            sum(post["content"].count(formatted) for post in self.discord.posts),
            1,
        )

    def test_cli_config_check_scan_header_overrides_and_reply_footer(self):
        clean_env = {
            help_cli.CONFIG_JSON_ENV: "",
            help_cli.CONFIG_PATH_ENV: "",
        }
        with tempfile.TemporaryDirectory() as directory, patch.dict(help_cli.os.environ, clean_env):
            config_file = Path(directory) / "config.json"
            config_file.write_text(
                json.dumps({
                    "mode": "live",
                    "github": {"issues": True, "draft_prs": True},
                    "scan": {"limit": 3, "history_tokens": 9000, "thread_tokens": 2000},
                    "reply_footer": "Configured disclosure.",
                }),
                encoding="utf-8",
            )

            # `config` command works offline without loading the bot token.
            stdout_buf = BytesIO()
            with (
                patch.object(help_cli, "CONFIG_FILE", config_file),
                patch.object(help_cli.sys, "argv", ["discord_help.py", "config"]),
                patch.object(help_cli.sys, "stdout", SimpleNamespace(buffer=stdout_buf)),
                patch.object(help_cli, "load_token", side_effect=AssertionError("token should not be loaded")),
            ):
                help_cli.main()
            config_out = json.loads(stdout_buf.getvalue().decode("utf-8"))
            self.assertEqual(config_out["status"], "ok")
            self.assertFalse(config_out["needs_maintainer"])
            self.assertEqual(config_out["effective"]["mode"], "live")
            self.assertEqual(config_out["effective"]["scan"]["limit"], 3)
            self.assertEqual(config_out["effective"]["reply_footer"], "-# Configured disclosure.")

            # `check` includes Discord status and config health.
            check_buf = BytesIO()
            with (
                patch.object(help_cli, "CONFIG_FILE", config_file),
                patch.object(help_cli.sys, "argv", ["discord_help.py", "check"]),
                patch.object(help_cli.sys, "stdout", SimpleNamespace(buffer=check_buf)),
                patch.object(help_cli, "Discord", return_value=self.discord),
                patch.object(help_cli, "Forum", return_value=self.forum),
                patch.object(help_cli, "load_token", return_value="test-token"),
            ):
                help_cli.main()
            check_out = json.loads(check_buf.getvalue().decode("utf-8"))
            self.assertEqual(check_out["active_open_threads"], 1)
            self.assertEqual(check_out["config"]["status"], "ok")
            self.assertFalse(check_out["config"]["needs_maintainer"])

            # `scan` puts effective config at the top of output before `threads` and applies CLI overrides.
            default_scan_buf = BytesIO()
            override_scan_buf = BytesIO()
            for buf, argv in (
                (default_scan_buf, ["discord_help.py", "scan"]),
                (
                    override_scan_buf,
                    [
                        "discord_help.py", "scan",
                        "--mode", "dry_run",
                        "--no-github-issues",
                        "--no-github-draft-prs",
                        "--limit", "2",
                        "--history-tokens", "5000",
                        "--thread-tokens", "1500",
                    ],
                ),
            ):
                with (
                    patch.object(help_cli, "CONFIG_FILE", config_file),
                    patch.object(help_cli.sys, "argv", argv),
                    patch.object(help_cli.sys, "stdout", SimpleNamespace(buffer=buf)),
                    patch.object(help_cli, "Discord", return_value=self.discord),
                    patch.object(help_cli, "Forum", return_value=self.forum),
                    patch.object(help_cli, "load_token", return_value="test-token"),
                ):
                    help_cli.main()
            default_scan = json.loads(default_scan_buf.getvalue().decode("utf-8"))
            self.assertEqual(list(default_scan.keys())[:3], ["config", "available_tags", "threads"])
            self.assertEqual(
                default_scan["available_tags"],
                ["Resolved", "Question", "Bug report", "Account", "Installation", "Gameplay", "Solved"],
            )
            self.assertEqual(
                default_scan["config"],
                {
                    "status": "ok",
                    "source": "file",
                    "mode": "live",
                    "github": {"issues": True, "draft_prs": True},
                    "scan": {"limit": 3, "history_tokens": 9000, "thread_tokens": 2000},
                    "reply_footer": "-# Configured disclosure.",
                },
            )
            override_scan = json.loads(override_scan_buf.getvalue().decode("utf-8"))
            self.assertEqual(override_scan["config"]["mode"], "dry_run")
            self.assertEqual(override_scan["config"]["github"], {"issues": False, "draft_prs": False})
            self.assertEqual(
                override_scan["config"]["scan"],
                {"limit": 2, "history_tokens": 5000, "thread_tokens": 1500},
            )
            self.assertEqual(
                override_scan["config"]["overrides"],
                ["mode", "github.issues", "github.draft_prs", "scan.limit", "scan.history_tokens", "scan.thread_tokens"],
            )

            # `reply` passes the configured footer to Forum.
            view = self.forum.view(self.discord.thread, 3500)
            captured_footer = []
            real_forum_cls = help_cli.Forum

            def fake_forum(discord, forum_id, *, reply_footer=""):
                captured_footer.append(reply_footer)
                return real_forum_cls(discord, forum_id, reply_footer=reply_footer)

            with (
                patch.object(help_cli, "CONFIG_FILE", config_file),
                patch.object(
                    help_cli.sys,
                    "argv",
                    [
                        "discord_help.py", "reply",
                        "--thread", THREAD,
                        "--message", view["reply_to"],
                        "--snapshot", view["snapshot"],
                    ],
                ),
                patch.object(help_cli.sys, "stdin", SimpleNamespace(buffer=BytesIO(b"Answer text."))),
                patch.object(help_cli.sys, "stdout", SimpleNamespace(buffer=BytesIO())),
                patch.object(help_cli, "Discord", return_value=self.discord),
                patch.object(help_cli, "Forum", side_effect=fake_forum),
                patch.object(help_cli, "load_token", return_value="test-token"),
            ):
                help_cli.main()
            self.assertEqual(captured_footer, ["-# Configured disclosure."])
            self.assertEqual(
                self.discord.posts[-1]["content"],
                "Answer text.\n\n-# Configured disclosure.",
            )

            # Invalid config causes `config` and `check` to report structured JSON and exit 1,
            # while `--help` still succeeds.
            config_file.write_text("{invalid", encoding="utf-8")
            bad_config_buf = BytesIO()
            with (
                patch.object(help_cli, "CONFIG_FILE", config_file),
                patch.object(help_cli.sys, "argv", ["discord_help.py", "config"]),
                patch.object(help_cli.sys, "stdout", SimpleNamespace(buffer=bad_config_buf)),
            ):
                with self.assertRaises(SystemExit) as exc:
                    help_cli.main()
                self.assertEqual(exc.exception.code, 1)
            bad_config_out = json.loads(bad_config_buf.getvalue().decode("utf-8"))
            self.assertEqual(bad_config_out["status"], "invalid")
            self.assertTrue(bad_config_out["needs_maintainer"])
            self.assertIn("error", bad_config_out)

            bad_check_buf = BytesIO()
            with (
                patch.object(help_cli, "CONFIG_FILE", config_file),
                patch.object(help_cli.sys, "argv", ["discord_help.py", "check"]),
                patch.object(help_cli.sys, "stdout", SimpleNamespace(buffer=bad_check_buf)),
                patch.object(help_cli, "Discord", return_value=self.discord),
                patch.object(help_cli, "Forum", return_value=self.forum),
                patch.object(help_cli, "load_token", return_value="test-token"),
            ):
                with self.assertRaises(SystemExit) as exc:
                    help_cli.main()
                self.assertEqual(exc.exception.code, 1)
            bad_check_out = json.loads(bad_check_buf.getvalue().decode("utf-8"))
            self.assertEqual(bad_check_out["config"]["status"], "invalid")
            self.assertEqual(bad_check_out["active_open_threads"], 1)

            with (
                patch.object(help_cli, "CONFIG_FILE", config_file),
                patch.object(help_cli.sys, "argv", ["discord_help.py", "--help"]),
                patch.object(help_cli.sys, "stdout", SimpleNamespace(write=lambda _s: None)),
            ):
                with self.assertRaises(SystemExit) as exc:
                    help_cli.main()
                self.assertEqual(exc.exception.code, 0)


    def test_env_config_json_and_path_precedence_and_validation(self):
        with tempfile.TemporaryDirectory() as directory:
            local_config = Path(directory) / "local.json"
            local_config.write_text(json.dumps({"mode": "dry_run"}), encoding="utf-8")
            env_file = Path(directory) / "mounted.json"
            env_file.write_text(
                json.dumps({
                    "mode": "live",
                    "github": {"issues": False, "draft_prs": True},
                    "scan": {"limit": 4, "history_tokens": 12000, "thread_tokens": 4000},
                    "reply_footer": "Mounted footer.",
                }),
                encoding="utf-8",
            )
            env_json = json.dumps({
                "mode": "live",
                "github": {"issues": True, "draft_prs": False},
                "scan": {"limit": 6, "history_tokens": 20000, "thread_tokens": 5000},
                "reply_footer": "Env JSON footer.",
            })

            with patch.object(help_cli, "CONFIG_FILE", local_config):
                # Whitespace-only env vars fall back cleanly to local config.json.
                with patch.dict(
                    help_cli.os.environ,
                    {help_cli.CONFIG_JSON_ENV: "   ", help_cli.CONFIG_PATH_ENV: "  "},
                ):
                    report = help_cli.load_config_report()
                    self.assertEqual(report["source"], "file")
                    self.assertEqual(report["status"], "partial")

                # ANKIMON_DISCORD_HELP_CONFIG overrides local config.json.
                with patch.dict(
                    help_cli.os.environ,
                    {help_cli.CONFIG_JSON_ENV: "", help_cli.CONFIG_PATH_ENV: str(env_file)},
                ):
                    report = help_cli.load_config_report()
                    self.assertEqual(report["source"], "env_file")
                    self.assertEqual(report["status"], "ok")
                    self.assertEqual(report["config"]["scan"]["limit"], 4)
                    self.assertEqual(report["config"]["reply_footer"], "-# Mounted footer.")

                # ANKIMON_DISCORD_HELP_CONFIG_JSON overrides both env file and local config.json.
                with patch.dict(
                    help_cli.os.environ,
                    {help_cli.CONFIG_JSON_ENV: env_json, help_cli.CONFIG_PATH_ENV: str(env_file)},
                ):
                    report = help_cli.load_config_report()
                    self.assertEqual(report["source"], "env")
                    self.assertEqual(report["status"], "ok")
                    self.assertEqual(report["config"]["github"], {"issues": True, "draft_prs": False})
                    self.assertEqual(report["config"]["reply_footer"], "-# Env JSON footer.")

                # Missing explicit ANKIMON_DISCORD_HELP_CONFIG fails closed.
                missing_mount = Path(directory) / "does-not-exist.json"
                with patch.dict(
                    help_cli.os.environ,
                    {help_cli.CONFIG_JSON_ENV: "", help_cli.CONFIG_PATH_ENV: str(missing_mount)},
                ):
                    with self.assertRaisesRegex(help_cli.DiscordError, "ANKIMON_DISCORD_HELP_CONFIG"):
                        help_cli.load_config_report()
                    health = help_cli._inspect_config_health()
                    self.assertEqual(health["status"], "invalid")
                    self.assertEqual(health["source"], "env_file")

                # Invalid ANKIMON_DISCORD_HELP_CONFIG_JSON fails closed with source="env".
                with patch.dict(
                    help_cli.os.environ,
                    {help_cli.CONFIG_JSON_ENV: "{bad json", help_cli.CONFIG_PATH_ENV: ""},
                ):
                    with self.assertRaisesRegex(help_cli.DiscordError, "ANKIMON_DISCORD_HELP_CONFIG_JSON"):
                        help_cli.load_config_report()
                    health = help_cli._inspect_config_health()
                    self.assertEqual(health["status"], "invalid")
                    self.assertEqual(health["source"], "env")
                    self.assertIsNone(health["config_path"])

                # Invalid reply_footer type names the env var, not config.json.
                with patch.dict(
                    help_cli.os.environ,
                    {help_cli.CONFIG_JSON_ENV: json.dumps({"reply_footer": 5}), help_cli.CONFIG_PATH_ENV: ""},
                ):
                    with self.assertRaisesRegex(
                        help_cli.DiscordError,
                        r"^reply_footer in ANKIMON_DISCORD_HELP_CONFIG_JSON must be a string or null\.$",
                    ):
                        help_cli.load_config_report()

                # `scan` and `reply` work end-to-end using ANKIMON_DISCORD_HELP_CONFIG_JSON.
                scan_buf = BytesIO()
                view = self.forum.view(self.discord.thread, 3500)
                with (
                    patch.dict(
                        help_cli.os.environ,
                        {help_cli.CONFIG_JSON_ENV: env_json, help_cli.CONFIG_PATH_ENV: ""},
                    ),
                    patch.object(help_cli.sys, "argv", ["discord_help.py", "scan", "--limit", "2"]),
                    patch.object(help_cli.sys, "stdout", SimpleNamespace(buffer=scan_buf)),
                    patch.object(help_cli, "Discord", return_value=self.discord),
                    patch.object(help_cli, "Forum", return_value=self.forum),
                    patch.object(help_cli, "load_token", return_value="test-token"),
                ):
                    help_cli.main()
                scan_out = json.loads(scan_buf.getvalue().decode("utf-8"))
                self.assertEqual(scan_out["config"]["source"], "env")
                self.assertEqual(scan_out["config"]["scan"]["limit"], 2)
                self.assertEqual(scan_out["config"]["overrides"], ["scan.limit"])

                real_forum_cls = help_cli.Forum
                with (
                    patch.dict(
                        help_cli.os.environ,
                        {help_cli.CONFIG_JSON_ENV: env_json, help_cli.CONFIG_PATH_ENV: ""},
                    ),
                    patch.object(
                        help_cli.sys,
                        "argv",
                        [
                            "discord_help.py", "reply",
                            "--thread", THREAD,
                            "--message", view["reply_to"],
                            "--snapshot", view["snapshot"],
                        ],
                    ),
                    patch.object(help_cli.sys, "stdin", SimpleNamespace(buffer=BytesIO(b"Env answer."))),
                    patch.object(help_cli.sys, "stdout", SimpleNamespace(buffer=BytesIO())),
                    patch.object(help_cli, "Discord", return_value=self.discord),
                    patch.object(
                        help_cli,
                        "Forum",
                        side_effect=lambda d, f, *, reply_footer="": real_forum_cls(d, f, reply_footer=reply_footer),
                    ),
                    patch.object(help_cli, "load_token", return_value="test-token"),
                ):
                    help_cli.main()
                self.assertEqual(
                    self.discord.posts[-1]["content"],
                    "Env answer.\n\n-# Env JSON footer.",
                )


if __name__ == "__main__":
    unittest.main()
