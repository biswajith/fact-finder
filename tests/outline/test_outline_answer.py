"""The customer's answer to an open question of a stored outline: what is refused, an option's change applied by code, an answer that
changes nothing, an answer in words settled by the agent, and the record that comes out. No real model is called."""

from __future__ import annotations

import copy
import re

import pytest
from draftkit import refreshed
from runkit import ASK, MERGE_INTO_FORM, OPTIONS, asking, bot, plan_answer, rich_bot, rich_outline, rich_place

from fact_extractor.domain.records import Rec, recs, text
from fact_extractor.llm.scripted import Scripted
from fact_extractor.outline import (Answer, OutlineError, answer_question, answerable, check_answer, close_question, closed_answers,
                                    Watch, closed_questions, open_questions, shown_question, store_outline)
from fact_extractor.outline.draft import REPAIR_TURNS
from fact_extractor.outline.repair import message
from fact_extractor.outline.texts import PLAN, REPAIR

BLOCK = "THE CUSTOMER'S WORDS (finding | what they are about | their words)"
TWO = {"same": [{"parts": ["S2", "S3"], "why": "both describe the monthly service", "certain": True},
                {"parts": ["S1", "S2"], "why": "both describe how the service reports", "certain": True}], "file_of": []}
MOVE_FIRST = {"tool": "move_part", "part": "S1", "after": "S3"}


MERGE = [MERGE_INTO_FORM]  # the agent's call that settles the answered finding (`settle`); the chat's joined tests use it too


async def asked_outline(tmp_path):
    """The richer bid's outline with one open question: the ledger, the view and the record (with an id)."""
    return await rich_outline(rich_bot(), tmp_path)


def asked_of(model: Scripted, system: str) -> list[str]:
    return [u for s, u in model.asked if s == system]


def only_answered(user: str) -> str:
    """The id the repair message gives the finding the customer answered (it is the one named in THE CUSTOMER'S ANSWER)."""
    return re.search(rf"{re.escape(BLOCK)}\n(\S+) \|", user).group(1)  # type: ignore[union-attr]


def settle(how):
    def repair(user: str, n: int) -> Rec:
        return {"calls": [{"finding": only_answered(user), "reason": "the customer said so", **c} for c in how]}
    return repair


async def answered(tmp_path, answer: Answer, *, repair=settle(MERGE), progress=None):
    """The richer bid's outline with one question, and the outcome of the answer (its finding filled in)."""
    ledger, view, record = await asked_outline(tmp_path)
    model = bot(plan=lambda user, n: plan_answer(user), repair=repair)
    got = await answer_question(model, ledger, view, record=record, watch=Watch(progress),
                                answer=Answer(text(record["questions"][0], "finding"), answer.option, answer.words))
    return record, got, model


def two_questions(user: str, n: int) -> Rec:
    """The agent asks about both findings: merge the management part into the form, or move the technical part last."""
    ids = re.findall(r"^(M1-\w+) \| M1 \| (.*?) \|", user, re.M)
    calls = []
    for i, what in ids:
        first = "S3" in what
        call = asking([{"text": "Answer the management part inside the price form" if first else "Put the technical part last",
                        "change": MERGE_INTO_FORM if first else MOVE_FIRST},
                       {"text": "Keep the parts as they are", "change": None}])(f"OPEN FINDINGS\n{i} |", n)["calls"][0]
        calls.append({**call, "question": ASK if first else "Should the technical part come last?"})
    return {"calls": calls}


# ---- the first outline
async def test_an_outline_with_a_question_keeps_what_the_answer_needs(tmp_path):
    _, _, record = await asked_outline(tmp_path)
    assert record["version"] == 2 and record["answers"] == [] and record["answered_from"] == "" and answerable(record) == ""
    q = record["questions"][0]
    assert list(q) == ["finding", "question", "found", "buyer_words", "why_open", "options", "reason"] and q["finding"][:3] == "M1-"
    assert [(o["key"], o["change"], o["did"]) for o in q["options"]] == [
        ("1", MERGE_INTO_FORM, "Merged S2 into S3 (Form P Price form); 1 item(s) now placed at S3"), ("2", None, "")]
    assert [w["found_in"] for w in q["buyer_words"]] == ["d1:p3.2", "d1:p4.2"]
    assert [f["state"] for f in record["repair"]["findings"]] == ["asked"]
    assert record["resume"]["attachments"][0]["ref"] == "T1" and record["resume"]["structure_source"] == "buyer"


