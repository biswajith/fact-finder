"""What reading a bid would do before it does it (bid/plan.py): the calls of each document, their tokens and an estimated
price. The numbers are worked by hand from the constants of the module and the prices of llm/cost.py. No model is called."""

import pytest
from bidkit import NOTES, new_bid, pdf, put

from fact_extractor import playbooks
from fact_extractor.bid import plan as P
from fact_extractor.bid.plan import Tokens, call_tokens, plan, plan_rows, tokens_of
from fact_extractor.domain.units import Tagged, Unit
from fact_extractor.llm.cost import CHAT, estimate
from fact_extractor.store import ResultStore

MODEL = "gpt-6-luna"  # $0.10 per 1M input tokens, $0.01 cached, $0.50 output


def tagged(*units_on_page: int) -> Tagged:
    """A document with `n` sentences on each page."""
    units = [Unit(f"p{p}.{i}", "sentence", f"Sentence {i}.", p, str(p), "S") for p, n in enumerate(units_on_page, 1) for i in range(1, n + 1)]
    return Tagged("d", "".join(f"[{u.id}] {u.text}\n" for u in units), {u.id: u for u in units}, len(units_on_page))


def names(rows):
    return [r["call"] for r in rows]


# --- plan_rows ------------------------------------------------------------------------------


def test_without_a_playbook_a_document_has_label_votes_state_check_and_xref():
    rows = plan_rows(tagged(5))
    assert rows == [
        {"call": "LABEL1", "times": 3, "units": 5, "pages": "1-1"},
        {"call": "STATE1", "times": 1, "units": 5, "pages": "1-1"},
        {"call": "CHECK", "times": 1, "units": 5, "pages": "1-1"},
        {"call": "XREF", "times": 1, "units": 5, "pages": "1-1"},
    ]
    assert plan_rows(tagged(5), votes=None) == rows  # none given: three
    assert plan_rows(tagged(5), votes=0) == rows  # nor is zero a number of votes
    assert [r["times"] for r in plan_rows(tagged(5), votes=1)][:1] == [1] and plan_rows(tagged(5), votes=5)[0]["times"] == 5


def test_calls_are_cut_at_a_page_once_a_call_holds_enough_units():
    # LABEL takes about 60 units a call, STATE 40, RELATE 30; a page is never split
    rows = plan_rows(tagged(40, 40, 40), votes=1, playbook=playbooks.load("deal-notes"))
    assert [(r["call"], r["units"], r["pages"]) for r in rows] == [
        ("LABEL1", 80, "1-2"), ("LABEL2", 40, "3-3"),
        ("STATE1", 40, "1-1"), ("STATE2", 40, "2-2"), ("STATE3", 40, "3-3"),
        ("RELATE1", 40, "1-1"), ("RELATE2", 40, "2-2"), ("RELATE3", 40, "3-3"),
    ]
    assert all(r["times"] == 1 for r in rows)
    small = plan_rows(tagged(10, 10, 10, 10), votes=2, playbook=playbooks.load("deal-notes"))
    assert [(r["call"], r["times"], r["units"], r["pages"]) for r in small] == [
        ("LABEL1", 2, 40, "1-4"), ("STATE1", 1, 40, "1-4"), ("RELATE1", 1, 30, "1-3"), ("RELATE2", 1, 10, "4-4")]


def test_a_playbook_lists_its_own_calls_and_votes():
    doc = tagged(5)
    assert names(plan_rows(doc, None, playbooks.load("rfp"))) == ["LABEL1", "STATE1", "CHECK", "XREF", "RELATE1"]
    assert names(plan_rows(doc, None, playbooks.load("rfp"), relates=False)) == ["LABEL1", "STATE1", "CHECK", "XREF"]
    assert names(plan_rows(doc, None, playbooks.load("deal-notes"))) == ["LABEL1", "STATE1", "RELATE1"]
    assert names(plan_rows(doc, None, playbooks.load("call-transcript"))) == ["LABEL1", "STATE1", "RELATE1"]
    assert names(plan_rows(doc, None, playbooks.load("fill-in-template"))) == ["LABEL1", "STATE1", "RELATE1"]
    assert names(plan_rows(doc, None, playbooks.load("change-addendum"))) == ["LABEL1", "STATE1", "CHECK", "XREF", "RELATE1"]
    assert plan_rows(doc, None, playbooks.load("deal-notes"))[0]["times"] == playbooks.load("deal-notes").votes == 3
    assert plan_rows(doc, 1, playbooks.load("deal-notes"))[0]["times"] == 1  # the caller's votes win


