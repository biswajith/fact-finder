"""The customer's instructions: what is kept of one (their words, its state, what it did, its guidance), the findings a customer
change opens, and the outline made again, which hands each instruction back to the repair agent as their words. Made-up outlines;
no model is called (the agent is scripted)."""

from __future__ import annotations

import asyncio

from draftkit import AT, GOOD, applied, asker, by_prompt, call, draft, guided, ids, instructed, placed, refreshed, refused, shifted

from fact_extractor.outline.findings import open_findings, refresh
from fact_extractor.outline.instructions import (CONTENT_OUTLINE, WHAT_AGAIN, WHAT_EDIT, answer_words, guided_before, writing_only, guidance_by_part, instruction_finding, instruction_of,
                                                 leave_for_customer, named_refs, shown_instructions, standing, withdraw)
from fact_extractor.outline.repair import repair_outline
from fact_extractor.outline.texts import REPAIR

FIELDS = ["id", "source", "words", "at", "state", "reason", "did", "guidance", "guided", "withdrawn_at"]
TO_FORM = "answer R5 in the certification form"
MOVED = "Moved 1 item(s) (R5) from S1 (Technical response) to S4 (Certification form) (the customer's words: \"answer R5 in the certification form\")"


def run(coro):
    return asyncio.run(coro)


def given(iid: str, words: str, *, did: tuple[str, ...] = (), state: str = "applied", guidance: tuple[str, ...] = (), **old: object) -> dict:
    """An instruction as an earlier outline's record keeps it (`old`: fields a record made during development may still carry)."""
    return {"id": iid, "source": "words", "words": words, "at": AT, "state": state, "reason": "", "did": list(did),
            "guidance": list(guidance), "withdrawn_at": AT if state == "withdrawn" else "", **old}


def repair_asks(model) -> list[str]:
    return [u for s, u in model.asked if s == REPAIR]


# ---- what is kept
def test_an_instruction_keeps_the_words_its_state_what_it_changed_and_what_it_guides():
    d = refreshed()
    i = instructed(d, "answer R5 in the certification form and lead pricing with the total", [
        {"tool": "move_items", "labels": ["R5"], "from": "S1", "to": "S4"}, {"tool": "set_guidance", "part": "S3"}])
    assert list(i) == FIELDS
    assert (i["id"], i["source"], i["at"], i["state"], i["reason"], i["guidance"], i["withdrawn_at"]) == ("I1", "words", AT, "applied", "", ["S3"], "")
    assert i["guided"] == ["S3 (Pricing)"]  # by title: the keys change when the outline is made again
    assert i["did"] == [MOVED.replace("answer R5 in the certification form", i["words"])]  # set_guidance and done change nothing in it


def test_an_answer_takes_the_next_id_and_its_words_are_the_question_and_the_answer():
    d = refreshed()
    k3 = ids(d)["K3"]
    d.findings[k3].update(customer=True, answer={"text": "answer R5 in the form"})
    since = len(d.changes)
    applied(d, call("move_items", k3, labels=["R5"], to="S4", **{"from": "S1"}))
    words = answer_words("Where is R5 answered?", "answer R5 in the form")
    i = instruction_of(d, k3, since=since, words=words, source="answer", at=AT)
    assert (i["id"], i["source"], i["words"]) == ("I1", "answer", 'asked "Where is R5 answered?", they answered: answer R5 in the form')
    assert d.changes[-1]["customer_words"] == "answer R5 in the form" and "found_in" not in d.changes[-1]


def test_the_words_name_the_parts_and_items_the_outline_has_a_twin_by_its_placed_label():
    info = {**draft().items_info, "G1": {"heading": "1 Intro", "text": "gate 1", "kind": "gate", "twin": "R4"}}
    info["R4"] = {**info["R4"], "twin": "G1"}
    d = refreshed(items_info=info, placements={**{k: v for k, v in draft().placements.items() if k != "R4"}, "G1": placed("S1")})
    assert named_refs("move R4 and R5 (and R99) from S1 to S4, not S9", d) == (["S1", "S4"], ["G1", "R5"])
    assert instruction_finding("I2", "move R5 to S4", d, what=WHAT_EDIT) == {
        "id": "I2", "check": "I", "parts": ["S4"], "labels": ["R5"], "evidence": "", "what": WHAT_EDIT, "state": "open", "customer": True,
        "words": "move R5 to S4"}