def test_a_question_is_shown_the_same_way_from_a_record_of_either_version():
    new = {"finding": "M1-a", "question": "Which part?", "found": "Two parts", "buyer_words": [{"words": "Return Form P", "found_in": "d1:p2"}],
           "why_open": "Both read well", "options": [{"key": "1", "text": "Merge them", "change": MERGE_INTO_FORM, "did": "Merged S2 into S3"},
                                                     {"key": "2", "text": "Keep both", "change": None, "did": ""}], "reason": "r"}
    old = {"finding": "M1-a", "question": "Which part?", "options": [{"key": "S2", "label": "4 Management"}]}
    assert shown_question(new) == {"finding": "M1-a", "question": "Which part?", "found": "Two parts", "buyer_words": ["Return Form P"],
                                   "why_open": "Both read well", "options": [{"key": "1", "label": "Merge them", "changes": True, "did": "Merged S2 into S3"},
                                                                             {"key": "2", "label": "Keep both", "changes": False, "did": ""}]}
    assert shown_question(old) == {"finding": "M1-a", "question": "Which part?", "found": "", "buyer_words": [], "why_open": "",
                                   "options": [{"key": "S2", "label": "4 Management", "changes": False, "did": ""}]}


def test_an_outline_made_before_answers_or_before_questions_carried_their_changes_is_not_answerable():
    reason = "outline o_old was made before answers were supported"
    assert answerable({"id": "o_old", "questions": [], "repair": {"after": {}}}) == reason
    assert answerable({"id": "o_old", "questions": [], "repair": None}) == reason
    old = {"id": "o_old", "questions": [{"finding": "M1-aaaaaa", "options": [{"key": "S2", "label": "4 Management"}]}],
           "repair": {"after": {"parts": []}, "findings": []}, "resume": {"structure_source": "buyer"}}
    assert answerable(old) == "outline o_old was made before questions carried their changes"
    for record, why in ((old, "outline o_old was made before questions carried their changes"), ({**old, "repair": None}, reason)):
        with pytest.raises(OutlineError) as e:
            check_answer(record, finding="M1-aaaaaa", option="S2", words=None)
        assert str(e.value) == why + ": make the outline again"


# ---- what is refused
async def test_an_answer_that_cannot_be_one_is_refused_with_what_to_send_instead(tmp_path):
    _, _, record = await asked_outline(tmp_path)
    ask = text(record["questions"][0], "finding")

    def refused(**kw) -> str:
        with pytest.raises(OutlineError) as e:
            check_answer(record, **{"finding": ask, "option": "1", "words": None, **kw})
        return str(e.value)

    assert refused(finding="K2-zzzzzz") == f"finding: 'K2-zzzzzz' has no open question in outline o_0123456789; send one of the findings that have an open question: {ask}"
    assert refused(option=None, words=None) == ("option and words: send exactly one of them, option (the key of one of the question's options) "
                                                "or words (the customer's own words)")
    assert refused(words="the second") == refused(option=None, words=None)
    assert refused(option="S3") == ("option: 'S3' is not an option of this question; send one of: 1 (Answer the management part inside the price form); "
                                    "2 (Keep the management part as its own section)")
    assert refused(option=None, words="   ") == "words: it is 0 characters; send 1 to 500 characters of the customer's own words"
    assert refused(option=None, words="x" * 501) == "words: it is 501 characters; send 1 to 500 characters of the customer's own words"
    assert refused(closed={ask: {"option": "2", "answer": "Keep it", "at": "2026-12-07T10:00:00+00:00"}}) == (
        f"finding {ask} was already answered (Keep it); this outline has no open question for it")
    assert check_answer(record, finding=ask, option=None, words=" the forms ") is record["questions"][0]
    with pytest.raises(OutlineError, match="has no open question in outline o_0123456789; this outline has no open question"):
        check_answer({**record, "questions": []}, finding=ask, option="1", words=None)


