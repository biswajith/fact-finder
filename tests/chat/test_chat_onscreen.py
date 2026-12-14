"""Stage 3 of the chat fix plan (DECISIONS 9.56): the message kind the planner gives, what decides a wait from it, the buyer's own text
that always waits, and the note of what is on screen. No model is called."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "outline"))

from chatkit import ScriptedChat, call, ctx_of, planning, run_chat, summaries  # noqa: E402
from ledger_kit import make_ledger  # noqa: E402
from outlinekit import make_rich_bid  # noqa: E402,F401
from runkit import carrying_out, plain_bot  # noqa: E402
from test_chat_outline_edit import MOVE, WORDS, MadeUpMatrix, stored_plain  # noqa: E402
from test_chat_plan import edit, records_ws  # noqa: E402

from fact_extractor.chat import AWAITING, ChatStore  # noqa: E402
from fact_extractor.chat.actingas import NO_ROLE  # noqa: E402
from fact_extractor.chat.holder import ModelHolder  # noqa: E402
from fact_extractor.chat.onscreen import MAX_CHANGES, changed_by, on_screen, outline_edits_of  # noqa: E402
from fact_extractor.chat.plan import pending_plan  # noqa: E402
from fact_extractor.chat.prompt import state_message  # noqa: E402
from fact_extractor.chat.tools import run_tool  # noqa: E402
from fact_extractor.llm import ToolCall  # noqa: E402
from fact_extractor.outline.stored import store_outline  # noqa: E402


@pytest.fixture
def ws(tmp_path):
    return make_ledger(tmp_path)


@pytest.fixture
def svc():
    return summaries()


# ---- the kind field: required, one of five, refused by name
async def refused(ws, svc, **args):
    ctx = ctx_of(ws, svc)
    ctx.exploring = True
    return (await run_tool(ctx, ToolCall("c1", "propose_plan", json.dumps({"steps": ["Read [f_d1]", "Answer"], **args})))).result


async def test_a_plan_without_a_kind_is_refused_and_says_what_to_send(ws, svc):
    got = await refused(ws, svc)
    assert got["error"].startswith("bad arguments: kind: required; what the customer's latest message is. question: asks for information. ")
    assert got["error"].endswith("one of: question, do, correction, check, file")


async def test_a_kind_that_is_not_one_of_the_five_is_refused_with_the_list(ws, svc):
    got = await refused(ws, svc, kind="command")
    assert "kind: Input should be 'question', 'do', 'correction', 'check' or 'file'" in got["error"]
    assert got["error"].endswith("one of: question, do, correction, check, file")


@pytest.mark.parametrize("kind", ["question", "do", "correction", "check", "file"])
async def test_each_kind_is_accepted_and_stored_on_the_plan(ws, svc, kind):
    events = await run_chat(ws, svc, ScriptedChat([call("propose_plan", "p1", kind=kind, steps=["Read [f_d1]", "Answer"], changes=[])], ["March 3."]),
                            "When are bids due?", planning("risky"))
    assert events[-1]["message"]["planning"]["kind"] == kind


# ---- what waits, in whole turns
async def test_a_named_change_of_two_facts_runs_at_once_but_the_same_plan_as_a_question_waits(ws, svc):
    def plan(kind, assumed=""):
        return call("propose_plan", "p1", kind=kind, steps=["Change [f_d3]", "Change [f_s1]", "Answer"], assumed=assumed,
                    changes=[{"op": "edit", "id": "f_d3"}, {"op": "edit", "id": "f_s1"}])

    ran = await run_chat(ws, svc, ScriptedChat([plan("do")], [edit("e1", "f_d3"), edit("e2", "f_s1")], ["Done."]), "Change both dates to June 17", planning("risky"))
    final = ran[-1]["message"]["planning"]
    assert "status" not in final and "ask_reason" not in final and final["kind"] == "do"
    assert "June 17" in ws.state().get("f_d3")["text"] and "June 17" in ws.state().get("f_s1")["text"]
    waits = await run_chat(make_ledger(ws.bid.folder.parent / "other"), svc, ScriptedChat([plan("question")]), "Change both dates to June 17", planning("risky"))
    assert waits[-1]["message"]["planning"]["ask_reason"] == "it changes 2 facts"
    guessed = await run_chat(make_ledger(ws.bid.folder.parent / "third"), svc, ScriptedChat([plan("do", "You mean the due dates.")]), "Change both", planning("risky"))
    assert guessed[-1]["message"]["planning"]["ask_reason"] == "it changes 2 facts; it rests on a guess about what was meant"


async def test_an_edit_of_one_fact_of_a_buyer_document_waits_whatever_the_kind(tmp_path, svc):
    plan = call("propose_plan", "p1", kind="do", steps=["Change [f_rfp]", "Answer"], changes=[{"op": "edit", "id": "f_rfp"}])
    rws = records_ws(tmp_path)
    first = await run_chat(rws, svc, ScriptedChat([plan]), "Change the due date to June 17", planning("risky"))
    record = first[-1]["message"]["planning"]
    assert record["status"] == AWAITING and record["ask_reason"] == "it changes the buyer's own text" and record["kind"] == "do"
    assert record["changes"] == [{"op": "edit", "id": "f_rfp", "buyer": True}]
    assert "June 17" not in rws.state().get("f_rfp")["text"]  # nothing ran
    waiting = pending_plan(ChatStore(rws.bid).messages())
    assert waiting is not None and waiting.kind == "do" and waiting.changes[0].buyer  # the next message finds the kind and the mark
    events = await run_chat(rws, svc, ScriptedChat([edit("e1", "f_rfp")], ["Done."]), "yes", planning("risky", "approve"))
    assert rws.state().get("f_rfp")["text"] == "due June 17 (f_rfp)" and events[-1]["message"]["planning"]["status"] == "approved"


async def test_a_delete_of_buyer_text_waits_and_a_fact_the_chat_has_no_document_for_does_not(tmp_path, svc):
    rws = records_ws(tmp_path)
    plan = lambda fid: call("propose_plan", "p1", kind="do", steps=["Remove it", "Answer"], changes=[{"op": "delete", "id": fid}])  # noqa: E731
    buyer = await run_chat(rws, svc, ScriptedChat([plan("f_rfp")]), "Remove the due date", planning("risky"))
    assert buyer[-1]["message"]["planning"]["ask_reason"] == "it changes the buyer's own text"
    other = await run_chat(records_ws(tmp_path / "again"), svc, ScriptedChat([plan("f_open")], ["Gone."]), "Remove the due date", planning("risky"))
    assert "ask_reason" not in other[-1]["message"]["planning"]


async def test_a_plan_written_again_after_feedback_takes_the_new_kind(tmp_path, svc):
    rws = records_ws(tmp_path)
    first = call("propose_plan", "p1", kind="do", steps=["Change [f_rfp]", "Answer"], changes=[{"op": "edit", "id": "f_rfp"}])
    await run_chat(rws, svc, ScriptedChat([first]), "Change the due date to June 17", planning("risky"))
    again = call("propose_plan", "p2", kind="correction", steps=["Change [f_note]", "Answer"], changes=[{"op": "edit", "id": "f_note"}],
                 assumed="The note is meant.")
    events = await run_chat(rws, svc, ScriptedChat([again]), "No, the note", planning("risky", "revise"))
    record = events[-1]["message"]["planning"]
    assert record["status"] == AWAITING and record["kind"] == "correction" and record["changes"] == [{"op": "edit", "id": "f_note", "record": True}]
    assert record["ask_reason"] == "it changes a record of what someone said; it rests on a guess about what was meant"  # a revised plan with a reason waits, like a new one


async def test_a_question_that_waits_with_a_guess_is_revised_into_a_named_change_that_runs_in_the_same_turn(tmp_path, svc):
    rws = records_ws(tmp_path)
    first = call("propose_plan", "p1", kind="question", steps=["Change [f_open]", "Answer"], changes=[{"op": "edit", "id": "f_open"}],
                 assumed="You mean the due date.")
    waiting = await run_chat(rws, svc, ScriptedChat([first]), "What about the due date?", planning("risky"))
    assert waiting[-1]["message"]["planning"]["status"] == AWAITING and "June 17" not in rws.state().get("f_open")["text"]
    again = call("propose_plan", "p2", kind="do", steps=["Change [f_open]", "Answer"], changes=[{"op": "edit", "id": "f_open"}])
    events = await run_chat(rws, svc, ScriptedChat([again], [edit("e1", "f_open")], ["Done."]), "Change it to June 17", planning("risky", "revise"))
    record = events[-1]["message"]["planning"]
    assert "status" not in record and "ask_reason" not in record and record["kind"] == "do" and not record.get("assumed")
    assert record["feedback"]["verdict"] == "revise" and rws.state().get("f_open")["text"] == "due June 17 (f_open)"  # ran, no second yes
    assert events[-1]["message"]["text"].endswith("Done.")


async def test_a_revised_plan_still_refuses_a_change_it_did_not_list(tmp_path, svc):
    rws = records_ws(tmp_path)
    first = call("propose_plan", "p1", kind="question", steps=["Change [f_open]", "Answer"], changes=[{"op": "edit", "id": "f_open"}],
                 assumed="You mean the due date.")
    await run_chat(rws, svc, ScriptedChat([first]), "What about the due date?", planning("risky"))
    again = call("propose_plan", "p2", kind="do", steps=["Change [f_open]", "Answer"], changes=[{"op": "edit", "id": "f_open"}])
    events = await run_chat(rws, svc, ScriptedChat([again], [edit("e1", "f_rfp")], ["Done."]), "Change it to June 17", planning("risky", "revise"))
    refused = [e for e in events if e["type"] == "tool"][-1]
    assert not refused["ok"] and "is not in the changes the plan lists" in refused["label"]
    assert "June 17" not in rws.state().get("f_rfp")["text"]


async def test_a_named_change_to_one_record_runs_but_two_records_wait(tmp_path, svc):
    plan = lambda *ids: call("propose_plan", "p1", kind="do", steps=["Change them", "Answer"], changes=[{"op": "edit", "id": i} for i in ids])  # noqa: E731
    one = await run_chat(records_ws(tmp_path / "a"), svc, ScriptedChat([plan("f_note")], [edit("e1", "f_note")], ["Done."]), "Change the note", planning("risky"))
    assert "ask_reason" not in one[-1]["message"]["planning"]
    two = await run_chat(records_ws(tmp_path / "b"), svc, ScriptedChat([plan("f_note", "f_call")]), "Change both", planning("risky"))
    assert two[-1]["message"]["planning"]["ask_reason"] == "it changes a record of what someone said"  # named: the count alone is no reason


# ---- the note of what is on screen
async def stored_two(tmp_path):
    """The richer bid's outline and a second, later one that replaced it (its parts in the other order)."""
    ledger, old = await stored_plain(tmp_path)
    body = {k: v for k, v in old.items() if k != "id"}
    new = store_outline(ledger.bid.paths, {**body, "created": "2999-01-01T00:00:00+00:00", "parts": [*reversed(body["parts"])]})
    return ledger, old, new