def test_guidance_reaches_the_part_its_groups_parts_or_every_part_and_a_merged_part_passes_it_on():
    d = refreshed(groups=[{"key": "V1", "title": "Volume 1", "parts": ["S3", "S4"]}])
    whole = instructed(d, "keep it short", [{"tool": "set_guidance", "part": "whole"}])
    one = instructed(d, "lead the extras with the go-live date", [{"tool": "set_guidance", "part": "S2"}])
    instructed(d, "stress the warranty", [{"tool": "set_guidance", "part": "V1"}])
    by = guidance_by_part(d)
    assert {k: [i["id"] for i in v] for k, v in by.items()} == {"S1": ["I1"], "S2": ["I1", "I2"], "S3": ["I1", "I3"], "S4": ["I1", "I3"]}
    instructed(d, "fold the extras into the technical response", [{"tool": "merge_parts", "keep": "S1", "drop": "S2"}])
    assert [i["id"] for i in guidance_by_part(d)["S1"]] == ["I1", "I2"]  # S2 is part of S1 now
    withdraw(one, AT)
    assert [i["id"] for i in guidance_by_part(d)["S1"]] == ["I1"] and whole["state"] == "applied"
    assert [i["id"] for i in standing(d.instructions)] == ["I1", "I3", "I4"]


def test_shown_instructions_ignore_the_guidance_of_the_parts_and_the_fields_of_older_records():
    old = given("I1", "lead pricing with the total", guidance=("S3",), calls=[{"tool": "set_guidance", "part": "S3"}], anchors={}, pins=[])
    gone = given("I2", "drop the extras", state="withdrawn")
    record = {"parts": [{"key": "S1", "guidance": []}, {"key": "S7", "guidance": ["I1"]}], "instructions": [old, gone]}
    assert shown_instructions(record) == [{"id": "I1", "words": "lead pricing with the total", "source": "words", "at": AT, "state": "applied",
                                           "reason": "", "withdrawn_at": "", "did": [], "guidance": []},
                                          {"id": "I2", "words": "drop the extras", "source": "words", "at": AT, "state": "withdrawn",
                                           "reason": "", "withdrawn_at": AT, "did": [], "guidance": []}]


# ---- findings a customer change opens
def test_a_finding_a_customer_change_opens_about_what_it_changed_is_left_with_the_customers_words():
    d = refreshed()
    d.findings["I1"] = instruction_finding("I1", "add a part for case studies after the technical response", d, what=WHAT_EDIT)
    was = [f["id"] for f in open_findings(d)]
    since = len(d.changes)
    applied(d, call("add_part", "I1", title="Case studies", kind="section", after="S1"))
    refresh(d)
    leave_for_customer(d, was, since=len(d.changes))  # only changes after this one: nothing is left
    new = {f["check"]: f for f in d.findings.values() if f["id"] not in was and f["check"] != "I"}
    assert set(new) == {"K1", "K2"} and {f["state"] for f in new.values()} == {"open"}
    leave_for_customer(d, was, since=since)
    assert {f["state"] for f in new.values()} == {"left"} and all(d.findings[i]["state"] == "open" for i in was)
    assert new["K1"]["reason"] == 'the customer\'s instruction I1 asks for this: "add a part for case studies after the technical response"'


# ---- the outline made again
def test_a_remake_hands_each_standing_instruction_back_in_order_after_the_outlines_own_findings():
    d = shifted([given("I1", TO_FORM, did=(MOVED,)), given("I2", "drop the extras", state="withdrawn"),
                 given("I3", "lead pricing with the total", guidance=("S3",), calls=[], anchors={}, pins=[])])
    refresh(d)
    k2, k3 = ids(d)["K2"], ids(d)["K3"]
    own = {"calls": [call("no_change", k2, reason="the extras are kept for later"), call("add_place", k3, labels=["R5", "R6"], to="S2")]}
    first = {"calls": [call("move_items", "I1", labels=["R5"], to="S3", **{"from": "S1"}), call("done", "I1")]}
    a, model = asker(by_prompt(repair=[own, first]))
    rep = run(repair_outline(a, d))
    own_msg, i1_msg = repair_asks(model)
    assert "| I |" not in own_msg and f"{k3} | K3 |" in own_msg
    assert f"I1 | I | {WHAT_AGAIN} | none | R5 | none\n" in i1_msg and f"{k3} | fixed" in i1_msg and "I3" not in i1_msg.split("SETTLED")[0]
    assert ("THE CUSTOMER'S WORDS (finding | what they are about | their words)\nI1 | an instruction to change the outline, given on an earlier "
            f"outline (what it did then, in that outline's keys: {MOVED}) | {TO_FORM}\n") in i1_msg
    assert "I2" not in i1_msg and "I3" not in i1_msg  # the withdrawn one is not handed back, nor the one that only guided a plan
    i1, i2, i3 = d.instructions
    assert (i1["state"], i1["reason"], i1["did"]) == ("applied", "", [d.changes[2]["did"]]) and "S3 (Certification form)" in i1["did"][0]
    assert (i2["state"], "I2" in d.findings) == ("withdrawn", False)
    assert (i3["state"], i3["reason"], i3["guidance"], i3["did"]) == ("not applied", CONTENT_OUTLINE, [], []) and guidance_by_part(d) == {}
    assert rep["turns"] == 2 and [c["finding"] for c in rep["changes"]] == [k2, k3, "I1", "I1"]