async def test_a_bid_that_changed_since_the_outline_was_made_is_refused_before_any_call(tmp_path):
    ledger, view, record = await asked_outline(tmp_path)
    ledger.delete("f_r2")
    model = bot()
    with pytest.raises(OutlineError) as e:
        await answer_question(model, ledger, view, record=record, answer=Answer(text(record["questions"][0], "finding"), "1"))
    assert str(e.value) == "the bid changed since outline o_0123456789 was made: make the outline again, then answer"
    assert model.asked == []


# ---- an option: its change applied by code, or nothing
async def test_an_option_with_a_change_is_applied_by_code_and_only_the_changed_part_is_planned_again(tmp_path):
    said: list[str] = []
    old, got, model = await answered(tmp_path, Answer("", option="1"), progress=said.append)
    new, ask = got.record, text(old["questions"][0], "finding")
    assert asked_of(model, REPAIR) == [] and [s for s, _ in model.asked] == [PLAN]  # no repair call: only the changed part is planned
    assert got.answer == {"finding": ask, "question": ASK, "option": "1", "answer": "Answer the management part inside the price form",
                          "state": "fixed", "did": ["Merged S2 into S3 (Form P Price form); 1 item(s) now placed at S3"], "changed": True}
    assert new["answers"] == [got.answer] and new["version"] == 2 and "id" not in new and new["answered_from"] == "o_0123456789"
    assert new["built_from"] == old["built_from"] and new["questions"] == [] and new["calls"] == {**old["calls"], "5-plan": old["calls"]["5-plan"] + 1}
    s1, s3 = new["parts"]
    assert (s1["key"], s3["key"], s3["also"], s3["tables"]) == ("S1", "S3", ["R1"], ["T1"])
    assert asked_of(model, PLAN)[0].split("\n")[1].startswith("S3 | ") and s1["plan"] == old["parts"][0]["plan"]
    assert said == ["Applying your answer", "Merged 4 Management into Form P Price form; 1 item(s) now placed at Form P Price form",
                    "Writing the parts that changed", "Written: Form P Price form (1 of 1)", "Putting the outline together"]
    finding = next(f for f in new["repair"]["findings"] if f["id"] == ask)
    assert (finding["state"], finding["reason"]) == ("fixed", "Answer the management part inside the price form")
    change = new["repair"]["changes"][-1]
    assert (change["turn"], change["tool"], change["reason"]) == (0, "merge_parts", "Answer the management part inside the price form")
    assert new["repair"]["turns"] == old["repair"]["turns"] and new["repair"]["before"] == old["repair"]["before"]
    assert new["resume"]["gone"] == {"S2": "S3"} and next(i for i in new["items"] if i["label"] == "R1")["places"] == ["S1", "S3"]
    assert "### Answered questions\n\n- " + ASK + " (finding " + ask + ")\n  - Answer: Answer the management part inside the price form\n" in new["markdown"]


async def test_an_option_with_no_change_makes_no_new_outline_and_calls_no_model(tmp_path):
    _, got, model = await answered(tmp_path, Answer("", option="2"))
    assert got.record is None and model.asked == []
    assert got.answer == {"finding": got.answer["finding"], "question": ASK, "option": "2", "answer": "Keep the management part as its own section",
                          "state": "left", "did": [], "changed": False}


async def test_an_option_whose_change_no_longer_applies_is_refused_and_nothing_is_made(tmp_path):
    ledger, view, record = await asked_outline(tmp_path)
    broken = copy.deepcopy(record)
    broken["questions"][0]["options"][0]["change"] = {"tool": "merge_parts", "keep": "S3", "drop": "S9"}
    model = bot()
    with pytest.raises(OutlineError) as e:
        await answer_question(model, ledger, view, record=broken, answer=Answer(text(record["questions"][0], "finding"), "1"))
    assert str(e.value) == "the change of option 1 could not be applied: merge_parts: drop 'S9' is not a part. Parts now: S1, S2, S3; make the outline again"
    assert model.asked == []


