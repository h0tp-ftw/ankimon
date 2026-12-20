"""Six pronounceable code words for AnkiSync's existing 128-bit pairing keys."""

import hashlib
import re
from functools import lru_cache
from pathlib import Path

# Each consonant carries four bits and each vowel two. Six CVCVCVC words
# hold the original 128 bits and the same four checksum bits. The order of
# these alphabets is part of the format.
_CONSONANTS = "bdfghjklmnprstvz"
_VOWELS = "aeio"
_PATTERN = (_CONSONANTS, _VOWELS) * 3 + (_CONSONANTS,)


@lru_cache(maxsize=1)
def _words():
    """Keep the BIP-39 list for users entering an older twelve-word code."""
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
    """Display the complete pairing key in two rows of three words."""
    raw = bytes.fromhex(code)
    if len(raw) != 16:
        raise ValueError("Invalid stored AnkiSync pairing code.")
    bits = (int.from_bytes(raw, "big") << 4) | _checksum(raw)
    phrase = []
    for _ in range(6):
        word = ""
        for letters in reversed(_PATTERN):
            bits, index = divmod(bits, len(letters))
            word = letters[index] + word
        phrase.append(word)
    phrase.reverse()
    return " ".join(phrase[:3]) + "\n" + " ".join(phrase[3:])


def parse_pairing_code(text):
    """Return canonical hex so stored keys and authenticated media stay compatible."""
    text = text.strip().lower()
    legacy = text.replace("-", "")
    if re.fullmatch("[a-f0-9]{32}", legacy):
        return legacy

    phrase = text.replace("-", " ").split()
    if len(phrase) not in (6, 12):
        raise ValueError(
            "Enter all 6 pairing words, an older 12-word code or the original 32-character code."
        )
    legacy_words = _words() if len(phrase) == 12 else None
    bits = 0
    for position, word in enumerate(phrase, 1):
        try:
            if legacy_words is not None:
                bits = (bits << 11) | legacy_words.index(word)
            else:
                if len(word) != len(_PATTERN):
                    raise ValueError
                for letters, letter in zip(_PATTERN, word):
                    bits = bits * len(letters) + letters.index(letter)
        except ValueError:
            raise ValueError(f"Check word {position} of the pairing code.") from None
    raw = (bits >> 4).to_bytes(16, "big")
    if bits & 15 != _checksum(raw):
        raise ValueError(
            f"Check the spelling and order of the {len(phrase)} pairing words."
        )
    return raw.hex()
