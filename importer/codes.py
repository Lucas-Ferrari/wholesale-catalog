"""
Supplier codes are written differently from one file to another ("AB-09", "ZAP MH AB09").
"""

import re
import unicodedata

_PREFIXES = ("ZAP", "MH")
_MAX_SUFFIX = 3


def match_key(code: str) -> str:
    text = unicodedata.normalize("NFKD", code.upper())
    words = re.findall(r"[A-Z0-9]+", "".join(c for c in text if not unicodedata.combining(c)))
    while len(words) > 1 and words[0] in _PREFIXES:
        words = words[1:]
    return "".join(words)


def _extra_suffix(written: str, code: str, known: set[str]) -> bool:
    """`written` is `code` plus a few letters, and letters never tell apart two models of that code."""
    suffix = written.removeprefix(code)
    if not (written.startswith(code) and code[-1:].isdigit() and suffix.isalpha() and len(suffix) <= _MAX_SUFFIX):
        return False
    return not any(other.startswith(code) and other.removeprefix(code).isalpha() for other in known)


def _doubled_digit(written: str, code: str, known: set[str]) -> bool:
    """`written` repeats one digit of `code`, giving a number longer than any its family uses."""
    for number in re.finditer(r"\d{3,}", written):
        for index in range(number.start() + 1, number.end()):
            if written[index] == written[index - 1] and written[:index] + written[index + 1 :] == code:
                family = written[: number.start()]
                longest = max(
                    len(re.match(r"\d*", other.removeprefix(family))[0])  # type: ignore[index]
                    for other in known
                    if other.startswith(family)
                )
                return longest < len(number[0])
    return False


def suggest_matches(unmatched: list[str], known: set[str], free: set[str]) -> dict[str, str]:
    """
    Which list code each unknown photo code most likely means, by match key. `known` are all the codes of
    the lists and the catalog; `free` those still without photos of their own. A suggestion is made only
    when exactly one known code fits, it is free, and no other photo code claims it. Numbers that
    merely differ (sibling models) never fit.
    """
    found = {}
    for written in unmatched:
        fits = [c for c in known if _extra_suffix(written, c, known) or _doubled_digit(written, c, known)]
        if len(fits) == 1 and fits[0] in free:
            found[written] = fits[0]
    claims = list(found.values())
    return {written: code for written, code in found.items() if claims.count(code) == 1}