def test_the_customers_instruction_has_the_last_word_over_the_outlines_own_repair_and_a_newer_one_over_an_older():
    d = shifted([given("I1", TO_FORM), given("I2", "no: answer R5 in pricing")], placements={**shifted([]).placements, "R5": placed("S3")})
    refresh(d)
    k3 = ids(d)["K3"]
    own = {"calls": [call("move_items", k3, labels=["R5"], to="S1", buyer_words=GOOD, **{"from": "S3"})] +
           [call("no_change", f["id"]) for f in open_findings(d)]}  # the outline's own repair takes R5 out of the form
    first = {"calls": [call("move_items", "I1", labels=["R5"], to="S3", **{"from": "S1"}), call("done", "I1")]}
    second = {"calls": [call("add_place", "I2", labels=["R5"], to="S2", main=True), call("done", "I2")]}
    a, _ = asker(by_prompt(repair=[own, first, second]))
    run(repair_outline(a, d))
    assert d.placements["R5"]["main"] == "S2" and set(d.placements["R5"]["places"]) == {"S2", "S3"}
    assert [i["state"] for i in d.instructions] == ["applied", "applied"]


def test_one_the_agent_leaves_is_not_applied_with_its_reason_and_one_that_already_holds_is_applied_and_keeps_what_it_did():
    d = shifted([given("I1", "split the technical response in two"), given("I2", "mention R6 in the certification form", did=("Placed R6",))])
    refresh(d)
    own = {"calls": [call("no_change", f["id"]) for f in open_findings(d)]}
    why = "no tool can split a part; ask for a new part and say which items go into it"
    a, model = asker(by_prompt(repair=[own, {"calls": [call("no_change", "I1", reason=why)]}, {"calls": [call("done", "I2", reason="R6 is at S3")]}]))
    run(repair_outline(a, d))
    assert [(i["state"], i["reason"], i["did"]) for i in d.instructions] == [("not applied", why, []), ("applied", "", ["Placed R6"])]
    assert len(repair_asks(model)) == 3


def test_one_no_call_settles_is_not_applied_with_the_last_refusal_and_one_asked_about_says_so():
    d = shifted([given("I1", TO_FORM), given("I2", "answer R6 where the buyer says")])
    refresh(d)
    own = {"calls": [call("no_change", f["id"]) for f in open_findings(d)]}
    bad = {"calls": [call("merge_parts", "I1", keep="S1", drop="S1")]}
    ask = {"calls": [call("ask_customer", "I2", question="Where should R6 be answered?", found="R6 is named for two parts of the response.",
                          buyer_words=[GOOD], why_open="The buyer's words point both ways for this item.",
                          options=[{"text": "Answer R6 in the pricing part", "change": {"tool": "add_place", "labels": ["R6"], "to": "S2"}},
                                   {"text": "Keep the outline as it is", "change": None}])]}
    a, _ = asker(by_prompt(repair=[own, bad, bad, ask]))
    run(repair_outline(a, d))
    assert [(i["state"], i["reason"]) for i in d.instructions] == [
        ("not applied", "it could not be applied again: merge_parts: keep and drop are the same part. Send two different part keys"),
        ("not applied", "the outline asks you about it: Where should R6 be answered?")]


