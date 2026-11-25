"""text/: the tokeniser variants keep each caller's behaviour; clipping and modal flags are the old rules."""

from __future__ import annotations

import re
import unicodedata

import pytest

from fact_extractor.domain.types import Json
from fact_extractor.text import clip, clip_json, clip_words, content_terms, fold, modal_flags, search_terms, words
from fact_extractor.text.months import MONTHS, STEMS
from fact_extractor.text.words import STOP

SAMPLES = [
    "The proposer shall provide Info-Tech's Bids and cities' services (see Section 3.15).",
    "INFO TECH, infotech; bids -> bid. Co‑operation: ‘quoted’ words, ABCs, class, bus, analysis",
    "Proposals are due June 10, 2026 at 5:00 PM; 12.5% of $1,200,000 over 3 years.",
    "naïve café Ünïcode text with 3.15.2 and a b c",
    "",
]


# the implementations the variants were taken from, kept here as the reference they must equal

def _old_words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def _old_toks(text: str) -> set[str]:
    return {t for t in re.findall(r"\d+(?:\.\d+)+|[a-z0-9]+", text.lower()) if t not in STOP and len(t) > 1}


_DASHES = dict.fromkeys(map(ord, "‐‑‒–—―−"), "-")
_APOS = dict.fromkeys(map(ord, "'‘’‛ʼ`´"), "")


def _old_fold(word: str) -> str:
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 3 and word.endswith("s") and word[-2] not in "sui":
        return word[:-1]
    return word


def _old_tokens(text: str) -> set[str]:
    text = unicodedata.normalize("NFKC", text).lower().translate(_DASHES).translate(_APOS)
    ws = re.findall(r"\w+", text)
    terms = {_old_fold(w) for w in ws}
    terms.update(_old_fold(a + b) for a, b in zip(ws, ws[1:]))
    return terms


@pytest.mark.parametrize("text", SAMPLES)
def test_each_variant_equals_its_old_implementation(text: str) -> None:
    assert words(text) == _old_words(text)
    assert content_terms(text) == _old_toks(text)
    assert search_terms(text) == _old_tokens(text)
    assert [fold(w) for w in _old_words(text)] == [_old_fold(w) for w in _old_words(text)]


def test_the_variants_differ_on_purpose() -> None:
    text = "The Info-Tech bids, section 3.15"
    assert words(text) == ["the", "info", "tech", "bids", "section", "3", "15"]
    assert content_terms(text) == {"info", "tech", "bids", "section", "3.15"}  # no stop word, 3.15 whole
    assert {"infotech", "bid", "info", "tech", "the"} <= search_terms(text)  # adjacent pair joined, plural folded


def test_search_terms_ignore_case_dashes_and_apostrophes() -> None:
    assert search_terms("Info-Tech") == search_terms("INFO TECH")
    assert "infotech" in search_terms("Info-Tech")
    assert search_terms("bid’s") == search_terms("bids")


def test_fold_leaves_short_words_and_ss_us_is_alone() -> None:
    assert [fold(w) for w in ("cities", "bids", "class", "bus", "analysis", "gas", "is")] == [
        "city", "bid", "class", "bus", "analysis", "gas", "is"]


def test_month_table_and_stems() -> None:
    assert MONTHS["sept"] == MONTHS["september"] == 9
    assert MONTHS["may"] == 5 and MONTHS["dec"] == 12
    assert len(STEMS) == 12 and all(MONTHS[s] == i for i, s in enumerate(STEMS, start=1))


def test_clip_is_one_line_with_an_ellipsis() -> None:
    assert clip("a  b\n c", 70) == "a b c"
    assert clip("x" * 80, 10) == "x" * 9 + "…"
    assert clip(12345, 3) == "12…"


def test_clip_words_counts_words() -> None:
    assert clip_words("one two three", 3) == "one two three"
    assert clip_words("one two three four", 3) == "one two three ..."


def test_clip_json_shortens_strings_lists_and_depth() -> None:
    long: Json = "y" * 400
    assert clip_json(long) == "y" * 300 + "..."
    assert clip_json(list(range(25))) == [*range(20), "..."]
    deep: Json = {"a": {"b": {"c": {"d": {"e": {"f": 1}}}}}}
    assert clip_json(deep) == {"a": {"b": {"c": {"d": {"e": "..."}}}}}
    assert clip_json({"k": 3, "ok": True, "n": None}) == {"k": 3, "ok": True, "n": None}


@pytest.mark.parametrize(("code", "text", "flags"), [
    ("R", "The vendor must provide support", ["mandatory"]),
    ("R", "Proposals should include references", ["desirable"]),
    ("R", "Required and preferred", ["mandatory"]),  # mandatory wins
    ("B", "The vendor must provide support", []),  # a buyer fact is not about the bidder
    ("X", "will not be considered", ["mandatory"]),
    ("S", "no modal here", []),
])
def test_modal_flags(code: str, text: str, flags: list[str]) -> None:
    assert modal_flags(code, text) == flags
