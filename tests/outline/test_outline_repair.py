"""The check and repair stage: what the reviewers and the agent are shown, the model review's findings and what is dropped, and the loop."""

from __future__ import annotations

import asyncio

from draftkit import PRICE_SHEET, asker, by_prompt, call, draft, ids, part, refreshed

from fact_extractor.outline.draft import REPAIR_TURNS
from fact_extractor.outline.findings import open_findings
from fact_extractor.outline.repair import message, repair_outline, review, review_all_input, review_part_input
from fact_extractor.outline.texts import P_REPAIR, P_REVIEW, REPAIR, REVIEW_ALL, REVIEW_PART

GOOD = "Pricing is set out in Section 4"


def run(coro):
    return asyncio.run(coro)


def test_the_repair_message_shows_the_parts_findings_items_headings_and_the_last_results():
    d = refreshed(groups=[{"key": "V1", "title": "Volume 1", "parts": ["S3", "S4"]}])
    assert message(d, 1, []) == "\n".join([
        "TURN 1 OF 6", "",
        "THE PARTS, in order (key | title | kind | buyer's or proposed | items placed | returned as | the buyer's words)",
        "S1 | Technical response | section | buyer's | 6 | none | Answer the scope",
        "S2 | Extras | section | proposed | 0 | none | none",
        f"S3 | Pricing | section | buyer's | 0 | {PRICE_SHEET} | see Section 4 for the scope of work",
        "S4 | Certification form | form | buyer's | 1 | none | complete the form", "",
        "GROUPS (key | title | parts in it)", "V1 | Volume 1 | S3, S4", "",
        "FILES PARTS ARE RETURNED AS (name | parts | why)", f"{PRICE_SHEET} | S3 | price goes in the sheet", "",
        "OPEN FINDINGS (id | check | what | parts | items | the buyer's words it rests on)",
        f"{ids(d)['K2']} | K2 | S2 (Extras) is a proposed part with no item placed at it | S2 | none | none",
        f"{ids(d)['K3']} | K3 | the buyer's words for S3 (Pricing) point to Section 4, but 2 item(s) from that section sit elsewhere "
        "(S1 (Technical response): 2, S4 (Certification form): 1) | S3 | R5, R6 | Section 4", "",
        "ITEMS NAMED IN THE FINDINGS (label | every place it sits now | the heading it comes from | text | compliance matrix says)",
        "R5 | S1 Technical response | 4.2 Scope | item 5 | nothing",
        "R6 | S1 Technical response; S4 Certification form | 4.2 Scope | item 6 | nothing", "",
        "HEADINGS OF THE BUYER'S DOCUMENTS (ref | title)", "H1 | Intro", "",
        "RESULTS OF YOUR LAST TURN", "(none: this is your first turn)", "",
        "SETTLED FINDINGS (id | state)", "(none)"])


def test_the_repair_message_with_results_settled_findings_and_nothing_open_or_grouped():
    d = refreshed()
    d.findings[ids(d)["K2"]]["state"] = "left"
    m = message(d, 2, ["call 1 no_change applied: Left it"])
    assert "GROUPS" not in m and m.split("RESULTS OF YOUR LAST TURN\n")[1].startswith("call 1 no_change applied: Left it\n")
    assert m.endswith(f"SETTLED FINDINGS (id | state)\n{ids(d)['K2']} | left")
    empty = refreshed(parts=[draft().parts[0]], returned_as=[], placements={}, items_info={})
    assert "OPEN FINDINGS (id | check | what | parts | items | the buyer's words it rests on)\n(none)\n\nITEMS NAMED IN THE FINDINGS" in message(empty, 1, [])
    assert "ITEMS NAMED IN THE FINDINGS (label | every place it sits now | the heading it comes from | text | compliance matrix says)\n(none)" in message(empty, 1, [])


def test_the_repair_message_cuts_the_items_named_at_the_limit():
    many = {f"R{i}": {"places": ["S1"], "status": "", "reason": ""} for i in range(1, 156)}
    info = {lab: {"heading": "4 X", "text": "t", "kind": "requirement"} for lab in many}
    d = refreshed(placements=many, items_info=info)
    d.parts[2]["buyer_words"] = "see Section 4"
    m = message(d, 1, [])
    assert "... and 5 more items named in the findings, not shown" in m and "R150 |" in m and "R151 |" not in m