def shown(outline_id: str, **extra) -> dict:
    return {"role": "assistant", "text": f"Here it is.\n[[outline:{outline_id}]]", **extra}


def parts_of(record) -> str:
    return "\n".join(f"{n}. {p['title']}" for n, p in enumerate(record["parts"], start=1))


async def test_the_note_names_the_outline_shown_and_numbers_its_parts_as_the_card_does(tmp_path):
    ledger, old = await stored_plain(tmp_path)
    note = on_screen(ledger.bid.paths, [{"role": "user", "text": "make an outline"}, shown(old["id"])])
    assert note == (f"On screen in this conversation: the outline {old['id']}. Its parts, numbered as the customer sees them:\n{parts_of(old)}\n"
                    "When the customer names a part by its number (\"part 4\", \"section 4\", \"the 4th one\") or its title, they mean this outline, not a "
                    "section of the buyer's documents: change it with edit_outline and leave the buyer's facts as they are.")
    assert parts_of(old).startswith("1. ") and "Your last turn" not in note


async def test_an_outline_that_a_later_one_replaced_is_not_the_one_shown(tmp_path):
    ledger, old, new = await stored_two(tmp_path)
    note = on_screen(ledger.bid.paths, [shown(old["id"])])
    assert f"the outline {new['id']}." in note and old["id"] not in note and parts_of(new) in note and parts_of(new) != parts_of(old)


