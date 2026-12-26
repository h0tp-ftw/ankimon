"""Data layer for the Profile + Team screens.

Plain (non-Qt) helper so the unified shell (``ankimon_items_web/shop_obj.py``)
can host the Profile and Team screens without duplicating their data logic.
Reads/writes the trainer card, captured-Pokémon DB and settings; builds the
payloads the profile.js / team.js pages consume.
"""

import json
import re

from ..functions.gift_lock import UNLOCK_LEVEL, why_locked
from ..services import services

from ..utils import get_all_sprites, POKEMON_NAME_LOOKUP
from ..resources import trainer_sprites_path

MAX_TEAM_SIZE = 6

# Base species that legitimately end in "mega" / "max" and are NOT form names.
_NOT_FORMS = {"yanmega"}


def _capitalize_name(s):
    """Capitalize the first letter of each word segment, preserving separators
    (so "mr-mime" -> "Mr-Mime", "dragonite" -> "Dragonite")."""
    return re.sub(
        r"(^|[\s\-/])([a-z])", lambda m: m.group(1) + m.group(2).upper(), str(s)
    )


def _local_species_name(internal_name, pokedex_id):
    """Localized species name for the current language; English fallback."""
    fallback = format_pokemon_name(internal_name or "?")
    try:
        lang = int(services.settings.get("misc.language", 9))
        if lang == 9:
            return fallback
        from ..functions.pokedex_functions import (
            get_pokemon_diff_lang_name,
            search_pokedex,
        )

        if not pokedex_id and internal_name:
            pokedex_id = search_pokedex(internal_name, "id") or search_pokedex(
                internal_name, "num"
            )
        if pokedex_id:
            loc = get_pokemon_diff_lang_name(int(pokedex_id), lang)
            if loc and loc != "No Translation in this language":
                return loc
    except Exception:
        pass
    return fallback


def _parse_iv(raw):
    """IVs from a ``json_extract(data, '$.iv')`` column, or None if unusable."""
    try:
        iv = json.loads(raw)
    except (TypeError, ValueError):
        return None
    return iv if isinstance(iv, dict) else None


def _local_type_labels(english_types):
    """Localized labels parallel to the (English, logic-keyed) type list."""
    try:
        from ..localized_text import type_name

        return [type_name(t, str(t)) for t in (english_types or []) if t]
    except Exception:
        return list(english_types or [])


def _species_name(s):
    """Canonical species display name via the shared utils.POKEMON_NAME_LOOKUP
    (single source of truth — e.g. "mrmime" -> "Mr. Mime"), falling back to
    segment-wise capitalization for names the lookup doesn't cover."""
    s = str(s)
    key = s.replace(" ", "").replace("-", "").replace("_", "").lower()
    return POKEMON_NAME_LOOKUP.get(key) or _capitalize_name(s)


def format_pokemon_name(raw):
    """Display name for a Pokémon. Reformats stored form names like
    "baxcaliburmega" -> "Mega Baxcalibur", "xgmax" -> "Gmax X"; the plain
    species name is resolved through the shared canonical lookup
    (utils.POKEMON_NAME_LOOKUP). Yanmega (a real base species) is left alone."""
    if not raw:
        return ""
    s = str(raw)
    low = s.lower()
    if low not in _NOT_FORMS:
        m = re.match(r"^(.+?)mega([xy])$", low)
        if m:
            return "Mega " + _species_name(m.group(1)) + " " + m.group(2).upper()
        m = re.match(r"^(.+?)mega$", low)
        if m:
            return "Mega " + _species_name(m.group(1))
        m = re.match(r"^(.+?)gigantamax$", low)
        if m:
            return "Gigantamax " + _species_name(m.group(1))
        m = re.match(r"^(.+?)gmax$", low)
        if m:
            return "Gmax " + _species_name(m.group(1))
    from ..functions.pokedex_functions import format_lore_name

    return format_lore_name(_species_name(s))


# ------------------------------------------------------------------
# Trainer-sprite descriptions for the sprite-picker modal. ~1400 sprites are
# named like "acetrainerf-gen6xy"; this turns each into a pretty label
# ("Ace Trainer"), a generation/variant sublabel ("Gen 6 XY"), a browsing
# category and a gender ("m"/"f"/""). Gender is a FILTER only — it is never
# shown in the label (both sexes read the same).
# ------------------------------------------------------------------
_SPRITE_GEN_RE = re.compile(r"^gen(\d+)([a-z0-9]*)$")

_SPRITE_VARIANT = {
    "rb": "RB",
    "rby": "RBY",
    "jp": "JP",
    "rs": "RS",
    "dp": "DP",
    "pt": "Pt",
    "bw": "BW",
    "bw2": "BW2",
    "xy": "XY",
    "oras": "ORAS",
    "frlg": "FRLG",
    "lgpe": "LGPE",
    "usum": "USUM",
    "sm": "SM",
    "hgss": "HGSS",
    "gs": "GS",
    "champion": "Champion",
    "title": "Title",
    "kanto": "Kanto",
    "johto": "Johto",
    "two": "II",
    "main": "Main",
    "c": "C",
    "masters": "Masters",
    "anime": "Anime",
    "casual": "Casual",
    "s": "Scarlet",
    "v": "Violet",
    "pwt": "PWT",
    "isekai": "Isekai",
    "shuffle": "Shuffle",
}
_SPRITE_VKEYS = sorted(_SPRITE_VARIANT, key=len, reverse=True)

