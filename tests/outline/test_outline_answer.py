"""The customer's answer to an open question of a stored outline: what is refused, what the agent is shown, what is planned again and the
record that comes out. No real model is called."""

from __future__ import annotations

import re

import pytest
from draftkit import refreshed
from outlinekit import make_bid
from runkit import bot, place_answer, plan_answer

from fact_extractor.domain.records import Rec, recs, text
from fact_extractor.llm.scripted import Scripted
from fact_extractor.outline import Answer, OutlineError, answer_question, answerable, check_answer, make_outline
from fact_extractor.outline.draft import REPAIR_TURNS
from fact_extractor.outline.repair import message
from fact_extractor.outline.texts import PLAN, REPAIR

SAME = {"same": [{"parts": ["S2", "S3"], "why": "both are the forms", "certain": True},
                 {"parts": ["S1", "S2"], "why": "both are the technical answer", "certain": True}], "file_of": []}
ASK = "Which part answers this?"
BLOCK = "THE CUSTOMER'S ANSWER (finding | the question asked | the options shown | their answer)"


def place_r2_at_s2(user: str, n: int) -> Rec:
    """Every item goes to the first part, but R2, which goes to the second."""
    ans = place_answer(user)
    for row in ans["placements"]:
        if row["label"] == "R2":
            row["places"] = ["S2"]
    return ans


def asking(user: str, n: int) -> Rec:
    """The agent asks about the finding on S2 and S3, and leaves the one on S1 and S2 as it is."""
    found = re.findall(r"^(M1-\w+) \| M1 \| (.*?) \|", user, re.M)
    ask = next(i for i, what in found if "S3" in what)
    other = next(i for i, what in found if "S1" in what)
    return {"calls": [{"tool": "ask_customer", "finding": ask, "reason": "two readings", "kind": "part", "question": ASK, "options": ["S2", "S3"]},
                      {"tool": "no_change", "finding": other, "reason": "they differ"}]}


async def asked_outline(tmp_path):
    """A stored outline with one open question and one finding left as it is; the ledger and view it was made from."""
    ledger, view = make_bid(tmp_path)
    record = await make_outline(bot(place=place_r2_at_s2, review_all=SAME, repair=asking), ledger, view, about="the whole response")
    return ledger, view, {"id": "o_0123456789", **record}


def only_answered(user: str) -> str:
    """The id the repair message gives the finding the customer answered (it is the one named in THE CUSTOMER'S ANSWER)."""
    return re.search(rf"{re.escape(BLOCK)}\n(\S+) \|", user).group(1)  # type: ignore[union-attr]


def settle(how):
    def repair(user: str, n: int) -> Rec:
        return {"calls": [{"finding": only_answered(user), "reason": "the customer said so", **c} for c in how]}
    return repair


MERGE = [{"tool": "merge_parts", "keep": "S3", "drop": "S2"}]


async def answered(tmp_path, repair=settle(MERGE), *, answer=Answer("", option="S3"), progress=None):
    ledger, view, record = await asked_outline(tmp_path)
    answer = Answer(text(record["questions"][0], "finding"), answer.option, answer.words)
    model = bot(plan=lambda user, n: plan_answer(user), repair=repair)
    new = await answer_question(model, ledger, view, record=record, answer=answer, progress=progress)
    return record, new, model


def asked_of(model: Scripted, system: str) -> list[str]:
    return [u for s, u in model.asked if s == system]


# ---- the first outline
async def test_an_outline_with_a_question_keeps_what_the_answer_needs(tmp_path):
    _, _, record = await asked_outline(tmp_path)
    assert record["answers"] == [] and record["answered_from"] == "" and answerable(record) == ""
    assert [(q["finding"][:3], q["question"], [o["key"] for o in q["options"]]) for q in record["questions"]] == [("M1-", ASK, ["S2", "S3"])]
    assert [f["state"] for f in record["repair"]["findings"]] == ["asked", "left"]
    assert record["resume"]["attachments"] == [] and record["resume"]["structure_source"] == "buyer"