async def test_no_note_when_no_reply_showed_an_outline_or_the_bid_has_none(tmp_path, ws):
    ledger, old = await stored_plain(tmp_path)
    assert on_screen(ws.bid.paths, []) == ""  # the bid has no outline
    assert on_screen(ws.bid.paths, [shown("o_0123456789")]) == ""
    assert on_screen(ws.bid.paths, [{"role": "assistant", "text": "No outline here, only a table [[table:t_0123456789]]"}]) == ""


async def test_an_outline_the_chat_has_not_shown_is_named_as_not_shown_yet(tmp_path):
    ledger, old = await stored_plain(tmp_path)
    expected = (f"The bid has an outline, {old['id']}, not shown in this conversation yet. Its parts:\n{parts_of(old)}\n"
                "When the customer names a part by number or title that is in this list, they most likely mean this outline: check it with "
                "get_outline before changing any of the buyer's facts.")
    for stored in ([], [{"role": "assistant", "text": "No outline here, only a table [[table:t_0123456789]]"}],
                   [{"role": "user", "text": f"[[outline:{old['id']}]]"}]):  # only a reply of the chat counts
        assert on_screen(ledger.bid.paths, stored) == expected
    assert on_screen(ledger.bid.paths, [shown(old["id"])]).startswith("On screen in this conversation")  # shown: the other note wins
    assert "not shown in this conversation" not in on_screen(ledger.bid.paths, [shown(old["id"])])