# Greedy word-split vocabulary: compound class names → spaced display form.
# Longest match wins, so whole compounds ("acetrainer") beat their pieces; a
# token is only split if the WHOLE thing is consumed, so single-word named
# characters ("misty") fall back to plain capitalization and aren't mangled.
_SPRITE_VOCAB = {
    "acetrainer": "Ace Trainer",
    "cooltrainer": "Cool Trainer",
    "blackbelt": "Black Belt",
    "birdkeeper": "Bird Keeper",
    "bugcatcher": "Bug Catcher",
    "schoolkid": "School Kid",
    "richboy": "Rich Boy",
    "supernerd": "Super Nerd",
    "youngcouple": "Young Couple",
    "aromalady": "Aroma Lady",
    "parasollady": "Parasol Lady",
    "dragontamer": "Dragon Tamer",
    "ruinmaniac": "Ruin Maniac",
    "pokemaniac": "Poké Maniac",
    "pokefan": "Poké Fan",
    "pokemonbreeder": "Pokémon Breeder",
    "pokemonranger": "Pokémon Ranger",
    "battlegirl": "Battle Girl",
    "ltsurge": "Lt. Surge",
    "hexmaniac": "Hex Maniac",
    "ninjaboy": "Ninja Boy",
    "kimonogirl": "Kimono Girl",
    "officeworker": "Office Worker",
    "risingstar": "Rising Star",
    "rollerskater": "Roller Skater",
    "crushgirl": "Crush Girl",
    "securitycorps": "Security Corps",
    "skytrainer": "Sky Trainer",
    "rocketexecutive": "Rocket Executive",
    "aetherfoundation": "Aether Foundation",
    "aetheremployee": "Aether Employee",
    "leaguestaff": "League Staff",
    "scubadiver": "Scuba Diver",
    "streetthug": "Street Thug",
    "depotagent": "Depot Agent",
    "firebreather": "Fire Breather",
    "nurseryaide": "Nursery Aide",
    "furisodegirl": "Furisode Girl",
    "fairytalegirl": "Fairy Tale Girl",
    "schoolgirl": "School Girl",
    "youngathlete": "Young Athlete",
    "poffincook": "Poffin Cook",
    # multi-word named characters
    "cedricjuniper": "Cedric Juniper",
    "crasherwake": "Crasher Wake",
    "jessiejames": "Jessie & James",
    "tateandliza": "Tate & Liza",
    "shadowtriad": "Shadow Triad",
    "pearlclanmember": "Pearl Clan Member",
    "diamondclanmember": "Diamond Clan Member",
    "pokemoncenterlady": "Pokémon Center Lady",
    # atomic pieces (compounds above win via longest-match)
    "triathlete": "Triathlete",
    "biker": "Biker",
    "runner": "Runner",
    "swimmer": "Swimmer",
    "trainer": "Trainer",
    "couple": "Couple",
    "grunt": "Grunt",
    "worker": "Worker",
    "star": "Star",
    "snow": "Snow",
    "skater": "Skater",
    "team": "Team",
    "aqua": "Aqua",
    "magma": "Magma",
    "rocket": "Rocket",
    "skull": "Skull",
    "flare": "Flare",
    "galactic": "Galactic",
    "plasma": "Plasma",
    "yell": "Yell",
    "girl": "Girl",
    "boy": "Boy",
    "jr": "Jr.",
}
_SPRITE_VKEYS_WORDS = sorted(_SPRITE_VOCAB, key=len, reverse=True)

# Inherently single-gender classes that don't follow the …f / …m sibling
# convention — supplements the data-driven gender detection below.
_SPRITE_FEMALE_ROLES = {
    "lass",
    "beauty",
    "madame",
    "lady",
    "nurse",
    "idol",
    "waitress",
    "kimonogirl",
    "cowgirl",
    "showgirl",
    "crushgirl",
    "policewoman",
    "battlegirl",
    "aromalady",
    "parasollady",
    "beautician",
    "furisodegirl",
    "fairytalegirl",
    "schoolgirl",
    "picnicker",
}
_SPRITE_MALE_ROLES = {
    "youngster",
    "gentleman",
    "blackbelt",
    "richboy",
    "cueball",
    "fisherman",
    "policeman",
    "cameraman",
    "ninjaboy",
    "sailor",
    "biker",
    "bugcatcher",
    "burglar",
    "gambler",
    "guitarist",
    "schoolboy",
}

# (category, keyword substrings) — first match wins; unmatched → "Characters"
# (the big bucket of named people, browsed via search).
_SPRITE_CATEGORIES = [
    ("Medical", ("nurse", "doctor", "medic", "joy")),
    (
        "Science",
        ("scientist", "supernerd", "nerd", "engineer", "researcher", "professor"),
    ),
    (
        "Mystic",
        (
            "psychic",
            "hex",
            "medium",
            "channeler",
            "mystic",
            "fortune",
            "seer",
            "witch",
            "shaman",
            "sage",
            "monk",
            "cultist",
        ),
    ),
    (
        "Athletic",
        (
            "blackbelt",
            "battlegirl",
            "swimmer",
            "hiker",
            "fisherman",
            "sailor",
            "biker",
            "cyclist",
            "crusher",
            "karate",
            "wrestler",
            "jogger",
            "runner",
            "tuber",
            "skier",
            "roughneck",
            "cueball",
            "athlete",
            "boarder",
        ),
    ),
    (
        "Outdoors",
        (
            "bugcatcher",
            "birdkeeper",
            "camper",
            "picnicker",
            "ranger",
            "aromalady",
            "gardener",
            "worker",
            "ruinmaniac",
            "dragontamer",
            "hunter",
            "farmer",
            "breeder",
            "kindler",
            "backpacker",
            "collector",
        ),
    ),
    (
        "Performer",
        (
            "guitarist",
            "artist",
            "juggler",
            "dancer",
            "musician",
            "comedian",
            "idol",
            "singer",
            "painter",
            "actor",
            "actress",
            "entertainer",
            "performer",
            "magician",
            "clown",
            "poet",
        ),
    ),
    (
        "Youth",
        (
            "youngster",
            "lass",
            "schoolkid",
            "twins",
            "preschooler",
            "child",
            "student",
            "youngcouple",
            "schoolboy",
            "schoolgirl",
            "kindergarten",
        ),
    ),
    (
        "Elegant",
        (
            "lady",
            "madame",
            "gentleman",
            "richboy",
            "socialite",
            "butler",
            "maid",
            "parasollady",
            "aristocrat",
            "noble",
            "beauty",
            "waiter",
            "waitress",
            "rich",
        ),
    ),
    (
        "Official",
        (
            "policeman",
            "officer",
            "guard",
            "soldier",
            "grunt",
            "rocket",
            "aqua",
            "magma",
            "galactic",
            "plasma",
            "flare",
            "skull",
            "yell",
            "admin",
            "interviewer",
            "cameraman",
        ),
    ),
    (
        "Trainer",
        (
            "acetrainer",
            "cooltrainer",
            "pokefan",
            "pokemaniac",
            "veteran",
            "trainer",
            "expert",
            "tamer",
            "gambler",
            "gamer",
            "burglar",
            "tourist",
            "ninjaboy",
        ),
    ),
]
_SPRITE_CATEGORY_ORDER = [
    "Characters",
    "Trainer",
    "Athletic",
    "Outdoors",
    "Youth",
    "Elegant",
    "Mystic",
    "Science",
    "Performer",
    "Official",
    "Medical",
]


