"""The company-rule conflicts (bid/policy.py `conflicts`) and how the build applies them."""

import json
import sys
from pathlib import Path

from bidkit import fact

from fact_extractor.bid import policy as P
from fact_extractor.bid.build import build
from fact_extractor.bid.manifest import Bid
from fact_extractor.chat.conflict_runner import wants_run
from fact_extractor.company import RuleBook
from fact_extractor.company.rules import Rule
from fact_extractor.ledger.clash import all_clashes
from fact_extractor.store import Layout

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fixtures" / "harbor"))
import harbor  # noqa: E402

TERM = fact(1, "RFP", "p1.1", "Prices must hold for a long period.", cat="C")
PLAN = fact(3, "N", "n1", "We will give a long warranty.", cat="ACTION", level=4)
NAMES = {TERM["doc_id"]: "the RFP", PLAN["doc_id"]: "Deal notes"}
BREAKS = {"breaks": [{"fact": TERM["fact_id"], "rules": ["r1", "r2"]}, {"fact": PLAN["fact_id"], "rules": ["r1"]}]}


def rule(n: int, *, approver: str = "VP of Sales", on: bool = True) -> Rule:
    return Rule(f"r{n}", f"Rule {n}", f"Words of rule {n}.", approver, not approver, on, "")


RULES = [rule(1), rule(2, approver="")]


def got(rules=RULES, facts=(TERM, PLAN), stored=BREAKS):
    return P.conflicts(list(facts), stored, rules, names=NAMES)


def test_one_conflict_for_each_statement_and_rule_with_a_title_for_each_side():
    found = got()
    assert [c.title for c in found] == ["Rule 1: the RFP goes beyond our rule", "Rule 2: the RFP goes beyond our rule",
                                        "Rule 1: our Deal notes plan goes beyond our rule"]
    first = found[0]
    assert first.origin == "policy" and first.kind == "document" and first.reason == "company rule r1"
    assert "Prices must hold" in first.description and "Words of rule 1." in first.description
    assert dict(first.rule or {}) == {"id": "r1", "name": "Rule 1", "words": "Words of rule 1.", "approver": "VP of Sales", "no_exceptions": False}


def test_a_rule_with_an_approver_offers_approved_declined_and_ask_the_buyer_last():
    opts = got()[0].options
    assert [o.label for o in opts] == ["Approved by VP of Sales", "Declined by VP of Sales: follow our rule", "Ask the buyer"]
    assert [bool(o.changes) for o in opts] == [False, False, False] and [o.question for o in opts] == [False, False, True]


def test_a_company_rule_option_says_no_fact_changes_in_the_wire_shape_too():
    from fact_extractor.bid.conflicts import conflict_json
    from fact_extractor.domain import words

    opts = conflict_json(got()[0])["options"]
    assert [words.option_effect(o) for o in opts] == [words.POLICY_EFFECT, words.POLICY_EFFECT, words.ASK_EFFECT]


def test_a_rule_with_no_exceptions_offers_follow_our_rule_and_ask_the_buyer_only():
    opts = got()[1].options
    assert [o.label for o in opts] == ["Follow our rule", "Ask the buyer"]


def test_the_id_is_fixed_by_the_statement_and_the_rule_not_by_the_rest():
    a = got()[0].id
    assert got(rules=[rule(1, approver="CFO"), rule(2)], facts=(PLAN, TERM))[0].id == a
    assert len({c.id for c in got()}) == 3


def test_a_replaced_fact_a_rule_switched_off_or_a_rule_deleted_gives_no_conflict():
    gone = {**TERM, "flags": ["replaced"]}
    assert [c.reason for c in got(facts=(gone, PLAN))] == ["company rule r1"] and len(got(facts=(gone, PLAN))) == 1
    assert [c.title for c in got(rules=[rule(1, on=False), rule(2)])] == ["Rule 2: the RFP goes beyond our rule"]
    assert [c.title for c in got(rules=[rule(2)])] == ["Rule 2: the RFP goes beyond our rule"]
    assert got(rules=[]) == []


def test_the_rule_shown_is_the_one_in_force_now():
    assert got(rules=[rule(1, approver="CFO"), rule(2)])[0].options[0].label == "Approved by CFO"


def test_approved_and_declined_clash_and_so_does_ask_the_buyer():
    c = {"origin": "policy", "kind": "document", "options": [{"label": "A", "changes": []}, {"label": "D", "changes": []},
                                                              {"label": "Ask the buyer", "changes": [], "question": True}]}
    assert {(x.a, x.b, x.why) for x in all_clashes(c)} == {(0, 1, "decide"), (0, 2, "ask"), (1, 2, "ask")}


def test_a_company_rule_answer_never_starts_the_agent_even_with_own_words():
    c = {"origin": "policy", "options": [{"label": "Approved", "changes": []}]}
    assert not wants_run(c, [0], "But note the CFO agreed on a call.") and not wants_run(c, [], "My own words.")


def test_the_build_adds_the_conflict_from_the_stored_answer_and_follows_the_rule_store(tmp_path):
    harbor.install(tmp_path)
    bid = Bid(Layout(tmp_path), harbor.BID)
    term = harbor.fact_id(harbor.RFP, "p1.11")
    book = RuleBook(Layout(tmp_path))
    r = book.add(name="Contract length", words="Contracts run at most two years.", approver="CFO", no_exceptions=False)
    bid.paths.policy.parent.mkdir(parents=True, exist_ok=True)
    bid.paths.policy.write_text(json.dumps({"rules": [{"id": r.id, "words": r.words}], "statements": [], "breaks": [{"fact": term, "rules": [r.id]}]}))
    build(bid)
    [c] = [x for x in json.loads(bid.paths.conflicts.read_text()) if x["origin"] == "policy"]
    assert c["rule"]["name"] == "Contract length" and c["fact_ids"] == [term] and c["options"][0]["label"] == "Approved by CFO"
    book.change(r.id, name="Contract length", words=r.words, approver="", no_exceptions=True, on=True)
    build(bid)
    [c] = [x for x in json.loads(bid.paths.conflicts.read_text()) if x["origin"] == "policy"]
    assert [o["label"] for o in c["options"]] == ["Follow our rule", "Ask the buyer"]
    book.delete(r.id)
    build(bid)
    assert not [x for x in json.loads(bid.paths.conflicts.read_text()) if x["origin"] == "policy"]
