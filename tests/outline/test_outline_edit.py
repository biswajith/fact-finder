"""The customer changes a stored outline in their own words, gives a part guidance, withdraws an instruction, answers a question
(which keeps an instruction too), and the outline made again hands their instructions back to the agent, which applies them again.
No real model is called."""

from __future__ import annotations

import pytest
from runkit import ASK, carrying_out, made_again, plain_bot, plain_outline, rich_bot, rich_outline

from fact_extractor.domain.records import Rec, text
from fact_extractor.llm.scripted import Scripted
from fact_extractor.outline import (Answer, OutlineError, answer_question, check_edit, edit_outline, editable, make_outline,
                                    Watch, withdraw_instruction)
from fact_extractor.outline.edits import CHANGED
from fact_extractor.outline.planning import GUIDANCE_HEAD
from fact_extractor.outline.texts import PLAN, REPAIR

WORDS = "answer R3 in the price form, and fold the management part into the technical part"
MOVE_AND_MERGE = [[{"tool": "move_items", "labels": ["R3"], "from": "S1", "to": "S3"}, {"tool": "merge_parts", "keep": "S1", "drop": "S2"}],
                  [{"tool": "done"}]]
DID = [f'Moved 1 item(s) (R3) from S1 (3 Technical) to S3 (Form P Price form) (the customer\'s words: "{WORDS[:80]}")',
       "Merged S2 into S1 (3 Technical); 1 item(s) now placed at S1"]
GUIDE = "in the management part, lead with the monthly report"
GUIDE_S2 = [[{"tool": "set_guidance", "part": "S2"}, {"tool": "done"}]]
UNBACKED = {"unbacked": True, "untried": [*CHANGED]}  # an edit that ended not applied with no tool refusing it, and tried no tool
ON_A_CALL = "A requirement the buyer said on a call"  # the text of a fact from a call (level 2) of the richer bid


def asked_of(model: Scripted, system: str) -> list[str]:
    return [u for s, u in model.asked if s == system]


def planned(model: Scripted) -> list[str]:
    """The keys of the parts planned, in the order asked."""
    return [u.split("\n")[1].split(" | ")[0] for u in asked_of(model, PLAN)]


async def edited(tmp_path, words: str, turns: list[list[Rec]], *, record: Rec | None = None, progress=None):
    """The plain outline (or `record`) changed in these words by an agent that sends these calls: (ledger, view, old, Edited, model)."""
    ledger, view, first = await plain_outline(tmp_path)
    old = record or first
    model = plain_bot(repair=carrying_out(turns))
    got = await edit_outline(model, ledger, view, record=old, words=words, watch=Watch(progress))
    return ledger, view, old, got, model


# ---- a change in words
async def test_an_edit_in_words_keeps_the_instruction_and_plans_only_the_changed_parts(tmp_path):
    said: list[str] = []
    _, _, old, got, model = await edited(tmp_path, WORDS, MOVE_AND_MERGE, progress=said.append)
    new = got.record
    assert new is not None and "id" not in new and new["answered_from"] == "o_0123456789" and new["built_from"] == old["built_from"]
    assert len(asked_of(model, REPAIR)) == 2 and sorted(planned(model)) == ["S1", "S3"]  # S2 is gone; nothing else changed
    assert said[:6] + said[-1:] == [  # each change said as it is made, with the parts' titles for their keys
        "Changing the outline (turn 1 of 6)",
        f'Moved 1 item(s) (R3) from 3 Technical to Form P Price form (the customer\'s words: "{WORDS[:80]}")',
        "Merged 4 Management into 3 Technical; 1 item(s) now placed at 3 Technical", "Changing the outline (turn 2 of 6)",
        "Carried out the customer's instruction I1: the customer said so", "Writing the parts that changed", "Putting the outline together"]
    assert sorted(w.split(" (")[0] for w in said[6:-1]) == ["Written: 3 Technical", "Written: Form P Price form"]
    assert [w.split(" (")[1] for w in said[6:-1]] == ["1 of 2)", "2 of 2)"]  # counted in the order the plans finish
    assert [(p["key"], p["items"]) for p in new["parts"]] == [("S1", ["R1", "R4", "R6", "R7", "G1", "G2", "G3"]), ("S3", ["R3"])]
    (instr,) = new["instructions"]
    assert instr == {"id": "I1", "source": "words", "words": WORDS, "at": instr["at"], "state": "applied", "reason": "", "did": DID,
                     "guidance": [], "guided": [], "withdrawn_at": ""} and instr["at"][:4] == "2026"
    assert got.edited == {"instruction": "I1", "words": WORDS, "state": "applied", "did": DID, "refused": [], "why_not": "",
                          "also_changed": [], "changed": True}
    assert new["calls"]["8-edit"] == 2 and next(f for f in new["repair"]["findings"] if f["id"] == "I1")["state"] == "fixed"
    assert f'### Your instructions\n\n- I1: "{WORDS}": applied\n  - Moved 1 item(s) (R3)' in new["markdown"]


