from typing import Optional, Union
import json
import math
import os
import uuid

from ..services import services
from .database_manager import canonicalize_pokemon_record, is_shedinja

# NOTE: give_item is imported lazily inside give_back_held_item() (below) rather
# than here. utils imports pokedex_functions which imports this module, so a
# top-level `from ..utils import give_item` forms an import cycle that breaks
# whichever module in it loads first. The lazy import sidesteps that entirely.
from ..functions.sprite_functions import get_sprite_path
from ..functions.item_usage import is_non_holdable

from ..poke_engine.objects import Pokemon
from ..resources import pkmnimgfolder, mainpokemon_path, mypokemon_path


# Status conditions that stay with a Pokémon when it switches out, as in the
# games. Confusion and other volatile conditions end on a switch, and fainting
# is not a condition a Pokémon brings back.
_LASTING_STATUSES = frozenset({"brn", "frz", "par", "psn", "tox", "slp"})

# The lasting status of each benched individual, for this session. A team row
# stores no status (nor does the active Pokémon's save), so this is where a
# poisoned Pokémon's poison waits until it switches back in.
_benched_statuses = {}


def normalize_trainer_name(value) -> Optional[str]:
    """Return a trimmed, length-bounded trainer name, or None when empty/unusable."""
    if not isinstance(value, str):
        return None
    name = " ".join(value.split())
    if not name:
        return None
    return name[:64].rstrip()


def current_trainer_name() -> Optional[str]:
    """Return the active trainer's name from settings or trainer_card, or None."""
    settings = services.settings
    if settings is not None:
        name = normalize_trainer_name(settings.get("trainer.name"))
        if name:
            return name
    trainer_card = services.trainer_card
    if trainer_card is not None:
        name = normalize_trainer_name(getattr(trainer_card, "trainer_name", None))
        if name:
            return name
    return None


def is_lasting_status(status):
    """Whether ``status`` stays with a Pokémon through a switch."""
    return str(status or "").strip().lower() in _LASTING_STATUSES


def _bench_key(individual_id):
    return None if individual_id is None else str(individual_id)


def bench_status(individual_id, status):
    """Remember ``individual_id``'s lasting status as it leaves, or forget it."""
    key = _bench_key(individual_id)
    if key is None:
        return
    status = str(status or "").strip().lower()
    if status in _LASTING_STATUSES:
        _benched_statuses[key] = status
    else:
        _benched_statuses.pop(key, None)
        _status_rest_since.pop(key, None)


def benched_status(individual_id):
    """The lasting status ``individual_id`` took to the bench, or "fighting"."""
    return _benched_statuses.get(_bench_key(individual_id), "fighting")


def status_on_leaving(pokemon):
    """The status ``pokemon`` takes to the bench as it switches out.

    Natural Cure ends a status on switching out, as in the games, and so does
    the classic swap rule (battle.heal_on_swap), which fully heals the Pokémon
    leaving as well as the one arriving.
    """
    status = getattr(pokemon, "battle_status", None)
    if not is_lasting_status(status):
        return status
    ability = getattr(pokemon, "ability", None)
    if pokemon is getattr(services, "main_pokemon", None):
        from ..battle_loop import outgoing_ability_for_swap

        ability = outgoing_ability_for_swap(pokemon)
    if str(ability or "").lower().replace(" ", "").replace("-", "") == "naturalcure":
        return "fighting"
    from ..functions.hp_recovery import swap_heals

    if swap_heals(getattr(services, "settings", None)):
        return "fighting"
    return status


def bench_outgoing(pokemon):
    """Send ``pokemon``'s lasting status (if it keeps one) to the bench."""
    bench_status(getattr(pokemon, "individual_id", None), status_on_leaving(pokemon))


# Set by credit_rest on a record whose rest has just cured its status.
REST_CURED_KEY = "rest_cured"


def with_session_status(record):
    """``record`` without the status a saved row may hold.

    A save keeps no lasting status, and the "fighting" an old evolution or
    trade left in a row is stale: the session's own status (the live one, or
    the one benched with the Pokémon) is the true one. Only a cure that rest
    has just credited (``REST_CURED_KEY``, set by credit_rest) is applied.
    """
    record = dict(record)
    record.pop("battle_status", None)
    if record.pop(REST_CURED_KEY, False):
        record["battle_status"] = "fighting"
    return record


def clear_session_statuses(active=None):
    """End every status of this session (the profile is closing).

    Forgets every benched status and rest clock: both maps are keyed by
    individual only, so they must not outlive the save their Pokémon belong
    to. Also cures ``active``, the live active Pokémon, and the ongoing
    battle's copy of its status. A save keeps no status, so a restart brings
    it back healthy; reopening the profile without a restart must too, or its
    next switch would bench the old status again.
    """
    _benched_statuses.clear()
    _status_rest_since.clear()
    _cure_active(active)