def _split_sprite_variant(v):
    """Unpack a run-together variant suffix like 'rbchampion' → 'RB Champion'."""
    out = []
    i = 0
    while i < len(v):
        for k in _SPRITE_VKEYS:
            if v.startswith(k, i):
                out.append(_SPRITE_VARIANT[k])
                i += len(k)
                break
        else:
            rest = v[i:]
            out.append(rest.upper() if len(rest) <= 4 else rest.title())
            break
    return " ".join(out)


def _categorize_sprite(name):
    base = re.sub(r"gen\d+[a-z0-9]*", "", name)
    base = " " + base.replace("-", " ") + " "
    base = re.sub(r"\d+", " ", base).lower()
    for cat, kws in _SPRITE_CATEGORIES:
        for kw in kws:
            if kw in base:
                return cat
    return "Characters"


def _pretty_role(root):
    """Greedy word-split a class root into spaced display form, else capitalize.
    Only used when the WHOLE token is a chain of known words — named characters
    (not in the vocab) fall back to plain capitalization."""
    out = []
    i = 0
    while i < len(root):
        for k in _SPRITE_VKEYS_WORDS:
            if root.startswith(k, i):
                out.append(_SPRITE_VOCAB[k])
                i += len(k)
                break
        else:
            return (root[:1].upper() + root[1:]) if root else root
    return " ".join(out)


def _parse_sprite_gender(role, roles):
    """(gender, root) for a role segment — gender is 'm'/'f'/'' and root is the
    role with any gender suffix stripped. Data-driven (a …f/…m sibling exists)
    with a small curated fallback for inherently single-gender classes."""
    if role.endswith("f") and (role[:-1] in roles or (role[:-1] + "m") in roles):
        return "f", role[:-1]
    if role.endswith("m") and (role[:-1] + "f") in roles:
        return "m", role[:-1]
    if (role + "f") in roles:
        return "m", role
    if role in _SPRITE_FEMALE_ROLES:
        return "f", role
    if role in _SPRITE_MALE_ROLES:
        return "m", role
    return "", role


def _describe_sprite(name, roles):
    """(label, sublabel, gen|None, category, gender) for one sprite filename
    stem. ``roles`` is the set of all first segments. Gender is for filtering
    only and is never appended to the label."""
    parts = name.split("-")
    role = parts[0]
    gender, root = _parse_sprite_gender(role, roles)
    label = _pretty_role(root)

    gen = None
    subs = []
    for p in parts[1:]:
        m = _SPRITE_GEN_RE.match(p)
        if m:
            gen = int(m.group(1))
            var = m.group(2)
            subs.append(
                "Gen " + str(gen) + (" " + _split_sprite_variant(var) if var else "")
            )
        else:
            mm = re.match(r"^([a-z]+)(\d*)$", p)
            if mm:
                txt = _split_sprite_variant(mm.group(1))
                subs.append(txt + (" " + mm.group(2) if mm.group(2) else ""))
            else:
                subs.append(p.title())
    return label, " ".join(subs), gen, _categorize_sprite(name), gender


