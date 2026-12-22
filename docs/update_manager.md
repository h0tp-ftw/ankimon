# Update Ankimon

Open **Ankimon → Help → Check for Updates**. The top of the page shows the
version you have installed. The list shows every version, newest first. Pick one
to see its date, its release notes and how it compares with yours.

The tabs go from safest to riskiest:

| Tab | What you get |
| --- | --- |
| **Stable** (green) | Tested the longest. New features arrive later. |
| **Experimental** (yellow) | New features first, with more bugs than Stable. |
| **Pre-release** (red) | Changes on the main branch that haven't been released yet. |

![The Stable tab: a list of versions with the chosen one's details and Install button beside it](screenshots/update-manager/stable.png)

## Choose what you hear about

**Notify me about** at the bottom left decides which updates Ankimon tells you
about. Looking through the tabs never changes it, and changing it never installs
anything. You can pick Pre-release there once you have switched to it.

**Pause for a week** hides that news. In a small window, both are behind the
**Notify** button at the top.

## Switch from Experimental to Stable

1. Set **Notify me about** to **Stable**. You can stop here to keep your current
   version and wait for a newer Stable release.
2. To install Stable now, choose **Releases → Stable** and pick a version. Stable
   can be older than Experimental. An older version might have trouble reading a
   newer save, so make a backup in
   **Ankimon → Saves & Backups → Backup Manager** first.
3. Choose **Install**, confirm, and restart Anki.

## Update the sprites

**Sprites** update separately from Ankimon and have no version numbers. The page
shows when you last updated them and the date of the newest set. Choose **Check
for updates** to list the new, changed and removed pictures. Nothing is
downloaded until you choose **Install update**.

![Sprites: seven new and changed files with the date of your set and the newest one](screenshots/update-manager/sprites.png)

## Try unreleased changes

**Releases → Pre-release** shows recent changes on the main branch.
To test a specific pull request, open **Developer → Pull requests** and search by
number or title. The confirmation links to the pull request on GitHub so you can
check what you’re about to install.

Unreleased code runs inside Anki and can affect your save. **Back up your save**
cancels the install and opens Backup Manager. When you return, confirm the
source again. Only turn on **I trust this source** if you’re comfortable running
the code. You can press **Esc** to cancel.

![Pull request confirmation with a backup link and Install disabled until the source is trusted](screenshots/update-manager/pull-request.png)

If GitHub says the limit is reached, add a token in **Developer → GitHub token**.
