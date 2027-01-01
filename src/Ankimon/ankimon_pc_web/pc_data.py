"""What the Pokémon PC shows and saves. It needs no Qt, so it also runs headless.

Players own up to 16,000 Pokémon. ``PcData`` reads them once into small entries, keeps
those until ``forget()``, and filters and sorts them in memory. After ``recheck()`` it
works out again only what changed. The Pokémon of the open box are read each time, so
what is on screen is always what is saved.
"""

import contextlib
import json
import re
import traceback
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Optional

from ..business import calculate_cp_from_dict
from ..const import gen_ids
from ..events import events
from ..ankidex.ankidex_data import caught_and_seen
from ..functions.auto_move_replacement import auto_move_replacement_enabled
from ..functions.collection_repair import add_missing_fields
from ..functions.evolution_routes import evolution_routes
from ..functions.friendship_evolution import (
    _format_utc_offset,
    _now_in_configured_tz,
    evolution_readiness,
    day_hours,
    get_time_of_day,
    is_evening,
)
from ..functions.gift_codes import giver_name, why_not_traded
from ..functions.gift_lock import saved_trainer_level, unlock_level, why_locked
from ..functions.item_usage import (
    BAG_ONLY_ITEMS,
    UNIMPLEMENTED_ABILITY_ITEMS,
    is_unavailable_in_picker,
)
from ..functions.item_wishlist import drop_reached_goal
from ..functions.learnset_retrieval import get_all_pokemon_moves
from ..functions.move_locks import (
    change_moves,
    known_moves,
    last_change,
    locked_move_ids,
    set_lock,
    take_back,
)
from ..functions.pokedex_functions import (
    _load_moves_cache,
    _load_pokedex_cache,
    _load_pokemon_descriptions_csv,
    _normalize_language_id,
    add_form_to_name,
    get_pretty_name_for_name,
    is_valid_base_stats,
    load_items_cost_index,
    normalize_item_identifier,
    resolve_display_name,
    search_pokedex,
    search_pokedex_by_id,
)
from ..functions.pokemon_functions import find_experience_for_level
from ..functions.sprite_functions import get_sprite_path
from ..functions.tm_learnset import get_tm_learnset
from ..localized_text import (
    ability_description,
    ability_name,
    item_description,
    item_name,
    nature_name,
    normalize_key,
    stat_name,
    type_name,
)
from ..move_names import format_move_description, format_move_name
from ..pyobj.pokemon_obj import PokemonObject
from ..resources import addon_dir
from ..services import services
from ..utils import get_item_sprite_path, get_tier_by_id, give_item, split_tiers

# The stats of a record: the key and the English text of their names.
STATS = {
    "hp": ("hp", "HP"),
    "atk": ("attack", "Attack"),
    "def": ("defense", "Defense"),
    "spa": ("special-attack", "Sp. Atk"),
    "spd": ("special-defense", "Sp. Def"),
    "spe": ("speed", "Speed"),
}
# Sorted by a number that the page shows on each Pokémon.
VALUE_SORTS = ("cp", "friendship", "iv", "ev", *STATS)
ENGLISH = 9
NO_ANIMATIONS = "gui.pc_disable_animations"

# What a Pokémon can hold, by the category in items.csv. ItemWindow.battle_item_action
# offers the same ones during a battle.
HELD_CATEGORIES = frozenset({1, 36, 43, 44, 45, 46, *range(12, 20)})
# Its category says so too, but in Ankimon the Bag uses it up to escape.
USED_FROM_THE_BAG = BAG_ONLY_ITEMS | UNIMPLEMENTED_ABILITY_ITEMS | {"smoke-ball"}

GONE = "That Pokémon is no longer in your collection."
TEAM_SIZE = 6


class Refused(Exception):
    """Why something isn't possible, as a sentence for the player."""


@dataclass
class _Entry:
    """What filters, orders and labels one Pokémon."""

    id: str
    row: int
    species: int
    number: int
    gen: int
    name: str
    shown: str
    search: str
    letters: str
    types: tuple
    tiers: frozenset
    level: int
    nature: str
    base: dict
    iv: dict
    ev: dict
    friendship: int
    favorite: bool
    shiny: bool
    gift: bool
    held: str
    caught: str
    # Numbers to sort by, worked out when they are first needed.
    values: dict = field(default_factory=dict, compare=False)
    # Of the saved text that this was made from. None if it is newer than that.
    text_hash: Optional[int] = field(default=None, compare=False)

    def value(self, sort):
        if sort not in self.values:
            self.values[sort] = self._work_out(sort)
        return self.values[sort]

    def _work_out(self, sort):
        if sort == "cp":
            return self.cp_at(self.level)
        if sort == "friendship":
            return self.friendship
        if sort in ("iv", "ev"):
            return sum(getattr(self, sort).values())
        return PokemonObject.calc_stat(
            sort,
            self.base.get(sort, 1),
            self.level,
            self.iv[sort],
            self.ev[sort],
            self.nature,
            pokemon_id=self.species,
            pokemon_name=self.name,
        )

    def cp_at(self, level):
        return calculate_cp_from_dict(
            {"base_stats": self.base, "iv": self.iv, "ev": self.ev, "level": level}
        )