def test_an_outline_made_before_answers_is_not_answerable():
    reason = "outline o_old was made before answers were supported"
    assert answerable({"id": "o_old", "questions": [], "repair": {"after": {}}}) == reason
    assert answerable({"id": "o_old", "questions": [], "repair": None}) == reason
    with pytest.raises(OutlineError) as e:
        check_answer({"id": "o_old", "questions": [], "repair": None}, finding="M1-aaaaaa", option="S2", words=None)
    assert str(e.value) == reason + ": make the outline again"


# ---- what is refused
async def test_an_answer_that_cannot_be_one_is_refused_with_what_to_send_instead(tmp_path):
    _, _, record = await asked_outline(tmp_path)
    ask = text(record["questions"][0], "finding")

    def refused(**kw) -> str:
        with pytest.raises(OutlineError) as e:
            check_answer(record, **{"finding": ask, "option": "S2", "words": None, **kw})
        return str(e.value)

    assert refused(finding="K2-zzzzzz") == f"finding: 'K2-zzzzzz' has no open question in outline o_0123456789; send one of the findings that have an open question: {ask}"
    assert refused(option=None, words=None) == ("option and words: send exactly one of them, option (the key of one of the question's options) "
                                                "or words (the customer's own words)")
    assert refused(words="the second") == refused(option=None, words=None)
    assert refused(option="S1") == "option: 'S1' is not an option of this question; send one of: S2 (4 Management); S3 (Form P Price form)"
    assert refused(option=None, words="   ") == "words: it is 0 characters; send 1 to 500 characters of the customer's own words"
    assert refused(option=None, words="x" * 501) == "words: it is 501 characters; send 1 to 500 characters of the customer's own words"
    assert check_answer(record, finding=ask, option=None, words=" the forms ") is record["questions"][0]
    none = {**record, "questions": []}
    with pytest.raises(OutlineError, match="has no open question in outline o_0123456789; this outline has no open question"):
        check_answer(none, finding=ask, option="S2", words=None)


async def test_a_bid_that_changed_since_the_outline_was_made_is_refused_before_any_call(tmp_path):
    ledger, view, record = await asked_outline(tmp_path)
    ledger.delete("f_r2")
    model = bot(repair=settle(MERGE))
    with pytest.raises(OutlineError) as e:
        await answer_question(model, ledger, view, record=record, answer=Answer(text(record["questions"][0], "finding"), "S3"))
    assert str(e.value) == "the bid changed since outline o_0123456789 was made: make the outline again, then answer"
    assert model.asked == []


# ---- the answer applied
async def test_an_option_is_applied_by_the_agent_and_only_the_changed_part_is_planned_again(tmp_path):
    said: list[str] = []
    old, new, model = await answered(tmp_path, progress=said.append)
    ask = text(old["questions"][0], "finding")
    other = old["repair"]["findings"][1]
    assert "id" not in new and new["answered_from"] == "o_0123456789" and new["built_from"] == old["built_from"] and new["questions"] == []
    assert new["answers"] == [{"finding": ask, "question": ASK, "option": "S3", "answer": "Form P Price form", "state": "fixed",
                               "did": ["Merged S2 into S3 (Form P Price form); 1 item(s) now placed at S3"]}]
    assert [p["key"] for p in new["parts"]] == ["S1", "S3"] and "R2" not in new["parts"][0]["items"]
    s3 = next(p for p in new["parts"] if p["key"] == "S3")
    assert "R2" in s3["items"] and [r["label"] for r in s3["plan"]["items"]] == s3["items"]
    plans = asked_of(model, PLAN)
    assert len(plans) == 1 and plans[0].split("\n")[1].startswith("S3 | ")  # S1 keeps its stored plan, nothing else was written again
    assert new["parts"][0]["plan"] == old["parts"][0]["plan"]
    assert new["calls"] == {**old["calls"], "5-plan": old["calls"]["5-plan"] + 1, "7-answer": 1}
    assert new["faults"][:len(old["faults"])] == old["faults"]
    assert said == ["Applying your answer (turn 1 of 6)", "Writing the parts that changed", "Putting the outline together"]
    states = {f["id"]: f["state"] for f in new["repair"]["findings"]}
    assert states[ask] == "fixed" and states[other["id"]] == "left" and recs(new["repair"], "findings")[1] == other
    assert new["repair"]["before"] == old["repair"]["before"] and [p["key"] for p in new["repair"]["after"]["parts"]] == ["S1", "S3"]
    assert new["repair"]["parts_before"] == 3 and new["repair"]["parts_after"] == 2 and new["repair"]["turns"] == old["repair"]["turns"] + 1
    assert len(new["repair"]["changes"]) == len(old["repair"]["changes"]) + 1 and new["repair"]["questions"] == []
    assert new["repair"]["moved_items"] == 1 and new["repair"]["places_added"] == old["repair"]["places_added"]
    t = new["totals"]["requirement"]
    assert sum(v for k, v in t.items() if k != "total") == t["total"] == 7 and t["in_parts"] == 6
    assert new["resume"]["gone"] == {"S2": "S3"} and new["items"][1]["places"] == ["S3"]
    assert "### Answered questions\n\n- Which part answers this? (finding " + ask + ")\n  - Answer: Form P Price form" in new["markdown"]
    assert "- none\n\n### Answered" in new["markdown"] and old["markdown"].count("Answered questions") == 0


