"""text/: the tokeniser variants, clipping and modal flags."""

from __future__ import annotations

import pytest

from fact_extractor.domain.types import Json
from fact_extractor.text import clip, clip_json, clip_words, content_terms, first_words, fold, modal_flags, search_terms, words
from fact_extractor.text.months import MONTHS, STEMS

SAMPLES = [
    "The proposer shall provide Info-Tech's Bids and cities' services (see Section 3.15).",
    "INFO TECH, infotech; bids -> bid. Co‑operation: ‘quoted’ words, ABCs, class, bus, analysis",
    "Proposals are due June 10, 2026 at 5:00 PM; 12.5% of $1,200,000 over 3 years.",
    "naïve café Ünïcode text with 3.15.2 and a b c",
    "",
]


WORDS = [
    ["the", "proposer", "shall", "provide", "info", "tech", "s", "bids", "and", "cities", "services", "see", "section", "3", "15"],
    ["info", "tech", "infotech", "bids", "bid", "co", "operation", "quoted", "words", "abcs", "class", "bus", "analysis"],
    ["proposals", "are", "due", "june", "10", "2026", "at", "5", "00", "pm", "12", "5", "of", "1", "200", "000", "over", "3", "years"],
    ["na", "ve", "caf", "n", "code", "text", "with", "3", "15", "2", "and", "a", "b", "c"],
    [],
]
CONTENT_TERMS = [
    {"3.15", "bids", "cities", "info", "proposer", "provide", "section", "see", "services", "tech"},
    {"abcs", "analysis", "bid", "bids", "bus", "class", "co", "info", "infotech", "operation", "quoted", "tech", "words"},
    {"00", "000", "10", "12.5", "200", "2026", "due", "june", "over", "pm", "proposals", "years"},
    {"3.15.2", "caf", "code", "na", "text", "ve"},
    set(),
]


@pytest.mark.parametrize(("text", "want_words", "want_terms"), list(zip(SAMPLES, WORDS, CONTENT_TERMS, strict=True)))
def test_words_and_content_terms_of_a_text(text: str, want_words: list[str], want_terms: set[str]) -> None:
    assert words(text) == want_words
    assert content_terms(text) == want_terms


@pytest.mark.parametrize(("text", "want"), [
    (SAMPLES[1], {"abc", "abcsclass", "analysis", "bid", "bidco", "bidsbid", "bus", "busanalysis", "class", "classbus", "co", "cooperation",
                  "info", "infotech", "infotechbid", "operation", "operationquoted", "quoted", "quotedword", "tech", "techinfotech",
                  "word", "wordsabc"}),
    (SAMPLES[3], {"15", "152", "2", "2and", "3", "315", "a", "ab", "and", "anda", "b", "bc", "c", "café", "caféünïcode", "naïve",
                  "naïvecafé", "text", "textwith", "with", "with3", "ünïcode", "ünïcodetext"}),
    (SAMPLES[4], set()),
])
def test_search_terms_of_a_text(text: str, want: set[str]) -> None:
    assert search_terms(text) == want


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


def test_first_words_stops_at_the_limit_and_keeps_one_text_a_line():
    texts = ["one two three", "", "four  five six", "seven"]
    assert first_words(texts, 5) == "one two three\nfour five"
    assert first_words(texts) == "one two three\nfour five six\nseven"


def test_first_words_labels_each_text_and_drops_the_label_of_a_blank_one():
    assert first_words(["hi there", "  ", "ok"], labels=["A: ", "B: ", ""]) == "A: hi there\nok"
    assert first_words(["a b c", "d"], 2, labels=["X: ", "Y: "]) == "X: a b"