def test_check_and_xref_are_one_call_over_the_whole_document():
    rows = plan_rows(tagged(40, 40, 40), 1, playbooks.load("rfp"))
    assert [r for r in rows if r["call"] in ("CHECK", "XREF")] == [
        {"call": "CHECK", "times": 1, "units": 120, "pages": "1-3"}, {"call": "XREF", "times": 1, "units": 120, "pages": "1-3"}]


def test_pages_name_the_first_and_last_page_of_the_units_of_a_call():
    rows = plan_rows(tagged(3, 0, 3), 1, playbooks.load("deal-notes"))  # page 2 has no units
    assert rows[0] == {"call": "LABEL1", "times": 1, "units": 6, "pages": "1-3"}


# --- tokens_of ------------------------------------------------------------------------------


def test_the_tokens_of_one_documents_calls_the_document_goes_with_each_and_only_the_first_pays_for_it():
    # a document of 1000 tokens: each call sends it with 3000 tokens of playbook and task, so 4000
    assert tokens_of([], 1000) == Tokens(0, 0, 0)
    one = tokens_of([{"call": "LABEL1", "times": 1, "units": 5}], 1000)
    assert one == Tokens(input=4000, cached=0, output=5 * 8)
    voted = tokens_of([{"call": "LABEL1", "times": 3, "units": 5}], 1000)
    assert voted == Tokens(input=12000, cached=8000, output=5 * 8 * 3)  # two of the three calls hit the cache
    rows = plan_rows(tagged(5), 3)  # LABEL x3, STATE, CHECK, XREF
    assert tokens_of(rows, 1000) == Tokens(
        input=12000 + 4000 + 4000 + 4000,  # six calls in all, each 4000
        cached=8000 + 4000 + 4000 + 4000,  # all but the first
        output=5 * 8 * 3 + 5 * 40 + 1500 + 1500)  # per unit for LABEL and STATE, a flat 1500 for CHECK and XREF


def test_the_output_of_a_call_is_a_guess_by_kind_and_a_batch_number_does_not_change_the_kind():
    out = lambda call, units=10: tokens_of([{"call": call, "times": 1, "units": units}], 0).output  # noqa: E731
    assert (out("LABEL1"), out("LABEL12"), out("STATE3"), out("RELATE2")) == (80, 80, 400, 140)
    assert (out("CHECK"), out("XREF")) == (1500, 1500)
    assert out("SOMETHING") == 1500  # a call it has no guess for counts as a whole-document answer


def test_a_row_with_odd_numbers_counts_as_one_call_of_no_units():
    assert tokens_of([{"call": "LABEL1", "times": "x", "units": "y"}], 0) == Tokens(3000, 0, 0)


def test_the_first_call_of_a_document_is_never_cached_even_when_it_is_not_a_label():
    only = tokens_of([{"call": "CHECK", "times": 1, "units": 3}], 100)
    assert only == Tokens(3100, 0, 1500)


def test_tokens_add_up():
    assert Tokens(1, 2, 3).plus(Tokens(10, 20, 30)) == Tokens(11, 22, 33)


def test_tokens_become_dollars_with_the_price_of_the_model():
    t = call_tokens(MODEL, 250_000, 100_000, output=100_000)
    # 150,000 uncached at 0.10 + 100,000 cached at 0.01 per million + 100,000 output at 0.50 = 0.015 + 0.001 + 0.05
    assert t.json(MODEL) == {"model": MODEL, "input_tokens": 250_000, "cached_tokens": 100_000, "output_tokens": 100_000,
                             "dollars": 0.07}
    assert call_tokens(MODEL, 250_000, 0, output=0).json(MODEL)["dollars"] == 0.03  # 0.025
    assert call_tokens(MODEL, 0, 0, output=0).json(MODEL)["dollars"] == 0.0
    assert call_tokens("unknown-model", 1000, 0, output=0).json("unknown-model") == {"model": "unknown-model", "input_tokens": 1000, "cached_tokens": 0,
                                                         "output_tokens": 0, "dollars": None}  # no price known: no number