async def test_the_agent_is_shown_the_instruction_and_every_item(tmp_path):
    _, _, _, _, model = await edited(tmp_path, WORDS, MOVE_AND_MERGE)
    first = asked_of(model, REPAIR)[0]
    assert ("OPEN FINDINGS (id | check | what | parts | items | what it rests on)\n"
            "I1 | I | an instruction of the customer (their words are under THE CUSTOMER'S WORDS) | none | R3 | none\n") in first
    assert f"THE CUSTOMER'S WORDS (finding | what they are about | their words)\nI1 | an instruction to change the outline | {WORDS}\n" in first
    assert "ALL ITEMS (label | every place it sits now | the heading it comes from | text)\n" in first


async def test_a_part_that_only_mentions_an_item_whose_main_place_moved_is_planned_again(tmp_path):
    _, _, old, got, model = await edited(tmp_path, "answer R1 in full in the price form", [
        [{"tool": "move_items", "labels": ["R1"], "from": "S1", "to": "S3"}], [{"tool": "done"}]])
    new = got.record
    assert [(p["key"], p["also"]) for p in new["parts"]] == [("S1", []), ("S2", ["R1"]), ("S3", [])] == [
        (p["key"], [] if p["key"] == "S1" else p["also"]) for p in old["parts"]]
    assert sorted(planned(model)) == ["S1", "S2", "S3"]  # S2's mention now points to S3
    assert "R1 | requirement | heading not known | Report positions | S3 Form P Price form" in asked_of(model, PLAN)[planned(model).index("S2")]


async def test_guidance_is_kept_with_the_part_and_shown_to_its_plan_only(tmp_path):
    _, _, _, got, model = await edited(tmp_path, GUIDE, GUIDE_S2)
    new = got.record
    assert planned(model) == ["S2"] and [p["guidance"] for p in new["parts"]] == [[], ["I1"], []]
    (instr,) = new["instructions"]
    assert (instr["guidance"], instr["did"]) == (["S2"], [])  # guidance changes nothing in the outline itself
    assert got.edited["did"] == ["S2 (4 Management) will follow the customer's instruction I1 when its plan is written"]
    plan_in = asked_of(model, PLAN)[0]
    assert f"THE BUYER'S WORDS FOR IT: 4. Management Explain how the service is run, staffed and reported on each month.\n{GUIDANCE_HEAD}\nI1 | {GUIDE}\n" in plan_in
    assert '### S2 4 Management (section)\n' in new["markdown"] and f'Your instructions for it: "{GUIDE}" (I1)\n' in new["markdown"]


async def test_an_instruction_the_agent_cannot_carry_out_stores_nothing_and_says_why(tmp_path):
    why = "no tool can split a part; ask to add a part and move the items into it"
    _, _, _, got, model = await edited(tmp_path, "split the technical part in two", [[{"tool": "no_change", "reason": why}]])
    assert got.record is None and asked_of(model, PLAN) == []
    assert got.edited == {"instruction": "I1", "words": "split the technical part in two", "state": "not applied", "did": [], "refused": [],
                          "why_not": why, "also_changed": [], "changed": False, **UNBACKED}