def test_the_all_parts_reviewer_reads_every_part_and_the_part_reviewer_its_items_and_the_other_parts():
    d = refreshed()
    assert review_all_input(d) == "\n".join([
        "THE PARTS, in order (key | title | kind | buyer's or proposed | returned as | the buyer's words)",
        "S1 | Technical response | section | buyer's | none | Answer the scope", "S2 | Extras | section | proposed | none | none",
        f"S3 | Pricing | section | buyer's | {PRICE_SHEET} | see Section 4 for the scope of work",
        "S4 | Certification form | form | buyer's | none | complete the form"])
    text = review_part_input(d, d.part("S4"))
    assert text == "\n".join([
        "THE PART", "S4 | Certification form | form | buyer's", "RETURNED AS: none", "THE BUYER'S WORDS FOR IT: complete the form", "",
        "ITEMS PLACED IN IT (label | kind | the heading it comes from | text | compliance matrix says | sits now at)",
        "R6 | requirement | 4.2 Scope | item 6 | compliance matrix says: nothing | sits now at: S1 Technical response; S4 Certification form", "",
        "THE OTHER PARTS (key | title | kind | the buyer's words)", "S1 | Technical response | section | Answer the scope",
        "S2 | Extras | section | none", "S3 | Pricing | section | see Section 4 for the scope of work"])


def test_the_part_reviewer_is_not_shown_criteria_as_items():
    d = refreshed(placements={**draft().placements, "C1": {"places": ["S1"], "status": "", "reason": ""}},
                  items_info={**draft().items_info, "C1": {"heading": "", "text": "a criterion", "kind": "criterion"}})
    text = review_part_input(d, d.part("S1"))
    assert "C1 |" not in text and "R1 |" in text


def test_the_review_asks_once_for_all_parts_and_once_for_each_part_that_has_items():
    d = refreshed()
    a, model = asker(by_prompt())
    assert run(review(a, d)) == [] and d.findings.keys() == refreshed().findings.keys()
    systems = [s for s, _ in model.asked]
    assert systems.count(REVIEW_ALL) == 1 and systems.count(REVIEW_PART) == 2  # S1 and S4 hold items; S2 and S3 do not
    assert a.calls["4b-review"] == 3
    assert [r.purpose for r in model.requests] == [] and a.faults == []


def test_the_review_turns_valid_entries_into_findings():
    d = refreshed(parts=[*draft().parts, part("S5", "Pricing sheet", "attachment", False, ["P5"])])
    v1 = {"same": [{"parts": ["S3", "S5"], "why": "named twice", "certain": False}],
          "file_of": [{"file": "S4", "parts": ["S3"], "why": "the form is how it is answered"}]}
    s1 = {"findings": [
        {"label": "R1", "action": "add", "to": "S3", "why": "also answered there", "buyer_words": GOOD},
        {"label": "R2", "action": "add", "to": "S3", "why": "same", "buyer_words": GOOD},
        {"label": "R1", "action": "add", "to": "S3", "why": "again", "buyer_words": GOOD},  # the same label twice: kept once
        {"label": "R6", "action": "remove", "to": "", "why": "not here", "buyer_words": GOOD},  # it has another place
        {"label": "R3", "action": "remove", "to": "S3", "why": "belongs there", "buyer_words": GOOD}]}
    a, _ = asker(by_prompt(v1, {"S1": s1}))
    assert run(review(a, d)) == []
    found = [d.findings[i] for i in d.model_ids]
    assert [f["check"] for f in found] == ["M1", "M2", "M3", "M4", "M4"] and all(f["state"] == "open" for f in found)
    m1, m2, m3, m4a, m4b = found
    assert m1["parts"] == ["S3", "S5"] and m1["what"] == "S3 (Pricing) and S5 (Pricing sheet) look like the same thing (not certain)"
    assert m1["evidence"] == "named twice" and m1["labels"] == []
    assert m2["parts"] == ["S4", "S3"] and m2["evidence"] == "the form is how it is answered"
    assert m2["what"] == "S4 (Certification form) looks like the file that answers S3, so it should not be a part of its own"
    assert m3["parts"] == ["S1", "S3"] and m3["labels"] == ["R1", "R2"]
    assert m3["what"] == "2 item(s) at S1 (Technical response) are also answered at S3 (Pricing), where they do not sit: place them there as well"
    assert m3["evidence"] == f'R1: "{GOOD}" (also answered there) R2: "{GOOD}" (same)'
    assert m3["quotes"] == {"R1": {"buyer_words": GOOD, "found_in": "d1:u2"}, "R2": {"buyer_words": GOOD, "found_in": "d1:u2"}}
    assert (m4a["parts"], m4a["labels"]) == (["S1"], ["R6"]) and (m4b["parts"], m4b["labels"]) == (["S1", "S3"], ["R3"])
    assert m4a["what"] == "1 item(s) at S1 (Technical response) do not belong there by the buyer's words"
    assert m4b["what"] == "1 item(s) at S1 (Technical response) do not belong there by the buyer's words (they belong at S3 (Pricing))"


