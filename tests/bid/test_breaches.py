"""RULES (bid/breaches.py): our plans against the buyer's rules, whichever document came first (DECISIONS 7.32)."""

import json
import re

from bidkit import FAST, fact, label_handler, new_bid, pdf, put, read
from conftest import ScriptedClient, task_name

from fact_extractor.bid import breaches as B
from fact_extractor.bid import process
from fact_extractor.bid.build import build
from fact_extractor.domain.ids import conflict_id, relation_id
from fact_extractor.ledger import Ledger
from fact_extractor.llm import CallFailed

RULE = fact(3, "RFP", "p2.1", "Contact only the procurement officer about this solicitation.", cat="X")
GATE = fact(3, "RFP", "p2.2", "Bidders must hold an active state licence.", cat="G")
OTHER = fact(3, "RFP", "p2.3", "Proposals are due on 2026-09-01.", cat="D")
SAID = fact(1, "CALL", "t4", "Only the officer may be contacted.", cat="X", level=2)
PLAN = fact(2, "N", "n1", "Email their finance lead our price list this week.", cat="ACTION", level=4)
OURS = fact(1, "CALL", "t7", "We will send the licence copy with the proposal.", cat="S", level=3)
FACTS = [SAID, OURS, PLAN, RULE, GATE, OTHER]


def answering(lines: str, seen: list[str] | None = None):
    def handler(req):
        if task_name(req) != "RULES":
            return "END|0\n"
        if seen is not None:
            seen.append(req.task)
        return lines
    return handler


def test_plans_are_our_side_and_rules_are_the_buyers_gates_and_rules_of_conduct():
    gone = {**PLAN, "fact_id": "f_old", "flags": ["replaced"]}
    assert [f["fact_id"] for f in B.plans([*FACTS, gone])] == [OURS["fact_id"], PLAN["fact_id"]]
    assert [f["fact_id"] for f in B.rules(FACTS)] == [SAID["fact_id"], RULE["fact_id"], GATE["fact_id"]]
    task = B.rules_task(B.plans(FACTS), B.rules(FACTS))
    assert "R2|d3 p.1|Contact only the procurement officer" in task and "P2|d2 p.1|Email their finance lead" in task


def test_an_example_is_never_a_rule():
    sample = fact(3, "RFP", "p2.4", "For example, a licence numbered SL-0001 issued last year.", cat="G", flags=["example"])
    assert [f["fact_id"] for f in B.rules([*FACTS, sample])] == [SAID["fact_id"], RULE["fact_id"], GATE["fact_id"]]


def test_the_answer_is_read_as_plan_and_rule_numbers_and_nothing_else():
    answer = "P2|R1,R2\nP2|R3\nP1|R9\nP3|R1\nP1|R3, R3\nsomething else\nEND|3"
    assert B.parse_breaks(answer, plan_count=2, rule_count=3) == [(1, [3]), (2, [1, 2])]


async def test_a_plan_is_checked_against_a_rule_of_a_later_document_and_asked_once():
    seen: list[str] = []
    got = await B.check_rules(FACTS, ScriptedClient(answering("P2|R2\nEND|1\n", seen)), cfg=FAST)
    assert got["breaks"] == [{"plan": PLAN["fact_id"], "rules": [RULE["fact_id"]]}] and got["asked"] and len(seen) == 1
    assert got["prompt"] == B.rules_prompt()
    again = await B.check_rules(FACTS, ScriptedClient(answering("P1|R1\nEND|1\n", seen)), stored=got, cfg=FAST)
    assert again["breaks"] == got["breaks"] and not again["asked"] and len(seen) == 1  # same plans and rules: not asked
    assert again["prompt"] == got["prompt"]  # a kept answer keeps the wording it was given with
    old = {k: v for k, v in got.items() if k != "prompt"}  # stored before wordings were recorded
    assert "prompt" not in await B.check_rules(FACTS, None, stored=old)
    asked = await B.check_rules(FACTS, ScriptedClient(answering("P2|R2\nEND|1\n", seen)), stored=old, cfg=FAST)
    assert asked["asked"] and len(seen) == 2 and asked["prompt"] == B.rules_prompt()  # no wording recorded: out of date
    seen.pop()
    more = [*FACTS, fact(4, "ADD", "p1.1", "No gifts to buyer staff.", cat="X")]
    changed = await B.check_rules(more, ScriptedClient(answering("P2|R2,R4\nEND|1\n", seen)), stored=got, cfg=FAST)
    assert changed["asked"] and len(seen) == 2 and len(changed["breaks"][0]["rules"]) == 2


