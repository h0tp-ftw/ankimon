"""AnkiSync codes using the English BIP-39 word list.

A six-word invitation is specific to Ankimon. Twelve-word codes are the
original, standard BIP-39 representation of a standalone pairing key.
"""

import hashlib
import hmac
import re
import secrets
from functools import lru_cache
from pathlib import Path

_COLLECTION_SEED = "ankimon.pairing.v1"


class PairingCodeError(ValueError):
    """``word`` is the 1-based position of a word that isn't listed, or 0."""

    def __init__(self, message, word=0):
        super().__init__(message)
        self.word = word


@lru_cache(maxsize=1)
def _words():
    path = Path(__file__).with_name("data_files") / "bip39-english.txt"
    words = path.read_text(encoding="ascii").splitlines()
    # Verify the canonical order, allowing Windows line endings.
    digest = hashlib.sha256(("\n".join(words) + "\n").encode()).hexdigest()
    if digest != "2f5eed53a4727b4bf8880d8f3f199efc90e58503646d9ff8eff3a2ed3b24dbda":
        raise ValueError("Invalid AnkiSync word list. Reinstall the add-on.")
    return words


def _checksum(raw):
    size = len(raw) // 4
    return hashlib.sha256(raw).digest()[0] >> (8 - size)


def format_pairing_code(code):
    """Display a six-word invitation or a legacy twelve-word key."""
    raw = bytes.fromhex(code)
    if len(raw) not in (8, 16):
        raise ValueError("Invalid stored AnkiSync pairing code.")
    bits = (int.from_bytes(raw, "big") << (len(raw) // 4)) | _checksum(raw)
    words = _words()
    count = 6 if len(raw) == 8 else 12
    phrase = [words[(bits >> (11 * i)) & 2047] for i in reversed(range(count))]
    return "\n".join(" ".join(phrase[i : i + 3]) for i in range(0, count, 3))


def parse_pairing_code(text):
    """Return the invitation ID (16 hex digits) or a legacy key (32)."""
    text = text.strip().lower()
    legacy = text.replace("-", "")
    if re.fullmatch("[a-f0-9]{32}", legacy):
        return legacy

    phrase = text.replace("-", " ").split()
    if len(phrase) not in (6, 12):
        raise PairingCodeError(
            "Enter all six words, or an older code of 12 words or 32 characters."
        )
    words = _words()
    bits = 0
    for position, word in enumerate(phrase, 1):
        try:
            index = words.index(word)
        except ValueError:
            raise PairingCodeError(
                f"Check word {position}. It isn’t on the word list.", position
            ) from None
        bits = (bits << 11) | index
    size = len(phrase) // 3
    raw = (bits >> size).to_bytes(4 * size, "big")
    if bits & ((1 << size) - 1) != _checksum(raw):
        raise PairingCodeError(
            f"Check the spelling and order of the {len(phrase)} words."
        )
    return raw.hex()


def check_pairing_code(text):
    """Tell the join page if a typed code is complete, or what to look at."""
    try:
        parse_pairing_code(text)
    except (ValueError, OSError) as error:
        word = getattr(error, "word", 0)
        return {"ok": False, "word": word, "message": str(error)}
    return {"ok": True, "word": 0, "message": ""}


def collection_seed(col, *, create):
    """Read on Anki's collection worker, only writing on first setup."""
    seed = col.get_config(_COLLECTION_SEED)
    if seed is None and create:
        seed = secrets.token_hex(32)
        col.set_config(_COLLECTION_SEED, seed)
    if seed is None:
        return None
    if not isinstance(seed, str) or not re.fullmatch("[a-f0-9]{64}", seed):
        raise ValueError("Invalid AnkiSync pairing data. Check your collection sync.")
    return bytes.fromhex(seed)


def invitation_key(seed, invitation):
    """Bind the invitation to the synced collection without using Anki credentials."""
    if len(seed) != 32 or not re.fullmatch("[a-f0-9]{16}", invitation):
        raise ValueError("Invalid AnkiSync pairing data.")
    return hmac.digest(
        seed, b"Ankimon/AnkiSync/v1\0" + bytes.fromhex(invitation), "sha256"
    )[:16].hex()
