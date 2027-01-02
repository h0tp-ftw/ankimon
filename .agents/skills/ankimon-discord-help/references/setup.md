# Ankimon Discord help bot

This agent workflow runs each time a maintainer invokes it. The agent researches questions using the checked-out release and public sources. The Discord bot account reads the configured forum and posts replies in the original threads and closes completed posts. Run it from an agent session with Python 3.9 or later and HTTPS access to `discord.com`.

## Connect the Discord bot

1. In the [Discord Developer Portal](https://discord.com/developers/applications), create an app for Ankimon Help or select a dedicated existing app. In **Bot**, enable **Message Content Intent** and copy the bot token.
2. Install the app to the server using **Guild Install** with the `bot` scope. In the help forum, grant the bot **View Channel**, **Read Message History**, **Send Messages in Threads**, and **Manage Threads**. Restrict the bot's channel access to the help forum. [Discord thread permissions](https://docs.discord.com/developers/topics/permissions#inherited-permissions-threads) The workflow is configured for forum `1511268531369545869`. In the forum settings, confirm that a tag named `resolved` exists, or create it. Capitalization does not matter. The `close` command fails without this tag, and the connection check does not test for it.
3. Give the helper the bot token. An agent process started with `ANKIMON_DISCORD_BOT_TOKEN` in its environment will use that token. Otherwise, the helper reads `.config/discord-bot-token` in the repository root. Git ignores that folder, and the steps below stop if it does not. They also limit access to your account before writing the secret. Each checkout or worktree needs its own copy, and `git clean -fdx` deletes it. Keep the token out of chat.

   **Windows PowerShell**

   ```powershell
   $ankimonRoot = git rev-parse --show-toplevel
   if (-not $ankimonRoot) { throw 'Run this from the Ankimon checkout.' }
   git -C $ankimonRoot check-ignore -q .config/discord-bot-token
   if ($LASTEXITCODE -ne 0) { throw 'Git does not ignore .config. Update the checkout first.' }
   $ankimonTokenDir = Join-Path $ankimonRoot '.config'
   $ankimonTokenPath = Join-Path $ankimonTokenDir 'discord-bot-token'
   New-Item -ItemType Directory -Force -Path $ankimonTokenDir -ErrorAction Stop | Out-Null
   if (Test-Path -LiteralPath $ankimonTokenPath) {
       (Get-Acl -LiteralPath $ankimonTokenPath).Access
       throw 'The token file already exists. Verify its access rules before use.'
   }
   New-Item -ItemType File -Path $ankimonTokenPath -ErrorAction Stop | Out-Null
   $ankimonOwner = [System.Security.Principal.WindowsIdentity]::GetCurrent().User
   $ankimonAcl = [System.Security.AccessControl.FileSecurity]::new()
   $ankimonAcl.SetAccessRuleProtection($true, $false)
   $ankimonAcl.AddAccessRule([System.Security.AccessControl.FileSystemAccessRule]::new(
       $ankimonOwner, 'FullControl', 'Allow'))
   Set-Acl -LiteralPath $ankimonTokenPath -AclObject $ankimonAcl -ErrorAction Stop
   $ankimonToken = Read-Host 'Discord bot token' -AsSecureString
   [IO.File]::WriteAllText($ankimonTokenPath, [System.Net.NetworkCredential]::new('', $ankimonToken).Password)
   Remove-Variable ankimonToken
   ```

   **macOS or Linux with Bash**

   ```bash
   (
     umask 077
     ankimon_root="$(git rev-parse --show-toplevel)" || exit 1
     git -C "$ankimon_root" check-ignore -q .config/discord-bot-token || {
       printf '%s\n' 'Git does not ignore .config. Update the checkout first.' >&2
       exit 1
     }
     mkdir -p "$ankimon_root/.config" || exit 1
     ankimon_token_path="$ankimon_root/.config/discord-bot-token"
     if [[ -e "$ankimon_token_path" || -L "$ankimon_token_path" ]]; then
       ls -ld "$ankimon_token_path"
       printf '%s\n' 'The token file already exists. Verify its permissions before use.' >&2
       exit 1
     fi
     IFS= read -rs -p 'Discord bot token: ' ankimon_token || exit 1
     printf '\n'
     set -o noclobber
     printf '%s' "$ankimon_token" > "$ankimon_token_path"
   )
   ```

   For an existing file, check that only your account can read it. On Unix, check for an owner-only regular file with mode `0600` or stricter. On Windows, inspect the file's access rules with `Get-Acl`. Rotate a token that may have been readable by other accounts. [Microsoft Set-Acl documentation](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.security/set-acl)

4. Run the connection and config health check from the repository root. This lists the active open-thread count and checks `config.json` health (`ok`, `missing`, `partial`, or `invalid`) without fetching messages or posting.

   ```shell
   python .agents/skills/ankimon-discord-help/scripts/discord_help.py check
   ```

## Configure batch behavior

For local checkouts, batch defaults live in `.agents/skills/ankimon-discord-help/config.json`, which is **gitignored** so each maintainer can customize it without merge conflicts or accidentally sharing `mode: "live"`. It is separate from the secret bot token in `.config/discord-bot-token`, which the agent must never read. For Docker or ephemeral remote sessions, you can supply the same JSON schema via environment variable instead (no file creation needed):

1. CLI flags (`--mode`, `--github-issues` / `--no-github-issues`, `--github-draft-prs` / `--no-github-draft-prs`, `--limit`, `--history-tokens`, `--thread-tokens`)
2. `ANKIMON_DISCORD_HELP_CONFIG_JSON` (inline JSON string matching `config.example.json`)
3. `ANKIMON_DISCORD_HELP_CONFIG` (path to a mounted JSON file; must exist and be readable)
4. Local `.agents/skills/ankimon-discord-help/config.json`
5. Safe built-in defaults (`mode: "dry_run"`, GitHub disabled, `limit: 8`, `history_tokens: 40000`, `thread_tokens: 10000`, empty footer)

For first-time local setup, copy the committed template `.agents/skills/ankimon-discord-help/config.example.json` to `config.json` and edit it:

**Windows PowerShell**

```powershell
Copy-Item .agents/skills/ankimon-discord-help/config.example.json .agents/skills/ankimon-discord-help/config.json
```

**macOS or Linux**

```bash
cp .agents/skills/ankimon-discord-help/config.example.json .agents/skills/ankimon-discord-help/config.json
```

To inspect config health offline (no token or network access), run:

```shell
python .agents/skills/ankimon-discord-help/scripts/discord_help.py config
```

Fields in `config.json` (`discord_help.py scan` injects the effective values into a top-level `config` block before `threads`, so the agent does not need to read `config.json` separately):

- `mode`: `"live"` to post replies, update tags, and close completed posts by default, or `"dry_run"` to keep drafts in the current conversation. Override for one scan with `--mode dry_run` or `--mode live`.
- `github.issues`: `true` or `false` — whether live runs may create GitHub issues (`gh issue create`) after checking for duplicates. Override for one scan with `--github-issues` or `--no-github-issues`.
- `github.draft_prs`: `true` or `false` — whether live runs may branch off `main` and open draft PRs (`gh pr create --draft`) after running relevant checks. A batch only opens draft PRs and never marks one ready for review. Override for one scan with `--github-draft-prs` or `--no-github-draft-prs`.
- `scan.limit` (`1`–`25`), `scan.history_tokens`, and `scan.thread_tokens` (`768 <= thread_tokens <= history_tokens <= 100000`): default bounds used by `discord_help.py scan` when `--limit`, `--history-tokens`, or `--thread-tokens` are omitted.
- `reply_footer`: optional text (string or `null`) automatically appended as Discord small text (`-# `) to the end of the final message of every reply sent by `discord_help.py reply`. Each non-empty line is prefixed with `-# ` automatically if it does not already start with `-# `. Set it to `""` or `null` to disable the footer.

Config health states returned by `check`, `config`, and the top of `scan` (alongside `source`: `"env"`, `"env_file"`, `"file"`, or `"default"`):

- `ok`: the selected configuration source (inline `ANKIMON_DISCORD_HELP_CONFIG_JSON`, the file from `ANKIMON_DISCORD_HELP_CONFIG`, or local `config.json`) has every expected key valid — no intervention needed.
- `partial`: the selected configuration source is valid JSON, but some keys are listed in `missing_keys`; safe defaults fill them in and `needs_maintainer` is `true` so the bot flags them.
- `missing`: no env config was set and local `config.json` does not exist (`source: "default"`); safe defaults (`mode: "dry_run"`, GitHub disabled, `limit: 8`, `history_tokens: 40000`, `thread_tokens: 10000`, empty footer) apply and `needs_maintainer` is `true`.
- `invalid`: the selected configuration source has malformed JSON, unknown keys, wrong types, or out-of-range values, or `ANKIMON_DISCORD_HELP_CONFIG` points to a missing/unreadable file. `check` and `config` report the error with exit code 1, and `scan`/`reply` fail closed so a typo cannot silently change `mode` or drop a disclosure footer.

## Before the first scan

Before reading forum messages or attachments, including during setup previews and dry runs, publish the app's privacy information and disclose its use of AI in the help forum. The setup must explain that excerpts and any selected screenshots enter the invoking agent conversation. Setting `reply_footer` in `config.json` appends a reminder on each outgoing reply, but does not replace disclosing AI use upfront before scanning. Confirm that your agent harness and model provider are permitted to process Discord API data under Discord's sharing and service-provider requirements. [Discord Developer Terms](https://support-dev.discord.com/hc/en-us/articles/8562894815383-Discord-Developer-Terms-of-Service)

Once that setup is in place, run a one-thread scan to check that Discord returns message text.

```shell
python .agents/skills/ankimon-discord-help/scripts/discord_help.py scan --limit 1
```

## Run a support batch

From this repository's workspace in your agent harness, invoke `ankimon-discord-help` (e.g., `/ankimon-discord-help` or `$ankimon-discord-help`) to run with the defaults from `config.json`. You can override them in the prompt, for example **“Use `ankimon-discord-help` for a dry run on the three most recent help posts.”** or **“Use `ankimon-discord-help` for a live support batch.”** You can ask for a single thread by providing its ID. The skill is defined in [`SKILL.md`](../SKILL.md).

By default, `scan` uses `config.json` (falling back to eight queued posts, 40,000 batch tokens, and 10,000 thread tokens) in recent activity order and reads at most 50 recent messages per thread plus the original post when needed. Scan output is capped using the UTF-8 byte size of the JSON as a conservative ceiling. Messages that do not fit are omitted and the scan flags incomplete history. Adjust `--history-tokens`, `--thread-tokens`, and `--limit` when a batch needs a different budget. To continue a batch, pass its `next_offset` as `--offset` and its `order_token` as `--order-token`. An order change requires a fresh scan.

After the initial scan, the agent handles each post in turn. It aims to answer open questions fully in one reply and close posts whose support issue is clearly complete. A live run sends each verified answer or essential clarification as soon as it is ready. A dry run presents the drafts and proposed closures together. Threads that require further investigation or encounter a thread-specific error are set aside so the rest of the batch can continue.

Scan output starts with a `config` block showing the effective `status`, `mode`, `github`, `scan`, `reply_footer`, and any `missing_keys` or CLI `overrides`, followed by `available_tags` listing the forum's valid tag names. Thread entries use speaker labels such as `original poster` and `member 1` in place of Discord account names. They also label staff using the configured admin account ID and Discord's current server role assignments. GitHub issue and pull request creation is permitted during a live run when the scan output's `config` shows `mode: "live"` with `github.issues` / `github.draft_prs` set to `true` (via `config.json` or prompt-requested CLI overrides). Check for duplicates first, branch off `main`, and run relevant checks before opening a draft PR. A batch only opens draft PRs and never marks one ready for review, even when asked; that step is left to a maintainer.

The `reply` command appends any configured `reply_footer` as `-# ` small text on the final message and posts ordinary messages in the original thread. It splits the complete reply (including any ping mention and footer) into up to four messages of at most 2,000 UTF-16 code units each. If sending stops partway, the helper reports the confirmed links and the delivery error so the maintainer can see what reached the thread.

To correct or complete a reply when the bot already has the latest message, add `--allow-followup` and pass the latest human message ID from a fresh scan as `--message`. Without the option, the helper refuses a second reply in a row.

To notify one participant in a live reply, add `--ping MESSAGE_ID` using the ID of a message they wrote, taken from a fresh scan of that thread. The helper rejects IDs outside the recent history it reads. The helper inserts the user mention and allows that single notification in the first post. [Discord allowed mentions](https://docs.discord.com/developers/resources/message#allowed-mentions-object)

The default queue excludes posts that are both archived and tagged `resolved`. When someone reopens an unlocked post and replies, the post returns to the default queue even with the `resolved` tag. If Discord archives it again before the next batch, the same queue rule applies. [Discord thread behavior](https://docs.discord.com/developers/topics/threads#active--archived-threads)

Use `scan --thread ID` or `scan --tag TAG` to select a completed post. The helper can reply to an eligible human message in any selected unlocked post and checks the latest thread state before acting. Sending a reply to an archived post reopens it in Discord. The helper keeps replies from other bots as context, labeled `other bot`, and never selects them as the message to answer. It filters webhook posts out of the conversation history and respects moderator locks. The bot's `close` command archives the post and preserves its lock state. [Discord forum moderation](https://support.discord.com/hc/en-us/articles/6208479917079-Forum-Channels-FAQ)

On a live run, the `close` command adds `resolved` and archives a post once the conversation shows the support issue is complete. The `tag` command adds or removes existing forum tags to match a post's topic or status, at the agent's discretion during a live run or when a maintainer directs it. Both require a fresh scan snapshot and use the bot's **Manage Threads** permission. Discord requires reopening archived posts before editing their tags. The helper checks for new activity after reopening and archives the post again when it can apply the change safely. [Discord thread editing](https://docs.discord.com/developers/topics/threads#editing--deleting-threads)

Use repeatable `--add TAG` and `--remove TAG` options to make several changes on one post. The helper keeps tags outside the request and checks Discord's five-tag limit against the final set. Removing `resolved` from an archived post puts it back in the default queue. [Discord thread settings](https://docs.discord.com/developers/resources/channel#modify-channel)

```shell
python .agents/skills/ankimon-discord-help/scripts/discord_help.py tag --thread THREAD_ID --snapshot SNAPSHOT --add bug --add critical --remove question --remove not-working
```

## Inspect screenshots

Scans list eligible screenshots by attachment ID. When a screenshot could answer a specific question, the agent can fetch a preview using the thread, message, and attachment IDs from the scan. The skill allows up to two attempts per thread and four per batch.

Previews require Pillow. If the Python interpreter does not have it, install it during setup with `python -m pip install Pillow`. The helper accepts still PNG, JPEG, and WebP attachments up to 5 MiB and 12 megapixels. It returns a temporary PNG in the checkout with a longest side of at most 2,048 pixels. Git ignores these preview files. Viewing a preview sends the image into the invoking agent conversation. The skill removes the file after inspection.