def test_every_entry_of_the_all_parts_review_that_is_not_valid_is_dropped_with_its_reason():
    d = refreshed(parts=[*draft().parts, part("S5", "Pricing sheet", "attachment", False, ["P5"])])
    v1 = {"same": [{"parts": ["S3", "S3"]}, {"parts": ["S3"]}, {"parts": ["S3", "S99"]}, "junk"],
          "file_of": [{"file": "S4", "parts": ["S4"]}, {"file": "S9", "parts": ["S3"]}, {"file": "S4", "parts": []}, {"file": "S4", "parts": ["S3", 4]}, 7]}
    a, _ = asker(by_prompt(v1))
    dropped = run(review(a, d))
    assert [(x["check"], x["why"]) for x in dropped] == [("M1", "not two different part keys that exist")] * 4 + [
        ("M2", "file or parts is not an existing part key")] * 5
    assert dropped[3]["entry"] == "junk" and [i for i in d.model_ids] == []


def test_every_reason_an_entry_of_the_part_review_is_dropped():
    d = refreshed(placements={**draft().placements, "R7": {"places": ["whole"], "status": "", "reason": ""},
                              "R8": {"places": ["S1", "S3"], "status": "", "reason": ""}, "R9": {"places": ["S1", "whole"], "status": "", "reason": ""},
                              "C1": {"places": ["S1"], "status": "", "reason": ""}},
                  items_info={**draft().items_info, "C1": {"heading": "", "text": "c", "kind": "criterion"}})
    missing = "buyer_words is missing: copy the buyer's exact words from one line of the buyer's documents"
    cases = [
        ({"label": 5, "action": "add", "to": "S3"}, "M3", "label, action or to is missing or is not text"),
        ({"label": "R1", "action": "move", "to": "S3"}, "M4", "action 'move' is not add or remove"),
        ({"label": "R404", "action": "add", "to": "S3"}, "M3", "R404 is not an item"),
        ({"label": "C1", "action": "add", "to": "S3"}, "M3", "C1 is a scoring criterion, not an item to move"),
        ({"label": "R7", "action": "add", "to": "S3"}, "M3", "R7 is not placed at S1"),
        ({"label": "R1", "action": "add", "to": "S1"}, "M3", "to is the part itself"),
        ({"label": "R1", "action": "add", "to": "S99"}, "M3", "S99 is not an existing part to add the item to"),
        ({"label": "R1", "action": "add"}, "M3", "to is not an existing part to add the item to"),
        ({"label": "R1", "action": "add", "to": None}, "M3", "to is not an existing part to add the item to"),
        ({"label": "R8", "action": "add", "to": "S3"}, "M3", "R8 already sits at S3"),
        ({"label": "R9", "action": "add", "to": "S3"}, "M3", "R9 sits at the whole response, which stands alone"),
        ({"label": "R1", "action": "remove", "to": "S99", "buyer_words": GOOD}, "M4", "S99 is not an existing part"),
        ({"label": "R1", "action": "remove", "to": ""}, "M4", "R1 has no other place, so it cannot be taken out without saying where it goes"),
        ({"label": "R1", "action": "remove", "to": "S3", "buyer_words": "nothing like this anywhere"}, "M4",
         'buyer_words "nothing like this anywhere…" is not in the buyer\'s documents: copy the words exactly from one line'),
        ({"label": "R1", "action": "remove", "to": "S3"}, "M4", missing),
        ({"label": "R1", "action": "add", "to": "S3", "buyer_words": ""}, "M3", missing),
        ({"label": "R1", "action": "add", "to": 3}, "M3", "label, action or to is missing or is not text"),
        ("text", "M4", "label, action or to is missing or is not text")]
    a, _ = asker(by_prompt(None, {"S1": {"findings": [c[0] for c in cases]}, "S4": {"findings": "not a list"}}))
    dropped = run(review(a, d))
    assert [(x["entry"], x["check"], x["why"]) for x in dropped] == cases
    assert {x["part"] for x in dropped} == {"S1"} and d.model_ids == []