async def test_an_instruction_ended_with_no_refusal_is_sent_back_once_with_the_tools_it_did_not_try(tmp_path):
    claim = "no tool can fold a part the buyer prescribes into another"
    _, _, _, got, model = await edited(tmp_path, WORDS, [[{"tool": "no_change", "reason": claim}], *MOVE_AND_MERGE])
    asked = asked_of(model, REPAIR)
    assert len(asked) == 3  # the first go, then the second go's two turns
    told = asked[1].split("RESULTS OF YOUR LAST TURN\n")[1].split("\n\nSETTLED")[0]
    assert told == ("No tool refused instruction I1: the reason you gave (" + claim + ") is your own, not a refusal by a tool. "
                    f"Tools you have not tried for it: {', '.join(CHANGED)}. Try the one that fits now and end with done. Call no_change again only "
                    "if a tool has refused it, and then give the refusal you got as the reason.")
    assert "No tool refused" not in asked[0] and "No tool refused" not in asked[2]
    assert got.edited["state"] == "applied" and got.edited["did"] == DID and "unbacked" not in got.edited and got.record is not None


async def test_a_second_go_that_does_nothing_leaves_the_claim_marked_unbacked(tmp_path):
    claim = "no tool can fold a part the buyer prescribes into another"
    _, _, _, got, model = await edited(tmp_path, WORDS, [[{"tool": "no_change", "reason": claim}]])
    assert len(asked_of(model, REPAIR)) == 2 and got.record is None
    assert got.edited["state"] == "not applied" and got.edited["why_not"] == claim and got.edited["unbacked"] is True


async def test_a_second_go_that_a_tool_refuses_is_a_backed_refusal_and_not_marked(tmp_path):
    same = {"tool": "merge_parts", "keep": "S1", "drop": "S1"}
    why = "merge_parts refused: keep and drop are the same part"
    _, _, _, got, _ = await edited(tmp_path, WORDS, [[{"tool": "no_change", "reason": "cannot"}], [same], [{"tool": "no_change", "reason": why}]])
    assert got.edited["state"] == "not applied" and got.edited["why_not"] == why and got.edited["refused"] and "unbacked" not in got.edited


async def test_an_instruction_left_open_or_not_settled_is_refused_with_the_last_refusals(tmp_path):
    ledger, view, record = await plain_outline(tmp_path)
    with pytest.raises(OutlineError) as e:
        await edit_outline(plain_bot(repair=carrying_out([])), ledger, view, record=record, words="move it")
    assert str(e.value) == "the instruction could not be carried out: finding I1 is open after the turns; no call settled it; nothing was changed"
    same = [{"tool": "merge_parts", "keep": "S1", "drop": "S1"}]
    with pytest.raises(OutlineError) as e:
        await edit_outline(plain_bot(repair=carrying_out([same, same])), ledger, view, record=record, words="merge them")
    assert str(e.value) == ("the instruction could not be carried out: finding I1 is not settled after the turns; the last refusals: "
                            "merge_parts: keep and drop are the same part. Send two different part keys | "
                            "merge_parts: keep and drop are the same part. Send two different part keys; nothing was changed")


async def test_done_before_any_change_is_refused_and_the_agent_is_told(tmp_path):
    _, _, _, got, model = await edited(tmp_path, WORDS, [[{"tool": "done"}], *MOVE_AND_MERGE])
    assert got.edited["refused"] == ["done: no change has been applied for I1 yet; carry the instruction out with the tools first, or call "
                                     "no_change with what stops it and what the customer could ask for instead"]
    assert "call 1 done REFUSED: done: no change has been applied for I1 yet" in asked_of(model, REPAIR)[1]
    assert got.record is not None and got.record["instructions"][0]["did"] == DID


async def test_a_newer_instruction_that_undoes_an_older_one_is_simply_carried_out_and_both_are_kept(tmp_path):
    ledger, view, record = await plain_outline(tmp_path)
    first = await edit_outline(plain_bot(repair=carrying_out([[{"tool": "move_items", "labels": ["R3"], "from": "S1", "to": "S3"}], [{"tool": "done"}]])),
                               ledger, view, record=record, words="answer R3 in the price form")
    model = plain_bot(repair=carrying_out([[{"tool": "move_items", "labels": ["R3"], "from": "S3", "to": "S1"}], [{"tool": "done"}]]))
    got = await edit_outline(model, ledger, view, record={"id": "o_aaaaaaaaaa", **first.record}, words="answer R3 in the technical part after all")
    assert "answer R3 in the price form" not in asked_of(model, REPAIR)[0]  # the agent is shown only the instruction it carries out
    assert [(i["id"], i["state"]) for i in got.record["instructions"]] == [("I1", "applied"), ("I2", "applied")]
    assert next(i for i in got.record["items"] if i["label"] == "R3")["main"] == "S1"


