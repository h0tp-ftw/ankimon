"""The trade's mechanism: codes, passwords, checks and the save.

Moved out of ``pyobj/pokemon_trade.py`` without changing what a trade does.
The old window's widgets became the web page (``trading_bridge.py``), so the
code that only showed things — sprites, popups, the QMessageBox — lives there
now. What is left here decides what a trade does, and nothing imports Qt or
``aqt`` at module scope: it runs headless, under the harness and the tests.
"""

import hashlib
import json
from datetime import datetime
from html import escape
import uuid

from ...services import services
from ...resources import pokeapi_db_path, moves_file_path, pokedex_path
from ...functions.collection_repair import add_missing_fields
from ...functions.gift_codes import why_not_traded
from ...functions.gift_lock import (
    UNLOCK_LEVEL,
    is_unlock_level,
    saved_trainer_level,
    unlock_level,
)
from ...functions.mobile_sync import MobileSyncBusy, mobile_sync_guard
from ...functions.pokedex_functions import get_base_experience, get_growth_rate
from ...pyobj.error_handler import show_warning_with_traceback
from ...utils import get_tier_by_id


def split_lock(code):
    """The normal code in that of a locked gift, and the trainer level it needs, or 0.

    A locked one has "-201,<level>," in place of "-200,". Older versions of Ankimon can't
    read that. They would not notice another number at the end, and lose the lock.
    """
    start, _, rest = str(code).strip().partition(",")
    level, _, rest = rest.partition(",")
    if start.strip() == "-201" and level.strip().isdecimal():
        if is_unlock_level(int(level)):
            return f"-200,{rest}", int(level)
    return code, 0


def _with_lock(name, level):
    """A name, and the lock of a gift in words that are true for both players."""
    if not level:
        return name
    return f"{name}\nIts owner needs trainer\nlevel {level} to use it."


def _local_species_name(internal_name, pokedex_id):
    """Localized species name for the current language, English fallback."""
    from ...functions.pokedex_functions import get_pretty_name_for_name

    fallback = get_pretty_name_for_name(internal_name or "?")
    try:
        from ...services import services
        from ...functions.pokedex_functions import get_pokemon_diff_lang_name

        lang = int(services.settings.get("misc.language", 9))
        if lang != 9 and pokedex_id:
            loc = get_pokemon_diff_lang_name(int(pokedex_id), lang)
            if loc and loc != "No Translation in this language":
                return loc
    except Exception:
        pass
    return fallback


def parse_to_canonical(code_str):
    """The numbers of a code in one order, or None. The last one of a locked gift is its
    trainer level, so that the passwords only fit if both players see the same lock."""
    if not code_str:
        return None
    code_str, lock = split_lock(code_str)
    parts = [p.strip() for p in code_str.strip().split(",") if p.strip()]
    if not parts:
        return None
    try:
        if parts[0] == "-201":  # With a level that can't be
            return None
        if parts[0] == "-200":
            if len(parts) < 18:
                return None
            species_id = int(parts[1])
            level = int(parts[2])
            gender = int(parts[3])
            shiny = int(parts[4])
            evs = [int(x) for x in parts[5:11]]
            ivs = [int(x) for x in parts[11:17]]
            nature = int(parts[17])
            attacks = [int(x) for x in parts[18:]]
        else:
            if len(parts) < 16:
                return None
            species_id = int(parts[0])
            level = int(parts[1])
            gender = int(parts[2])
            shiny = int(parts[3])
            evs = [int(x) for x in parts[4:10]]
            ivs = [int(x) for x in parts[10:16]]
            nature = 12  # Default to Serious
            attacks = [int(x) for x in parts[16:]]

        while len(attacks) < 4:
            attacks.append(33)
        attacks = attacks[:4]

        canonical = [species_id, level, gender, shiny] + evs + ivs + [nature] + attacks
        if lock:
            canonical.append(lock)
        return ",".join(map(str, canonical))
    except Exception:
        return None