def test_dollars_are_rounded_to_cents():
    assert call_tokens(MODEL, 234_567, 0, output=0).json(MODEL)["dollars"] == 0.02  # 0.0234567
    assert call_tokens(MODEL, 1000, 0, output=0).json(MODEL)["dollars"] == 0.0  # a tenth of a cent shows as nothing


def test_the_long_context_rate_applies_to_one_call_not_to_the_sum_of_a_plan():
    # thirty calls, each of 93,000 tokens (a 90,000-token document with the 3,000 of the playbook): none is a long prompt
    rows = [{"call": "LABEL1", "times": 30, "units": 0}]
    t = tokens_of(rows, 90_000, MODEL)
    assert t == Tokens(input=2_790_000, cached=2_697_000, output=0)
    first = estimate(CHAT, MODEL, 93_000)  # 93,000 uncached at 0.10 = 0.0093
    cached = estimate(CHAT, MODEL, 93_000, cached_tokens=93_000)  # 93,000 cached at 0.01 = 0.00093, 29 of them
    assert first is not None and cached is not None
    by_call = first + 29 * cached  # 0.03627
    assert t.json(MODEL)["dollars"] == round(by_call, 2) == 0.04  # each call is priced on its own


# --- plan -----------------------------------------------------------------------------------


@pytest.fixture
def bid(tmp_path):
    return new_bid(tmp_path)


def make(bid, data=NOTES, name="deal.md", **fields):
    return put(bid, data, name, **{"playbook": "deal-notes", "issue_date": "2026-08-14", **fields})


def test_a_plan_has_the_calls_the_cost_and_what_it_leaves_out(bid):
    make(bid)
    got = plan(bid, ResultStore(bid.layout), 1, model=MODEL)
    assert set(got) == {"documents", "skipped", "relate_again", "total_calls", "estimate"}
    [doc] = got["documents"]
    assert (doc["no"], doc["doc_id"], doc["playbook"], doc["units"], doc["total_calls"], doc["stored"], doc["error"]) == (
        1, "deal", "deal-notes", 5, 2, None, "")
    # Nothing comes before it, so RELATE has nothing to compare with and makes no call.
    assert names(doc["calls"]) == ["LABEL1", "STATE1"] and got["total_calls"] == 2
    # NOTES tags to 128 characters: 32 tokens. Each of the 2 calls sends 32 + 3000 = 3032 tokens, the first uncached.
    # Output: 5 units at 8 (LABEL) + 40 (STATE) = 240. Dollars: (3032 * 0.10 + 3032 * 0.01 + 240 * 0.50) / 1e6.
    assert got["estimate"] == {"model": MODEL, "input_tokens": 2 * 3032, "cached_tokens": 3032, "output_tokens": 240, "dollars": 0.0}


def test_the_votes_of_a_plan_count_in_its_calls_and_tokens(bid):
    make(bid)
    got = plan(bid, ResultStore(bid.layout), 3, model=MODEL)
    [doc] = got["documents"]
    assert doc["calls"][0] == {"call": "LABEL1", "times": 3, "units": 5, "pages": "1-2"} and doc["total_calls"] == 4
    assert got["total_calls"] == 4
    # four calls of 3032 tokens, the first uncached; output 5*8*3 + 5*40 (no RELATE: nothing comes before it)
    assert got["estimate"]["input_tokens"] == 4 * 3032 and got["estimate"]["cached_tokens"] == 3 * 3032
    assert got["estimate"]["output_tokens"] == 120 + 200
    none = plan(bid, ResultStore(bid.layout), None, model=MODEL)  # none given: the playbook's own three
    assert none["estimate"] == got["estimate"]