async def test_a_failed_call_keeps_the_stored_answer_and_no_client_asks_nothing():
    got = await B.check_rules(FACTS, ScriptedClient(answering("P2|R2\nEND|1\n")), cfg=FAST)
    more = [*FACTS, fact(4, "ADD", "p1.1", "No gifts to buyer staff.", cat="X")]
    failed = await B.check_rules(more, ScriptedClient(lambda r: CallFailed("down")), stored=got, cfg=FAST)
    assert failed["breaks"] == got["breaks"] and failed["rules"] == got["rules"] and not failed["asked"]  # asked next time
    assert failed["prompt"] == got["prompt"]
    assert (await B.check_rules(more, None, stored=got))["breaks"] == got["breaks"]
    assert (await B.check_rules([PLAN, OTHER], None))["breaks"] == []  # no rule: nothing to ask


def test_a_breach_is_the_ladders_conflict_so_one_relate_also_found_shows_once():
    stored = {"breaks": [{"plan": PLAN["fact_id"], "rules": [RULE["fact_id"], "f_gone"]}]}
    [c] = B.conflicts(FACTS, stored, {"N": "Deal notes", "RFP": "RFP"})
    assert c.id == conflict_id([RULE["fact_id"], PLAN["fact_id"]], "breaks a rule") and c.origin == "ladder"
    assert c.title.startswith('Deal notes plan "Email their finance lead our price list this week." breaks a rule of RFP: Contact only')
    follow, _no, ask = c.options
    assert [ch["fact_id"] for ch in follow.changes] == [PLAN["fact_id"]] and ask.question
    done = {**PLAN, "flags": ["replaced"]}  # the user followed the rule: the plan is replaced, the conflict is not raised again
    assert B.conflicts([done, RULE], stored, {}) == []
    # the user rejected the breach (the DISAGREES relation of the two units): it is not raised again
    rid = relation_id(("N", "n1"), "DISAGREES", ("RFP", "p2.1"))
    assert B.conflicts(FACTS, stored, {}, rejected={rid}) == []
    assert len(B.conflicts(FACTS, stored, {}, rejected={relation_id(("N", "n1"), "DISAGREES", ("RFP", "p2.2"))})) == 1


NOTES = b"# Deal notes\n\n- Email their finance lead our price list this week.\n"


async def test_reading_a_bid_finds_a_plan_in_earlier_notes_that_breaks_a_later_rfp_rule(tmp_path):
    bid = new_bid(tmp_path)
    notes = put(bid, NOTES, "deal.md", playbook="deal-notes", issue_date="2026-07-01")
    rfp = put(bid, pdf("2. Contact", "Contact only the procurement officer about this solicitation."), "RFP-1.pdf", issue_date="2026-07-20")
    labels = label_handler({"Email": "ACTION", "Contact only": "X"})

    def handler(req):
        if task_name(req) != "RULES":
            return labels(req)
        p = re.search(r"^P(\d+)\|.*Email their finance lead", req.task, re.M)
        r = re.search(r"^R(\d+)\|.*Contact only", req.task, re.M)
        return f"P{p.group(1)}|R{r.group(1)}\nEND|1\n"

    client = ScriptedClient(handler)
    for no in (notes.no, rfp.no):
        await read(bid, no, client)
    await process.settle(bid, client, None)
    [c] = [c for c in json.loads(bid.paths.conflicts.read_text()) if c["reason"] == "breaks a rule"]
    assert c["title"].startswith('Deal notes plan "Email their finance lead') and "Contact only the procurement officer" in c["title"]
    assert json.loads(bid.paths.breaches.read_text())["asked"]


