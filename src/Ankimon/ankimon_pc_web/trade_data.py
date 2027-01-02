"""The trade view of the Pokémon PC: one trade at a time, from two codes to the swap.

``functions/trading.py`` has the rules. ``TradeDesk`` remembers which two Pokémon the
player agreed to, so that the passwords, the question and the swap are always about the
same ones. The page only shows it.

The partner can take a day to answer, and the player's Pokémon goes on growing. So a code
that was copied is kept in the save, with what came back for it, until the trade is done.
That stays on this computer: AnkiSync takes only the keys that it knows.
"""

import contextlib
import hashlib
from datetime import datetime
from pathlib import Path

from ..functions.gift_lock import saved_trainer_level, unlock_level
from ..functions.ivs import trained_stats
from ..functions.sprite_functions import get_sprite_path
from ..functions.trading import (
    TRAINED_VERSION,
    TradeProblem,
    find_code,
    find_password,
    old_format,
    passwords,
    read_code,
    received_pokemon,
    trade_code,
    why_not_old_format,
)
from ..localized_text import type_name
from ..services import services
from ..utils import png_to_base64
from .pc_data import (
    UNFINISHED_TRADES,
    PcData,
    Refused,
    held_by,
    _held,
    unfinished_trades,
)


# A player copies a new one when the Pokémon has grown, or for another partner.
MOST_CODES = 20
# How many trades were finished in this save: the shows at the end take turns.
FINISHED_TRADES = "finished_trades"