def test_the_estimate_adds_up_the_documents_and_is_priced_by_the_models_table(bid):
    make(bid)
    make(bid, b"# Another\n\nThe budget is 5 dollars.\n", "second.md")
    one = plan(bid, ResultStore(bid.layout), 1, model=MODEL)
    assert [d["doc_id"] for d in one["documents"]] == ["deal", "second"] and one["total_calls"] == 5
    est = one["estimate"]
    # `deal` is 32 tokens and 5 units, `second` 12 tokens and 2 units (tagged text // 4): each document pays for itself once.
    # Only `second` has a document before it, so only `second` pays for RELATE.
    assert est == {"model": MODEL, "input_tokens": 2 * 3032 + 3 * 3012, "cached_tokens": 3032 + 2 * 3012,
                   "output_tokens": 48 * 5 + 62 * 2, "dollars": 0.0}
    exact = (est["input_tokens"] - est["cached_tokens"]) * 0.10 + est["cached_tokens"] * 0.01 + est["output_tokens"] * 0.50
    assert exact / 1e6 == pytest.approx(estimate(CHAT, MODEL, est["input_tokens"], cached_tokens=est["cached_tokens"],
                                                 output_tokens=est["output_tokens"]))  # 0.00094: under half a cent
    assert plan(bid, ResultStore(bid.layout), 1, model="no-such-model")["estimate"]["dollars"] is None


def test_documents_not_confirmed_or_already_read_are_left_out_and_the_others_are_in_issue_order(bid):
    make(bid, b"# Later\n\nOne more point.\n", "later.md", issue_date="2026-09-01")
    make(bid, NOTES, "deal.md", issue_date="2026-08-14")
    make(bid, b"# Draft\n\nNot ready.\n", "draft.md", confirmed=False)
    got = plan(bid, ResultStore(bid.layout), 1, model=MODEL)
    assert [d["doc_id"] for d in got["documents"]] == ["deal", "later"]  # by issue date, not upload
    assert got["skipped"] == [{"no": 3, "doc_id": "draft", "why": "type not confirmed"}]
    m = bid.manifest()
    m.documents[0].result = "r1"  # `later` has been read
    bid.save(m)
    got = plan(bid, ResultStore(bid.layout), 1, model=MODEL)
    assert [d["doc_id"] for d in got["documents"]] == ["deal"] and [s["doc_id"] for s in got["skipped"]] == ["draft"]


def test_a_document_that_cannot_be_read_is_shown_with_its_reason_and_costs_nothing(bid):
    good = make(bid)
    bad = make(bid, pdf("Some text."), "bad.pdf", playbook="rfp", issue_date="2026-08-15")
    bid.paths.file(bad.file).write_bytes(b"%PDF-1.4 damaged")
    got = plan(bid, ResultStore(bid.layout), 1, model=MODEL)
    by = {d["doc_id"]: d for d in got["documents"]}
    assert by["bad"]["error"].startswith("could not read this document: ") and by["bad"]["calls"] == [] and by["bad"]["units"] == 0
    assert by["bad"]["total_calls"] == 0 and by["deal"]["error"] == ""
    assert got["total_calls"] == 2 and got["estimate"]["input_tokens"] == 2 * 3032  # as if only `deal` were there
    assert good.doc_id == "deal"


def test_a_bid_with_nothing_to_read_has_an_empty_free_plan(bid):
    assert plan(bid, ResultStore(bid.layout), 1, model=MODEL) == {
        "documents": [], "skipped": [], "relate_again": [], "total_calls": 0,
        "estimate": {"model": MODEL, "input_tokens": 0, "cached_tokens": 0, "output_tokens": 0, "dollars": 0.0}}


async def test_a_document_whose_result_is_stored_is_shown_and_not_charged(tmp_path):
    from bidkit import RULES, label_handler, read
    from conftest import ScriptedClient

    first = new_bid(tmp_path, "First")
    d = make(first)
    await read(first, d.no, ScriptedClient(label_handler(RULES)))
    second = new_bid(tmp_path, "Second")  # the same file in another bid of the same runs folder
    make(second)
    got = plan(second, ResultStore(second.layout), None, model=MODEL)
    [doc] = got["documents"]
    assert doc["stored"] is not None and set(doc["stored"]) == {"run", "facts", "created"} and doc["stored"]["facts"] == 2
    assert doc["calls"] and doc["total_calls"] > 0  # the calls it would make are still listed
    assert got["estimate"] == {"model": MODEL, "input_tokens": 0, "cached_tokens": 0, "output_tokens": 0, "dollars": 0.0}
    assert got["total_calls"] == doc["total_calls"]  # and counted, though they cost nothing


def test_the_constants_of_the_estimate():
    assert (P.CHARS_PER_TOKEN, P.PROMPT_TOKENS, P.OUTPUT_WHOLE) == (4, 3000, 1500)
    assert P.OUTPUT_PER_UNIT == {"LABEL": 8, "STATE": 40, "RELATE": 14}