class PokemonTrade:
    """Everything the trade window needs to offer, check and perform a trade.

    The window itself is the web page (``trading_bridge.TradeWindow``); the
    page calls back through these methods. An answer dict — ``{"ok": True, ...}``
    or ``{"ok": False, "message": ...}`` — is what the page shows.
    """

    TRADE_VERSION = "02"
    # With a locked gift. Older versions refuse it and ask for an update.
    LOCKED_TRADE_VERSION = "03"

    def __init__(
        self,
        name,
        id,
        level,
        ability,
        iv,
        ev,
        gender,
        attacks,
        individual_id,
        shiny,
        logger,
        refresh_callback,
        parent_window=None,
        nature="serious",
    ):
        self.name = name
        self.display_name = _local_species_name(name, id)
        self.id = id
        self.level = level
        self.ability = ability
        self.iv = iv
        self.ev = ev
        self.gender = gender
        self.attacks = attacks
        self.individual_id = individual_id
        self.shiny = shiny
        self.nature = nature
        self.refresh_callback = refresh_callback
        self.logger = logger
        self.parent_window = parent_window
        self.pokeapi_db_path = pokeapi_db_path
        self.moves_file_path = moves_file_path
        self.pokedex_path = pokedex_path
        # The trainer level that this Pokémon needs. Also for who gets it.
        self.unlock_level = unlock_level(services.db.get_pokemon(individual_id) or {})
        self.trade_version = self.TRADE_VERSION
        self.check_and_trade()

    def load_pokemon_data(self):
        """Load main pokemon data from database."""
        try:
            db = services.db
            main_pokemon = db.get_main_pokemon()
            return [main_pokemon] if main_pokemon else []
        except Exception as e:
            show_warning_with_traceback(
                parent=self.parent_window,
                exception=e,
                message="Error loading main Pokémon!",
            )
            return []

    def check_and_trade(self):
        if not self._refuse_main_or_gift():
            self.open_trade_window()

    def _refuse_main_or_gift(self):
        if any(map(self._match_main_pokemon, self.load_pokemon_data())):
            reason = (
                "You can't trade your Main Pokémon!\n"
                "Please pick a different Main Pokémon."
            )
        else:
            reason = why_not_traded(services.db.get_pokemon(self.individual_id) or {})
            if "<" in reason or "&" in reason:  # The message box could show it as HTML.
                reason = f"<p>{escape(reason, quote=False)}</p>"
        if reason:
            self.logger.log_and_showinfo("warning", reason)
        return bool(reason)

    def _match_main_pokemon(self, pokemon):
        # Not by level, EVs or moves: a battle changes them while the PC is open.
        return str(pokemon.get("individual_id")) == str(self.individual_id)

    def open_trade_window(self):
        """Open the trade window; its exec returns when the player closes it."""
        from .trading_bridge import TradeWindow

        self.trade_window = TradeWindow(self, parent_window=self.parent_window)
        self.trade_window.exec()
        # The dialog is done: free its web view and profile once the event
        # loop spins again, so repeated trades don't pile up hidden windows
        # inside the parent.
        self.trade_window.deleteLater()

    # --- the code this window offers --------------------------------------

    def trade_code(self, legacy=False):
        """The trade code of the Pokémon being traded away."""
        if legacy:
            code = f"{self.id},{self.level},{self.format_gender()},{self.format_shiny()},{self.ev_string()},{self.iv_string()},{self.attack_ids()}"
        else:
            code = f"-200,{self.id},{self.level},{self.format_gender()},{self.format_shiny()},{self.ev_string()},{self.iv_string()},{self.format_nature()},{self.attack_ids()}"
        if self.unlock_level:
            code = code.replace("-200,", f"-201,{self.unlock_level},", 1)
        return code

    def own_name(self):
        """The name with its lock, in words that are true for both players."""
        return _with_lock(self.display_name, self.unlock_level)

    def _name_with_lock(self, name, pokemon_id, code):
        return _with_lock(_local_species_name(name, pokemon_id), split_lock(code)[1])

    def preview_other(self, code):
        """Describe the Pokémon in a trade code, for the page's preview.

        The name and the sprite facts come back either way — the page shows
        the name even when sprites are hidden. An empty or invalid code is
        not an error: it simply leaves the preview empty.
        """
        canonical = parse_to_canonical(code)
        if not canonical:
            return {"ok": False}
        parts = canonical.split(",")
        pokemon_id = int(parts[0])
        gender_map = {"0": "M", "1": "F", "2": "N"}
        other_gender = gender_map.get(parts[2], "M")
        other_name = self.get_pokemon_name_by_id(pokemon_id)
        return {
            "ok": True,
            "id": pokemon_id,
            "gender": other_gender,
            "shiny": int(parts[3]) == 1,
            "name": other_name,
            "display_name": self._name_with_lock(other_name, pokemon_id, code),
            "iv": dict(zip(("hp", "atk", "def", "spa", "spd", "spe"), parts[10:16])),
            "nature": self.nature_from_id(int(parts[16])),
        }

    # --- the password step -------------------------------------------------

    def generate_passwords(self, their_code, legacy=False):
        """Validate both codes and build the two password halves.

        Returns ``{"ok": True, "my_part": ...}`` — with the partner's half
        kept on ``self._their_password_part`` — or ``{"ok": False, "message": ...}``
        for the page to show.
        """
        code1 = self.trade_code(legacy).strip()
        code2 = (their_code or "").strip()
        if not code1 or not code2:
            return {
                "ok": False,
                "message": "Please enter a valid trade code from the other user.",
            }

        canonical1 = parse_to_canonical(code1)
        canonical2 = parse_to_canonical(code2)

        if not canonical1 or not canonical2:
            return {
                "ok": False,
                "message": "Invalid trade code format. Please check the code.",
            }

        # Same species check using canonical species IDs
        id1 = int(canonical1.split(",")[0])
        id2 = int(canonical2.split(",")[0])
        if id1 == id2:
            return {
                "ok": False,
                "message": "You cannot trade with a Pokémon of the same species (ID) as the one you're trading away!",
            }

        self.their_code = code2
        self.legacy = legacy

        has_lock = bool(split_lock(code1)[1] or split_lock(code2)[1])
        self.trade_version = (
            self.LOCKED_TRADE_VERSION if has_lock else self.TRADE_VERSION
        )
        # Check if we should use legacy hashing (checkbox checked OR either code is unversioned)
        is_legacy = not has_lock and (
            legacy
            or (not code1.startswith("-200"))
            or (not code2.startswith("-200"))
        )

        if is_legacy:
            codes = sorted([code1, code2])
            combo = codes[0] + "|" + codes[1]
            hash_digest = hashlib.sha256(combo.encode()).hexdigest()
            part1 = hash_digest[: len(hash_digest) // 2]
            part2 = hash_digest[len(hash_digest) // 2 :]

            if code1 < code2:
                my_part = part1
                self._their_password_part = part2
            else:
                my_part = part2
                self._their_password_part = part1
        else:
            codes = sorted([canonical1, canonical2])
            combo = codes[0] + "|" + codes[1]
            hash_digest = hashlib.sha256(combo.encode()).hexdigest()
            part1 = hash_digest[: len(hash_digest) // 2]
            part2 = hash_digest[len(hash_digest) // 2 :]

            if canonical1 < canonical2:
                my_part = part1
                self._their_password_part = part2
            else:
                my_part = part2
                self._their_password_part = part1

        my_part += self.trade_version
        self._their_password_part += self.trade_version
        # The exchange is under way: remember it, so it survives a restart.
        try:
            services.db.save_pending_trade(self.individual_id, code2)
        except Exception:
            pass
        return {"ok": True, "my_part": my_part}

    def perform_trade(self, their_password_part):
        """Check the partner's password half and ask the player to confirm.

        Returns ``{"ok": True, "confirm": <question>}`` when the passwords
        match; the page asks the question and then calls :meth:`do_trade`.
        """
        their_part_entered = (their_password_part or "").strip()
        if not their_part_entered:
            return {
                "ok": False,
                "message": "Please enter the password part from the other user.",
            }

        if len(their_part_entered) < 34:
            return {"ok": False, "message": "Incorrect password format."}

        their_version = their_part_entered[-2:]
        if their_version != self.trade_version:
            return {
                "ok": False,
                "message": (
                    "Trade incompatible due to Ankimon trade versions. "
                    f"Your version: {self.trade_version}, partner's version: "
                    f"{their_version}. Please get the latest version of "
                    "Ankimon for both users!"
                ),
            }

        if their_part_entered != self._their_password_part:
            return {
                "ok": False,
                "message": "Incorrect password part. Please check with the other user.",
            }

        code = self.their_code
        canonical = parse_to_canonical(code)
        if canonical:
            incoming_id = int(canonical.split(",")[0])
            if incoming_id == self.id:
                return {
                    "ok": False,
                    "message": "You cannot trade with a Pokémon of the same species (ID) as the one you're trading away!",
                }

        # The question the page is about to ask names this exact offer, and
        # only this offer may be committed: do_trade trades this string, not
        # whatever the page shows or sends later.
        self._approved_offer = code
        return {"ok": True, "confirm": self._confirm_message()}

    def _confirm_message(self):
        """The question the player answers before the trade is performed."""
        code, lock = split_lock(self.their_code)
        name = "the other Pokémon"
        parts = [p.strip() for p in code.split(",")]
        if len(parts) > 0:
            if parts[0] == "-200":
                if len(parts) > 1 and parts[1].isdigit():
                    pokemon_id = int(parts[1])
                    name = _local_species_name(
                        self.get_pokemon_name_by_id(pokemon_id), pokemon_id
                    )
            elif parts[0].isdigit():
                pokemon_id = int(parts[0])
                name = _local_species_name(
                    self.get_pokemon_name_by_id(pokemon_id), pokemon_id
                )
        question = (
            f"Are you sure you want to trade your {self.display_name} for {name}?"
        )
        if lock:
            level = saved_trainer_level(services.db)
            question += (
                f"\n\nTo use {name}, you need trainer level {lock}. You are at {level}."
            )
        return question

    def do_trade(self):
        """Perform the trade the player confirmed, and only that trade.

        The approval is the exact offer the confirm question showed: a call
        without one, or after the offer changed, commits nothing. The
        approval is spent by the attempt, so every commit needs its own
        confirmation.
        """
        code = getattr(self, "_approved_offer", None)
        if not code:
            return {"ok": False, "message": "The trade has not been confirmed."}
        self._approved_offer = None
        return {"ok": bool(self.trade_pokemon_in(code))}

    # --- the exchange the save remembers ------------------------------------

    def pending_trade(self):
        """The exchange this Pokémon has waiting, or None. Never raises."""
        try:
            pending = services.db.get_pending_trade(self.individual_id)
        except Exception:
            return None
        if not pending:
            return None
        code, _lock = split_lock(pending.get("to_receive", ""))
        parts = [p.strip() for p in code.split(",")]
        name = None
        if parts and parts[0] == "-200" and len(parts) > 1 and parts[1].isdigit():
            pokemon_id = int(parts[1])
            name = _local_species_name(
                self.get_pokemon_name_by_id(pokemon_id), pokemon_id
            )
        return {**pending, "partner_name": name or "a Pokémon"}

    def save_trade(self, partner_password=""):
        """Remember this exchange for later, with a half-typed password if one is there.

        Without a password, what the save holds stays as it is.
        """
        db = services.db
        try:
            if partner_password:
                db.save_pending_trade(
                    self.individual_id, self.their_code, partner_password
                )
            elif db.get_pending_trade(self.individual_id) is None:
                db.save_pending_trade(self.individual_id, self.their_code)
        except Exception as e:
            show_warning_with_traceback(
                parent=self.parent_window,
                exception=e,
                message="The trade could not be saved for later.",
            )
            return {"ok": False}
        return {"ok": True}

    def resume_trade(self):
        """Pick the saved exchange back up, with fresh passwords for both sides.

        The partner's saved half comes back in the answer, for the page to put
        in its field without performing anything.
        """
        pending = self.pending_trade()
        if not pending:
            return {"ok": False, "message": "The saved trade is gone."}
        answer = self.generate_passwords(pending["to_receive"], legacy=False)
        if not answer.get("ok"):
            return answer
        password = pending.get("partner_password") or ""
        if password:
            try:
                services.db.set_pending_trade_password(self.individual_id, password)
            except Exception:
                pass
        return {**answer, "their_code": self.their_code, "partner_password": password}

    # --- performing the trade ----------------------------------------------

    def trade_pokemon_in(self, number_code):
        """Trade in a code. Returns whether the replacement was saved."""
        code, lock = split_lock(number_code.strip())
        try:
            numbers = [int(num) for num in code.split(",")]
            if len(numbers) < 16:
                services.ui.warn("Code is incomplete.")
                return False
            incoming_id = numbers[0]
            if incoming_id == -200:
                if len(numbers) < 18:
                    services.ui.warn("Code is incomplete.")
                    return False
                incoming_id = numbers[1]
            if incoming_id == self.id:
                services.ui.warn(
                    "You cannot trade with a Pokémon of the same species (ID) as the one you're trading away!"
                )
                return False
            return bool(self.process_trade(numbers, lock))
        except ValueError:
            services.ui.warn("Please enter a valid Pokémon Code!")
            return False

    def process_trade(self, numbers, lock=0):
        """Build the incoming Pokémon and save the swap. Returns the outcome."""
        from ...functions.pokedex_functions import search_pokedex, get_all_pokemon_moves
        import random

        try:
            if len(numbers) > 0 and numbers[0] == -200:
                pokemon_id, level, gender_id, shiny = (
                    numbers[1],
                    numbers[2],
                    numbers[3],
                    numbers[4],
                )
                ev_stats = dict(
                    zip(["hp", "atk", "def", "spa", "spd", "spe"], numbers[5:11])
                )
                iv_stats = dict(
                    zip(["hp", "atk", "def", "spa", "spd", "spe"], numbers[11:17])
                )
                nature_id = numbers[17]
                nature = self.nature_from_id(nature_id)
                attacks = [
                    self.find_move_by_num(attack_id)["name"]
                    for attack_id in numbers[18:]
                ]
            else:
                pokemon_id, level, gender_id, shiny = (
                    numbers[0],
                    numbers[1],
                    numbers[2],
                    numbers[3],
                )
                ev_stats = dict(
                    zip(["hp", "atk", "def", "spa", "spd", "spe"], numbers[4:10])
                )
                iv_stats = dict(
                    zip(["hp", "atk", "def", "spa", "spd", "spe"], numbers[10:16])
                )
                nature = "serious"
                attacks = [
                    self.find_move_by_num(attack_id)["name"]
                    for attack_id in numbers[16:]
                ]

            details = self.find_pokemon_by_id(pokemon_id)
            if not details:
                raise ValueError(f"Could not find Pokémon details for ID {pokemon_id}")

            base_experience = get_base_experience(details["actual_id"])

            ability = "No Ability"
            possible_abilities = search_pokedex(details["name"], "abilities")
            if possible_abilities:
                numeric_abilities = {
                    k: v for k, v in possible_abilities.items() if k.isdigit()
                }
                if numeric_abilities:
                    ability = random.choice(list(numeric_abilities.values()))

            if not attacks or any(a == "Unknown Move" for a in attacks):
                all_possible_moves = get_all_pokemon_moves(details["name"], level)
                if len(all_possible_moves) <= 4:
                    attacks = all_possible_moves
                else:
                    attacks = random.sample(all_possible_moves, 4)

            new_pokemon = {
                "name": details["name"],
                "nickname": "",
                "ability": ability,
                "id": pokemon_id,
                "tier": get_tier_by_id(pokemon_id) or "Normal",
                "gender": self.gender_from_id(gender_id),
                "level": level,
                "type": details["types"],
                "stats": details["baseStats"],
                "ev": ev_stats,
                "iv": iv_stats,
                "attacks": attacks,
                "growth_rate": get_growth_rate(details["species_id"]),
                "current_hp": self.calculate_max_hp(
                    details["baseStats"]["hp"],
                    level,
                    ev_stats,
                    iv_stats,
                    pokemon_id=pokemon_id,
                    pokemon_name=details["name"],
                ),
                "base_experience": base_experience,
                "friendship": 0,
                "pokemon_defeated": 0,
                "everstone": False,
                "shiny": bool(shiny),
                "nature": nature,
                "mega": False,
                "special_form": None,
                "captured_date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "individual_id": str(uuid.uuid4()),
            }
            if lock:
                new_pokemon[UNLOCK_LEVEL] = lock
            new_pokemon["xp"] = 0
            # Without a held item of its own, it could get a copy of another one's.
            add_missing_fields(new_pokemon)
            return self.replace_pokemon(new_pokemon)
        except Exception as e:
            show_warning_with_traceback(
                parent=self.parent_window,
                exception=e,
                message="An error occurred while processing the trade.",
            )
            return False

    def calculate_max_hp(
        self, base_hp, level, ev, iv, pokemon_id=None, pokemon_name=None
    ):
        from ...pyobj.database_manager import is_shedinja

        if is_shedinja(pokemon_id, pokemon_name):
            return 1
        ev_value = ev["hp"] / 4
        iv_value = iv["hp"]
        return int((((2 * base_hp + iv_value + ev_value) * level) / 100) + level + 10)

    def find_move_by_num(self, move_num):
        with open(self.moves_file_path, "r", encoding="utf-8") as file:
            moves_data = json.load(file)
            return next(
                (move for move in moves_data.values() if move.get("num") == move_num),
                {"name": "Unknown Move"},
            )

    def find_move_by_name(self, move_name):
        with open(self.moves_file_path, "r", encoding="utf-8") as file:
            moves_data = json.load(file)
            name = move_name.lower()
            move = moves_data.get(name)
            if move:
                return move["num"]
            # Older trades may carry punctuated display names such as King's Shield.
            move = next(
                (
                    move
                    for move in moves_data.values()
                    if move.get("name").lower() == name
                ),
                None,
            )
            if move:
                return move["num"]
            else:
                return 33

    def get_pokemon_name_by_id(self, pokemon_id):
        try:
            from ...functions.pokedex_functions import _load_pokedex_cache

            # Use the in-memory pokedex cache: the page asks for the Pokémon in
            # a trade code on every keystroke, so re-reading and re-parsing
            # pokedex.json from disk each time would stall the GUI thread.
            pokedex = _load_pokedex_cache()
            # First pass: check actual_id for precise form match (e.g. Mega Diancie)
            for details in pokedex.values():
                if details.get("actual_id") == pokemon_id:
                    return details.get("name", str(pokemon_id))
            # Second pass fallback: check species_id
            for details in pokedex.values():
                if details.get("species_id") == pokemon_id:
                    return details.get("name", str(pokemon_id))
        except Exception as e:
            show_warning_with_traceback(
                parent=self.parent_window,
                exception=e,
                message=f"An error occurred while getting the Pokémon name for ID {pokemon_id}.",
            )
        return str(pokemon_id)

    def find_pokemon_by_id(self, pokemon_id):
        from ...functions.pokedex_functions import _load_pokedex_cache

        # Use the in-memory pokedex cache instead of re-reading/parsing
        # pokedex.json from disk on the GUI thread for every trade lookup.
        # _load_pokedex_cache() swallows a missing/corrupt pokedex.json and
        # returns {} rather than raising, so surface that specific failure here
        # (a bare `except FileNotFoundError` around this call was unreachable).
        pokedex = _load_pokedex_cache()
        if not pokedex:
            self.logger.log_and_showinfo(
                "warning", "Pokedex file not found or failed to load."
            )
            return None
        # First pass: check actual_id for precise form match (e.g. Mega Diancie)
        for details in pokedex.values():
            if details.get("actual_id") == pokemon_id:
                return details
        # Second pass fallback: check species_id
        for details in pokedex.values():
            if details.get("species_id") == pokemon_id:
                return details
        self.logger.log_and_showinfo(
            "warning", f"No Pokémon found with ID: {pokemon_id}"
        )
        return None

    def gender_from_id(self, gender_id):
        return {0: "M", 1: "F", 2: "N"}.get(gender_id, "N/A")

    def replace_pokemon(self, new_pokemon):
        """Swap the traded Pokémon for the new one, then close the trade window.

        Returns whether the trade was saved. If it was not, say so and leave
        everything as it was, so the player can try again.
        """
        # It can have become the main Pokémon, or an untradable gift, while this window was open.
        if self._refuse_main_or_gift():
            return False
        try:
            with mobile_sync_guard():
                saved = services.db.replace_pokemon(new_pokemon, self.individual_id)
        except MobileSyncBusy as busy:
            self.logger.log_and_showinfo("info", str(busy))
            return False
        except Exception as e:
            show_warning_with_traceback(
                parent=self.parent_window,
                exception=e,
                message="The trade was not saved, so nothing changed.",
            )
            return False
        if not saved:
            self.logger.log_and_showinfo(
                "warning",
                "The trade was not saved, so nothing changed.\n\n"
                f"Check that {self.display_name} is still in your PC.",
            )
            return False

        # The exchange is done: what the save remembered about it can go.
        try:
            services.db.delete_pending_trade(self.individual_id)
        except Exception:
            pass

        try:
            # The traded-away Pokémon's individual_id is now gone from the DB
            # (it was swapped for new_pokemon's fresh id). If it was the
            # XP-Share target, clear the setting so xp_share_gain_exp doesn't
            # later look up a missing Pokémon and crash. str() guards against
            # any id type mismatch in the compare.
            settings_obj = services.settings
            if settings_obj is not None and str(
                settings_obj.get("trainer.xp_share")
            ) == str(self.individual_id):
                settings_obj.set("trainer.xp_share", None)

            self.logger.log_and_showinfo(
                "warning",
                "Successfully traded for "
                f"{_local_species_name(new_pokemon['name'], new_pokemon.get('id'))}!",
            )
            self.refresh_callback()
        except Exception as e:
            show_warning_with_traceback(
                parent=self.parent_window,
                exception=e,
                message="The trade was saved, but an error occurred afterwards.",
            )
        # The Pokémon this window trades away is gone, so it cannot trade again.
        self.trade_window.accept()
        return True

    # --- the code's fields --------------------------------------------------

    def format_gender(self):
        gender_map = {"M": 0, "F": 1, "N": 2}
        return gender_map.get(self.gender, 3)

    def format_shiny(self):
        return 1 if self.shiny else 0

    def format_nature(self):
        nature_name = getattr(self, "nature", "serious").lower()
        natures = [
            "hardy",
            "lonely",
            "brave",
            "adamant",
            "naughty",
            "bold",
            "docile",
            "relaxed",
            "impish",
            "lax",
            "timid",
            "hasty",
            "serious",
            "jolly",
            "naive",
            "modest",
            "mild",
            "quiet",
            "bashful",
            "rash",
            "calm",
            "gentle",
            "sassy",
            "careful",
            "quirky",
        ]
        try:
            return natures.index(nature_name)
        except ValueError:
            return 12  # "serious"

    def nature_from_id(self, nature_id):
        natures = [
            "hardy",
            "lonely",
            "brave",
            "adamant",
            "naughty",
            "bold",
            "docile",
            "relaxed",
            "impish",
            "lax",
            "timid",
            "hasty",
            "serious",
            "jolly",
            "naive",
            "modest",
            "mild",
            "quiet",
            "bashful",
            "rash",
            "calm",
            "gentle",
            "sassy",
            "careful",
            "quirky",
        ]
        if 0 <= nature_id < len(natures):
            return natures[nature_id]
        return "serious"

    def ev_string(self):
        return ",".join(str(value) for value in self.ev.values())

    def iv_string(self):
        return ",".join(str(value) for value in self.iv.values())

    def attack_ids(self):
        return ",".join(
            [str(self.find_move_by_name(attack)) for attack in self.attacks]
        )