class TradeDesk:
    def __init__(self, data, first_picture=lambda url: ""):
        self._data = data
        self._first_picture = first_picture
        self._trade = None
        # The own password of the last trade, which the partner can still need: what was
        # copied can be gone from the clipboard before the player has sent it.
        self._finished = {}

    # ---------------- Answers ----------------
    def open(self, individual_id):
        """Start a trade, or go on with the one that waits for this Pokémon."""
        return self._data.answer(self._open, str(individual_id))

    def paste(self, individual_id, text):
        """Take what the partner sent. The page says which Pokémon it is about."""
        return self._data.answer(self._change, self._paste, str(individual_id), text)

    def renew(self, individual_id):
        """Start over with a new code, for another partner or because the Pokémon has grown."""
        return self._data.answer(self._renew, str(individual_id))

    def swap(self, individual_id, offer):
        """Trade. ``offer`` is the one that the page shows in its question."""
        return self._data.answer(self._swap, str(individual_id), offer)

    def text(self, individual_id, what):
        """The own "code" or "password" for the clipboard."""
        if what == "password" and individual_id in self._finished:
            return self._finished[individual_id]
        trade = self._at(str(individual_id))
        if what == "password":
            if not trade["theirs"]:
                raise Refused("You need the code of your partner first.")
            self._change(self._give)
            return trade["given"]
        self._change(self._send)
        return trade["mine"].code

    def _give(self):
        trade = self._trade
        trade["given"] = passwords(trade["mine"], trade["theirs"])[0]
        self._remember()

    def _send(self):
        """From now on, the partner can have the code, and finish the trade with it."""
        trade, code = self._trade, self._trade["mine"].code
        trade["sent"] = True
        trade["codes"] = [*(c for c in trade["codes"] if c != code), code][-MOST_CODES:]
        self._remember()

    def _change(self, change, *args):
        """``change(*args)`` in full or not at all: the page still shows the old trade."""
        before = self._trade and dict(self._trade)
        try:
            return change(*args)
        except Exception:
            self._trade = before
            raise

    # ---------------- The open trade ----------------
    def _open(self, individual_id):
        record = self._data.tradable(individual_id)
        self._trade = {
            "id": individual_id,
            "save": services.db.identity_token(),
            "record": record,
            "mine": _offer(trade_code(record)),
            "theirs": None,
            "arriving": None,
            "password": "",
            "sent": False,  # Whether the player has copied the code that is in "mine"
            "codes": [],  # All that the player has copied since the last "Make a new code"
            "earlier": [],  # And before that. A partner can still finish with one of them.
            "their_codes": [],  # What the partner sent before the code in "theirs"
            "given": "",  # The own password that was copied. It fits one pair of codes.
            "fault": "",
        }
        self._finished = {}  # This one makes a password of its own.
        saved = unfinished_trades().get(individual_id)
        if isinstance(saved, dict):
            self._go_on(saved)
        return self._view()

    def _go_on(self, saved):
        """Put back what was saved. Anything that can't be read any more is left out."""
        trade = self._trade
        trade["given"] = str(saved.get("given") or "")
        for key in ("codes", "earlier"):
            codes = saved.get(key)
            for code in codes if isinstance(codes, list) else ():
                with contextlib.suppress(Refused):
                    trade[key].append(_offer(str(code)).code)
        if saved.get("sent"):  # Or the partner can't have it, and gets a new one.
            with contextlib.suppress(Refused):
                trade.update(mine=_offer(str(saved.get("mine"))), sent=True)
        theirs, before = str(saved.get("theirs") or ""), saved.get("their_codes")
        for code in before if isinstance(before, list) else ():
            with contextlib.suppress(TradeProblem):
                trade["their_codes"].append(read_code(str(code), high_levels=True).code)
        try:
            if theirs:
                mine, sent = trade["mine"], trade["sent"]
                self._take(self._read(theirs))
                # A newer partner can have used the code for an older one.
                if sent and trade["theirs"].versioned:
                    trade.update(mine=mine, sent=True)
                if saved.get("password") == passwords(trade["mine"], trade["theirs"])[1]:
                    trade["password"] = saved["password"]
        except Refused as reason:
            trade.update(theirs=None, arriving=None, password="", fault=str(reason))
            try:
                read_code(theirs, high_levels=True)  # It is there again with the setting.
            except TradeProblem:
                # Or the PC goes on saying that it waits.
                self._data._safely(None, self._remember)
            else:
                # The partner can be done with it, so their password still has to find it.
                trade["their_codes"] = [*trade["their_codes"], theirs][-MOST_CODES:]

    def _at(self, individual_id):
        trade = self._trade
        if not trade or trade["id"] != individual_id:
            raise Refused("Open the trade again.")
        if trade["save"] != services.db.identity_token():
            self._trade = None
            raise Refused("Another save was opened in the meantime. Nothing changed.")
        # The player goes on with their cards meanwhile, so it can have changed.
        trade["record"] = self._data.tradable(individual_id)
        return trade

    def _read(self, code):
        high = bool(self._data._setting("misc.remove_level_cap", False))
        try:
            return read_code(code, high_levels=high)
        except TradeProblem as problem:
            raise Refused(str(problem)) from None

    def _take(self, theirs):
        """Agree on the Pokémon of the partner."""
        trade = self._trade
        mine = trade["mine"]
        arriving = received_pokemon(theirs)
        name = self._name(arriving)
        if theirs.species == mine.species:
            # The own one can have evolved into the same since. The partner can still finish
            # the trade that both began before that.
            mine = self._code_from_before(theirs)
            if not mine:
                raise Refused(f"Both are {name}. Trade two different Pokémon.")
            trade["sent"] = True
        # A code without a version comes from Ankimon 2.03 or older. That can't read the
        # normal one: this player would lose the Pokémon and the partner would keep theirs.
        if mine.versioned != theirs.versioned:
            why = why_not_old_format(mine, self._name(trade["record"]))
            if why and not theirs.versioned:
                raise Refused(why)
            # The partner can have one already, from before the Pokémon has grown.
            copied = [offer for offer in map(_offer, trade["codes"]) if offer.versioned == theirs.versioned]
            if copied:
                mine = copied[-1]
            else:
                mine = _offer(trade_code(trade["record"]) if theirs.versioned else old_format(mine))
            trade["sent"] = bool(copied)
        self._put_aside(theirs.code)
        trade.update(mine=mine, theirs=theirs, arriving=arriving, password="")

    def _code_from_before(self, theirs):
        """The last own code that the partner could trade for this one, if it was here already."""
        trade = self._trade
        if theirs.code not in trade["their_codes"]:
            return None
        for mine in reversed(self._own_codes()):
            if mine.species != theirs.species and mine.versioned == theirs.versioned:
                return mine
        return None

    def _own_codes(self):
        """All that the player has copied for this Pokémon"""
        return [_offer(code) for code in (*self._trade["earlier"], *self._trade["codes"])]

    def _put_aside(self, new=""):
        """Keep the partner's last code. Messages can cross, and theirs can be made for that one."""
        trade = self._trade
        last = trade["theirs"].code if trade["theirs"] else ""
        codes = [code for code in trade["their_codes"] if code not in (last, new)]
        if last and last != new:
            codes.append(last)
        trade["their_codes"] = codes[-MOST_CODES:]

    def _paste(self, individual_id, text):
        trade = self._at(individual_id)
        trade["fault"] = ""
        code, password = find_code(text), find_password(text)
        if not code and not password:
            what = "password" if trade["theirs"] else "trade code"
            raise Refused(f"That isn't a {what}.")
        theirs = None
        if code:
            own = trade["mine"].code, trade_code(trade["record"])
            if code in (*own, *trade["earlier"], *trade["codes"]):
                raise Refused("This is your own code. Paste the one from your partner.")
            theirs = self._read(code)
        # First of all: whatever has changed here since, a partner who is done can't go back.
        if password and self._is_for_an_earlier_code(password, theirs):
            self._remember()
            return self._view()
        is_new = theirs is not None and theirs != trade["theirs"]
        if is_new:
            self._take(theirs)
        elif code and not password and trade["sent"] and not trade["password"]:
            raise Refused("This is their code again. Now paste their password.")
        if password:
            try:
                self._check(password)
            except Refused as reason:
                if not is_new:
                    raise
                # The code is good, and the player can need another one of their own for it.
                trade["fault"] = str(reason)
        self._remember()
        return self._view()

    def _check(self, password):
        trade = self._trade
        if not trade["theirs"]:
            raise Refused("This is a password. You need the code of your partner first.")
        mine, theirs = passwords(trade["mine"], trade["theirs"])
        if password == mine:
            raise Refused("This is your own password. Paste the one from your partner.")
        # A partner who sends a trained one has an Ankimon that knows training. They have
        # trained it since, and this password is for the code from before that.
        if password[-2:] < theirs[-2:] and not trade["theirs"].training:
            raise Refused("Your partner needs a newer Ankimon for this trade.")
        if password[-2:] > TRAINED_VERSION:
            raise Refused("You need a newer Ankimon for this trade.")
        if password != theirs:
            raise Refused(
                "This password doesn't fit. Check that you both have the other's latest "
                "code."
            )
        trade.update(password=password, sent=True)

    def _is_for_an_earlier_code(self, password, pasted=None):
        """Whether the partner has used codes from before the last ones, and is done by now.

        Without this, the partner would have the Pokémon and this player nothing for it.
        """
        trade = self._trade
        own = self._own_codes()
        for theirs in filter(None, (pasted, trade["theirs"], *self._their_earlier_codes())):
            for mine in reversed(own):
                # An older Ankimon can't finish a trade with a normal code.
                if mine.species == theirs.species or (mine.versioned and not theirs.versioned):
                    continue
                if password != passwords(mine, theirs)[1]:
                    continue
                if theirs != trade["theirs"]:
                    self._put_aside(theirs.code)
                    trade.update(theirs=theirs, arriving=received_pokemon(theirs))
                trade.update(mine=mine, password=password, sent=True)
                return True
        return False

    def _their_earlier_codes(self):
        """The newest first. One that the settings don't allow any more is left out."""
        for code in reversed(self._trade["their_codes"]):
            with contextlib.suppress(Refused):
                yield self._read(code)

    def _renew(self, individual_id):
        trade = self._at(individual_id)
        mine = _offer(trade_code(trade["record"]))
        self._put_aside()
        trade.update(mine=mine, theirs=None, arriving=None, password="", sent=False, fault="")
        # The codes that were copied stay: a partner can finish the trade with any of them.
        trade.update(earlier=[*trade["earlier"], *trade["codes"]][-MOST_CODES:], codes=[])
        self._remember()
        return self._view()

    def _remember(self):
        trade = self._trade
        if not trade["codes"] and not trade["earlier"] and not trade["theirs"]:
            _forget(trade["id"])
            return
        _save(
            {
                **unfinished_trades(),
                trade["id"]: {
                    "mine": trade["mine"].code,
                    "theirs": trade["theirs"].code if trade["theirs"] else "",
                    "password": trade["password"],
                    "sent": trade["sent"],
                    "codes": trade["codes"],
                    "earlier": trade["earlier"],
                    "their_codes": trade["their_codes"],
                    "given": trade["given"],
                    "at": datetime.now().isoformat(timespec="seconds"),
                },
            }
        )

    # ---------------- What the page shows ----------------
    def _view(self):
        trade = self._trade
        mine, theirs, record = trade["mine"], trade["theirs"], trade["record"]
        shown = record
        # The partner gets it as it was when the code was copied.
        now = _offer(trade_code(record))
        # A code for an older Ankimon has no place for training, so that is compared, too.
        grown = mine.training != now.training or mine.code != (
            now.code if mine.versioned else old_format(now)
        )
        if grown:
            kept = {key: record.get(key) for key in ("nickname", "gift_id", "gift_from")}
            shown = {**received_pokemon(mine), **kept}
        view = {
            "id": trade["id"],
            "mine": self._mon(shown),
            "theirs": self._mon(trade["arriving"]) if theirs else None,
            "code": mine.code,
            "sent": trade["sent"],
            "their_code": theirs.code if theirs else "",
            "their_password": trade["password"],
            "password": "",
            "password_sent": False,
            "offer": "",
            # The partner has an older Ankimon, so they need another code than the first.
            "old": not mine.versioned,
            "grown": grown,
            # What this player gives away, which is then more than what the partner gets
            "leaves": {"name": self._name(record), "level": now.level},
            "fault": trade["fault"],
            "held": _held(held_by(record)),
            "trainer": saved_trainer_level(services.db),
        }
        if theirs:
            view["password"] = passwords(mine, theirs)[0]
            view["password_sent"] = trade["given"] == view["password"]
            view["offer"] = _digest(trade)
        return view

    def _name(self, record):
        return self._data._entry(0, "", record).shown

    def _mon(self, record):
        data = self._data
        entry = data._entry(0, "", record)
        gender = record.get("gender")
        sprite = data._own_sprite(record, entry, wait=True)
        return {
            "name": entry.shown,
            "shiny": entry.shiny,
            "gift": entry.gift,
            "gender": gender if gender in ("M", "F") else "N",
            "level": entry.level,
            "cp": entry.value("cp"),
            "types": [{"t": t, "n": type_name(t, t)} for t in entry.types],
            "lock": unlock_level(record),
            "trained": len(trained_stats(record)),
            **sprite,
            # Its first picture as a data URL: a page can't read the pixels of a file, and
            # the shows at the end of a trade take them apart.
            "picture": data._safely("", self._first_picture, sprite["sprite"]),
        }

    # ---------------- The swap ----------------
    def _swap(self, individual_id, offer):
        trade = self._at(individual_id)
        mine, theirs = trade["mine"], trade["theirs"]
        # The page can't agree to anything on its own, or to what it no longer shows.
        if not theirs or trade["password"] != passwords(mine, theirs)[1]:
            raise Refused("You need the password of your partner first.")
        if offer != _digest(trade):
            raise Refused("The trade has changed. Look at it again.")
        # It is gone after the trade, and the partner can't finish without it.
        if trade["given"] != passwords(mine, theirs)[0]:
            raise Refused("Send your password to your partner first.")
        arriving, name = trade["arriving"], self._name(trade["arriving"])
        returned = self._data.swap(individual_id, arriving)
        self._trade, self._finished = None, {individual_id: trade["given"]}
        # The trade is saved. Nothing after it may look like a trade that failed.
        self._data._safely(None, _forget, individual_id)
        return {
            "new": arriving["individual_id"],
            "turn": self._data._safely(0, _count),
            "message": f"{name} is yours now.",
            "returned": f"{returned} is back in your bag." if returned else "",
        }