async def test_a_breach_the_user_rejected_does_not_come_back_from_either_finder(tmp_path):
    bid = new_bid(tmp_path)
    rfp = put(bid, pdf("2. Contact", "Contact only the procurement officer about this solicitation."), "RFP-1.pdf", issue_date="2026-07-01")
    notes = put(bid, NOTES, "deal.md", playbook="deal-notes", issue_date="2026-07-20")
    labels = label_handler({"Email": "ACTION", "Contact only": "X"})

    def handler(req):
        task = task_name(req)
        if task == "RELATE":  # RELATE finds the breach: the plan's unit breaks the rule it was shown as an earlier one
            rows = re.findall(r"^\[(d\d+:[^\]]+)\] (.*)$", req.task, re.M)
            rule = re.search(r"> \[(d\d+:[^\]]+)\]", req.task)
            lines = [f"{t}|NONE|" + (f"\n{t}|BREAKS|{rule[1]}" if "Email" in said and rule else "") for t, said in rows]
            return "\n".join(lines) + f"\nEND|{len(rows)}\n"
        if task != "RULES":
            return labels(req)
        p = re.search(r"^P(\d+)\|.*Email their finance lead", req.task, re.M)
        r = re.search(r"^R(\d+)\|.*Contact only", req.task, re.M)
        return f"P{p.group(1)}|R{r.group(1)}\nEND|1\n"

    client = ScriptedClient(handler)
    for no in (rfp.no, notes.no):
        await read(bid, no, client)
    await process.settle(bid, client, None)
    def breaches():  # noqa: ANN202
        return [c for c in json.loads(bid.paths.conflicts.read_text()) if c["reason"] == "breaks a rule"]

    [c] = breaches()  # both finders found it: it shows once
    assert json.loads(bid.paths.breaches.read_text())["breaks"]
    ws = Ledger(bid)
    plan = next(f for f in ws.state().facts if f["fact_id"] in c["fact_ids"] and f["category"] == "ACTION")
    [rel] = [r for r in plan["relations"] if r["kind"] == "DISAGREES"]
    ws.reject_relation(rel["id"])
    build(bid)
    assert breaches() == []  # neither RELATE's line nor the stored RULES answer raises it again


async def test_a_stored_answer_given_with_another_wording_is_asked_again_and_a_current_one_is_not():
    seen: list[str] = []
    got = await B.check_rules(FACTS, ScriptedClient(answering("P2|R2\nEND|1\n", seen)), cfg=FAST)
    stale = {**got, "prompt": "p_another_wording"}  # same plans and rules, other wording
    again = await B.check_rules(FACTS, ScriptedClient(answering("END|0\n", seen)), stored=stale, cfg=FAST)
    assert again["asked"] and again["breaks"] == [] and again["prompt"] == B.rules_prompt() and len(seen) == 2
    kept = await B.check_rules(FACTS, ScriptedClient(answering("P1|R1\nEND|1\n", seen)), stored=got, cfg=FAST)
    assert not kept["asked"] and kept["breaks"] == got["breaks"] and len(seen) == 2


async def test_with_no_client_a_stored_answer_of_an_old_wording_stays_as_it_is():
    got = await B.check_rules(FACTS, ScriptedClient(answering("P2|R2\nEND|1\n")), cfg=FAST)
    stale = {**got, "prompt": "p_another_wording"}
    kept = await B.check_rules(FACTS, None, stored=stale)
    assert kept == {**stale, "asked": False}


async def test_no_plan_or_no_rule_is_not_asked_on_every_build_whatever_the_wording():
    seen: list[str] = []
    first = await B.check_rules([PLAN, OTHER], ScriptedClient(answering("END|0\n", seen)), cfg=FAST)
    again = await B.check_rules([PLAN, OTHER], ScriptedClient(answering("END|0\n", seen)), stored=first, cfg=FAST)
    assert not first["asked"] and not again["asked"] and not seen and again["breaks"] == []
