"""
Client link codes and URL name parts (spec FR-005, research.md §8).
"""

import re
import secrets
import unicodedata

# No visually ambiguous characters: 0/o and 1/l/i are excluded (31 characters).
ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"
CODE_LENGTH = 8
CODE_REGEX = "[a-hjkmnp-z2-9]{8}"  # same alphabet, for URL patterns
NAME_SLUG_MAX_LENGTH = 50


def generate_code() -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))


def client_name_slug(label: str, max_length: int = NAME_SLUG_MAX_LENGTH) -> str:
    """
    "Zapatería Núñez" → "zapateria-nunez": lowercase, accents removed, every run of
    non-alphanumeric characters replaced by one hyphen, cut at a hyphen to ≤ max_length.
    """
    ascii_text = unicodedata.normalize("NFKD", label).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_text.lower()).strip("-")
    if len(slug) <= max_length:
        return slug
    cut = slug[:max_length]
    if slug[max_length] != "-" and "-" in cut:
        cut = cut.rsplit("-", 1)[0]
    return cut.strip("-")
