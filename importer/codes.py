"""
Supplier codes are written differently from one file to another ("AB-09", "ZAP MH AB09").
"""

import re
import unicodedata

_PREFIXES = ("ZAP", "MH")


def match_key(code: str) -> str:
    text = unicodedata.normalize("NFKD", code.upper())
    words = re.findall(r"[A-Z0-9]+", "".join(c for c in text if not unicodedata.combining(c)))
    while len(words) > 1 and words[0] in _PREFIXES:
        words = words[1:]
    return "".join(words)
