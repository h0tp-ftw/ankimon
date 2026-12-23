import os
import hashlib
import re
import time
import json
import requests
from pathlib import Path, PurePosixPath
from typing import Optional

from PyQt6.QtCore import QThread, pyqtSignal

from ..resources import user_path_sprites
from ..services import services
from .github_api import get_sprite_metadata


_EXCLUDED_ROOTS = {".github"}
_EXCLUDED_NAMES = {
    "LICENSE",
    "download_complete.flag",
    "sprites.zip",
    "sprites_temp.zip",
}


def _is_managed_sprite_path(path: str) -> bool:
    """Return whether a repository path belongs to the distributed sprite set."""
    normalized = path.replace("\\", "/")
    parts = PurePosixPath(normalized).parts
    if (
        not normalized
        or normalized.startswith("/")
        or not parts
        or any(part in {"", ".", ".."} or ":" in part for part in parts)
    ):
        return False
    if parts[0] in _EXCLUDED_ROOTS:
        return False
    name = parts[-1]
    return name not in _EXCLUDED_NAMES and not name.lower().endswith(".md")


def _write_update_state(state_path: Path, commit_sha: str) -> None:
    """Persist updater state atomically so partial writes are never accepted."""
    temporary_path = state_path.with_name(f"{state_path.name}.tmp")
    temporary_path.write_text(
        json.dumps(
            {
                "commit_sha": commit_sha,
                "updated_at": time.time(),
                "snooze_until": 0,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    temporary_path.replace(state_path)


def _change_update_state(state_path: Path, change) -> None:
    """Save ``change(state)`` and keep everything it does not touch."""
    try:
        state = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        state = None
    state = change(state if isinstance(state, dict) else {})
    temporary_path = state_path.with_name(f"{state_path.name}.tmp")
    try:
        temporary_path.write_text(json.dumps(state, indent=2), encoding="utf-8")
        temporary_path.replace(state_path)
    except OSError:
        pass


def _record_current_revision(state_path: Path, commit_sha: str) -> None:
    """Remember that the installed sprites match a commit, so that the next check
    can stop at comparing commits. Nothing was installed: the date and snooze stay."""

    def matches(state):
        state = {**state, "commit_sha": commit_sha}
        state.pop("unverified", None)
        return state

    _change_update_state(state_path, matches)


def mark_sprites_unverified(dest_dir: Path) -> None:
    """The sprites came from a ZIP of unknown age, so the recorded commit may not
    describe them. It still tells which files are obsolete."""
    state_path = dest_dir.parent / "sprites_update_state.json"
    if state_path.exists():
        _change_update_state(state_path, lambda state: {**state, "unverified": True})


def _fetch_remote_files(commit_sha: str) -> dict[str, str]:
    response = get_sprite_metadata(f"git/trees/{commit_sha}?recursive=1", timeout=15)
    response.raise_for_status()
    tree_data = response.json()
    if not isinstance(tree_data, dict):
        raise ValueError("Invalid GitHub tree response.")
    if tree_data.get("truncated"):
        raise ValueError("GitHub Git Tree response was truncated.")
    remote_tree = tree_data.get("tree")
    if not isinstance(remote_tree, list):
        raise ValueError("Invalid GitHub tree response.")

    remote_files = {}
    for item in remote_tree:
        if not isinstance(item, dict) or item.get("type") != "blob":
            continue
        path = item.get("path")
        sha = item.get("sha")
        if (
            isinstance(path, str)
            and isinstance(sha, str)
            and _is_managed_sprite_path(path)
        ):
            remote_files[path] = sha
    return remote_files


def apply_sprite_changes(
    added,
    modified,
    deleted,
    remote_sha,
    dest_dir: Path,
    progress=lambda percent: None,
    status=lambda message: None,
    is_cancelled=lambda: False,
) -> tuple[bool, str]:
    """Download the added and modified sprites and remove the obsolete ones.

    Runs on a worker thread and returns ``(success, message)``. The new revision is
    recorded only when every file is in place, so a run that stopped halfway shows
    up as an update again.
    """
    total_files = len(added) + len(modified)
    total_operations = total_files + len(deleted)
    completed_operations = 0

    dest_dir.mkdir(parents=True, exist_ok=True)

    # 1. Download added & modified files
    with requests.Session() as session:
        for i, path in enumerate([*added, *modified]):
            if is_cancelled():
                return False, "Update cancelled."
            if not _is_managed_sprite_path(path):
                return False, f"Unsafe sprite path rejected: {path}"

            status(f"Downloading ({i + 1}/{total_files}): {path}")
            progress(int((completed_operations / total_operations) * 95))
            url = f"https://raw.githubusercontent.com/h0tp-ftw/ankimon-sprites/{remote_sha}/{path}"

            for _attempt in range(3):
                if is_cancelled():
                    return False, "Update cancelled."
                try:
                    response = session.get(url, timeout=15)
                    response.raise_for_status()
                    dest_file = dest_dir / path
                    dest_file.parent.mkdir(parents=True, exist_ok=True)
                    dest_file.write_bytes(response.content)
                    break
                except Exception:
                    time.sleep(1)
            else:
                return False, f"Failed to download sprite: {path}"

            completed_operations += 1
            progress(int((completed_operations / total_operations) * 95))

    # 2. Clean up files confirmed obsolete by the previous remote revision.
    for path in deleted:
        if is_cancelled():
            return False, "Update cancelled."
        if not _is_managed_sprite_path(path):
            return False, f"Unsafe sprite path rejected: {path}"
        file_path = dest_dir / path
        if file_path.exists():
            try:
                file_path.unlink()
            except OSError as exc:
                return False, f"Failed to remove obsolete sprite {path}: {exc}"
        completed_operations += 1
        progress(int((completed_operations / total_operations) * 95))

    # 3. Record success only after every file operation completed.
    if is_cancelled():
        return False, "Update cancelled."
    status("Saving sprite update state...")
    try:
        _write_update_state(dest_dir.parent / "sprites_update_state.json", remote_sha)
    except OSError as exc:
        return False, f"Failed to save sprite update state: {exc}"
    progress(100)
    return True, f"Successfully updated {total_files} sprites."


class SpriteUpdateDiffThread(QThread):
    """Runs apply_sprite_changes for a sprite update of its own, which can be cancelled."""

    progress_signal = pyqtSignal(int)
    status_signal = pyqtSignal(str)
    finished_signal = pyqtSignal(bool, str)

    def __init__(self, added, modified, deleted, remote_sha, dest_dir: Path):
        super().__init__()
        self.added = added
        self.modified = modified
        self.deleted = deleted
        self.remote_sha = remote_sha
        self.dest_dir = dest_dir
        self._is_cancelled = False

    def cancel(self):
        self._is_cancelled = True

    def run(self):
        self.finished_signal.emit(
            *apply_sprite_changes(
                self.added,
                self.modified,
                self.deleted,
                self.remote_sha,
                self.dest_dir,
                self.progress_signal.emit,
                self.status_signal.emit,
                lambda: self._is_cancelled,
            )
        )


def update_sprites_with_version(progress, status) -> Optional[bool]:
    """Bring the sprites up to date right after a new version was installed.

    Runs in that install's worker. Returns True when sprites were updated, None when
    there was nothing to do, and False when it didn't work. The version is in place
    by then, so this never raises. A player without any sprites is left alone: the
    first download is a choice of its own (download_sprites.py).
    """
    try:
        dest_dir = Path(user_path_sprites)
        status("Checking for new sprites")
        found = calculate_sprite_diff(dest_dir, keep_custom=True)
        if found["status"] == "up_to_date":
            return None
        if found["status"] != "update_available":
            return False
        if not found["new"]:
            return None
        success, _message = apply_sprite_changes(
            found["added"],
            found["modified"],
            found["deleted"],
            found["remote_sha"],
            dest_dir,
            progress,
            lambda message: status(
                re.sub(r"^Downloading (\(.*?\)).*", r"Updating sprites \1", message)
            ),
        )
        return success
    except Exception as error:
        if services.logger is not None:
            services.logger.log("error", f"Could not update the sprites: {error}")
        return False


def refresh_sprites() -> None:
    """Show the new files. Also after a run that failed: it may have replaced some."""
    from ..functions.sprite_functions import _clear_sprite_cache
    from ..utils import clear_utils_caches

    _clear_sprite_cache()
    clear_utils_caches()


def get_local_sprites_manifest(dest_dir: Path) -> dict:
    """Retrieves local sprite files mapping to their Git blob SHAs, leveraging a size/mtime cache file."""
    manifest_path = dest_dir.parent / "sprites_local_manifest.json"
    cached_files = {}
    if manifest_path.exists():
        try:
            cached_files = json.loads(manifest_path.read_text(encoding="utf-8")).get(
                "files", {}
            )
        except Exception:
            pass

    local_files = {}
    changed = False

    if dest_dir.exists():
        for root, dirs, files in os.walk(dest_dir):
            for f in files:
                full_path = Path(root) / f
                rel_path = str(full_path.relative_to(dest_dir)).replace("\\", "/")
                if not _is_managed_sprite_path(rel_path):
                    continue

                try:
                    stat_info = full_path.stat()
                    mtime = stat_info.st_mtime
                    size = stat_info.st_size

                    # Leverage cache if size and mtime match
                    cache_entry = cached_files.get(rel_path)
                    if (
                        cache_entry
                        and cache_entry.get("mtime") == mtime
                        and cache_entry.get("size") == size
                    ):
                        local_files[rel_path] = cache_entry["sha"]
                    else:
                        hasher = hashlib.sha1()
                        hasher.update(f"blob {size}\0".encode("utf-8"))
                        with open(full_path, "rb") as fh:
                            while chunk := fh.read(1024 * 1024):
                                hasher.update(chunk)
                        sha = hasher.hexdigest()
                        local_files[rel_path] = sha
                        cached_files[rel_path] = {
                            "mtime": mtime,
                            "size": size,
                            "sha": sha,
                        }
                        changed = True
                except Exception:
                    pass

        # Cleanup removed files from cache
        to_remove = [p for p in cached_files if p not in local_files]
        if to_remove:
            for p in to_remove:
                del cached_files[p]
            changed = True

        if changed:
            try:
                manifest_path.write_text(
                    json.dumps({"files": cached_files}, indent=2), encoding="utf-8"
                )
            except Exception:
                pass

    return local_files


def calculate_sprite_diff(
    dest_dir: Path,
    silent: bool = False,
    ignore_snooze: bool = False,
    progress_callback=None,
    keep_custom: bool = False,
) -> dict:
    """Calculates local file Git SHA-1 hashes and diffs them against the remote repository tree.

    ``keep_custom`` leaves out pictures that the player replaced with their own. For
    updates that Ankimon finds by itself. A check by hand lists them all.
    """

    def report_progress(percent, message):
        if progress_callback:
            progress_callback(percent, message)

    def is_rate_limited(error):
        response = getattr(error, "response", None)
        if response is None:
            return False
        status = getattr(response, "status_code", None)
        headers = getattr(response, "headers", {})
        body = ""
        try:
            body = response.text.lower()
        except Exception:
            pass
        return (
            status == 429
            or (status == 403 and headers.get("X-RateLimit-Remaining") == "0")
            or "rate limit" in body
            or "secondary rate" in body
        )

    try:
        # Read local state first to check for active snooze.
        local_sha = None
        snooze_until = None
        verified = True
        state_path = dest_dir.parent / "sprites_update_state.json"
        if state_path.exists():
            try:
                state_data = json.loads(state_path.read_text(encoding="utf-8"))
                if isinstance(state_data, dict):
                    verified = not state_data.get("unverified")
                    local_sha = state_data.get("commit_sha")
                    snooze_until = state_data.get("snooze_until")
            except (OSError, ValueError):
                pass

        # Check if update prompts are currently snoozed and exit early without network requests
        if (
            not ignore_snooze
            and silent
            and isinstance(snooze_until, (int, float))
            and time.time() < snooze_until
        ):
            report_progress(100, "Sprite update check is snoozed.")
            return {"status": "snoozed", "remote_sha": local_sha}

        # 1. Fetch latest remote commit SHA
        report_progress(5, "Checking the latest sprite revision...")
        res = get_sprite_metadata("commits/main", timeout=10, fresh=ignore_snooze)
        res.raise_for_status()
        commit_data = res.json()
        remote_sha = commit_data.get("sha") if isinstance(commit_data, dict) else None
        if not isinstance(remote_sha, str) or not remote_sha:
            report_progress(100, "Sprite revision check failed.")
            return {
                "status": "error",
                "error": "Invalid API response for latest commit.",
            }
        # The sprite set has no version number, so its date stands in for one.
        commit = commit_data.get("commit")
        committer = commit.get("committer") if isinstance(commit, dict) else None
        remote_date = committer.get("date") if isinstance(committer, dict) else None
        report_progress(20, "Latest sprite revision found.")

        # If SHA matches and sprites exist, we are up to date.
        # Bypass this shortcut on manual checks (where ignore_snooze=True) to allow verification/repair.
        if not ignore_snooze and verified and local_sha == remote_sha:
            report_progress(100, "Sprites are already up to date.")
            return {
                "status": "up_to_date",
                "remote_sha": remote_sha,
                "remote_date": remote_date,
            }

        # 2. Fetch the current managed sprite set.
        report_progress(30, "Fetching the remote sprite manifest...")
        remote_files = _fetch_remote_files(remote_sha)

        # Fetch local file SHA mappings using cache.
        report_progress(65, "Comparing installed sprites...")
        local_files = get_local_sprites_manifest(dest_dir)

        added = sorted(path for path in remote_files if path not in local_files)
        modified = sorted(
            path
            for path, remote_file_sha in remote_files.items()
            if path in local_files and local_files[path] != remote_file_sha
        )
        # A newer set for sprites the player has. Otherwise the check found files to
        # repair, or a player who never downloaded any.
        is_new = bool(local_files) and (local_sha != remote_sha or not verified)

        # Delete only files proven to belong to the previously installed revision.
        # Unknown local files are user data and must not be inferred as obsolete.
        previous_remote_files = {}
        obsolete_known = True
        if isinstance(local_sha, str) and local_sha:
            if local_sha == remote_sha:
                previous_remote_files = remote_files
            else:
                try:
                    report_progress(85, "Checking for obsolete sprites...")
                    previous_remote_files = _fetch_remote_files(local_sha)
                except Exception:
                    previous_remote_files = {}
                    obsolete_known = False
        deleted = sorted(
            path
            for path in previous_remote_files
            if path not in remote_files and path in local_files
        )

        if keep_custom and not obsolete_known:
            report_progress(100, "Sprite update check failed.")
            return {"status": "error", "error": "The installed set is unknown."}
        if keep_custom and verified and previous_remote_files:
            # What differs from the set it came with is the player's own picture.
            modified = [
                path
                for path in modified
                if local_files[path] == previous_remote_files.get(path)
            ]

        if not added and not modified and not deleted:
            if obsolete_known and not (verified and local_sha == remote_sha):
                _record_current_revision(state_path, remote_sha)
            report_progress(100, "Sprites are already up to date.")
            return {
                "status": "up_to_date",
                "remote_sha": remote_sha,
                "remote_date": remote_date,
            }

        report_progress(100, "Sprite update check complete.")
        return {
            "status": "update_available",
            "new": is_new,
            "added": added,
            "modified": modified,
            "deleted": deleted,
            "remote_sha": remote_sha,
            "remote_date": remote_date,
        }
    except Exception as e:
        report_progress(100, "Sprite update check failed.")
        return {
            "status": "error",
            "error": str(e),
            "rate_limited": is_rate_limited(e),
        }


def check_for_new_sprites() -> None:
    """Look for new sprites after a profile opens. Nothing pops up: they are marked
    in the menus (update_notice.py) and wait in the Update Manager."""
    from aqt import mw

    from .. import update_notice
    from ..background_ops import run_query

    profile_col = getattr(mw, "col", None)
    generation = getattr(services, "_background_generation", 0)

    def check():
        return calculate_sprite_diff(
            Path(user_path_sprites), silent=True, keep_custom=True
        )

    def done(found):
        if (
            profile_col is None
            or mw.col is not profile_col
            or generation != getattr(services, "_background_generation", 0)
        ):
            return
        if found["status"] == "update_available" and found["new"]:
            update_notice.set_waiting("sprites", found)
        elif found["status"] == "error":
            failed(found.get("error"))

    def failed(error):
        if services.logger is not None:
            services.logger.log("info", f"Sprite update check failed: {error}")

    run_query(check, done, failed)