async def test_a_partly_done_instruction_keeps_its_change_and_says_what_was_not_done(tmp_path):
    why = "the management part cannot be folded in: the buyer asks for it as its own volume"
    _, _, _, got, _ = await edited(tmp_path, WORDS, [[{"tool": "move_items", "labels": ["R3"], "from": "S1", "to": "S3"}],
                                                         [{"tool": "no_change", "reason": why}]])
    new = got.record
    assert new is not None and next(i for i in new["items"] if i["label"] == "R3")["main"] == "S3"  # the change happened
    (instr,) = new["instructions"]
    assert (instr["state"], instr["reason"], instr["did"]) == ("not applied", why, DID[:1])
    assert got.edited == {"instruction": "I1", "words": WORDS, "state": "not applied", "did": DID[:1], "refused": [], "why_not": why,
                          "also_changed": [], "changed": True, "unbacked": True, "untried": [t for t in CHANGED if t != "move_items"]}


async def test_guidance_set_before_the_agent_stops_is_kept_and_followed(tmp_path):
    why = "the monthly report is not in the buyer's documents, so nothing else can be moved for it"
    _, _, _, got, model = await edited(tmp_path, GUIDE, [[{"tool": "set_guidance", "part": "S2"}], [{"tool": "no_change", "reason": why}]])
    new = got.record
    assert (new["instructions"][0]["state"], new["instructions"][0]["reason"]) == ("not applied", why)
    assert planned(model) == ["S2"] and [p["guidance"] for p in new["parts"]] == [[], ["I1"], []]


async def test_a_question_asked_instead_of_carrying_out_the_instruction_is_refused_saying_so(tmp_path):
    ledger, view, record = await plain_outline(tmp_path)
    ask = {"tool": "ask_customer", "question": "Should R3 be answered in the price form or in the technical part?",
           "found": "R3 is answered in the technical part today.", "why_open": "The words could mean either part of the response.",
           "buyer_words": ["Explain how the service is run, staffed and reported on each month."],
           "options": [{"text": "Answer R3 in the price form", "change": {"tool": "move_items", "labels": ["R3"], "from": "S1", "to": "S3"}},
                       {"text": "Keep the outline as it is", "change": None}]}
    model = plain_bot(repair=carrying_out([[ask]]))
    with pytest.raises(OutlineError) as e:
        await edit_outline(model, ledger, view, record=record, words="put R3 somewhere better")
    assert str(e.value) == ("the outline's repair step asked a question instead of carrying out the instruction (it asked: \"Should R3 be "
                            "answered in the price form or in the technical part?\"), so nothing was changed: say the change more exactly, "
                            "naming the part or item and where it should go, and send it again")
    assert asked_of(model, PLAN) == []


# ---- what is refused, before anything is asked
async def test_what_cannot_be_an_edit_is_refused_with_what_to_send_instead(tmp_path):
    _, _, record = await plain_outline(tmp_path)

    def refused(**kw) -> str:
        with pytest.raises(OutlineError) as e:
            check_edit(kw.pop("record", record), **{"words": None, "withdraw": None, **kw})
        return str(e.value)

    both = "words and withdraw: send exactly one of them, words (the customer's instruction) or withdraw (the ID of one of their instructions)"
    assert refused() == both and refused(words="x", withdraw="I1") == both
    assert refused(words="  ") == "words: it is 0 characters; send 1 to 500 characters of the customer's own words"
    assert refused(words="x" * 501) == "words: it is 501 characters; send 1 to 500 characters of the customer's own words"
    assert refused(withdraw="I1") == "withdraw: 'I1' is not one of the customer's instructions in outline o_0123456789; this outline has no instructions"
    given = {**record, "instructions": [{"id": "I1", "words": "lead with the go-live date " * 4, "state": "applied", "withdrawn_at": ""},
                                        {"id": "I2", "words": "drop it", "state": "withdrawn", "withdrawn_at": "2026-12-07T10:00:00+00:00"}]}
    assert refused(record=given, withdraw="I3") == ("withdraw: 'I3' is not one of the customer's instructions in outline o_0123456789; they are: "
                                                    'I1 ("lead with the go-live date lead with the go-live date lead w"), I2 ("drop it")')
    assert refused(record=given, withdraw="I2") == "instruction I2 was already withdrawn on 2026-12-07"
    assert check_edit(given, words=None, withdraw="I1") is given["instructions"][0] and check_edit(record, words=" x ", withdraw=None) is None
    old = {**record, "version": 1}
    assert editable(old) == "outline o_0123456789 was made before it could be changed in words: make the outline again" == refused(record=old, words="x")
    assert editable(record) == ""