async def test_the_agent_is_shown_the_answer_in_one_extra_block(tmp_path):
    _, new, model = await answered(tmp_path)
    shown = asked_of(model, REPAIR)
    ask = new["answers"][0]["finding"]
    assert len(shown) == 1 and f"{BLOCK}\n{ask} | {ASK} | S2 4 Management; S3 Form P Price form | S3 Form P Price form\n" in shown[0]
    assert shown[0].startswith("TURN 1 OF 6\n") and f"{ask} | M1 |" in shown[0].split("OPEN FINDINGS")[1].split("THE CUSTOMER'S ANSWER")[0]
    assert "S1 | M1" not in shown[0].split("OPEN FINDINGS")[1].split("SETTLED")[0]  # the finding that was left stays settled
    assert shown[0].split("SETTLED FINDINGS (id | state)\n")[1] == f"{[f for f in new['repair']['findings'] if f['state'] == 'left'][0]['id']} | left"


async def test_an_answer_in_words_is_shown_as_it_was_said_and_recorded_with_no_option(tmp_path):
    _, new, model = await answered(tmp_path, answer=Answer("", words="  the form is the price part  "))
    assert asked_of(model, REPAIR)[0].split(BLOCK + "\n")[1].split("\n")[0].endswith(" | the form is the price part")
    assert new["answers"][0]["option"] == "" and new["answers"][0]["answer"] == "the form is the price part"
    assert "  - Answer: the form is the price part" in new["markdown"]


async def test_an_answer_the_agent_leaves_as_it_is_is_recorded_as_left_and_nothing_is_planned_again(tmp_path):
    old, new, model = await answered(tmp_path, repair=settle([{"tool": "no_change"}]))
    assert new["answers"][0]["state"] == "left" and new["answers"][0]["did"] == [f"Left {new['answers'][0]['finding']} as it is: the customer said so"]
    assert asked_of(model, PLAN) == [] and [p["plan"] for p in new["parts"]] == [p["plan"] for p in old["parts"]]
    assert new["questions"] == [] and next(f for f in new["repair"]["findings"] if f["id"] == new["answers"][0]["finding"])["state"] == "left"
    assert new["parts"] == old["parts"] and "Which part answers this? (finding" in new["markdown"].split("### Answered questions")[1]


async def test_the_agent_may_not_ask_the_customer_again_about_an_answered_finding(tmp_path):
    ask = {"tool": "ask_customer", "kind": "part", "question": ASK, "options": ["S2", "S3"]}
    turns = [[ask], MERGE]
    old, new, model = await answered(tmp_path, repair=lambda user, n: settle(turns[n - 1])(user, n))
    refused = new["repair"]["refusals"][-1]["message"]
    assert refused == ("ask_customer: the customer already answered this finding: settle it by their answer with the other tools, "
                       "or call no_change with the reason")
    assert new["answers"][0]["state"] == "fixed" and len(asked_of(model, REPAIR)) == 2
    assert "ask_customer REFUSED: " + refused in asked_of(model, REPAIR)[1]


