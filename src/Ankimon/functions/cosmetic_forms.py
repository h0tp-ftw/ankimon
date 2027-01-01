"""Cosmetic form registry, rolling, naming, sprite aliases, and DB queries (aqt-free).

Only includes forms backed by real files in ``user_files/sprites/front_default/``.
Species whose forms already use separate dex IDs in ``encounter_data.FORM_WEIGHTS``
(Burmy 412, Wormadam 413, Basculin 550, Pumpkaboo 710, Gourgeist 711, Oricorio 741,
Lycanroc 745, Minior 774, Basculegion 902, Squawkabilly 931, Tatsugiri 978) are
intentionally omitted here.
"""

from __future__ import annotations

import json
import random
import re

from ..services import services

_VALID_SLUG_RE = re.compile(r"^[a-z0-9-]+$")

_ALCREMIE_CREAMS = (
    "vanilla-cream",
    "ruby-cream",
    "matcha-cream",
    "mint-cream",
    "lemon-cream",
    "salted-cream",
    "ruby-swirl",
    "caramel-swirl",
    "rainbow-swirl",
)
_ALCREMIE_SWEETS = (
    "strawberry-sweet",
    "berry-sweet",
    "love-sweet",
    "star-sweet",
    "clover-sweet",
    "flower-sweet",
    "ribbon-sweet",
)

# Canonical cosmetic form slugs per base species ID.
# Excluded due to missing front_default sprites:
# - Scatterbug (664) / Spewpa (665): only icy-snow exists.
# - Minior (774): only red-meteor exists (core IDs 10136-10142 are in FORM_WEIGHTS).
# - Tatsugiri (978): handled by FORM_WEIGHTS (978, 10258, 10259).
# - Maushold (925): 10257 is a separate dex form ID.
COSMETIC_FORMS: dict[int, tuple[str, ...]] = {
    25: (
        "original-cap",
        "hoenn-cap",
        "sinnoh-cap",
        "unova-cap",
        "kalos-cap",
        "alola-cap",
        "partner-cap",
        "world-cap",
    ),
    172: ("spiky-eared",),
    201: tuple("abcdefghijklmnopqrstuvwxyz") + ("exclamation", "question"),
    422: ("west", "east"),
    423: ("west", "east"),
    585: ("spring", "summer", "autumn", "winter"),
    586: ("spring", "summer", "autumn", "winter"),
    666: (
        "archipelago",
        "continental",
        "elegant",
        "fancy",
        "garden",
        "high-plains",
        "icy-snow",
        "jungle",
        "marine",
        "meadow",
        "modern",
        "monsoon",
        "ocean",
        "poke-ball",
        "polar",
        "river",
        "sandstorm",
        "savanna",
        "sun",
        "tundra",
    ),
    669: ("red", "yellow", "orange", "blue", "white"),
    670: ("red", "yellow", "orange", "blue", "white"),
    671: ("red", "yellow", "orange", "blue", "white"),
    676: (
        "natural",
        "heart",
        "star",
        "diamond",
        "debutante",
        "matron",
        "dandy",
        "la-reine",
        "kabuki",
        "pharaoh",
    ),
    801: ("original",),
    869: tuple(f"{c}-{s}" for c in _ALCREMIE_CREAMS for s in _ALCREMIE_SWEETS),
    893: ("dada",),
    999: ("roaming",),
}

# Forms whose sprites are stored under a separate numeric ID rather than <id>-<slug>.
FORM_SPRITE_IDS: dict[tuple[int, str], int] = {
    (25, "original-cap"): 10094,
    (25, "hoenn-cap"): 10095,
    (25, "sinnoh-cap"): 10096,
    (25, "unova-cap"): 10097,
    (25, "kalos-cap"): 10098,
    (25, "alola-cap"): 10099,
    (25, "partner-cap"): 10148,
    (25, "world-cap"): 10160,
    (801, "original"): 10147,
    (893, "dada"): 10192,
    (999, "roaming"): 10263,
}

# Rare variants roll a cosmetic form only 5% of the time; base form is 95%.
RARE_FORM_SPECIES = frozenset({25, 172, 801, 893, 999})
RARE_FORM_CHANCE = 0.05

_FORM_LABELS = {
    "exclamation": "!",
    "question": "?",
    "poke-ball": "Poké Ball",
    "la-reine": "La Reine",
    "spiky-eared": "Spiky-eared",
}

_GIF_SLUG_ALIASES = {
    "high-plains": "highplains",
    "icy-snow": "icysnow",
    "poke-ball": "pokeball",
    "la-reine": "lareine",
}


def normalize_cosmetic_form(value) -> str | None:
    """Return validated lowercase stripped cosmetic form slug, or None."""
    if not isinstance(value, str):
        return None
    slug = value.strip().lower()
    if not slug or not _VALID_SLUG_RE.match(slug):
        return None
    return slug


def roll_cosmetic_form(species_id: int) -> str | None:
    """Pick a cosmetic form for ``species_id`` without changing species encounter weight."""
    try:
        sid = int(species_id)
    except (TypeError, ValueError):
        return None
    forms = COSMETIC_FORMS.get(sid)
    if not forms:
        return None
    if sid in RARE_FORM_SPECIES:
        return random.choice(forms) if random.random() < RARE_FORM_CHANCE else None
    return random.choice(forms)


def format_cosmetic_form(form: str | None) -> str:
    """Human-readable label for a cosmetic form slug."""
    slug = normalize_cosmetic_form(form)
    if not slug:
        return ""
    if slug in _FORM_LABELS:
        return _FORM_LABELS[slug]
    if len(slug) == 1:
        return slug.upper()
    return " ".join(part.capitalize() for part in slug.split("-"))


