"""BIP-39 display and entry for AnkiSync's existing 128-bit pairing keys."""

import hashlib
import re
from functools import lru_cache
from pathlib import Path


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
    return hashlib.sha256(raw).digest()[0] >> 4


def format_pairing_code(code):
    """Encode 128 bits plus a four-bit checksum as four groups of three words."""
    raw = bytes.fromhex(code)
    bits = (int.from_bytes(raw, "big") << 4) | _checksum(raw)
    words = _words()
    phrase = [words[(bits >> shift) & 2047] for shift in range(121, -1, -11)]
    return "\n".join("-".join(phrase[i : i + 3]) for i in range(0, 12, 3))


def parse_pairing_code(text):
    """Return canonical hex so stored keys and authenticated media stay compatible."""
    text = text.strip().lower()
    legacy = text.replace("-", "")
    if re.fullmatch("[a-f0-9]{32}", legacy):
        return legacy

    phrase = text.replace("-", " ").split()
    if len(phrase) != 12:
        raise ValueError(
            "Enter all 12 pairing words or the original 32-character code."
        )
    words = _words()
    bits = 0
    for position, word in enumerate(phrase, 1):
        try:
            index = words.index(word)
        except ValueError:
            raise ValueError(f"Check word {position} of the pairing code.") from None
        bits = (bits << 11) | index
    raw = (bits >> 4).to_bytes(16, "big")
    if bits & 15 != _checksum(raw):
        raise ValueError("Check the spelling and order of the 12 pairing words.")
    return raw.hex()