async def test_an_answer_that_is_not_applied_stops_with_the_last_refusals_and_returns_nothing(tmp_path):
    bad = [{"tool": "merge_parts", "keep": "S3", "drop": "S3"}]
    ledger, view, record = await asked_outline(tmp_path)
    ask = text(record["questions"][0], "finding")
    model = bot(repair=settle(bad))
    with pytest.raises(OutlineError) as e:
        await answer_question(model, ledger, view, record=record, answer=Answer(ask, "S3"))
    assert str(e.value) == (f"the answer could not be applied: finding {ask} is not settled after the repair turns; the last refusals: "
                            "merge_parts: keep and drop are the same part. Send two different part keys | "
                            "merge_parts: keep and drop are the same part. Send two different part keys")
    assert len(asked_of(model, REPAIR)) == 2
    model = bot(repair=lambda user, n: {"calls": []})
    with pytest.raises(OutlineError) as e:
        await answer_question(model, ledger, view, record=record, answer=Answer(ask, "S3"))
    assert str(e.value) == f"the answer could not be applied: finding {ask} is open after the repair turns; no call settled it"
    assert REPAIR_TURNS == 6


async def test_a_record_that_came_from_an_answer_can_be_answered_again(tmp_path):
    """The second question stays open through the first answer and is answered on the new record."""
    ledger, view = make_bid(tmp_path)

    def two(user: str, n: int) -> Rec:
        ids = re.findall(r"^(M1-\w+) \| M1 \| (.*?) \|", user, re.M)
        return {"calls": [{"tool": "ask_customer", "finding": i, "reason": "two readings", "kind": "part", "question": ASK,
                           "options": ["S1", "S2"] if "S1" in what else ["S2", "S3"]} for i, what in ids]}

    first = {"id": "o_0123456789", **await make_outline(bot(place=place_r2_at_s2, review_all=SAME, repair=two), ledger, view, about="the whole response")}
    assert len(first["questions"]) == 2
    one, other = (q["finding"] for q in first["questions"])
    second = {"id": "o_aaaaaaaaaa", **await answer_question(bot(repair=settle(MERGE)), ledger, view, record=first, answer=Answer(one, "S3"))}
    assert [q["finding"] for q in second["questions"]] == [other] and second["answered_from"] == "o_0123456789"
    assert [f["state"] for f in second["repair"]["findings"] if f["id"] == other] == ["asked"]
    assert answerable(second) == ""


# ---- what the agent is shown when nobody answered
def test_the_repair_message_has_no_answer_block_unless_a_finding_carries_an_answer():
    d = refreshed()
    assert BLOCK not in message(d, 1, [])
    f = next(iter(d.findings.values()))
    f["answer"] = {"question": ASK, "options": [{"key": "S1", "label": "Technical response"}, {"key": "S4", "label": "Certification form"}],
                   "text": "S4 Certification form"}
    block = message(d, 1, []).split("OPEN FINDINGS")[1].split("ITEMS NAMED")[0]
    assert block.endswith(f"\n\n{BLOCK}\n{f['id']} | {ASK} | S1 Technical response; S4 Certification form | S4 Certification form\n\n")
    f["state"] = "fixed"
    assert BLOCK not in message(d, 1, [])


def place_r3_for_sending(user: str, n: int) -> Rec:
    """R2 goes to the second part and R3 is for sending."""
    ans = place_r2_at_s2(user, n)
    for row in ans["placements"]:
        if row["label"] == "R3":
            row.update(places=[], status="sending", reason="how the files are sent")
    return ans


async def test_an_item_for_sending_stays_for_sending_through_an_answer(tmp_path):
    ledger, view = make_bid(tmp_path)
    record = {"id": "o_0123456789", **await make_outline(bot(place=place_r3_for_sending, review_all=SAME, repair=asking), ledger, view, about="the whole response")}
    assert next(i for i in record["items"] if i["label"] == "R3")["where"] == "sending"
    new = await answer_question(bot(repair=settle(MERGE)), ledger, view, record=record, answer=Answer(text(record["questions"][0], "finding"), "S3"))
    r3 = next(i for i in new["items"] if i["label"] == "R3")
    assert (r3["places"], r3["status"], r3["where"], r3["reason"]) == ([], "sending", "sending", "how the files are sent")
    assert new["totals"]["requirement"]["sending"] == 1 and new["totals"]["requirement"]["not_placed"] == 0
    assert "## Packaging and sending\n- R3 (" in new["markdown"] and "how the files are sent" in new["markdown"]
