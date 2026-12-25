"""Run python3 scripts/engine_manifest.py after changing the engine gitlink.

Hash the staged commit, independent of the local engine's edits, caches and
line endings. The source ZIP omits the submodule but includes this manifest.
"""

import hashlib
import io
import json
from pathlib import Path
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "src/Ankimon/poke_engine"
MANIFEST = ENGINE.parent / "data_files/poke_engine_manifest.json"


def engine_archive():
    commit = subprocess.check_output(
        ["git", "rev-parse", ":src/Ankimon/poke_engine"], cwd=ROOT, text=True
    ).strip()
    return subprocess.check_output(
        ["git", "-c", "core.autocrlf=false", "archive", "--format=zip", commit],
        cwd=ENGINE,
    )


def manifest(archive):
    with zipfile.ZipFile(io.BytesIO(archive)) as bundle:
        return {
            "commit": bundle.comment.decode("ascii"),
            "files": {
                name: hashlib.sha256(bundle.read(name)).hexdigest()
                for name in bundle.namelist()
                if not name.endswith("/")
            },
        }


if __name__ == "__main__":
    contents = json.dumps(manifest(engine_archive()), indent=2, sort_keys=True)
    MANIFEST.write_text(contents + "\n", encoding="utf-8")
