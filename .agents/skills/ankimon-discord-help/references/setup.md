# Ankimon Discord help bot

This Codex workflow runs each time a maintainer invokes it. Codex researches questions using the checked-out release and public sources. The Discord bot account reads the configured forum and posts replies in the original threads and closes completed posts. Run it from a Codex session with Python 3.9 or later and HTTPS access to `discord.com`.

## Connect the Discord bot

1. In the [Discord Developer Portal](https://discord.com/developers/applications), create an app for Ankimon Help or select a dedicated existing app. In **Bot**, enable **Message Content Intent** and copy the bot token.
2. Install the app to the server using **Guild Install** with the `bot` scope. In the help forum, grant the bot **View Channel**, **Read Message History**, **Send Messages in Threads**, **Add Reactions**, and **Manage Threads**. Restrict the bot's channel access to the help forum. [Discord thread permissions](https://docs.discord.com/developers/topics/permissions#inherited-permissions-threads) The workflow is configured for forum `1511268531369545869`. In the forum settings, confirm that a tag named `resolved` exists, or create it. Capitalization does not matter. The `close` command fails without this tag, and the connection check does not test for it. A tag named `locked` is optional; the helper keeps it on resolved posts.
3. Give the helper the bot token. A Codex process started with `ANKIMON_DISCORD_BOT_TOKEN` in its environment will use that token. Otherwise, the helper reads `.config/discord-bot-token` in the repository root. Git ignores that folder, and the steps below stop if it does not. They also limit access to your account before writing the secret. Each checkout or worktree needs its own copy, and `git clean -fdx` deletes it. Keep the token out of chat.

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

4. Run the connection check from the repository root. This lists the active open-thread count without fetching messages or posting.

   ```shell
   python .agents/skills/ankimon-discord-help/scripts/discord_help.py check
   ```

## Before the first scan

Before reading forum messages or attachments, including during setup previews and dry runs, publish the app's privacy information and disclose its use of AI in the help forum. The setup must explain that excerpts and any selected screenshots enter the invoking Codex conversation. Confirm that your Codex deployment is permitted to process Discord API data under Discord's sharing and service-provider requirements. [Discord Developer Terms](https://support-dev.discord.com/hc/en-us/articles/8562894815383-Discord-Developer-Terms-of-Service)

Once that setup is in place, run a one-thread scan to check that Discord returns message text.

```shell
python .agents/skills/ankimon-discord-help/scripts/discord_help.py scan --limit 1
```

## Run a support batch

From this repository's Codex workspace, say **“Use `$ankimon-discord-help` for a dry run on the three most recent help posts.”** For a live run, say **“Use `$ankimon-discord-help` for a live support batch.”** You can ask for a single thread by providing its ID. The skill is defined in [`SKILL.md`](../SKILL.md).

By default, a run inspects up to eight queued posts in recent activity order and reads at most 50 recent messages per thread plus the original post when needed. Scan output is capped at 12,000 tokens per batch and 3,500 per thread using the UTF-8 byte size of the JSON as a conservative ceiling. Messages that do not fit are omitted and the scan flags incomplete history. Adjust `--history-tokens`, `--thread-tokens`, and `--limit` when a batch needs a different budget. To continue a batch, pass its `next_offset` as `--offset` and its `order_token` as `--order-token`. An order change requires a fresh scan.

After the initial scan, Codex handles each post in turn. It aims to answer open questions fully in one reply and close posts whose support issue is clearly complete. A live run sends each verified answer or essential clarification as soon as it is ready. A dry run presents the drafts and proposed closures together. Threads that require further investigation or encounter a thread-specific error are set aside so the rest of the batch can continue.

Scan output uses speaker labels such as `original poster` and `member 1` in place of Discord account names. It also labels staff using the configured admin account ID and Discord's current server role assignments. GitHub issue and pull request creation is permitted during a live run when authorized by the maintainer in the invoking session (checking for duplicates first, branching off `main`, and running relevant checks before opening a draft PR). A batch only opens draft PRs and never marks one ready for review, even when asked; that step is left to a maintainer.

The `reply` command posts ordinary messages in the original thread. It takes a full answer and splits it into up to four messages of at most 2,000 UTF-16 code units each. If sending stops partway, the helper reports the confirmed links and the delivery error so the maintainer can see what reached the thread.

To correct or complete a reply when the bot already has the latest message, add `--allow-followup` and pass the latest human message ID from a fresh scan as `--message`. Without the option, the helper refuses a second reply in a row.

To notify one participant in a live reply, add `--ping MESSAGE_ID` using the ID of a message they wrote, taken from a fresh scan of that thread. The helper rejects IDs outside the recent history it reads. The helper inserts the user mention and allows that single notification in the first post. [Discord allowed mentions](https://docs.discord.com/developers/resources/message#allowed-mentions-object)

The default queue excludes posts that are both archived and tagged `resolved`. When someone reopens an unlocked post and replies, the post returns to the default queue even with the `resolved` tag. If Discord archives it again before the next batch, the same queue rule applies. [Discord thread behavior](https://docs.discord.com/developers/topics/threads#active--archived-threads)

Use `scan --thread ID` or `scan --tag TAG` to select a completed post. The helper can reply to an eligible human message in any selected unlocked post and checks the latest thread state before acting. Sending a reply to an archived post reopens it in Discord. The helper keeps replies from other bots as context, labeled `other bot`, and never selects them as the message to answer. It filters webhook posts out of the conversation history and respects moderator locks. The bot's `close` command archives the post and preserves its lock state. [Discord forum moderation](https://support.discord.com/hc/en-us/articles/6208479917079-Forum-Channels-FAQ)

On a live run, the `close` command posts a feedback prompt with star rating reactions below the post's last message, replaces the post's tags with `resolved` while keeping `locked`, and archives the post once the conversation shows the support issue is complete. The stars need the bot's **Add Reactions** permission; without it the post still closes and the result reports `feedback_reaction_error`. The `tag` command adds or removes existing forum tags to match a post's topic or status, at Codex's discretion during a live run or when a maintainer directs it. Both require a fresh scan snapshot and use the bot's **Manage Threads** permission. Discord requires reopening archived posts before editing their tags. The helper checks for new activity after reopening and archives the post again when it can apply the change safely. [Discord thread editing](https://docs.discord.com/developers/topics/threads#editing--deleting-threads)

Use repeatable `--add TAG` and `--remove TAG` options to make several changes on one post. The helper keeps tags outside the request and checks Discord's five-tag limit against the final set. A post tagged `resolved` keeps no other tag except `locked`: adding `resolved` removes the other tags and posts the feedback prompt, and other tags cannot be added beside it. Removing `resolved` from an archived post puts it back in the default queue. [Discord thread settings](https://docs.discord.com/developers/resources/channel#modify-channel)

```shell
python .agents/skills/ankimon-discord-help/scripts/discord_help.py tag --thread THREAD_ID --snapshot SNAPSHOT --add bug --add critical --remove question --remove not-working
```

## Inspect screenshots

Scans list eligible screenshots by attachment ID. When a screenshot could answer a specific question, Codex can fetch a preview using the thread, message, and attachment IDs from the scan. The skill allows up to two attempts per thread and four per batch.

Previews require Pillow. If the Python interpreter does not have it, install it during setup with `python -m pip install Pillow`. The helper accepts still PNG, JPEG, and WebP attachments up to 5 MiB and 12 megapixels. It returns a temporary PNG in the checkout with a longest side of at most 2,048 pixels. Git ignores these preview files. Viewing a preview sends the image into the invoking Codex conversation. The skill removes the file after inspection.