async def test_a_stale_bid_or_words_that_quote_our_own_notes_are_refused_before_any_call(tmp_path):
    ledger, view, record = await plain_outline(tmp_path)
    model = plain_bot()
    with pytest.raises(OutlineError) as e:
        await edit_outline(model, ledger, view, record=record, words=f"say that {ON_A_CALL.lower()}... no: {ON_A_CALL}")
    assert str(e.value) == ("the instruction quotes our own notes or a call, which never go to the outline's model: say it again without "
                            "the quote")
    ledger.delete("f_r2")
    for call in (edit_outline(model, ledger, view, record=record, words="move it"),
                 withdraw_instruction(model, ledger, view, record={**record, "instructions": [{"id": "I1", "state": "applied"}]}, instruction="I1")):
        with pytest.raises(OutlineError) as e:
            await call
        assert str(e.value) == ("the bid changed since outline o_0123456789 was made: make the outline again (the customer's instructions are "
                                "applied again), then change it")
    assert model.asked == []


# ---- withdrawing
async def test_withdrawn_guidance_stops_at_once_and_only_the_part_it_guided_is_planned_again(tmp_path):
    ledger, view, _, got, _ = await edited(tmp_path, GUIDE, GUIDE_S2)
    model = plain_bot()
    out = await withdraw_instruction(model, ledger, view, record={"id": "o_aaaaaaaaaa", **got.record}, instruction="I1")
    assert asked_of(model, REPAIR) == [] and planned(model) == ["S2"] and GUIDANCE_HEAD not in asked_of(model, PLAN)[0]
    assert out.edited == {"withdrawn": "I1", "words": GUIDE, "stays": []}
    (instr,) = out.record["instructions"]
    assert instr["state"] == "withdrawn" and instr["withdrawn_at"][:4] == "2026" and [p["guidance"] for p in out.record["parts"]] == [[], [], []]
    assert out.record["answered_from"] == "o_aaaaaaaaaa" and f'- I1: "{GUIDE}": withdrawn on {instr["withdrawn_at"][:10]}\n' in out.record["markdown"]


async def test_a_withdrawn_change_stays_in_the_outline_and_no_model_is_called(tmp_path):
    ledger, view, _, got, _ = await edited(tmp_path, WORDS, MOVE_AND_MERGE)
    model = plain_bot()
    out = await withdraw_instruction(model, ledger, view, record={"id": "o_aaaaaaaaaa", **got.record}, instruction="I1")
    assert model.asked == [] and out.edited["stays"] == got.edited["did"]
    assert [p["key"] for p in out.record["parts"]] == ["S1", "S3"] and out.record["instructions"][0]["state"] == "withdrawn"


# ---- an answer keeps an instruction too
async def test_an_answer_that_changes_the_outline_is_kept_as_an_instruction(tmp_path):
    ledger, view, record = await rich_outline(rich_bot(), tmp_path)
    ask = text(record["questions"][0], "finding")
    got = await answer_question(plain_bot(), ledger, view, record=record, answer=Answer(ask, "1"))
    (instr,) = got.record["instructions"]
    assert {k: instr[k] for k in ("id", "source", "words", "state", "did")} == {
        "id": "I1", "source": "answer", "words": f'asked "{ASK}", they answered: Answer the management part inside the price form',
        "state": "applied", "did": ["Merged S2 into S3 (Form P Price form); 1 item(s) now placed at S3"]}
    assert next(f for f in got.record["repair"]["findings"] if f["id"] == ask)["customer"] is True


# ---- made again
AGAIN = [[{"tool": "move_items", "labels": ["R3"], "from": "S2", "to": "S1"}, {"tool": "merge_parts", "keep": "S2", "drop": "S3"}, {"tool": "done"}]]


