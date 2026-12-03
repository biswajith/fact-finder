"""The search ranking, pinned on the Durham bid's facts (the golden copy): the fact that must come first for each query. The ranking
was measured with `fact-extractor eval chat`: a change that moves a first fact needs a new measurement, not a new expected value."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fixtures" / "golden"))
import load  # noqa: E402

from fact_extractor.bid.build import build  # noqa: E402
from fact_extractor.bid.manifest import Bid  # noqa: E402
from fact_extractor.chat.search import Query, load_corpus, ranker, search, search_one  # noqa: E402
from fact_extractor.ledger import Ledger  # noqa: E402
from fact_extractor.store import Layout  # noqa: E402


@pytest.fixture(scope="module")
def durham(tmp_path_factory):
    bid = Bid(Layout(load.new_runs_copy(tmp_path_factory.mktemp("durham"))), "durham")
    build(bid)
    return Ledger(bid)


def top(durham, query, n=6):
    r = search_one(load_corpus(durham), Query(query), set(), expand=False)
    return r["count"], [h.get("fact_id") or h.get("unit_id") for h in r["hits"][:n]]


@pytest.mark.parametrize("query,first", [
    ("proposals due date", "f_fa9327572d"),  # the fact the golden chat turn edits
    ("insurance", "f_70f601ebcf"),
    ("warehouse module users", "f_19a7aaa445"),
    ("contract term renewal", "f_a9245b6295"),
    ("who is the buyer", "f_b4273062cb"),
])
def test_the_fact_that_must_come_first_does(durham, query, first):
    _, ids = top(durham, query)
    assert ids[0] == first


def test_several_queries_are_capped_and_a_section_is_read_whole(durham):
    r = search(load_corpus(durham), Query(), ["proposals due date", "insurance"], sent=set())
    assert [x["hits"][0]["fact_id"] for x in r["results"]] == ["f_fa9327572d", "f_70f601ebcf"]
    assert all(len(x["hits"]) <= 6 for x in r["results"])
    whole = search_one(load_corpus(durham), Query(section="insurance"), set())
    assert whole["hits"] and whole["count"] == len(whole["hits"]) and {h["section"] for h in whole["hits"]} == {"3.8. Insurance"}


async def test_ledger_check_ranks_with_the_same_search(durham):
    """`Ledger.check` is given this ranking: the neighbours of a fact, the fact itself left out, are the search's best rows."""
    fact = durham.state().get("f_fa9327572d")
    near = await ranker(durham)(fact, 8)
    ids = [f["fact_id"] for f in near]
    assert fact["fact_id"] not in ids and len(ids) <= 8 and ids[0] == top(durham, fact["text"])[1][1 if top(durham, fact["text"])[1][0] == fact["fact_id"] else 0]
