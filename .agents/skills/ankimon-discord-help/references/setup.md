# Ankimon Discord help bot

This Codex workflow runs each time a maintainer invokes it. Codex researches questions using the checked-out release and public sources. The Discord bot account reads the configured forum and posts replies in the original threads. Run it from a Codex session with Python 3.9 or later and HTTPS access to `discord.com`.

## Connect the Discord bot

1. In the [Discord Developer Portal](https://discord.com/developers/applications), create an app for Ankimon Help or select a dedicated existing app. In **Bot**, enable **Message Content Intent** and copy the bot token.
2. Install the app to the server using **Guild Install** with the `bot` scope. In the help forum, grant the bot **View Channel**, **Read Message History**, and **Send Messages in Threads**. Restrict the bot's channel access to the help forum. [Discord thread permissions](https://docs.discord.com/developers/topics/permissions#inherited-permissions-threads) The workflow is configured for forum `1511268531369545869`.
3. Store the token outside the checkout. A Codex process started with `ANKIMON_DISCORD_BOT_TOKEN` in its environment will use that token. To use a local token file, create it with access limited to your account before writing the secret. Keep the token out of chat.

   **Windows PowerShell**

   ```powershell
   $ankimonTokenDir = Join-Path ([Environment]::GetFolderPath('UserProfile')) '.config/ankimon'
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
     mkdir -p "$HOME/.config/ankimon" || exit 1
     ankimon_token_path="$HOME/.config/ankimon/discord-bot-token"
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

From this repository's Codex workspace, say **“Use `$ankimon-discord-help` for a dry run on the three most recent help posts.”** For a live run, say **“Use `$ankimon-discord-help` and post verified answers.”** You can ask for a single active thread by providing its ID. The skill is defined in [`SKILL.md`](../SKILL.md).

By default, a run inspects up to eight active threads in recent activity order and reads at most 50 recent messages per thread plus the original post when needed. Scan output is capped at 12,000 tokens per batch and 3,500 per thread using the UTF-8 byte size of the JSON as a conservative ceiling. Messages that do not fit are omitted and the scan flags incomplete history. Adjust `--history-tokens`, `--thread-tokens`, and `--limit` when a batch needs a different budget. To continue a batch, pass its `next_offset` as `--offset` and its `order_token` as `--order-token`. An order change requires a fresh scan.

After the initial scan, Codex handles each thread in turn and aims to answer it fully in one reply. A live run sends each verified answer or essential clarification as soon as it is ready. A dry run presents the drafts together. Threads that require further investigation or encounter a thread-specific error are set aside so the rest of the batch can continue.

Scan output uses speaker labels such as `original poster` and `member 1` in place of Discord account names. It also labels staff using the configured admin account ID and Discord's current server role assignments. GitHub actions require a separate request from the maintainer running the batch.

The `reply` command posts ordinary messages in the original thread. It takes a full answer and splits it into up to four messages of at most 2,000 UTF-16 code units each. If sending stops partway, the helper reports the confirmed links and the delivery error so the maintainer can see what reached the thread.

To notify one participant in a live reply, add `--ping MESSAGE_ID` using a message they wrote in that thread. The helper inserts the user mention and allows that single notification in the first post. [Discord allowed mentions](https://docs.discord.com/developers/resources/message#allowed-mentions-object)

The helper skips archived, locked, and resolved-tagged threads. It filters other bots and webhooks out of the conversation history. A reply from the help bot prevents another reply until a newer human message appears. The helper checks the latest message history again before posting, so a draft against a changed thread needs a fresh scan of that thread.

## Inspect screenshots

Scans list eligible screenshots by attachment ID. When a screenshot could answer a specific question, Codex can fetch a preview using the thread, message, and attachment IDs from the scan. The skill allows up to two attempts per thread and four per batch.

Previews require Pillow. If the Python interpreter does not have it, install it during setup with `python -m pip install Pillow`. The helper accepts still PNG, JPEG, and WebP attachments up to 5 MiB and 12 megapixels. It returns a temporary PNG in the checkout with a longest side of at most 2,048 pixels. Git ignores these preview files. Viewing a preview sends the image into the invoking Codex conversation. The skill removes the file after inspection.