def test_a_remake_with_no_instruction_sends_no_customer_block_and_no_extra_call():
    d, plain = shifted([given("I1", "w", state="withdrawn")]), shifted([])
    for x in (d, plain):
        refresh(x)
    calls = {"calls": [call("no_change", f["id"]) for f in open_findings(plain)]}
    a, model = asker(by_prompt(repair=[calls]))
    b, other = asker(by_prompt(repair=[calls]))
    run(repair_outline(a, d))
    run(repair_outline(b, plain))
    assert model.asked == other.asked and len(repair_asks(model)) == 1 and "THE CUSTOMER'S WORDS" not in repair_asks(model)[0]


def test_the_findings_a_part_added_again_opens_are_left_for_the_customer():
    d = shifted([given("I1", "add a part for case studies after the technical response")])
    refresh(d)
    own = {"calls": [call("no_change", f["id"]) for f in open_findings(d)]}
    add = {"calls": [call("add_part", "I1", title="Case studies", kind="section", after="S1"), call("done", "I1")]}
    a, model = asker(by_prompt(repair=[own, add]))
    run(repair_outline(a, d))
    assert d.keys()[1] == "S5" and d.instructions[0]["state"] == "applied" and len(repair_asks(model)) == 2
    opened = [f for f in d.findings.values() if f["check"] in ("K1", "K2") and "S5" in f["parts"]]
    assert opened and all(f["state"] == "left" for f in opened)


GUIDED = "lead pricing with the total"
GUIDES_NOTHING = ('done: instruction I1 guided the plan of S3 (Pricing) on the earlier outline and guides nothing in this one; call '
                  'set_guidance on the part, group or "whole" of this outline it belongs to, then done; or call no_change with the reason it '
                  "no longer applies")


def test_a_remake_does_not_hand_back_an_instruction_that_only_guided_a_plan_it_is_kept_not_applied_for_the_content_outline():
    d = shifted([given("I1", GUIDED, guidance=("S3",), guided=["S3 (Pricing)"])])
    refresh(d)
    own = {"calls": [call("no_change", f["id"]) for f in open_findings(d)]}
    a, model = asker(by_prompt(repair=[own]))
    run(repair_outline(a, d))
    assert len(repair_asks(model)) == 1 and "I1" not in repair_asks(model)[0].split("SETTLED")[0] and "I1" not in d.findings
    (i1,) = d.instructions
    assert (i1["words"], i1["state"], i1["reason"], i1["guidance"], i1["guided"]) == (
        GUIDED, "not applied", CONTENT_OUTLINE, [], ["S3 (Pricing)"]) and guidance_by_part(d) == {}
    b, again = asker(by_prompt(repair=[own]))  # made again once more: it stays so
    run(repair_outline(b, d))
    assert d.instructions[0]["state"] == "not applied" and d.instructions[0]["reason"] == CONTENT_OUTLINE and not any("I1 | I |" in u for u in repair_asks(again))


def test_a_record_made_before_titles_were_kept_is_read_by_its_keys_and_an_instruction_that_changed_the_outline_is_handed_back():
    keys = shifted([given("I1", GUIDED, guidance=("S3",))])  # a record made before titles were kept: its keys stand in
    assert writing_only(keys.instructions[0]) and guided_before(keys.instructions[0]) == ["S3"]
    both = given("I2", "answer R5 in the form and lead pricing with the total", did=(MOVED,), guidance=("S3",), guided=["S3 (Pricing)"])
    assert not writing_only(both)  # it changed the outline: the agent applies it again, and the guidance is dropped
    d = shifted([both])
    refresh(d)
    own = {"calls": [call("no_change", f["id"]) for f in open_findings(d)]}
    again = {"calls": [call("move_items", "I2", labels=["R5"], to="S3", **{"from": "S1"}), call("done", "I2")]}
    a, model = asker(by_prompt(repair=[own, again]))
    run(repair_outline(a, d))
    shown = repair_asks(model)[1]
    assert "the plan it guided then" not in shown and f"I2 | I | {WHAT_AGAIN} | none | R5 | none\n" in shown
    assert d.instructions[0]["state"] == "applied" and d.instructions[0]["guidance"] == []


def test_done_is_refused_for_a_kept_instruction_that_guided_a_plan_and_guides_nothing_in_the_kept_guidance_code():
    d = shifted([])
    refresh(d)
    d.findings["I1"] = {**instruction_finding("I1", GUIDED, d, what=WHAT_AGAIN), "again": True, "earlier": [], "guided_before": ["S3 (Pricing)"]}
    assert refused(d, call("done", "I1", reason="it already holds")) == GUIDES_NOTHING
    guided(d, "I1", "S2")
    assert applied(d, call("done", "I1")).startswith("Carried out the customer's instruction I1")
