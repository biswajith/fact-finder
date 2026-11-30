"""Splitting text into words, in the four ways the code needs. They differ on purpose.

- `words`: lower-case letters and digits, in order. For checks of "does this text say that".
- `content_terms`: the words of a unit for matching units of different documents (RELATE): numbers
  such as `3.15` stay whole, stop words and one-character tokens go.
- `search_terms`: the terms of the chat's search: Unicode-folded, dashes and apostrophes ignored,
  plurals folded, and every pair of adjacent words also joined ("Info-Tech" gives info, tech, infotech).
  The ranking of the chat's search depends on this exactly; do not change it without re-measuring.
- `stems`: the chat's check that a message names a key's own words: letters only, the first five letters of a long
  word, the plural `s` off a short one, and no word that names no particular value.
"""

from __future__ import annotations

import re
import unicodedata

STOP: frozenset[str] = frozenset(
    "a an the of to for and or in on by with at as be is are will shall must may any all its it this that "
    "from each per not no than into their there these those which who whom within".split()
)

_ASCII_WORD = re.compile(r"[a-z0-9]+")
_TERM = re.compile(r"\d+(?:\.\d+)+|[a-z0-9]+")
_UNICODE_WORD = re.compile(r"\w+")
_DASHES = dict.fromkeys(map(ord, "‐‑‒–—―−"), "-")
_APOSTROPHES = dict.fromkeys(map(ord, "'‘’‛ʼ`´"), "")


def words(text: str) -> list[str]:
    """Lower-case words and numbers, in order."""
    return _ASCII_WORD.findall(text.lower())


def content_terms(text: str) -> set[str]:
    """The distinct content words of a unit: dotted numbers whole, no stop words, no single characters."""
    return {t for t in _TERM.findall(text.lower()) if t not in STOP and len(t) > 1}


def fold(word: str) -> str:
    """Light plural folding: cities -> city, bids -> bid. Leaves short words and ss/us/is endings alone."""
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 3 and word.endswith("s") and word[-2] not in "sui":
        return word[:-1]
    return word


def search_terms(text: str) -> set[str]:
    """Search terms of a text: its words, plus every adjacent pair of words joined, so that
    'Info-Tech', 'info tech' and 'INFO TECH' all give info, tech and infotech, and a query
    'infotech' matches them. Case, dashes, curly quotes and apostrophes do not matter."""
    text = unicodedata.normalize("NFKC", text).lower().translate(_DASHES).translate(_APOSTROPHES)
    found = _UNICODE_WORD.findall(text)
    terms = {fold(w) for w in found}
    terms.update(fold(a + b) for a, b in zip(found, found[1:]))
    return terms


# words that name no particular value: a key or a message sharing only these has named nothing
GENERIC: frozenset[str] = frozenset("module system function process count total number the and for from per our with".split())
_LETTERS = re.compile(r"[a-z]+")


def stems(text: str) -> set[str]:
    """The stems of the words of a text that name something: `warehouse-module` and "warehouses" share `wareh`."""
    return {(w[:5] if len(w) >= 6 else w.rstrip("s")) for w in _LETTERS.findall(text.lower()) if len(w) > 2 and w not in GENERIC}