# ---- the loop
def settle_turn(d):
    """The one repair turn that settles K2 by leaving it and K3 by adding the places."""
    i = ids(d)
    return {"calls": [call("no_change", i["K2"], reason="the part is wanted"), call("add_place", i["K3"], labels=["R5", "R6"], to="S3")]}


def test_the_loop_checks_then_repairs_and_reports_what_it_did():
    d = draft(groups=[{"key": "V1", "title": "Volume 1", "parts": ["S3", "S4"]}])
    probe = refreshed(groups=[{"key": "V1", "title": "Volume 1", "parts": ["S3", "S4"]}])
    a, model = asker(by_prompt(repair=[settle_turn(probe)]))
    said: list[str] = []
    a.progress = said.append
    out = run(repair_outline(a, d))
    assert said == ["Checking the outline", "Fixing what the check found (turn 1 of 6)"]
    assert [s for s, _ in model.asked] == [REVIEW_ALL, REVIEW_PART, REVIEW_PART, REPAIR] and a.faults == []
    assert out["turns"] == 1 and out["counts"] == {"left": 1, "fixed": 1} and open_findings(d) == []
    assert out["parts_before"] == out["parts_after"] == 4 and out["moved_items"] == 2 and out["places_added"] == 2
    assert out["places_removed"] == 0 and out["items_moved"] == 0
    assert [(c["tool"], c["turn"]) for c in out["changes"]] == [("no_change", 1), ("add_place", 1)] and out["refusals"] == []
    assert out["before_titles"][0] == ["S1", "Technical response"] and out["after_titles"] == out["before_titles"] and out["review_dropped"] == []
    assert out["questions"] == [] and [f["state"] for f in out["findings"]] == ["left", "fixed"]
    assert d.placements["R5"]["places"] == ["S1", "S3"]


def test_a_second_finding_that_ends_in_the_same_choice_is_refused_and_left():
    d = draft()
    i = ids(refreshed())
    ask = {"kind": "part", "options": ["S1", "S3"]}
    turn1 = {"calls": [call("ask_customer", i["K3"], question="Which part answers it?", **ask),
                       call("ask_customer", i["K2"], question="Which one is the file?", **{**ask, "options": ["S3", "S1"]})]}
    turn2 = {"calls": [call("no_change", i["K2"], reason="it waits on the answer to the same choice")]}
    a, _ = asker(by_prompt(repair=[turn1, turn2, {"calls": []}]))
    out = run(repair_outline(a, d))
    assert [r["message"].split(";")[0] for r in out["refusals"]] == [
        f"ask_customer: the customer is already asked to choose between S3, S1 (finding {i['K3']})"]
    assert d.findings[i["K2"]]["state"] == "left" and d.findings[i["K3"]]["state"] == "asked"
    assert [q["finding"] for q in out["questions"]] == [i["K3"]]