async def test_the_latest_reply_that_shows_an_outline_names_it(tmp_path):
    ledger, old, new = await stored_two(tmp_path)
    mid = [shown(old["id"]), {"role": "assistant", "text": "Anything else?"}, shown(new["id"]), {"role": "assistant", "text": "Done."}]
    assert f"the outline {new['id']}." in on_screen(ledger.bid.paths, mid)


async def test_the_last_turn_block_is_there_only_when_the_last_turn_changed_something(tmp_path):
    ledger, old = await stored_plain(tmp_path)
    report = {"changed": [{"op": "edit", "fact_text": "Due June 17"}, {"op": "set_value", "description": "Set proposal.due to June 17"}], "not_made": []}
    edits = [{"words": "merge 3 into 1", "did": ["Merged part 3 into part 1"]}]
    changed = on_screen(ledger.bid.paths, [shown(old["id"], report=report, outline_edits=edits)])
    assert changed.endswith("Your last turn changed: edit: Due June 17; Set proposal.due to June 17; Merged part 3 into part 1. "
                            "If the customer says that was wrong or not what they meant, put it back first, then do what they meant.")
    for quiet in ({}, {"report": {"changed": [], "not_made": [{"id": "f_x", "label": "x"}]}}, {"outline_edits": []}):
        assert "Your last turn" not in on_screen(ledger.bid.paths, [shown(old["id"], **quiet)])
    older = [shown(old["id"], outline_edits=edits), {"role": "user", "text": "thanks"}, {"role": "assistant", "text": "You are welcome."}]
    assert "Your last turn" not in on_screen(ledger.bid.paths, older)  # only the turn just before counts


def test_what_the_last_turn_changed_is_short_and_clipped():
    many = {"outline_edits": [{"did": [f"Moved item {i}"]} for i in range(MAX_CHANGES + 3)]}
    assert len(changed_by(many)) == MAX_CHANGES
    assert len(changed_by({"outline_edits": [{"did": ["x " * 300]}]})[0]) <= 160


def test_only_an_edit_that_changed_the_outline_is_kept_on_the_reply():
    edits = [{"words": "a", "did": ["Moved R3"], "changed": True}, {"words": "b", "did": [], "changed": False}]
    assert outline_edits_of(edits) == [{"words": "a", "did": ["Moved R3"]}]
    assert outline_edits_of([]) == []


async def test_the_note_goes_to_the_model_after_the_state_and_before_the_message(tmp_path):
    ledger, old = await stored_plain(tmp_path)
    ChatStore(ledger.bid).append_message({"id": "m_1", "role": "assistant", "text": f"Here.\n[[outline:{old['id']}]]", "tools": [], "conflict_ids": []})
    model = ScriptedChat(["Fine."])
    await run_chat(ledger, summaries(), model, "what is part 2")
    sent = model.seen[0]
    at = next(i for i, m in enumerate(sent) if m["content"] == state_message(ledger.state()))
    assert sent[at + 1] == {"role": "system", "content": on_screen(ledger.bid.paths, ChatStore(ledger.bid).messages()[:1])}
    assert sent[at + 2] == {"role": "system", "content": NO_ROLE} and sent[at + 3] == {"role": "user", "content": "what is part 2"}
    assert sent[0]["content"] == model.seen[0][0]["content"] and all(old["id"] not in m["content"] for m in sent[:at])  # the cached prefix has none of it