# ---- the customer's own words
async def test_the_agent_is_shown_the_answer_in_words_in_one_extra_block(tmp_path):
    _, got, model = await answered(tmp_path, Answer("", words="  answer it in the form  "))
    shown = asked_of(model, REPAIR)
    ask = got.answer["finding"]
    assert len(shown) == 1 and shown[0].startswith("TURN 1 OF 6\n")
    assert (f'{BLOCK}\n{ask} | their answer to the question "{ASK}" (what was found: The management part and the price form both describe the '
            "monthly service.; the options shown: 1 Answer the management part inside the price form; 2 Keep the management part as its own "
            "section) | answer it in the form\n") in shown[0]
    assert got.answer == {"finding": ask, "question": ASK, "option": "", "answer": "answer it in the form", "state": "fixed",
                          "did": ["Merged S2 into S3 (Form P Price form); 1 item(s) now placed at S3"], "changed": True}
    assert got.record is not None and got.record["calls"]["7-answer"] == 1 and "  - Answer: answer it in the form\n" in got.record["markdown"]


async def test_words_the_agent_settles_with_no_change_make_no_new_outline(tmp_path):
    _, got, model = await answered(tmp_path, Answer("", words="keep them apart"), repair=settle([{"tool": "no_change"}]))
    assert got.record is None and asked_of(model, PLAN) == [] and len(asked_of(model, REPAIR)) == 1
    assert got.answer == {"finding": got.answer["finding"], "question": ASK, "option": "", "answer": "keep them apart", "state": "left",
                          "did": [f"Left {got.answer['finding']} as it is: the customer said so"], "changed": False}


async def test_the_agent_may_not_ask_the_customer_again_about_an_answered_finding(tmp_path):
    again = {k: v for k, v in asking(OPTIONS)("OPEN FINDINGS\nX |", 1)["calls"][0].items() if k not in ("finding", "reason")}
    turns = [[again], MERGE]
    _, got, model = await answered(tmp_path, Answer("", words="the form"), repair=lambda user, n: settle(turns[n - 1])(user, n))
    refused = got.record["repair"]["refusals"][-1]["message"]
    assert refused == ("ask_customer: the customer already answered this finding: settle it by their answer with the other tools, "
                       "or call no_change with the reason")
    assert got.answer["state"] == "fixed" and len(asked_of(model, REPAIR)) == 2
    assert "ask_customer REFUSED: " + refused in asked_of(model, REPAIR)[1]


async def test_words_that_are_not_applied_stop_with_the_last_refusals_and_return_nothing(tmp_path):
    ledger, view, record = await asked_outline(tmp_path)
    ask = text(record["questions"][0], "finding")
    model = bot(repair=settle([{"tool": "merge_parts", "keep": "S3", "drop": "S3"}]))
    with pytest.raises(OutlineError) as e:
        await answer_question(model, ledger, view, record=record, answer=Answer(ask, words="the form"))
    assert str(e.value) == (f"the answer could not be applied: finding {ask} is not settled after the repair turns; the last refusals: "
                            "merge_parts: keep and drop are the same part. Send two different part keys | "
                            "merge_parts: keep and drop are the same part. Send two different part keys")
    assert len(asked_of(model, REPAIR)) == 2
    with pytest.raises(OutlineError) as e:
        await answer_question(bot(), ledger, view, record=record, answer=Answer(ask, words="the form"))
    assert str(e.value) == f"the answer could not be applied: finding {ask} is open after the repair turns; no call settled it"
    assert REPAIR_TURNS == 6