def test_the_agent_is_asked_with_the_repair_prompt_and_the_message_of_the_turn():
    d = refreshed()
    first = message(d, 1, [])
    a, model = asker(by_prompt(repair=[{"calls": [call("move_part", ids(d)["K1"], part="S2", after="S2")]}, {"calls": []}]))
    run(repair_outline(a, draft()))
    repair_turns = [u for s, u in model.asked if s == REPAIR]
    assert repair_turns[0] == first
    assert "call 1 move_part REFUSED: move_part: after 'S2' must be another part key or \"start\". Parts now: S1, S2, S3, S4" in repair_turns[1]
    assert repair_turns[1].startswith("TURN 2 OF 6") and a.calls["4b-repair"] == 2 and a.calls["4b-review"] == 3


def test_an_answer_with_no_list_of_calls_is_a_fault_and_the_agent_is_told():
    a, model = asker(by_prompt(repair=["not json", {"nope": 1}, {"calls": []}]))
    out = run(repair_outline(a, draft()))
    assert [f["step"] for f in a.faults] == ["4b-repair-1", "4b-repair-1", "4b-repair-2"]  # not JSON, then no list of calls; no list of calls
    assert a.faults[0]["fault"].startswith("the answer is not JSON") and a.faults[1]["fault"] == a.faults[2]["fault"] == "the answer has no list of calls"
    users = [u for s, u in model.asked if s == REPAIR]
    assert 'your answer was not usable: send JSON only, exactly {"calls": [...]}; nothing was applied' in users[1]
    assert out["turns"] == 3 and out["counts"] == {"open": 3}  # nothing was done: the three code findings are still open


def test_the_loop_stops_when_the_agent_sends_no_calls_and_when_nothing_is_open():
    a, model = asker(by_prompt(repair=[{"calls": []}]))
    assert run(repair_outline(a, draft()))["turns"] == 1
    clean = draft(parts=[draft().parts[0]], returned_as=[], placements={"R1": {"places": ["S1"], "status": "", "reason": ""}},
                  items_info={"R1": {"heading": "", "text": "", "kind": "requirement"}})
    a2, model2 = asker(by_prompt())
    out = run(repair_outline(a2, clean))
    assert out["turns"] == 0 and REPAIR not in [s for s, _ in model2.asked] and out["findings"] == []


def test_the_loop_stops_after_the_turns_it_has():
    turns = [{"calls": [call("no_change", "K0-none")]}] * (REPAIR_TURNS + 3)
    a, model = asker(by_prompt(repair=turns))
    out = run(repair_outline(a, draft()))
    assert out["turns"] == REPAIR_TURNS == len([1 for s, _ in model.asked if s == REPAIR]) and len(out["refusals"]) == REPAIR_TURNS


def test_a_finding_named_by_calls_in_two_turns_running_and_still_open_is_given_up():
    d = draft()
    k1 = ids(refreshed())["K1"]
    bad = {"calls": [call("move_part", k1, part="S2", after="S2")]}  # refused each time
    a, model = asker(by_prompt(repair=[bad, bad, {"calls": [call("no_change", ids(refreshed())["K2"])]}, {"calls": []}]))
    out = run(repair_outline(a, d))
    assert d.findings[k1]["state"] == "not settled" and k1 not in [f["id"] for f in open_findings(d)]
    assert out["counts"] == {"not settled": 1, "left": 1, "open": 1}  # K3 is the one the agent never named
    users = [u for s, u in model.asked if s == REPAIR]
    assert f"SETTLED FINDINGS (id | state)\n{k1} | not settled" in users[2] and "(none)" in users[1].split("SETTLED FINDINGS (id | state)\n")[1]
    assert out["turns"] == 4 and len(out["refusals"]) == 2


def test_a_finding_named_in_turns_that_are_not_running_is_not_given_up():
    d = draft()
    k1, k2 = ids(refreshed())["K1"], ids(refreshed())["K2"]
    bad = {"calls": [call("move_part", k1, part="S2", after="S2")]}
    other = {"calls": [call("no_change", k2)]}
    a, _ = asker(by_prompt(repair=[bad, other, bad, {"calls": []}]))
    run(repair_outline(a, d))
    assert d.findings[k1]["state"] == "open"