async def test_a_conversation_with_no_outline_sends_no_note(tmp_path):
    ledger = make_ledger(tmp_path)
    model = ScriptedChat(["Fine."])
    await run_chat(ledger, summaries(), model, "hello")
    assert not any(m["content"].startswith("On screen in this conversation") for m in model.seen[0])


async def test_an_outline_edit_is_kept_on_the_reply_and_told_to_the_next_turn(tmp_path, monkeypatch):
    monkeypatch.setattr("fact_extractor.chat.tools_outline.MatrixService", MadeUpMatrix)
    ledger, old = await stored_plain(tmp_path)
    svc = ModelHolder(plain_bot(repair=carrying_out(MOVE)))
    chat = ScriptedChat([call("get_outline", "x1")],
                        [call("propose_plan", "p1", kind="do", steps=["Change the outline: answer R3 in the price form", "Answer"], changes=[])],
                        [call("edit_outline", "e1", words=WORDS)], ["R3 is now answered in the price form."])
    events = await run_chat(ledger, svc, chat, WORDS, planning("risky"))
    final = events[-1]["message"]
    assert "status" not in final["planning"] and final["planning"]["kind"] == "do"  # a named outline edit, nothing assumed: no yes first
    [kept] = final["outline_edits"]
    assert kept["words"] == WORDS and kept["did"] and ChatStore(ledger.bid).messages()[-1]["outline_edits"] == final["outline_edits"]
    note = on_screen(ledger.bid.paths, [{**final, "text": final["text"] + f"\n[[outline:{old['id']}]]"}])
    assert f"Your last turn changed: {kept['did'][0]}" in note


# ---- the last-turn block on its own (owner answers 2026-12-10)
LAST = ("Your last turn changed: {}. If the customer says that was wrong or not what they meant, put it back first, then do what they meant.")


async def test_the_last_turn_block_is_sent_alone_on_a_bid_with_no_outline_after_a_delete(ws, svc):
    events = await run_chat(ws, svc, ScriptedChat([call("delete_fact", "d1", fact_id="f_r1", reason="no")], ["Gone."]), "Drop it")
    row = events[-1]["message"]["report"]["changed"][0]
    assert row["op"] == "delete" and row["fact_text"]  # a delete lists the fact's own text
    stored = ChatStore(ws.bid).messages()
    note = on_screen(ws.bid.paths, stored)
    assert note == LAST.format(f"delete: {row['fact_text']}")  # nothing added, no outline note
    model = ScriptedChat(["Back."])
    await run_chat(ws, svc, model, "No wait, not that one")
    sent = model.seen[0]
    at = next(i for i, m in enumerate(sent) if m["content"] == state_message(ws.state()))
    assert sent[at + 1] == {"role": "system", "content": note} and sent[at + 3] == {"role": "user", "content": "No wait, not that one"}


async def test_no_block_after_a_turn_that_changed_nothing_and_none_with_no_turn(ws, svc):
    await run_chat(ws, svc, ScriptedChat(["Bids are due in March."]), "When are bids due?")
    assert on_screen(ws.bid.paths, ChatStore(ws.bid).messages()) == ""
    assert on_screen(ws.bid.paths, []) == ""


async def test_a_whole_second_turn_after_a_delete_carries_the_block_to_the_model(ws, svc):
    await run_chat(ws, svc, ScriptedChat([call("delete_fact", "d1", fact_id="f_r1", reason="no")], ["Gone."]), "Drop it")
    model = ScriptedChat([call("restore_fact", "u1", fact_id="f_r1")], ["Back."])
    await run_chat(ws, svc, model, "No wait, not that one")
    blocks = [m["content"] for m in model.seen[0] if m["role"] == "system" and m["content"].startswith("Your last turn changed: delete: ")]
    assert len(blocks) == 1 and blocks[0].endswith("put it back first, then do what they meant.")
    assert ws.state().get("f_r1")  # the model's restore_fact put it back


async def test_an_outline_the_chat_has_not_shown_and_a_last_turn_change_make_one_note_with_both(tmp_path):
    ledger, old = await stored_plain(tmp_path)
    reply = {"role": "assistant", "text": "Done.", "report": {"changed": [{"op": "delete", "fact_text": "Due June 17"}], "not_made": []}}
    note = on_screen(ledger.bid.paths, [reply])
    assert note.startswith(f"The bid has an outline, {old['id']}, not shown") and note.endswith(LAST.format("delete: Due June 17"))
