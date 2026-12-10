"""The made-up Harbor bid, built from results written by hand (no model): the addendum moves a date, keeps one, and a call
disagrees with a term."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fixtures" / "harbor"))
import harbor  # noqa: E402  (tests/fixtures/harbor/harbor.py)

from fact_extractor.bid.build import build  # noqa: E402
from fact_extractor.bid.manifest import Bid  # noqa: E402
from fact_extractor.store import Layout  # noqa: E402


@pytest.fixture(scope="module")
def harbor_built(tmp_path_factory):
    runs = tmp_path_factory.mktemp("harbor")
    harbor.install(runs)
    bid = Bid(Layout(runs), harbor.BID)
    facts = build(bid)
    return harbor, {f["fact_id"]: f for f in facts}, json.loads(bid.paths.conflicts.read_text())


def test_harbor_addendum_moves_the_proposals_due_date_and_both_facts_carry_the_key(harbor_built):
    h, facts, _ = harbor_built
    old, new = facts[h.fact_id(h.RFP, "p1.4")], facts[h.fact_id(h.ADD, "p1.7")]
    assert "replaced" in old["flags"] and old["replaced_by"] == new["fact_id"]
    assert (old["key"], old["value"]) == ("proposal.due", "2027-03-12 14:00 PT")
    assert (new["key"], new["value"]) == ("proposal.due", "2027-03-19 14:00 PT")


def test_harbor_addendum_gives_the_questions_due_date_no_new_value_so_it_is_kept(harbor_built):
    h, facts, _ = harbor_built
    old = facts[h.fact_id(h.RFP, "p1.3")]
    assert (old["key"], old["value"]) == ("questions.due", "2027-02-19 16:00 PT")
    assert "replaced" not in old["flags"] and not old.get("replaced_by")
    assert old["stale"] == "not restated in Addendum 1"
    assert [(r["kind"], r["from"]["doc_id"]) for r in old["relations"]] == [("REPLACES", h.ADD)]
    assert [f["fact_id"] for f in facts.values() if f["key"] == "questions.due" and "replaced" not in f["flags"]] == [old["fact_id"]]


def test_harbor_award_and_go_live_stay_current_unmarked_because_the_addendum_restates_them(harbor_built):
    h, facts, _ = harbor_built
    for unit in ("p1.6", "p1.7"):  # the schedule's keyless sentence replaces their place; the addendum's confirming sentences restate them
        old = facts[h.fact_id(h.RFP, unit)]
        assert "replaced" not in old["flags"] and not old["stale"].startswith("not restated")
        assert {r["kind"] for r in old["relations"]} == {"REPLACES", "CONFIRMS"}


def test_harbor_call_disagrees_with_the_rfp_term_as_an_open_conflict_citing_the_buyer(harbor_built):
    h, facts, conflicts = harbor_built
    rfp, call = h.fact_id(h.RFP, "p1.11"), h.fact_id(h.CALL, "p1.6")
    found = [c for c in conflicts if c["reason"] == "levels disagree" and set(c["fact_ids"]) == {rfp, call}]
    assert len(found) == 1 and not found[0].get("closed_by")
    cite = facts[call]["citations"][0]
    assert (cite["speaker"], cite["side"], facts[call]["level"]) == ("Priya Raman", "buyer", 2)