class ProfileData:
    def __init__(self, addon_dir, trainer_card, settings_obj, logger):
        self.addon_dir = addon_dir
        self.trainer_card = trainer_card
        self.settings_obj = settings_obj
        self.logger = logger
        # Roster is parsed once on first picker open, then reused. Cleared by a
        # successful team save (which can change levels/membership downstream).
        self._roster_cache = None

    # ------------------------------------------------------------------
    # Profile (identity + badge case)
    # ------------------------------------------------------------------
    def get_profile_data(self):
        tc = self.trainer_card
        try:
            tc.refresh()
        except Exception as e:
            print(f"[Ankimon] profile: trainer_card.refresh failed: {e}")

        try:
            sprite_name = self.settings_obj.get("trainer.sprite") or ""
        except Exception:
            sprite_name = ""

        def _safe(getter, default=None):
            try:
                return getter()
            except Exception:
                return default

        # Only what profile.js shows. The favorite and the highest-level Pokémon
        # come from the collection alone: before the first catch, trainer_card
        # holds a placeholder that must not reach the page.
        data = {
            "name": getattr(tc, "trainer_name", "") or "Trainer",
            "sprite_url": (
                f"../addon_sprites/trainers/{sprite_name}.png" if sprite_name else ""
            ),
            "level": _safe(lambda: int(tc.level), 1),
            "xp": _safe(lambda: int(tc.xp), 0),
            "total_xp": _safe(lambda: int(tc.total_xp), 0),
            "xp_for_next_level": _safe(lambda: int(tc.xp_for_next_level()), 0),
            "cash": _safe(lambda: int(tc.cash), 0),
            "favorite": self._favorite_stub(),
            "highest": self._highest_stub(),
            "friendship": self._friendship_stub(),
            "league": getattr(tc, "league", "") or "unranked",
            "team": self._team_member_stubs(),
            "recent": self._recent_catches(),
            "badge_grid": self._badge_grid(),
        }
        data.update(self._collection_stats())
        return data

    def _collection_stats(self):
        """Cheap COUNT/aggregate stats for the profile dashboard."""
        db = services.db

        def _q(fn, default=0):
            try:
                return int(fn() or 0)
            except Exception:
                return default

        # 1. Retrieve caught pokedex IDs. NOTE: db.get_all_pokemon_ids() reads
        # ONLY the live captured_pokemon table. We also merge released history and
        # explicit caught IDs to match Ankidex and ensure released species do not drop
        # out of this count.
        try:
            caught_ids = db.get_all_pokemon_ids() or set()
        except Exception:
            caught_ids = set()

        try:
            cursor = db.execute(
                "SELECT DISTINCT json_extract(data, '$.id') FROM pokemon_history"
            )
            for row in cursor.fetchall():
                if row[0]:
                    try:
                        caught_ids.add(int(row[0]))
                    except (ValueError, TypeError):
                        continue
        except Exception:
            pass

        if hasattr(db, "get_caught_ids"):
            try:
                caught_ids.update(db.get_caught_ids())
            except Exception:
                pass

        # 2. Map all caught IDs to their base species_id (deduplicating Megas, Gmax, and forms)
        from ..functions.pokedex_functions import (
            _load_pokedex_cache,
            search_pokedex_by_id,
            safe_int,
        )

        pokedex = _load_pokedex_cache()
        caught_species = set()

        for pid in caught_ids:
            internal_name = search_pokedex_by_id(pid)
            if internal_name and internal_name in pokedex:
                info = pokedex[internal_name]
                species_id = safe_int(info.get("species_id")) or pid
                caught_species.add(species_id)
            else:
                caught_species.add(pid)

        dex = len(caught_species)

        return {
            "caught": _q(lambda: db.get_pokemon_count()),
            "dex_seen": dex,
            "shinies": _q(lambda: db.get_shiny_count()),
            "highest_level": _q(lambda: self.trainer_card.highest_pokemon_level()),
        }

    def _row_to_stub(self, row):
        """Base {n, sprite} render stub, with s for a shiny and g for a gift, from a
        captured_pokemon row whose first seven columns are pokedex_id, name, shiny, gender, iv, nature, gift_id (or None if
        the row is empty). Shared by the favorite/highest/friendship stubs so the p-dict
        build and sprite resolution live in one place with fixed column
        positions (no per-query index drift)."""
        if not row or not row[1]:
            return None
        p = {
            "id": row[0] or 0,
            "name": row[1],
            "shiny": bool(row[2]),
            "gender": row[3],
            "iv": _parse_iv(row[4]),
            "nature": row[5],
        }
        stub = {"n": _local_species_name(row[1], row[0]), "sprite": self._sprite_url(p)}
        if p["shiny"]:
            stub["s"] = 1
        if row[6]:
            stub["g"] = 1
        return stub

    def _favorite_stub(self):
        """The trainer's main/favorite Pokémon as {n, sprite} (or None)."""
        try:
            row = services.db.execute(
                "SELECT pokedex_id, name, shiny, json_extract(data, '$.gender'), "
                "json_extract(data, '$.iv'), json_extract(data, '$.nature'), "
                "json_extract(data, '$.gift_id') "
                "FROM captured_pokemon WHERE is_main = 1 LIMIT 1"
            ).fetchone()
        except Exception:
            row = None
        return self._row_to_stub(row)

    def _highest_stub(self):
        """The highest-level captured Pokémon as {n, l, sprite} (or None)."""
        try:
            row = services.db.execute(
                "SELECT pokedex_id, name, shiny, json_extract(data, '$.gender'), "
                "json_extract(data, '$.iv'), json_extract(data, '$.nature'), "
                "json_extract(data, '$.gift_id'), level "
                "FROM captured_pokemon WHERE level IS NOT NULL ORDER BY level DESC LIMIT 1"
            ).fetchone()
        except Exception:
            row = None
        stub = self._row_to_stub(row)
        if stub is None:
            return None
        stub["l"] = int(row[7]) if row[7] is not None else 0
        return stub

    def _friendship_stub(self):
        """The highest-friendship captured Pokémon (the trainer's BFF) as
        {n, fr, sprite} (or None). friendship lives in data.$.friendship."""
        try:
            row = services.db.execute(
                "SELECT pokedex_id, name, shiny, json_extract(data, '$.gender'), "
                "json_extract(data, '$.iv'), json_extract(data, '$.nature'), "
                "json_extract(data, '$.gift_id'), "
                "json_extract(data, '$.friendship') AS fr "
                "FROM captured_pokemon WHERE name IS NOT NULL "
                "ORDER BY fr DESC LIMIT 1"
            ).fetchone()
        except Exception:
            row = None
        stub = self._row_to_stub(row)
        if stub is None:
            return None
        try:
            fr_val = int(row[7]) if row[7] is not None else 0
        except (ValueError, TypeError):
            fr_val = 0
        stub["fr"] = fr_val
        return stub

    def _badge_definitions(self):
        """badges.json as ``{id: name}``, read once."""
        definitions = getattr(self, "_badge_defs_cache", None)
        if definitions is None:
            try:
                badges_path = self.addon_dir / "addon_files" / "badges.json"
                with open(badges_path, "r", encoding="utf-8") as f:
                    definitions = json.load(f)
            except Exception as e:
                print(f"[Ankimon] profile: failed to load badges.json: {e}")
                definitions = {}
            self._badge_defs_cache = definitions
        return definitions

    def _badge_descriptions(self):
        """badge_descriptions.json as ``{id: description}``, read once."""
        descriptions = getattr(self, "_badge_descs_cache", None)
        if descriptions is None:
            try:
                desc_path = self.addon_dir / "addon_files" / "badge_descriptions.json"
                with open(desc_path, "r", encoding="utf-8") as f:
                    descriptions = json.load(f)
            except Exception as e:
                print(f"[Ankimon] profile: failed to load badge_descriptions.json: {e}")
                descriptions = {}
            self._badge_descs_cache = descriptions
        return descriptions

    def badge_name(self, badge_id):
        return self._badge_definitions().get(str(badge_id), "")

    def badge_description(self, badge_id):
        return self._badge_descriptions().get(str(badge_id), "")

    def _badge_grid(self):
        """All badges as {id, name, description, sprite, unlocked, secret} for the badge case.

        Badge definitions never change at runtime, so badges.json and
        badge_descriptions.json are cached on the instance — the live refresh
        re-runs this per gameplay event, and re-reading the files each time
        would be wasteful. Only the unlocked set (cheap, from trainer_card) is
        recomputed. Secret badges are left out until they are unlocked, and the
        page doesn't count them, so nothing gives them away."""
        from ..functions.badges_functions import SECRET_BADGES, badge_sprite

        definitions = self._badge_definitions()
        descriptions = self._badge_descriptions()
        unlocked = set()
        try:
            for b in getattr(self.trainer_card, "badges", []) or []:
                unlocked.add(int(b))
        except (TypeError, ValueError):
            pass

        grid = []
        for raw_id, name in definitions.items():
            if not name or name.lower() in ("changed", "add"):
                continue
            try:
                bid = int(raw_id)
            except (TypeError, ValueError):
                continue
            if bid in SECRET_BADGES and bid not in unlocked:
                continue
            grid.append(
                {
                    "id": bid,
                    "name": name,
                    "description": descriptions.get(str(bid), ""),
                    "sprite": badge_sprite(bid),
                    "unlocked": bid in unlocked,
                    "secret": bid in SECRET_BADGES,
                }
            )
        return grid

    # ------------------------------------------------------------------
    # Team data
    # ------------------------------------------------------------------
    def _team_member_stubs(self):
        """Ordered current-team members as lightweight render stubs."""
        return self._read_team()[1]

    @staticmethod
    def _saved_team_ids():
        """Every saved id in order, also one whose Pokémon is gone."""
        rows = services.db.get_team() or []
        return [str(t["individual_id"]) for t in rows if t.get("individual_id")]

    def _read_team(self):
        """The saved ids and a stub for each member that has a Pokémon. The ids are
        None if the team can't be read, which is not the same as an empty team."""
        try:
            ordered_ids = self._saved_team_ids()
            rows = (
                services.db.get_pokemons_by_individual_ids(ordered_ids)
                if ordered_ids
                else []
            )
        except Exception as e:
            print(f"[Ankimon] profile: the team could not be read: {e}")
            return None, []
        by_id = {str(p.get("individual_id")): p for p in rows}

        stubs = []
        for ind_id in ordered_ids:
            p = by_id.get(ind_id)
            if not p:
                continue
            _types = self._pokemon_types(p.get("name"))
            stub = {
                "id": ind_id,
                "p": p.get("id") or 0,
                "n": _local_species_name(p.get("name"), p.get("id")),
                "l": int(p.get("level") or 0),
                "sprite": self._sprite_url(p),
                "types": _types,
                "ti": _local_type_labels(_types),
            }
            if p.get("shiny"):
                stub["s"] = 1
            if p.get("gift_id"):
                stub["g"] = 1
            stubs.append(stub)
        return ordered_ids, stubs

    def _pokemon_types(self, raw_name):
        """Type list (title-cased) for a species — drives the team cards' type
        badges + coverage. Uses the cached pokedex, so it's cheap per member."""
        if not raw_name:
            return []
        try:
            from ..functions.pokedex_functions import search_pokedex

            t = search_pokedex(raw_name, "types")
        except Exception:
            return []
        if not isinstance(t, list):
            return []
        return [str(x).title() for x in t if x]

    def get_member_stats(self, individual_id):
        """On-demand {cp, types} for a Pokémon just dropped into a slot — roster
        stubs omit both to stay light for big collections, so the team card
        fetches them when the Pokémon is added."""
        cp = self._calc_cp(individual_id)
        types = []
        try:
            p = services.db.get_pokemon(individual_id)
            if p:
                types = self._pokemon_types(p.get("name"))
        except Exception:
            pass
        return {"cp": cp, "types": types, "ti": _local_type_labels(types)}

    def _sprite_url(self, p):
        """Web URL for a Pokémon's front sprite, resolved by the addon's own
        sprite logic (which handles Mega/Gmax/forms, shiny and gender — the
        pokedex_id alone is NOT enough for megas). Only call this for small
        sets (team, recent), never the whole collection."""
        try:
            from ..functions.spinda import SPINDA_ID
            from ..functions.sprite_functions import get_relative_sprite_path

            def resolve(kind):
                return get_relative_sprite_path(
                    p.get("id"),
                    bool(p.get("shiny")),
                    (p.get("gender") or "N"),
                    p.get("name"),
                    kind,
                    p,
                )

            if p.get("id") == SPINDA_ID and (
                services.settings.get("gui.gif_in_collection", True)
                or self._team_sprite_mode() == "animated"
            ):
                # The team page derives the animated URL from the static one.
                # Have that file painted; the page falls back until it is told
                # to load it (refreshTeamSprites).
                resolve("gif")
            return resolve("png")
        except Exception as e:
            print(f"[Ankimon] profile: sprite url failed: {e}")
            return None

    def request_spinda_animations(self):
        """Have the missing animations of all caught Spinda painted, for a team
        page that was opened in static mode and is now animated."""
        from ..functions.spinda import SPINDA_ID

        try:
            rows = services.db.execute(
                "SELECT pokedex_id, name, shiny, json_extract(data, '$.gender'), "
                "json_extract(data, '$.iv'), json_extract(data, '$.nature'), "
                "json_extract(data, '$.gift_id') "
                "FROM captured_pokemon WHERE pokedex_id = ?",
                (SPINDA_ID,),
            ).fetchall()
        except Exception as e:
            print(f"[Ankimon] profile: Spinda query failed: {e}")
            return
        for row in rows:
            self._row_to_stub(row)

    def _recent_catches(self):
        """The 6 most recently caught Pokémon as render stubs with resolved
        sprites. Ordered by rowid (row insertion order) DESC — individual_id is
        a random key, so it can't be used for recency; rowid tracks capture
        order since new catches INSERT a new row."""
        try:
            cursor = services.db.execute(
                """
                SELECT individual_id, name, level, pokedex_id, shiny,
                       json_extract(data, '$.gender') AS gender,
                       json_extract(data, '$.iv') AS iv,
                       json_extract(data, '$.nature') AS nature,
                       json_extract(data, '$.gift_id') AS gift_id
                FROM captured_pokemon
                ORDER BY json_extract(data, '$.captured_date') DESC, rowid DESC
                LIMIT 6
                """
            )
            rows = cursor.fetchall()
        except Exception as e:
            print(f"[Ankimon] profile: recent catches query failed: {e}")
            return []

        out = []
        for row in rows:
            name = row[1]
            if not name:
                continue
            p = {
                "id": row[3] or 0,
                "name": name,
                "shiny": bool(row[4]),
                "gender": row[5],
                "iv": _parse_iv(row[6]),
                "nature": row[7],
            }
            stub = {
                "id": row[0],
                "p": row[3] or 0,
                "n": _local_species_name(name, row[3]),
                "l": int(row[2]) if row[2] is not None else 0,
                "sprite": self._sprite_url(p),
            }
            if row[4]:
                stub["s"] = 1
            if row[8]:
                stub["g"] = 1
            out.append(stub)
        return out

    def _team_sprite_mode(self):
        """Whether the team page shows "animated" or "static" sprites."""
        return self.settings_obj.get(
            "ankidex.spriteMode",
            self.settings_obj.get(
                "pokedex_v2.spriteMode",
                "animated"
                if self.settings_obj.get("gui.gif_in_collection", True)
                else "static",
            ),
        )

    def get_team_data(self):
        saved_ids, members = self._read_team()
        for m in members:
            m["cp"] = self._calc_cp(m["id"])

        try:
            xp_share = self.settings_obj.get("trainer.xp_share") or None
            xp_share_mode = self.settings_obj.get("trainer.xp_share_mode", "classic")
            cycle_count = self.settings_obj.get("controls.team_cycle_count", 3)
            cycle_key = self.settings_obj.get("controls.team_cycle_key", "9")
            sprite_mode = self._team_sprite_mode()
        except Exception:
            xp_share = None
            xp_share_mode = "classic"
            cycle_count = 3
            cycle_key = "9"
            sprite_mode = "static"

        holder = self._resolve_stub(xp_share, members) if xp_share else None
        if xp_share and holder is None and self._is_gone(xp_share):
            xp_share = None
        if holder and holder.get("unusable"):  # It gets no XP.
            xp_share = holder = None

        # companion/companion_info expose the current main Pokémon as a ready
        # read-seam for the deferred Active Companion picker (team.js does not
        # render them yet — see handle_save_team). Kept so that UI can wire in
        # without a Python change.
        db = services.db
        main_pkmn = db.get_main_pokemon() if db else None
        companion_id = main_pkmn.get("individual_id") if main_pkmn else None

        return {
            "max_size": MAX_TEAM_SIZE,
            "team": members,
            "saved_ids": saved_ids,  # The page sends them back with Save Team.
            "xp_share": str(xp_share) if xp_share else None,
            "xp_share_info": holder,
            # In "oras" mode the whole team gets XP and the holder is ignored.
            "xp_share_mode": xp_share_mode,
            "companion": str(companion_id) if companion_id else None,
            "companion_info": self._resolve_stub(companion_id, members)
            if companion_id
            else None,
            "sprite_mode": sprite_mode,
            "team_cycle_count": cycle_count,
            "team_cycle_key": cycle_key,
        }

    @staticmethod
    def _is_gone(individual_id):
        """Whether a Pokémon was released or traded away. A save that can't be
        read right now says nothing about it, so that is False."""
        try:
            return services.db.get_pokemon(str(individual_id)) is None
        except Exception:
            return False

    def _resolve_stub(self, individual_id, members=None):
        """Render stub for one Pokémon by individual_id — reuses a team member
        if present, otherwise does a single DB lookup."""
        ind_id = str(individual_id)
        for m in members or []:
            if str(m.get("id")) == ind_id:
                stub = {"id": m["id"], "p": m["p"], "n": m["n"], "l": m["l"]}
                stub.update({key: 1 for key in ("s", "g") if m.get(key)})
                if m.get("sprite"):
                    stub["sprite"] = m["sprite"]
                return stub
        try:
            p = services.db.get_pokemon(ind_id)
        except Exception:
            p = None
        if not p:
            return None
        stub = {
            "id": ind_id,
            "p": p.get("id") or 0,
            "n": _local_species_name(p.get("name"), p.get("id")),
            "l": int(p.get("level") or 0),
            "sprite": self._sprite_url(p),
        }
        if p.get("shiny"):
            stub["s"] = 1
        if p.get("gift_id"):
            stub["g"] = 1
        unusable = why_locked(p, services.db)
        if unusable:
            stub["unusable"] = unusable
        return stub

    def get_roster_data(self):
        """Every captured Pokémon as a pick stub (cached on instance). Carries
        CP (read from the stored data JSON — cheap, no per-Pokémon recompute) and
        types so the picker can show rich cards, filter by type, and sort by CP.
        Default order is CP desc."""
        if self._roster_cache is not None:
            return self._roster_cache

        try:
            cursor = services.db.execute(
                """
                SELECT individual_id, name, level, pokedex_id, shiny,
                       json_extract(data, '$.cp') AS cp,
                       CASE WHEN pokedex_id = 327
                            THEN json_extract(data, '$.iv') END AS spinda_iv,
                       CASE WHEN pokedex_id = 327
                            THEN json_extract(data, '$.gender') END AS spinda_gender,
                       CASE WHEN pokedex_id = 327
                            THEN json_extract(data, '$.nature') END AS spinda_nature,
                       json_extract(data, '$.gift_id') AS gift_id,
                       json_extract(data, '$.unlock_level') AS unlock_level
                FROM captured_pokemon
                ORDER BY COALESCE(json_extract(data, '$.cp'), 0) DESC,
                         level DESC, name ASC
                """
            )
            rows = cursor.fetchall()
        except Exception as e:
            print(f"[Ankimon] profile: get_roster_data query failed: {e}")
            return {"choices": []}

        choices = []
        for row in rows:
            ind_id = row[0]
            name = row[1]
            if not ind_id or not name:
                continue
            pid = row[3] or 0
            shiny = bool(row[4])
            _types = self._pokemon_types(name)
            entry = {
                "id": ind_id,
                "p": pid,
                "n": _local_species_name(name, pid),
                "l": int(row[2]) if row[2] is not None else 0,
                "cp": int(row[5]) if row[5] is not None else 0,
                "types": _types,
                "ti": _local_type_labels(_types),
            }
            if shiny:
                entry["s"] = 1
            if row[9]:
                entry["g"] = 1
            unusable = why_locked({UNLOCK_LEVEL: row[10]}, services.db)
            if unusable:
                entry["unusable"] = unusable
            # Mega/Gmax & other forme ids (>= 10000) have no sprite at
            # front_default/<id>.png — the stored pokedex_id is a forme id. Resolve
            # via the addon's own sprite logic (get_sprite_path), which falls back
            # to the base species sprite, so the picker matches every other screen.
            # Only a handful of owned Pokémon are formes, so these filesystem
            # lookups are cheap and run once (the roster is cached on the instance).
            # Spinda needs the same lookup, for the spots of each individual.
            nl = name.lower()
            if (
                pid >= 10000
                or "mega" in nl
                or "gmax" in nl
                or "gigantamax" in nl
                or row[6]
            ):
                sprite = self._sprite_url(
                    {
                        "id": pid,
                        "name": name,
                        "shiny": shiny,
                        "gender": row[7],
                        "iv": _parse_iv(row[6]),
                        "nature": row[8],
                    }
                )
                if sprite:
                    entry["sprite"] = sprite
            choices.append(entry)

        result = {"choices": choices}
        self._roster_cache = result
        return result

    def _calc_cp(self, individual_id):
        """Pokémon-GO-style CP for one Pokémon (team slots only).

        Prefer the *stored* cp — the same value the roster picker and Ankidex
        show — so every screen agrees. Recompute when it's missing or zero
        (a stored 0 is garbage — CP floors at 10), via calculate_cp_from_dict
        (which correctly falls back from '$.base_stats' to '$.stats'): most
        Pokémon keep their base stats under '$.stats' and have no
        '$.base_stats', so reading base_stats alone made them compute a
        garbage (~min) CP."""
        try:
            data = services.db.get_pokemon(individual_id)
            if not data:
                return 0
            cp = data.get("cp")
            if not cp:
                from ..business import calculate_cp_from_dict

                cp = calculate_cp_from_dict(data)
            return int(cp or 0)
        except Exception as e:
            print(f"[Ankimon] profile: CP calc failed for {individual_id}: {e}")
            return 0

    @staticmethod
    def _why_locked(ids):
        """Why the player can't use one of these Pokémon yet, or ""."""
        for ind_id in filter(None, ids):
            p = services.db.get_pokemon(ind_id)
            if p and why_locked(p, services.db):
                name = _local_species_name(p.get("name"), p.get("id"))
                return why_locked(p, services.db, name)
        return ""

    def handle_save_team(self, team_ids, xp_share_id, companion_id, loaded_ids):
        """Persist the chosen team + XP Share holder.

        ``loaded_ids`` are the ``saved_ids`` that the page opened with. If they are
        not the saved team, the page would undo a change that it doesn't show, or
        store an empty team because it could not read the real one.

        ``companion_id`` (Active Companion / main-Pokémon override) is a ready
        write-seam, but NO shipped UI populates it yet — the Team screen's
        companion picker is deferred (team.js sends ''), so the set_main_pokemon
        branch below is inert until that UI lands. Do not describe Active
        Companion as a working feature."""
        seen = set()
        clean_ids = []
        for raw in team_ids or []:
            ind_id = str(raw) if raw is not None else ""
            if not ind_id or ind_id in seen:
                continue
            seen.add(ind_id)
            clean_ids.append(ind_id)
            if len(clean_ids) >= MAX_TEAM_SIZE:
                break

        team_data = [{"individual_id": ind_id} for ind_id in clean_ids]
        xp_share_id = str(xp_share_id) if xp_share_id else None
        companion_id = str(companion_id) if companion_id else None

        try:
            is_current = loaded_ids == self._saved_team_ids()
            locked = self._why_locked([*clean_ids, xp_share_id, companion_id])
        except Exception as e:
            return {"ok": False, "message": f"Failed to save team: {e}"}
        if locked:
            return {"ok": False, "message": f"{locked} Nothing was saved."}
        if not is_current:
            reason = (
                "could not be read before"
                if loaded_ids is None
                else "has changed in the meantime"
            )
            return {
                "ok": False,
                "outdated": True,
                "message": f"Your team {reason}. Nothing was saved.",
            }

        try:
            active = services.main_pokemon
            # Read before the switch: the main singleton is updated in place.
            outgoing_id = getattr(active, "individual_id", None)
            from ..functions.hp_recovery import USER_ACTION_WAIT_MS

            if companion_id:
                from ..battle_loop import (
                    _main_faint_pending_for,
                    outgoing_hp_for_swap,
                )

                # Re-selecting the active companion while both Pokémon are
                # fainted is not a switch (see MainPokemon): reloading it would
                # heal it and strand the pending enemy choice.
                if _main_faint_pending_for(active, companion_id):
                    companion_id = None
            switching = bool(companion_id) and str(outgoing_id) != str(companion_id)
            if companion_id and outgoing_id and services.db.get_main_pokemon():
                # Before anything is committed, so a refused save leaves the
                # team and XP Share untouched as well. Re-saving the team with
                # the same companion is not a swap and keeps its live HP.
                outgoing_hp = (
                    outgoing_hp_for_swap(active) if switching else active.current_hp
                )
                if not services.db.update_pokemon_current_hp(
                    str(outgoing_id),
                    outgoing_hp,
                    wait_ms=USER_ACTION_WAIT_MS,
                ):
                    raise RuntimeError(
                        "Could not save the active Pokémon before switching"
                    )
            # NOTE: no legacy "trainer.team" config write — the DB team table
            # (services.db.save_team) is the sole source of truth every read path
            # uses; settings.py migrates/deletes the old config key on load.
            services.db.save_team(team_data)
            # Only now, so that a team that could not be saved changes nothing.
            self.settings_obj.set("trainer.xp_share", xp_share_id)
            if companion_id:
                if not services.db.set_main_pokemon(companion_id):
                    raise RuntimeError("The selected companion was not found")
                from ..functions.update_main_pokemon import update_main_pokemon

                new_main, mainpokemon_empty = update_main_pokemon(services.main_pokemon)
                if new_main is not None and new_main is not services.main_pokemon:
                    services.main_pokemon.update_stats(**new_main.to_dict())
                if mainpokemon_empty:
                    raise RuntimeError("The selected companion could not be loaded")
                if outgoing_id is not None and switching:
                    from ..battle_loop import (
                        _cancel_main_faint_deferral,
                        mark_swap_turn_lost,
                    )
                    from ..functions.hp_recovery import swap_heals

                    # The outgoing Pokemon's deferred faint was settled above.
                    _cancel_main_faint_deferral()
                    mark_swap_turn_lost()
                    if swap_heals(self.settings_obj):
                        # Classic swap rule: the incoming Pokémon arrives
                        # fully healed.
                        incoming = services.main_pokemon
                        incoming.hp = incoming.current_hp = incoming.max_hp
                        incoming.battle_status = "fighting"
                        services.db.update_pokemon_current_hp(
                            str(companion_id),
                            incoming.max_hp,
                            wait_ms=USER_ACTION_WAIT_MS,
                        )
                if services.reviewer is not None:
                    services.reviewer.refresh_hud()
        except Exception as e:
            return {"ok": False, "message": f"Failed to save team: {e}"}

        try:
            if self.trainer_card is not None:
                self.trainer_card.reload_team()
        except Exception:
            pass

        self._roster_cache = None
        return {
            "ok": True,
            "message": "Team saved.",
            "count": len(team_data),
            "saved_ids": clean_ids,
        }

    # ------------------------------------------------------------------
    # Trainer sprite picker
    # ------------------------------------------------------------------
    def get_sprite_data(self):
        try:
            names = sorted(get_all_sprites(trainer_sprites_path))
        except Exception as e:
            print(f"[Ankimon] profile: get_all_sprites failed: {e}")
            names = []
        try:
            current = self.settings_obj.get("trainer.sprite") or ""
        except Exception:
            current = ""

        # Set of role bases (first "-" segment) — lets _describe_sprite detect
        # female ("…f") variants only when the base class is itself a sprite.
        roles = {n.split("-")[0] for n in names}
        sprites = []
        present_gens = set()
        present_cats = set()
        present_sex = set()
        for name in names:
            label, sublabel, gen, category, gender = _describe_sprite(name, roles)
            gen_key = str(gen) if gen else "other"
            present_gens.add(gen_key)
            present_cats.add(category)
            if gender:
                present_sex.add(gender)
            sprites.append(
                {
                    "name": name,
                    "label": label,
                    "sublabel": sublabel,
                    "gen": gen_key,
                    "category": category,
                    "gender": gender,
                    "url": f"../addon_sprites/trainers/{name}.png",
                }
            )

        # Filter chips, in a stable order, listing only what's actually present.
        generations = [
            {"key": str(i), "label": f"Gen {i}"}
            for i in range(1, 10)
            if str(i) in present_gens
        ]
        if "other" in present_gens:
            generations.append({"key": "other", "label": "Other"})
        categories = [c for c in _SPRITE_CATEGORY_ORDER if c in present_cats]
        genders = []
        if "m" in present_sex:
            genders.append({"key": "m", "label": "♂ Male"})
        if "f" in present_sex:
            genders.append({"key": "f", "label": "♀ Female"})

        return {
            "sprites": sprites,
            "generations": generations,
            "categories": categories,
            "genders": genders,
            "current": current,
        }

    def handle_set_sprite(self, name):
        if not name:
            return {"ok": False, "message": "No sprite selected."}
        try:
            self.settings_obj.set("trainer.sprite", name)
        except Exception as e:
            return {"ok": False, "message": f"Failed to set sprite: {e}"}
        try:
            if self.trainer_card is not None:
                self.trainer_card.refresh()
        except Exception:
            pass
        return {"ok": True, "message": "Trainer sprite updated.", "current": name}

    def handle_set_name(self, name):
        """Persist a new trainer name (settings + trainer_card). Mirrors
        handle_set_sprite: trims, rejects empty, caps length, refreshes the
        trainer card so the in-memory name updates."""
        name = (name or "").strip()
        if not name:
            return {"ok": False, "message": "Name can't be empty."}
        if len(name) > 24:
            name = name[:24]
        try:
            self.settings_obj.set("trainer.name", name)
        except Exception as e:
            return {"ok": False, "message": f"Failed to set name: {e}"}
        try:
            if self.trainer_card is not None:
                self.trainer_card.refresh()
        except Exception:
            pass
        return {"ok": True, "message": "Trainer name updated.", "name": name}
