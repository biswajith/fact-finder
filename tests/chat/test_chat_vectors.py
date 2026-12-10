"""Search by meaning (chat/vectors.py, DECISIONS 9.24): facts as vectors in memory, merged with the word search. The
embedder is a stand-in that puts words of one meaning on one axis; no model is called."""

import re

import pytest
from chatkit import ctx_of, summaries, use
from ledger_kit import make_ledger
from ledger_kit import cite, fact

from fact_extractor.chat.search import Query, load_corpus, ranked
from fact_extractor.chat.vectors import Vectors, fact_line, vectors_from
from fact_extractor.settings import Settings

AXES = {  # word -> meaning axis
    "contract": 0, "value": 0, "worth": 0, "arr": 0, "revenue": 0, "price": 0,
    "deadline": 1, "due": 1, "date": 1,
    "support": 2, "helpdesk": 2,
}


class Meaning:
    """A stand-in embedder: a text's vector counts its words on each meaning axis, plus one axis for everything else."""

    model, dimensions = "stand-in", 4

    def __init__(self, fail: bool = False) -> None:
        self.calls: list[list[str]] = []
        self.fail = fail

    async def embed(self, texts):
        self.calls.append(list(texts))
        if self.fail:
            raise RuntimeError("down")
        out = []
        for t in texts:
            v = [0.0] * 4
            for w in re.findall(r"[a-z]+", t.lower()):
                v[AXES.get(w, 3)] += 1.0 if w in AXES else 0.1
            out.append(v)
        return out


FACTS = [
    fact("f_arr", "C", "The target ARR is $168,000.", [cite("p1.1", 1, "Target ARR: $168,000")]),
    fact("f_due", "D", "Proposals are due 2026-06-10.", [cite("p1.2", 1, "Proposals due June 10")]),
    fact("f_desk", "R", "The vendor runs a helpdesk around the clock.", [cite("p1.3", 1, "24/7 helpdesk")]),
]


def test_a_fact_is_embedded_with_its_keys_words():
    assert fact_line({"text": "The target ARR is $168,000.", "key": "opportunity.target-arr"}) == \
        "The target ARR is $168,000. (opportunity target arr)"
    assert fact_line({"text": "Plain."}) == "Plain."


async def test_a_fact_worded_otherwise_is_found_by_meaning_and_the_word_search_alone_misses_it(tmp_path):
    ledger = make_ledger(tmp_path, FACTS)
    ctx = ctx_of(ledger, summaries())
    words = await use(ctx, "search", query="contract value")
    assert "f_arr" not in str(words)
    ctx = ctx_of(ledger, summaries())
    ctx.vectors = Vectors(Meaning())
    got = await use(ctx, "search", query="contract value")
    assert [h["fact_id"] for h in got["hits"]][:1] == ["f_arr"]
    many = await use(_with(ledger, ctx.vectors), "search", queries=["contract value", "when is it due"])
    assert [r["hits"][0]["fact_id"] for r in many["results"]] == ["f_arr", "f_due"]


def _with(ledger, vectors):
    ctx = ctx_of(ledger, summaries())
    ctx.vectors = vectors
    return ctx


async def test_filters_still_apply_and_a_section_is_read_by_words(tmp_path):
    ledger = make_ledger(tmp_path, FACTS)
    v = Vectors(Meaning())
    got = await use(_with(ledger, v), "search", query="contract value", category="D")
    assert "f_arr" not in str(got)  # the category filter keeps it out, meaning or not
    calls = len(v.embedder.calls)
    await use(_with(ledger, v), "search", section="S")
    assert len(v.embedder.calls) == calls  # a section is read whole: no embedding


async def test_facts_are_embedded_once_kept_beside_the_bid_and_an_edit_is_embedded_again(tmp_path):
    ledger = make_ledger(tmp_path, FACTS)
    e = Meaning()
    v = Vectors(e)
    await v.near(ledger.bid.paths, ledger.state().visible(), ["contract value"])
    await v.near(ledger.bid.paths, ledger.state().visible(), ["helpdesk"])
    assert [len(c) for c in e.calls] == [3, 1, 1]  # the facts once, then each query
    assert ledger.bid.paths.vectors("stand-in", 4).exists()
    fresh = Meaning()  # a new process reads the saved vectors and embeds only the query
    await Vectors(fresh).near(ledger.bid.paths, ledger.state().visible(), ["helpdesk"])
    assert [len(c) for c in fresh.calls] == [1]
    edited = [{**f, "text": "The vendor's helpdesk is staffed 24/7."} if f["fact_id"] == "f_desk" else f for f in ledger.state().visible()]
    await v.near(ledger.bid.paths, edited, ["helpdesk"])
    assert e.calls[-2] == ["The vendor's helpdesk is staffed 24/7."]  # only the edited fact


async def test_when_the_embedder_fails_the_search_goes_on_by_words_and_says_so(tmp_path):
    ledger = make_ledger(tmp_path, FACTS)
    got = await use(_with(ledger, Vectors(Meaning(fail=True))), "search", query="helpdesk")
    assert [h["fact_id"] for h in got["hits"]] == ["f_desk"] and "Searched by words only" in got["note"]
    listed = await use(_with(ledger, Vectors(Meaning(fail=True))), "search", category="R")  # nothing to search by meaning
    assert "Searched by words only" not in listed.get("note", "")


async def test_a_search_with_no_embedder_says_it_is_by_words_only(tmp_path):
    ledger = make_ledger(tmp_path, FACTS)
    ctx = _with(ledger, None)
    assert "Searched by words only" in (await use(ctx, "search", query="helpdesk"))["note"]
    assert "Searched by words only" not in (await use(ctx, "search", section="1")).get("note", "")
    assert "Searched by words only" not in (await use(ctx, "search", category="R")).get("note", "")


def test_a_fact_found_both_ways_comes_before_one_found_one_way(tmp_path):
    ledger = make_ledger(tmp_path, FACTS)
    c = load_corpus(ledger)
    by_words = [(r[4] or {}).get("fact_id") for r in ranked(c, Query(query="helpdesk vendor"))]
    assert by_words[0] == "f_desk"
    fused = [(r[4] or {}).get("fact_id") for r in ranked(c, Query(query="helpdesk vendor", near={"f_arr": 1, "f_desk": 2}))]
    assert fused[:2] == ["f_desk", "f_arr"]


@pytest.mark.parametrize(("env", "on"), [({"OPENAI_API_KEY": "k"}, True), ({}, False),
                                         ({"OPENAI_API_KEY": "k", "FACT_EXTRACTOR_EMBED_MODEL": "off"}, False)])
def test_the_search_by_meaning_needs_a_key_and_can_be_switched_off(env, on):
    assert (vectors_from(Settings.from_mapping(env)) is not None) is on