def append_cosmetic_form(name: str, form: str | None) -> str:
    """Append `` (<Form>)`` to ``name`` when ``form`` is set."""
    label = format_cosmetic_form(form)
    return f"{name} ({label})" if label else name


def sprite_slug_candidates(species_id: int, form: str, gif: bool) -> tuple[str, ...]:
    """Candidate filename suffixes for ``<species_id>-<suffix>.(png|gif)``."""
    slug = normalize_cosmetic_form(form)
    if not slug:
        return ()
    candidates = []
    if gif:
        alias = _GIF_SLUG_ALIASES.get(slug)
        if alias:
            candidates.append(alias)
        if species_id == 869 and slug.endswith("-sweet"):
            candidates.append(slug[: -len("-sweet")])
    candidates.append(slug)
    return tuple(candidates)


def owned_cosmetic_forms(
    db,
    species_id: int | None = None,
    *,
    include_history: bool = True,
    raise_on_error: bool = False,
) -> dict[int, set[str]]:
    """Return ``{species_id: {form_slug, ...}}`` from captured_pokemon (and history)."""
    out: dict[int, set[str]] = {}
    if db is None:
        return out
    params = (int(species_id),) if species_id is not None else ()
    where_id = "AND pokedex_id = ?" if species_id is not None else ""
    queries = [
        (
            f"SELECT pokedex_id, json_extract(data, '$.special_form') "
            f"FROM captured_pokemon "
            f"WHERE pokedex_id IS NOT NULL {where_id} "
            f"AND json_extract(data, '$.special_form') IS NOT NULL",
            params,
        ),
    ]
    if include_history:
        queries.append(
            (
                "SELECT COALESCE(json_extract(data, '$.id'), json_extract(data, '$.form_species_id')), "
                "json_extract(data, '$.special_form') "
                "FROM pokemon_history "
                "WHERE COALESCE(json_extract(data, '$.id'), json_extract(data, '$.form_species_id')) IS NOT NULL "
                + (
                    "AND COALESCE(json_extract(data, '$.id'), json_extract(data, '$.form_species_id')) = ? "
                    if species_id is not None
                    else ""
                )
                + "AND json_extract(data, '$.special_form') IS NOT NULL",
                params,
            )
        )
    for sql, qparams in queries:
        try:
            rows = db.execute(sql, qparams).fetchall()
        except Exception as exc:
            logger = getattr(services, "logger", None)
            if logger is not None:
                logger.log("warning", f"Could not query owned cosmetic forms: {exc}")
            if raise_on_error:
                raise
            continue
        for pid, form in rows:
            slug = normalize_cosmetic_form(form)
            if not slug:
                continue
            try:
                key = int(pid)
            except (TypeError, ValueError):
                continue
            out.setdefault(key, set()).add(slug)
    return out


def record_cosmetic_form_discovery(
    db,
    species_id: int | None,
    special_form: str | None,
    *,
    cursor=None,
) -> bool:
    """Persist ``(species_id, special_form)`` in ``pokemon_history`` before replacement.

    Uses ``form-discovery:<id>:<slug>`` without ``$.id`` so AnkiSync preserves it
    without adding a fake released-species record.
    """
    slug = normalize_cosmetic_form(special_form)
    if not slug or db is None or species_id is None:
        return False
    try:
        sid = int(species_id)
    except (TypeError, ValueError):
        return False
    if sid <= 0:
        return False

    individual_id = f"form-discovery:{sid}:{slug}"
    payload = {
        "individual_id": individual_id,
        "form_species_id": sid,
        "special_form": slug,
    }
    obfuscate = getattr(db, "_obfuscate", None)
    encoded = (
        obfuscate(payload)
        if callable(obfuscate)
        else json.dumps(payload, ensure_ascii=False)
    )
    sql = "INSERT OR IGNORE INTO pokemon_history (individual_id, data) VALUES (?, ?)"
    params = (individual_id, encoded)

    if cursor is not None:
        cursor.execute(sql, params)
        return True

    with db.lease_connection() as conn:
        cur = conn.cursor()
        try:
            cur.execute(sql, params)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            cur.close()
    return True


def is_unowned_cosmetic_form(
    db,
    species_id: int,
    special_form: str | None,
    *,
    include_history: bool = True,
) -> bool:
    """True only when ``special_form`` is set and not yet owned for ``species_id``."""
    slug = normalize_cosmetic_form(special_form)
    if not slug or db is None:
        return False
    try:
        owned = owned_cosmetic_forms(
            db, species_id, include_history=include_history, raise_on_error=True
        )
    except Exception:
        return False
    return slug not in owned.get(int(species_id), set())


def ankidex_cosmetic_metadata() -> dict:
    """Minimal cosmetic form metadata payload for the Ankidex SPA."""
    forms = {str(sid): list(slugs) for sid, slugs in COSMETIC_FORMS.items()}
    sprite_ids = {
        f"{sid}:{slug}": form_id for (sid, slug), form_id in FORM_SPRITE_IDS.items()
    }
    labels = {
        slug: format_cosmetic_form(slug)
        for slugs in COSMETIC_FORMS.values()
        for slug in slugs
    }
    return {
        "forms": forms,
        "sprite_ids": sprite_ids,
        "labels": labels,
        "gif_aliases": dict(_GIF_SLUG_ALIASES),
    }
