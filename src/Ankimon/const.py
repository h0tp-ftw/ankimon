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

# Dedicated non-colliding generation & species ID namespace for Super Mariomon
# (keeps Pokemon Gens 10..199 and species IDs < 20000 open for future mainline games).
MARIOMON_GEN_ID = 200
MARIOMON_MIN_ID = 20001
MARIOMON_MAX_ID = 20162


def all_gen_setting_keys() -> list[str]:
    """Return every per-generation settings key derived from ``gen_ids`` plus Mariomon."""
    return [f"misc.gen{k.split('_')[1]}" for k in gen_ids] + ["misc.mariomon"]


#to create status symbols
# Define the background and outline colors for each status
status_colors_label = {
    "burned": {"background": "#FF4500", "outline": "#C13500"},
    "frozen": {"background": "#ADD8E6", "outline": "#91B0C0"},
    "paralysis": {"background": "#FFFF00", "outline": "#CCCC00"},
    "poisoned": {"background": "#A020F0", "outline": "#8000C0"},
    "asleep": {"background": "#FFC0CB", "outline": "#D895A1"},
    "confusion": {"background": "#FFA500", "outline": "#CC8400"},
    "flinching": {"background": "#808080", "outline": "#666666"},
    "fainted": {"background": "#000000", "outline": "#000000", "text_color": "#FFFFFF"},
}

status_colors_html = {
    "brn": {"background": "#FF4500", "outline": "#C13500", "plain_text_color": "#000000", "name": "Burned"},
    "frz": {"background": "#ADD8E6", "outline": "#91B0C0", "plain_text_color": "#000000", "name": "Frozen"},
    "par": {"background": "#FFFF00", "outline": "#CCCC00", "plain_text_color": "#000000", "name": "Paralysis"},
    "psn": {"background": "#A020F0", "outline": "#8000C0", "plain_text_color": "#000000", "name": "Poisoned"},
    "tox": {"background": "#A545FF", "outline": "#842BFF", "plain_text_color": "#000000", "name": "Badly Poisoned"},
    "slp": {"background": "#FFC0CB", "outline": "#D895A1", "plain_text_color": "#000000", "name": "Asleep"},
    "confusion": {"background": "#FFA500", "outline": "#CC8400", "plain_text_color": "#000000", "name": "Confusion"},
    "flinching": {"background": "#808080", "outline": "#666666", "plain_text_color": "#000000", "name": "Flinching"},
    "fainted": {"background": "#000000", "outline": "#000000", "text_color": "#FFFFFF", "plain_text_color": "#000000", "name": "Fainted"},
    "fighting": {"background": "#C03028", "outline": "#7D1F1A", "plain_text_color": "#000000", "name": "Battling"},
}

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
