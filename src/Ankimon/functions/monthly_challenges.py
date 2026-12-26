"""Known Monthly Challenge Pokémon and tag normalization helpers (aqt-free)."""

from typing import Optional, Union

# Canonical UUID -> challenge month label from assets/challenges/monthly_challenges.json.
# Bundled inside src/Ankimon because assets/ is not shipped in the .ankiaddon archive.
KNOWN_MONTHLY_CHALLENGES = {
    "ad461cb3-67f0-41bd-b66f-3a3b67db37b7": "September 2025",
    "c603d760-d637-4534-92ae-e0d89b15786f": "October 2025",
    "c3d22607-5762-44a9-9bbb-570cef7231a0": "November 2025",
    "693dda86-93c6-41d0-9b01-f8b0d0f95c17": "December 2025",
    "056b53f0-70a7-47e1-9be5-cae4f4b28e3b": "January 2026",
    "66077066-07b1-428c-a7fd-a0a1e7e44ae8": "February 2026",
    "1a5e8807-075c-4921-9eab-989e33a52354": "March 2026",
    "6a4d2898-9ee0-4868-8903-a5d7f073e9cc": "April 2026",
    "86586a4b-1147-4bd6-9d01-ac61b18967da": "May 2026",
    "1f8abeaf-3962-4f35-a404-bd0d22c3fc8c": "June 2026",
    "bd6cf5fb-a70b-4c65-9595-c8d2cab47ee1": "July 2026",
    "25bde301-61bd-4655-9057-3afbfef6d9cb": "August 2026",
    "c46ae93c-0368-4dfe-8f1f-90ad8a892fbb": "September 2026",
    "7b581fa6-0e56-4f4e-bd4e-a5eabf2634a7": "October 2026",
    "5b1d354f-e0f2-4b1b-9aaf-9970c93f4b0d": "November 2026",
    "126455ea-f8d7-48e7-9655-d5a7b939ae84": "December 2026",
}

MonthlyTag = Union[str, bool, None]


def normalize_monthly_challenge(value) -> MonthlyTag:
    """Return a month label string, ``True`` (unknown month), or ``None``."""
    if value is True:
        return True
    if value is False or value is None:
        return None
    if type(value) is int:
        return True if value == 1 else None
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        lowered = text.lower()
        if lowered in ("0", "false"):
            return None
        if lowered in ("1", "true"):
            return True
        return text
    return None


def monthly_challenge_tag(
    individual_id, value=None, fallback_month=None
) -> Optional[Union[str, bool]]:
    """Resolve the best tag for a Pokémon: month string, ``True``, or ``None``.

    Prefers an explicit month string (saved value, then ``fallback_month``, then
    the bundled historical table) over a bare ``True``.
    """
    saved = normalize_monthly_challenge(value)
    if isinstance(saved, str):
        return saved
    fallback = normalize_monthly_challenge(fallback_month)
    if isinstance(fallback, str):
        return fallback
    known = KNOWN_MONTHLY_CHALLENGES.get(str(individual_id)) if individual_id else None
    if known:
        return known
    return True if (saved is True or fallback is True) else None
