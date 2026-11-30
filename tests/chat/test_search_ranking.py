"""The search ranking, pinned on the Durham bid's facts (the golden copy). The ranking was measured with `fact-extractor eval chat`: a change that
moves any of these orders needs a new measurement, not a new expected value."""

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


@pytest.mark.parametrize("query,count,first", [
    ("proposals due date", 7, ["f_fa9327572d", "f_816716ee8a", "f_fb8ab68edf"]),  # the first is the fact the golden chat turn edits
    ("insurance", 17, ["f_70f601ebcf", "f_88544a00c6", "f_ad54a502dd"]),
    ("warehouse module users", 44, ["f_19a7aaa445", "f_d2d235c1a0", "f_00301ff043"]),
    ("contract term renewal", 6, ["f_a9245b6295", "f_9eca128c42", "f_ac7d86d858"]),
    ("who is the buyer", 10, ["f_b4273062cb", "f_61df5ea363", "f_47197b92dc"]),
])
def test_the_order_and_the_count_of_a_query(durham, query, count, first):
    n, ids = top(durham, query)
    assert n == count and ids[:3] == first


def test_several_queries_are_capped_and_a_section_is_read_whole(durham):
    r = search(load_corpus(durham), Query(), ["proposals due date", "insurance"], sent=set())
    assert [x["count"] for x in r["results"]] == [5, 14] and all(len(x["hits"]) <= 6 for x in r["results"])
    assert search_one(load_corpus(durham), Query(section="insurance"), set())["count"] == 13


async def test_ledger_check_ranks_with_the_same_search(durham):
    """`Ledger.check` is given this ranking: the neighbours of a fact, the fact itself left out, are the search's best rows."""
    fact = durham.state().get("f_fa9327572d")
    near = await ranker(durham)(fact, 8)
    ids = [f["fact_id"] for f in near]
    assert fact["fact_id"] not in ids and len(ids) <= 8 and ids[0] == top(durham, fact["text"])[1][1 if top(durham, fact["text"])[1][0] == fact["fact_id"] else 0]
