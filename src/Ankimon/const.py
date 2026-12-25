gen_ids = {
    "gen_1": 151,
    "gen_2": 251,
    "gen_3": 386,
    "gen_4": 493,
    "gen_5": 649,
    "gen_6": 721,
    "gen_7": 809,
    "gen_8": 905,
    "gen_9": 1025
}

# total generations implemented by Ankimon
total_generations = 9

# What the reviewer calls a Pokémon's status. "fighting" is the normal state, so it
# has no name here and shows nothing.
status_names = {
    "brn": "Burned",
    "frz": "Frozen",
    "par": "Paralysis",
    "psn": "Poisoned",
    "tox": "Badly poisoned",
    "slp": "Asleep",
    "confusion": "Confusion",
    "flinching": "Flinching",
    "fainted": "Fainted",
}

# Why a Pokémon with a "gift_id" has no trade code. pc.js says it too.
GIFT_IS_KEPT = "This was a gift from a maintainer, so it can't be traded."

# Get the profile folder. Guarded so const imports headless (no Anki): the
# profile name is only meaningful inside Anki, and is None in the agent harness.
from pathlib import Path
try:
    from aqt import mw
    profilename = mw.pm.name
except Exception:
    profilename = None
#profilefolder = Path(mw.pm.profileFolder())
#mediafolder = Path(mw.col.media.dir())
