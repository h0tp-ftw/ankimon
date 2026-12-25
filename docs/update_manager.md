# Update Ankimon

Open **Ankimon → Help → Check for Updates**. The left panel shows what you have
installed. The right panel shows what you are looking at, with its date and
release notes. The box under them asks one question, and its button installs what
the right panel shows.

The tabs go from safest to riskiest:

| Tab | What you get |
| --- | --- |
| **Stable** (green) | Tested the longest. New features arrive later. |
| **Experimental** (yellow) | New features first, with more bugs than Stable. |
| **Pre-release** (red) | Changes on the main branch that haven't been released yet. |

To install another version, choose its number in the right panel and pick one from
the list.

![Stable 2.03 beside the installed 2.6.0-E, with a question about going back to it](screenshots/update-manager/stable.png)

## Choose what you hear about

When a new version is out, a pop-up tells you after you open your profile. **Update
Now** opens the Update Manager and installs it right away.

**Notify me about** decides which updates Ankimon tells you about. Looking through
the tabs never changes it, and changing it never installs anything. You can pick
Pre-release there once you have switched to it. **Pause for a week** hides that
news.

## Updates from AnkiWeb

Anki doesn't offer Ankimon in its own add-on updates, because AnkiWeb can have an
older version than the one you installed here. To get Stable versions that way too,
turn on **Settings → General → AnkiWeb updates**. Anki looks for them once a day, or
when you choose **Tools → Add-ons → Check for Updates**. If you ever unticked Ankimon
in Anki's list, tick it there again.

## If Ankimon cannot start after an update

If the error mentions a missing `poke_engine`, **keep Ankimon installed**. Anki’s
**Check for Updates** looks for a newer upload on AnkiWeb and can miss a damaged
installation.

1. In **Tools → Add-ons**, select Ankimon and choose **View Files**. Quit Anki and
   copy the entire `user_files` folder somewhere outside the add-on as a backup.
2. Download **Ankimon.ankiaddon** for your version from
   [Ankimon releases](https://github.com/h0tp-ftw/ankimon/releases). The source
   ZIP leaves out the battle engine.
3. Reopen Anki, choose **Tools → Add-ons → Install from file**, select the
   downloaded file, then restart Anki. This replaces the code and keeps your save.

## Switch from Experimental to Stable

1. Under **Releases**, set **Notify me about** to **Stable**. You can stop here to
   keep your current version and wait for a newer Stable release.
2. To install Stable now, choose the **Stable** tab. Stable can be older than
   Experimental. An older version might have trouble reading a newer save, so make
   a backup in **Ankimon → Saves & Backups → Backup Manager** first.
3. Choose **Install**, confirm, and restart Anki.

## Update the sprites

New sprites come with every new version you install, so most of the time there is
nothing to do. They also come out between versions. Ankimon looks for them when you
open your profile, and marks them with a sparkle instead of a pop-up. A picture that
you replaced with your own stays when new sprites come with a version.

**Sprites** shows how many pictures are new, changed or removed. Choose **Install
update** to get them now. They have no version numbers, so the page compares the
day you last updated with the date of the newest set. **Pause for a week** hides
the sparkle.

![Your sprites and the latest ones, with their dates and seven changes](screenshots/update-manager/sprites.png)

## Try unreleased changes

**Releases → Pre-release** shows recent changes on the main branch.
To test a specific pull request, open **Developer**, set **Type** to **Pull
request**, and search by number or title. The confirmation links to the pull
request on GitHub so you can check what you’re about to install.

Unreleased code runs inside Anki and can affect your save. **Back up your save**
cancels the install and opens Backup Manager. When you return, confirm the
source again. Only turn on **I trust this source** if you’re comfortable running
the code. You can press **Esc** to cancel.

![Pull request confirmation with a backup link and Install disabled until the source is trusted](screenshots/update-manager/pull-request.png)

If GitHub’s limit is used up, add a token in **Developer → GitHub token**.
Ankimon keeps it in your system’s password store.

If a Mac’s keychain is locked, Ankimon asks how long to keep the token. Choose
**Permanently** and enter your password when macOS asks for it. Otherwise the token
works until Anki restarts, and **Keep it permanently** asks again.
