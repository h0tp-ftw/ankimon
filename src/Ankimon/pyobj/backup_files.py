import os
import shutil
import stat
import sys
from datetime import datetime
import json
from aqt.utils import showInfo
from ..save_import import _is_file_lock_error, _retry_on_file_lock
from ..services import services
from ..resources import (
    mypokemon_path,
    mainpokemon_path,
    itembag_path,
    badgebag_path,
    user_path_credentials,
    backup_root,
    user_path,
)

# Define backup directory and files to back up
backup_folders = [os.path.join(backup_root, f"backup_{i}") for i in range(1, 4)]
files_to_backup = [
    mypokemon_path,
    mainpokemon_path,
    itembag_path,
    badgebag_path,
    user_path_credentials,
    user_path / "ankimon.db",
    user_path / "ankimonDEV.db",
]  # Adjust as needed


def create_backup_folder(folder_path):
    """Creates a complete, timestamped backup at ``folder_path``, or none at all.

    The copy is built beside it and renamed once finished. A half-made backup_1
    would carry today's date and put off the next attempt for two weeks.
    """
    # Checkpoint the active database first so WAL frames are flushed to the
    # main DB file before the single-file copy below.
    if services.db is not None:
        try:
            services.db.execute("PRAGMA wal_checkpoint(TRUNCATE);")
        except Exception:
            pass

    staging = f"{folder_path}.partial"
    _delete_backup(staging)  # Left over if an earlier attempt was cut off
    os.makedirs(staging)
    try:
        # Create a timestamp file
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with open(os.path.join(staging, "backup_info.txt"), "w") as f:
            f.write(f"Backup created on: {timestamp}")

        # Copy the files into the new backup folder
        for file in files_to_backup:
            if os.path.exists(file):
                shutil.copy(file, staging)

        _retry_on_file_lock(lambda: os.rename(staging, folder_path))
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise


def _clear_read_only_and_retry(function, path, error):
    """``shutil.rmtree`` error handler: Windows won't delete read-only entries."""
    if function not in (os.unlink, os.remove, os.rmdir):
        # onexc passes the exception, onerror an exc_info tuple.
        raise error[1] if isinstance(error, tuple) else error
    os.chmod(path, os.stat(path).st_mode | stat.S_IWRITE)
    function(path)


def _delete_backup(folder_path):
    """Delete a backup folder, including read-only entries, waiting out brief locks."""
    # Python 3.12 renamed the handler argument; Anki ships versions on both sides.
    handler = "onexc" if sys.version_info >= (3, 12) else "onerror"

    def delete():
        if os.path.exists(folder_path):
            shutil.rmtree(folder_path, **{handler: _clear_read_only_and_retry})

    _retry_on_file_lock(delete)


def rotate_backups():
    """Free backup_1 by shifting older backups up, deleting backup_3 if needed.

    If this raises, the remaining backups are kept and the next call continues
    from there.
    """
    # Shift only as far as the first empty slot, so a rotation that stopped
    # halfway doesn't cost another backup when it resumes.
    free = 0
    while free < len(backup_folders) and os.path.exists(backup_folders[free]):
        free += 1
    if free == len(backup_folders):
        free -= 1
        _delete_backup(backup_folders[free])

    # Rename only: shutil.move would fall back to copying a locked folder.
    for i in range(free, 0, -1):
        _retry_on_file_lock(
            lambda i=i: os.rename(backup_folders[i - 1], backup_folders[i])
        )


def is_backup_needed():
    """Checks if a new backup is required (every two weeks)."""
    if not os.path.exists(backup_folders[0]):
        return True  # No backups exist, so we need one

    with open(os.path.join(backup_folders[0], "backup_info.txt"), "r") as f:
        date_str = f.readline().replace("Backup created on: ", "").strip()
        last_backup_date = datetime.strptime(date_str, "%Y-%m-%d %H:%M:%S")

    return (
        datetime.now() - last_backup_date
    ).days >= 14  # Check if 2 weeks have passed


def run_backup():
    """Main function to run the backup process."""
    if is_backup_needed():
        try:
            rotate_backups()
            create_backup_folder(backup_folders[0])
        except OSError as error:
            # Only Windows refusing access is worth waiting out quietly. Anything
            # else, such as a full disk, is reported by the startup code.
            if not _is_file_lock_error(error):
                raise
            services.logger.log(
                "warning",
                f"Startup backup skipped, retrying at the next startup: {error}",
            )
            return
        services.logger.log("game", "New backup created successfully.")
    else:
        services.logger.log("game", "No backup needed yet.")
