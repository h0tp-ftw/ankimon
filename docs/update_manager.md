# Update Ankimon

Open **Ankimon → Help → Check for Updates**. The header shows the version
you have installed. You can browse the tabs under **Releases** without
changing your installation or notification settings.

## Switch from Experimental to Stable

1. Choose **Releases → Stable**.
2. Under **Update notifications**, choose **Switch to Stable**. If the row
   already says Ankimon checks for Stable releases, you’re set. You can stop
   here to keep your current version and wait for a newer Stable release.
3. To install the available Stable version now, check the version number and
   **Release notes**. Stable can be older than Experimental. An older version
   might have trouble reading a newer save, so make a backup in
   **Ankimon → Saves & Backups → Backup Manager** before downgrading.
4. Choose **Install** beside the version, confirm, and restart Anki.

![Stable tab showing separate controls to install a version and switch notifications](screenshots/update-manager/stable.png)

## Try unreleased changes

**Releases → Pre-release** shows recent changes on the main branch.
To test a specific pull request, open **Developer**, choose **Pull request**,
and search by number or title. The confirmation links to the pull request
on GitHub so you can check what you’re about to install.

Unreleased code runs inside Anki and can affect your save. **Back up your save**
cancels the install and opens Backup Manager. When you return, confirm the
source again. Only check **I trust this source** if you’re comfortable running
the code. You can press **Esc** to cancel.

![Pull request confirmation with a backup link and Install disabled until the source is trusted](screenshots/update-manager/pull-request.png)