async def test_a_remake_hands_the_instruction_back_and_the_agent_applies_it_to_the_parts_under_their_new_keys(tmp_path):
    ledger, view, _, got, _ = await edited(tmp_path, WORDS, MOVE_AND_MERGE)
    model = made_again(repair=carrying_out(AGAIN))
    new = await make_outline(model, ledger, view, about="the whole response", instructions=got.record["instructions"])
    (shown,) = asked_of(model, REPAIR)  # the outline had no finding of its own: one turn, for the instruction
    assert (f"THE CUSTOMER'S WORDS (finding | what they are about | their words)\nI1 | an instruction to change the outline, given on an "
            f"earlier outline (what it did then, in that outline's keys: {'; '.join(DID)}) | {WORDS}\n") in shown
    assert [(p["key"], p["title"], p["items"]) for p in new["parts"]] == [("S1", "Form P Price form", ["R3"]),
                                                                          ("S2", "3 Technical", ["R1", "R4", "R6", "R7", "G1", "G2", "G3"])]
    (instr,) = new["instructions"]
    assert (instr["state"], instr["reason"], instr["did"][1]) == ("applied", "", "Merged S3 into S2 (3 Technical); 1 item(s) now placed at S2")
    assert new["calls"]["4b-again"] == 1 and got.record["instructions"][0]["did"] == DID  # what was given is not changed


def case_studies(state: str = "applied") -> list[Rec]:
    """An instruction given on an earlier outline, about a proposed part "Case studies" that the outline made again does not have."""
    return [{"id": "I1", "source": "words", "words": "mention R4 in the case studies", "at": "2026-12-07T10:00:00+00:00", "state": state,
             "reason": "", "did": ["Also mentioned 1 item(s) (R4) at S9 (Case studies)"], "guidance": [],
             "withdrawn_at": "2026-12-07T11:00:00+00:00" if state == "withdrawn" else ""}]


async def test_a_remake_where_the_part_is_gone_lets_the_agent_apply_the_words_as_it_sees_fit(tmp_path):
    ledger, view, _ = await plain_outline(tmp_path)
    model = made_again(repair=carrying_out([[{"tool": "add_place", "labels": ["R4"], "to": "S3"}, {"tool": "done"}]]))
    given = case_studies()
    new = await make_outline(model, ledger, view, about="the whole response", instructions=given)
    (instr,) = new["instructions"]
    assert (instr["state"], instr["did"]) == ("applied", ["Also mentioned 1 item(s) (R4) at S3 (4 Management)"])
    assert next(i for i in new["items"] if i["label"] == "R4")["places"] == ["S2", "S3"] and given[0]["did"] != instr["did"]


async def test_a_remake_reports_an_instruction_not_applied_with_the_agents_reason(tmp_path):
    ledger, view, _ = await plain_outline(tmp_path)
    why = "the outline has no case studies part now; ask for one first"
    new = await make_outline(made_again(repair=carrying_out([[{"tool": "no_change", "reason": why}]])), ledger, view, about="the whole response",
                             instructions=case_studies())
    assert [(i["state"], i["reason"], i["did"]) for i in new["instructions"]] == [("not applied", why, case_studies()[0]["did"])]
    assert f'- I1: "mention R4 in the case studies": not applied: {why}\n' in new["markdown"]


async def test_a_withdrawn_instruction_is_kept_but_not_handed_back(tmp_path):
    ledger, view, _ = await plain_outline(tmp_path)
    model = made_again()
    new = await make_outline(model, ledger, view, about="the whole response", instructions=case_studies("withdrawn"))
    assert asked_of(model, REPAIR) == [] and [(i["id"], i["state"]) for i in new["instructions"]] == [("I1", "withdrawn")]
    assert not any(f["check"] == "I" for f in new["repair"]["findings"])


async def test_a_run_with_no_instruction_asks_exactly_what_it_asked_before(tmp_path):
    ledger, view, _ = await plain_outline(tmp_path)
    a, b = made_again(), made_again()
    await make_outline(a, ledger, view, about="the whole response")
    await make_outline(b, ledger, view, about="the whole response", instructions=[])
    assert a.asked == b.asked and not any(x in u for _, u in a.asked for x in (GUIDANCE_HEAD, "THE CUSTOMER'S WORDS", "INSTRUCTIONS, which"))