# ---- several questions, and the ones closed with no change
async def test_a_question_closed_with_no_change_stays_answered_through_the_next_answer(tmp_path):
    ledger, view, first = await rich_outline(rich_bot(review_all=TWO, repair=two_questions), tmp_path)
    one, other = (text(q, "finding") for q in first["questions"])
    assert len(first["questions"]) == 2 and first["questions"][0]["question"] == ASK
    stored = store_outline(ledger.bid.paths, {k: v for k, v in first.items() if k != "id"})
    kept = await answer_question(bot(), ledger, view, record=stored, answer=Answer(one, "2"))
    assert kept.record is None
    close_question(ledger.bid.paths, stored["id"], kept.answer)
    closed = closed_questions(ledger.bid.paths, stored["id"])
    assert [text(q, "finding") for q in open_questions(stored, closed)] == [other]
    assert closed_answers(stored, closed) == [{"finding": one, "question": ASK, "option": "2", "answer": "Keep the parts as they are",
                                              "state": "left", "did": [], "changed": False}]
    model = bot()
    got = await answer_question(model, ledger, view, record=stored, answer=Answer(other, "1"), closed=closed)
    new = got.record
    assert new is not None and new["questions"] == [] and [a["changed"] for a in new["answers"]] == [False, True]
    assert {f["id"]: (f["state"], f.get("reason")) for f in new["repair"]["findings"]}[one] == ("left", "Keep the parts as they are")
    assert [p["key"] for p in new["parts"]] == ["S2", "S3", "S1"] and asked_of(model, PLAN) == []  # a move changes no part's plan input
    assert f"- {ASK} (finding {one})\n  - Answer: Keep the parts as they are (the outline was left as it is)\n" in new["markdown"]


async def test_a_record_that_came_from_an_answer_can_be_answered_again(tmp_path):
    ledger, view, first = await rich_outline(rich_bot(review_all=TWO, repair=two_questions), tmp_path)
    one, other = (text(q, "finding") for q in first["questions"])
    got = await answer_question(bot(), ledger, view, record=first, answer=Answer(other, "1"))
    second = {"id": "o_aaaaaaaaaa", **got.record}
    assert [q["finding"] for q in second["questions"]] == [one] and second["answered_from"] == "o_0123456789" and answerable(second) == ""
    third = (await answer_question(bot(), ledger, view, record=second, answer=Answer(one, "1"))).record
    assert [p["key"] for p in third["parts"]] == ["S3", "S1"] and [a["finding"] for a in third["answers"]] == [other, one]


# ---- what the agent is shown when nobody answered
def test_the_repair_message_has_no_answer_block_unless_a_finding_carries_an_answer():
    d = refreshed()
    assert BLOCK not in message(d, 1, [])
    f = next(iter(d.findings.values()))
    f["answer"] = {"question": ASK, "found": "Two parts say the same", "options": [{"key": "1", "text": "Merge them"}, {"key": "2", "text": "Keep both"}],
                   "text": "merge them"}
    block = message(d, 1, []).split("OPEN FINDINGS")[1].split("ITEMS NAMED")[0]
    assert block.endswith(f'\n\n{BLOCK}\n{f["id"]} | their answer to the question "{ASK}" (what was found: Two parts say the same; '
                          "the options shown: 1 Merge them; 2 Keep both) | merge them\n\n")
    f["state"] = "fixed"
    assert BLOCK not in message(d, 1, [])


def place_r3_for_sending(user: str, n: int) -> Rec:
    ans = rich_place(user)
    for row in ans["placements"]:
        if row["label"] == "R3":
            row.update(places=[], main="", status="sending", reason="how the files are sent")
    return ans


async def test_an_item_for_sending_stays_for_sending_through_an_answer(tmp_path):
    ledger, view, record = await rich_outline(rich_bot(place=place_r3_for_sending), tmp_path)
    assert next(i for i in record["items"] if i["label"] == "R3")["where"] == "sending"
    new = (await answer_question(bot(), ledger, view, record=record, answer=Answer(text(record["questions"][0], "finding"), "1"))).record
    r3 = next(i for i in new["items"] if i["label"] == "R3")
    assert (r3["places"], r3["status"], r3["where"], r3["reason"]) == ([], "sending", "sending", "how the files are sent")
    assert new["totals"]["requirement"]["sending"] == 1 and new["totals"]["requirement"]["not_placed"] == 0
    assert "## Packaging and sending\nDue: " in new["markdown"] and "- R3 (Price every item): how the files are sent" in new["markdown"]
    assert recs(new, "questions") == []