class PcData:
    """Answers the ``pc`` bridge. The public methods return dicts and never raise."""

    def __init__(self, describe_item=None, visible_part=None):
        # The English text of an item, or None. The web shell has them loaded already.
        self._describe_item = describe_item or (lambda name: None)
        # Where the Pokémon is in a picture, or None. Only Qt can tell.
        self._visible_part = visible_part or (lambda path: None)
        self._abilities = None
        self.forget()

    def forget(self):
        """Read everything again next time: something may have changed elsewhere."""
        self._entries = None
        self._read_from = None
        self._shared = {}
        self._recheck = False
        self._dex = None

    def recheck(self):
        """Look for Pokémon that changed next time. That is cheap enough for a battle."""
        self._recheck = True
        self._dex = None

    # ---------------- Answers ----------------
    def answer(self, question, *args):
        """``question(*args)`` as an answer for the page, whatever goes wrong."""
        try:
            return {"ok": True, **question(*args)}
        except Refused as reason:
            return {"ok": False, "message": str(reason)}
        except Exception as error:
            self._log("error", f"Pokémon PC: {error!r}\n{traceback.format_exc()}")
            return {
                "ok": False,
                "message": "Something went wrong. The Ankimon log says more.",
            }

    def act(self, action, individual_id, *args):
        """Do something to one Pokémon and answer with its details afterwards."""

        def message():
            self._refuse_after_a_switch()
            return {"message": self._save(action, str(individual_id), *args) or ""}

        result = self.answer(message)
        if result["ok"] and result["message"]:
            self._log("info", result["message"])
        details = self.details(individual_id)
        return {**result, "details": details if details["ok"] else None}

    @staticmethod
    def _save(action, *args):
        """``action(*args)``, unless a paused replay keeps the database locked."""
        from ..functions.mobile_sync import MobileSyncBusy, mobile_sync_guard

        try:
            # Don't make Anki wait for the replay.
            with mobile_sync_guard():
                return action(*args)
        except MobileSyncBusy:
            raise Refused(
                "Mobile battles are being resolved. Finish or stop them first."
            ) from None

    def box(self, query_json):
        return self.answer(self._box, query_json)

    def details(self, individual_id):
        return self.answer(self._details, str(individual_id))

    def move_choices(self, individual_id):
        return self.answer(self._move_choices, str(individual_id))

    def item_choices(self):
        return self.answer(lambda: {"items": self._items()})

    def teach_move(self, individual_id, slot, move, expected_json):
        return self.act(self._teach, individual_id, slot, move, expected_json)

    def forget_move(self, individual_id, slot, expected_json):
        return self.act(self._forget_move, individual_id, slot, expected_json)

    def lock_move(self, individual_id, move, locked):
        return self.act(self._lock, individual_id, move, locked)

    def take_back(self, individual_id, expected_json):
        return self.act(self._take_back, individual_id, expected_json)

    def set_favorite(self, individual_id, favorite):
        return self.act(self._favorite, individual_id, favorite)

    def rename(self, individual_id, nickname):
        return self.act(self._rename, individual_id, nickname)

    def give_item(self, individual_id, item):
        return self.act(self._give, individual_id, item)

    def take_item(self, individual_id):
        return self.act(self._take_item, individual_id)

    def release(self, individual_id):
        return self.act(self._release, individual_id)

    def add_to_team(self, individual_id):
        """Put a Pokémon on the team, if there is room."""
        return self.act(self._add_to_team, individual_id)

    def place_in_team(self, individual_id, place, shown):
        """Put a Pokémon in this place of the team, counted from 0."""
        return self.act(self._place_in_team, individual_id, place, shown)

    def remove_from_team(self, individual_id):
        """Take a Pokémon off the team. It stays in the PC."""
        return self.act(self._remove_from_team, individual_id)

    def disable_animations(self, disabled):
        """Save the switch under the funnel. The next box says what is saved."""

        def save():
            self._save(services.settings.set, NO_ANIMATIONS, bool(disabled))
            return {}

        return self.answer(save)

    def clock(self):
        """The time that decides evolutions, also those by level."""
        now = _now_in_configured_tz()
        offset = now.utcoffset()
        day_start, night_start = day_hours()
        return {
            "period": "evening" if is_evening(now) else get_time_of_day(now),
            "time": now.strftime("%H:%M"),
            "sunrise": day_start,
            "sunset": night_start,
            # Only a time zone chosen by hand is worth showing.
            "zone": ""
            if offset is None
            else _format_utc_offset(offset / timedelta(hours=1)),
        }

    # ---------------- Settings and helpers ----------------
    @staticmethod
    def _log(level, message):
        if services.logger is not None:
            services.logger.log(level, message)

    def _safely(self, default, read, *args):
        """``read(*args)``, or ``default`` if the record is too damaged for it."""
        try:
            return read(*args)
        except Exception as error:
            self._log("warning", f"Pokémon PC: could not read a Pokémon: {error!r}")
            return default

    @staticmethod
    def _setting(key, default):
        settings = services.settings
        return default if settings is None else settings.get(key, default)

    def _is_still(self):
        return bool(self._setting(NO_ANIMATIONS, False))

    def _language(self):
        return _int(self._setting("misc.language", ENGLISH), ENGLISH)

    def _friendship_and_time(self):
        return bool(self._setting("evolution.friendship_time_enabled", True))

    @staticmethod
    def _main_id():
        main = getattr(services.main_pokemon, "individual_id", None)
        if main is None:
            main = (services.db.get_main_pokemon() or {}).get("individual_id")
        return str(main)

    # ---------------- The collection ----------------
    def _collection(self):
        """Every entry by id, newest first. A catch or a release looks for changes."""
        db = services.db
        read_from = (db.identity_token(), db.get_pokemon_count())
        if self._entries is None or self._recheck or read_from != self._read_from:
            same_save = self._entries and read_from[0] == self._read_from[0]
            old = self._entries if same_save else {}
            entries = []
            for row, individual_id, text in self._saved_texts():
                text_hash = hash(text)
                entry = old.get(individual_id)
                if not entry or (entry.row, entry.text_hash) != (row, text_hash):
                    record = db._deobfuscate(text)
                    entry = self._safely(None, self._entry, row, individual_id, record)
                    if entry is None:
                        continue
                    entry.text_hash = text_hash
                entries.append(entry)
            entries.sort(key=lambda entry: (entry.caught, entry.row), reverse=True)
            self._entries = {entry.id: entry for entry in entries}
            self._read_from = read_from
            self._recheck = False
        return self._entries

    def _refuse_after_a_switch(self):
        """The page can still show another save, which may have the same Pokémon."""
        if self._read_from and self._read_from[0] != services.db.identity_token():
            self.forget()
            raise Refused("Another save was opened in the meantime. Nothing changed.")

    def _rows(self, ids):
        """Yield ``(row number, id, record)`` of the Pokémon with these ids."""
        for row, individual_id, text in self._saved_texts(ids):
            yield row, individual_id, services.db._deobfuscate(text)

    @staticmethod
    def _saved_texts(ids=None):
        """Yield ``(row number, id, saved text)`` of these Pokémon, or of all."""
        db = services.db
        wanted = (
            ""
            if ids is None
            else f" WHERE individual_id IN ({','.join('?' * len(ids))})"
        )
        rows = db.execute(
            f"SELECT rowid AS number, individual_id, data FROM captured_pokemon{wanted}",
            tuple(ids or ()),
        ).fetchall()
        for row in rows:
            yield row["number"], str(row["individual_id"]), row["data"]

    def _entry(self, row, individual_id, record):
        """The entry of a record, or None if there is nothing to show."""
        if not isinstance(record, dict) or not record.get("name"):
            return None
        name = str(record["name"])
        species = _int(record.get("id"))
        nickname = str(record.get("nickname") or "").strip()
        # Most Pokémon share these with others of their species.
        key = (species, name, nickname)
        if key not in self._shared:
            self._shared[key] = (
                *_number_and_generation(species),
                *_shown_and_search(*key, self._language()),
            )
        number, gen, shown, search, letters = self._shared[key]
        base, iv, ev = _stats_of(record, name)
        return _Entry(
            id=individual_id,
            row=row,
            species=species,
            number=number,
            gen=gen,
            name=name,
            shown=shown,
            search=search,
            letters=letters,
            types=_types_of(record, name),
            tiers=frozenset(
                tier.casefold()
                for tier in split_tiers(record.get("tier") or get_tier_by_id(species))
            ),
            level=max(1, _int(record.get("level"), 1)),
            nature=str(record.get("nature") or "serious"),
            base=base,
            iv=iv,
            ev=ev,
            friendship=_int(record.get("friendship")),
            favorite=bool(record.get("is_favorite")),
            shiny=bool(record.get("shiny")),
            gift=bool(record.get("gift_id")),
            held=str(record.get("held_item") or ""),
            # Trades once saved the date under another name.
            caught=str(record.get("captured_date") or record.get("capture_date") or ""),
        )

    def _update(self, individual_id, record):
        """Bring one entry up to date. Return whether that changed it."""
        old = self._entries and self._entries.get(individual_id)
        if not old:
            return False
        entry = self._safely(None, self._entry, old.row, individual_id, record)
        if entry is None or entry == old:
            return False
        self._entries[individual_id] = entry
        return True

    def _record(self, individual_id):
        """A Pokémon as it is saved right now, with its entry."""
        record = services.db.get_pokemon(individual_id)
        entry = self._entry(0, individual_id, record)
        if entry is None:
            raise Refused(GONE)
        self._update(individual_id, record)
        return record, entry

    # ---------------- Boxes ----------------
    def _box(self, query_json):
        query = json.loads(query_json) if query_json else {}
        size = max(1, min(300, _int(query.get("size"), 30)))
        box = _int(query.get("box"))
        sort = query.get("sort") or "cp"
        records = {}
        # The team has its own places. One that can't be read hides nobody.
        team = self._team()
        members = {member["id"] for member in team or ()}
        # Reading the box again can move a Pokémon to another place, or replace all of
        # them after a trade. Then order them once more.
        for _ in range(3):
            entries = self._collection()
            matching = _arrange(entries.values(), query, sort)
            shown = [entry for entry in matching if entry.id not in members]
            if query.get("show"):
                places = [entry.id for entry in shown]
                if query["show"] in places:
                    box = places.index(query["show"]) // size
            boxes = max(1, -(-len(shown) // size))
            box = max(0, min(box, boxes - 1))
            page = shown[box * size : (box + 1) * size]
            unread = [entry.id for entry in page if entry.id not in records]
            if not unread:
                break
            found = {key: record for _row, key, record in self._rows(unread)}
            records.update(found)
            changed = [self._update(*item) for item in found.items()]
            if len(found) < len(unread):
                self.forget()
            elif not any(changed):
                break

        best = max(entries.values(), key=lambda e: (e.friendship, -e.row), default=None)
        for member in team or ():
            if best and best.friendship > 0 and member["id"] == best.id:
                member["bff"] = 1
        return {
            "total": len(entries),
            "gifts": any(entry.gift for entry in entries.values()),
            "stored": sum(key not in members for key in entries),
            "shown": len(shown),
            "on_team": len(matching) - len(shown),
            "box": box,
            "boxes": boxes,
            "size": size,
            "clock": self.clock(),
            "still": self._is_still(),
            "team": team,
            "pokemon": [
                self._tile(
                    entry,
                    records[entry.id],
                    bff=entry is best and entry.friendship > 0,
                    value=f"{entry.value(sort):,}" if sort in VALUE_SORTS else None,
                )
                for entry in page
                if isinstance(records.get(entry.id), dict)
            ],
        }

    def _team(self):
        """A tile for each team member in order, or None if the team can't be read.

        A member with a damaged record keeps its place, so that it can be removed. An id
        without a Pokémon has no place.
        """
        try:
            ids = self._team_ids()
            records = {key: record for _row, key, record in self._rows(ids)}
            main_id = self._main_id()
        except Exception as error:
            self._log("error", f"Pokémon PC: could not read the team: {error!r}")
            return None
        team = []
        for key in ids:
            if key not in records:
                continue
            if len(team) == TEAM_SIZE:
                break
            record = records[key]
            entry = self._safely(None, self._entry, 0, key, record)
            if entry is None:
                team.append({"id": key, "n": "Unreadable", "damaged": 1})
                continue
            tile = self._tile(entry, record, bff=False, value=None)
            team.append({**tile, "main": 1} if key == main_id else tile)
        return team

    @staticmethod
    def _team_ids(read=None):
        """The saved team in order. ``read`` runs the query, by default on the save."""
        rows = (read or services.db.execute)(
            "SELECT individual_id FROM team ORDER BY slot_position"
        ).fetchall()
        # The same Pokémon can't have two places.
        return list(dict.fromkeys(str(row[0]) for row in rows if row[0]))

    def _on_team(self, individual_id):
        """Whether a Pokémon is on the team, or None if the team can't be read."""
        try:
            return individual_id in self._team_ids()
        except Exception as error:
            self._log("error", f"Pokémon PC: could not read the team: {error!r}")
            return None

    def _tile(self, entry, record, bff, value):
        tile = {
            "id": entry.id,
            "n": entry.shown,
            "l": entry.level,
            **self._own_sprite(record, entry),
            "v": value,
        }
        for key, holds in (
            ("s", entry.shiny),
            ("fav", entry.favorite),
            ("bff", bff),
        ):
            if holds:
                tile[key] = 1
        if entry.gift:
            tile["g"] = self._gift(record)
        unusable = why_locked(record, services.db)
        if unusable:
            tile["unusable"] = unusable
        mark = self._safely(None, self._evolution_mark, record, entry)
        if mark:
            tile["evo"] = mark
        return tile

    def _gift(self, record):
        """Who gave it, and what they wrote."""
        return {
            "from": giver_name(record.get("gift_from")),
            "note": self._safely("", services.db.get_gift_note, record["gift_id"]),
        }

    def _evolution_mark(self, record, entry):
        """``"ready"``, or the time of day that is all an evolution waits for."""
        if record.get("everstone") or entry.held.lower() == "everstone":
            return None
        readiness = evolution_readiness(record)
        with_time = self._friendship_and_time()
        if readiness["ready"]:
            return "ready" if with_time or readiness["method"] == "level" else None
        waits = (
            with_time
            and readiness["evolvable"]
            and readiness["friendship_remaining"] == 0
            and not readiness["time_ok"]
            and readiness.get("level_ok", True)
        )
        return readiness["required_time"] if waits else None

    def _own_sprite(self, record, entry):
        """The whole record decides where the spots of a Spinda go."""
        return self._safely(
            {"sprite": None},
            self._sprite,
            entry.species,
            entry.name,
            entry.shiny,
            record.get("gender"),
            record,
        )

    def _sprite(self, species, name, shiny, gender, individual=None):
        animated = self._setting("gui.gif_in_collection", True) and not self._is_still()
        kind = "gif" if animated else "png"
        path = get_sprite_path(
            "front", kind, species, shiny, gender or "N", name, individual
        )
        return {"sprite": _url(path), "art": self._visible_part(str(path))}

    # ---------------- One Pokémon ----------------
    def _details(self, individual_id):
        record, entry = self._record(individual_id)
        species = _species_name(entry.species, entry.name, self._language())
        moves = known_moves(record)
        locked = locked_move_ids(record)
        change = last_change(record)
        readiness = self._safely({}, evolution_readiness, record)
        ability = record.get("ability") or "No Ability"
        ability = str(ability[0] if isinstance(ability, list) else ability)
        gender = record.get("gender")
        return {
            "id": entry.id,
            "name": entry.shown,
            "nickname": entry.shown if entry.shown != species else "",
            "species": species,
            "number": f"{entry.number:03}",
            "shiny": entry.shiny,
            "gift": {"id": str(record["gift_id"]), **self._gift(record)}
            if entry.gift
            else None,
            "kept": self._safely("", why_not_traded, record),
            "unusable": why_locked(record, services.db),
            # For the lock: the player's own level, and the one that they need
            "trainer": {
                "now": saved_trainer_level(services.db),
                "need": unlock_level(record),
            },
            "gender": gender if gender in ("M", "F") else "N",
            "types": [{"t": t, "n": type_name(t, t)} for t in entry.types],
            **self._own_sprite(record, entry),
            "level": entry.level,
            "cp": entry.value("cp"),
            "cp100": entry.cp_at(100),
            "xp": {
                "now": _int(record.get("xp")),
                # None at the highest level.
                "need": None
                if entry.level >= 100
                and not self._setting("misc.remove_level_cap", False)
                else find_experience_for_level(
                    record.get("growth_rate") or "medium", entry.level, True
                ),
            },
            "main": entry.id == self._main_id(),
            "team": self._on_team(entry.id),
            "favorite": entry.favorite,
            "locks": auto_move_replacement_enabled(services.settings),
            "moves": [
                {**_move(move), "locked": normalize_key(move) in locked}
                for move in moves
            ],
            "last_change": change and _change_names(*change),
            "stats": [
                {
                    "k": key,
                    "n": stat_name(*names),
                    "value": entry.value(key),
                    "iv": entry.iv[key],
                    "ev": entry.ev[key],
                    "nature": _nature_effect(key, entry.nature),
                }
                for key, names in STATS.items()
            ],
            "friendship": {
                "now": entry.friendship,
                "goal": readiness.get("min_happiness")
                if self._friendship_and_time()
                else None,
            },
            "ability": {
                "n": ability_name(ability),
                "text": self._ability_text(ability),
            },
            "nature": {"n": nature_name(entry.nature)},
            "caught": entry.caught or None,
            "defeated": _int(record.get("pokemon_defeated")),
            "held": {
                "n": _item_name(entry.held),
                "sprite": _url(get_item_sprite_path(entry.held)),
            }
            if entry.held
            else None,
            "text": self._safely(
                "", _pokedex_text, entry.species, entry.number, self._language()
            ),
            "evolution": self._safely(None, self._evolution, record, entry, readiness),
        }

    def _evolution(self, record, entry, readiness):
        found = evolution_routes(
            record,
            readiness or None,
            friendship_time_enabled=self._friendship_and_time(),
        )
        if not found["routes"] and not found["status"]:
            return None
        routes = []
        for route in found["routes"]:
            species, name = route["id"], search_pokedex_by_id(route["id"])
            routes.append(
                {
                    **route,
                    "dex": self._discovered(species),
                    "n": _species_name(species, name, self._language()),
                    **self._sprite(species, name, entry.shiny, record.get("gender")),
                }
            )
        return {
            **found,
            "routes": routes,
            "line": self._earlier_stages(record, entry),
            # As on the Discovery Map
            "colors": bool(self._setting("gui.ankidex_type_colors", True)),
        }

    def _earlier_stages(self, record, entry):
        """What it evolved from, the first stage first."""
        dex, line = _load_pokedex_cache(), []
        stage = dex.get(search_pokedex_by_id(entry.species)) or {}
        while stage.get("prevo") and len(line) < 3:
            name = _letters(stage["prevo"])
            stage = dex.get(name) or {}
            species = stage.get("actual_id") or stage.get("species_id")
            if not species:
                break
            line.insert(
                0,
                {
                    "id": species,
                    "n": _species_name(species, name, self._language()),
                    "type": (stage.get("types") or ["Normal"])[0],
                    "dex": self._discovered(species),
                    **self._sprite(species, name, entry.shiny, record.get("gender")),
                },
            )
        return line

    def _discovered(self, species):
        """2 for caught, 1 for met and 0 for neither, as in the Ankidex."""
        if self._dex is None:
            self._dex = caught_and_seen(services.db)
        caught, seen = self._dex
        species = 10119 if species == 718 else species  # Zygarde, as in ankidex.js
        return 2 if species in caught else int(species in seen)

    def _ability_text(self, ability):
        if self._abilities is None:
            path = addon_dir / "ankidex" / "abilities.json"
            english = json.loads(path.read_text(encoding="utf-8"))
            self._abilities = {normalize_key(k): text for k, text in english.items()}
        return ability_description(
            ability, self._abilities.get(normalize_key(ability), "")
        )

    # ---------------- Moves ----------------
    @staticmethod
    def _learnable(record, entry):
        """What it can learn from its level, by id."""
        moves = get_all_pokemon_moves(entry.name, entry.level)
        # Older versions saved this list with a Pokémon that isn't in the bundled data.
        saved = record.get("all_attacks")
        if not moves and isinstance(saved, list):
            moves = [move for move in saved if isinstance(move, str)]
        return {normalize_key(move): move for move in moves}

    def _tm_moves(self, entry):
        """What the player's TMs can teach it by id, and why that is nothing."""
        learnable = get_tm_learnset(search_pokedex_by_id(entry.species))
        if not learnable:
            return {}, f"{entry.shown} can't learn any moves from TMs."
        owned = {
            normalize_key(item["item_name"])
            for item in services.db.get_all_items()
            if _is_tm(item) and _int(item["quantity"]) > 0
        }
        moves = {normalize_key(move): move for move in learnable}
        moves = {key: move for key, move in moves.items() if key in owned}
        note = "" if moves else f"{entry.shown} can't learn from any TM you own."
        return moves, note

    def _move_choices(self, individual_id):
        record, entry = self._record(individual_id)
        tms, note = self._tm_moves(entry)
        learnable = self._learnable(record, entry)
        known = {normalize_key(move): move for move in known_moves(record)}

        def rows(moves):
            return sorted(
                map(_move, moves.values()), key=lambda move: _letters(move["n"])
            )

        return {
            "level": rows({**learnable, **known}),
            "tms": rows(tms),
            "tm_note": note,
            # What it could learn again after forgetting it. `level` also has the moves
            # that it only knows from somewhere else, such as an earlier form.
            "again": [*learnable, *tms],
        }

    @contextlib.contextmanager
    def _editing(self, individual_id):
        """The newest record of a Pokémon, saved in one transaction at the end.

        So a change keeps the level or XP that was saved while the page was open, and
        never brings back a Pokémon that is gone.
        """
        with services.db.pokemon_reward_transaction(individual_id) as pokemon:
            if pokemon is None:
                raise Refused(GONE)
            yield pokemon

    def _saved(self, individual_id, pokemon, **live):
        """After a change: update its entry, and the Pokémon in battle if it is that."""
        self._update(individual_id, pokemon)
        main = services.main_pokemon
        if str(getattr(main, "individual_id", None)) == individual_id:
            for name, value in live.items():
                setattr(main, name, value)

    def _moves_saved(self, individual_id, pokemon):
        moves = known_moves(pokemon)
        self._saved(individual_id, pokemon, attacks=moves)
        events.emit("moves_changed", individual_id=individual_id, attacks=moves)

    @staticmethod
    def _shown_moves(pokemon, expected_json):
        """The moves of a record, if they are still the ones on the page."""
        moves = known_moves(pokemon)
        if moves != json.loads(expected_json):
            raise Refused("Its moves have changed in the meantime. Nothing was saved.")
        return moves

    def _teach(self, individual_id, slot, move, expected_json):
        wanted = normalize_key(move)
        with self._editing(individual_id) as pokemon:
            entry = self._entry(0, individual_id, pokemon)
            moves = self._shown_moves(pokemon, expected_json)
            if wanted in map(normalize_key, moves):
                raise Refused(f"{entry.shown} already knows {format_move_name(move)}.")
            choices = {**self._tm_moves(entry)[0], **self._learnable(pokemon, entry)}
            if wanted not in choices:
                raise Refused(
                    f"{entry.shown} can't learn {format_move_name(move)}. It isn't one of "
                    "its moves at this level, and you don't own a TM for it."
                )
            learned, forgotten = choices[wanted], None
            if 0 <= slot < len(moves):
                forgotten, moves[slot] = moves[slot], learned
            elif len(moves) < 4:
                moves.append(learned)
            else:
                raise Refused(
                    f"{entry.shown} already knows four moves. Choose one to replace."
                )
            change_moves(pokemon, moves)
            # Only the player should drop what the player taught.
            set_lock(pokemon, learned, True)
        self._moves_saved(individual_id, pokemon)
        if forgotten is None:
            return f"{entry.shown} learned {format_move_name(learned)}."
        return (
            f"{entry.shown} forgot {format_move_name(forgotten)} and learned "
            f"{format_move_name(learned)}."
        )

    def _forget_move(self, individual_id, slot, expected_json):
        with self._editing(individual_id) as pokemon:
            shown = self._entry(0, individual_id, pokemon).shown
            moves = self._shown_moves(pokemon, expected_json)
            if not 0 <= slot < len(moves):
                raise Refused(f"{shown} doesn't know that move anymore.")
            if len(moves) == 1:
                raise Refused(f"{shown} can't forget its only move.")
            forgotten = moves.pop(slot)
            change_moves(pokemon, moves)
        self._moves_saved(individual_id, pokemon)
        return f"{shown} forgot {format_move_name(forgotten)}."

    def _lock(self, individual_id, move, locked):
        with self._editing(individual_id) as pokemon:
            if normalize_key(move) not in map(normalize_key, known_moves(pokemon)):
                shown = self._entry(0, individual_id, pokemon).shown
                raise Refused(f"{shown} doesn't know {format_move_name(move)} anymore.")
            set_lock(pokemon, move, locked)

    def _take_back(self, individual_id, expected_json):
        with self._editing(individual_id) as pokemon:
            shown = self._entry(0, individual_id, pokemon).shown
            # A newer change can have come since. The page has to show it first.
            self._shown_moves(pokemon, expected_json)
            change = last_change(pokemon)
            if not take_back(pokemon):
                raise Refused(
                    f"{shown} has changed its moves since then, so the last change "
                    "can't be taken back."
                )
        self._moves_saved(individual_id, pokemon)
        names = _change_names(*change)
        if names["forgotten"]:
            return f"{shown} knows {_and(names['forgotten'])} again."
        return f"{shown} no longer knows {_and(names['learned'])}."

    # ---------------- Favorite, name and item ----------------
    def _favorite(self, individual_id, favorite):
        with self._editing(individual_id) as pokemon:
            pokemon["is_favorite"] = bool(favorite)
        self._saved(individual_id, pokemon, is_favorite=bool(favorite))

    def _rename(self, individual_id, nickname):
        nickname = " ".join(nickname.split())
        with self._editing(individual_id) as pokemon:
            before = self._entry(0, individual_id, pokemon).shown
            pokemon["nickname"] = nickname
            after = self._entry(0, individual_id, pokemon).shown
        self._saved(individual_id, pokemon, nickname=nickname)
        return "" if before == after else f"{before} is now called {after}."

    def _items(self):
        """What a Pokémon can hold, from the player's bag."""
        items = []
        for row in services.db.get_all_items():
            name, count = row["item_name"], _int(row["quantity"])
            if not name or count <= 0 or not _can_be_held(row):
                continue
            blocked = is_unavailable_in_picker(name)
            items.append(
                {
                    "item": name,
                    "n": _item_name(name),
                    "sprite": _url(get_item_sprite_path(name)),
                    "count": count,
                    "text": item_description(name, self._describe_item(name) or ""),
                    "blocked": services.translator.translate("item_effect_unavailable")
                    if blocked
                    else "",
                }
            )
        return sorted(items, key=lambda i: (bool(i["blocked"]), _letters(i["n"])))

    def _give(self, individual_id, item):
        record, entry = self._record(individual_id)
        choice = next((row for row in self._items() if row["item"] == item), None)
        if choice is None:
            raise Refused(f"There is no {_item_name(item)} to give in your bag.")
        if choice["blocked"]:
            raise Refused(choice["blocked"])
        if entry.held == item:
            raise Refused(f"{entry.shown} already holds {choice['n']}.")
        add_missing_fields(record)
        PokemonObject.from_dict(record).give_held_item(item)
        self._tell_the_battle(individual_id)
        message = f"{entry.shown} now holds {choice['n']}."
        if entry.held:
            message += f" {_item_name(entry.held)} is back in your bag."
        return message

    @staticmethod
    def _tell_the_battle(individual_id):
        """A new item counts from the next turn, as when it is given in the reviewer."""
        main = services.main_pokemon
        if str(getattr(main, "individual_id", None)) != individual_id:
            return
        from ..battle_loop import _state
        from ..poke_engine_hooks import sync_active_pokemon_item

        sync_active_pokemon_item(_state.new_state, main)
        if services.reviewer is not None:
            services.reviewer.refresh_hud()

    def _take_item(self, individual_id):
        record, entry = self._record(individual_id)
        if not entry.held:
            raise Refused(f"{entry.shown} doesn't hold an item.")
        add_missing_fields(record)
        PokemonObject.from_dict(record).remove_held_item()
        self._tell_the_battle(individual_id)
        return f"{_item_name(entry.held)} is back in your bag."

    # ---------------- Team ----------------
    def _add_to_team(self, individual_id):
        """Put a Pokémon in the first free place of the team."""
        record, entry = self._record(individual_id)
        if locked := why_locked(record, services.db, entry.shown):
            raise Refused(locked)

        def add(ids):
            if individual_id in ids:
                raise Refused(f"{entry.shown} is already on your team.")
            if len(ids) >= TEAM_SIZE:
                raise Refused("Your team is full. Remove a Pokémon from it first.")
            return [*ids, individual_id]

        self._change_team(add)
        return f"{entry.shown} joined your team."

    def _name_on_team(self, individual_id):
        """What to call a member, also one whose record is damaged."""
        entry = self._safely(
            None, self._entry, 0, individual_id, services.db.get_pokemon(individual_id)
        )
        return entry.shown if entry else "The unreadable Pokémon"

    def _place_in_team(self, individual_id, place, shown):
        """Put a Pokémon in a place of the team.

        A member changes places with the one that is there. A Pokémon from a box takes
        its place, and that one goes to the box. In an empty place it comes last, as the
        team has no gaps.

        Parameters
        ----------
        individual_id : str
            The Pokémon that moves.
        place : int
            The place on the page, from 0 to 5.
        shown : str
            The ids that the page shows, as JSON. With another team by now, a different
            Pokémon could lose its place, so the change is refused.
        """
        shown = json.loads(shown)
        if not 0 <= place < TEAM_SIZE:
            raise Refused("There is no such place on your team.")
        message = ""

        def put(ids):
            """The team after the change, for ``_change_team``."""
            nonlocal message
            if ids[:TEAM_SIZE] != shown:
                raise Refused("Your team has changed. Try it again.")
            ids = list(ids)
            there = ids[place] if place < len(ids) else None
            if individual_id in ids:
                name = self._name_on_team(individual_id)
                at = ids.index(individual_id)
                if there is None:
                    ids.append(ids.pop(at))
                    message = f"{name} is last on your team now."
                elif there != individual_id:
                    ids[at], ids[place] = there, individual_id
                    other = self._name_on_team(there)
                    # A seventh member is in a box on the page, and so is the other one now.
                    message = (
                        f"{name} and {other} changed places."
                        if at < TEAM_SIZE
                        else f"{name} took the place of {other}."
                    )
                return ids
            record, entry = self._record(individual_id)
            if locked := why_locked(record, services.db, entry.shown):
                raise Refused(locked)
            if there is None:
                message = f"{entry.shown} joined your team."
                return [*ids, individual_id]
            ids[place] = individual_id
            message = f"{entry.shown} took the place of {self._name_on_team(there)}."
            return ids

        self._change_team(put)
        return message

    def _remove_from_team(self, individual_id):
        """Take a Pokémon off the team, also one whose record is damaged."""
        name = self._name_on_team(individual_id)
        is_owned = any(self._rows([individual_id]))

        def remove(ids):
            if individual_id not in ids:
                raise Refused(f"{name} isn't on your team." if is_owned else GONE)
            return [other for other in ids if other != individual_id]

        self._change_team(remove)
        return f"{name} left your team."

    def _change_team(self, change):
        """Save ``change(ids)`` as the team. All or nothing.

        The team is read in the same transaction, so a change never undoes another one,
        and a team that can't be read is never saved as an empty one. Ids without a
        Pokémon are dropped.
        """
        db = services.db
        with db.lease_connection() as conn:
            try:
                if not conn.in_transaction:
                    conn.execute("BEGIN IMMEDIATE")
                ids = self._team_ids(conn.execute)
                owned = conn.execute(
                    "SELECT individual_id FROM captured_pokemon WHERE individual_id "
                    f"IN ({','.join('?' * len(ids))})",
                    tuple(ids),
                ).fetchall()
                owned = {str(row[0]) for row in owned}
                team = change([key for key in ids if key in owned])
                db.save_team([{"individual_id": key} for key in team], commit=False)
                conn.commit()
            except BaseException:
                conn.rollback()
                raise
        if services.trainer_card is not None:
            try:
                services.trainer_card.reload_team()
            except Exception as error:
                self._log("warning", f"The trainer card has the old team: {error!r}")

    # ---------------- Goodbyes ----------------
    def record(self, individual_id):
        """A Pokémon as it is saved right now. Refused if it is gone."""
        return self._record(individual_id)[0]

    def tradable(self, individual_id):
        """The record of a Pokémon that may be traded, and its row for ``traded``."""
        record, _ = self._not_in_battle(individual_id, "trade")
        if kept := why_not_traded(record):
            raise Refused(kept)
        row = next(self._rows([individual_id]))[0]
        return record, row

    def possible_evolution(self, individual_id, target):
        """The species of a Pokémon that can evolve into ``target`` right now, and the
        item from the bag that this uses up, if any."""
        record, entry = self._record(individual_id)
        found = evolution_routes(
            record, friendship_time_enabled=self._friendship_and_time()
        )
        for route in found["routes"]:
            if route["id"] == target and route["now"]:
                return record["id"], route["item"]
        # With another one ready, the status is not about what was asked.
        why = found["status"] if found["ready_id"] is None else ""
        raise Refused(why or f"{entry.shown} can't evolve right now.")

    def _not_in_battle(self, individual_id, action):
        record, entry = self._record(individual_id)
        if individual_id == self._main_id():
            raise Refused(
                f"{entry.shown} is in battle, so you can't {action} it. Make another "
                "Pokémon active first."
            )
        return record, entry

    def _release(self, individual_id):
        _, entry = self._not_in_battle(individual_id, "release")
        db = services.db
        # All or nothing, or an error could cost the player the item or the Pokémon.
        with db.lease_connection() as conn:
            try:
                conn.execute(
                    "UPDATE captured_pokemon SET data = data WHERE 0"
                    if conn.in_transaction
                    else "BEGIN IMMEDIATE"
                )
                row = conn.execute(
                    "SELECT is_main, data FROM captured_pokemon WHERE individual_id = ?",
                    (individual_id,),
                ).fetchone()
                record = db._deobfuscate(row["data"]) if row else None
                if not record:
                    raise Refused(GONE)
                if row["is_main"]:
                    raise Refused(
                        f"{entry.shown} is in battle, so you can't release it."
                    )
                history = {
                    "id": record.get("id"),
                    "name": record.get("name"),
                    "shiny": record.get("shiny", False),
                    "pokemon_defeated": record.get("pokemon_defeated", 0),
                    "individual_id": individual_id,
                    "released_date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                }
                conn.execute(
                    "INSERT OR IGNORE INTO pokemon_history (individual_id, data) "
                    "VALUES (?, ?)",
                    (individual_id, db._obfuscate(history)),
                )
                held = record.get("held_item")
                if held:
                    returned = conn.execute(
                        "UPDATE items SET quantity = quantity + 1 WHERE item_name = ?",
                        (held,),
                    )
                    if not returned.rowcount:
                        db.add_item(held, 1, commit=False)
                conn.execute(
                    "DELETE FROM team WHERE individual_id = ?", (individual_id,)
                )
                conn.execute(
                    "DELETE FROM captured_pokemon WHERE individual_id = ?",
                    (individual_id,),
                )
                conn.commit()
            except BaseException:
                conn.rollback()
                raise
        db._clear_reviewer_ownership_cache()
        if held:
            drop_reached_goal(held)
        # XP Share would fail with a Pokémon that doesn't exist.
        if str(self._setting("trainer.xp_share", None)) == individual_id:
            services.settings.set("trainer.xp_share", None)
        if self._entries and self._entries.pop(individual_id, None):
            token, count = self._read_from
            self._read_from = (token, count - 1)
        events.emit(
            "release",
            pokemon=entry.name,
            id=entry.species,
            individual_id=individual_id,
        )
        message = f"{entry.shown} was released."
        return f"{message} {_item_name(held)} is back in your bag." if held else message

    def traded(self, record, row):
        """Clean up after a trade in the trade window. Return the id of the new Pokémon.

        A code carries no items, so what the old Pokémon held goes back to the bag.
        """
        self.forget()
        db, individual_id = services.db, str(record["individual_id"])
        if db.get_pokemon(individual_id) is not None:
            return None
        if record.get("held_item"):
            give_item(record["held_item"])
        # get_team() doesn't show a locked gift, so saving that again would drop it.
        with db.lease_connection() as conn:
            conn.execute("DELETE FROM team WHERE individual_id = ?", (individual_id,))
            conn.commit()
        new = db.execute(
            "SELECT individual_id FROM captured_pokemon WHERE rowid = ?", (row,)
        ).fetchone()
        return new and str(new["individual_id"])


# ---------------- Reading records ----------------
def _int(value, default=0):
    """A number from a save. One that is far too large is damage, too."""
    try:
        number = int(float(value))
    except (TypeError, ValueError, OverflowError):
        return default
    return number if abs(number) < 10**9 else default


def _number_and_generation(species):
    """The Pokédex number of a species or form, and the generation it counts for.

    A form belongs to the generation of its species, as in the Ankidex.
    """
    number = species
    if species >= 10000:
        form = _load_pokedex_cache().get(search_pokedex_by_id(species)) or {}
        number = _int(form.get("species_id")) or species
    generations = enumerate(gen_ids.values(), start=1)
    return number, next((gen for gen, last in generations if number <= last), 0)


def _species_name(species, name, language):
    """What a player calls the species, with a form that its name leaves out."""
    return add_form_to_name(resolve_display_name(species, name, "", language), species)


def _shown_and_search(species, name, nickname, language):
    """The name a player sees, and everything the search finds it by."""
    local = _species_name(species, name, language)
    shown = resolve_display_name(species, name, nickname, language)
    if shown == resolve_display_name(species, name, "", language):
        shown = local
    names = "\n".join({shown, local, name, get_pretty_name_for_name(name)})
    return shown, names.casefold(), "\n".join(map(_letters, names.split("\n")))


def _letters(text):
    """Letters and digits without accents, so that "flabebe" finds Flabébé."""
    plain = re.sub("[\u0300-\u036f]", "", unicodedata.normalize("NFKD", text))
    # Put Japanese letters such as ゼ together again.
    return normalize_key(unicodedata.normalize("NFC", plain))


def _stats_of(record, name):
    """Base stats, IVs and EVs. What can't be read counts as nothing."""
    # A caught Pokémon has its base stats as "stats".
    found = (record.get("base_stats"), record.get("stats"))
    base = next(filter(is_valid_base_stats, found), None)
    if base is None:
        base = search_pokedex(name, "baseStats")
    iv, ev = (
        {key: _int(stats.get(key)) for key in STATS}
        if isinstance(stats, dict)
        else dict.fromkeys(STATS, 0)
        for stats in (record.get("iv"), record.get("ev"))
    )
    return (base if is_valid_base_stats(base) else {}), iv, ev


def _types_of(record, name):
    types = record.get("type")
    if not isinstance(types, (list, str)) or not types:
        types = search_pokedex(name, "types")
    types = [types] if isinstance(types, str) else types
    return tuple(str(name).title() for name in types if name)


def _arrange(entries, query, sort):
    """The entries that the filters let through, in order. Ties stay newest first."""
    text = str(query.get("search") or "").strip().casefold()
    letters = _letters(text)
    number = re.fullmatch(r"#?0*(\d+)", text)
    number = number and int(number[1])
    kind, tier = query.get("type"), str(query.get("tier") or "").casefold()
    gen = _int(query.get("gen"))
    found = [
        entry
        for entry in entries
        if (not kind or kind in entry.types)
        and (not gen or gen == entry.gen)
        and (not tier or tier in entry.tiers)
        and (not query.get("favorite") or entry.favorite)
        and (not query.get("gift") or entry.gift)
        and (not query.get("shiny") or entry.shiny)
        and (not query.get("holding") or entry.held)
        and (
            not text
            or text in entry.search
            or (letters and letters in entry.letters)
            or entry.number == number
        )
    ]
    descending = bool(query.get("descending", True))
    if sort == "date":
        return found if descending else found[::-1]
    keys = {
        "name": lambda entry: _letters(entry.shown) or entry.shown,
        "id": lambda entry: (entry.number, entry.species),
        "level": lambda entry: entry.level,
    }
    return sorted(
        found,
        key=keys.get(sort) or (lambda entry: entry.value(sort)),
        reverse=descending,
    )


# ---------------- Words and pictures ----------------
def _url(path):
    """The address of a picture for the page, which is in a folder of the add-on."""
    path = Path(path)
    text = path.as_posix()
    sprites = text.find("user_files/sprites/")
    if sprites >= 0:
        return f"../{text[sprites:]}"
    try:
        return f"../{path.relative_to(addon_dir).as_posix()}"
    except ValueError:
        return path.as_uri()


def _move(move):
    """A row for a saved move. One that Ankimon doesn't know has only its name."""
    data = _load_moves_cache().get(normalize_key(move)) or {}
    kind = data.get("type") or "Normal"
    accuracy = data.get("accuracy")
    return {
        "m": move,
        "id": normalize_key(move),
        "n": format_move_name(move),
        "t": kind,
        "tn": type_name(kind, kind),
        "class": data.get("category") or "Status",
        "power": _int(data.get("basePower")) or None,
        # True means that it never misses.
        "accuracy": None if accuracy is True else _int(accuracy) or None,
        "pp": _int(data.get("pp")),
        "text": format_move_description(
            move, data.get("shortDesc") or data.get("desc") or ""
        ),
    }


def _change_names(before, after):
    """The moves that an automatic change brought, and the ones it dropped."""
    old, new = ({normalize_key(move) for move in moves} for moves in (before, after))
    return {
        "learned": [format_move_name(m) for m in after if normalize_key(m) not in old],
        "forgotten": [
            format_move_name(m) for m in before if normalize_key(m) not in new
        ],
    }


def _nature_effect(stat, nature):
    change = PokemonObject.get_nature_stat_mult(stat, nature) - 1
    return (change > 0) - (change < 0)


MEGA_ENTRY = (
    "Mega Evolution has filled it with energy, changing its body and making it far "
    "stronger."
)
GMAX_ENTRY = (
    "Gigantamaxing has made it enormous, changing its body and making it far stronger."
)


@lru_cache(maxsize=1)
def _english_entries():
    path = addon_dir / "ankidex" / "pokedex_flavor.json"
    return json.loads(path.read_text(encoding="utf-8"))


def _pokedex_text(species, number, language):
    """The entry of a species, the same one as in the Ankidex (entryText in ankidex.js).

    The English texts of the CSV are from the first games, which write POKéMON.
    """
    forme = str(search_pokedex(search_pokedex_by_id(species), "forme") or "")
    for form, power in (("Mega", MEGA_ENTRY), ("Gmax", GMAX_ENTRY)):
        if form in forme:
            return power
    language = _normalize_language_id(language)
    if language != ENGLISH:
        found = _load_pokemon_descriptions_csv().get((number, language))
        if found:
            return " ".join(found[0].split())
    return _english_entries().get(str(number), "")


def _item_name(name):
    return item_name(name, name.replace("-", " ").title())


def _is_tm(item):
    kind = (item.get("extra_data") or {}).get("type")
    return kind == "TM" or item.get("category_id") == 37


def _can_be_held(item):
    """Whether an item from the bag is one that a Pokémon can hold (#1338)."""
    name = normalize_item_identifier(item["item_name"])
    if _is_tm(item) or name in USED_FROM_THE_BAG:
        return False
    # Berries and gems are listed too, with the reason why they can't be given yet.
    if is_unavailable_in_picker(name):
        return True
    row = load_items_cost_index().get(name)
    category = item.get("category_id") or _int(row and row.get("category_id"))
    # The Bag offers to give what it knows nothing about, too.
    return category in HELD_CATEGORIES or not category


def _and(names):
    return " and ".join(filter(None, [", ".join(names[:-1]), names[-1]]))
