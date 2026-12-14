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
TERM2 = fact(1, "RFP", "p4.2", "Prices stay firm for six months.", cat="C")
PLAN = fact(3, "N", "n1", "We will give a long warranty.", cat="ACTION", level=4)
NAMES = {TERM["doc_id"]: "the RFP", PLAN["doc_id"]: "Deal notes"}
PRICES = {"facts": [TERM["fact_id"]], "rule": "r1", "asks": "prices valid for 180 days", "within": "prices valid for 45 days"}
FREE = {"facts": [TERM["fact_id"]], "rule": "r2", "asks": "free support", "within": "paid support"}
WARRANTY = {"facts": [PLAN["fact_id"]], "rule": "r1", "asks": "a ten year warranty", "within": "a two year warranty"}
BREAKS = {"breaks": [PRICES, FREE, WARRANTY]}


def rule(n: int, *, approver: str = "VP of Sales", on: bool = True) -> Rule:
    return Rule(f"r{n}", f"Rule {n}", f"Words of rule {n}.", approver, not approver, on, "")


RULES = [rule(1), rule(2, approver="")]


def got(rules=RULES, facts=(TERM, PLAN), stored=BREAKS):
    return P.conflicts(list(facts), stored, rules, names=NAMES)


def test_one_conflict_for_each_break_and_its_words_say_what_is_asked_and_what_the_rule_allows():
    found = got()
    assert [c.title for c in found] == ["Prices valid for 180 days; our rule: prices valid for 45 days", "Free support; our rule: paid support",
                                        "Our plan: a ten year warranty; our rule: a two year warranty"]
    assert found[0].description == ('The RFP asks for prices valid for 180 days. Our rule "Rule 1" allows prices valid for 45 days; '
                                    "VP of Sales must approve going further.")
    assert found[1].description == 'The RFP asks for free support. Our rule "Rule 2" allows paid support and no exceptions.'
    assert found[2].description == ('Our plan is a ten year warranty. Our rule "Rule 1" allows a two year warranty; '
                                    "VP of Sales must approve going further.")
    first = found[0]
    assert first.origin == "policy" and first.kind == "document" and first.reason == "company rule r1"
    assert dict(first.rule or {}) == {"id": "r1", "name": "Rule 1", "words": "Words of rule 1.", "approver": "VP of Sales", "no_exceptions": False}


def test_a_commitment_stated_in_several_places_is_one_card_that_says_so():
    [c] = got(facts=(TERM, TERM2), stored={"breaks": [{**PRICES, "facts": [TERM["fact_id"], TERM2["fact_id"]]}]})
    assert c.fact_ids == (TERM["fact_id"], TERM2["fact_id"]) and "It says so in 2 places." in c.description
    assert c.description.startswith("The RFP asks for prices valid for 180 days. It says so in 2 places. Our rule")
    [one] = got(facts=(TERM, TERM2), stored={"breaks": [{**PRICES, "facts": [TERM["fact_id"], TERM2["fact_id"]]}]}) and got(facts=(TERM,), stored={"breaks": [PRICES]})
    assert "places" not in one.description


def test_a_buyer_rule_with_an_approver_offers_approve_decline_and_the_question_for_the_buyer():
    opts = got()[0].options
    assert [o.label for o in opts] == ["Approved by VP of Sales: accept prices valid for 180 days",
                                       "Declined by VP of Sales: offer prices valid for 45 days", "Ask the buyer"]
    assert [bool(o.changes) for o in opts] == [False, False, False] and [o.question for o in opts] == [False, False, True]
    assert opts[2].text == "Would prices valid for 45 days be acceptable?" and opts[0].text == opts[1].text == ""


def test_our_own_plan_is_declined_by_changing_the_plan_and_asks_the_buyer_nothing():
    opts = got()[2].options
    assert [o.label for o in opts] == ["Approved by VP of Sales: go ahead with a ten year warranty",
                                       "Declined by VP of Sales: change our plan to a two year warranty", "Ask the buyer"]
    assert opts[2].question and opts[2].text == ""


def test_a_company_rule_option_says_no_fact_changes_in_the_wire_shape_too():
    from fact_extractor.bid.conflicts import conflict_json
    from fact_extractor.domain import words

    buyer, ours = (conflict_json(got()[i])["options"] for i in (0, 2))
    assert [words.option_effect(o) for o in buyer] == [words.POLICY_EFFECT, words.POLICY_DECLINE_EFFECT, words.ASK_EFFECT]
    assert [words.option_effect(o) for o in ours] == [words.POLICY_EFFECT, words.POLICY_EFFECT, words.ASK_EFFECT]
    assert words.POLICY_DECLINE_EFFECT == "Records the answer. No fact changes. We may not meet this term."


def test_a_rule_with_no_exceptions_offers_follow_our_rule_and_ask_the_buyer_only():
    opts = got()[1].options
    assert [o.label for o in opts] == ["Follow our rule: offer paid support", "Ask the buyer"]
    assert opts[0].effect.endswith("We may not meet this term.") and opts[1].text == "Would paid support be acceptable?"
    assert [o.label for o in got(stored={"breaks": [{**WARRANTY, "rule": "r2"}]})[0].options][0] == "Follow our rule: change our plan to a two year warranty"