def sprite_of(species):
    """Another Pokémon in the scene of a show, as a data URL or ""."""
    path = Path(get_sprite_path("front", "png", int(species), False, "N"))
    return "" if path.name == "substitute.png" else png_to_base64(str(path))


def _digest(trade):
    """What the player says yes to: both codes, and the Pokémon as it leaves."""
    now = trade_code(trade["record"])
    parts = trade["mine"].code, trade["theirs"].code, now
    return hashlib.sha256("|".join(parts).encode()).hexdigest()


def _offer(code):
    """The player's own Pokémon as in its code. It can have any level."""
    try:
        return read_code(code, high_levels=True)
    except TradeProblem:
        # The words of read_code are about the partner's.
        raise Refused("This Pokémon has damaged data, so it can't be traded.") from None


# ---------------- Trades that wait ----------------
def _forget(individual_id):
    trades = unfinished_trades()
    if trades.pop(individual_id, None):
        _save(trades)


def _count():
    """How many trades were finished before this one, which counts from now on."""
    before = services.db.get_user_data(FINISHED_TRADES, 0)
    before = before if type(before) is int and before >= 0 else 0
    PcData._save(services.db.set_user_data, FINISHED_TRADES, before + 1)
    return before


def _save(trades):
    """Without those of Pokémon that the player no longer has."""
    db = services.db
    gone = [key for key in trades if db.get_pokemon(key) is None]
    trades = {key: trade for key, trade in trades.items() if key not in gone}
    PcData._save(db.set_user_data, UNFINISHED_TRADES, trades)