def _cure_active(active):
    """Cure ``active``'s live lasting status and the ongoing battle's copy."""
    if active is None or not is_lasting_status(getattr(active, "battle_status", None)):
        return
    active.battle_status = "fighting"
    from ..battle_loop import publish_active_status

    publish_active_status(active)


# Rest toward curing a lasting status, for this session: individual ->
# (status, when it began resting at full HP with that status). Kept here, not
# in the save, because the status itself is not saved. The clock runs on the
# bench too; it is credited whenever the battle loop rests the active Pokémon.
_status_rest_since = {}


def cure_benched_status(individual_id):
    """Forget ``individual_id``'s lasting status and its rest toward a cure."""
    key = _bench_key(individual_id)
    _benched_statuses.pop(key, None)
    _status_rest_since.pop(key, None)


def cure_status(individual_id, active=None):
    """Cure ``individual_id``'s lasting status, wherever it is held.

    Forgets its benched status and rest toward a cure and, when ``active``
    (the live active Pokémon) is that individual, cures it and the ongoing
    battle's copy too. A reload keeps the live status of the same individual,
    so a cure committed elsewhere (evolution) must reach it here.
    """
    cure_benched_status(individual_id)
    if active is not None and getattr(active, "individual_id", None) == individual_id:
        _cure_active(active)


def restart_status_rest(individual_id):
    """Drop ``individual_id``'s rest toward a cure, keeping its status.

    For a battle round that damaged it or ended its status: rest toward a
    cure counts only from the last time either happened.
    """
    _status_rest_since.pop(_bench_key(individual_id), None)


def settle_status_rest(now):
    """Restart every status-rest clock at ``now``, crediting no time.

    For HP regeneration being switched on or off: no rest is credited while it
    is off, and a benched Pokémon's clock only settles when it rests as the
    active Pokémon.
    """
    for key, (status, _since) in list(_status_rest_since.items()):
        _status_rest_since[key] = (status, now)


def rest_lasting_status(pokemon, now, heal=True, reached_full=False):
    """Credit rest toward curing ``pokemon``'s lasting status; True if cured.

    See ``hp_recovery.rest_status`` for the rule. ``reached_full`` says that
    regeneration has just brought this wounded Pokémon to full HP. A cure sets
    the Pokémon to "fighting"; the caller updates the battle engine.
    """
    from ..functions.hp_recovery import rest_status

    key = _bench_key(getattr(pokemon, "individual_id", None))
    if key is None:
        return False
    status = str(getattr(pokemon, "battle_status", "") or "").strip().lower()
    if status not in _LASTING_STATUSES:
        _status_rest_since.pop(key, None)
        return False
    clock = _status_rest_since.get(key)
    # A clock belongs to the status it was started for.
    since = clock[1] if clock is not None and clock[0] == status else None
    cured, since = rest_status(
        getattr(pokemon, "current_hp", 0),
        getattr(pokemon, "max_hp", 0),
        since,
        now,
        heal=heal,
        reached_full=reached_full,
    )
    if since is None:
        _status_rest_since.pop(key, None)
    else:
        _status_rest_since[key] = (status, since)
    if cured:
        pokemon.battle_status = "fighting"
        cure_benched_status(key)
    return cured