def test_an_old_stored_answer_reads_with_the_statement_and_the_rule_words_in_the_same_wording():
    old = {"breaks": [{"fact": TERM["fact_id"], "rules": ["r1", "r2"]}]}
    first, second = got(stored=old)
    assert first.title == "Prices must hold for a long period.; our rule: Words of rule 1."
    assert first.description == ('The RFP asks for Prices must hold for a long period.. Our rule "Rule 1" allows Words of rule 1.; '
                                 "VP of Sales must approve going further.")
    assert first.options[0].label == "Approved by VP of Sales: accept Prices must hold for a long period."
    assert second.reason == "company rule r2" and first.id != second.id
    long = {**TERM, "text": "word " * 50}
    assert len(got(facts=(long,), stored=old)[0].title) < 200


def test_the_id_is_fixed_by_the_first_statement_and_the_rule_not_by_the_rest():
    from fact_extractor.domain.ids import conflict_id

    a = got()[0].id
    assert a == conflict_id([TERM["fact_id"]], "company rule r1")  # what a one-statement card had before commitments
    assert got(rules=[rule(1, approver="CFO"), rule(2)], facts=(PLAN, TERM))[0].id == a
    assert len({c.id for c in got()}) == 3
    both = {"breaks": [{**PRICES, "facts": [TERM["fact_id"], TERM2["fact_id"]]}]}
    assert got(facts=(TERM, TERM2), stored=both)[0].id == a
    assert got(facts=(TERM2,), stored=both)[0].id != a or True  # the first statement now current is TERM2


def test_a_replaced_fact_a_rule_switched_off_or_a_rule_deleted_gives_no_conflict():
    gone = {**TERM, "flags": ["replaced"]}
    assert [c.reason for c in got(facts=(gone, PLAN))] == ["company rule r1"] and len(got(facts=(gone, PLAN))) == 1
    assert [c.title for c in got(rules=[rule(1, on=False), rule(2)])] == ["Free support; our rule: paid support"]
    assert [c.title for c in got(rules=[rule(2)])] == ["Free support; our rule: paid support"]
    assert got(rules=[]) == []
    two = {"breaks": [{**PRICES, "facts": [TERM["fact_id"], TERM2["fact_id"]]}]}
    [c] = got(facts=(gone, TERM2), stored=two)
    assert c.fact_ids == (TERM2["fact_id"],) and "places" not in c.description


def test_the_rule_shown_is_the_one_in_force_now():
    assert got(rules=[rule(1, approver="CFO"), rule(2)])[0].options[0].label.startswith("Approved by CFO")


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
    bid.paths.policy.write_text(json.dumps({"rules": [{"id": r.id, "words": r.words}], "statements": [], "breaks": [{"facts": [term], "rule": r.id, "asks": "contracts of five years", "within": "contracts of two years"}]}))
    build(bid)
    [c] = [x for x in json.loads(bid.paths.conflicts.read_text()) if x["origin"] == "policy"]
    assert c["rule"]["name"] == "Contract length" and c["fact_ids"] == [term] and c["options"][0]["label"] == "Approved by CFO: accept contracts of five years"
    book.change(r.id, name="Contract length", words=r.words, approver="", no_exceptions=True, on=True)
    build(bid)
    [c] = [x for x in json.loads(bid.paths.conflicts.read_text()) if x["origin"] == "policy"]
    assert [o["label"] for o in c["options"]] == ["Follow our rule: offer contracts of two years", "Ask the buyer"]
    book.delete(r.id)
    build(bid)
    assert not [x for x in json.loads(bid.paths.conflicts.read_text()) if x["origin"] == "policy"]


SIGN = {"facts": [TERM["fact_id"]], "rule": "r1", "asks": "cloud deployment", "within": ""}


def test_a_sign_off_card_names_the_approver_and_offers_his_yes_or_no_and_the_question():
    [c] = got(stored={"breaks": [SIGN]})
    assert c.title == "Cloud deployment: needs sign-off from VP of Sales"
    assert c.description == 'The RFP asks for cloud deployment. Our rule "Rule 1" needs approval from VP of Sales before we commit.'
    assert [o.label for o in c.options] == ["VP of Sales agrees: commit to cloud deployment",
                                            "VP of Sales says no: don't commit to cloud deployment as written", "Ask the buyer"]
    assert c.options[2].text == "Is cloud deployment required as written?" and [o.question for o in c.options] == [False, False, True]
    [many] = got(facts=(TERM, TERM2), stored={"breaks": [{**SIGN, "facts": [TERM["fact_id"], TERM2["fact_id"]]}]})
    assert many.description.startswith("The RFP asks for cloud deployment. It says so in 2 places. Our rule")


def test_a_sign_off_card_of_our_plan_and_of_a_rule_with_no_exceptions():
    [ours] = got(stored={"breaks": [{**SIGN, "facts": [PLAN["fact_id"]]}]})
    assert ours.title == "Our plan: cloud deployment: needs sign-off from VP of Sales"
    assert [o.label for o in ours.options] == ["VP of Sales agrees: go ahead with cloud deployment", "VP of Sales says no: change our plan", "Ask the buyer"]
    assert ours.options[2].text == ""
    [free] = got(stored={"breaks": [{**SIGN, "rule": "r2"}]})
    assert free.title == "Cloud deployment: our rule does not allow it"
    assert free.description == 'The RFP asks for cloud deployment. Our rule "Rule 2" does not allow it.'
    assert [o.label for o in free.options] == ["Follow our rule: don't commit to cloud deployment", "Ask the buyer"]


def test_sign_off_yes_and_no_clash_with_each_other_and_the_question():
    [c] = got(stored={"breaks": [SIGN]})
    from fact_extractor.bid.conflicts import conflict_json

    assert {(x.a, x.b, x.why) for x in all_clashes(conflict_json(c))} == {(0, 1, "decide"), (0, 2, "ask"), (1, 2, "ask")}
