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

**Notify me about** decides which updates Ankimon tells you about. Looking through
the tabs never changes it, and changing it never installs anything. You can pick
Pre-release there once you have switched to it. **Pause for a week** hides that
news.

## Switch from Experimental to Stable

1. Under **Releases**, set **Notify me about** to **Stable**. You can stop here to
   keep your current version and wait for a newer Stable release.
2. To install Stable now, choose the **Stable** tab. Stable can be older than
   Experimental. An older version might have trouble reading a newer save, so make
   a backup in **Ankimon → Saves & Backups → Backup Manager** first.
3. Choose **Install**, confirm, and restart Anki.

## Update the sprites

**Sprites** update separately from Ankimon and have no version numbers. The page
shows when you last updated them and the date of the newest set. Choose **Check
for updates** to count the new, changed and removed pictures. Nothing is
downloaded until you choose **Install update**.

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