class PokemonObject:
    _DEFAULT_BASE_STATS = {
        "hp": 1,
        "atk": 1,
        "def": 1,
        "spa": 1,
        "spd": 1,
        "spe": 1,
    }
    _STAT_KEYS = ("hp", "atk", "def", "spa", "spd", "spe")

    @classmethod
    def sanitize_base_stats(cls, base_stats) -> Optional[dict]:
        """Return a copied dict if base_stats is non-empty with valid numeric stat values."""
        if not isinstance(base_stats, dict) or not base_stats:
            return None
        has_stat_key = False
        for key, value in base_stats.items():
            if key in cls._STAT_KEYS:
                has_stat_key = True
                if (
                    isinstance(value, bool)
                    or not isinstance(value, (int, float))
                    or not math.isfinite(value)
                    or value < 0
                ):
                    return None
        return dict(base_stats) if has_stat_key else None

    def __init__(
        self,
        type,
        name: str,
        id: int,
        shiny: bool,
        level: int,
        ability,
        gender: str,
        growth_rate: str,
        captured_date: Optional[str],
        tier: str,
        individual_id: str,
        current_hp=None,
        base_stats=None,
        attacks=None,
        base_experience=0,
        hp=None,
        ev=None,
        iv=None,
        battle_status="Fighting",
        xp=0,
        position=(0, 0),
        nickname="",
        moves=None,
        ev_yield=None,
        friendship=0,
        everstone=False,
        evolution_rejected=False,
        pokemon_defeated=0,
        is_favorite=False,
        held_item: Union[str, None] = None,
        evo_condition=None,
        gift_id=None,
        gift_from=None,
        captured_by: Optional[str] = None,
        **kwargs,
    ):
        # Unique identifier
        self.individual_id = individual_id
        self.name = name
        self.nickname = nickname
        self.shiny = shiny
        self.id = id
        self.level = level
        self.ability = ability
        self.type = type
        self.gender = gender
        self.tier = tier
        self.everstone = everstone
        self.evolution_rejected = evolution_rejected
        self.evo_condition = self._normalize_evo_condition(evo_condition)
        # The gift that it came from, and who gave it. AnkimonDB keeps both in the save.
        self.gift_id = gift_id
        self.gift_from = gift_from
        self.pokemon_defeated = pokemon_defeated

        if not ability or str(ability).strip().lower() in ("none", "no ability", ""):
            self.ability = "Run Away"
        else:
            self.ability = ability

        # Stats
        self.base_stats = self.sanitize_base_stats(base_stats) or dict(
            self._DEFAULT_BASE_STATS
        )
        self.ev = {
            k: int(v)
            for k, v in (
                ev or {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0}
            ).items()
        }
        default_iv = {"hp": 15, "atk": 15, "def": 15, "spa": 15, "spd": 15, "spe": 15}
        iv_data = iv if isinstance(iv, dict) else {}

        def normalize_iv(value):
            try:
                return max(0, min(31, int(value)))
            except (TypeError, ValueError):
                return 15

        self.iv = {
            key: normalize_iv(iv_data.get(key, default))
            for key, default in default_iv.items()
        }
        self.ev_yield = {
            k: int(v)
            for k, v in (
                ev_yield or {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0}
            ).items()
        }

        # Attacks and moves
        self.attacks = list(attacks) if attacks else ["Struggle"]
        self.moves = list(moves) if moves else []

        # Experience and growth
        self.base_experience = base_experience
        self.growth_rate = growth_rate
        self.xp = xp
        self.friendship = friendship

        # Battle and status
        self.battle_status = self._normalize_battle_status(battle_status)
        self.battle_rounds = 0  # Rounds fought against this wild Pokémon
        self.already_caught = False  # Saved, but not replaced by a new one yet
        # A throw takes this turn. The next wild Pokémon inherits it, or catching
        # one after another would need no reviews. Only a battle turn clears it.
        self.ball_thrown = False
        self.position = (
            tuple(position) if isinstance(position, (list, tuple)) else (0, 0)
        )
        self.stat_stages = kwargs.get(
            "stat_stages",
            {
                "atk": 0,
                "def": 0,
                "spa": 0,
                "spd": 0,
                "spe": 0,
                "accuracy": 0,
                "evasion": 0,
            },
        )
        self.volatile_status = set(kwargs.get("volatile_status", []))
        self.nature = kwargs.get("nature") or "serious"
        self.mega = bool(kwargs.get("mega", False))
        self.special_form = kwargs.get("special_form")
        self.held_item = held_item

        self.max_hp = self.calculate_max_hp()
        hp_source: dict = {
            "level": self.level,
            "base_stats": self.base_stats,
            "iv": self.iv,
            "ev": self.ev,
        }
        if current_hp is not None:
            hp_source["current_hp"] = current_hp
        if hp is not None:
            hp_source["hp"] = hp
        resolved_hp = canonicalize_pokemon_record(hp_source, allow_legacy_hp=True).get(
            "current_hp"
        )
        self.hp = self._normalize_hp(resolved_hp, self.max_hp, self.max_hp)
        self.current_hp = self.hp

        self.is_favorite = is_favorite
        self.captured_date = captured_date
        self.captured_by = normalize_trainer_name(captured_by)

    @property
    def display_name(self) -> str:
        """Return the nickname if present and not redundant, else the official pretty name."""
        try:
            from ..functions.pokedex_functions import (
                get_pokemon_diff_lang_name,
                get_pretty_name_for_name,
            )

            # Access the language setting via the service seam if available.
            lang = 9
            settings = services.settings
            if settings is not None:
                lang = int(settings.get("misc.language", 9))

            # int-cast like the sibling properties: ids read from legacy /
            # migrated JSON records may be strings, and a str id would raise
            # inside get_pokemon_diff_lang_name's `>= 10000` comparison.
            pretty_name = get_pokemon_diff_lang_name(int(self.id), lang)
            if pretty_name == "No Translation in this language":
                pretty_name = get_pretty_name_for_name(self.name)

            # The English pretty name — the catch flow auto-stores THIS as the
            # "nickname" regardless of the current language, so a JP/DE/… player
            # would otherwise see "Paldean Wooper" instead of パルデアウパー.
            english_name = get_pretty_name_for_name(self.name)

            if self.nickname:
                # Check if the nickname is just a variation of the internal /
                # localized / English name.
                def normalize(s):
                    return (
                        str(s)
                        .lower()
                        .replace(" ", "")
                        .replace("-", "")
                        .replace("'", "")
                        .replace(".", "")
                        .replace(":", "")
                    )

                norm_nick = normalize(self.nickname)
                if norm_nick not in (
                    normalize(self.name),
                    normalize(pretty_name),
                    normalize(english_name),
                ):
                    return self.nickname

            return pretty_name
        except Exception:
            try:
                from ..functions.pokedex_functions import get_pretty_name_for_name

                return (
                    self.nickname
                    if self.nickname
                    else get_pretty_name_for_name(self.name)
                )
            except Exception:
                return self.nickname if self.nickname else self.name.title()

    @property
    def pokedex_id(self) -> int:
        """Return the base species Pokédex ID (resolving form ids >= 10000 to their species)."""
        try:
            from ..functions.pokedex_functions import (
                search_pokedex_by_id,
                search_pokedex,
                safe_int,
            )

            actual_id = int(self.id)
            if actual_id >= 10000:
                internal_name = search_pokedex_by_id(actual_id)
                if internal_name and internal_name != "Pokémon not found":
                    sid = safe_int(search_pokedex(internal_name, "species_id"))
                    if sid:
                        return sid
            return actual_id
        except Exception:
            # Keep the declared `-> int` contract even for garbage ids.
            try:
                return int(getattr(self, "id", 1))
            except (TypeError, ValueError):
                return 1

    @property
    def generation(self) -> int:
        """Return the generation in which this Pokémon (or form) was introduced."""
        try:
            from ..functions.pokedex_functions import (
                search_pokedex_by_id,
                search_pokedex,
            )
            from ..const import gen_ids
            from ..functions import encounter_data

            actual_id = int(self.id)

            # 1. Check for a regional-form intro gen first. REGIONAL_FORME_GEN is
            # owned by the encounter-overhaul leaf (functions/encounter_data.py);
            # until that lands this getattr yields {} and regional forms fall
            # through to their base-species generation below.
            if actual_id >= 10000:
                internal_name = search_pokedex_by_id(actual_id)
                if internal_name and internal_name != "Pokémon not found":
                    forme = search_pokedex(internal_name, "forme") or ""
                    intro_gen = getattr(encounter_data, "REGIONAL_FORME_GEN", {}).get(
                        forme
                    )
                    if intro_gen:
                        return intro_gen

            # 2. Fallback to base-species generation.
            species_id = self.pokedex_id

            # Sort by max_id to match the lowest possible gen.
            sorted_gens = sorted(gen_ids.items(), key=lambda x: x[1])
            for gen_key, max_val in sorted_gens:
                if species_id <= max_val:
                    # Parse "gen_1" -> 1
                    try:
                        return int(gen_key.split("_")[1])
                    except Exception:
                        continue

            # If the ID is beyond known gens, return the last gen.
            if sorted_gens:
                return int(sorted_gens[-1][0].split("_")[1])
            return 1
        except Exception:
            # Emergency fallback based on common ID ranges if imports fail.
            # int-cast defensively: a str id would crash the fallback itself.
            try:
                sid = int(getattr(self, "id", 1))
            except (TypeError, ValueError):
                sid = 1
            if sid <= 151:
                return 1
            if sid <= 251:
                return 2
            if sid <= 386:
                return 3
            if sid <= 493:
                return 4
            if sid <= 649:
                return 5
            if sid <= 721:
                return 6
            if sid <= 809:
                return 7
            if sid <= 905:
                return 8
            return 9

    @classmethod
    def calc_stat(
        cls,
        stat_name: str,
        base_stat_val: int,
        level: int,
        iv: int,
        ev: int,
        nature: str,
        pokemon_id=None,
        pokemon_name=None,
    ) -> int:
        # Pass the species for an "hp" lookup: Shedinja (#292) is always 1 HP,
        # whatever its level, IVs or EVs would otherwise give it.
        if stat_name == "hp":
            if is_shedinja(pokemon_id, pokemon_name):
                return 1
            hp = (
                10 + level + int((2 * base_stat_val + iv + int(ev / 4)) * level / 100)
            )  # Formula found on bulbapedia
            return int(hp)
        elif stat_name in ("atk", "def", "spa", "spd", "spe"):
            nature_mult = PokemonObject.get_nature_stat_mult(
                stat_name, nature
            )  # Formula found on bulbapedia
            stat = (
                5 + int((2 * base_stat_val + iv + int(ev / 4)) * level / 100)
            ) * nature_mult
            return int(stat)
        raise ValueError(f"Received an unknown stat_name : {stat_name}")

    @property
    def stats(self) -> dict:
        _dict = {}
        for key, val in self.base_stats.items():
            if key not in ("hp", "atk", "def", "spa", "spd", "spe"):
                continue
            _dict[key] = PokemonObject.calc_stat(
                key,
                val,
                self.level,
                self.iv[key],
                self.ev[key],
                self.nature,
                pokemon_id=self.id,
                pokemon_name=self.name,
            )
        return _dict

    @stats.setter
    def stats(self, value):
        raise AttributeError(
            "Setting the value of the stats of a Pokemon is forbidden as they are automatically calculated using their base stats. You can instead set the base_stats of the Pokemon."
        )

    @property
    def cp(self) -> int:
        """Combat Power — Pokemon GO style formula.

        ``CP = floor(Attack × √Defense × √Stamina × CPM² / 10)``

        Uses raw stats (base + IV + EV/4) so CPM is the sole level
        multiplier.  See :func:`business.calculate_pokemon_go_cp`.

        Memoized: attribute assignment to ``level``, ``ev``, ``iv``, or
        ``base_stats`` invalidates the cache via ``__setattr__``. Mutating
        those containers in-place (e.g. ``self.ev["atk"] += 1``) does not,
        so call :meth:`invalidate_cp_cache` explicitly at those sites.
        """
        cached = getattr(self, "_cached_cp", None)
        if cached is not None:
            return cached
        # Local import to avoid a circular dependency with ``business``.
        from ..business import calculate_pokemon_go_cp, pokemon_go_raw_stats

        attack, defense, stamina = pokemon_go_raw_stats(
            self.base_stats, self.iv, self.ev
        )
        cp_val = calculate_pokemon_go_cp(attack, defense, stamina, self.level)
        object.__setattr__(self, "_cached_cp", cp_val)
        return cp_val

    def invalidate_cp_cache(self) -> None:
        """Drop memoized CP so the next ``cp`` access recomputes.

        Call after mutating ``ev``/``iv``/``base_stats`` dict contents
        in place (attribute reassignment is caught automatically by
        ``__setattr__``).
        """
        object.__setattr__(self, "_cached_cp", None)

    def __setattr__(self, name, value):
        super().__setattr__(name, value)
        if name in ("level", "ev", "iv", "base_stats"):
            object.__setattr__(self, "_cached_cp", None)

    @classmethod
    def get_nature_stat_mult(cls, stat_name: str, nature: str) -> float:
        if stat_name == "atk":
            if nature.lower() in ("lonely", "brave", "adamant", "naughty"):
                return 1.1
            if nature.lower() in ("bold", "timid", "modest", "calm"):
                return 0.9
        elif stat_name == "def":
            if nature.lower() in ("bold", "relaxed", "impish", "lax"):
                return 1.1
            if nature.lower() in ("lonely", "hasty", "mild", "gentle"):
                return 0.9
        elif stat_name == "spa":
            if nature.lower() in ("modest", "mild", "quiet", "rash"):
                return 1.1
            if nature.lower() in ("adamant", "impish", "jolly", "careful"):
                return 0.9
        elif stat_name == "spd":
            if nature.lower() in ("calm", "gentle", "sassy", "careful"):
                return 1.1
            if nature.lower() in ("naughty", "lax", "naive", "rash"):
                return 0.9
        elif stat_name == "spe":
            if nature.lower() in ("timid", "hasty", "jolly", "naive"):
                return 1.1
            if nature.lower() in ("brave", "relaxed", "quiet", "sassy"):
                return 0.9
        return 1.0

    def to_dict(self):
        data = {
            "name": self.name,
            "nickname": self.nickname,
            "level": self.level,
            "id": self.id,
            # ``tier`` sits right after ``id``: it is derived from the species
            # id, and can hold several memberships ("Paradox, Legendary").
            "tier": self.tier,
            "gender": self.gender,
            "ability": self.ability,
            "type": self.type,
            "base_stats": self.base_stats,
            "stats": self.stats,  # Calculated stats
            "cp": self.cp,
            "nature": self.nature,
            "ev": self.ev,
            "iv": self.iv,
            "attacks": self.attacks,
            "base_experience": self.base_experience,
            "growth_rate": self.growth_rate,
            "everstone": self.everstone,
            "evolution_rejected": self.evolution_rejected,
            "shiny": self.shiny,
            "captured_date": getattr(self, "captured_date", None),
            "individual_id": self.individual_id,
            "mega": getattr(self, "mega", False),
            "special_form": getattr(self, "special_form", None),
            "xp": self.xp,
            "friendship": self.friendship,
            "pokemon_defeated": self.pokemon_defeated,
            "is_favorite": getattr(self, "is_favorite", False),  # Added with default
            # Additional fields from your example
            "current_hp": getattr(self, "current_hp", self.hp),
            "held_item": self.held_item,
        }
        # Only Pokémon working toward a move-use evolution carry a count.
        if getattr(self, "evo_condition", None) is not None:
            data["evo_condition"] = self.evo_condition
        captured_by = normalize_trainer_name(getattr(self, "captured_by", None))
        if captured_by:
            data["captured_by"] = captured_by
        return data

    @classmethod
    def from_dict(cls, data):
        return cls(**data)

    def get_stats(self):
        """Return the stats of the Pokémon."""
        return vars(self)

    # Allowlist of legitimate writable data attributes for update_stats.
    # Only these fields can be set via setattr to prevent accidentally
    # shadowing methods or properties with plain values.
    _WRITABLE_ATTRS = frozenset(
        {
            "individual_id",
            "name",
            "nickname",
            "shiny",
            "id",
            "level",
            "ability",
            "type",
            "gender",
            "tier",
            "everstone",
            "evolution_rejected",
            "pokemon_defeated",
            "base_stats",
            "ev",
            "iv",
            "ev_yield",
            "attacks",
            "moves",
            "base_experience",
            "growth_rate",
            "xp",
            "friendship",
            "battle_status",
            "position",
            "stat_stages",
            "volatile_status",
            "nature",
            "held_item",
            "hp",
            "current_hp",
            "is_favorite",
            "captured_date",
            "mega",
            "special_form",
            "battle_rounds",
            "already_caught",
            "ball_thrown",
        }
    )

    @staticmethod
    def _normalize_evo_condition(value):
        if value is None:
            return None
        try:
            return max(0, int(value))
        except (TypeError, ValueError, OverflowError):
            return 0

    @staticmethod
    def _normalize_battle_status(value):
        """Return a lowercase status string; None/blank means healthy.

        Every comparison in the codebase is against lowercase literals
        ("fighting", "fainted", ...), and update_stats() writes whatever the
        database row holds — including None for older records — straight onto
        the attribute. Normalising here keeps validate_pokemon_status() and
        to_engine_format() from seeing a None or a capitalised "Fighting".
        """
        if value is None:
            return "fighting"

        return str(value).strip().lower() or "fighting"

    @staticmethod
    def _normalize_hp(value, fallback, max_hp):
        """Return an integer HP value constrained to the Pokemon's valid range."""
        try:
            maximum = max(0, int(max_hp))
        except (TypeError, ValueError, OverflowError):
            maximum = 1

        try:
            fallback_value = int(fallback)
        except (TypeError, ValueError, OverflowError):
            fallback_value = maximum

        try:
            hp_value = fallback_value if value is None else int(value)
        except (TypeError, ValueError, OverflowError):
            hp_value = fallback_value

        return max(0, min(hp_value, maximum))

    def update_stats(self, *, bench=True, **kwargs):
        """Update the attributes of the Pokémon object with keyword arguments.

        Loading another individual sends this one's lasting status to the
        bench. Pass ``bench=False`` for a preview or for a copy that may never
        be committed: the caller then calls bench_outgoing() once it commits.
        """
        # Switching a copied or shared live object loads a complete individual.
        # A legacy row with no move-use counter must clear the outgoing value.
        if "individual_id" in kwargs or "evo_condition" in kwargs:
            self.evo_condition = self._normalize_evo_condition(
                kwargs.get("evo_condition")
            )
        # Loading another individual is a switch. A team row stores no status
        # condition or stat stages, so without this the incoming Pokémon would
        # take over the outgoing one's poison, confusion or boosts.
        outgoing_id = getattr(self, "individual_id", None)
        # to_dict() has neither. For the same Pokémon, that takes nothing away.
        if "gift_id" in kwargs or kwargs.get("individual_id", outgoing_id) != outgoing_id:
            self.gift_id = kwargs.get("gift_id")
            self.gift_from = kwargs.get("gift_from")
        if "captured_by" in kwargs or kwargs.get("individual_id", outgoing_id) != outgoing_id:
            self.captured_by = normalize_trainer_name(kwargs.get("captured_by"))
        if "individual_id" in kwargs and kwargs["individual_id"] != outgoing_id:
            if bench:
                bench_outgoing(self)
            if "battle_status" not in kwargs:
                # Read, not taken: the auto-switch loads candidates it may not
                # switch to. An entry is rewritten whenever its Pokémon leaves.
                self.battle_status = benched_status(kwargs["individual_id"])
            if "volatile_status" not in kwargs:
                self.volatile_status = set()
            if "stat_stages" not in kwargs:
                self.reset_bonuses()
        has_hp_kwarg = "hp" in kwargs
        has_current_hp_kwarg = "current_hp" in kwargs
        if has_hp_kwarg or has_current_hp_kwarg:
            hp_source: dict = {}
            if has_current_hp_kwarg:
                hp_source["current_hp"] = kwargs["current_hp"]
            if has_hp_kwarg:
                hp_source["hp"] = kwargs["hp"]
            resolved = canonicalize_pokemon_record(hp_source, allow_legacy_hp=True).get(
                "current_hp"
            )
            kwargs = dict(kwargs)
            kwargs.pop("hp", None)
            kwargs["current_hp"] = resolved
        for key, value in kwargs.items():
            if key not in self._WRITABLE_ATTRS:
                continue
            if key == "base_stats":
                sanitized = self.sanitize_base_stats(value)
                if sanitized is None:
                    continue
                value = sanitized
            setattr(self, key, value)
        # Derived caches — recompute from the (possibly updated)
        # base_stats/level/iv/ev so they don't go stale.
        self.max_hp = self.calculate_max_hp()
        raw_current_hp = getattr(self, "current_hp", None)
        if "current_hp" in kwargs:
            current_hp = kwargs["current_hp"]
        else:
            current_hp = raw_current_hp
        self.hp = self._normalize_hp(current_hp, self.max_hp, self.max_hp)
        self.current_hp = self.hp
        self.battle_status = self._normalize_battle_status(
            getattr(self, "battle_status", None)
        )
        self._update_battle_stats()  # Update battle stats

    def reset_stats(self):
        """Reset temporary battle state without restoring lost HP."""
        self.battle_status = "fighting"
        self._update_battle_stats()

    def _update_battle_stats(self):
        """Update battle stats with current stats, EVs, and IVs."""
        self._battle_stats = {}
        # Only update battle stats with valid keys
        for d in [self.stats, self.iv, self.ev]:
            for key, value in d.items():
                self._battle_stats[key] = value

    def calculate_max_hp(self):
        if is_shedinja(getattr(self, "id", None), getattr(self, "name", None)):
            return 1
        ev, iv = self.ev.get("hp", 0), self.iv.get("hp", 15)
        hp = (
            10
            + self.level
            + int(
                (2 * self.base_stats.get("hp", 1) + iv + int(ev / 4)) * self.level / 100
            )
        )
        hp = int(hp)
        return hp

    def get_sprite_path(self, side, sprite_type):
        return get_sprite_path(
            side,
            sprite_type,
            self.id,
            self.shiny,
            self.gender,
            pokemon_name=self.name,
            individual=self,
        )

    def to_engine_format(self):
        from ..poke_engine.helpers import normalize_name

        return {
            "identifier": normalize_name(self.name),
            "level": self.level,
            "nature": getattr(self, "nature", "serious"),
            "evs": (
                self.ev.get("hp", 0),
                self.ev.get("atk", 0),
                self.ev.get("def", 0),
                self.ev.get("spa", 0),
                self.ev.get("spd", 0),
                self.ev.get("spe", 0),
            ),
            "types": [normalize_name(t) for t in self.type],
            "hp": self.current_hp,
            "maxhp": self.max_hp,
            "ability": normalize_name(self.ability) if self.ability else "none",
            "item": normalize_name(self.held_item) if self.held_item else None,
            "attack": self.stats.get("atk", 0),
            "defense": self.stats.get("def", 0),
            "special_attack": self.stats.get("spa", 0),
            "special_defense": self.stats.get("spd", 0),
            "speed": self.stats.get("spe", 0),
            "ivs": (
                self.iv.get("hp", 0),
                self.iv.get("atk", 0),
                self.iv.get("def", 0),
                self.iv.get("spa", 0),
                self.iv.get("spd", 0),
                self.iv.get("spe", 0),
            ),
            "attack_boost": self.stat_stages.get("atk", 0),
            "defense_boost": self.stat_stages.get("def", 0),
            "special_attack_boost": self.stat_stages.get("spa", 0),
            "special_defense_boost": self.stat_stages.get("spd", 0),
            "speed_boost": self.stat_stages.get("spe", 0),
            "accuracy_boost": self.stat_stages.get("accuracy", 0),
            "evasion_boost": self.stat_stages.get("evasion", 0),
            "status": self.battle_status if self.battle_status != "fighting" else None,
            "volatile_status": set(normalize_name(vs) for vs in self.volatile_status),
            "moves": [{"id": normalize_name(move)} for move in self.attacks],
        }

    @classmethod
    def from_engine_format(cls, engine_data):
        """Create PokemonObject from poke-engine data"""
        return cls(
            name=engine_data["identifier"].capitalize(),
            level=engine_data["level"],
            hp=engine_data["hp"],
            base_stats={
                "hp": engine_data.get("maxhp", 0),
                "atk": engine_data["attack"],
                "def": engine_data["defense"],
                "spa": engine_data["special_attack"],
                "spd": engine_data["special_defense"],
                "spe": engine_data["speed"],
            },
            ev={
                k: v
                for k, v in zip(
                    ["hp", "atk", "def", "spa", "spd", "spe"], engine_data["evs"]
                )
            },
            iv={
                k: v
                for k, v in zip(
                    ["hp", "atk", "def", "spa", "spd", "spe"], engine_data["ivs"]
                )
            },
            battle_status=engine_data.get("status", "fighting"),
            moves=engine_data["moves"],
            stat_stages={
                "atk": engine_data["stat_stages"]["attack"],
                "def": engine_data["stat_stages"]["defense"],
                "spa": engine_data["stat_stages"]["special_attack"],
                "spd": engine_data["stat_stages"]["special_defense"],
                "spe": engine_data["stat_stages"]["speed"],
                "accuracy": engine_data["stat_stages"]["accuracy"],
                "evasion": engine_data["stat_stages"]["evasion"],
            },
            volatile_status=set(engine_data.get("volatile_status", [])),
            nature=engine_data.get("nature", "serious"),
            held_item=engine_data.get("item", ""),
        )

    def to_poke_engine_Pokemon(self) -> Pokemon:
        _dict = self.to_engine_format()
        pokemon = Pokemon(
            identifier=_dict["identifier"],
            level=_dict["level"],
            types=_dict["types"],
            hp=_dict["hp"],
            maxhp=_dict["maxhp"],
            ability=_dict["ability"],
            item=_dict["item"],
            attack=_dict["attack"],
            defense=_dict["defense"],
            special_attack=_dict["special_attack"],
            special_defense=_dict["special_defense"],
            speed=_dict["speed"],
            nature=_dict.get("nature", "serious"),
            evs=_dict.get("evs", (85,) * 6),
            attack_boost=_dict.get("attack_boost", 0),
            defense_boost=_dict.get("defense_boost", 0),
            special_attack_boost=_dict.get("special_attack_boost", 0),
            special_defense_boost=_dict.get("special_defense_boost", 0),
            speed_boost=_dict.get("speed_boost", 0),
            accuracy_boost=_dict.get("accuracy_boost", 0),
            evasion_boost=_dict.get("evasion_boost", 0),
            status=_dict.get("status", None),
            terastallized=_dict.get("terastallized", False),
            volatile_status=_dict.get("volatile_status", set()),
            moves=_dict.get("moves", []),
        )
        return pokemon

    def reset_bonuses(self):
        """
        This method resets the stat boosts currently applied to the pokemon.
        Its status condition stays: it lasts from one battle to the next.

        This method is typically used to reset the stat boosts of the main
        Pokemon when the opponent gets KOed, preventing the user from
        steamrolling every wild pokemon once the main pokemon is setup with
        stat boosts.

        Args:
            None

        Returns:
            None
        """
        self.stat_stages = {
            "atk": 0,
            "def": 0,
            "spa": 0,
            "spd": 0,
            "spe": 0,
            "accuracy": 0,
            "evasion": 0,
        }

    def give_held_item(self, held_item: str) -> None:
        """
        Assigns a held item to the Pokémon and updates the database.

        If the Pokémon is already holding an item, it is removed first.
        """
        identifier = held_item.lower()
        if is_non_holdable(identifier):
            return

        db = services.db

        # If the pokemon already holds an object, we remove it to make room for the new one.
        if self.held_item:
            self.remove_held_item()

        db.update_item_quantity(held_item, -1)
        self.held_item = held_item

        self.everstone = identifier == "everstone"

        # Save to captured_pokemon in database
        pokemon_data = db.get_pokemon(self.individual_id)
        if pokemon_data:
            pokemon_data["held_item"] = held_item
            pokemon_data["everstone"] = self.everstone
            db.save_pokemon(pokemon_data)

        # Also update main_pokemon if this is the main pokemon
        main_pokemon = db.get_main_pokemon()
        if main_pokemon and main_pokemon.get("individual_id") == self.individual_id:
            main_pokemon["held_item"] = held_item
            main_pokemon["everstone"] = self.everstone
            db.save_main_pokemon(main_pokemon)

        # Sync the in-memory main_pokemon singleton if it is the target.
        main_pkmn = services.main_pokemon
        if (
            main_pkmn is not None
            and getattr(main_pkmn, "individual_id", None) == self.individual_id
        ):
            main_pkmn.held_item = held_item
            main_pkmn.everstone = self.everstone

    def remove_held_item(self) -> None:
        """
        Removes the held item from the Pokémon and updates the database.
        """
        if self.held_item is None:
            return

        db = services.db

        self.everstone = False

        from ..utils import (
            give_item,
        )  # lazy: avoids the utils<->pokedex<->pokemon_obj cycle

        give_item(self.held_item)  # We put the item back in the item bag
        self.held_item = None

        # Save to captured_pokemon in database
        pokemon_data = db.get_pokemon(self.individual_id)
        if pokemon_data:
            pokemon_data["held_item"] = None
            if pokemon_data.get("everstone", False):
                pokemon_data["everstone"] = False
            db.save_pokemon(pokemon_data)

        # Also update main_pokemon if this is the main pokemon
        main_pokemon = db.get_main_pokemon()
        if main_pokemon and main_pokemon.get("individual_id") == self.individual_id:
            main_pokemon["held_item"] = None
            if main_pokemon.get("everstone", False):
                main_pokemon["everstone"] = False
            db.save_main_pokemon(main_pokemon)

        # Sync the in-memory main_pokemon singleton if it is the target.
        main_pkmn = services.main_pokemon
        if (
            main_pkmn is not None
            and getattr(main_pkmn, "individual_id", None) == self.individual_id
        ):
            main_pkmn.held_item = None
            main_pkmn.everstone = False


class PokemonEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, PokemonObject):
            data = obj.__dict__.copy()
            # Convert complex types to serializable formats
            data["volatile_status"] = list(data["volatile_status"])
            data["stat_stages"] = data.get("stat_stages", {})
            data["moves"] = data.get("attacks", [])
            return data
        return super().default(obj)
